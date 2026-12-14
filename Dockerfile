FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir fastapi>=0.110.0 "uvicorn[standard]>=0.28.0" pydantic>=2.6.4 httpx>=0.27.0 flask>=3.0.0 requests>=2.31.0 numpy>=1.24.0

COPY config.py db_manager.py firebase_manager.py main_vision.py app.py ./
COPY backend_v2 ./backend_v2

RUN mkdir -p /app/dataset

EXPOSE 8000 5000

CMD ["uvicorn", "backend_v2.api_v2:app", "--host", "0.0.0.0", "--port", "8000"]
