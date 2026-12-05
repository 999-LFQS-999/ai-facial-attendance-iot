"""
=============================================================================
SISTEMA DE ASISTENCIA IOT - MOTOR DE VISIÓN ARTIFICIAL Y RECONOCIMIENTO FACIAL
=============================================================================
Módulo principal de captura de video (IP Webcam / Wi-Fi o Webcam local),
detección facial optimizada para CPU (OpenCV + face_recognition), registro
automático en base de datos SQLite con Cooldown y Servidor Web Flask integrado
en hilo en segundo plano para Enrolamiento Dinámico (Registro Remoto) en tiempo real.
"""

from __future__ import annotations
import argparse
import hmac
import logging
import math
import os
import re
import socket
import sys
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

# Asegurar codificación UTF-8 segura en Windows PowerShell y CMD
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import cv2
import numpy as np

# Importación de configuración y base de datos
import config
from db_manager import Database, db

# Manejo seguro de la importación de face_recognition
try:
    import face_recognition
    HAS_FACE_RECOGNITION = True
except ImportError:
    HAS_FACE_RECOGNITION = False

# Manejo seguro de la importación de Flask
try:
    from flask import Flask, request, jsonify
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False


def obtener_ip_local() -> str:
    """
    Detecta la dirección IPv4 local de la máquina en la red Wi-Fi/LAN activa.
    Útil para mostrar al usuario qué IP configurar en la aplicación Android.
    """
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        # No envía paquetes reales a Internet, solo determina la interfaz de enrutamiento
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


def sanitizar_nombre_archivo(nombre: str) -> str:
    """
    Sanitiza un nombre de persona para usarlo de forma segura como nombre de archivo en disco.
    Ejemplo: 'Luis Fernando Quispe' -> 'luis_fernando_quispe'
             'María José' -> 'maria_jose'
    """
    # Descomponer caracteres Unicode y eliminar marcas diacríticas (acentos, tildes, etc.)
    nfkd = unicodedata.normalize("NFKD", nombre)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    # Mantener solo caracteres alfanuméricos y reemplazar el resto con guiones bajos
    limpio = re.sub(r"[^a-zA-Z0-9]+", "_", sin_tildes).lower().strip("_")
    return limpio if limpio else "usuario_registrado"


def calcular_ear(eye_points: List[Tuple[float, float]]) -> float:
    """Calcula el Eye Aspect Ratio (EAR) a partir de 6 landmarks oculares."""
    if len(eye_points) != 6:
        return 0.0
    p1, p2, p3, p4, p5, p6 = eye_points
    vertical_1 = math.hypot(p2[0] - p6[0], p2[1] - p6[1])
    vertical_2 = math.hypot(p3[0] - p5[0], p3[1] - p5[1])
    horizontal = math.hypot(p1[0] - p4[0], p1[1] - p4[1])
    return (vertical_1 + vertical_2) / (2.0 * max(horizontal, 1e-6))


class VisionAttendanceSystem:
    """
    Motor de Visión Computacional para el Reconocimiento Facial y Control de Asistencia IoT
    con Servidor Web Flask embebido para Enrolamiento Dinámico en Caliente.
    """

    def __init__(
        self,
        camera_source: Optional[Union[str, int]] = None,
        dataset_dir: Union[str, Path] = config.DATASET_DIR,
        database: Optional[Database] = None,
        scale_factor: float = config.FRAME_SCALE_FACTOR,
        process_every_n: int = config.PROCESS_EVERY_N_FRAMES,
        tolerance: float = config.FACE_MATCH_TOLERANCE,
        start_server: bool = True,
        flask_host: str = config.FLASK_HOST,
        flask_port: int = config.FLASK_PORT,
    ) -> None:
        """
        Inicializa el sistema de visión, carga los encodings faciales y levanta el servidor Flask.

        :param camera_source: URL del stream Wi-Fi (IP Webcam) o índice entero (0, 1). Si es None, lee config.
        :param dataset_dir: Directorio con las imágenes de referencia / dataset.
        :param database: Instancia de Database para el registro de asistencias.
        :param scale_factor: Factor de escala para reducir resolución en inferencia (0.25 = 1/4).
        :param process_every_n: Procesar 1 de cada N frames para optimizar CPU.
        :param tolerance: Umbral de distancia euclidiana para coincidencia facial (<= 0.55 recomendado).
        :param start_server: Iniciar servidor Flask en hilo en segundo plano para enrolamiento remoto.
        :param flask_host: Host de escucha del servidor Flask ('0.0.0.0').
        :param flask_port: Puerto de escucha del servidor Flask (5000).
        """
        if camera_source is None:
            camera_source = config.get_camera_source()
        self.camera_source: Union[str, int] = self._parse_camera_source(camera_source)
        self.dataset_dir: Path = Path(dataset_dir)
        self.db: Database = database if database is not None else db
        self.scale_factor: float = scale_factor
        self.inv_scale_factor: int = int(1.0 / scale_factor)
        self.process_every_n: int = process_every_n
        self.tolerance: float = tolerance

        # Concurrencia y sincronización de hilos (OpenCV + Servidor Flask)
        self.lock = threading.Lock()

        # Estructuras de datos para encodings conocidos
        self.known_face_encodings: List[np.ndarray] = []
        self.known_face_names: List[str] = []

        # Estado del procesamiento en tiempo real (Telemetría HUD)
        self.last_status_message: str = "Sistema Iniciado"
        self.last_status_time: float = time.time()
        self.last_status_color: Tuple[int, int, int] = (0, 255, 0)  # BGR Verde

        # Configuración del servidor Flask
        self.flask_host: str = flask_host
        self.flask_port: int = flask_port
        self.ip_local: str = obtener_ip_local()
        self.flask_server_thread: Optional[threading.Thread] = None

        # Validación de dependencias críticas
        if not HAS_FACE_RECOGNITION:
            print("[ADVERTENCIA CRÍTICA] 'face_recognition' o 'dlib' no están instalados.")
            print("Instala las dependencias siguiendo la guía antes de iniciar el reconocimiento.")

        if not HAS_FLASK:
            print("[ADVERTENCIA] 'Flask' no está instalado. El enrolamiento dinámico estará deshabilitado.")

        # Cargar dataset inicial desde disco
        self.cargar_dataset()

        # Iniciar servidor Flask de enrolamiento en segundo plano si está activado
        if start_server and HAS_FLASK:
            self.iniciar_servidor_enrolamiento()

    @staticmethod
    def _parse_camera_source(source: Union[str, int]) -> Union[str, int]:
        """
        Convierte fuentes numéricas ('0', '1') a enteros para OpenCV VideoCapture.
        """
        if isinstance(source, str) and source.isdigit():
            return int(source)
        return source

    def cargar_dataset(self) -> None:
        """
        Lee todas las imágenes del directorio 'dataset', calcula sus encodings faciales
        de 128 dimensiones y almacena los nombres basados en los nombres de archivo.
        Thread-safe con self.lock.
        """
        print("\n" + "=" * 60)
        print("  CARGANDO DATASET DE ROSTROS CONOCIDOS")
        print("=" * 60)

        if not self.dataset_dir.exists():
            print(f"[!] Creando carpeta de dataset: {self.dataset_dir}")
            self.dataset_dir.mkdir(parents=True, exist_ok=True)

        # Extensiones de imagen soportadas
        valid_extensions = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
        image_files = [
            f for f in self.dataset_dir.iterdir()
            if f.is_file() and f.suffix.lower() in valid_extensions
        ]

        if not image_files:
            print(f"[!] AVISO: No se encontraron imágenes en {self.dataset_dir}")
            print("    Coloca fotos frontales o usa el registro dinámico desde la App Android.")
            return

        if not HAS_FACE_RECOGNITION:
            print("[!] Saltando extracción de encodings porque 'face_recognition' no está cargado.")
            return

        nuevos_encodings: List[np.ndarray] = []
        nuevos_nombres: List[str] = []

        for file_path in image_files:
            # Formatear el nombre a partir del nombre del archivo (ej. luis_quispe.jpg -> Luis Quispe)
            nombre_persona = file_path.stem.replace("_", " ").replace("-", " ").title()
            print(f" -> Procesando: {file_path.name} => Nombre asignado: '{nombre_persona}'")

            try:
                # Cargar imagen con face_recognition (formato RGB)
                imagen = face_recognition.load_image_file(str(file_path))
                encodings = face_recognition.face_encodings(imagen)

                if len(encodings) == 0:
                    print(f"    [!] ADVERTENCIA: No se detectó ningún rostro en {file_path.name}. Imagen ignorada.")
                    continue
                elif len(encodings) > 1:
                    print(f"    [*] NOTA: Múltiples rostros en {file_path.name}. Usando el rostro principal.")

                nuevos_encodings.append(encodings[0])
                nuevos_nombres.append(nombre_persona)
                print(f"    [OK] Encoding generado exitosamente para '{nombre_persona}'")

            except Exception as e:
                print(f"    [ERROR] Fallo al procesar {file_path.name}: {e}")

        with self.lock:
            self.known_face_encodings = nuevos_encodings
            self.known_face_names = nuevos_nombres

        print(f"\n[+] Total de personas cargadas en el modelo: {len(self.known_face_names)}")
        print("=" * 60 + "\n")

    def registrar_nuevo_rostro(self, nombre_raw: str, photo_bytes: bytes) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Procesa una solicitud de enrolamiento dinámico en caliente:
        1. Valida el nombre y decodifica la imagen en memoria.
        2. Detecta el rostro y extrae el embedding biométrico de 128 dimensiones.
        3. Si la foto contiene un rostro claro:
           - Guarda la imagen JPEG en el directorio dataset/.
           - Actualiza de forma atómica y segura (Thread-Safe) las listas en memoria.
        4. Retorna el resultado con código de estado y metadatos.
        """
        if not HAS_FACE_RECOGNITION:
            return False, "Motor 'face_recognition' no disponible en el servidor.", {"code": 500}

        nombre_limpio = nombre_raw.strip()
        if not nombre_limpio:
            return False, "El campo 'name' es requerido y no puede estar vacío.", {"code": 400}

        if not photo_bytes or len(photo_bytes) < 100:
            return False, "El archivo 'photo' está vacío o es inválido.", {"code": 400}

        # Decodificar imagen desde el array de bytes
        try:
            nparr = np.frombuffer(photo_bytes, np.uint8)
            bgr_image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if bgr_image is None:
                return False, "No se pudo decodificar la imagen enviada. Formato no soportado.", {"code": 400}
            
            rgb_image = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2RGB)
        except Exception as e:
            return False, f"Error al procesar la imagen: {str(e)}", {"code": 400}

        # Extracción y validación biométrica con face_recognition
        try:
            face_locations = face_recognition.face_locations(rgb_image, model="hog")
            if not face_locations:
                return False, (
                    "No se detectó ningún rostro visible en la foto. "
                    "Asegúrate de mirar de frente a la cámara con buena iluminación y sin obstrucciones."
                ), {"code": 400}

            encodings = face_recognition.face_encodings(rgb_image, face_locations)
            if not encodings:
                return False, "No se pudo generar el vector biométrico facial a partir del rostro detectado.", {"code": 400}

            nuevo_encoding = encodings[0]
        except Exception as e:
            return False, f"Error durante la extracción biométrica: {str(e)}", {"code": 500}

        # Formatear nombre para reconocimiento y presentación
        nombre_persona = nombre_limpio.replace("_", " ").replace("-", " ").title()

        # Generar nombre de archivo sanitizado y seguro para el sistema de archivos
        nombre_archivo = sanitizar_nombre_archivo(nombre_persona) + ".jpg"
        ruta_archivo = self.dataset_dir / nombre_archivo

        try:
            # Asegurar existencia del directorio dataset
            self.dataset_dir.mkdir(parents=True, exist_ok=True)

            # Guardar la imagen física en ./dataset/
            with open(ruta_archivo, "wb") as f:
                f.write(photo_bytes)

            # Actualización en caliente de las estructuras en memoria (Thread-Safe con Lock)
            with self.lock:
                if nombre_persona in self.known_face_names:
                    idx = self.known_face_names.index(nombre_persona)
                    self.known_face_encodings[idx] = nuevo_encoding
                    accion = "actualizado"
                else:
                    self.known_face_names.append(nombre_persona)
                    self.known_face_encodings.append(nuevo_encoding)
                    accion = "registrado"

                total_personas = len(self.known_face_names)
                self.last_status_message = f"Enrolamiento exitoso: '{nombre_persona}'"
                self.last_status_time = time.time()
                self.last_status_color = (0, 255, 255)  # Amarillo/Cyan en el HUD

            # Log informativo en consola
            print("\n" + "=" * 65)
            print("  [+] [ENROLAMIENTO DINÁMICO EN CALIENTE EXITOSO]")
            print(f"      Nombre       : {nombre_persona}")
            print(f"      Acción       : {accion.capitalize()}")
            print(f"      Archivo      : {ruta_archivo.name}")
            print(f"      Total Modelo : {total_personas} personas registradas")
            print("=" * 65 + "\n")

            return True, f"Usuario '{nombre_persona}' registrado exitosamente.", {
                "name": nombre_persona,
                "file": ruta_archivo.name,
                "action": accion,
                "total_registered": total_personas,
                "code": 200,
            }

        except Exception as e:
            return False, f"Error al persistir la imagen en disco: {str(e)}", {"code": 500}

    def eliminar_usuario(self, nombre_raw: str) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Elimina a un usuario completamente del sistema:
        1. Elimina todos sus archivos de imagen de referencia en ./dataset/.
        2. Elimina todos sus registros históricos en la base de datos SQLite.
        3. Remueve su vector biométrico y nombre de la memoria en caliente de forma segura (Thread-Safe).
        """
        nombre_limpio = nombre_raw.strip()
        if not nombre_limpio:
            return False, "El nombre del usuario no puede estar vacío.", {"code": 400}

        nombre_persona = nombre_limpio.replace("_", " ").replace("-", " ").title()
        stem_buscado = sanitizar_nombre_archivo(nombre_persona)

        archivos_eliminados: List[str] = []
        valid_extensions = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

        if self.dataset_dir.exists():
            for f in list(self.dataset_dir.iterdir()):
                if f.is_file() and f.suffix.lower() in valid_extensions:
                    f_persona = f.stem.replace("_", " ").replace("-", " ").title()
                    f_stem = sanitizar_nombre_archivo(f.stem)
                    if (
                        f_persona.lower() == nombre_persona.lower()
                        or f_stem == stem_buscado
                        or f.stem.lower() == nombre_limpio.lower()
                    ):
                        try:
                            f.unlink()
                            archivos_eliminados.append(f.name)
                        except Exception as e:
                            print(f"[!] Error al eliminar archivo {f.name}: {e}")

        # Eliminar registros de asistencia en la base de datos
        _, filas_eliminadas, _ = self.db.eliminar_persona(nombre_persona)

        # Actualizar memoria en caliente de forma thread-safe
        with self.lock:
            indices_a_eliminar = [
                i for i, name in enumerate(self.known_face_names)
                if name.lower() == nombre_persona.lower()
            ]
            for idx in reversed(indices_a_eliminar):
                self.known_face_names.pop(idx)
                if idx < len(self.known_face_encodings):
                    self.known_face_encodings.pop(idx)

            total_restantes = len(self.known_face_names)
            self.last_status_message = f"Usuario eliminado: '{nombre_persona}'"
            self.last_status_time = time.time()
            self.last_status_color = (0, 100, 255)  # Naranja en el HUD

        print(f"\n[-] [USUARIO ELIMINADO COMPLETAMENTE]")
        print(f"    Nombre          : {nombre_persona}")
        print(f"    Fotos borradas  : {archivos_eliminados if archivos_eliminados else 'Ninguna encontrada'}")
        print(f"    Registros en BD : {filas_eliminadas} eliminados")
        print(f"    Total en Modelo : {total_restantes} usuarios restantes\n")

        return True, f"Usuario '{nombre_persona}' eliminado completamente (fotos y registros de BD).", {
            "name": nombre_persona,
            "files_deleted": archivos_eliminados,
            "db_records_deleted": filas_eliminadas,
            "total_remaining": total_restantes,
            "code": 200,
        }

    def _crear_app_flask(self) -> Flask:
        """
        Construye la aplicación Flask con endpoints de registro, eliminación y monitoreo remoto.
        """
        app = Flask("AttendanceDynamicEnrollment")

        # Silenciar logs excesivos de Werkzeug para mantener limpia la consola de OpenCV
        log = logging.getLogger("werkzeug")
        log.setLevel(logging.WARNING)

        @app.after_request
        def add_cors(response):
            response.headers["Access-Control-Allow-Origin"] = "*"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization,X-API-Key"
            response.headers["Access-Control-Allow-Methods"] = "GET,POST,DELETE,OPTIONS"
            return response

        def _verificar_api_key() -> bool:
            expected = config.ENROLLMENT_API_KEY
            if not expected:
                return True
            provided = request.headers.get("X-API-Key", "")
            return hmac.compare_digest(provided, expected)

        @app.route("/", methods=["GET"])
        @app.route("/status", methods=["GET"])
        def status():
            with self.lock:
                names = list(self.known_face_names)
            return jsonify({
                "status": "online",
                "service": "Servidor de Enrolamiento Dinámico IoT",
                "total_users": len(names),
                "users": names,
            }), 200

        @app.route("/register", methods=["GET"])
        def register_help():
            return jsonify({
                "status": "info",
                "message": "Usa HTTP POST multipart/form-data con 'name' (string) y 'photo' (archivo imagen JPEG) para enrolar.",
                "endpoint": "/register",
                "method": "POST",
            }), 200

        @app.route("/register", methods=["POST", "OPTIONS"])
        def register():
            if request.method == "OPTIONS":
                return "", 200
            if not _verificar_api_key():
                return jsonify({
                    "status": "error",
                    "message": "No autorizado: cabecera X-API-Key inválida o faltante.",
                }), 401

            # 1. Obtener archivo de imagen photo
            photo_file = (
                request.files.get("photo") 
                or request.files.get("file") 
                or request.files.get("image")
                or (list(request.files.values())[0] if request.files else None)
            )

            # 2. Validar campo 'name'
            name = (
                request.form.get("name") 
                or request.values.get("name") 
                or request.args.get("name")
            )
            if not name and request.is_json:
                name = request.json.get("name")

            # Fallback del nombre a partir del nombre del archivo si se envió como Carlos.jpg
            if not name and photo_file and photo_file.filename:
                base_stem = Path(photo_file.filename).stem
                if base_stem and base_stem.lower() not in ("photo", "image", "file", "blob", "frame"):
                    name = base_stem

            if not name or str(name).strip() == "":
                return jsonify({
                    "status": "error",
                    "message": "Falta el campo 'name' en la petición."
                }), 400

            if not photo_file or photo_file.filename == "":
                return jsonify({
                    "status": "error",
                    "message": "Falta el archivo de imagen 'photo' (JPEG) en la petición."
                }), 400

            # 3. Leer bytes y procesar enrolamiento biométrico
            try:
                photo_bytes = photo_file.read()
            except Exception as e:
                return jsonify({
                    "status": "error",
                    "message": f"Error al leer archivo de imagen: {str(e)}"
                }), 400

            exito, mensaje, meta = self.registrar_nuevo_rostro(name, photo_bytes)

            status_code = meta.get("code", 200 if exito else 400)
            respuesta = {
                "status": "success" if exito else "error",
                "message": mensaje,
            }
            if exito:
                respuesta["name"] = meta.get("name")
                respuesta["total_registered"] = meta.get("total_registered")
                respuesta["file"] = meta.get("file")

            return jsonify(respuesta), status_code

        @app.route("/delete", methods=["POST", "DELETE"])
        def delete_user():
            if not _verificar_api_key():
                return jsonify({
                    "status": "error",
                    "message": "No autorizado: cabecera X-API-Key inválida o faltante.",
                }), 401
            # Obtener nombre desde form data, params o JSON
            name = request.form.get("name") or request.values.get("name")
            if not name and request.is_json:
                name = request.json.get("name")

            if not name:
                return jsonify({
                    "status": "error",
                    "message": "Falta el campo 'name' del usuario a eliminar."
                }), 400

            exito, mensaje, meta = self.eliminar_usuario(name)
            status_code = meta.get("code", 200 if exito else 400)
            respuesta = {
                "status": "success" if exito else "error",
                "message": mensaje,
            }
            if exito:
                respuesta["name"] = meta.get("name")
                respuesta["files_deleted"] = meta.get("files_deleted")
                respuesta["db_records_deleted"] = meta.get("db_records_deleted")
                respuesta["total_remaining"] = meta.get("total_remaining")

            return jsonify(respuesta), status_code

        return app

    def iniciar_servidor_enrolamiento(self) -> None:
        """
        Inicia el servidor Flask en un hilo Daemon en segundo plano
        para no bloquear el bucle de video en tiempo real de OpenCV.
        """
        if not HAS_FLASK:
            return

        def _servidor_worker():
            ip_local = obtener_ip_local()
            print("\n" + "=" * 65)
            print("  SERVIDOR DE ENROLAMIENTO REMOTO EN TIEMPO REAL (FLASK)")
            print("=" * 65)
            print(f"  [>>] IP a ingresar en la App Android : {ip_local}")
            print(f"  [+] Puerto interno del servidor      : {self.flask_port}")
            print(f"  [+] Endpoint de escucha              : POST http://{ip_local}:{self.flask_port}/register")
            print("=" * 65 + "\n")

            app = self._crear_app_flask()
            try:
                app.run(
                    host=self.flask_host,
                    port=self.flask_port,
                    debug=False,
                    use_reloader=False,
                    threaded=True,
                )
            except OSError as e:
                if "10048" in str(e) or "already in use" in str(e).lower():
                    print(f"[INFO] El puerto {self.flask_port} ya está en uso por otra instancia. Servidor secundario omitido.")
                else:
                    print(f"[ERROR] Error al iniciar servidor Flask: {e}")
            except Exception as e:
                print(f"[ERROR] Excepción inesperada en servidor Flask: {e}")

        self.flask_server_thread = threading.Thread(
            target=_servidor_worker,
            name="FlaskEnrollmentThread",
            daemon=True,
        )
        self.flask_server_thread.start()

    def _verificar_liveness_ear(
        self,
        rgb_small_frame: np.ndarray,
        face_location: Tuple[int, int, int, int],
    ) -> bool:
        """Verifica que el rostro presente ojos abiertos/parpadeo válido mediante EAR."""
        if not HAS_FACE_RECOGNITION:
            return False
        try:
            landmarks_list = face_recognition.face_landmarks(rgb_small_frame, [face_location])
            if not landmarks_list:
                return False
            lm = landmarks_list[0]
            left_ear = calcular_ear(lm.get("left_eye", []))
            right_ear = calcular_ear(lm.get("right_eye", []))
            return ((left_ear + right_ear) / 2.0) >= config.EAR_BLINK_THRESHOLD
        except Exception:
            return False

    def _conectar_camara(self) -> Optional[cv2.VideoCapture]:
        """
        Abre el stream de video Wi-Fi o webcam local con configuración de buffers.
        """
        print(f"[*] Conectando a la fuente de video: {self.camera_source} ...")
        cap = cv2.VideoCapture(self.camera_source)

        # Optimización de buffer para streams RTSP / HTTP
        if isinstance(self.camera_source, str) and ("http" in self.camera_source or "rtsp" in self.camera_source):
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if not cap.isOpened():
            print(f"[!] Error: No se pudo abrir la fuente de video ({self.camera_source}).")
            cap.release()
            return None

        print("[OK] Conexión establecida con el nodo de video.")
        return cap

    def procesar_frame(
        self,
        frame: np.ndarray,
        detectar_rostros: bool = True,
        registrar_bd: bool = True,
        last_locations: Optional[List[Tuple[int, int, int, int]]] = None,
        last_names: Optional[List[str]] = None,
    ) -> Tuple[np.ndarray, List[Tuple[int, int, int, int]], List[str]]:
        """
        Procesa un único cuadro de video: ejecuta reconocimiento facial y dibuja los bounding boxes.
        
        :return: (frame_con_dibujos, face_locations, face_names)
        """
        if not HAS_FACE_RECOGNITION:
            return frame, [], []

        face_locations = last_locations if last_locations is not None else []
        face_names = last_names if last_names is not None else []

        if detectar_rostros:
            small_frame = cv2.resize(
                frame,
                (0, 0),
                fx=self.scale_factor,
                fy=self.scale_factor,
                interpolation=cv2.INTER_LINEAR,
            )
            rgb_small_frame = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)

            face_locations = face_recognition.face_locations(rgb_small_frame, model="hog")
            face_encodings = face_recognition.face_encodings(rgb_small_frame, face_locations)

            # Copia segura de listas con lock para evitar condiciones de carrera durante enrolamiento
            with self.lock:
                current_encodings = list(self.known_face_encodings)
                current_names = list(self.known_face_names)

            face_names = []
            for face_encoding in face_encodings:
                name = "Desconocido"

                if len(current_encodings) > 0:
                    face_distances = face_recognition.face_distance(current_encodings, face_encoding)
                    best_match_index = int(np.argmin(face_distances))

                    if face_distances[best_match_index] <= self.tolerance:
                        name = current_names[best_match_index]
                        liveness_ok = True
                        if config.ENABLE_LIVENESS_EAR and face_locations:
                            liveness_ok = self._verificar_liveness_ear(rgb_small_frame, face_locations[0])

                        if registrar_bd and liveness_ok:
                            ok_registro, msg_registro = self.db.registrar_asistencia(name)
                            if ok_registro:
                                try:
                                    from firebase_manager import fb_manager
                                    fb_manager.registrar_asistencia_cloud(name, estado="Presente", save_local=False)
                                except Exception:
                                    pass
                            print(f"[{'NUEVO REGISTRO' if ok_registro else 'COOLDOWN'}] {msg_registro}")
                            self.last_status_message = msg_registro
                            self.last_status_time = time.time()
                            self.last_status_color = (0, 255, 0) if ok_registro else (0, 200, 255)

                face_names.append(name)

        # Dibujar Cuadros Delimitadores y Textos
        for (top, right, bottom, left), name in zip(face_locations, face_names):
            top *= self.inv_scale_factor
            right *= self.inv_scale_factor
            bottom *= self.inv_scale_factor
            left *= self.inv_scale_factor

            is_known = name != "Desconocido"
            box_color = (0, 230, 70) if is_known else (0, 70, 240)

            cv2.rectangle(frame, (left, top), (right, bottom), box_color, 2)
            label_height = 32
            cv2.rectangle(frame, (left, bottom - label_height), (right, bottom), box_color, cv2.FILLED)
            font = cv2.FONT_HERSHEY_DUPLEX
            cv2.putText(frame, name, (left + 6, bottom - 8), font, 0.7, (255, 255, 255), 1, cv2.LINE_AA)

        return frame, face_locations, face_names

    def ejecutar(self) -> None:
        """
        Bucle principal de procesamiento de video en tiempo real para ventana OpenCV.
        """
        if not HAS_FACE_RECOGNITION:
            print("[ERROR] No se puede ejecutar el reconocimiento sin 'face_recognition'.")
            return

        frame_count: int = 0
        consecutive_fails: int = 0
        face_locations: List[Tuple[int, int, int, int]] = []
        face_names: List[str] = []

        fps: float = 0.0
        prev_time: float = time.time()
        cap: Optional[cv2.VideoCapture] = None

        print("\n" + "=" * 60)
        print("  INICIANDO MOTOR DE VISIÓN ARTIFICIAL - ASISTENCIA IOT")
        print("  Presiona la tecla 'q' en la ventana de video para salir")
        print("=" * 60 + "\n")

        try:
            while True:
                if cap is None or not cap.isOpened():
                    cap = self._conectar_camara()
                    if cap is None:
                        print(f"Reconectando al nodo Wi-Fi en {config.RECONNECT_DELAY_SECONDS} segundos...")
                        time.sleep(config.RECONNECT_DELAY_SECONDS)
                        continue

                ret, frame = cap.read()
                if not ret or frame is None:
                    consecutive_fails += 1
                    if consecutive_fails >= config.MAX_CONSECUTIVE_FRAME_FAILS:
                        print("Reconectando al nodo...")
                        if cap is not None:
                            cap.release()
                            cap = None
                        consecutive_fails = 0
                        time.sleep(config.RECONNECT_DELAY_SECONDS)
                    else:
                        time.sleep(0.1)
                    continue

                consecutive_fails = 0
                frame_count += 1

                curr_time = time.time()
                time_diff = curr_time - prev_time
                if time_diff > 0:
                    fps = 0.9 * fps + 0.1 * (1.0 / time_diff) if fps > 0 else (1.0 / time_diff)
                prev_time = curr_time

                debe_detectar = (frame_count % self.process_every_n == 0)
                frame, face_locations, face_names = self.procesar_frame(
                    frame,
                    detectar_rostros=debe_detectar,
                    registrar_bd=True,
                    last_locations=face_locations,
                    last_names=face_names,
                )

                self._dibujar_hud(frame, fps)
                cv2.imshow("Sistema de Asistencia IoT - Reconocimiento Facial", frame)

                key = cv2.waitKey(1) & 0xFF
                if key == ord("q") or key == 27:
                    print("\n[*] Deteniendo motor de visión solicitado por el usuario...")
                    break

        except KeyboardInterrupt:
            print("\n[*] Interrupción por teclado detectada. Cerrando limpiamente...")
        except Exception as e:
            print(f"\n[ERROR INESPERADO] Error en bucle principal: {e}")
        finally:
            if cap is not None:
                cap.release()
            cv2.destroyAllWindows()
            print("[OK] Recursos de video liberados correctamente.")

    def _dibujar_hud(self, frame: np.ndarray, fps: float) -> None:
        """
        Dibuja un panel superior semitransparente con telemetría (FPS, estado, nodo, server).
        """
        h, w, _ = frame.shape
        
        # Banner superior
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (w, 55), (20, 20, 20), -1)
        cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)

        # Texto de título y FPS
        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(frame, "Nodo Vision IoT | Reconocimiento Facial", (15, 24), font, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(frame, f"FPS: {fps:.1f} | 1/{self.process_every_n} frames", (w - 220, 24), font, 0.55, (0, 255, 200), 1, cv2.LINE_AA)

        # Mostrar último mensaje de estado si es reciente (menos de 6 segundos)
        if time.time() - self.last_status_time < 6.0:
            cv2.putText(frame, self.last_status_message, (15, 46), font, 0.45, self.last_status_color, 1, cv2.LINE_AA)
        else:
            with self.lock:
                total_cargadas = len(self.known_face_names)
            cv2.putText(
                frame, 
                f"Listo | Monitoreando ({total_cargadas} usuarios) | Servidor :{self.flask_port} Activo", 
                (15, 46), 
                font, 
                0.45, 
                (180, 180, 180), 
                1, 
                cv2.LINE_AA
            )

        # Banner inferior con la IP de Registro para la App Android
        overlay_bottom = frame.copy()
        cv2.rectangle(overlay_bottom, (0, h - 30), (w, h), (15, 23, 42), -1)
        cv2.addWeighted(overlay_bottom, 0.8, frame, 0.2, 0, frame)
        cv2.putText(
            frame,
            f"📱 Enrolar desde Android -> POST http://{self.ip_local}:{self.flask_port}/register",
            (15, h - 9),
            font,
            0.48,
            (0, 230, 255),
            1,
            cv2.LINE_AA,
        )


def parse_args() -> argparse.Namespace:
    """
    Parsea los argumentos de línea de comandos para flexibilidad en ejecución.
    """
    current_source = config.get_camera_source()
    parser = argparse.ArgumentParser(description="Motor de Visión Artificial para Sistema de Asistencia IoT")
    parser.add_argument(
        "--source",
        type=str,
        default=None,
        help=f"Fuente de video: URL de IP Webcam (ej. 'http://192.168.1.5:8080/video') o índice ('0'). Default: {current_source}",
    )
    parser.add_argument(
        "--dataset",
        type=str,
        default=str(config.DATASET_DIR),
        help=f"Directorio de imágenes de referencia. Default: {config.DATASET_DIR}",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=config.FACE_MATCH_TOLERANCE,
        help=f"Tolerancia de distancia facial (0.4 estricto - 0.6 permisivo). Default: {config.FACE_MATCH_TOLERANCE}",
    )
    parser.add_argument(
        "--flask-host",
        type=str,
        default=config.FLASK_HOST,
        help=f"Host para el servidor Flask. Default: {config.FLASK_HOST}",
    )
    parser.add_argument(
        "--flask-port",
        type=int,
        default=config.FLASK_PORT,
        help=f"Puerto para el servidor Flask. Default: {config.FLASK_PORT}",
    )
    parser.add_argument(
        "--no-server",
        action="store_true",
        help="Deshabilita el servidor Flask de enrolamiento remoto.",
    )
    return parser.parse_args()


def main() -> None:
    """
    Punto de entrada principal para el script de visión.
    """
    args = parse_args()
    cam_source = args.source if args.source is not None else config.get_camera_source()
    print(f"[*] Iniciando Sistema de Visión con fuente de video: {cam_source}")
    sistema = VisionAttendanceSystem(
        camera_source=cam_source,
        dataset_dir=args.dataset,
        tolerance=args.tolerance,
        start_server=not args.no_server,
        flask_host=args.flask_host,
        flask_port=args.flask_port,
    )
    sistema.ejecutar()


if __name__ == "__main__":
    main()
