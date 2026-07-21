"""
Spark Structured Streaming - IoT Inspection Aggregator.

Pipeline:
  Kafka [ai.inspection.results]
      -> parse JSON
      -> extract line_id from device_id  (e.g. "line1-cam01" -> "line1")
      -> tumbling window aggregation (1 min, watermark 30 s)
      -> per window, per line:
            total_count, ng_count, ng_rate, defect breakdown
      -> HTTP alert when ng_rate > NG_RATE_THRESHOLD
      -> write aggregated window stats to PostgreSQL (inspection_alerts table)
"""
import logging
import sys

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    BooleanType,
    DoubleType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

from alert_sender import send_alert
from config import (
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_INPUT_TOPIC,
    MIN_INSPECTION_COUNT,
    NG_RATE_THRESHOLD,
    POSTGRES_PASSWORD,
    POSTGRES_URL,
    POSTGRES_USER,
    SPARK_APP_NAME,
    SPARK_CHECKPOINT_DIR,
    SPARK_MASTER,
    TRIGGER_INTERVAL,
    WATERMARK_DELAY,
    WINDOW_DURATION,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

_RESULT_SCHEMA = StructType([
    StructField("device_id",          StringType(),  True),
    StructField("camera_id",          StringType(),  True),
    StructField("timestamp_captured", StringType(),  True),
    StructField("timestamp_inferred", StringType(),  True),
    StructField("result",             StringType(),  True),
    StructField("defect_class",       StringType(),  True),
    StructField("confidence",         DoubleType(),  True),
    StructField("needs_review",       BooleanType(), True),
])

_DEFECT_CLASSES = ["scratch", "dent", "stain"]

# JDBC options shared between writes
_JDBC_OPTS = {
    "url":      POSTGRES_URL,
    "user":     POSTGRES_USER,
    "password": POSTGRES_PASSWORD,
    "driver":   "org.postgresql.Driver",
}


# ---------------------------------------------------------------------------
# foreachBatch handler
# ---------------------------------------------------------------------------

def _process_batch(batch_df: DataFrame, batch_id: int) -> None:
    rows = batch_df.collect()
    if not rows:
        return

    for row in rows:
        total: int  = row["total_count"]
        ng: int     = row["ng_count"]
        ng_rate: float = row["ng_rate"]
        line_id: str   = row["line_id"]

        logger.info(
            "Window [%s - %s] line=%s  total=%d  ng=%d  ng_rate=%.4f",
            row["window_start"], row["window_end"],
            line_id, total, ng, ng_rate,
        )

        if total >= MIN_INSPECTION_COUNT and ng_rate > NG_RATE_THRESHOLD:
            defect_breakdown: dict = dict(row["defect_breakdown"]) if row["defect_breakdown"] else {}
            send_alert({
                "alert_type":     "NG_RATE_EXCEEDED",
                "line_id":        line_id,
                "device_id":      row["device_id"],
                "window_start":   str(row["window_start"]),
                "window_end":     str(row["window_end"]),
                "total_count":    total,
                "ng_count":       ng,
                "ng_rate":        round(ng_rate, 4),
                "defect_breakdown": defect_breakdown,
            })

    # Write window stats to PostgreSQL (all rows, not just alerting ones)
    try:
        batch_df.write.format("jdbc") \
            .options(**_JDBC_OPTS) \
            .option("dbtable", "inspection_alerts") \
            .option("numPartitions", "1") \
            .mode("append") \
            .save()
    except Exception as exc:
        logger.error("PostgreSQL write failed for batch %d: %s", batch_id, exc)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run() -> None:
    spark = (
        SparkSession.builder
        .appName(SPARK_APP_NAME)
        .master(SPARK_MASTER)
        .config(
            "spark.jars.packages",
            ",".join([
                "org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0",
                "org.postgresql:postgresql:42.7.3",
            ]),
        )
        .config("spark.sql.shuffle.partitions", "4")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    raw_stream = (
        spark.readStream
        .format("kafka")
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP_SERVERS)
        .option("subscribe", KAFKA_INPUT_TOPIC)
        .option("startingOffsets", "latest")
        .option("failOnDataLoss", "false")
        .load()
    )

    parsed = (
        raw_stream
        .select(F.from_json(F.col("value").cast("string"), _RESULT_SCHEMA).alias("d"))
        .select("d.*")
        .withColumn("event_time", F.to_timestamp(F.col("timestamp_inferred")))
        .withColumn("line_id", F.split(F.col("device_id"), "-").getItem(0))
        .withColumn("is_ng", (F.col("result") == "NG").cast("integer"))
    )

    aggregated = (
        parsed
        .withWatermark("event_time", WATERMARK_DELAY)
        .groupBy(
            F.window(F.col("event_time"), WINDOW_DURATION).alias("window"),
            F.col("line_id"),
            F.col("device_id"),
        )
        .agg(
            F.count("*").alias("total_count"),
            F.sum("is_ng").cast("integer").alias("ng_count"),
            (F.sum("is_ng") / F.count("*")).alias("ng_rate"),
            *[
                F.sum((F.col("defect_class") == cls).cast("integer")).alias(f"cnt_{cls}")
                for cls in _DEFECT_CLASSES
            ],
        )
        .select(
            F.col("window.start").alias("window_start"),
            F.col("window.end").alias("window_end"),
            "line_id",
            "device_id",
            "total_count",
            "ng_count",
            "ng_rate",
            F.create_map(*[
                item
                for cls in _DEFECT_CLASSES
                for item in (F.lit(cls), F.col(f"cnt_{cls}"))
            ]).alias("defect_breakdown"),
        )
    )

    query = (
        aggregated.writeStream
        .outputMode("update")
        .trigger(processingTime=TRIGGER_INTERVAL)
        .option("checkpointLocation", SPARK_CHECKPOINT_DIR)
        .foreachBatch(_process_batch)
        .start()
    )

    logger.info(
        "Streaming query started. Consuming '%s' from %s",
        KAFKA_INPUT_TOPIC, KAFKA_BOOTSTRAP_SERVERS,
    )
    query.awaitTermination()


if __name__ == "__main__":
    run()
