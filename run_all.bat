@echo off
title Orquestador - Sistema de Asistencia IoT
color 0E
echo =========================================================================
echo   ORQUESTADOR GENERAL - SISTEMA DE ASISTENCIA IOT
echo =========================================================================
echo [*] Lanzando Motor de Vision (main_vision.py) en ventana independiente...
start "Nodo de Vision IoT" cmd /k "run_vision.bat"

timeout /t 2 /nobreak >nul

echo [*] Lanzando Dashboard Streamlit (app.py) en ventana independiente...
start "Dashboard Streamlit" cmd /k "run_dashboard.bat"

echo =========================================================================
echo   [OK] Ambos servicios fueron iniciados en paralelo.
echo   - Motor de Vision procesando video y base de datos.
echo   - Dashboard disponible en: http://localhost:8501
echo =========================================================================
