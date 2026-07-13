"""
Kafka -> Spark Structured Streaming -> PostgreSQL

fa.telemetry トピックの JSON テレメトリを購読し、
  - raw: telemetry テーブルへ全件 append
  - agg: タグ別・1分 tumbling ウィンドウの avg/min/max/count を telemetry_agg へ upsert(truncate+write)
を書き込む。

環境変数:
  KAFKA_BOOTSTRAP (default fa-kafka:9092)
  KAFKA_TOPIC     (default fa.telemetry)
  PG_URL          (default jdbc:postgresql://fa-postgres:5432/fa)
  PG_USER / PG_PASSWORD
"""
import os

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import StructType, StructField, StringType

KAFKA_BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "fa-kafka:9092")
KAFKA_TOPIC = os.environ.get("KAFKA_TOPIC", "fa.telemetry")
PG_URL = os.environ.get("PG_URL", "jdbc:postgresql://fa-postgres:5432/fa")
PG_USER = os.environ.get("PG_USER", "fa")
PG_PASSWORD = os.environ.get("PG_PASSWORD", "faLocal2026!")
PG_PROPS = {"user": PG_USER, "password": PG_PASSWORD, "driver": "org.postgresql.Driver"}

# payload の value は数値/真偽が混在するため文字列で受け、後段で振り分ける。
PAYLOAD_SCHEMA = StructType([
    StructField("deviceId", StringType()),
    StructField("tagId", StringType()),
    StructField("value", StringType()),
    StructField("quality", StringType()),
    StructField("timestampUtc", StringType()),
])


def build_base(spark):
    """Kafka source を JSON パースし、共通の派生列を付けた DataFrame を返す。"""
    raw = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP)
        .option("subscribe", KAFKA_TOPIC)
        .option("startingOffsets", "earliest")
        .load()
    )
    parsed = (
        raw.select(F.from_json(F.col("value").cast("string"), PAYLOAD_SCHEMA).alias("j"))
        .select("j.*")
        .withColumn("device_id", F.col("deviceId"))
        .withColumn("tag_id", F.col("tagId"))
        .withColumn("quality", F.col("quality"))
        .withColumn("event_time", F.to_timestamp("timestampUtc"))
        # 数値へキャスト（'true'/'false' は null になる）
        .withColumn("value_num", F.col("value").cast("double"))
        .withColumn(
            "value_bool",
            F.when(F.lower(F.col("value")) == "true", F.lit(True))
             .when(F.lower(F.col("value")) == "false", F.lit(False))
             .otherwise(F.lit(None)),
        )
    )
    return parsed


def write_raw(batch_df, _batch_id):
    (
        batch_df.select(
            "device_id", "tag_id", "value_num", "value_bool", "quality", "event_time"
        )
        .write.jdbc(PG_URL, "telemetry", mode="append", properties=PG_PROPS)
    )


def write_agg(batch_df, _batch_id):
    # complete モードの全集計結果で telemetry_agg を上書き（truncate してから書く）。
    (
        batch_df.write.option("truncate", "true")
        .jdbc(PG_URL, "telemetry_agg", mode="overwrite", properties=PG_PROPS)
    )


def main():
    spark = (
        SparkSession.builder.appName("fa-telemetry-stream")
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    base = build_base(spark)

    # クエリ1: raw を telemetry へ append
    raw_query = (
        base.writeStream.foreachBatch(write_raw)
        .outputMode("append")
        .option("checkpointLocation", "/tmp/ckpt/raw")
        .start()
    )

    # クエリ2: 数値タグを 1分ウィンドウ集計 → telemetry_agg へ complete 上書き
    agg = (
        base.where(F.col("value_num").isNotNull())
        .withWatermark("event_time", "2 minutes")
        .groupBy(F.window("event_time", "1 minute"), F.col("device_id"), F.col("tag_id"))
        .agg(
            F.avg("value_num").alias("avg_value"),
            F.min("value_num").alias("min_value"),
            F.max("value_num").alias("max_value"),
            F.count(F.lit(1)).alias("sample_count"),
        )
        .select(
            F.col("window.start").alias("window_start"),
            F.col("window.end").alias("window_end"),
            "device_id", "tag_id", "avg_value", "min_value", "max_value", "sample_count",
        )
    )
    agg_query = (
        agg.writeStream.foreachBatch(write_agg)
        .outputMode("complete")
        .option("checkpointLocation", "/tmp/ckpt/agg")
        .start()
    )

    spark.streams.awaitAnyTermination()


if __name__ == "__main__":
    main()
