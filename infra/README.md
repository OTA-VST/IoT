# infra — NiFi 取込スタック（第1マイルストーン）

`PLC(Modbus) → Fa.Communication → MQTT(Mosquitto) → Apache NiFi → ファイル出力` の
最初の1区間をローカルで動かすための実行基盤。

```
[疑似PLC=in-proc Slave] ─Modbus─▶ Fa.Communication(Master)
        ─▶ MqttTagPublisher ─MQTT(1883)─▶ Mosquitto
        ─▶ NiFi ConsumeMQTT ─▶ PutFile ─▶ ./nifi/out/*.json
```

## 前提

- Docker Desktop（Windows 11）
- .NET SDK（ブリッジ実行用。リポジトリ既存の net48 ビルド環境）

## 1. スタック起動

```powershell
cd C:\Git\IoT\infra
docker compose up -d
docker compose ps          # fa-mosquitto / fa-nifi が Up
```

- NiFi UI: <https://localhost:8443/nifi>（自己署名証明書の警告は許可して続行）
- ログイン: ユーザ `admin` / パスワード `faNiFiLocal2026!`（`docker-compose.yml` の環境変数）
- NiFi は初回起動に 1〜2 分かかる。`docker logs -f fa-nifi` に `NiFi has started` が出れば準備完了。

## 2. NiFi フローを構成

### 方法A（推奨・自動）: REST 構築スクリプト

GUI 操作なしで ConsumeMQTT→PutFile を構築・起動する。

```bash
bash infra/nifi/setup-flow.sh
```

（`python` と `curl` が必要。E2E 検証で実際に使用した手順をそのままスクリプト化したもの。）

### 方法B（手動）: GUI で構成

ConsumeMQTT → PutFile の2プロセッサを繋ぐ。キャンバスにドラッグして下表のとおり設定する。

### ConsumeMQTT

| プロパティ | 値 |
|---|---|
| Broker URI | `tcp://fa-mosquitto:1883` |
| Client ID | `nifi-consumer` |
| Topic Filter | `fa/telemetry/#` |
| Quality of Service (QoS) | `1` |
| Max Queue Size | `1000` |

> ブローカ host は **コンテナ名 `fa-mosquitto`**（NiFi コンテナから見た名前）。`localhost` ではない点に注意。

### PutFile

| プロパティ | 値 |
|---|---|
| Directory | `/opt/nifi/out` |
| Conflict Resolution Strategy | `replace` |

- ConsumeMQTT の `Message` リレーションを PutFile へ接続。
- PutFile の `success` / `failure` は（検証用途なので）自動終了（auto-terminate）に設定。
- 両プロセッサを選択して Start（▶）。

### フロー定義の保存（任意・再利用のため）

構成後、キャンバス空白を右クリック →「Download flow definition」で JSON を取得し、
`infra/nifi/flow/` に置いておくと次回以降インポートで再現できる。

## 3. データを流す（別ターミナル）

```powershell
cd C:\Git\IoT
dotnet run --project src/Fa.Communication.Bridge.Mqtt -- --demo
```

コンソールに `→ publish fa/telemetry/plc-1/Temperature = 25.3 (Good)` が周期的に出れば送出中。
（実機に切り替える場合は `--demo` を外し、`src/Fa.Communication.Bridge.Mqtt/device-config.json` を実機設定に。）

## 4. 疎通確認（3レイヤ）

**(a) ブローカ到達**
```powershell
docker exec -it fa-mosquitto mosquitto_sub -t "fa/telemetry/#" -v
```

**(b) NiFi 画面** — ConsumeMQTT / PutFile の In/Out カウンタが増加。

**(c) 最終出力（E2E 完成条件）**
```powershell
dir C:\Git\IoT\infra\nifi\out
type C:\Git\IoT\infra\nifi\out\<出力ファイル名>
# 例: {"deviceId":"plc-1","tagId":"Temperature","value":25.3,"quality":"Good","timestampUtc":"..."}
```

## 5. 停止・破棄

```powershell
# ブリッジ: Ctrl+C
docker compose stop         # 一時停止
docker compose down         # コンテナ削除（./nifi/out の出力は残る）
docker compose down -v      # ボリュームも削除
```

## MQTT 接続設定の上書き（環境変数）

ブリッジ側は既定 `localhost:1883`。必要に応じて上書き可。

| 環境変数 | 既定 | 説明 |
|---|---|---|
| `MQTT_HOST` | `localhost` | ブローカ host |
| `MQTT_PORT` | `1883` | ブローカ port |
| `MQTT_DEVICE_ID` | `plc-1` | トピック/payload の deviceId |
| `MQTT_TOPIC_PREFIX` | `fa/telemetry` | トピック接頭辞 |
| `MQTT_QOS` | `1` | QoS(0/1/2) |
| `MQTT_CLIENT_ID` | `fa-bridge` | クライアントID |

## 次フェーズへの拡張点

- 出口 `PutFile` を **`PublishKafka`** に差し替える（Broker=別途追加する Kafka）だけで Kafka 区間へ延伸できる。
- カメラ系（画像/RTSP）は別フローとして NiFi に追加（本スタックの範囲外）。
