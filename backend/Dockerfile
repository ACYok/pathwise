FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium \
    REMOTION_RENDER_CONCURRENCY=1

WORKDIR /workspace/backend

RUN sed -i 's/deb.debian.org/mirrors.aliyun.com/g; s/security.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list.d/debian.sources

RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium \
    curl \
    ffmpeg \
    fonts-noto-cjk \
    nodejs \
    npm \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ --trusted-host mirrors.aliyun.com \
    filelock \
    fsspec \
    jinja2 \
    networkx \
    sympy \
    typing-extensions
RUN pip install --no-cache-dir --no-deps torch==2.3.1+cpu --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ --trusted-host mirrors.aliyun.com -r requirements.txt

COPY frontend/package.json frontend/package-lock.json /workspace/frontend/
COPY frontend/remotion /workspace/frontend/remotion
RUN cd /workspace/frontend && npm ci --registry=https://registry.npmmirror.com

COPY backend/app ./app
COPY scripts/seed_demo_course.py ./seed_demo_course.py

RUN mkdir -p /workspace/backend/storage/videos /workspace/backend/storage/video_specs

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
