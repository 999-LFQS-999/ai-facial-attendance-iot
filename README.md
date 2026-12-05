# Sistema de Asistencia Facial IoT con IA (`OpenCV` + `face_recognition` + `Streamlit` + `Firebase`)

Servidor de reconocimiento facial y control de asistencia en tiempo real diseñado para conectarse a un nodo de cámara IP (especialmente el proyecto móvil compañero **[`android-mjpeg-camera-node`](../android-mjpeg-camera-node)** o una webcam local), con enrolamiento dinámico vía Flask, prevención de duplicados mediante *cooldown* en **SQLite**, sincronización opcional con **Firebase Firestore** y panel analítico en **Streamlit**.

---

## Arquitectura e Integración con Nodo Móvil Android

```text
  [android-mjpeg-camera-node (Android CameraX + NanoHTTPD)]
      ├── GET  http://<PHONE_IP>:8080/video   ──► Stream MJPEG en vivo ──► [OpenCV + face_recognition (128D HOG)]
      └── POST http://<LAPTOP_IP>:5000/register ─► Enrolamiento caliente ──►   (Instancia única + threading.Lock)
                                                                                       │
                     ┌─────────────────────────────────────────────────────────────────┴───────────┐
                     ▼                                                                             ▼
       [SQLite (asistencia.db, Cooldown 5m)]                                        [Firebase Firestore (Opcional)]
                     └──────────────────────────────► [Dashboard Streamlit (app.py)] ◄─────────────┘
```

---

## Características Técnicas

* **Instancia Única Compartida Flask + Streamlit (`app.py`):** Los registros faciales recibidos en caliente vía `POST /register` actualizan directamente en memoria la misma instancia usada por el lector de video de Streamlit.
* **Sincronización Cloud sin Duplicados (`firebase_manager.py`):** Registro local con control de *cooldown* (`db_manager.py`) y parámetro `save_local=False` al replicar hacia Firestore para evitar escrituras duplicadas en SQLite.
* **Seguridad de Endpoints (`X-API-Key`):** Si se define la variable de entorno `ENROLLMENT_API_KEY`, los endpoints `POST /register` y `POST/DELETE /delete` exigen la cabecera `X-API-Key` validada en tiempo constante (`hmac.compare_digest`).
* **Anti-Spoofing Opcional por EAR (`ENABLE_LIVENESS_EAR`):** Calcula el *Eye Aspect Ratio* (`calcular_ear`) sobre 6 puntos oculares cuando `ENABLE_LIVENESS_EAR=true`.

---

## Instalación y Configuración

1. **Instalar dependencias (Python 3.10 / 3.11 recomendado):**
   ```bash
   pip install --upgrade pip "setuptools<70"
   pip install dlib-bin
   pip install -r requirements.txt
   ```
2. **Preparar configuración local (archivos ignorados por Git):**
   ```bash
   cp settings.example.json settings.json
   # Opcional para Firebase Cloud Firestore:
   cp serviceAccountKey.example.json serviceAccountKey.json
   ```
   Edita `settings.json` con la URL MJPEG de tu app móvil (`http://<IP_TELEFONO>:8080/video`) o `"0"` para webcam USB.

3. **Variables de entorno opcionales:**
   * `ENROLLMENT_API_KEY`: clave secreta para proteger `/register` y `/delete`.
   * `ENABLE_LIVENESS_EAR=true`: activa verificación ocular EAR antes de registrar asistencia.

---

## Ejecución y Pruebas

```bash
# Ejecutar pruebas unitarias (SQLite cooldown, Cloud sin duplicado, EAR y Auth Flask)
python -m unittest tests/test_attendance_core.py -v

# Iniciar Dashboard Streamlit + servidor Flask :5000
run_dashboard.bat

# Iniciar motor de visión directo con ventana OpenCV
python main_vision.py
```
