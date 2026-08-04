"""
Shared configuration for dataset preparation scripts.
"""

import os

# ---------------------------------------------------------------------------
# Class definition (must match ai_inference CLASS_NAMES)
# index 0 = OK (normal), index 1+ = defect classes
# ---------------------------------------------------------------------------
CLASS_NAMES: list[str] = ["OK", "scratch", "dent", "stain"]

# ---------------------------------------------------------------------------
# Directory paths
# ---------------------------------------------------------------------------
# Root for raw (un-annotated) frames saved from Kafka
RAW_DIR: str = os.getenv("RAW_DIR", "raw_images")

# Root for the finished ImageFolder dataset
DATASET_DIR: str = os.getenv("DATASET_DIR", "dataset")

# ---------------------------------------------------------------------------
# Dataset split ratios  (must sum to 1.0)
# ---------------------------------------------------------------------------
TRAIN_RATIO: float = float(os.getenv("TRAIN_RATIO", "0.70"))
VAL_RATIO: float = float(os.getenv("VAL_RATIO", "0.20"))
TEST_RATIO: float = float(os.getenv("TEST_RATIO", "0.10"))

# ---------------------------------------------------------------------------
# Augmentation
# ---------------------------------------------------------------------------
# Target number of images per class after offline augmentation
AUG_TARGET_COUNT: int = int(os.getenv("AUG_TARGET_COUNT", "500"))

# ---------------------------------------------------------------------------
# Kafka (collect_from_kafka)
# ---------------------------------------------------------------------------
KAFKA_BOOTSTRAP_SERVERS: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC: str = os.getenv("KAFKA_TOPIC", "camera.images")
KAFKA_GROUP_ID: str = os.getenv("KAFKA_GROUP_ID", "dataset-collector")

# Maximum frames to save per run (0 = unlimited)
COLLECT_MAX_FRAMES: int = int(os.getenv("COLLECT_MAX_FRAMES", "0"))

# Minimum interval between saved frames per device (seconds)
COLLECT_FRAME_INTERVAL_S: float = float(os.getenv("COLLECT_FRAME_INTERVAL_S", "0.5"))
