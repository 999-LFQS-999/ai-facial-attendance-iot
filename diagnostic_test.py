"""
=============================================================================
SCRIPT DE DIAGNÓSTICO Y PRUEBAS DEL SISTEMA DE ASISTENCIA IOT
=============================================================================
Permite verificar el estado de todas las dependencias, la base de datos,
el dataset de imágenes y la conectividad con la cámara antes de la ejecución.
"""

import sys
import os
import platform
from pathlib import Path
import config
from db_manager import Database


def banner(titulo: str) -> None:
    print("\n" + "=" * 65)
    print(f"  {titulo.upper()}")
    print("=" * 65)


def probar_entorno() -> bool:
    banner("1. Diagnóstico del Entorno de Ejecución")
    print(f"[*] Sistema Operativo : {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"[*] Versión de Python : {sys.version.split()[0]} ({'64-bit' if sys.maxsize > 2**32 else '32-bit'})")
    print(f"[*] Directorio Raíz   : {config.BASE_DIR}")
    return True


def probar_librerias() -> bool:
    banner("2. Verificación de Librerías Instaladas")
    librerias = [
        ("sqlite3", "Gestor de Base de Datos"),
        ("numpy", "Cálculo Matricial"),
        ("cv2", "OpenCV - Procesamiento de Video"),
        ("dlib", "Motor C++ de Visión"),
        ("face_recognition", "Extracción de Encodings Faciales"),
        ("pandas", "Manipulación de Datos"),
        ("streamlit", "Servidor del Dashboard"),
        ("flask", "Servidor de Enrolamiento Dinámico Remoto"),
    ]

    todas_ok = True
    for modulo, desc in librerias:
        try:
            __import__(modulo)
            print(f"  [OK] {modulo:<18} -> {desc}")
        except ImportError:
            print(f"  [FALLO] {modulo:<15} -> NO INSTALADO ({desc})")
            todas_ok = False

    return todas_ok


def probar_base_datos() -> bool:
    banner("3. Prueba de Base de Datos y Cooldown (5 min)")
    try:
        db = Database(config.DB_PATH)
        
        # Prueba inserción
        ok1, msg1 = db.registrar_asistencia("Prueba_Usuario")
        print(f"  [>] Registro 1: {msg1}")
        
        # Prueba cooldown
        ok2, msg2 = db.registrar_asistencia("Prueba_Usuario")
        print(f"  [>] Registro 2 (inmediato): {msg2}")
        
        if not ok2:
            print("  [OK] Lógica de Cooldown funcionando correctamente.")
        else:
            print("  [ALERTA] El cooldown no bloqueó el registro duplicado.")

        kpis = db.obtener_kpis_hoy()
        print(f"  [OK] Lectura de KPIs exitosa: Total Hoy = {kpis['total_hoy']}")
        return True
    except Exception as e:
        print(f"  [ERROR] Fallo en la base de datos: {e}")
        return False


def probar_dataset() -> bool:
    banner("4. Verificación del Dataset de Imágenes")
    dataset_dir = config.DATASET_DIR
    if not dataset_dir.exists():
        print(f"  [ERROR] No existe la carpeta {dataset_dir}")
        return False

    valid_exts = {".jpg", ".jpeg", ".png", ".webp"}
    fotos = [f for f in dataset_dir.iterdir() if f.suffix.lower() in valid_exts]
    
    if not fotos:
        print(f"  [ALERTA] No hay imágenes en {dataset_dir}")
        return False

    print(f"  [OK] Se encontraron {len(fotos)} imágenes de referencia:")
    for f in fotos:
        print(f"      - {f.name} ({(f.stat().st_size / 1024):.1f} KB)")
    return True


def probar_camara(source=None) -> bool:
    if source is None:
        source = config.get_camera_source()
    banner("5. Prueba Rápida de Conexión de Cámara")
    print(f"[*] Intentando conectar a: {source}")
    try:
        import cv2
        cap = cv2.VideoCapture(int(source) if str(source).isdigit() else str(source))
        cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 3000)
        if not cap.isOpened():
            print(f"  [ALERTA] No se pudo abrir la cámara '{source}'.")
            print("           Verifica que IP Webcam esté encendido en tu celular")
            print("           o cámbiala desde el Panel Streamlit (app.py).")
            return False
        
        ret, frame = cap.read()
        cap.release()
        if ret and frame is not None:
            h, w, _ = frame.shape
            print(f"  [OK] Stream capturado con éxito! Resolución: {w}x{h}")
            return True
        else:
            print("  [ALERTA] La cámara abrió pero no entregó cuadros de video.")
            return False
    except ImportError:
        print("  [!] OpenCV no instalado. Saltando prueba de cámara.")
        return False
    except Exception as e:
        print(f"  [ALERTA] Error al probar cámara: {e}")
        return False


def main():
    print("=================================================================")
    print("      DIAGNÓSTICO GENERAL DEL SISTEMA DE ASISTENCIA IOT         ")
    print("=================================================================")
    
    probar_entorno()
    libs_ok = probar_librerias()
    db_ok = probar_base_datos()
    data_ok = probar_dataset()
    probar_camara()

    banner("Resumen del Diagnóstico")
    if libs_ok and db_ok and data_ok:
        print("  >>> EL SISTEMA ESTÁ 100% LISTO PARA SU EJECUCIÓN <<<")
    else:
        print("  >>> REVISA LAS ALERTAS ANTERIORES ANTES DE INICIAR <<<")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    main()
