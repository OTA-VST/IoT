# dataset_prep – ファインチューニング用データセット準備ツールキット

EfficientNet-B0 の製品外観検査モデルをファインチューニングするための  
データセット収集・変換・分割・拡張・検証スクリプト群です。

## クラス定義

| index | label | 日本語 | 備考 |
|---|---|---|---|
| 0 | OK | 合格品 | |
| 1 | scratch | 表面傷 | |
| 2 | dent | 凹み | |
| 3 | stain | 汚れ・異物 | |

## ワークフロー（シナリオ別）

```
シナリオ3: 画像がまだない
  collect_from_kafka.py  ──→  raw_images/<device_id>/
        ↓ アノテーション作業 (CVAT / LabelImg 等)
  convert_annotations.py ──→  dataset/all/<class>/
        ↓
  augment_offline.py     ──→  dataset/all/<class>/  (少数クラス補完)
        ↓
  split_dataset.py       ──→  dataset/train|val|test/<class>/
        ↓
  validate_dataset.py    ──→  統計・品質確認

シナリオ1,2: ラベル付き画像が一部または全部ある
  [既存画像を dataset/all/<class>/ に配置]
        ↓
  (augment_offline.py)   ──→  少数クラスのみ補完
        ↓
  split_dataset.py       ──→  dataset/train|val|test/<class>/
        ↓
  validate_dataset.py

シナリオ4: CVAT / LabelImg 出力がある
  convert_annotations.py ──→  dataset/all/<class>/
        ↓  (以下シナリオ1,2 と同じ)
```

## スクリプト詳細

### 1. collect_from_kafka.py – フレーム収集

```bash
# Kafka から生フレームを raw_images/ に保存（アノテーション前画像収集）
python collect_from_kafka.py \
    --max_frames 2000 \
    --interval 1.0 \
    --output_dir raw_images
```

### 2. convert_annotations.py – アノテーション変換

```bash
# CVAT XML → ImageFolder
python convert_annotations.py \
    --format cvat_xml \
    --input annotations.xml \
    --images_dir ./raw_images

# Tab 区切りマニフェスト
python convert_annotations.py \
    --format labelimg \
    --input manifest.txt

# CSV (filepath, label)
python convert_annotations.py \
    --format flat_csv \
    --input labels.csv
```

**CVAT タスク設定（画像分類）:**  
タスク種別 = **Classification** / ラベル: `OK`, `scratch`, `dent`, `stain`  
エクスポート形式 = **CVAT for images 1.1**

### 3. augment_offline.py – 少数クラス補完

```bash
# NG クラスを 500 枚まで拡張（デフォルト）
python augment_offline.py --target 500

# 特定クラスのみ
python augment_offline.py --classes dent stain --target 300
```

**拡張処理一覧:**
- 水平・垂直フリップ
- ±30° ランダム回転
- ランダムクロップ（スケール 60–100%）
- 明るさ・コントラスト・彩度・色相ジッター
- ランダムアフィン変換（平行移動・せん断）

### 4. split_dataset.py – train/val/test 分割

```bash
# デフォルト: 70% / 20% / 10% 層化分割
python split_dataset.py

# カスタムパス
python split_dataset.py --input_dir dataset/all --output_dir dataset --seed 42
```

> `TRAIN_RATIO`, `VAL_RATIO`, `TEST_RATIO` 環境変数で比率を変更可能。

### 5. validate_dataset.py – 品質確認

```bash
# 基本統計のみ
python validate_dataset.py

# 壊れた画像・重複チェック込み
python validate_dataset.py --verbose
```

**確認項目:**
- クラスごと / スプリットごとの画像枚数
- クラス不均衡比率（> 5倍でオーグメント推奨）
- スプリット間のファイル名重複（データリーク検出）
- 壊れた画像（`--verbose` 時）

## 設定一覧

| 環境変数 | デフォルト | 説明 |
|---|---|---|
| `RAW_DIR` | `raw_images` | フレーム収集先 |
| `DATASET_DIR` | `dataset` | データセットルート |
| `TRAIN_RATIO` | `0.70` | 訓練割合 |
| `VAL_RATIO` | `0.20` | 検証割合 |
| `TEST_RATIO` | `0.10` | テスト割合 |
| `AUG_TARGET_COUNT` | `500` | 拡張後目標枚数 |
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | 収集元 Kafka |
| `KAFKA_TOPIC` | `camera.images` | 収集元トピック |
| `COLLECT_MAX_FRAMES` | `0` (無制限) | 最大収集フレーム数 |
| `COLLECT_FRAME_INTERVAL_S` | `0.5` | デバイス毎最小収集間隔 (秒) |

## セットアップ

```bash
pip install -r requirements.txt
```
