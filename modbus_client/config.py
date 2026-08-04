"""
Configuration for the Modbus PLC client service.
All values can be overridden via environment variables.
"""
import os

# ---------------------------------------------------------------------------
# Modbus TCP connection
# ---------------------------------------------------------------------------
MODBUS_HOST: str = os.getenv("MODBUS_HOST", "192.168.1.10")
MODBUS_PORT: int = int(os.getenv("MODBUS_PORT", "502"))
MODBUS_UNIT_ID: int = int(os.getenv("MODBUS_UNIT_ID", "1"))

# Timeout for each Modbus read (seconds)
MODBUS_TIMEOUT_S: float = float(os.getenv("MODBUS_TIMEOUT_S", "3.0"))

# ---------------------------------------------------------------------------
# Register configuration
# ---------------------------------------------------------------------------
# Coil / discrete input address that goes HIGH when a product passes the sensor
TRIGGER_COIL_ADDRESS: int = int(os.getenv("TRIGGER_COIL_ADDRESS", "0"))

# Holding register address for the product type code (0 = any)
PRODUCT_TYPE_REGISTER: int = int(os.getenv("PRODUCT_TYPE_REGISTER", "100"))

# Poll interval (ms) when waiting for the trigger signal
POLL_INTERVAL_MS: int = int(os.getenv("POLL_INTERVAL_MS", "50"))

# Minimum time (ms) between trigger events to debounce PLC signal
DEBOUNCE_MS: int = int(os.getenv("DEBOUNCE_MS", "500"))

# ---------------------------------------------------------------------------
# Line / device identification
# ---------------------------------------------------------------------------
DEVICE_ID: str = os.getenv("DEVICE_ID", "line1-plc01")
LINE_ID: str = os.getenv("LINE_ID", "line1")

# ---------------------------------------------------------------------------
# Kafka output
# ---------------------------------------------------------------------------
KAFKA_BOOTSTRAP_SERVERS: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")

# Topic for PLC trigger events (consumed by camera_ingest)
KAFKA_TRIGGER_TOPIC: str = os.getenv("KAFKA_TRIGGER_TOPIC", "camera.trigger")

# Topic for PLC status/alarm events (for monitoring)
KAFKA_STATUS_TOPIC: str = os.getenv("KAFKA_STATUS_TOPIC", "plc.status")

# ---------------------------------------------------------------------------
# Reconnection
# ---------------------------------------------------------------------------
MAX_RECONNECT_ATTEMPTS: int = int(os.getenv("MAX_RECONNECT_ATTEMPTS", "10"))
RECONNECT_DELAY_S: float = float(os.getenv("RECONNECT_DELAY_S", "5.0"))
