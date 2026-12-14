"""Pruebas integrales BioGate v2: RBAC, Turnos/Justificaciones, Anti-Spoofing EAR, Aforo, Pre-Nómina y Derecho al Olvido."""

from datetime import datetime
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from backend_v2.api_v2 import create_biogate_app  # noqa: E402
from backend_v2.store_v2 import BioGateStore  # noqa: E402


class TestBioGateV2(unittest.TestCase):
    def _setup_client(self, tmp_path: Path):
        dataset_dir = tmp_path / "dataset"
        dataset_dir.mkdir(parents=True, exist_ok=True)
        store = BioGateStore(db_path=tmp_path / "biogate_test.db", dataset_dir=dataset_dir)
        client = TestClient(create_biogate_app(store=store))
        return client, store, dataset_dir

    def _login(self, client: TestClient, email: str, password: str) -> str:
        res = client.post("/api/v2/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()["access_token"]

    def test_rbac_matrix_enforced(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            client, _store, _ = self._setup_client(Path(tmp))
            self.assertEqual(client.get("/api/v2/employees").status_code, 401)

            h_admin = {"Authorization": f"Bearer {self._login(client, 'admin@biogate.local', 'Admin2026!')}"}
            h_rrhh = {"Authorization": f"Bearer {self._login(client, 'rrhh@biogate.local', 'Rrhh2026!')}"}
            h_guard = {"Authorization": f"Bearer {self._login(client, 'guardia@biogate.local', 'Guardia2026!')}"}

            # Guardia NO puede crear turnos, justificar, ver nómina ni ver audit-logs
            self.assertEqual(
                client.post(
                    "/api/v2/shifts",
                    json={"name": "Extra", "start_time": "09:00", "end_time": "18:00"},
                    headers=h_guard,
                ).status_code,
                403,
            )
            self.assertEqual(client.get("/api/v2/reports/payroll", headers=h_guard).status_code, 403)
            self.assertEqual(client.get("/api/v2/admin/audit-logs", headers=h_guard).status_code, 403)

            # RRHH NO puede gestionar usuarios/audit-logs ni registrar nodos cámara
            self.assertEqual(client.get("/api/v2/admin/users", headers=h_rrhh).status_code, 403)
            self.assertEqual(client.get("/api/v2/admin/audit-logs", headers=h_rrhh).status_code, 403)
            self.assertEqual(
                client.post(
                    "/api/v2/nodes",
                    json={
                        "node_id": "cam-01",
                        "label": "Cam 1",
                        "door_zone": "Puerta A",
                        "stream_url": "http://10.0.0.5:8080/video",
                        "health_url": "http://10.0.0.5:8080/health",
                    },
                    headers=h_rrhh,
                ).status_code,
                403,
            )

            # Admin SÍ tiene acceso completo
            self.assertEqual(client.get("/api/v2/admin/users", headers=h_admin).status_code, 200)
            self.assertEqual(client.get("/api/v2/reports/payroll", headers=h_admin).status_code, 200)

    def test_five_commercial_features_end_to_end(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_path = Path(tmp)
            client, store, dataset_dir = self._setup_client(tmp_path)
            h_rrhh = {"Authorization": f"Bearer {self._login(client, 'rrhh@biogate.local', 'Rrhh2026!')}"}
            h_guard = {"Authorization": f"Bearer {self._login(client, 'guardia@biogate.local', 'Guardia2026!')}"}

            # 5a. Consentimiento obligatorio al enrolar
            r_no_consent = client.post(
                "/api/v2/employees",
                json={
                    "code": "EMP-01",
                    "full_name": "Elena Vargas",
                    "department": "Ingeniería",
                    "shift_id": 1,
                    "biometric_consent_signed": False,
                },
                headers=h_guard,
            )
            self.assertEqual(r_no_consent.status_code, 400)

            r_emp = client.post(
                "/api/v2/employees",
                json={
                    "code": "EMP-01",
                    "full_name": "Elena Vargas",
                    "department": "Ingeniería",
                    "shift_id": 1,  # 08:30, tolerancia 10m
                    "biometric_consent_signed": True,
                },
                headers=h_guard,
            )
            self.assertEqual(r_emp.status_code, 200)
            emp_id = r_emp.json()["id"]
            (dataset_dir / "elena_vargas.jpg").write_bytes(b"fake-jpeg")

            # Registrar nodo Android Edge y heartbeat
            self.assertEqual(
                client.post(
                    "/api/v2/nodes",
                    json={
                        "node_id": "puerta-principal",
                        "label": "Android Moto G",
                        "door_zone": "Hall Central",
                        "stream_url": "http://192.168.1.50:8080/video",
                        "health_url": "http://192.168.1.50:8080/health",
                    },
                    headers=h_guard,
                ).status_code,
                200,
            )
            self.assertEqual(
                client.post(
                    "/api/v2/nodes/puerta-principal/heartbeat",
                    json={"battery_pct": 89, "fps": 14.8, "lens_facing": "front"},
                    headers=h_guard,
                ).status_code,
                200,
            )

            # 2. Anti-Spoofing EAR bloquea foto (ear=0.11 < 0.21) y genera alerta
            spoof = store.record_biometric_punch(
                employee_id=emp_id,
                camera_node_id="puerta-principal",
                door_zone="Hall Central",
                liveness_ear=0.11,
                timestamp_dt=datetime(2026, 12, 13, 8, 25, 0),
            )
            self.assertFalse(spoof["accepted"])
            self.assertTrue(spoof["spoof_blocked"])
            alerts = client.get("/api/v2/spoof-alerts", headers=h_guard).json()["alerts"]
            self.assertEqual(len(alerts), 1)
            self.assertEqual(alerts[0]["status"], "OPEN")
            r_rev = client.post(
                f"/api/v2/spoof-alerts/{alerts[0]['id']}/review",
                json={"note": "Verificado en cámara: intento con fotografía impresa."},
                headers=h_guard,
            )
            self.assertEqual(r_rev.json()["status"], "REVIEWED")

            # 1 & 3. Entrada con tardanza (08:52 vs 08:30+10m -> LATE 22 min) y entra en aforo en vivo
            punch_in = store.record_biometric_punch(
                employee_id=emp_id,
                camera_node_id="puerta-principal",
                door_zone="Hall Central",
                liveness_ear=0.31,
                timestamp_dt=datetime(2026, 12, 13, 8, 52, 0),
            )
            self.assertTrue(punch_in["accepted"])
            self.assertEqual(punch_in["event"]["direction"], "IN")
            self.assertEqual(punch_in["event"]["status"], "LATE")
            self.assertEqual(punch_in["event"]["late_minutes"], 22)

            occ_inside = store.get_live_occupancy(target_date="2026-12-13")
            self.assertEqual(occ_inside["total_inside"], 1)

            # 1b. Guardia no puede justificar (403); RRHH sí justifica (LATE -> JUSTIFIED)
            ev_id = punch_in["event"]["id"]
            self.assertEqual(
                client.post(
                    f"/api/v2/attendance/{ev_id}/justify",
                    json={"category": "Certificado Médico", "reason": "Consulta médica temprana"},
                    headers=h_guard,
                ).status_code,
                403,
            )
            r_just = client.post(
                f"/api/v2/attendance/{ev_id}/justify",
                json={"category": "Certificado Médico", "reason": "Consulta médica temprana"},
                headers=h_rrhh,
            )
            self.assertEqual(r_just.status_code, 200)
            self.assertEqual(r_just.json()["status"], "JUSTIFIED")

            # 4. Salida con horas extra (08:52 -> 18:02 = 550 min => 70 min extra > 480)
            punch_out = store.record_biometric_punch(
                employee_id=emp_id,
                camera_node_id="puerta-principal",
                door_zone="Hall Central",
                liveness_ear=0.30,
                direction="OUT",
                timestamp_dt=datetime(2026, 12, 13, 18, 2, 0),
                bypass_cooldown=True,
            )
            self.assertTrue(punch_out["accepted"])
            self.assertEqual(store.get_live_occupancy(target_date="2026-12-13")["total_inside"], 0)

            payroll = client.get("/api/v2/reports/payroll", headers=h_rrhh).json()["rows"][0]
            self.assertEqual(payroll["worked_minutes"], 550)
            self.assertEqual(payroll["overtime_minutes"], 70)
            self.assertEqual(payroll["late_minutes"], 0)  # Tardanza justificada no descuenta
            self.assertEqual(payroll["justified_count"], 1)

            r_csv = client.get("/api/v2/reports/payroll?format=csv", headers=h_rrhh)
            self.assertEqual(r_csv.status_code, 200)
            self.assertIn("EMP-01,Elena Vargas", r_csv.text)

            # 5b. Derecho al Olvido: revocar biometría borra foto y bloquea futuros fichajes faciales
            r_revoke = client.post(
                f"/api/v2/employees/{emp_id}/revoke-biometrics",
                json={"reason": "Fin de contrato"},
                headers=h_rrhh,
            )
            self.assertEqual(r_revoke.status_code, 200)
            self.assertEqual(r_revoke.json()["template_status"], "REVOKED")
            self.assertFalse((dataset_dir / "elena_vargas.jpg").exists())
            r_blocked = client.post(
                "/api/v2/kiosk/punch",
                json={"employee_id": emp_id, "liveness_ear": 0.30},
            )
            self.assertEqual(r_blocked.status_code, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
