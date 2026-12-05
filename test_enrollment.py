"""
Prueba Unitaria y de Integración para el Servidor de Enrolamiento Dinámico (Flask)
"""
import io
import sys
import time
import requests
import numpy as np
import cv2
from pathlib import Path

# Forzar flush inmediato de stdout
sys.stdout.reconfigure(line_buffering=True)

import config
from main_vision import VisionAttendanceSystem, HAS_FACE_RECOGNITION, HAS_FLASK

def test_flask_server_enrollment():
    print("\n" + "=" * 65)
    print("  INICIANDO PRUEBAS DEL SERVIDOR DE ENROLAMIENTO DINÁMICO")
    print("=" * 65)
    
    if not HAS_FACE_RECOGNITION:
        print("[!] ERROR: face_recognition no disponible. Abortando prueba.")
        return False
        
    if not HAS_FLASK:
        print("[!] ERROR: Flask no disponible. Abortando prueba.")
        return False

    # 1. Instanciar sistema con servidor Flask en puerto de prueba 5055
    test_port = 5055
    print(f"[*] Levantando VisionAttendanceSystem en puerto de prueba {test_port}...")
    sistema = VisionAttendanceSystem(
        camera_source=0,
        start_server=True,
        flask_host="127.0.0.1",
        flask_port=test_port,
    )
    
    # Esperar 1 segundo para que el hilo Flask esté listo
    time.sleep(1.0)
    base_url = f"http://127.0.0.1:{test_port}"
    
    # 2. Probar GET /status
    print("\n[*] Prueba 1: GET /status")
    r = requests.get(f"{base_url}/status", timeout=3)
    print(f"    Status: {r.status_code}, Response: {r.json()}")
    assert r.status_code == 200
    assert "users" in r.json()
    total_inicial = r.json()["total_users"]
    
    # 3. Probar POST /register sin parámetros (debe fallar 400)
    print("\n[*] Prueba 2: POST /register sin parámetros (Error 400 esperado)")
    r = requests.post(f"{base_url}/register", timeout=3)
    print(f"    Status: {r.status_code}, Response: {r.json()}")
    assert r.status_code == 400
    
    # 4. Probar POST /register con imagen en negro (sin rostro, debe fallar 400)
    print("\n[*] Prueba 3: POST /register con imagen sin rostro (Error 400 esperado)")
    black_img = np.zeros((300, 300, 3), dtype=np.uint8)
    _, img_encoded = cv2.imencode('.jpg', black_img)
    files = {'photo': ('black.jpg', img_encoded.tobytes(), 'image/jpeg')}
    data = {'name': 'Rostro Fantasma'}
    r = requests.post(f"{base_url}/register", data=data, files=files, timeout=5)
    print(f"    Status: {r.status_code}, Response: {r.json()}")
    assert r.status_code == 400
    assert r.json()["status"] == "error"
    
    # 5. Probar POST /register con imagen válida de dataset
    print("\n[*] Prueba 4: POST /register con rostro real (Éxito 200 esperado)")
    valid_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
    sample_images = [f for f in config.DATASET_DIR.iterdir() if f.is_file() and f.suffix.lower() in valid_exts]
    if sample_images:
        sample_face_path = sample_images[0]
        with open(sample_face_path, "rb") as f:
            sample_bytes = f.read()
        
        test_name = "Estudiante Demo Test"
        files = {'photo': ('demo_test.jpg', sample_bytes, 'image/jpeg')}
        data = {'name': test_name}
        r = requests.post(f"{base_url}/register", data=data, files=files, timeout=10)
        print(f"    Status: {r.status_code}, Response: {r.json()}")
        assert r.status_code == 200
        assert r.json()["status"] == "success"
        
        # 6. Verificar actualización en caliente
        print("\n[*] Prueba 5: Verificar que el nuevo usuario está en memoria sin reiniciar")
        r_after = requests.get(f"{base_url}/status", timeout=3)
        users_after = r_after.json()["users"]
        print(f"    Usuarios en memoria ahora: {users_after}")
        assert test_name in users_after

        # 7. Probar eliminación completa (foto + BD + memoria)
        print("\n[*] Prueba 6: Probar eliminación total de usuario (POST /delete)")
        # Insertar registro ficticio en BD para el test
        sistema.db.registrar_asistencia(test_name)
        
        r_del = requests.post(f"{base_url}/delete", data={"name": test_name}, timeout=5)
        print(f"    Status: {r_del.status_code}, Response: {r_del.json()}")
        assert r_del.status_code == 200
        assert r_del.json()["status"] == "success"
        assert r_del.json()["db_records_deleted"] >= 1

        # Verificar que ya no está en status
        r_final = requests.get(f"{base_url}/status", timeout=3)
        users_final = r_final.json()["users"]
        print(f"    Usuarios en memoria tras eliminación: {users_final}")
        assert test_name not in users_final
        
        test_file = config.DATASET_DIR / "estudiante_demo_test.jpg"
        assert not test_file.exists()
        print("    [OK] Verificado: archivo de foto borrado, registros de BD eliminados y memoria limpia.")
    else:
        print("    [!] No se encontró alex.jpg para prueba con rostro.")
        
    print("\n" + "=" * 65)
    print("  >>> TODAS LAS PRUEBAS DE REGISTRO Y ELIMINACIÓN PASARON CON ÉXITO <<<")
    print("=" * 65 + "\n")
    return True

if __name__ == "__main__":
    ok = test_flask_server_enrollment()
    import os
    os._exit(0 if ok else 1)
