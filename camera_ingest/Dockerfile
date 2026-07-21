# syntax=docker/dockerfile:1
FROM python:3.11-slim

WORKDIR /app

# ffmpeg (used by OpenCV RTSP backend) + librdkafka
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    librdkafka-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Environment variable defaults (override in docker-compose or k8s)
ENV RTSP_URL=rtsp://192.168.1.100:554/stream1 \
    DEVICE_ID=line1-cam01 \
    CAMERA_ID=cam01 \
    CAPTURE_INTERVAL_MS=500 \
    JPEG_QUALITY=85 \
    RECONNECT_DELAY_S=5.0 \
    MAX_RECONNECT_ATTEMPTS=10 \
    KAFKA_BOOTSTRAP_SERVERS=kafka:9092 \
    KAFKA_OUTPUT_TOPIC=camera.images

CMD ["python", "camera_service.py"]
