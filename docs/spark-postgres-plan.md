# Kafka → Spark → PostgreSQL 区間 実装計画・状態

作成日: 2026-07-13
対象: Kafka topic `fa.telemetry` を Spark Structured Streaming で購読し、前処理/集計して PostgreSQL へ永続化する区間。
全体像 `PLC・カメラ → Modbus → NiFi → Kafka → (AI) → Spark → PostgreSQL → Superset → HTTP` の Spark〜DB 部分。

---

## 1. 方針（確定）

| 項目 | 内容 |
|---|---|
| 消費側 | **Spark Structured Streaming**（PySpark, local[*] 単一コンテナ）が Kafka の新規コンシューマとして参加 |
| 出力 | **生ログ＋集計の両方**（生: `telemetry`、集計: `telemetry_agg`） |
| 実行環境 | Docker Compose（`apache/spark:3.5.3` + `postgres:16`） |
| .NET / NiFi | **無変更**（Kafka から下流に増設するだけ） |

図の順は AI→Spark だが、AI は推論タスク未定義のため、先に検証可能な Spark→DB のバックボーンを敷いた。

---

## 2. アーキテクチャ

```
Kafka topic: fa.telemetry ─▶ Spark Structured Streaming
     ├─ raw : from_json → telemetry へ append
     └─ agg : event_time で 1分 tumbling → telemetry_agg へ complete 上書き
                                   │
                                   ▼
                             PostgreSQL (fa DB)
```

- Spark → Kafka: 内部リスナ `fa-kafka:9092`、`startingOffsets=earliest`。
- Spark → PostgreSQL: JDBC `jdbc:postgresql://fa-postgres:5432/fa`。

### 値の多態
payload の `value` は数値(Temperature)と真偽(Running)が混在。Spark で `value` を文字列受け→
`value_num = cast(double)`（'true'/'false'→null）、`value_bool`（'true'/'false' 判定）に振り分け。
集計は `value_num IS NOT NULL` の数値タグのみ。

---

## 3. 成果物

```
infra/
├─ docker-compose.yml     … postgres / spark サービス追加（volume fa-pgdata、Ivy を /tmp へ）
├─ postgres/init.sql      … telemetry / telemetry_agg の DDL（初回起動で自動実行）
└─ spark/stream_job.py    … PySpark: Kafka購読→raw append／agg complete 上書き（2クエリ）
```

型/接続は環境変数で注入（`KAFKA_BOOTSTRAP`, `KAFKA_TOPIC`, `PG_URL`, `PG_USER`, `PG_PASSWORD`）。

---

## 4. 状態

| 項目 | 状態 |
|---|---|
| postgres 起動・DDL 適用 | ✅ `telemetry` / `telemetry_agg` 作成確認 |
| spark ジョブ稼働 | ✅ 2クエリ起動、Kafka 購読・micro-batch 処理 |
| E2E ライブ疎通 | ✅ `--demo` 20秒で `telemetry` 23→62行（+39）、`telemetry_agg` に複数ウィンドウ集計 |
| 値振り分け | ✅ Temperature→`value_num`、Running→`value_bool` |
| 回帰（.NET） | ✅ 39件 PASS（無変更） |

---

## 5. 実装中の解決事項
- **Ivy 権限**: `apache/spark` は spark ユーザで `/home/spark/.ivy2` に書けず `--packages` が失敗。
  `--conf spark.jars.ivy=/tmp/.ivy2` で回避。
- **git-bash パス変換**: `docker exec ... /opt/...` は `MSYS_NO_PATHCONV=1` を付与。

## 6. 今後詰める点
- 集計の出力モード: 現状 dev 規模で complete+truncate 上書き。データ量増では append+watermark へ切替。
- ウィンドウ幅/watermark（1分/2分）の調整。
- PostgreSQL 認証・接続、Spark メモリ割当。
- 次段: **PostgreSQL → Apache Superset → HTTP**（可視化）／別途 AI 推論の題材定義。

詳細手順: [infra/README.md](../infra/README.md)。
