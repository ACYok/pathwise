FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium \
    REMOTION_RENDER_CONCURRENCY=1

WORKDIR /workspace/backend

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    chromium \
    curl \
    ffmpeg \
    fonts-noto-cjk \
    nodejs \
    npm \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY frontend/package.json frontend/package-lock.json /workspace/frontend/
COPY frontend/remotion /workspace/frontend/remotion
RUN cd /workspace/frontend && npm ci

COPY backend/app ./app

RUN mkdir -p /workspace/backend/storage/videos /workspace/storage/videos /workspace/storage/video_specs

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
