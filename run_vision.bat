@echo off
title Sistema Asistencia IoT - Motor de Vision Artificial
color 0A
echo =========================================================================
echo   INICIANDO NODO DE VISION ARTIFICIAL Y RECONOCIMIENTO FACIAL
echo =========================================================================
cd /d "%~dp0"

IF EXIST "venv\Scripts\python.exe" (
    echo [*] Usando Python desde venv local...
    call venv\Scripts\activate.bat
    venv\Scripts\python.exe main_vision.py %*
) ELSE (
    echo [!] Entorno virtual 'venv' no detectado. Usando Python global...
    python main_vision.py %*
)
pause
