"""
=============================================================================
CONFIGURACIÓN GENERAL - SISTEMA DE ASISTENCIA IOT Y VISIÓN ARTIFICIAL
=============================================================================
Archivo centralizado de configuración para el motor de reconocimiento facial,
el gestor de base de datos SQLite y el panel de control Streamlit.
"""

import os
from pathlib import Path

# Directorio raíz del proyecto
BASE_DIR: Path = Path(__file__).resolve().parent

# Configuración centralizada de Base de Datos y Dataset
DB_FILENAME: str = "asistencia.db"
DB_PATH: Path = BASE_DIR / DB_FILENAME
DATASET_DIR: Path = BASE_DIR / "dataset"
SETTINGS_PATH: Path = BASE_DIR / "settings.json"

# Configuración de Cooldown (en segundos) - 5 minutos por defecto
COOLDOWN_SECONDS: int = 300

# Configuración del Stream de Video / Cámara IoT por defecto
DEFAULT_CAMERA_SOURCE: str = os.getenv("CAMERA_SOURCE", "http://192.168.1.4:8080/video")

# Optimización de Procesamiento en CPU (Dell Inspiron / Windows)
FRAME_SCALE_FACTOR: float = 0.25
PROCESS_EVERY_N_FRAMES: int = 3

# Tolerancia de reconocimiento facial (menor = más estricto, 0.5 - 0.6 recomendado)
FACE_MATCH_TOLERANCE: float = 0.55

# Parámetros de Resiliencia y Reconexión
RECONNECT_DELAY_SECONDS: float = 5.0
MAX_CONSECUTIVE_FRAME_FAILS: int = 10

# Configuración de la UI (Streamlit)
DASHBOARD_TITLE: str = "Panel de Control - Sistema de Asistencia IoT"
AUTO_REFRESH_INTERVAL_SECONDS: int = 10

# Configuración del Servidor de Enrolamiento Dinámico (Flask)
FLASK_HOST: str = os.getenv("FLASK_HOST", "0.0.0.0")
FLASK_PORT: int = int(os.getenv("FLASK_PORT", 5000))
ENROLLMENT_API_KEY: str = os.getenv("ENROLLMENT_API_KEY", "").strip()

# Anti-spoofing opcional mediante Eye Aspect Ratio (EAR)
ENABLE_LIVENESS_EAR: bool = os.getenv("ENABLE_LIVENESS_EAR", "false").lower() in ("1", "true", "yes")
EAR_BLINK_THRESHOLD: float = float(os.getenv("EAR_BLINK_THRESHOLD", "0.21"))


def get_local_ip() -> str:
    """
    Detecta la dirección IPv4 local activa de la computadora en la red Wi-Fi o Ethernet.
    """
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


def get_register_url(custom_ip: str | None = None) -> str:
    """
    Retorna la URL completa a la cual la App Android debe enviar las nuevas fotos.
    """
    ip = custom_ip if custom_ip else get_local_ip()
    return f"http://{ip}:{FLASK_PORT}/register"


def format_camera_source(raw_source: str) -> str:
    """
    Normaliza la entrada de usuario para que sea una URL de stream válida o un índice de cámara.
    Ejemplos:
      - '0' -> '0'
      - '192.168.1.15' -> 'http://192.168.1.15:8080/video'
      - '192.168.1.15:8080' -> 'http://192.168.1.15:8080/video'
      - 'http://192.168.1.15:8080/video' -> 'http://192.168.1.15:8080/video'
    """
    clean = str(raw_source).strip()
    if clean.isdigit():
        return clean
    
    if not clean.startswith("http://") and not clean.startswith("https://") and not clean.startswith("rtsp://"):
        if ":" in clean:
            # Caso '192.168.1.15:8080'
            partes = clean.split("/")
            host_port = partes[0]
            resto = "/".join(partes[1:]) if len(partes) > 1 else "video"
            return f"http://{host_port}/{resto}"
        else:
            # Caso '192.168.1.15'
            return f"http://{clean}:8080/video"
            
    if (clean.startswith("http://") or clean.startswith("https://")) and not clean.endswith("/video"):
        # Asegurarse de que termine en /video si es IP Webcam estándar
        if clean.count("/") <= 2 or (clean.count("/") == 3 and clean.endswith("/")):
            return clean.rstrip("/") + "/video"
            
    return clean


def load_settings() -> dict:
    """
    Carga los ajustes persistentes desde settings.json.
    """
    if SETTINGS_PATH.exists():
        try:
            import json
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[ADVERTENCIA] Error al leer {SETTINGS_PATH}: {e}")
    
    return {
        "camera_source": DEFAULT_CAMERA_SOURCE,
        "cooldown_seconds": COOLDOWN_SECONDS,
        "tolerance": FACE_MATCH_TOLERANCE,
    }


def save_settings(settings_dict: dict) -> None:
    """
    Guarda los ajustes en el archivo settings.json de manera atómica.
    """
    try:
        import json
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(settings_dict, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"[ERROR] No se pudo guardar la configuración en {SETTINGS_PATH}: {e}")


def get_camera_source() -> str:
    """
    Retorna la fuente de cámara configurada actualmente (URL o '0').
    """
    settings = load_settings()
    return settings.get("camera_source", DEFAULT_CAMERA_SOURCE)


def set_camera_source(source: str) -> str:
    """
    Formatea, guarda y retorna la nueva fuente de cámara.
    """
    formatted = format_camera_source(source)
    settings = load_settings()
    settings["camera_source"] = formatted
    save_settings(settings)
    return formatted

