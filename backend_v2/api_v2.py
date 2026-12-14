"""API REST FastAPI v2 para BioGate IoT Attendance (RBAC, Turnos, Anti-Spoofing EAR, Aforo y Pre-Nómina)."""

import csv
import importlib.util
import io
import os
from typing import Any, Dict, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend_v2.auth_rbac import ROLE_LABELS, create_access_token, make_auth_dependencies
from backend_v2.store_v2 import BioGateStore, JUSTIFICATION_CATEGORIES


class LoginRequest(BaseModel):
    email: str
    password: str


class CreateShiftRequest(BaseModel):
    name: str
    start_time: str
    end_time: str
    tolerance_min: int = 10
    overtime_after_min: int = 480


class CreateEmployeeRequest(BaseModel):
    code: str
    full_name: str
    department: str
    shift_id: int
    biometric_consent_signed: bool = False
    consent_version: str = "v2.0"


class RevokeConsentRequest(BaseModel):
    reason: str = "Solicitud del titular"


class RegisterNodeRequest(BaseModel):
    node_id: str
    label: str
    door_zone: str
    stream_url: str
    health_url: str
    api_key: str = ""


class HeartbeatRequest(BaseModel):
    battery_pct: int = 100
    fps: float = 15.0
    lens_facing: str = "back"
    status: str = "ONLINE"


class BiometricPunchRequest(BaseModel):
    employee_id: int
    camera_node_id: str = "puerta-principal"
    door_zone: str = "Puerta Principal"
    liveness_ear: float = 0.30
    confidence: float = 0.94
    direction: Optional[str] = None
    bypass_cooldown: bool = False


class JustifyEventRequest(BaseModel):
    category: str
    reason: str = Field(min_length=4)


class ReviewAlertRequest(BaseModel):
    note: str = Field(min_length=3)


class CreateUserRequest(BaseModel):
    email: str
    full_name: str
    role: str
    password: str = Field(min_length=6)


def create_biogate_app(store: Optional[BioGateStore] = None) -> FastAPI:
    active_store = store or BioGateStore()
    app = FastAPI(title="BioGate IoT Attendance v2.0", version="2.0.0")

    cors_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=(cors_origins != ["*"]),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    get_current_user, require_roles = make_auth_dependencies(active_store.get_user_by_email)

    # --- Públicos & Kiosko ---

    @app.get("/api/v2/health")
    async def health_v2():
        deps = {
            mod: bool(importlib.util.find_spec(mod))
            for mod in ("cv2", "face_recognition", "flask", "firebase_admin", "fastapi")
        }
        return {
            "status": "ok",
            "service": "BioGate IoT Attendance v2.0",
            "db_path": str(active_store.db_path),
            "capabilities": deps,
        }

    @app.post("/api/v2/auth/login")
    async def login_v2(req: LoginRequest):
        user = active_store.authenticate_user(req.email, req.password)
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales inválidas")
        token = create_access_token(
            subject=user["email"],
            role=user["role"],
            user_id=user["id"],
            full_name=user["full_name"],
        )
        active_store.append_audit(user["email"], user["role"], "USER_LOGIN", "user", user["email"])
        return {"access_token": token, "token_type": "bearer", "user": user}

    @app.get("/api/v2/kiosk/status")
    async def kiosk_status_v2():
        occ = active_store.get_live_occupancy()
        nodes = active_store.list_camera_nodes()
        latest_events = active_store.list_attendance(limit=3)
        masked_recent = [
            {
                "door_zone": e["door_zone"],
                "direction": e["direction"],
                "status": e["status"],
                "event_time": e["event_time"],
                "liveness_ear": e["liveness_ear"],
            }
            for e in latest_events
        ]
        return {
            "total_inside": occ["total_inside"],
            "active_nodes": len([n for n in nodes if n["status"] == "ONLINE"]),
            "recent_masked_events": masked_recent,
        }

    @app.post("/api/v2/kiosk/punch")
    async def kiosk_punch_v2(
        req: BiometricPunchRequest,
        x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    ):
        expected_key = os.getenv("ENROLLMENT_API_KEY", "").strip()
        if expected_key and (not x_api_key or x_api_key.strip() != expected_key):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="X-API-Key inválida para nodo de puerta")
        try:
            return active_store.record_biometric_punch(
                employee_id=req.employee_id,
                camera_node_id=req.camera_node_id,
                door_zone=req.door_zone,
                liveness_ear=req.liveness_ear,
                confidence=req.confidence,
                direction=req.direction,
                bypass_cooldown=req.bypass_cooldown,
            )
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err
        except PermissionError as err:
            raise HTTPException(status_code=403, detail=str(err)) from err

    # --- Sesión actual & Aforo ---

    @app.get("/api/v2/auth/me")
    async def me_v2(current_user: Dict[str, Any] = Depends(get_current_user)):
        return current_user

    @app.get("/api/v2/occupancy")
    async def occupancy_v2(
        date: Optional[str] = Query(default=None),
        _: Dict[str, Any] = Depends(get_current_user),
    ):
        return active_store.get_live_occupancy(target_date=date)

    # --- Nodos Cámara Android & Alertas Anti-Spoofing ---

    @app.get("/api/v2/nodes")
    async def list_nodes_v2(_: Dict[str, Any] = Depends(get_current_user)):
        return {"nodes": active_store.list_camera_nodes()}

    @app.post("/api/v2/nodes")
    async def register_node_v2(
        req: RegisterNodeRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "operador")),
    ):
        node = active_store.upsert_camera_node(
            node_id=req.node_id,
            label=req.label,
            door_zone=req.door_zone,
            stream_url=req.stream_url,
            health_url=req.health_url,
            api_key=req.api_key,
        )
        active_store.append_audit(current_user["email"], current_user["role"], "NODE_REGISTERED", "camera_node", req.node_id)
        return node

    @app.post("/api/v2/nodes/{node_id}/heartbeat")
    async def heartbeat_node_v2(
        node_id: str,
        req: HeartbeatRequest,
        _: Dict[str, Any] = Depends(require_roles("admin", "operador")),
    ):
        try:
            return active_store.record_node_heartbeat(
                node_id=node_id,
                battery_pct=req.battery_pct,
                fps=req.fps,
                lens_facing=req.lens_facing,
                status_str=req.status,
            )
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err

    @app.get("/api/v2/spoof-alerts")
    async def list_spoof_alerts_v2(_: Dict[str, Any] = Depends(get_current_user)):
        return {"alerts": active_store.list_spoof_alerts()}

    @app.post("/api/v2/spoof-alerts/{alert_id}/review")
    async def review_spoof_alert_v2(
        alert_id: int,
        req: ReviewAlertRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "operador")),
    ):
        try:
            return active_store.review_spoof_alert(alert_id, req.note, current_user["email"], current_user["role"])
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err

    # --- Empleados, Consentimiento Biométrico & Turnos ---

    @app.get("/api/v2/employees")
    async def list_employees_v2(_: Dict[str, Any] = Depends(get_current_user)):
        return {"employees": active_store.list_employees()}

    @app.post("/api/v2/employees")
    async def create_employee_v2(
        req: CreateEmployeeRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "rrhh", "operador")),
    ):
        try:
            emp = active_store.create_employee(
                code=req.code,
                full_name=req.full_name,
                department=req.department,
                shift_id=req.shift_id,
                biometric_consent_signed=req.biometric_consent_signed,
                consent_version=req.consent_version,
            )
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
        active_store.append_audit(current_user["email"], current_user["role"], "EMPLOYEE_ENROLLED", "employee", str(emp["id"]))
        return emp

    @app.post("/api/v2/employees/{emp_id}/revoke-biometrics")
    async def revoke_biometrics_v2(
        emp_id: int,
        req: RevokeConsentRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "rrhh")),
    ):
        try:
            return active_store.revoke_biometric_consent(emp_id, current_user["email"], current_user["role"], req.reason)
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err

    @app.get("/api/v2/shifts")
    async def list_shifts_v2(_: Dict[str, Any] = Depends(get_current_user)):
        return {"shifts": active_store.list_shifts()}

    @app.post("/api/v2/shifts")
    async def create_shift_v2(
        req: CreateShiftRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "rrhh")),
    ):
        shift = active_store.create_shift(req.name, req.start_time, req.end_time, req.tolerance_min, req.overtime_after_min)
        active_store.append_audit(current_user["email"], current_user["role"], "SHIFT_CREATED", "shift", str(shift["id"]))
        return shift

    # --- Asistencia, Justificaciones RRHH y Pre-Nómina ---

    @app.get("/api/v2/attendance")
    async def list_attendance_v2(
        limit: int = Query(default=100, ge=1, le=500),
        _: Dict[str, Any] = Depends(get_current_user),
    ):
        return {
            "events": active_store.list_attendance(limit=limit),
            "justification_categories": JUSTIFICATION_CATEGORIES,
        }

    @app.post("/api/v2/attendance/{event_id}/justify")
    async def justify_attendance_v2(
        event_id: int,
        req: JustifyEventRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin", "rrhh")),
    ):
        try:
            return active_store.justify_event(
                event_id=event_id,
                category=req.category,
                reason=req.reason,
                actor_email=current_user["email"],
                actor_role=current_user["role"],
            )
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

    @app.get("/api/v2/reports/payroll")
    async def payroll_report_v2(
        format: str = Query(default="json"),
        _: Dict[str, Any] = Depends(require_roles("admin", "rrhh")),
    ):
        rows = active_store.compute_payroll_summary()
        if format.lower() == "csv":
            buf = io.StringIO()
            writer = csv.DictWriter(
                buf,
                fieldnames=[
                    "employee_id",
                    "code",
                    "full_name",
                    "department",
                    "shift_name",
                    "days_present",
                    "worked_minutes",
                    "overtime_minutes",
                    "late_minutes",
                    "justified_count",
                    "punctuality_pct",
                ],
            )
            writer.writeheader()
            writer.writerows(rows)
            return Response(
                content=buf.getvalue(),
                media_type="text/csv",
                headers={"Content-Disposition": "attachment; filename=biogate_payroll.csv"},
            )
        return {"rows": rows}

    # --- Administración RBAC ---

    @app.get("/api/v2/admin/users")
    async def list_users_v2(_: Dict[str, Any] = Depends(require_roles("admin"))):
        return {"users": active_store.list_users(), "roles": ROLE_LABELS}

    @app.post("/api/v2/admin/users")
    async def create_user_v2(
        req: CreateUserRequest,
        current_user: Dict[str, Any] = Depends(require_roles("admin")),
    ):
        try:
            created = active_store.create_user(req.email, req.full_name, req.role, req.password)
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
        active_store.append_audit(current_user["email"], current_user["role"], "USER_CREATED", "user", created["email"])
        return created

    @app.get("/api/v2/admin/audit-logs")
    async def audit_logs_v2(
        limit: int = Query(default=100, ge=1, le=500),
        _: Dict[str, Any] = Depends(require_roles("admin")),
    ):
        return {"entries": active_store.list_audit_logs(limit=limit)}

    return app


app = create_biogate_app()
