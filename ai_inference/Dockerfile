# syntax=docker/dockerfile:1
FROM python:3.11-slim

WORKDIR /app

# System dependencies for Pillow / librdkafka
RUN apt-get update && apt-get install -y --no-install-recommends \
    librdkafka-dev \
    libjpeg-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# weights/ is volume-mounted at runtime; create placeholder so the path exists
RUN mkdir -p weights

# Environment variable defaults (override in docker-compose or k8s)
ENV KAFKA_BOOTSTRAP_SERVERS=kafka:9092 \
    KAFKA_INPUT_TOPIC=camera.images \
    KAFKA_OUTPUT_TOPIC=ai.inspection.results \
    KAFKA_GROUP_ID=ai-inspection-group \
    MODEL_PATH=weights/efficientnet_b0_inspection.pth \
    MODEL_NUM_CLASSES=4 \
    CLASS_NAMES=OK,scratch,dent,stain \
    CONFIDENCE_THRESHOLD=0.70

CMD ["python", "inference.py"]
