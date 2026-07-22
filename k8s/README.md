# Kubernetes / Helm デプロイガイド

IoT 外観検査パイプラインを Kubernetes クラスターに Helm でデプロイする手順です。

## 前提条件

| ツール | バージョン |
|--------|-----------|
| kubectl | ≥ 1.27 |
| helm | ≥ 3.12 |
| Docker レジストリ | Docker Hub / GHCR / ACR 等 |
| k8s クラスター | EKS / GKE / AKS / k3s 等 |

---

## 1. Docker イメージのビルドとプッシュ

```bash
REGISTRY=ghcr.io/ota-vst

# 各サービスをビルド
docker build -t $REGISTRY/iot-api-server:latest    ./api_server
docker build -t $REGISTRY/iot-ai-inference:latest  ./ai_inference
docker build -t $REGISTRY/iot-spark:latest         ./spark_aggregator
docker build -t $REGISTRY/iot-camera-ingest:latest ./camera_ingest
docker build -t $REGISTRY/iot-web-ui:latest        ./web_ui

docker push $REGISTRY/iot-api-server:latest
docker push $REGISTRY/iot-ai-inference:latest
docker push $REGISTRY/iot-spark:latest
docker push $REGISTRY/iot-camera-ingest:latest
docker push $REGISTRY/iot-web-ui:latest
```

---

## 2. values.yaml のカスタマイズ

`k8s/helm/values.yaml` をそのまま使うか、上書き用ファイルを作成します。

```yaml
# values-production.yaml の例
global:
  imageRegistry: "ghcr.io/ota-vst/"
  imagePullPolicy: Always

postgres:
  password: "your-strong-password"   # 必須

apiServer:
  apiKey: "your-api-key"            # X-Api-Key 認証に使用
  replicas: 2
  ingress:
    enabled: true
    host: api.your-domain.com
    tls: true

grafana:
  adminPassword: "your-grafana-pw"
  ingress:
    enabled: true
    host: grafana.your-domain.com
```

---

## 3. デプロイ

```bash
# Helm チャートのディレクトリに移動
cd k8s/helm

# 初回インストール
helm install iot . \
  -f values-production.yaml \
  --namespace iot-inspection \
  --create-namespace

# アップグレード（設定変更・イメージ更新時）
helm upgrade iot . \
  -f values-production.yaml \
  --namespace iot-inspection
```

---

## 4. 状態確認

```bash
# Pod 状態
kubectl get pods -n iot-inspection

# サービス一覧
kubectl get svc -n iot-inspection

# Ingress 確認
kubectl get ingress -n iot-inspection

# API サーバーログ
kubectl logs -n iot-inspection -l app.kubernetes.io/name=api-server -f

# AI 推論ログ
kubectl logs -n iot-inspection -l app.kubernetes.io/name=ai-inference -f
```

---

## 5. モデル重みの更新（hot reload）

```bash
# weights PVC に新しい重みをコピー
kubectl cp ./ai_inference/weights/model.pth \
  iot-inspection/$(kubectl get pod -n iot-inspection -l app.kubernetes.io/name=ai-inference -o jsonpath='{.items[0].metadata.name}'):/weights/model.pth

# MODEL_RELOAD_POLL_S 秒後に自動で再読み込みされる（コンテナ再起動不要）
```

---

## 6. スケールアウト

```bash
# AI 推論を手動スケール
kubectl scale deployment iot-ai-inference \
  -n iot-inspection --replicas=3

# HPA の状態確認
kubectl get hpa -n iot-inspection
```

---

## 7. アンインストール

```bash
helm uninstall iot -n iot-inspection

# PVC は自動削除されないため手動で削除
kubectl delete pvc -n iot-inspection --all
```

---

## アーキテクチャ図

```
[カメラ/PLC]
     ↓
[camera-ingest] → [kafka] → [ai-inference] → [api-server] ← [web-ui (React)]
                                ↓                  ↑
                         [spark-aggregator] ───────┘
                                ↓
                          [postgres] ← [grafana + prometheus]
```

## ポート一覧

| サービス | ClusterIP ポート | NodePort (オプション) |
|---------|----------------|----------------------|
| api-server | 8080 | — |
| web-ui | 80 | — |
| grafana | 3000 | — |
| prometheus | 9090 | — |
| kafka | 9092 | — |
| postgres | 5432 | — |

> Ingress を使わない場合は `kubectl port-forward` でアクセスできます。
>
> ```bash
> kubectl port-forward svc/iot-api-server 8080:8080 -n iot-inspection
> kubectl port-forward svc/iot-web-ui 3001:80 -n iot-inspection
> kubectl port-forward svc/iot-grafana 3000:3000 -n iot-inspection
> ```
