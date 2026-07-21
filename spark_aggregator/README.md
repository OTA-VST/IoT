# spark_aggregator – 検査結果集計・アラートサービス

Kafka `ai.inspection.results` をリアルタイム集計し、NG 率が閾値を超えたライン・デバイスを  
HTTP エンドポイントへアラート送信します。

## パイプライン位置

```
Kafka [ai.inspection.results]
  → spark_aggregator (本サービス)
      ↓ (NG率 > 閾値)
  HTTP POST [ALERT_ENDPOINT_URL]   ← Apache HTTP / ダッシュボード等
```

## 集計ロジック

| 設定 | デフォルト | 説明 |
|---|---|---|
| ウィンドウ幅 | 1 分 (タンブリング) | `WINDOW_DURATION` |
| ウォーターマーク | 30 秒 | 遅延データ許容量 `WATERMARK_DELAY` |
| トリガー間隔 | 10 秒 | `TRIGGER_INTERVAL` |
| NG 率閾値 | 5 % | `NG_RATE_THRESHOLD` |
| 最小検査数 | 5 件 | ノイズ除去 `MIN_INSPECTION_COUNT` |

`line_id` は `device_id` の最初の `-` 区切り部分から自動抽出します。  
例: `"line1-cam01"` → `"line1"`

## アラート HTTP POST スキーマ

```json
{
  "alert_type":        "NG_RATE_EXCEEDED",
  "line_id":           "line1",
  "device_id":         "line1-cam01",
  "window_start":      "2026-07-21T05:00:00Z",
  "window_end":        "2026-07-21T05:01:00Z",
  "total_count":       120,
  "ng_count":          10,
  "ng_rate":           0.0833,
  "ng_rate_threshold": 0.05,
  "defect_breakdown":  {"scratch": 6, "dent": 3, "stain": 1},
  "timestamp":         "2026-07-21T05:01:05.123Z"
}
```

## セットアップ

```bash
pip install -r requirements.txt
```

> Java 11 以上と `JAVA_HOME` が必要です（PySpark 要件）。

## 実行

```bash
export KAFKA_BOOTSTRAP_SERVERS=localhost:9092
export ALERT_ENDPOINT_URL=http://localhost:8080/api/alerts

spark-submit \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0 \
  --py-files config.py,alert_sender.py \
  streaming_job.py
```

## Docker

```bash
docker build -t spark-aggregator .

docker run --rm \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:9092 \
  -e ALERT_ENDPOINT_URL=http://api-server:8080/api/alerts \
  spark-aggregator
```

## 設定一覧

| 環境変数 | デフォルト | 説明 |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | Kafka ブローカー |
| `KAFKA_INPUT_TOPIC` | `ai.inspection.results` | 入力トピック |
| `SPARK_MASTER` | `local[*]` | Spark マスター URL |
| `SPARK_CHECKPOINT_DIR` | `/tmp/spark_checkpoint` | チェックポイントディレクトリ |
| `WINDOW_DURATION` | `1 minute` | タンブリングウィンドウ幅 |
| `WATERMARK_DELAY` | `30 seconds` | 遅延データ許容量 |
| `TRIGGER_INTERVAL` | `10 seconds` | マイクロバッチ間隔 |
| `NG_RATE_THRESHOLD` | `0.05` | アラート発火 NG 率閾値 |
| `MIN_INSPECTION_COUNT` | `5` | アラート発火最小検査数 |
| `ALERT_ENDPOINT_URL` | `http://localhost:8080/api/alerts` | アラート送信先 |
| `ALERT_ENDPOINT_TIMEOUT_S` | `5.0` | HTTP タイムアウト (秒) |
| `ALERT_MAX_RETRIES` | `3` | 最大リトライ回数 |
| `ALERT_RETRY_BACKOFF_S` | `1.0` | リトライ待機秒数 (線形) |
