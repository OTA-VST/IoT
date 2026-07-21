# camera_ingest – RTSP カメラ取込みサービス

RTSP カメラから定期的にフレームを取得し、JPEG → base64 → JSON に変換して  
Kafka トピック `camera.images` へ送信します。

## パイプライン位置

```
RTSP カメラ
  → camera_ingest (本サービス / NiFi フロー)
  → Kafka [camera.images]
  → ai_inference (EfficientNet-B0 推論)
  → Kafka [ai.inspection.results]
  → Spark Structured Streaming
  → HTTP API / ダッシュボード
```

## 出力メッセージスキーマ（`camera.images`）

ai_inference サービスが消費する JSON フォーマット:

```json
{
  "device_id":  "line1-cam01",
  "camera_id":  "cam01",
  "timestamp":  "2026-07-21T05:00:00.123Z",
  "image":      "<base64 エンコードされた JPEG バイト列>"
}
```

---

## 実装 A: Python camera_service（推奨）

OpenCV で RTSP ストリームに直接接続し Kafka へ publish します。  
NiFi 無しで動作するため、軽量環境やエッジデバイスに適しています。

### セットアップ

```bash
pip install -r requirements.txt
```

> **注意**: `ffmpeg` が PATH に存在すること（OpenCV の RTSP バックエンドとして使用）

### 実行

```bash
export RTSP_URL=rtsp://192.168.1.100:554/stream1
export DEVICE_ID=line1-cam01
export KAFKA_BOOTSTRAP_SERVERS=localhost:9092

python camera_service.py
```

### Docker

```bash
docker build -t camera-ingest .

docker run --rm \
  -e RTSP_URL=rtsp://192.168.1.100:554/stream1 \
  -e DEVICE_ID=line1-cam01 \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:9092 \
  camera-ingest
```

### 設定一覧

| 環境変数 | デフォルト | 説明 |
|---|---|---|
| `RTSP_URL` | `rtsp://192.168.1.100:554/stream1` | RTSP ストリーム URL |
| `DEVICE_ID` | `line1-cam01` | ラインとカメラの複合 ID |
| `CAMERA_ID` | `cam01` | カメラ単体 ID |
| `CAPTURE_INTERVAL_MS` | `500` | フレーム取得間隔（ms） |
| `JPEG_QUALITY` | `85` | JPEG 圧縮品質 [1–100] |
| `RECONNECT_DELAY_S` | `5.0` | 再接続待機秒数 |
| `MAX_RECONNECT_ATTEMPTS` | `10` | 最大再接続回数 |
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | Kafka ブローカー |
| `KAFKA_OUTPUT_TOPIC` | `camera.images` | 出力トピック |

---

## 実装 B: NiFi テンプレート

NiFi を既に使用している環境向けの代替実装です。  
`ffmpeg` をストリームコマンドとして呼び出し、Groovy スクリプトで JSON エンベロープを構築します。

### NiFi フロー構成

```
GenerateFlowFile (${capture_interval_ms} ms)
  ──success──▶ UpdateAttribute (device_id, camera_id)
  ──success──▶ ExecuteStreamCommand (ffmpeg RTSP → JPEG stdout)
  ──output stream──▶ ExecuteScript/Groovy (base64 encode + JSON envelope)
  ──success──▶ PublishKafka_2_6 (camera.images)
```

### テンプレートのインポート手順

1. NiFi UI を開く
2. 右上の **Operate** パネル > **Upload Template** ボタン
3. `nifi/rtsp_to_kafka_template.xml` を選択してアップロード
4. キャンバス上で **Add Template** ドラッグ > `RTSP_Camera_to_Kafka` を選択
5. プロセスグループを右クリック > **Variables** で変数を設定  
   （`nifi/variables.properties` を参照）

### NiFi 前提条件

| 要件 | 内容 |
|---|---|
| NiFi バージョン | 1.23+ または 2.x |
| ffmpeg | NiFi 実行ホストの PATH に存在すること |
| NAR | `nifi-standard-nar`, `nifi-script-nar`, `nifi-kafka-2-6-nar` が有効 |
