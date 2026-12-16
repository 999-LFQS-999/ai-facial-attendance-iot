<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0F172A,50:2563EB,100:F97316&height=200&section=header&text=BioGate%20IoT%20Attendance%20v2.0&fontSize=42&fontColor=F8FAFC&desc=Biometr%C3%ADa%20128D%2C%20Liveness%20EAR%2C%20Edge%20Android%20%2B%20Pre-N%C3%B3mina%20RBAC&descSize=16&descColor=DBEAFE" width="100%" />

# 👁️ BioGate IoT Attendance v2.0 (`ai-facial-attendance-iot`)

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render%20Online-00E5FF?logo=render&logoColor=black&style=for-the-badge)](https://biogate-iot-attendance-showcase.onrender.com) [![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white&style=for-the-badge)](https://www.python.org/) [![FastAPI](https://img.shields.io/badge/Hub%20API-FastAPI%20%2B%20JWT%20RBAC-009688?logo=fastapi&logoColor=white&style=for-the-badge)](https://fastapi.tiangolo.com/) [![React](https://img.shields.io/badge/Frontend-React%2018%20%2B%20Vite-2563EB?logo=react&logoColor=white&style=for-the-badge)](https://react.dev/) [![OpenCV](https://img.shields.io/badge/Visi%C3%B3n-OpenCV%20%2B%20dlib%20128D-5C3EE8?logo=opencv&logoColor=white&style=for-the-badge)](https://opencv.org/) [![Android Edge](https://img.shields.io/badge/Edge%20Node-Android%20MJPEG%20v2.0-22D3EE?logo=android&logoColor=black&style=for-the-badge)](../android-mjpeg-camera-node)

</div>

---

### 🌟 Propuesta Comercial & Ecosistema Edge-to-Hub

🌐 **Demo Interactiva en Vivo:** [https://biogate-iot-attendance-showcase.onrender.com](https://biogate-iot-attendance-showcase.onrender.com)

**BioGate IoT Attendance v2.0** transforma smartphones Android dedicados (mediante su nodo compañero **[`android-mjpeg-camera-node`](../android-mjpeg-camera-node)** v2.0) o cámaras IP/USB en una plataforma empresarial de control de asistencia **Dual-Mode**:

1. **Interactive Showcase en Render (`VITE_APP_MODE=showcase`):** Vitrina gratuita sin webcam ni `dlib` para demostrar Kiosko en puerta, telemetría Android Edge, alertas Anti-Spoofing EAR, aforo en vivo, justificaciones RRHH y pre-nómina exportable.
2. **Núcleo Productivo On-Premise (`FastAPI v2` + `OpenCV/dlib` + `SQLite WAL` + `Firebase Firestore`):** API RBAC completa (`backend_v2/`), motor de visión (`main_vision.py`) y autenticación `X-API-Key` para nodos de puerta.

---

## 🎯 5 Capacidades Empresariales Clave

1. **Turnos, Tardanzas & Justificaciones RRHH:** Evalúa `IN`/`OUT` contra horario y tolerancia (`ON_TIME` / `LATE`), permitiendo a RRHH justificar tardanzas (`Certificado Médico`, `Comisión Externa`, `Permiso Autorizado`) con trazabilidad en `audit_logs`.
2. **Alertas Anti-Spoofing por Liveness EAR:** Si el *Eye Aspect Ratio* (`ear_score < 0.21`) detecta una fotografía o pantalla, bloquea el fichaje y crea una alerta `OPEN` en `spoof_alerts` para revisión de Guardia.
3. **Aforo en Vivo ("Quién Está Dentro Ahora") & Lista de Evacuación:** Empareja entradas y salidas del día por zona/puerta y exporta un reporte HTML imprimible ante emergencias.
4. **Pre-Nómina de Horas Trabajadas y Extras (CSV):** Suma minutos trabajados y horas extra excluyendo penalización de tardanzas justificadas, descargable en CSV (`?format=csv`).
5. **Consentimiento Biométrico & Derecho al Olvido:** Bloquea cualquier enrolamiento sin consentimiento firmado y permite revocar plantillas (`REVOKED`), eliminando fotos locales sin perder el historial laboral.

---

## 🔐 Arquitectura Desacoplada por Rol (RBAC)

| Ruta SPA | Rol Autorizado | Responsabilidades Clave | Restricciones (HTTP 401/403) |
| :--- | :--- | :--- | :--- |
| `/` · `/arquitectura` | **Público** | Vitrina comercial Edge-to-Hub y acceso rápido en modo Showcase | No expone personal ni registros |
| `/kiosko` | **Terminal Pública (Sin login)** | Pantalla de bienvenida en puerta (`IN`/`OUT`, puntualidad, Liveness EAR) y simulador | Sin edición ni listados privados |
| `/guardia` | **`operador`**, `admin` | Telemetría Android `/health` (batería/FPS), aforo en vivo/evacuación, alertas EAR y enrolamiento | No crea turnos, no justifica ni ve pre-nómina |
| `/rrhh` | **`rrhh`**, `admin` | Gestión de turnos, justificación de tardanzas, Pre-Nómina CSV y Derecho al Olvido | No registra nodos cámara ni gestiona usuarios |
| `/admin` | **`admin`** | Usuarios RBAC, parámetros `EAR` / `128D`, nodos Edge y bitácora `audit_logs` | Acceso total auditado |

---

## 🏛️ Arquitectura Edge-to-Hub (Android Camera Node + BioGate Hub)

```mermaid
flowchart TD
    subgraph Edge["NODO EDGE ANDROID v2.0"]
        A["CameraX + NanoHTTPD (:8080/video · /snapshot · /health)"]
        B["OkHttp3 IO (POST /register + X-API-Key + X-Node-Id)"]
    end

    subgraph Hub["HUB CENTRAL BIOGATE v2.0"]
        C["VisionAttendanceSystem (128D HOG + Liveness EAR)"]
        D["FastAPI v2 RBAC (/api/v2/* + JWT HS256)"]
        E["SQLite WAL (Turnos, Aforo, Spoof Alerts, Audit) + Firestore"]
    end

    subgraph SPA["WEB DUAL-MODE (REACT 18 LAZY)"]
        F["Publico: Vitrina + /kiosko"]
        G["Consolas Lazy: /guardia · /rrhh · /admin"]
    end

    A -->|MJPEG + Telemetria| C
    A -->|/health| D
    B -->|Multipart JPEG| C
    C --> D --> E
    F --> D
    G -->|Bearer JWT| D
```

---

## 🔀 Flujo Anti-Spoofing, Turnos y Pre-Nómina

```mermaid
flowchart LR
    P["Rostro Detectado en Puerta"] --> C{"Consentimiento Vigente?"}
    C -->|Revocado| R1["Rechazo HTTP 403"]
    C -->|Si| L{"Liveness EAR >= 0.21?"}
    L -->|No - Foto/Pantalla| SA["Bloqueo + Alerta OPEN en /guardia"]
    L -->|Si| T["Evaluar Turno + Tolerancia"]
    T --> EV["Evento ON_TIME o LATE + Actualiza Aforo Vivo"]
    EV --> RRHH["Justificacion RRHH -> Calculo Pre-Nomina CSV"]
```

---

## 🚀 Despliegue y Verificación Local

```powershell
# 1. Pruebas Backend v1 + v2 (Cooldown, EAR, Flask Key, RBAC, Turnos, Aforo, Nómina y Olvido)
python tests/test_attendance_core.py
python tests/test_v2_biogate_rbac_and_shifts.py

# 2. Pruebas, Lint y Build Frontend SPA
npm --prefix web install
npm --prefix web test
npm --prefix web run lint
npm --prefix web run build

# 3. Producción On-Premise con Docker Compose
docker compose up --build -d
```

<div align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:F97316,50:2563EB,100:0F172A&height=110&section=footer&text=BioGate%20IoT%20Attendance%20v2.0%20%C2%B7%20Edge%20Android%20%2B%20RBAC&fontSize=18&fontColor=F8FAFC" width="100%" />
</div>
