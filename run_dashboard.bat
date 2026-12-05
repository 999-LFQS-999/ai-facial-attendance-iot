@echo off
title Sistema Asistencia IoT - Panel de Control Streamlit
color 0B
echo =========================================================================
echo   INICIANDO PANEL DE CONTROL Y DASHBOARD STREAMLIT
echo =========================================================================
cd /d "%~dp0"

IF EXIST "venv\Scripts\streamlit.exe" (
    echo [*] Usando Streamlit desde venv local...
    call venv\Scripts\activate.bat
    venv\Scripts\streamlit.exe run app.py
) ELSE (
    echo [!] Entorno virtual 'venv' no detectado. Usando Streamlit global...
    streamlit run app.py
)
pause
