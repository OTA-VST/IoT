# ============================================================
# Edge AI Inference — lightweight ONNX Runtime image
# PyTorch は含まない → イメージサイズ ~400MB (PyTorch版の約1/3)
#
# GPU (Jetson/CUDA) ビルド時は以下のように変更:
#   FROM nvcr.io/nvidia/l4t-ml:r35.4.1-py3     # Jetson
#   pip install onnxruntime-gpu
# ============================================================
FROM python:3.11-slim

# System dependencies for Pillow and confluent-kafka
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgomp1 \
        libjpeg-turbo-progs \
        libgl1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY config_edge.py .
COPY inference_onnx.py .

# Model weights are mounted at runtime — not baked into the image
VOLUME ["/weights"]

CMD ["python", "inference_onnx.py"]
