"""Pruebas unitarias para el sistema de asistencia facial IoT."""

import gc
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config  # noqa: E402
from db_manager import Database  # noqa: E402
import firebase_manager  # noqa: E402
from main_vision import HAS_FLASK, VisionAttendanceSystem, calcular_ear  # noqa: E402


class TestAttendanceCore(unittest.TestCase):
    def test_database_cooldown_and_deletion(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            test_db = Database(db_path=Path(tmpdir) / "test.db", cooldown_seconds=300)
            ok1, _ = test_db.registrar_asistencia("Ana Perez")
            self.assertTrue(ok1)

            # Registro inmediato debe bloquearse por cooldown
            ok2, msg2 = test_db.registrar_asistencia("Ana Perez")
            self.assertFalse(ok2)
            self.assertIn("COOLDOWN", msg2)

            ok_del, rows_deleted, _ = test_db.eliminar_persona("Ana Perez")
            self.assertTrue(ok_del)
            self.assertEqual(rows_deleted, 1)
            del test_db
            gc.collect()

    def test_firebase_cloud_no_duplicate_local_write(self):
        with patch.object(firebase_manager.db, "registrar_asistencia") as mock_local:
            fm = firebase_manager.FirebaseManager(key_path=Path("nonexistent_key.json"))
            ok, _, _ = fm.registrar_asistencia_cloud("Luis", save_local=False)
            self.assertTrue(ok)
            mock_local.assert_not_called()

    def test_ear_open_closed_and_degenerate(self):
        open_eye = [(0.0, 0.0), (1.0, 1.0), (2.0, 1.0), (3.0, 0.0), (2.0, -1.0), (1.0, -1.0)]
        closed_eye = [(0.0, 0.0), (1.0, 0.1), (2.0, 0.1), (3.0, 0.0), (2.0, -0.1), (1.0, -0.1)]
        degenerate = [(0.0, 0.0)] * 6

        self.assertGreater(calcular_ear(open_eye), 0.30)
        self.assertLess(calcular_ear(closed_eye), 0.15)
        self.assertEqual(calcular_ear(degenerate), 0.0)

    def test_flask_api_key_protection(self):
        if not HAS_FLASK:
            self.skipTest("Flask no instalado en este entorno")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            test_db = Database(db_path=Path(tmpdir) / "flask_test.db")
            vis = VisionAttendanceSystem(
                camera_source="0",
                dataset_dir=Path(tmpdir) / "empty_dataset",
                database=test_db,
                start_server=False,
            )
            flask_app = vis._crear_app_flask()
            client = flask_app.test_client()

            orig_key = config.ENROLLMENT_API_KEY
            try:
                config.ENROLLMENT_API_KEY = "super-secret-iot-key"
                r_unauth = client.post("/register", data={"name": "Luis"})
                self.assertEqual(r_unauth.status_code, 401)

                r_wrong = client.delete("/delete", data={"name": "Luis"}, headers={"X-API-Key": "wrong"})
                self.assertEqual(r_wrong.status_code, 401)

                # Con cabecera válida pasa autenticación y valida campos faltantes (400)
                r_auth = client.post("/register", data={"name": "Luis"}, headers={"X-API-Key": "super-secret-iot-key"})
                self.assertEqual(r_auth.status_code, 400)
            finally:
                config.ENROLLMENT_API_KEY = orig_key


if __name__ == "__main__":
    unittest.main(verbosity=2)
