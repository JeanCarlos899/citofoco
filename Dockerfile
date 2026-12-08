FROM python:3.12-slim
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 YOLO_CONFIG_DIR=/tmp/ultralytics
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir torch==2.11.0 torchvision==0.26.0 --index-url "${TORCH_INDEX}" \
    && pip install --no-cache-dir -r requirements.txt
COPY prioriza prioriza
EXPOSE 8765
CMD ["python", "-m", "prioriza.server", "--host", "0.0.0.0", "--data", "/data", "--database", "/state/demo-aula.sqlite3"]
