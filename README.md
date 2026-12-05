<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0F172A,50:2563EB,100:F97316&height=200&section=header&text=AI%20Facial%20Attendance%20IoT&fontSize=42&fontColor=F8FAFC&desc=Reconocimiento%20Facial%20128D%2C%20Liveness%20EAR%2C%20Streamlit%20%2B%20Firebase%20Cloud&descSize=16&descColor=DBEAFE" width="100%" />

# 👁️ Sistema de Asistencia Facial IoT con IA

[![Python](https://img.shields.io/badge/Python-3.10%20%7C%203.11-3776AB?logo=python&logoColor=white&style=for-the-badge)](https://www.python.org/) [![OpenCV](https://img.shields.io/badge/Visi%C3%B3n-OpenCV%20%2B%20dlib%20128D-5C3EE8?logo=opencv&logoColor=white&style=for-the-badge)](https://opencv.org/) [![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B?logo=streamlit&logoColor=white&style=for-the-badge)](https://streamlit.io/) [![Flask](https://img.shields.io/badge/Enrolamiento-Flask%20REST-000000?logo=flask&logoColor=white&style=for-the-badge)](https://flask.palletsprojects.com/) [![Firebase](https://img.shields.io/badge/Cloud-Firebase%20Firestore-FFCA28?logo=firebase&logoColor=black&style=for-the-badge)](https://firebase.google.com/)

</div>

---

### 🌟 Resumen Ejecutivo & Ecosistema Compañero

El control de asistencia tradicional requiere hardware biométrico propietario o captura manual propensa a suplantaciones. **AI Facial Attendance IoT** transforma cualquier smartphone Android (mediante su nodo compañero **[`android-mjpeg-camera-node`](../android-mjpeg-camera-node)**) o webcam local en un sistema biométrico en tiempo real que **reconoce rostros con embeddings de 128 dimensiones**, **enrola nuevos miembros en caliente sin reiniciar el sistema** y sincroniza asistencias con ventana anti-duplicados (**SQLite Cooldown**) y **Firebase Firestore**.

---

## 🏛️ Arquitectura Integrada (Nodo Android + Servidor IA)

```mermaid
flowchart TD
    subgraph Mobile["NODO MÓVIL ANDROID"]
        A["android-mjpeg-camera-node (CameraX + NanoHTTPD)"]
    end

    subgraph Server["SERVIDOR IA PYTHON - INSTANCIA ÚNICA COMPARTIDA"]
        B["Flask Thread (:5000) /register & /delete (X-API-Key)"]
        C["VisionAttendanceSystem (threading.Lock + 128D HOG)"]
        D["Anti-Spoofing Opcional (Eye Aspect Ratio - EAR)"]
        E["Streamlit Dashboard en Vivo (app.py)"]
    end

    subgraph Storage["PERSISTENCIA HÍBRIDA"]
        F["SQLite Local (asistencia.db + Cooldown 5 min)"]
        G["Firebase Firestore (Cloud CRUD, save_local=False)"]
    end

    A -->|GET :8080/video MJPEG Stream| C
    A -->|POST :5000/register Multipart JPEG| B
    B -->|Actualiza Encodings en RAM| C
    C <--> D
    C <--> E
    C -->|Registra Asistencia Única| F
    C -->|Sincroniza Nube| G
    G -.->|Fallback Automático| F

    classDef mob fill:#311042,stroke:#EC4899,stroke-width:2px,color:#F1F5F9;
    classDef srv fill:#0F172A,stroke:#38BDF8,stroke-width:2px,color:#F1F5F9;
    classDef db fill:#064E3B,stroke:#10B981,stroke-width:2px,color:#F1F5F9;

    class A mob;
    class B,C,D,E srv;
    class F,G db;
```

---

## 🔀 Flujo de Enrolamiento Caliente y Reconocimiento Biométrico

```mermaid
sequenceDiagram
    autonumber
    actor Cam as App Android (CameraX)
    participant Flask as Flask API (:5000)
    participant Core as VisionAttendanceSystem (Shared Lock)
    participant DB as SQLite Cooldown + Firestore

    Cam->>Flask: POST /register (X-API-Key + name + JPEG 90%)
    Flask->>Core: Validación HMAC + extracción embedding 128D
    Core-->>Flask: Actualiza known_face_encodings en tiempo real
    loop Cada N frames del Stream :8080/video
        Cam->>Core: Frame MJPEG -> Detección HOG + Distancia <= 0.55
        opt ENABLE_LIVENESS_EAR = true
            Core->>Core: Verifica Eye Aspect Ratio >= EAR_BLINK_THRESHOLD
        end
        Core->>DB: Registra SQLite (cooldown 300s) + Firestore (save_local=False)
    end
```

---

## 🛠️ Correcciones Clave Aplicadas

* **Instancia Única Compartida (`app.py`):** Streamlit reutiliza `servidor_enrolamiento_activo`, eliminando el bug de doble instancia donde un usuario registrado vía Android no era visible en el stream hasta reiniciar.
* **Sin Doble Escritura SQLite (`firebase_manager.py`):** Parámetro `save_local=False` cuando `main_vision.py` ya registró la marca local en `Database`.
* **Seguridad de Endpoints (`main_vision.py` · `config.py`):** Validación en tiempo constante (`hmac.compare_digest`) vía `X-API-Key` cuando se configura `ENROLLMENT_API_KEY`.
* **Liveness Ocular (`calcular_ear`):** Detección opcional de ojos abiertos/parpadeo mediante 6 landmarks oculares.
* **Higiene Biométrica y Secretos:** Excluidos `serviceAccountKey.json`, `dataset/*.jpg`/`*.jpeg`, `asistencia.db` y `settings.json` con IPs personales (incluye plantillas `.example.json`).

---

## 📂 Estructura del Repositorio

```text
ai-facial-attendance-iot/
├── app.py                          # Panel interactivo Streamlit (KPIs, stream y gestión CRUD)
├── main_vision.py                  # Motor OpenCV/face_recognition + Flask API + EAR Liveness
├── config.py                       # Configuración centralizada, EAR y variables de entorno
├── db_manager.py                   # SQLite con cooldown por persona (300 s por defecto)
├── firebase_manager.py             # CRUD Cloud Firestore con fallback automático a SQLite
├── dataset/README.md               # Directorio de rostros (imágenes ignoradas en Git)
├── settings.example.json           # Plantilla de cámara y tolerancia
├── serviceAccountKey.example.json  # Plantilla de credenciales Firebase Admin
├── tests/test_attendance_core.py   # Pruebas unitarias (Cooldown, Cloud, EAR y Auth Flask)
└── requirements.txt                # Dependencias completas (incl. face-recognition y requests)
```

---

## 🚀 Instalación, Configuración y Pruebas

```bash
# 1. Instalar dependencias (Python 3.10 / 3.11)
pip install --upgrade pip "setuptools<70"
pip install dlib-bin
pip install -r requirements.txt

# 2. Configurar plantillas locales (ignoradas por Git)
cp settings.example.json settings.json
# Opcional para Firebase Firestore:
cp serviceAccountKey.example.json serviceAccountKey.json

# 3. Ejecutar suite de pruebas unitarias
python -m unittest tests/test_attendance_core.py -v

# 4. Iniciar Dashboard + servidor de enrolamiento (:5000)
run_dashboard.bat
```
