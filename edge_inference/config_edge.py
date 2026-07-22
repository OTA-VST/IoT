"""
Configuration for the edge inference service.
All values can be overridden via environment variables.
"""
import os

# ---------------------------------------------------------------------------
# ONNX Model
# ---------------------------------------------------------------------------
MODEL_PATH: str = os.getenv("MODEL_PATH", "/weights/model.onnx")

# ONNX Runtime execution providers — ordered by preference
# Options: CUDAExecutionProvider, TensorrtExecutionProvider, CPUExecutionProvider
# Jetson: set ONNX_PROVIDERS="TensorrtExecutionProvider,CUDAExecutionProvider,CPUExecutionProvider"
_providers_env = os.getenv(
    "ONNX_PROVIDERS",
    "CUDAExecutionProvider,CPUExecutionProvider",
)
PROVIDERS: list[str] = [p.strip() for p in _providers_env.split(",") if p.strip()]

# ---------------------------------------------------------------------------
# Classes
# ---------------------------------------------------------------------------
IMAGE_SIZE: int = int(os.getenv("IMAGE_SIZE", "224"))
MODEL_NUM_CLASSES: int = int(os.getenv("MODEL_NUM_CLASSES", "4"))
CLASS_NAMES: list[str] = os.getenv("CLASS_NAMES", "OK,scratch,dent,stain").split(",")
CONFIDENCE_THRESHOLD: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.70"))

# ---------------------------------------------------------------------------
# Kafka
# ---------------------------------------------------------------------------
KAFKA_BOOTSTRAP_SERVERS: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_INPUT_TOPIC:        str = os.getenv("KAFKA_INPUT_TOPIC", "camera.images")
KAFKA_OUTPUT_TOPIC:       str = os.getenv("KAFKA_OUTPUT_TOPIC", "ai.inspection.results")
KAFKA_DLQ_TOPIC:          str = os.getenv("KAFKA_DLQ_TOPIC", "camera.images.dlq")
KAFKA_GROUP_ID:           str = os.getenv("KAFKA_GROUP_ID", "edge-inference")
KAFKA_AUTO_OFFSET_RESET:  str = os.getenv("KAFKA_AUTO_OFFSET_RESET", "latest")

# ---------------------------------------------------------------------------
# API Server
# ---------------------------------------------------------------------------
API_SERVER_URL:      str   = os.getenv("API_SERVER_URL", "")
API_KEY:             str   = os.getenv("API_KEY", "")
API_POST_TIMEOUT_S:  float = float(os.getenv("API_POST_TIMEOUT_S", "2.0"))
