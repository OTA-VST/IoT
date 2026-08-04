"""
Modbus PLC Client - Camera Trigger Service.

Pipeline:
  PLC (Modbus TCP) -- product-pass signal (coil HIGH)
      -> debounce
      -> Kafka [camera.trigger]
      -> camera_ingest (triggered capture mode)

Trigger message schema (JSON):
  {
    "device_id":    "line1-plc01",
    "line_id":      "line1",
    "timestamp":    "2026-07-22T10:00:00.123Z",
    "product_type": 1,        // holding register value (0 = unknown)
    "coil_address": 0,
    "event":        "product_pass"
  }

Status message schema (JSON, published periodically):
  {
    "device_id":   "line1-plc01",
    "line_id":     "line1",
    "timestamp":   "2026-07-22T10:00:00.000Z",
    "connected":   true,
    "triggers_sent": 1234,
    "uptime_s":    3600
  }
"""

import json
import logging
import signal
import time
from datetime import datetime, timezone

from confluent_kafka import Producer
from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ModbusException

from config import (
    DEBOUNCE_MS,
    DEVICE_ID,
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_STATUS_TOPIC,
    KAFKA_TRIGGER_TOPIC,
    LINE_ID,
    MAX_RECONNECT_ATTEMPTS,
    MODBUS_HOST,
    MODBUS_PORT,
    MODBUS_TIMEOUT_S,
    MODBUS_UNIT_ID,
    POLL_INTERVAL_MS,
    PRODUCT_TYPE_REGISTER,
    RECONNECT_DELAY_S,
    TRIGGER_COIL_ADDRESS,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)

# How often (seconds) to publish a status heartbeat
STATUS_INTERVAL_S = 30


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect(host: str, port: int, timeout: float) -> ModbusTcpClient | None:
    """Attempt to create and connect a Modbus TCP client."""
    client = ModbusTcpClient(host=host, port=port, timeout=timeout)
    if client.connect():
        logger.info("Connected to Modbus server %s:%d", host, port)
        return client
    logger.error("Failed to connect to Modbus server %s:%d", host, port)
    client.close()
    return None


def _read_coil(client: ModbusTcpClient, address: int, unit: int) -> bool | None:
    """
    Read a single coil.  Returns True/False on success, None on error.
    """
    try:
        result = client.read_coils(address, count=1, slave=unit)
        if result.isError():
            logger.warning("Coil read error at address %d: %s", address, result)
            return None
        return bool(result.bits[0])
    except ModbusException as exc:
        logger.warning("ModbusException reading coil %d: %s", address, exc)
        return None


def _read_register(client: ModbusTcpClient, address: int, unit: int) -> int:
    """Read a single holding register.  Returns 0 on error."""
    try:
        result = client.read_holding_registers(address, count=1, slave=unit)
        if result.isError():
            return 0
        return result.registers[0]
    except ModbusException:
        return 0


def run() -> None:
    producer = Producer({"bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS})

    triggers_sent = 0
    start_time = time.monotonic()

    last_trigger_time = 0.0   # monotonic
    last_status_time = 0.0    # monotonic
    last_coil_state = False   # previous poll state for edge detection

    running = True

    def _shutdown(sig, _frame) -> None:
        nonlocal running
        logger.info("Received signal %s - shutting down", sig)
        running = False

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    # -----------------------------------------------------------------
    # Connection loop (reconnects on failure)
    # -----------------------------------------------------------------
    reconnect_count = 0
    client: ModbusTcpClient | None = None

    while running:
        # --- connect / reconnect ---
        if client is None or not client.is_socket_open():
            if reconnect_count >= MAX_RECONNECT_ATTEMPTS:
                logger.error(
                    "Max reconnect attempts (%d) reached. Exiting.",
                    MAX_RECONNECT_ATTEMPTS,
                )
                break
            client = _connect(MODBUS_HOST, MODBUS_PORT, MODBUS_TIMEOUT_S)
            if client is None:
                reconnect_count += 1
                logger.info(
                    "Reconnect attempt %d/%d in %.1fs",
                    reconnect_count,
                    MAX_RECONNECT_ATTEMPTS,
                    RECONNECT_DELAY_S,
                )
                time.sleep(RECONNECT_DELAY_S)
                continue
            reconnect_count = 0

        # --- poll coil ---
        coil_state = _read_coil(client, TRIGGER_COIL_ADDRESS, MODBUS_UNIT_ID)
        if coil_state is None:
            # Read error - mark for reconnect
            client.close()
            client = None
            continue

        now = time.monotonic()

        # Rising-edge detection + debounce
        if (
            coil_state
            and not last_coil_state
            and (now - last_trigger_time) * 1000 >= DEBOUNCE_MS
        ):
            last_trigger_time = now
            product_type = _read_register(client, PRODUCT_TYPE_REGISTER, MODBUS_UNIT_ID)

            trigger_msg = json.dumps({
                "device_id":    DEVICE_ID,
                "line_id":      LINE_ID,
                "timestamp":    _now_iso(),
                "product_type": product_type,
                "coil_address": TRIGGER_COIL_ADDRESS,
                "event":        "product_pass",
            }, ensure_ascii=False).encode("utf-8")

            producer.produce(KAFKA_TRIGGER_TOPIC, value=trigger_msg)
            producer.poll(0)
            triggers_sent += 1

            logger.info(
                "Trigger sent: line=%s type=%d total=%d",
                LINE_ID,
                product_type,
                triggers_sent,
            )

        last_coil_state = bool(coil_state)

        # --- status heartbeat ---
        if now - last_status_time >= STATUS_INTERVAL_S:
            last_status_time = now
            status_msg = json.dumps({
                "device_id":     DEVICE_ID,
                "line_id":       LINE_ID,
                "timestamp":     _now_iso(),
                "connected":     True,
                "triggers_sent": triggers_sent,
                "uptime_s":      int(now - start_time),
            }, ensure_ascii=False).encode("utf-8")
            producer.produce(KAFKA_STATUS_TOPIC, value=status_msg)
            producer.poll(0)
            logger.debug("Status heartbeat: triggers=%d", triggers_sent)

        time.sleep(POLL_INTERVAL_MS / 1000.0)

    # -----------------------------------------------------------------
    # Cleanup
    # -----------------------------------------------------------------
    if client:
        client.close()
    producer.flush()
    logger.info(
        "Shutdown complete - triggers_sent=%d uptime=%.1fs",
        triggers_sent,
        time.monotonic() - start_time,
    )


if __name__ == "__main__":
    run()
