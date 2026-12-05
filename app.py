"""
=============================================================================
PANEL DE CONTROL INTERACTIVO - SISTEMA DE ASISTENCIA IOT
=============================================================================
Dashboard en tiempo real con Streamlit, Pandas, visualización de KPIs,
gráficos de barras por miembro del equipo, tabla dinámica y refresco automático cada 10s.
"""

from __future__ import annotations
import os
import re
import sys
import unicodedata
from datetime import datetime, date
from pathlib import Path

import time
import cv2
import pandas as pd
import requests
import streamlit as st

# Importar configuración, base de datos y motor de visión
import config
from db_manager import Database, db
from firebase_manager import fb_manager
from main_vision import VisionAttendanceSystem, HAS_FACE_RECOGNITION


def sanitizar_nombre_archivo(nombre: str) -> str:
    """Sanitiza el nombre para localizar archivos en disco."""
    nfkd = unicodedata.normalize("NFKD", nombre)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    limpio = re.sub(r"[^a-zA-Z0-9]+", "_", sin_tildes).lower().strip("_")
    return limpio if limpio else "usuario"


def eliminar_persona_del_sistema(nombre_persona: str) -> dict:
    """
    Elimina integralmente a una persona:
    1. Borra todas sus fotos físicas en dataset/.
    2. Borra todos sus registros en la base de datos SQLite.
    3. Actualiza el sistema de visión en sesión si existe.
    4. Sincroniza la eliminación con el servidor Flask de main_vision.py si está corriendo.
    """
    nombre_limpio = nombre_persona.strip()
    stem_buscado = sanitizar_nombre_archivo(nombre_limpio)
    
    # 1. Eliminar fotos de dataset/
    archivos_borrados = []
    valid_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
    dataset_path = config.DATASET_DIR
    if dataset_path.exists():
        for f in list(dataset_path.iterdir()):
            if f.is_file() and f.suffix.lower() in valid_exts:
                f_persona = f.stem.replace("_", " ").replace("-", " ").title()
                f_stem = sanitizar_nombre_archivo(f.stem)
                if (
                    f_persona.lower() == nombre_limpio.lower()
                    or f_stem == stem_buscado
                    or f.stem.lower() == nombre_limpio.lower()
                ):
                    try:
                        f.unlink()
                        archivos_borrados.append(f.name)
                    except Exception as err:
                        print(f"Error borrando archivo {f.name}: {err}")

    # 2. Eliminar registros de base de datos SQLite
    _, filas_borradas, _ = db.eliminar_persona(nombre_limpio)

    # 3. Actualizar sistema de visión en sesión si existe
    if "vision_system" in st.session_state:
        try:
            vis = st.session_state["vision_system"]
            vis.eliminar_usuario(nombre_limpio)
            vis.cargar_dataset()
        except Exception:
            pass

    # 4. Notificar al servidor Flask de main_vision.py si está activo
    try:
        headers = {"X-API-Key": config.ENROLLMENT_API_KEY} if config.ENROLLMENT_API_KEY else {}
        requests.post(
            f"http://127.0.0.1:{config.FLASK_PORT}/delete",
            data={"name": nombre_limpio},
            headers=headers,
            timeout=1.0,
        )
    except Exception:
        pass

    return {
        "name": nombre_limpio,
        "files_deleted": archivos_borrados,
        "db_rows_deleted": filas_borradas,
    }


# Intentar importar autorefresh si está disponible
try:
    from streamlit_autorefresh import st_autorefresh
    HAS_AUTOREFRESH = True
except ImportError:
    HAS_AUTOREFRESH = False


@st.cache_resource
def asegurar_servidor_flask_activo():
    """
    Inicia el servidor Flask de enrolamiento en segundo plano como servicio persistente,
    garantizando que el puerto 5000 esté SIEMPRE abierto y listo para la App Android
    mientras el Dashboard Streamlit esté abierto.
    """
    if HAS_FACE_RECOGNITION:
        try:
            vis = VisionAttendanceSystem(start_server=True)
            return vis
        except Exception as e:
            print(f"[INFO] Servidor Flask background: {e}")
            return None
    return None

# Iniciar o mantener el servidor Flask en segundo plano
servidor_enrolamiento_activo = asegurar_servidor_flask_activo()


# =============================================================================
# CONFIGURACIÓN DE PÁGINA Y TEMA STREAMLIT
# =============================================================================
st.set_page_config(
    page_title="Sistema de Asistencia IoT",
    page_icon="👁️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Estilos CSS Personalizados Premium
CUSTOM_CSS = """
<style>
    /* Estilos generales */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700;800&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }
    
    .main-header {
        background: linear-gradient(135deg, #1e3a8a 0%, #0f172a 100%);
        padding: 1.5rem 2rem;
        border-radius: 12px;
        color: white;
        margin-bottom: 1.5rem;
        box-shadow: 0 4px 15px rgba(0, 0, 0, 0.2);
        border: 1px solid rgba(255, 255, 255, 0.1);
    }
    
    .main-header h1 {
        color: #f8fafc;
        font-weight: 800;
        font-size: 2.1rem;
        margin: 0;
        display: flex;
        align-items: center;
        gap: 12px;
    }
    
    .main-header p {
        color: #94a3b8;
        font-size: 0.95rem;
        margin: 5px 0 0 0;
    }
    
    /* Tarjetas de Métricas (KPIs) */
    .metric-card {
        background: rgba(30, 41, 59, 0.7);
        backdrop-filter: blur(10px);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        padding: 1.25rem 1rem;
        text-align: center;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    
    .metric-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 18px rgba(0, 0, 0, 0.25);
    }
    
    .metric-value {
        font-size: 2.2rem;
        font-weight: 700;
        color: #38bdf8;
        margin: 0.2rem 0;
    }
    
    .metric-label {
        font-size: 0.85rem;
        font-weight: 600;
        color: #cbd5e1;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    
    .metric-subtitle {
        font-size: 0.75rem;
        color: #64748b;
    }
    
    .badge-live {
        background: #10b981;
        color: white;
        padding: 3px 10px;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 700;
        display: inline-flex;
        align-items: center;
        gap: 5px;
        animation: pulse 2s infinite;
    }
    
    @keyframes pulse {
        0% { opacity: 1; }
        50% { opacity: 0.6; }
        100% { opacity: 1; }
    }
    
    /* Tabla de Asistencia Glassmorphism */
    .asistencia-table-container {
        overflow-x: auto;
        background: rgba(15, 23, 42, 0.75);
        backdrop-filter: blur(12px);
        border-radius: 12px;
        border: 1px solid rgba(255, 255, 255, 0.1);
        margin-top: 12px;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.3);
    }
    .asistencia-table {
        width: 100%;
        border-collapse: collapse;
        text-align: left;
        font-size: 14px;
    }
    .asistencia-table th {
        background: rgba(30, 41, 59, 0.95);
        color: #94a3b8;
        padding: 14px 16px;
        font-size: 12px;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        border-bottom: 2px solid rgba(56, 189, 248, 0.3);
    }
    .asistencia-table td {
        padding: 12px 16px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.06);
        color: #e2e8f0;
    }
    .asistencia-table tr:hover {
        background: rgba(56, 189, 248, 0.06);
    }
    .badge-user {
        background: rgba(56, 189, 248, 0.15);
        border: 1px solid rgba(56, 189, 248, 0.35);
        color: #38bdf8;
        padding: 4px 10px;
        border-radius: 6px;
        font-weight: 600;
        display: inline-block;
    }
    .badge-time {
        color: #34d399;
        font-family: monospace;
        font-weight: 700;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_cards_miembros(conteo_df: pd.DataFrame) -> None:
    """Renderiza barras de progreso visuales con gradientes para cada miembro sin PyArrow."""
    if conteo_df.empty:
        return
    max_asistencias = max(int(conteo_df["Total Asistencias"].max()), 1)
    filas = []
    for _, row in conteo_df.iterrows():
        nom = str(row["Nombre"])
        tot = int(row["Total Asistencias"])
        pct = int((tot / max_asistencias) * 100)
        filas.append(
            '<div style="margin-bottom: 14px;">'
            '<div style="display: flex; justify-content: space-between; margin-bottom: 6px; font-size: 14px; font-weight: 600;">'
            f'<span style="color: #f1f5f9;">👤 {nom}</span>'
            f'<span style="color: #38bdf8; font-weight: 800;">{tot} asistencia{"s" if tot != 1 else ""}</span>'
            '</div>'
            '<div style="background: rgba(255,255,255,0.08); border-radius: 8px; height: 14px; overflow: hidden; width: 100%;">'
            f'<div style="background: linear-gradient(90deg, #38bdf8, #818cf8); height: 100%; width: {pct}%; border-radius: 8px; box-shadow: 0 0 10px rgba(56, 189, 248, 0.5);"></div>'
            '</div>'
            '</div>'
        )
    html_out = f'<div style="background: rgba(15, 23, 42, 0.7); padding: 18px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.1); box-shadow: 0 4px 16px rgba(0,0,0,0.2);">{"".join(filas)}</div>'
    st.markdown(html_out, unsafe_allow_html=True)


def render_cards_horarias(conteo_df: pd.DataFrame) -> None:
    """Renderiza distribución horaria visual con gradientes sin PyArrow."""
    if conteo_df.empty:
        return
    max_acc = max(int(conteo_df["Accesos"].max()), 1)
    filas = []
    for _, row in conteo_df.iterrows():
        franja = str(row["Franja Horaria"])
        acc = int(row["Accesos"])
        pct = int((acc / max_acc) * 100)
        filas.append(
            '<div style="margin-bottom: 14px;">'
            '<div style="display: flex; justify-content: space-between; margin-bottom: 6px; font-size: 14px; font-weight: 600;">'
            f'<span style="color: #f1f5f9;">🕐 Franja {franja}</span>'
            f'<span style="color: #34d399; font-weight: 800;">{acc} acceso{"s" if acc != 1 else ""}</span>'
            '</div>'
            '<div style="background: rgba(255,255,255,0.08); border-radius: 8px; height: 14px; overflow: hidden; width: 100%;">'
            f'<div style="background: linear-gradient(90deg, #10b981, #34d399); height: 100%; width: {pct}%; border-radius: 8px; box-shadow: 0 0 10px rgba(16, 185, 129, 0.5);"></div>'
            '</div>'
            '</div>'
        )
    html_out = f'<div style="background: rgba(15, 23, 42, 0.7); padding: 18px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.1); box-shadow: 0 4px 16px rgba(0,0,0,0.2);">{"".join(filas)}</div>'
    st.markdown(html_out, unsafe_allow_html=True)


def render_tabla_html(df: pd.DataFrame) -> None:
    """Renderiza tabla estilizada de asistencias sin dependencias de PyArrow."""
    if df.empty:
        st.info("ℹ️ No hay registros para mostrar con los filtros actuales.")
        return
    filas = []
    for _, r in df.iterrows():
        rid = r.get("ID", "")
        nom = r.get("Nombre", "")
        fec = r.get("Fecha", "")
        hor = r.get("Hora", "")
        filas.append(
            '<tr>'
            f'<td style="font-weight: 700; color: #38bdf8;">#{rid}</td>'
            f'<td><span class="badge-user">👤 {nom}</span></td>'
            f'<td style="color: #cbd5e1;">📅 {fec}</td>'
            f'<td><span class="badge-time">⏱️ {hor}</span></td>'
            '</tr>'
        )
    tbody = "".join(filas)
    html_tabla = (
        '<div class="asistencia-table-container">'
        '<table class="asistencia-table">'
        '<thead>'
        '<tr>'
        '<th>ID</th>'
        '<th>Integrante</th>'
        '<th>Fecha</th>'
        '<th>Hora de Marcación</th>'
        '</tr>'
        '</thead>'
        f'<tbody>{tbody}</tbody>'
        '</table>'
        '</div>'
    )
    st.markdown(html_tabla, unsafe_allow_html=True)


# =============================================================================
# GESTIÓN DE AUTO-REFRESCO (CADA 10 SEGUNDOS)
# =============================================================================
if HAS_AUTOREFRESH:
    try:
        st_autorefresh(interval=config.AUTO_REFRESH_INTERVAL_SECONDS * 1000, key="datarefresh")
    except Exception:
        # Si pyarrow o componentes personalizados están bloqueados por directiva del sistema
        pass
else:
    pass


# =============================================================================
# BARRA LATERAL (CONFIGURACIÓN Y FILTROS)
# =============================================================================
with st.sidebar:
    st.image("https://img.icons8.com/fluency/96/facial-recognition.png", width=70)
    st.title("Asistencia IoT")
    st.caption("Nodo de Visión y Telemetría")
    
    st.markdown("---")
    st.markdown("### 📹 Configuración de Cámara IP")

    fuente_actual = config.get_camera_source()
    st.caption(f"Fuente activa: `{fuente_actual}`")

    # Selector de tipo de dispositivo
    tipo_camara = st.radio(
        "Origen del Video:",
        ["📱 Celular (IP Webcam)", "💻 Webcam Laptop (0)", "🌐 URL Personalizada"],
        index=0 if fuente_actual != "0" and "http" in fuente_actual else (1 if fuente_actual == "0" else 2),
        key="tipo_camara_radio",
    )

    nueva_fuente = fuente_actual
    if tipo_camara == "📱 Celular (IP Webcam)":
        ip_default = fuente_actual if fuente_actual != "0" else "192.168.1.4:8080"
        # Limpiar prefijo/sufijo para input amigable
        ip_limpia = ip_default.replace("http://", "").replace("/video", "")
        ip_input = st.text_input(
            "IP y Puerto del Celular:",
            value=ip_limpia,
            help="Ejemplo: 192.168.1.15:8080 o solo 192.168.1.15",
            placeholder="192.168.1.4:8080",
        )
        nueva_fuente = config.format_camera_source(ip_input)
    elif tipo_camara == "💻 Webcam Laptop (0)":
        nueva_fuente = "0"
        st.caption("Usa la cámara web integrada de tu laptop.")
    else:
        nueva_fuente = st.text_input(
            "URL Completa del Stream:",
            value=fuente_actual,
            placeholder="http://192.168.1.4:8080/video",
        )

    # Botones de acción
    col_btn1, col_btn2 = st.columns(2)
    with col_btn1:
        if st.button("💾 Guardar IP", use_container_width=True, type="primary"):
            url_guardada = config.set_camera_source(nueva_fuente)
            st.success(f"Guardado: `{url_guardada}`")
            st.toast("✅ Configuración de cámara guardada con éxito", icon="💾")
            st.rerun()

    with col_btn2:
        if st.button("🧪 Probar", use_container_width=True):
            st.session_state["probar_camara_target"] = nueva_fuente

    # Prueba de conexión si fue solicitada
    if "probar_camara_target" in st.session_state:
        target_test = st.session_state["probar_camara_target"]
        with st.spinner(f"Probando conexión a `{target_test}`..."):
            try:
                import cv2
                src_val = int(target_test) if str(target_test).isdigit() else str(target_test)
                cap = cv2.VideoCapture(src_val)
                # Configurar timeout corto en OpenCV
                cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 3000)
                
                if cap.isOpened():
                    ret, frame = cap.read()
                    cap.release()
                    if ret and frame is not None:
                        h, w, _ = frame.shape
                        st.success(f"✅ ¡Conectado! ({w}x{h})")
                        # Convertir BGR a RGB para mostrar en Streamlit
                        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        st.image(frame_rgb, caption="Vista previa en vivo", use_container_width=True)
                    else:
                        st.warning("⚠️ Cámara abierta pero no entregó video.")
                else:
                    st.error("❌ No se pudo conectar.")
                    st.caption("Verifica que IP Webcam tenga 'Start Server' activo y ambos dispositivos estén en la misma red Wi-Fi.")
            except Exception as ex:
                st.error(f"Error al probar: {ex}")

    st.markdown("---")
    st.markdown("### ⚙️ Parámetros del Sistema")
    st.info(
        f"**Cámara activa:** `{config.get_camera_source()}`\n\n"
        f"**Cooldown:** `{config.COOLDOWN_SECONDS // 60} minutos`\n\n"
        f"**Frecuencia Refresco:** `{config.AUTO_REFRESH_INTERVAL_SECONDS} seg`"
    )

    # Bloque visible de la IP para Enrolamiento Remoto desde la App Android
    local_ip = config.get_local_ip()
    register_url = config.get_register_url(local_ip)

    st.markdown("---")
    st.markdown("### 📱 IP para la App Android")
    st.markdown(
        f"""
        <div style="background: rgba(30, 58, 138, 0.4); border: 1px solid rgba(56, 189, 248, 0.4); border-radius: 8px; padding: 12px; margin-bottom: 8px;">
            <div style="font-size: 0.75rem; color: #94a3b8; text-transform: uppercase; font-weight: 700;">👉 Escribe SOLO esta IP en tu celular:</div>
            <div style="font-size: 1.4rem; color: #38bdf8; font-weight: 800; font-family: monospace; margin: 4px 0;">{local_ip}</div>
            <div style="font-size: 0.75rem; color: #cbd5e1;">(La app agrega automáticamente el puerto :5000)</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption("Copiar solo la IP:")
    st.code(local_ip, language="bash")

    st.markdown("---")
    st.markdown("### 🔍 Filtros de Búsqueda")
    
    # Filtro de fecha
    filtro_fecha = st.date_input("Filtrar por Fecha", value=date.today())
    filtro_fecha_str = filtro_fecha.strftime("%Y-%m-%d")

    # Botón de recarga manual
    if st.button("🔄 Recargar Datos Ahora", use_container_width=True):
        st.rerun()

    st.markdown("---")
    st.caption("Tecnologías Emergentes © 2026")


# =============================================================================
# ENCABEZADO PRINCIPAL
# =============================================================================
col_h1, col_h2 = st.columns([4, 1])
with col_h1:
    st.markdown(
        f"""
        <div class="main-header">
            <h1>👁️ {config.DASHBOARD_TITLE}</h1>
            <p>Sistema distribuido de reconocimiento facial en tiempo real sobre nodo Wi-Fi y persistencia SQLite3.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
with col_h2:
    ahora = datetime.now()
    st.markdown(
        f"""
        <div style="text-align: right; padding-top: 10px;">
            <div class="badge-live">● EN VIVO</div>
            <div style="font-size: 0.85rem; color: #94a3b8; margin-top: 8px;">
                Hora Local: <b>{ahora.strftime('%H:%M:%S')}</b><br>
                Fecha: <b>{ahora.strftime('%d/%m/%Y')}</b>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# Banner destacado con la Dirección IP para ingresar en Android
local_ip = config.get_local_ip()
register_url = config.get_register_url(local_ip)
st.markdown(
    f"""
    <div style="background: linear-gradient(90deg, rgba(14, 116, 144, 0.35) 0%, rgba(15, 23, 42, 0.85) 100%); border-left: 5px solid #06b6d4; padding: 12px 18px; border-radius: 10px; margin-bottom: 20px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; box-shadow: 0 4px 12px rgba(0,0,0,0.15);">
        <div>
            <div style="font-weight: 700; color: #f1f5f9; font-size: 0.95rem; display: flex; align-items: center; gap: 6px;">
                <span>📱</span> Dirección IP para ingresar en la App Android (Campo 'IP Laptop'):
            </div>
            <div style="color: #94a3b8; font-size: 0.85rem; margin-top: 2px;">
                En tu celular solo escribe la IP: <b style="color: #38bdf8; font-size: 1rem; font-family: monospace;">{local_ip}</b> &nbsp;|&nbsp; <i>(Android enviará a {register_url})</i>
            </div>
        </div>
        <div style="background: rgba(15, 23, 42, 0.9); border: 1px solid rgba(6, 182, 212, 0.5); padding: 8px 16px; border-radius: 8px; font-family: monospace; font-size: 1.1rem; color: #22d3ee; font-weight: 800; display: flex; align-items: center; gap: 8px;">
            <span>IP:</span> <span>{local_ip}</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


# =============================================================================
# CARGA DE DATOS DESDE FIREBASE FIRESTORE (CLOUD) O SQLITE LOCAL
# =============================================================================
try:
    df_todos = fb_manager.obtener_asistencias_df()
    if not isinstance(df_todos, pd.DataFrame):
        df_todos = pd.DataFrame(df_todos)

    kpis = db.obtener_kpis_hoy()
    if fb_manager.conectado and not df_todos.empty and "Fecha" in df_todos.columns:
        hoy_str = str(date.today())
        df_cloud_hoy = df_todos[df_todos["Fecha"] == hoy_str]
        kpis["total_hoy"] = len(df_cloud_hoy)
        kpis["unicos_hoy"] = df_cloud_hoy["Nombre"].nunique() if not df_cloud_hoy.empty else 0
        if not df_cloud_hoy.empty:
            ult_row = df_cloud_hoy.iloc[0]
            kpis["ultima_persona"] = f"{ult_row.get('Nombre', '')} ({ult_row.get('Hora', '')})"
except Exception as e:
    st.error(f"Error al conectar con la base de datos: {e}")
    df_todos = pd.DataFrame(columns=["ID", "Nombre", "Fecha", "Hora", "Estado", "Nota", "Timestamp"])
    kpis = {"total_hoy": 0, "unicos_hoy": 0, "ultima_persona": "Sin conexión", "fecha_actual": str(date.today())}


# =============================================================================
# SECCIÓN DE KPIS / MÉTRICAS CLAVE
# =============================================================================
kpi1, kpi2, kpi3, kpi4 = st.columns(4)

with kpi1:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Total Registros Hoy</div>
            <div class="metric-value">{kpis['total_hoy']}</div>
            <div class="metric-subtitle">Validaciones procesadas</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with kpi2:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Miembros Detectados</div>
            <div class="metric-value">{kpis['unicos_hoy']}</div>
            <div class="metric-subtitle">Personas únicas hoy</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with kpi3:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Último Registro</div>
            <div class="metric-value" style="font-size: 1.4rem; padding: 0.5rem 0;">{kpis['ultima_persona']}</div>
            <div class="metric-subtitle">Último acceso verificado</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with kpi4:
    total_historico = len(df_todos)
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">Historial Total</div>
            <div class="metric-value">{total_historico}</div>
            <div class="metric-subtitle">Registros en BD</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)


# =============================================================================
# MONITOR DE CÁMARA Y RECONOCIMIENTO EN VIVO DIRECTO EN EL PANEL
# =============================================================================
st.markdown("---")
col_cam_head1, col_cam_head2 = st.columns([3, 1])
with col_cam_head1:
    st.subheader("📹 Transmisión en Vivo del Nodo de Visión")
    st.caption("Visualiza directamente en el navegador lo que la cámara está capturando con detección y reconocimiento en tiempo real.")
with col_cam_head2:
    cam_activa_label = config.get_camera_source()
    st.markdown(f"<div style='text-align: right; padding-top: 10px;'><span class='badge-live'>● CÁMARA: {cam_activa_label}</span></div>", unsafe_allow_html=True)

col_video, col_info_feed = st.columns([3, 2])

with col_video:
    # Controles de transmisión
    col_c1, col_c2 = st.columns(2)
    with col_c1:
        if not st.session_state.get("streaming_activa", False):
            if st.button("▶️ Iniciar Video en Vivo", type="primary", use_container_width=True):
                st.session_state["streaming_activa"] = True
                st.rerun()
        else:
            if st.button("⏹️ Detener Transmisión", type="secondary", use_container_width=True):
                st.session_state["streaming_activa"] = False
                st.rerun()

    with col_c2:
        auto_registrar = st.checkbox(
            "Registrar Asistencias en BD",
            value=True,
            help="Registra automáticamente en SQLite si se reconoce a un miembro con cooldown de 5 min.",
        )

    # Contenedor para el frame de video
    video_container = st.empty()
    status_container = st.empty()

with col_info_feed:
    st.markdown("#### ℹ️ Estado del Sistema de Visión")
    st.info(
        f"**Fuente Conectada:** `{cam_activa_label}`\n\n"
        f"**Resolución recomendada:** 1280x720 o 640x480\n\n"
        f"**Cooldown por persona:** {config.COOLDOWN_SECONDS // 60} minutos\n\n"
        f"**Tolerancia de Reconocimiento:** `{config.FACE_MATCH_TOLERANCE}`"
    )

    # Reutilizar la instancia compartida de Flask para que enrolamientos en vivo actualicen el dashboard
    if "vision_system" not in st.session_state:
        if servidor_enrolamiento_activo is not None:
            servidor_enrolamiento_activo.camera_source = VisionAttendanceSystem._parse_camera_source(cam_activa_label)
            st.session_state["vision_system"] = servidor_enrolamiento_activo
        else:
            st.session_state["vision_system"] = VisionAttendanceSystem(
                camera_source=cam_activa_label,
                start_server=False,
            )
    vis_sys = st.session_state["vision_system"]
    
    miembros_cargados = sorted(list(set(vis_sys.known_face_names)))
    if miembros_cargados:
        st.success(f"👥 **{len(miembros_cargados)} Integrantes en Memoria:**\n- " + "\n- ".join(miembros_cargados))
    else:
        st.warning("⚠️ No se encontraron rostros en la carpeta `dataset/`.")

# Lógica del bucle de transmisión en vivo dentro de Streamlit
if st.session_state.get("streaming_activa", False):
    fuente_actual = config.get_camera_source()
    src = int(fuente_actual) if str(fuente_actual).isdigit() else str(fuente_actual)
    
    cap = cv2.VideoCapture(src)
    if isinstance(fuente_actual, str) and ("http" in fuente_actual or "rtsp" in fuente_actual):
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    if not cap.isOpened():
        video_container.error(f"❌ No se pudo conectar a la cámara `{fuente_actual}`. Verifica la IP del celular en la barra lateral o que IP Webcam esté encendido.")
        st.session_state["streaming_activa"] = False
    else:
        frame_count = 0
        locs, names = [], []
        
        try:
            while st.session_state.get("streaming_activa", False):
                ret, frame = cap.read()
                if not ret or frame is None:
                    status_container.warning("⚠️ Esperando señal de video...")
                    time.sleep(0.05)
                    continue

                frame_count += 1
                should_detect = (frame_count % vis_sys.process_every_n == 0)

                frame_proc, locs, names = vis_sys.procesar_frame(
                    frame,
                    detectar_rostros=should_detect,
                    registrar_bd=auto_registrar,
                    last_locations=locs,
                    last_names=names,
                )

                # Convertir BGR a RGB para mostrar en Streamlit
                frame_rgb = cv2.cvtColor(frame_proc, cv2.COLOR_BGR2RGB)
                video_container.image(frame_rgb, use_container_width=True)

                if names:
                    status_container.success(f"👤 Rostro(s) en cuadro: **{', '.join(names)}**")
                else:
                    status_container.caption("🔍 Monitoreando... Sin personas frente a la cámara.")

                time.sleep(0.02)
        except Exception as err:
            status_container.error(f"Error en flujo: {err}")
        finally:
            cap.release()
else:
    video_container.image(
        "https://images.unsplash.com/photo-1550751827-4bd374c3f58b?auto=format&fit=crop&w=800&q=80",
        caption="Transmisión en espera. Presiona '▶️ Iniciar Video en Vivo' para ver la cámara en el panel.",
        use_container_width=True,
    )

st.markdown("<br>", unsafe_allow_html=True)



# =============================================================================
# SECCIÓN DE GRÁFICOS Y ANÁLISIS VISUAL
# =============================================================================
col_graf1, col_graf2 = st.columns([3, 2])

with col_graf1:
    st.subheader("📊 Registros por Miembro del Equipo (Hoy)")
    if not df_todos.empty and "Fecha" in df_todos.columns:
        df_hoy = df_todos[df_todos["Fecha"] == kpis["fecha_actual"]]
        if not df_hoy.empty:
            conteo_hoy = df_hoy["Nombre"].value_counts().reset_index()
            conteo_hoy.columns = ["Nombre", "Total Asistencias"]
            render_cards_miembros(conteo_hoy)
        else:
            st.info("ℹ️ Aún no hay registros de asistencia en el día de hoy.")
    else:
        st.info("ℹ️ La base de datos está vacía. Inicia 'main_vision.py' para registrar asistencias.")

with col_graf2:
    st.subheader("⏱️ Distribución Horaria de Asistencias")
    if not df_todos.empty and "Fecha" in df_todos.columns and "Hora" in df_todos.columns:
        df_hoy = df_todos[df_todos["Fecha"] == kpis["fecha_actual"]].copy()
        if not df_hoy.empty:
            df_hoy["Hora_HH"] = df_hoy["Hora"].str.slice(0, 2) + ":00"
            conteo_horas = df_hoy["Hora_HH"].value_counts().sort_index().reset_index()
            conteo_horas.columns = ["Franja Horaria", "Accesos"]
            render_cards_horarias(conteo_horas)
        else:
            st.caption("Esperando registros para graficar distribución por hora.")
    else:
        st.caption("Sin datos para distribución horaria.")


# =============================================================================
# TABLA DE DATOS INTERACTIVA Y DESCARGAS
# =============================================================================
st.markdown("---")
st.subheader("📋 Registro Detallado de Asistencias (Tiempo Real)")

# Controles de filtro
col_f1, col_f2 = st.columns([2, 2])
with col_f1:
    ver_todo_historial = st.checkbox("📅 Ver Histórico Completo (Todas las fechas)", value=True, key="chk_ver_todo")
with col_f2:
    if not df_todos.empty and "Nombre" in df_todos.columns:
        personas_disponibles = ["Todos"] + sorted(df_todos["Nombre"].unique().tolist())
    else:
        personas_disponibles = ["Todos"]
    persona_seleccionada = st.selectbox("Filtrar por Integrante:", personas_disponibles, key="select_filtro_persona")

if not df_todos.empty and "Fecha" in df_todos.columns:
    if ver_todo_historial:
        df_filtrado = df_todos.copy()
        label_fecha = "todas las fechas registradas"
    else:
        df_filtrado = df_todos[df_todos["Fecha"] == filtro_fecha_str].copy()
        label_fecha = f"la fecha {filtro_fecha_str}"
    
    if persona_seleccionada != "Todos":
        df_filtrado = df_filtrado[df_filtrado["Nombre"] == persona_seleccionada]

    # Mostrar métricas del filtro
    col_t1, col_t2 = st.columns([3, 1])
    with col_t1:
        st.write(f"Mostrando **{len(df_filtrado)}** registros para **{label_fecha}**")
    with col_t2:
        if not df_filtrado.empty:
            csv_data = df_filtrado.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="📥 Descargar CSV",
                data=csv_data,
                file_name=f"asistencia_{filtro_fecha_str}.csv",
                mime="text/csv",
                use_container_width=True,
            )

    # Tabla visual estilizada 100% segura sin PyArrow
    render_tabla_html(df_filtrado)
else:
    st.warning("No se encontraron registros en la base de datos.")


# =============================================================================
# SECCIÓN DE GESTIÓN Y ENROLAMIENTO DE MIEMBROS
# =============================================================================
st.markdown("---")
st.subheader("👥 Gestión de Miembros y Enrolamiento Biométrico")

# Obtener fotos del dataset
dataset_path = config.DATASET_DIR
fotos_dataset = {}
if dataset_path.exists():
    valid_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
    for f in dataset_path.iterdir():
        if f.is_file() and f.suffix.lower() in valid_exts:
            nombre_f = f.stem.replace("_", " ").replace("-", " ").title()
            fotos_dataset[nombre_f] = f

# Obtener nombres registrados en la base de datos
nombres_en_bd = []
if not df_todos.empty and "Nombre" in df_todos.columns:
    nombres_en_bd = sorted(df_todos["Nombre"].unique().tolist())

# Total unificado de miembros
todos_los_miembros = sorted(list(set(list(fotos_dataset.keys()) + nombres_en_bd)))

tab_galeria, tab_agregar, tab_crear_asistencia, tab_actualizar, tab_eliminar, tab_cloud, tab_guia_app = st.tabs([
    "📁 Galería de Miembros (Dataset)", 
    "➕ Enrolar Rostro (Foto)",
    "📝 Crear Asistencia (C)",
    "✏️ Modificar / Justificar (U)",
    "🗑️ Eliminar Registro o Miembro (D)",
    "☁️ Estado Firebase Cloud",
    "📱 Guía App Android",
])

with tab_galeria:
    if fotos_dataset:
        st.write(f"Se encontraron **{len(fotos_dataset)}** personas con foto biométrica en `dataset/`:")
        cols_gallery = st.columns(min(len(fotos_dataset), 4))
        for idx, (nombre_miembro, archivo_foto) in enumerate(fotos_dataset.items()):
            with cols_gallery[idx % len(cols_gallery)]:
                st.image(str(archivo_foto), caption=nombre_miembro, use_container_width=True)
                conteo_asistencias = (
                    len(df_todos[df_todos["Nombre"] == nombre_miembro])
                    if not df_todos.empty and "Nombre" in df_todos.columns
                    else 0
                )
                st.caption(f"📊 Asistencias acumuladas: **{conteo_asistencias}**")
                
                # Botón de eliminación rápida directa
                with st.popover(f"🗑️ Eliminar a {nombre_miembro}"):
                    st.warning(f"¿Estás seguro de eliminar a **{nombre_miembro}**?")
                    st.caption("Se borrará su foto física y todas sus asistencias de la base de datos y Cloud.")
                    if st.button("Confirmar Eliminación", key=f"btn_del_pop_{idx}", type="primary"):
                        res = eliminar_persona_del_sistema(nombre_miembro)
                        fb_manager.eliminar_miembro_completo_cloud(nombre_miembro)
                        st.toast(f"🗑️ {nombre_miembro} eliminado completamente", icon="✅")
                        st.success(f"✅ Se eliminó la foto `{archivo_foto.name}` y {res['db_rows_deleted']} registros de asistencia.")
                        time.sleep(1.0)
                        st.rerun()
    else:
        st.info("ℹ️ No hay imágenes en la carpeta `dataset/`. Registra personas desde la App Android o desde la pestaña '➕ Enrolar Rostro'.")

with tab_agregar:
    st.markdown("#### ➕ Enrolar Nueva Persona (Biometría Facial)")
    st.write("Sube una foto frontal para entrenar el modelo de reconocimiento facial en caliente:")
    
    col_add1, col_add2 = st.columns([2, 2])
    with col_add1:
        nombre_nuevo_input = st.text_input("Nombre Completo:", placeholder="Ej: Luis Quispe", key="input_nombre_enrolar")
        cargo_input = st.text_input("Cargo / Rol:", value="Estudiante / Desarrollador", key="input_cargo_enrolar")
        archivo_subido = st.file_uploader("Foto frontal (JPEG / PNG):", type=["jpg", "jpeg", "png", "webp"], key="upload_foto_enrolar")
        
        if st.button("💾 Guardar y Enrolar en Cloud", type="primary", use_container_width=True):
            if not nombre_nuevo_input or not nombre_nuevo_input.strip():
                st.error("❌ Por favor escribe el nombre de la persona.")
            elif archivo_subido is None:
                st.error("❌ Por favor sube una foto con el rostro.")
            else:
                with st.spinner("Procesando imagen, encoding y sincronizando con Firebase..."):
                    bytes_foto = archivo_subido.read()
                    stem_guardar = sanitizar_nombre_archivo(nombre_nuevo_input)
                    ext = Path(archivo_subido.name).suffix.lower() if archivo_subido.name else ".jpg"
                    if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
                        ext = ".jpg"
                    
                    # Guardar físicamente en dataset/
                    dataset_path.mkdir(parents=True, exist_ok=True)
                    ruta_destino = dataset_path / f"{stem_guardar}{ext}"
                    with open(ruta_destino, "wb") as f_out:
                        f_out.write(bytes_foto)
                    
                    # Sincronizar ficha en Firebase Firestore
                    fb_manager.enrolar_miembro_cloud(nombre_nuevo_input.strip(), cargo=cargo_input, foto_archivo=ruta_destino.name)
                    
                    # Notificar a Flask de main_vision.py si está corriendo
                    try:
                        requests.post(
                            f"http://127.0.0.1:{config.FLASK_PORT}/register",
                            data={"name": nombre_nuevo_input.strip()},
                            files={"photo": (ruta_destino.name, bytes_foto, "image/jpeg")},
                            timeout=2.0
                        )
                    except Exception:
                        pass
                    
                    st.toast(f"✅ {nombre_nuevo_input} enrolado exitosamente!", icon="🎉")
                    st.success(f"✅ ¡Rostro de **{nombre_nuevo_input}** guardado en `{ruta_destino.name}` y sincronizado con Cloud!")
                    time.sleep(1.2)
                    st.rerun()

    with col_add2:
        if archivo_subido is not None:
            st.image(archivo_subido, caption="Vista previa de la foto a enrolar", width=220)
        else:
            st.info("ℹ️ Recomendación: Foto frontal con buena iluminación y sin accesorios que cubran el rostro (gorras, lentes oscuros).")

with tab_crear_asistencia:
    st.markdown("#### 📝 [C] Crear / Registrar Asistencia Manual en Tiempo Real")
    st.write("Permite insertar un nuevo registro de asistencia directamente en **Firebase Firestore** y en la base de datos local:")
    
    col_c1, col_c2 = st.columns([2, 2])
    with col_c1:
        if todos_los_miembros:
            nombre_crear = st.selectbox("Seleccionar Integrante:", ["-- Escribir nuevo nombre --"] + todos_los_miembros, key="sel_crear_asist")
            if nombre_crear == "-- Escribir nuevo nombre --":
                nombre_crear = st.text_input("Escribe el nombre:", placeholder="Ej. Carlos Mendoza", key="input_crear_custom")
        else:
            nombre_crear = st.text_input("Nombre de la Persona:", placeholder="Ej. Carlos Mendoza", key="input_crear_asist")
            
        estado_crear = st.selectbox("Estado de Asistencia:", ["Presente", "Tardanza", "Justificado"], index=0, key="sel_estado_crear")
        nota_crear = st.text_input("Nota / Justificación (Opcional):", placeholder="Ej: Marcación manual autorizada", key="input_nota_crear")
        
        if st.button("🚀 Insertar Asistencia en Firebase Cloud", type="primary", use_container_width=True):
            if not nombre_crear or not str(nombre_crear).strip():
                st.error("❌ Por favor especifica un nombre válido.")
            else:
                with st.spinner("Escribiendo en Firebase Firestore..."):
                    ok_c, msg_c, _ = fb_manager.registrar_asistencia_cloud(nombre_crear.strip(), estado=estado_crear, nota=nota_crear)
                    st.toast("✅ Asistencia creada exitosamente!", icon="☁️")
                    st.success(f"✅ {msg_c}")
                    time.sleep(1.0)
                    st.rerun()
    with col_c2:
        st.info(
            "**Detalles de la Operación CREATE:**\n\n"
            "- Genera un timestamp ISO exacto.\n"
            "- Escribe en la colección `asistencias` de Firebase Firestore.\n"
            "- Actualiza instantáneamente los KPIs y el panel analítico."
        )

with tab_actualizar:
    st.markdown("#### ✏️ [U] Actualizar / Modificar Asistencia o Justificar Falta")
    st.write("Permite editar el estado (ej. cambiar a *Justificado* o *Tardanza*) y añadir notas a cualquier registro en tiempo real:")
    
    if not df_todos.empty and "ID_Doc" in df_todos.columns:
        col_u1, col_u2 = st.columns([2, 2])
        with col_u1:
            # Lista de registros para seleccionar
            opciones_asistencias = []
            mapa_registros = {}
            for idx, r in df_todos.iterrows():
                doc_id = str(r.get("ID_Doc", r.get("ID", idx)))
                label = f"#{r.get('ID', idx)} - {r.get('Nombre', '')} ({r.get('Fecha', '')} {r.get('Hora', '')}) - [{r.get('Estado', 'Presente')}]"
                opciones_asistencias.append(label)
                mapa_registros[label] = r
                
            asist_sel_label = st.selectbox("Seleccionar Registro a Modificar:", opciones_asistencias, key="sel_asist_modificar")
            registro_actual = mapa_registros[asist_sel_label]
            doc_id_actual = str(registro_actual.get("ID_Doc", registro_actual.get("ID", "")))
            
            estado_actual = str(registro_actual.get("Estado", "Presente"))
            estados_posibles = ["Presente", "Tardanza", "Justificado", "Falta Justificada", "Permiso Especial"]
            idx_estado = estados_posibles.index(estado_actual) if estado_actual in estados_posibles else 0
            
            nuevo_estado = st.selectbox("Nuevo Estado:", estados_posibles, index=idx_estado, key="sel_nuevo_estado")
            nueva_nota = st.text_area("Nota / Motivo del Cambio:", value=str(registro_actual.get("Nota", "")), placeholder="Ej: Certificado médico presentado", key="area_nueva_nota")
            
            if st.button("💾 Guardar Cambios en Firebase Firestore", type="primary", use_container_width=True):
                with st.spinner("Actualizando documento en Firestore..."):
                    ok_u, msg_u = fb_manager.actualizar_asistencia_cloud(doc_id_actual, nuevo_estado, nueva_nota)
                    st.toast("✅ Asistencia actualizada", icon="✏️")
                    st.success(f"✅ {msg_u}")
                    time.sleep(1.0)
                    st.rerun()
        with col_u2:
            st.markdown(
                f"""
                <div style="background: rgba(15, 23, 42, 0.7); padding: 16px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.1);">
                    <h5 style="color: #38bdf8; margin-top: 0;">📋 Ficha del Registro</h5>
                    <p><b>ID de Documento:</b> <code>{doc_id_actual}</code></p>
                    <p><b>Integrante:</b> 👤 {registro_actual.get('Nombre', '')}</p>
                    <p><b>Fecha y Hora:</b> 📅 {registro_actual.get('Fecha', '')} | ⏱️ {registro_actual.get('Hora', '')}</p>
                    <p><b>Estado Actual:</b> <span class="badge-user">{registro_actual.get('Estado', 'Presente')}</span></p>
                    <p><b>Nota:</b> <i>{registro_actual.get('Nota', 'Sin nota')}</i></p>
                </div>
                """,
                unsafe_allow_html=True
            )
    else:
        st.info("ℹ️ No hay registros de asistencia en la base de datos para modificar.")

with tab_eliminar:
    st.markdown("#### 🗑️ [D] Eliminar Registro Individual o Purgar Miembro")
    st.write("Elimina registros de asistencia específicos o borra integralmente a un usuario de Firestore y SQLite:")
    
    subtab_del1, subtab_del2 = st.tabs(["Eliminar Asistencia Individual", "Eliminar Miembro Completo"])
    
    with subtab_del1:
        if not df_todos.empty:
            col_d1, col_d2 = st.columns([3, 2])
            with col_d1:
                opciones_del_asist = [
                    f"#{r.get('ID', i)} - {r.get('Nombre', '')} ({r.get('Fecha', '')} {r.get('Hora', '')})"
                    for i, r in df_todos.iterrows()
                ]
                sel_del_label = st.selectbox("Selecciona la asistencia a eliminar:", opciones_del_asist, key="sel_del_asist_ind")
                idx_sel_del = opciones_del_asist.index(sel_del_label)
                doc_id_del = str(df_todos.iloc[idx_sel_del].get("ID_Doc", df_todos.iloc[idx_sel_del].get("ID", "")))
                
                if st.button("🚨 Eliminar Asistencia Seleccionada", type="primary", key="btn_del_indiv"):
                    ok_d, msg_d = fb_manager.eliminar_asistencia_cloud(doc_id_del)
                    st.toast("🗑️ Asistencia eliminada", icon="✅")
                    st.success(f"✅ {msg_d}")
                    time.sleep(1.0)
                    st.rerun()
        else:
            st.info("No hay asistencias para eliminar.")
            
    with subtab_del2:
        if todos_los_miembros:
            col_del1, col_del2 = st.columns([3, 2])
            with col_del1:
                persona_sel = st.selectbox("Selecciona el miembro a eliminar por completo:", todos_los_miembros, key="select_persona_eliminar")
                tiene_foto = persona_sel in fotos_dataset
                filas_persona = len(df_todos[df_todos["Nombre"] == persona_sel]) if not df_todos.empty and "Nombre" in df_todos.columns else 0
                
                st.info(
                    f"**Resumen de la purga integral:**\n\n"
                    f"- **Nombre:** `{persona_sel}`\n"
                    f"- **Foto:** {'✅ `' + fotos_dataset[persona_sel].name + '`' if tiene_foto else '❌ Sin foto'}\n"
                    f"- **Historial Firestore / SQLite:** `{filas_persona} registros`"
                )
                
                confirmacion = st.checkbox(f"⚠️ Confirmo que deseo borrar a **{persona_sel}**", key="chk_confirmar_borrado")
                if st.button(f"🚨 Eliminar Permanentemente a '{persona_sel}'", type="primary", disabled=not confirmacion, use_container_width=True):
                    with st.spinner(f"Purgando datos de {persona_sel}..."):
                        res = eliminar_persona_del_sistema(persona_sel)
                        fb_manager.eliminar_miembro_completo_cloud(persona_sel)
                        st.toast(f"✅ {persona_sel} eliminado exitosamente", icon="🗑️")
                        st.success(f"✅ **{persona_sel}** fue eliminado completamente.")
                        time.sleep(1.2)
                        st.rerun()
            with col_del2:
                if tiene_foto:
                    st.write("**Foto Biométrica Actual:**")
                    st.image(str(fotos_dataset[persona_sel]), caption=persona_sel, width=240)
        else:
            st.info("No hay personas registradas.")

with tab_cloud:
    st.markdown("#### ☁️ Estado de Conexión Google Firebase Firestore")
    
    col_cl1, col_cl2 = st.columns([3, 2])
    with col_cl1:
        if fb_manager.conectado:
            st.success("🟢 **Conexión Activa con Firebase Firestore (Cloud)**")
            st.write("Todas las asistencias y modificaciones se sincronizan en la nube en tiempo real.")
        else:
            st.warning("🟠 **Operando en Modo Local (SQLite con fallback)**")
            st.write(
                "Para activar Firebase Firestore en tiempo real:\n"
                "1. Ve a [Firebase Console](https://console.firebase.google.com/).\n"
                "2. Descarga tu archivo de credenciales `serviceAccountKey.json`.\n"
                "3. Colócalo en la carpeta raíz del proyecto."
            )
            
        st.markdown("---")
        st.markdown("##### 📁 Archivo de Credenciales:")
        key_existe = (config.BASE_DIR / "serviceAccountKey.json").exists()
        if key_existe:
            st.success("✅ `serviceAccountKey.json` detectado en el directorio.")
        else:
            st.info("ℹ️ Esperando `serviceAccountKey.json` en la carpeta raíz.")
            
    with col_cl2:
        st.markdown(
            """
            <div style="background: rgba(15, 23, 42, 0.7); padding: 16px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.1);">
                <h5 style="color: #38bdf8; margin-top: 0;">🚀 Despliegue en Streamlit Cloud</h5>
                <p>1. Sube tu código a <b>GitHub</b>.</p>
                <p>2. Entra a <a href="https://share.streamlit.io" target="_blank" style="color: #38bdf8;">share.streamlit.io</a>.</p>
                <p>3. Selecciona tu repositorio y dale <b>Deploy</b>.</p>
            </div>
            """,
            unsafe_allow_html=True
        )

with tab_guia_app:
    st.markdown("#### 📱 Configuración de Conexión para App Android")
    st.write("Para registrar nuevos integrantes desde la app Android, ingresa la siguiente dirección IP en la app:")

    col_ip1, col_ip2, col_ip3 = st.columns(3)
    with col_ip1:
        st.metric("📡 IP de la Laptop", local_ip)
    with col_ip2:
        st.metric("🚪 Puerto Flask", f"{config.FLASK_PORT}")
    with col_ip3:
        st.metric("🛣️ Endpoint", "/register")

    st.markdown("---")
    st.markdown("##### 🌐 URL Completa de Registro:")
    st.code(register_url, language="bash")

