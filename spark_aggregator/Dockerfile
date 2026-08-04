# syntax=docker/dockerfile:1
FROM bitnami/spark:3.5

USER root

WORKDIR /app

# Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Environment variable defaults
ENV KAFKA_BOOTSTRAP_SERVERS=kafka:9092 \
    KAFKA_INPUT_TOPIC=ai.inspection.results \
    SPARK_APP_NAME=IoT-Inspection-Aggregator \
    SPARK_MASTER=local[*] \
    SPARK_CHECKPOINT_DIR=/tmp/spark_checkpoint \
    WATERMARK_DELAY="30 seconds" \
    WINDOW_DURATION="1 minute" \
    TRIGGER_INTERVAL="10 seconds" \
    NG_RATE_THRESHOLD=0.05 \
    MIN_INSPECTION_COUNT=5 \
    ALERT_ENDPOINT_URL=http://api-server:8080/api/alerts \
    ALERT_ENDPOINT_TIMEOUT_S=5.0 \
    ALERT_MAX_RETRIES=3 \
    ALERT_RETRY_BACKOFF_S=1.0 \
    POSTGRES_URL=jdbc:postgresql://postgres:5432/iot_inspection \
    POSTGRES_USER=iot \
    POSTGRES_PASSWORD=iot

CMD ["spark-submit", \
     "--packages", "org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0,org.postgresql:postgresql:42.7.3", \
     "--py-files", "/app/config.py,/app/alert_sender.py", \
     "/app/streaming_job.py"]
