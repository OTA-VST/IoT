# Edge AI 推論 — ONNX Runtime デプロイガイド

PyTorch を使わない軽量推論サービス。Jetson Nano / Raspberry Pi / 小型 x86 サーバーで動作。

## アーキテクチャ

```
[PyTorchモデル (.pth)] → export_onnx.py → [ONNXモデル (.onnx)] → エッジデバイスへコピー
                                                                        ↓
                                                               [inference_onnx.py]
                                                               onnxruntime で推論
                                                                        ↓
                                                               Kafka / API Server
```

## 1. ONNX モデルへの変換（サーバー側で実施）

```bash
cd IoT

# 基本変換
python edge_inference/export_onnx.py \
  --weights ai_inference/weights/efficientnet_b0_inspection.pth \
  --output  edge_inference/weights/model.onnx

# INT8 量子化あり（モデルサイズ約4分の1、CPU 推論高速化）
python edge_inference/export_onnx.py \
  --weights ai_inference/weights/efficientnet_b0_inspection.pth \
  --output  edge_inference/weights/model.onnx \
  --quantize

# ONNX Simplifier でノード最適化も実施
python edge_inference/export_onnx.py \
  --quantize --simplify
```

必要パッケージ（変換時のみ）:
```bash
pip install torch torchvision onnx onnxruntime
pip install onnx-simplifier    # --simplify オプション使用時
```

---

## 2. TensorRT 変換（Jetson / NVIDIA GPU）

ONNX を TensorRT エンジンに変換するとさらに 5〜10 倍高速化。

```bash
# Jetson 上で実行
trtexec \
  --onnx=model.onnx \
  --saveEngine=model.trt \
  --fp16 \
  --workspace=1024   # MB
```

> TensorRT エンジンはデバイスごとにコンパイルが必要。  
> 別のデバイスで作成したエンジンは移植不可。

---

## 3. docker compose で起動（通常の ai-inference と排他）

```bash
# edge-inference を起動（PyTorch の ai-inference は停止しておく）
docker compose --profile edge up -d edge-inference

# GPU (CUDA) を使用する場合
ONNX_PROVIDERS=CUDAExecutionProvider,CPUExecutionProvider \
docker compose --profile edge up -d edge-inference
```

---

## 4. エッジデバイス直接デプロイ（Jetson Nano 例）

```bash
# エッジデバイスに .onnx と edge_inference/ をコピー
scp edge_inference/weights/model.onnx jetson-user@192.168.1.50:~/weights/
rsync -r edge_inference/ jetson-user@192.168.1.50:~/edge_inference/

# Jetson 上でビルド（onnxruntime-gpu は L4T 用ホイールを使用）
ssh jetson-user@192.168.1.50

# pip install 時は Jetson 向けホイールを使用
pip3 install onnxruntime-gpu \
  --extra-index-url https://elinux.org/Jetson_Zoo

# 起動
cd ~/edge_inference
MODEL_PATH=~/weights/model.onnx \
KAFKA_BOOTSTRAP_SERVERS=192.168.1.10:9092 \
API_SERVER_URL=http://192.168.1.10:8080 \
ONNX_PROVIDERS=TensorrtExecutionProvider,CUDAExecutionProvider,CPUExecutionProvider \
python inference_onnx.py
```

---

## 5. パフォーマンス比較

| 環境 | モデル | 推論速度 (fps) |
|------|--------|----------------|
| x86 CPU (i7) | PyTorch fp32 | ~15 fps |
| x86 CPU (i7) | ONNX fp32 | ~20 fps |
| x86 CPU (i7) | ONNX INT8 | ~35 fps |
| Jetson Nano (GPU) | ONNX CUDA | ~40 fps |
| Jetson Nano (GPU) | TensorRT fp16 | ~80 fps |

> 数値は EfficientNet-B0、入力 224×224 の場合の目安

---

## 6. モデルのウォームアップ

最初の推論は JIT コンパイルで遅い場合がある。  
本番環境では起動直後にダミー画像を数回推論してウォームアップする。

```python
# 自動ウォームアップはサービス起動時に実行済み
# inference_onnx.py の _load_session() 内で実施
```

---

## ファイル構成

```
edge_inference/
├── export_onnx.py       # PyTorch → ONNX 変換ツール
├── inference_onnx.py    # ONNX Runtime Kafka コンシューマー
├── config_edge.py       # 設定（環境変数で上書き可）
├── requirements.txt     # onnxruntime, PIL, confluent-kafka
├── Dockerfile           # 軽量イメージ（PyTorch 不要、~400MB）
├── weights/             # .onnx ファイル配置ディレクトリ
└── README.md            # 本ファイル
```
