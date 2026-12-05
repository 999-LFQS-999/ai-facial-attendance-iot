# Guía de Instalación y Solución de Problemas en Windows

Esta guía complementa la puesta en marcha del Sistema de Asistencia IoT en sistemas Windows (Dell Inspiron / Windows 10 u 11).

---

## 1. Método Rápido y Limpio (Sin Visual Studio ni CMake)

Gracias a las ruedas precompiladas (*wheels*), en **Python 3.11** no necesitas instalar Visual Studio ni compilar C++ a mano:

```powershell
# 1. Crear el entorno virtual con Python 3.11
py -3.11 -m venv venv

# 2. Activar el entorno virtual
.\venv\Scripts\activate

# 3. Instalar herramientas de empaquetado
pip install --upgrade pip "setuptools<70"

# 4. Instalar dlib precompilado
pip install dlib-bin

# 5. Instalar face-recognition sin forzar compilación
pip install face-recognition --no-deps

# 6. Instalar el resto de dependencias
pip install face_recognition_models opencv-python numpy pandas streamlit streamlit-autorefresh Pillow

# 7. Ejecutar prueba de diagnóstico
python diagnostic_test.py
```

---

## 4. Configuración de IP Webcam (Android)

1. Conecta tu celular y tu laptop Dell a la **misma red Wi-Fi**.
2. Abre **IP Webcam** en tu celular.
3. Configuración recomendada en la app:
   - **Video preferences -> Video resolution**: `1280x720` o `640x480` (para menor latencia).
   - **Video preferences -> Quality**: `50%` a `70%`.
4. Ve al final de la pantalla y presiona **Start server**.
5. Copia la IP mostrada (ej. `http://192.168.1.15:8080`).
6. En [`config.py`](file:///e:/Git%20Hub/proyecto%20de%20tecnologias%20emergentes/config.py) asigna:
   ```python
   DEFAULT_CAMERA_SOURCE = "http://192.168.1.15:8080/video"
   ```

---

## 5. Pruebas y Puesta en Marcha

### Probar solo la Base de Datos y Cooldown:
```powershell
python db_manager.py
```

### Probar el Motor de Visión con Webcam Local (Laptop):
```powershell
python main_vision.py --source 0
```

### Probar el Motor de Visión con IP Webcam (Celular):
```powershell
python main_vision.py --source http://192.168.1.15:8080/video
```

### Iniciar el Dashboard en Tiempo Real:
```powershell
streamlit run app.py
```
Accede desde el navegador en `http://localhost:8501`.
