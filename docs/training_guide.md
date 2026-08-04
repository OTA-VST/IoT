# 本番用モデル学習手順書

## 概要

本手順書は、IoT外観検査パイプラインで使用する EfficientNet-B0 分類モデルを
実製品画像でファインチューニングし、本番に投入するまでの手順を説明します。

**分類クラス:** `OK` / `scratch`（傷）/ `dent`（凹み）/ `stain`（汚れ）

---

## 前提条件

| 項目 | 要件 |
|------|------|
| GPU | NVIDIA GPU（VRAM 4GB 以上推奨）、CPU のみでも可（低速） |
| Python | 3.10 以上 |
| CUDA | 11.8 以上（GPU 使用時） |
| ディスク | 10GB 以上の空き容量 |
| ラベリングツール | CVAT（推奨）または任意のアノテーションツール |

---

## Step 1: 環境セットアップ

```bash
# 依存ライブラリのインストール
cd ai_inference
pip install -r requirements.txt

# GPU 動作確認
python -c "import torch; print('CUDA:', torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'N/A')"
```

---

## Step 2: 画像収集

### 方法 A: Kafka から収集（パイプライン稼働中）

```bash
cd dataset_prep

# Kafka の camera.images トピックから最大 2000 枚収集
python collect_from_kafka.py \
  --bootstrap_servers localhost:9092 \
  --topic camera.images \
  --output_dir ./raw_images \
  --max_frames 2000 \
  --timeout_s 300
```

収集された画像は `raw_images/<device_id>/YYYYMMDD_HHMMSS_<n>.jpg` に保存されます。

### 方法 B: 手動収集

製品を撮影した JPEG/PNG 画像を収集し、クラス別に仮フォルダに整理してください:

```
raw_images/
  OK/       (正常品の画像)
  NG/       (不良品の画像 - 後でサブクラスに分類)
```

### 目安枚数

| クラス | 最低枚数 | 推奨枚数 |
|--------|----------|----------|
| OK | 300 | 1000+ |
| scratch | 100 | 300+ |
| dent | 100 | 300+ |
| stain | 100 | 300+ |

---

## Step 3: アノテーション（CVAT）

1. **CVAT にログイン**: `http://localhost:8080` または CVAT クラウド
2. **プロジェクト作成**: "IoT Inspection" プロジェクトを作成
3. **ラベル定義**: `OK`, `scratch`, `dent`, `stain` の 4 ラベルを追加
4. **タスク作成**: 収集した画像をアップロードしてタスクを作成
5. **アノテーション**: 各画像に分類ラベルを付与
6. **エクスポート**: `Export dataset` → `CVAT for images 1.1`（XML 形式）で `annotations.xml` としてエクスポート

---

## Step 4: データセット変換・拡張

```bash
cd dataset_prep

# CVAT XML を ImageFolder 形式に変換
python convert_annotations.py \
  --input annotations.xml \
  --image_dir ./raw_images \
  --output_dir ./dataset_converted \
  --format cvat_xml

# NG クラスが少ない場合は拡張（各クラス最大 500 枚に補完）
python augment_offline.py \
  --input_dir ./dataset_converted \
  --output_dir ./dataset_augmented \
  --target_count 500 \
  --ng_only

# 70/20/10% で層化分割
python split_dataset.py \
  --input_dir ./dataset_augmented \
  --output_dir ./dataset_split \
  --train_ratio 0.7 \
  --val_ratio 0.2 \
  --test_ratio 0.1 \
  --seed 42

# 品質確認
python validate_dataset.py --dataset_dir ./dataset_split
```

または、全ステップ一括実行:

```bash
python run_pipeline.py \
  --convert_format cvat_xml \
  --convert_input annotations.xml \
  --train_epochs 20
```

---

## Step 5: ファインチューニング

```bash
cd ai_inference

# 学習実行（GPU 使用時 20 エポックで約 30〜60 分）
python train_sample.py \
  --data_dir ../dataset_prep/dataset_split \
  --output weights/efficientnet_b0_inspection.pth \
  --epochs 20 \
  --batch_size 32 \
  --lr 1e-4

# CPU のみの場合はバッチサイズを小さく
python train_sample.py \
  --data_dir ../dataset_prep/dataset_split \
  --output weights/efficientnet_b0_inspection.pth \
  --epochs 10 \
  --batch_size 8
```

### 学習ログの見方

```
Epoch  1/20 | train_loss=1.2345 acc=0.6234 | val_loss=0.9876 val_acc=0.7100
Epoch  5/20 | train_loss=0.5432 acc=0.8567 | val_loss=0.4321 val_acc=0.8800
Epoch 20/20 | train_loss=0.1234 acc=0.9678 | val_loss=0.2345 val_acc=0.9400
```

**目標精度:** val_acc ≥ 0.90（クラスごとに異なる場合は混同行列で確認）

---

## Step 6: モデル評価

```bash
cd ai_inference

# テストデータで評価
python -c "
import torch
from model import load_model, predict, INFERENCE_TRANSFORM
from pathlib import Path
from torchvision import datasets

model = load_model('weights/efficientnet_b0_inspection.pth', num_classes=4, device='cpu')
test_ds = datasets.ImageFolder('../dataset_prep/dataset_split/test', INFERENCE_TRANSFORM)
# クラスごとの正解率を表示
print('Classes:', test_ds.classes)
correct = {c: 0 for c in test_ds.classes}
total   = {c: 0 for c in test_ds.classes}
for img, label in test_ds:
    idx, _ = predict(model, img, 'cpu')
    total[test_ds.classes[label]] += 1
    if idx == label:
        correct[test_ds.classes[label]] += 1
for c in test_ds.classes:
    print(f'{c}: {correct[c]}/{total[c]} = {correct[c]/max(total[c],1):.2%}')
"
```

---

## Step 7: 本番デプロイ

### 重みファイルの配置

```bash
# 学習済み重みを所定の場所に配置
cp ai_inference/weights/efficientnet_b0_inspection.pth \
   ai_inference/weights/efficientnet_b0_inspection.pth

# バージョン管理（任意）
cp ai_inference/weights/efficientnet_b0_inspection.pth \
   ai_inference/weights/v1_$(date +%Y%m%d)/efficientnet_b0_inspection.pth
```

### docker-compose での反映

`ai_inference/weights/` は docker-compose でコンテナにマウント済みです:

```yaml
volumes:
  - ./ai_inference/weights:/app/weights:ro
```

```bash
# ai-inference サービスを再起動して新しい重みを反映
docker compose restart ai-inference

# ログで読み込み確認
docker compose logs -f ai-inference | grep -E "model|weight|class"
```

---

## 再学習のトリガー

`needs_review=True` 判定（信頼度 < 0.70）が一定数蓄積すると自動トリガーが発火します:

```bash
# 現在のステータス確認
curl http://localhost:8080/api/retrain/status

# 手動トリガー
curl -X POST http://localhost:8080/api/retrain/trigger \
  -H "X-Api-Key: ${API_KEY}"
```

`.env` の `RETRAIN_WEBHOOK_URL` に CI/CD（Jenkins, GitHub Actions 等）のエンドポイントを
設定することで、自動的に再学習パイプラインを起動できます。

---

## よくある問題

| 症状 | 原因 | 対処 |
|------|------|------|
| `val_acc` が 0.5 以下で止まる | 学習データが少なすぎる | 各クラス 100 枚以上確保 |
| NG クラスの精度が低い | NG データが少ない | `augment_offline.py` で拡張 |
| CUDA OOM エラー | バッチサイズが大きすぎる | `--batch_size` を半分に |
| 推論結果が全て OK | 重みが初期値のまま | `train_sample.py` を実行して学習 |
| `needs_review` が増え続ける | 信頼度閾値が高すぎる | `CONFIDENCE_THRESHOLD=0.60` に下げる |
