# ai_inference – 製品外観検査 AI 推論サービス

Kafka から画像メッセージを受信し、EfficientNet-B0 で欠陥分類を行って結果を別トピックへ送信する Python サービスです。

## パイプライン位置

```
カメラ (RTSP)
  → NiFi (JPEG バイナリ → base64 エンコード → JSON)
  → Kafka [camera.images]
  → **ai_inference** (本サービス)
  → Kafka [ai.inspection.results]
  → Spark Structured Streaming
  → HTTP API / ダッシュボード
```

## メッセージスキーマ

### 入力 `camera.images`

```json
{
  "device_id":  "line1-cam01",
  "camera_id":  "cam01",
  "timestamp":  "2026-07-21T05:00:00Z",
  "image":      "<base64 エンコードされた JPEG/PNG バイト列>"
}
```

### 出力 `ai.inspection.results`

```json
{
  "device_id":          "line1-cam01",
  "camera_id":          "cam01",
  "timestamp_captured": "2026-07-21T05:00:00Z",
  "timestamp_inferred": "2026-07-21T05:00:00.123Z",
  "result":             "OK",
  "defect_class":       "OK",
  "confidence":         0.9731,
  "needs_review":       false
}
```

| フィールド | 説明 |
|---|---|
| `result` | `OK` / `NG` の 2 値判定 |
| `defect_class` | `OK` / `scratch` / `dent` / `stain` |
| `confidence` | ソフトマックス最大確率 [0, 1] |
| `needs_review` | confidence が閾値未満のとき `true` → 人間レビューキューへ |

## クラス定義

| index | label | 日本語 |
|---|---|---|
| 0 | OK | 合格品 |
| 1 | scratch | 表面傷 |
| 2 | dent | 凹み |
| 3 | stain | 汚れ・異物 |

## セットアップ

```bash
pip install -r requirements.txt
```

## 実行

```bash
# 環境変数で接続先を指定
export KAFKA_BOOTSTRAP_SERVERS=localhost:9092
export MODEL_PATH=weights/efficientnet_b0_inspection.pth

python inference.py
```

## Docker

```bash
docker build -t ai-inspection .

docker run --rm \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:9092 \
  -v $(pwd)/weights:/app/weights \
  ai-inspection
```

## モデルのファインチューニング

```bash
# dataset/ を ImageFolder 形式で用意したあと
python train_sample.py \
    --data_dir ./dataset \
    --output   weights/efficientnet_b0_inspection.pth \
    --epochs   20 \
    --batch_size 32
```

データセットレイアウト:

```
dataset/
  train/
    OK/        ← 合格品画像
    scratch/   ← 傷画像
    dent/      ← 凹み画像
    stain/     ← 汚れ画像
  val/
    OK/
    scratch/
    dent/
    stain/
```

## 設定一覧

| 環境変数 | デフォルト | 説明 |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | Kafka ブローカー |
| `KAFKA_INPUT_TOPIC` | `camera.images` | 入力トピック |
| `KAFKA_OUTPUT_TOPIC` | `ai.inspection.results` | 出力トピック |
| `KAFKA_GROUP_ID` | `ai-inspection-group` | コンシューマーグループ |
| `MODEL_PATH` | `weights/efficientnet_b0_inspection.pth` | 重みファイルパス |
| `MODEL_NUM_CLASSES` | `4` | 分類クラス数 |
| `CLASS_NAMES` | `OK,scratch,dent,stain` | クラス名（カンマ区切り） |
| `CONFIDENCE_THRESHOLD` | `0.70` | 要人間レビュー閾値 |
