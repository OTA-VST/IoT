FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY maintenance.py .

# Run once and exit — use docker-compose restart policy or k8s CronJob for scheduling
CMD ["python", "maintenance.py"]
