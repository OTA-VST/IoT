# IoT 外観検査プラットフォーム

製造ラインの **AI 外観検査（画像検査）IoT プラットフォーム** と、その入口となる
**Modbus FA 通信アダプタ**（`One.sln` 組込予定 / .NET）から構成されるモノレポです。

PLC の製品通過信号をトリガーにカメラ撮影 → AI 推論（OK/NG 判定）→ 集計・アラート →
ダッシュボード表示までを、Kafka を中心としたマイクロサービス群で実現します。

---

## アーキテクチャ（データフロー）

```
PLC (Modbus TCP)                      RTSP カメラ
   │ 製品通過信号(coil)                   │ 映像フレーム
   ▼                                     ▼
modbus-client ──[camera.trigger]──▶ camera-ingest ──[camera.images]──▶ ai-inference
                                                                          │ EfficientNet-B0 推論
                                                                          ▼
                                                              [ai.inspection.results]
                                                                          │
                          ┌───────────────────────────────────────────────┤
                          ▼                                                 ▼
                     spark-agg (NG率集計/アラート)                   api-server (FastAPI)
                          │                                          │ REST + WebSocket
                          ▼                                          ▼
                     [alerts] ──▶ Grafana/Slack/Mail            web-ui (React ダッシュボード)
```

裏側で **Kafka**（メッセージ基盤）、**PostgreSQL**（検査結果 DB）、
**NiFi / Spark / MLflow / Superset / Prometheus / Grafana** が稼働します。

---

## コンポーネント一覧

| # | コンポーネント | 概要 |
|---|---------------|------|
| 1 | **modbus_client** | PLC の Modbus TCP コイルを監視し、製品通過をデバウンス検知して Kafka `camera.trigger` へ送信。品種レジスタも読取り |
| 2 | **src/Fa.Communication.\*** (.NET) | FA 機器向け Modbus TCP 通信アダプタ本体（`One.sln` 組込予定・NModbus・net48）。MQTT ブリッジも同梱 |
| 3 | **camera_ingest** | RTSP カメラから定期 or トリガー撮影 → JPEG/base64 → Kafka `camera.images` |
| 4 | **ai_inference** | EfficientNet-B0 で OK/NG 分類（scratch/dent/stain）。起動時 ONNX ウォームアップ、重みホットリロード対応 |
| 5 | **edge_inference** | ONNX Runtime によるエッジ推論（PyTorch → ONNX エクスポート込み） |
| 6 | **spark_aggregator** | Spark Structured Streaming で NG 率をウィンドウ集計、閾値超過でアラート発報 |
| 7 | **api_server** | FastAPI。検査結果/アラートの登録・取得、ライン別・カメラ別統計、再学習監視、WebSocket リアルタイム通知 |
| 8 | **web_ui** | React ダッシュボード：Dashboard / 検査一覧 / ライン統計 / レビューキュー、Toast 通知 |
| 9 | **dataset_prep** | Kafka から収集 → アノテーション変換 → 拡張 → 分割 → 検証の学習データ整備パイプライン |
| 10 | **infra / k8s** | Prometheus + Grafana、Superset、MLflow、Kubernetes Helm Chart |

---

## クイックスタート（Docker Compose）

```bash
cp .env.example .env
```

`.env` の以下を設定してください（本番では必ず変更）:
`POSTGRES_PASSWORD` / `SUPERSET_*` / `GRAFANA_*` / `NIFI_PASSWORD`（12 文字以上）。
書込み系 API を保護する場合は `API_KEY` も設定します。

```bash
docker compose up -d
```

### アクセス先

| サービス | URL |
|----------|-----|
| Web UI ダッシュボード | http://localhost:3001 |
| API（Swagger UI） | http://localhost:8080/docs |
| Grafana | http://localhost:3000 |
| Superset | http://localhost:8088 |
| Prometheus | http://localhost:9090 |
| NiFi | https://localhost:8443 |
| MLflow（`--profile mlflow` 起動時） | http://localhost:5000 |
| Kafka | localhost:9092 |
| PostgreSQL | localhost:5432 |

---

## 複数カメラ / 複数ライン構成

```bash
docker compose -f docker-compose.multi-camera.yml up -d
```

```bash
docker compose -f docker-compose.multi-line.yml up -d
```

複数ライン時は `.env` の `LINE2_*`（RTSP URL / Modbus ホスト / LINE_ID）を設定します。

---

## 主な API エンドポイント

書込み系（POST）は `API_KEY` 設定時に `X-Api-Key` ヘッダが必要です。

| メソッド | パス | 用途 |
|----------|------|------|
| GET | `/health` | ヘルスチェック |
| POST/GET | `/api/inspections` | 検査結果の登録 / 一覧取得（ページング） |
| POST | `/api/alerts` | アラート登録 |
| GET | `/api/stats/lines` | ライン別統計 |
| GET | `/api/stats/cameras` | カメラ別統計 |
| GET | `/api/retrain/status` | 再学習モニタの状態 |
| WS | （WebSocket） | 検査結果のリアルタイム配信 |

検査結果の登録例:

```bash
curl -X POST http://localhost:8080/api/inspections \
  -H "X-Api-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"device_id":"line1-cam01","result":"NG","defect_type":"scratch","confidence":0.92}'
```

---

## AI モデルの学習・エッジ推論

学習の詳細は [docs/training_guide.md](docs/training_guide.md) を参照。

```bash
# 学習（サンプル）
python ai_inference/train_sample.py

# エッジ用 ONNX へエクスポート
python edge_inference/export_onnx.py

# ONNX 推論
python edge_inference/inference_onnx.py
```

MLflow でトラッキングする場合は `.env` の `MLFLOW_TRACKING_URI` を設定し:

```bash
docker compose --profile mlflow up -d mlflow
```

### 学習データ整備パイプライン

```bash
python dataset_prep/run_pipeline.py
```

（Kafka 収集 → アノテーション変換 → オフライン拡張 → train/val 分割 → 検証 を一括実行）

---

## .NET Modbus FA アダプタ

`src/Fa.Communication.*` は `One.sln` へ組み込む前提の通信アダプタ・ライブラリ群です
（NModbus 採用 / net48）。

```bash
# ユニットテスト
dotnet test tests/Fa.Communication.Modbus.Tests
```

ローカル検証用の Modbus ループバックが `poc/ModbusLoopback` にあります。

---

## Kubernetes へのデプロイ

```bash
helm install iot ./k8s/helm -f k8s/helm/values.yaml
```

`values.yaml` の `lines[]` 配列で複数ラインを自動展開できます。

---

## 環境変数

すべての設定項目は [.env.example](.env.example) にコメント付きで定義されています。
`.env` にコピーして利用してください。

## CI

`.github/workflows/ci.yml` でビルド・テスト・シークレットスキャン
（gitleaks）・OpenAPI TypeScript 型検証を実行します。
