"""Persistencia SQLite WAL y lógica de negocio BioGate v2: Turnos, Anti-Spoofing EAR, Aforo, Pre-Nómina y Consentimiento."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import threading
from typing import Any, Dict, List, Optional

from backend_v2.auth_rbac import ROLES, ROLE_LABELS, hash_api_key, hash_password, verify_password

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = Path(os.getenv("BIOGATE_DB_PATH", str(BASE_DIR / "biogate_v2.db")))

JUSTIFICATION_CATEGORIES = (
    "Certificado Médico",
    "Comisión Externa",
    "Permiso Autorizado",
    "Falla de Nodo IoT",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_hhmm(hhmm: str) -> int:
    parts = hhmm.strip().split(":")
    return int(parts[0]) * 60 + int(parts[1])


class BioGateStore:
    """Almacén SQLite WAL con reglas RRHH, telemetría Android Edge, EAR Anti-Spoofing y consentimiento biométrico."""

    def __init__(
        self,
        db_path: Optional[Path] = None,
        dataset_dir: Optional[Path] = None,
        cooldown_seconds: int = 300,
        ear_threshold: float = 0.21,
    ):
        self.db_path = Path(db_path or DEFAULT_DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.dataset_dir = Path(dataset_dir or (BASE_DIR / "dataset"))
        self.cooldown_seconds = cooldown_seconds
        self.ear_threshold = ear_threshold
        self._lock = threading.Lock()
        self._init_schema()
        self._seed_defaults()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self):
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS shifts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    tolerance_min INTEGER NOT NULL DEFAULT 10,
                    overtime_after_min INTEGER NOT NULL DEFAULT 480
                );

                CREATE TABLE IF NOT EXISTS employees (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    department TEXT NOT NULL,
                    shift_id INTEGER NOT NULL REFERENCES shifts(id),
                    is_active INTEGER NOT NULL DEFAULT 1,
                    biometric_consent_signed INTEGER NOT NULL DEFAULT 0,
                    consent_version TEXT NOT NULL DEFAULT 'v2.0',
                    consent_date TEXT DEFAULT NULL,
                    template_status TEXT NOT NULL DEFAULT 'PENDING',
                    revoked_at TEXT DEFAULT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS camera_nodes (
                    node_id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    door_zone TEXT NOT NULL,
                    stream_url TEXT NOT NULL,
                    health_url TEXT NOT NULL,
                    api_key_hash TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ONLINE',
                    battery_pct INTEGER NOT NULL DEFAULT 100,
                    fps REAL NOT NULL DEFAULT 15.0,
                    lens_facing TEXT NOT NULL DEFAULT 'back',
                    last_seen_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS attendance_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    employee_id INTEGER NOT NULL REFERENCES employees(id),
                    employee_name TEXT NOT NULL,
                    department TEXT NOT NULL,
                    camera_node_id TEXT NOT NULL,
                    door_zone TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    status TEXT NOT NULL,
                    late_minutes INTEGER NOT NULL DEFAULT 0,
                    liveness_ear REAL NOT NULL DEFAULT 0.30,
                    confidence REAL NOT NULL DEFAULT 0.94,
                    event_date TEXT NOT NULL,
                    event_time TEXT NOT NULL,
                    event_iso TEXT NOT NULL,
                    justification_category TEXT DEFAULT NULL,
                    justification_reason TEXT DEFAULT NULL,
                    justified_by TEXT DEFAULT NULL,
                    justified_at TEXT DEFAULT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_events_emp_date ON attendance_events(employee_id, event_date, id);

                CREATE TABLE IF NOT EXISTS spoof_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    camera_node_id TEXT NOT NULL,
                    door_zone TEXT NOT NULL,
                    suspected_name TEXT NOT NULL,
                    ear_score REAL NOT NULL,
                    ear_threshold REAL NOT NULL,
                    confidence REAL NOT NULL DEFAULT 0.0,
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    reviewed_by TEXT DEFAULT NULL,
                    review_note TEXT DEFAULT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_email TEXT NOT NULL,
                    actor_role TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target_type TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_defaults(self):
        now = _utc_now()
        default_users = [
            (
                os.getenv("BIOGATE_ADMIN_EMAIL", "admin@biogate.local"),
                "Admin BioGate",
                "admin",
                os.getenv("BIOGATE_ADMIN_PASSWORD", "Admin2026!"),
            ),
            (
                os.getenv("BIOGATE_RRHH_EMAIL", "rrhh@biogate.local"),
                "Lic. Coordinación RRHH",
                "rrhh",
                os.getenv("BIOGATE_RRHH_PASSWORD", "Rrhh2026!"),
            ),
            (
                os.getenv("BIOGATE_OPERADOR_EMAIL", "guardia@biogate.local"),
                "Tec. Guardia de Puerta",
                "operador",
                os.getenv("BIOGATE_OPERADOR_PASSWORD", "Guardia2026!"),
            ),
        ]
        default_shifts = [
            ("Turno Mañana", "08:30", "17:30", 10, 480),
            ("Turno Administrativo", "08:00", "16:30", 15, 480),
            ("Turno Nocturno", "22:00", "06:00", 10, 480),
        ]

        with self._lock, self._connect() as conn:
            for email, full_name, role, pwd in default_users:
                if conn.execute("SELECT id FROM users WHERE email = ?", (email.lower(),)).fetchone() is None:
                    conn.execute(
                        "INSERT INTO users (email, full_name, role, password_hash, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                        (email.lower(), full_name, role, hash_password(pwd), now),
                    )
            for name, start_t, end_t, tol, ot in default_shifts:
                if conn.execute("SELECT id FROM shifts WHERE name = ?", (name,)).fetchone() is None:
                    conn.execute(
                        "INSERT INTO shifts (name, start_time, end_time, tolerance_min, overtime_after_min) VALUES (?, ?, ?, ?, ?)",
                        (name, start_t, end_t, tol, ot),
                    )

    # --- Users & Audit ---

    def authenticate_user(self, email: str, password: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, email, full_name, role, password_hash, is_active FROM users WHERE email = ?",
                (email.strip().lower(),),
            ).fetchone()
        if not row or not row["is_active"] or not verify_password(password, row["password_hash"]):
            return None
        return {
            "id": row["id"],
            "email": row["email"],
            "full_name": row["full_name"],
            "role": row["role"],
            "role_label": ROLE_LABELS.get(row["role"], row["role"]),
            "is_active": bool(row["is_active"]),
        }

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, email, full_name, role, is_active, created_at FROM users WHERE email = ?",
                (email.strip().lower(),),
            ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "email": row["email"],
            "full_name": row["full_name"],
            "role": row["role"],
            "role_label": ROLE_LABELS.get(row["role"], row["role"]),
            "is_active": bool(row["is_active"]),
            "created_at": row["created_at"],
        }

    def list_users(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, email, full_name, role, is_active, created_at FROM users ORDER BY id ASC"
            ).fetchall()
        return [
            {
                "id": r["id"],
                "email": r["email"],
                "full_name": r["full_name"],
                "role": r["role"],
                "role_label": ROLE_LABELS.get(r["role"], r["role"]),
                "is_active": bool(r["is_active"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def create_user(self, email: str, full_name: str, role: str, password: str) -> Dict[str, Any]:
        clean_role = role.strip().lower()
        if clean_role not in ROLES:
            raise ValueError(f"Rol inválido: {role}")
        clean_email = email.strip().lower()
        if "@" not in clean_email or len(password) < 6:
            raise ValueError("Correo válido y contraseña mínima de 6 caracteres son obligatorios.")
        now = _utc_now()
        with self._lock, self._connect() as conn:
            if conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone():
                raise ValueError(f"El usuario '{clean_email}' ya existe.")
            cur = conn.execute(
                "INSERT INTO users (email, full_name, role, password_hash, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                (clean_email, full_name.strip(), clean_role, hash_password(password), now),
            )
            uid = cur.lastrowid
        return {
            "id": uid,
            "email": clean_email,
            "full_name": full_name.strip(),
            "role": clean_role,
            "role_label": ROLE_LABELS.get(clean_role, clean_role),
            "is_active": True,
            "created_at": now,
        }

    def append_audit(
        self,
        actor_email: str,
        actor_role: str,
        action: str,
        target_type: str,
        target_id: str,
        details: Optional[Dict[str, Any]] = None,
    ):
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (actor_email, actor_role, action, target_type, target_id, details_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (actor_email, actor_role, action, target_type, target_id, json.dumps(details or {}, ensure_ascii=False), now),
            )

    def list_audit_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
                (max(1, min(500, limit)),),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "actor_email": r["actor_email"],
                "actor_role": r["actor_role"],
                "action": r["action"],
                "target_type": r["target_type"],
                "target_id": r["target_id"],
                "details": json.loads(r["details_json"] or "{}"),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    # --- Shifts & Employees (Consent + Right to be Forgotten) ---

    def list_shifts(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM shifts ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]

    def create_shift(self, name: str, start_time: str, end_time: str, tolerance_min: int, overtime_after_min: int) -> Dict[str, Any]:
        _parse_hhmm(start_time)
        _parse_hhmm(end_time)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO shifts (name, start_time, end_time, tolerance_min, overtime_after_min) VALUES (?, ?, ?, ?, ?)",
                (name.strip(), start_time.strip(), end_time.strip(), int(tolerance_min), int(overtime_after_min)),
            )
            row = conn.execute("SELECT * FROM shifts WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)

    def list_employees(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT e.*, s.name AS shift_name, s.start_time AS shift_start, s.end_time AS shift_end, s.tolerance_min
                FROM employees e
                JOIN shifts s ON s.id = e.shift_id
                ORDER BY e.id ASC
                """
            ).fetchall()
        return [
            {
                **dict(r),
                "is_active": bool(r["is_active"]),
                "biometric_consent_signed": bool(r["biometric_consent_signed"]),
            }
            for r in rows
        ]

    def create_employee(
        self,
        code: str,
        full_name: str,
        department: str,
        shift_id: int,
        biometric_consent_signed: bool,
        consent_version: str = "v2.0",
    ) -> Dict[str, Any]:
        if not biometric_consent_signed:
            raise ValueError("El consentimiento biométrico firmado es obligatorio para enrolar un rostro (Privacidad por Diseño).")
        now = _utc_now()
        with self._lock, self._connect() as conn:
            shift = conn.execute("SELECT id FROM shifts WHERE id = ?", (shift_id,)).fetchone()
            if not shift:
                raise ValueError("Turno no encontrado")
            cur = conn.execute(
                """
                INSERT INTO employees
                    (code, full_name, department, shift_id, is_active, biometric_consent_signed, consent_version, consent_date, template_status, created_at)
                VALUES (?, ?, ?, ?, 1, 1, ?, ?, 'ENROLLED', ?)
                """,
                (code.strip().upper(), full_name.strip(), department.strip(), shift_id, consent_version, now, now),
            )
            row = conn.execute(
                """
                SELECT e.*, s.name AS shift_name, s.start_time AS shift_start, s.end_time AS shift_end, s.tolerance_min
                FROM employees e JOIN shifts s ON s.id = e.shift_id WHERE e.id = ?
                """,
                (cur.lastrowid,),
            ).fetchone()
        return {
            **dict(row),
            "is_active": bool(row["is_active"]),
            "biometric_consent_signed": bool(row["biometric_consent_signed"]),
        }

    def revoke_biometric_consent(self, employee_id: int, actor_email: str, actor_role: str, reason: str = "Solicitud titular") -> Dict[str, Any]:
        """Derecho al Olvido: revoca plantilla facial en sistema y borra fotos en disco preservando historial laboral."""
        now = _utc_now()
        with self._lock, self._connect() as conn:
            emp = conn.execute("SELECT * FROM employees WHERE id = ?", (employee_id,)).fetchone()
            if not emp:
                raise KeyError("Empleado no encontrado")
            conn.execute(
                """
                UPDATE employees
                SET biometric_consent_signed = 0,
                    template_status = 'REVOKED',
                    revoked_at = ?
                WHERE id = ?
                """,
                (now, employee_id),
            )
            row = conn.execute("SELECT * FROM employees WHERE id = ?", (employee_id,)).fetchone()

        # Eliminar imágenes biométricas locales si existen
        removed_files = []
        if self.dataset_dir.exists():
            slug = emp["full_name"].lower().replace(" ", "_")
            for p in self.dataset_dir.iterdir():
                if p.is_file() and (slug in p.stem.lower() or emp["code"].lower() in p.stem.lower()):
                    try:
                        p.unlink()
                        removed_files.append(p.name)
                    except OSError:
                        pass

        self.append_audit(
            actor_email=actor_email,
            actor_role=actor_role,
            action="BIOMETRIC_CONSENT_REVOKED",
            target_type="employee",
            target_id=str(employee_id),
            details={"reason": reason, "removed_files": removed_files},
        )
        return {
            **dict(row),
            "is_active": bool(row["is_active"]),
            "biometric_consent_signed": bool(row["biometric_consent_signed"]),
            "removed_files": removed_files,
        }

    # --- Android Edge Nodes ---

    def upsert_camera_node(
        self,
        node_id: str,
        label: str,
        door_zone: str,
        stream_url: str,
        health_url: str,
        api_key: str = "",
    ) -> Dict[str, Any]:
        now = _utc_now()
        key_hash = hash_api_key(api_key) if api_key.strip() else ""
        with self._lock, self._connect() as conn:
            existing = conn.execute("SELECT node_id FROM camera_nodes WHERE node_id = ?", (node_id,)).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE camera_nodes
                    SET label = ?, door_zone = ?, stream_url = ?, health_url = ?,
                        api_key_hash = COALESCE(NULLIF(?, ''), api_key_hash), last_seen_at = ?
                    WHERE node_id = ?
                    """,
                    (label, door_zone, stream_url, health_url, key_hash, now, node_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO camera_nodes
                        (node_id, label, door_zone, stream_url, health_url, api_key_hash, status, battery_pct, fps, lens_facing, last_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'ONLINE', 100, 15.0, 'back', ?)
                    """,
                    (node_id, label, door_zone, stream_url, health_url, key_hash, now),
                )
            row = conn.execute("SELECT * FROM camera_nodes WHERE node_id = ?", (node_id,)).fetchone()
        return {k: v for k, v in dict(row).items() if k != "api_key_hash"}

    def record_node_heartbeat(self, node_id: str, battery_pct: int, fps: float, lens_facing: str, status_str: str = "ONLINE") -> Dict[str, Any]:
        now = _utc_now()
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT node_id FROM camera_nodes WHERE node_id = ?", (node_id,)).fetchone()
            if not row:
                raise KeyError("Nodo cámara no registrado")
            conn.execute(
                """
                UPDATE camera_nodes
                SET battery_pct = ?, fps = ?, lens_facing = ?, status = ?, last_seen_at = ?
                WHERE node_id = ?
                """,
                (battery_pct, fps, lens_facing, status_str, now, node_id),
            )
            updated = conn.execute("SELECT * FROM camera_nodes WHERE node_id = ?", (node_id,)).fetchone()
        return {k: v for k, v in dict(updated).items() if k != "api_key_hash"}

    def list_camera_nodes(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM camera_nodes ORDER BY node_id ASC").fetchall()
        return [{k: v for k, v in dict(r).items() if k != "api_key_hash"} for r in rows]

    # --- Biometric Punch, Anti-Spoofing EAR & Justifications ---

    def record_biometric_punch(
        self,
        employee_id: int,
        camera_node_id: str = "puerta-principal",
        door_zone: str = "Puerta Principal",
        liveness_ear: float = 0.30,
        confidence: float = 0.94,
        direction: Optional[str] = None,
        timestamp_dt: Optional[datetime] = None,
        bypass_cooldown: bool = False,
    ) -> Dict[str, Any]:
        now_dt = timestamp_dt or datetime.now()
        event_date = now_dt.strftime("%Y-%m-%d")
        event_time = now_dt.strftime("%H:%M:%S")
        event_iso = now_dt.isoformat()

        with self._lock, self._connect() as conn:
            emp = conn.execute(
                """
                SELECT e.*, s.start_time AS shift_start, s.end_time AS shift_end, s.tolerance_min
                FROM employees e JOIN shifts s ON s.id = e.shift_id
                WHERE e.id = ?
                """,
                (employee_id,),
            ).fetchone()
            if not emp:
                raise KeyError("Empleado no encontrado")
            if not emp["is_active"] or not emp["biometric_consent_signed"] or emp["template_status"] == "REVOKED":
                raise PermissionError("Empleado sin consentimiento biométrico vigente o revocado (Derecho al Olvido).")

            # 1. Anti-Spoofing EAR gate
            if liveness_ear < self.ear_threshold:
                cur_alert = conn.execute(
                    """
                    INSERT INTO spoof_alerts
                        (camera_node_id, door_zone, suspected_name, ear_score, ear_threshold, confidence, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'OPEN', ?)
                    """,
                    (camera_node_id, door_zone, emp["full_name"], round(liveness_ear, 3), self.ear_threshold, round(confidence, 3), _utc_now()),
                )
                alert = dict(conn.execute("SELECT * FROM spoof_alerts WHERE id = ?", (cur_alert.lastrowid,)).fetchone())
                conn.execute(
                    """
                    INSERT INTO audit_logs (actor_email, actor_role, action, target_type, target_id, details_json, created_at)
                    VALUES (?, 'system', 'SPOOF_BLOCKED', 'spoof_alert', ?, ?, ?)
                    """,
                    (
                        camera_node_id,
                        str(alert["id"]),
                        json.dumps({"employee_id": employee_id, "ear_score": liveness_ear}, ensure_ascii=False),
                        _utc_now(),
                    ),
                )
                return {"accepted": False, "spoof_blocked": True, "reason": "Liveness EAR bajo (posible foto/pantalla)", "alert": alert}

            # 2. Cooldown anti-duplicados
            last_ev = conn.execute(
                "SELECT * FROM attendance_events WHERE employee_id = ? AND event_date = ? ORDER BY id DESC LIMIT 1",
                (employee_id, event_date),
            ).fetchone()
            if last_ev and not bypass_cooldown:
                prev_dt = datetime.strptime(f"{last_ev['event_date']} {last_ev['event_time']}", "%Y-%m-%d %H:%M:%S")
                diff = abs((now_dt.replace(tzinfo=None) - prev_dt).total_seconds())
                if diff < self.cooldown_seconds:
                    return {
                        "accepted": False,
                        "cooldown_blocked": True,
                        "reason": f"Cooldown activo ({int(self.cooldown_seconds - diff)}s restantes)",
                    }

            resolved_dir = direction or ("OUT" if (last_ev and last_ev["direction"] == "IN") else "IN")
            late_minutes = 0
            ev_status = "ON_TIME"

            if resolved_dir == "IN":
                punch_min = now_dt.hour * 60 + now_dt.minute
                shift_start_min = _parse_hhmm(emp["shift_start"])
                if punch_min > shift_start_min + int(emp["tolerance_min"]):
                    late_minutes = punch_min - shift_start_min
                    ev_status = "LATE"

            cur = conn.execute(
                """
                INSERT INTO attendance_events
                    (employee_id, employee_name, department, camera_node_id, door_zone, direction, status, late_minutes, liveness_ear, confidence, event_date, event_time, event_iso)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    emp["id"],
                    emp["full_name"],
                    emp["department"],
                    camera_node_id,
                    door_zone,
                    resolved_dir,
                    ev_status,
                    late_minutes,
                    round(liveness_ear, 3),
                    round(confidence, 3),
                    event_date,
                    event_time,
                    event_iso,
                ),
            )
            ev = dict(conn.execute("SELECT * FROM attendance_events WHERE id = ?", (cur.lastrowid,)).fetchone())
        return {"accepted": True, "spoof_blocked": False, "event": ev}

    def list_attendance(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM attendance_events ORDER BY event_date DESC, event_time DESC, id DESC LIMIT ?",
                (max(1, min(500, limit)),),
            ).fetchall()
        return [dict(r) for r in rows]

    def justify_event(
        self,
        event_id: int,
        category: str,
        reason: str,
        actor_email: str,
        actor_role: str,
    ) -> Dict[str, Any]:
        if category not in JUSTIFICATION_CATEGORIES:
            raise ValueError(f"Categoría inválida. Permitidas: {', '.join(JUSTIFICATION_CATEGORIES)}")
        if len(reason.strip()) < 4:
            raise ValueError("Motivo de justificación obligatorio (mínimo 4 caracteres).")
        now = _utc_now()
        with self._lock, self._connect() as conn:
            ev = conn.execute("SELECT * FROM attendance_events WHERE id = ?", (event_id,)).fetchone()
            if not ev:
                raise KeyError("Evento de asistencia no encontrado")
            conn.execute(
                """
                UPDATE attendance_events
                SET status = 'JUSTIFIED',
                    justification_category = ?,
                    justification_reason = ?,
                    justified_by = ?,
                    justified_at = ?
                WHERE id = ?
                """,
                (category, reason.strip(), actor_email, now, event_id),
            )
            updated = dict(conn.execute("SELECT * FROM attendance_events WHERE id = ?", (event_id,)).fetchone())
        self.append_audit(
            actor_email=actor_email,
            actor_role=actor_role,
            action="ATTENDANCE_JUSTIFIED",
            target_type="attendance_event",
            target_id=str(event_id),
            details={"category": category, "reason": reason.strip()},
        )
        return updated

    # --- Spoof Alerts ---

    def list_spoof_alerts(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM spoof_alerts ORDER BY id DESC LIMIT 100").fetchall()
        return [dict(r) for r in rows]

    def review_spoof_alert(self, alert_id: int, note: str, actor_email: str, actor_role: str) -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM spoof_alerts WHERE id = ?", (alert_id,)).fetchone()
            if not row:
                raise KeyError("Alerta no encontrada")
            conn.execute(
                "UPDATE spoof_alerts SET status = 'REVIEWED', reviewed_by = ?, review_note = ? WHERE id = ?",
                (actor_email, note.strip(), alert_id),
            )
            updated = dict(conn.execute("SELECT * FROM spoof_alerts WHERE id = ?", (alert_id,)).fetchone())
        self.append_audit(
            actor_email=actor_email,
            actor_role=actor_role,
            action="SPOOF_ALERT_REVIEWED",
            target_type="spoof_alert",
            target_id=str(alert_id),
            details={"note": note.strip()},
        )
        return updated

    # --- Live Occupancy (Evacuation Roster) & Pre-Payroll Engine ---

    def get_live_occupancy(self, target_date: Optional[str] = None) -> Dict[str, Any]:
        day = target_date or datetime.now().strftime("%Y-%m-%d")
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM attendance_events
                WHERE event_date = ?
                ORDER BY event_time ASC, id ASC
                """,
                (day,),
            ).fetchall()
        latest_by_emp: Dict[int, sqlite3.Row] = {}
        for r in rows:
            latest_by_emp[r["employee_id"]] = r

        inside = [
            {
                "employee_id": r["employee_id"],
                "employee_name": r["employee_name"],
                "department": r["department"],
                "door_zone": r["door_zone"],
                "camera_node_id": r["camera_node_id"],
                "entered_at": r["event_time"],
                "status": r["status"],
            }
            for r in latest_by_emp.values()
            if r["direction"] == "IN"
        ]
        by_zone: Dict[str, int] = {}
        for person in inside:
            by_zone[person["door_zone"]] = by_zone.get(person["door_zone"], 0) + 1

        return {"date": day, "total_inside": len(inside), "by_zone": by_zone, "roster": inside}

    def compute_payroll_summary(self) -> List[Dict[str, Any]]:
        employees = self.list_employees()
        with self._connect() as conn:
            shifts = {s["id"]: s for s in conn.execute("SELECT * FROM shifts").fetchall()}
            events = [dict(r) for r in conn.execute("SELECT * FROM attendance_events ORDER BY event_date ASC, event_time ASC, id ASC").fetchall()]

        summary: List[Dict[str, Any]] = []
        for emp in employees:
            shift = shifts.get(emp["shift_id"])
            overtime_thresh = int(shift["overtime_after_min"]) if shift else 480
            emp_events = [e for e in events if e["employee_id"] == emp["id"]]
            by_day: Dict[str, List[Dict[str, Any]]] = {}
            for ev in emp_events:
                by_day.setdefault(ev["event_date"], []).append(ev)

            worked_minutes = 0
            overtime_minutes = 0
            late_minutes = 0
            justified_count = 0
            total_in = 0
            on_time_or_justified = 0

            for day_evs in by_day.values():
                open_in_min: Optional[int] = None
                day_worked = 0
                for ev in day_evs:
                    ev_min = _parse_hhmm(ev["event_time"][:5])
                    if ev["direction"] == "IN":
                        total_in += 1
                        if ev["status"] == "LATE":
                            late_minutes += int(ev["late_minutes"])
                        elif ev["status"] == "JUSTIFIED":
                            justified_count += 1
                            on_time_or_justified += 1
                        else:
                            on_time_or_justified += 1
                        if open_in_min is None:
                            open_in_min = ev_min
                    elif ev["direction"] == "OUT" and open_in_min is not None:
                        delta = max(0, ev_min - open_in_min)
                        day_worked += delta
                        open_in_min = None
                worked_minutes += day_worked
                if day_worked > overtime_thresh:
                    overtime_minutes += day_worked - overtime_thresh

            punctuality_pct = round((on_time_or_justified / total_in) * 100.0, 1) if total_in else 100.0
            summary.append(
                {
                    "employee_id": emp["id"],
                    "code": emp["code"],
                    "full_name": emp["full_name"],
                    "department": emp["department"],
                    "shift_name": emp["shift_name"],
                    "days_present": len(by_day),
                    "worked_minutes": worked_minutes,
                    "overtime_minutes": overtime_minutes,
                    "late_minutes": late_minutes,
                    "justified_count": justified_count,
                    "punctuality_pct": punctuality_pct,
                }
            )
        return summary
