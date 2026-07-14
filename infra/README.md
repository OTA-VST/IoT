# infra — データ基盤スタック（Modbus → MQTT → NiFi → Kafka → Spark → PostgreSQL → Superset → Apache HTTP）

`PLC(Modbus) → Fa.Communication → MQTT(Mosquitto) → NiFi → Kafka → Spark → PostgreSQL → Superset → Apache HTTP → ブラウザ`
の区間をローカルで動かすための実行基盤。

```
[疑似PLC=in-proc Slave] ─Modbus─▶ Fa.Communication(Master)
        ─▶ MqttTagPublisher ─MQTT(1883)─▶ Mosquitto
        ─▶ NiFi ConsumeMQTT ─┬─▶ PublishKafka ─▶ Kafka topic: fa.telemetry ─▶ Spark ─┬─▶ telemetry(生)
                             └─▶ PutFile ─▶ ./nifi/out/*.json（tap）                  └─▶ telemetry_agg(集計)
                                                                                          → PostgreSQL(fa)
                                                                                          → Superset(8088) 可視化
                                                                                          → Apache HTTP(8080) → ブラウザ
```

## 前提

- Docker Desktop（Windows 11）
- .NET SDK（ブリッジ実行用。リポジトリ既存の net48 ビルド環境）
- `python` と `curl`（フロー構築スクリプト用）
- ネット接続（初回のみ Spark が Kafka/Postgres コネクタを `--packages` で取得）

> **Windows/git-bash 注意**: `docker exec fa-kafka /opt/kafka/...` のように
> コンテナ内の絶対パスを渡すコマンドは、git-bash のパス変換で失敗する。
> 先頭に `MSYS_NO_PATHCONV=1` を付けること（例は本書に記載）。

## 1. スタック起動

```powershell
cd C:\Git\IoT\infra
docker compose up -d
docker compose ps          # fa-mosquitto / fa-nifi / fa-kafka / fa-postgres / fa-spark が Up
```

- PostgreSQL: `fa-postgres:5432`（DB `fa` / user `fa` / pass `faLocal2026!`、ホストからは `localhost:5432`）。
  初回起動時に `postgres/init.sql` で `telemetry` / `telemetry_agg` を作成。
- Spark: `apache/spark:3.5.3` が `spark/stream_job.py` を local[*] で実行し、Kafka を購読して PostgreSQL へ書く。
  初回は `--packages` の取得で数分。`docker logs -f fa-spark` で `INFO ... progress` が出れば処理中。
- Superset: `apache/superset` に psycopg2 を足した拡張イメージ（`superset/Dockerfile`, `build` される）。
  UI は <http://localhost:8088>（admin/admin）。メタデータは SQLite を volume `fa-superset-home` に永続化。
- Apache HTTP: `httpd:2.4` をリバースプロキシとして Superset の前段に配置（`httpd/httpd.conf`、volume 不要）。
  公開URL は <http://localhost:8080>（admin/admin をそのまま素通し）。
  ホスト80番が空いていれば compose の `"8080:80"` を `"80:80"` に戻して <http://localhost/> で公開してよい。

Superset の初期化＋ダッシュボード自動構築（初回のみ）:

```bash
bash infra/superset/setup.sh
# = superset db upgrade / create-admin / init を実行後、provision.py で
#   DB接続「fa」＋データセット(telemetry, telemetry_agg)＋サンプルチャート2枚＋ダッシュボード「FA テレメトリ」を作成
```

> `provision.py` は冪等（既存は再利用）。作り直す場合は `docker compose down -v`（volume 削除）後に再実行。

- NiFi UI: <https://localhost:8443/nifi>（自己署名証明書の警告は許可して続行）
- ログイン: ユーザ `admin` / パスワード `faNiFiLocal2026!`（`docker-compose.yml` の環境変数）
- NiFi は初回起動に 1〜2 分かかる。トークンが取れれば準備完了（`docker logs -f fa-nifi`）。
- Kafka: 内部 `fa-kafka:9092`（NiFi など同一ネットワーク用）／ホスト `localhost:9094`（ホスト側ツール用）。

トピック作成（未作成でも PublishKafka の auto-create で救済されるが明示推奨）:

```bash
MSYS_NO_PATHCONV=1 docker exec fa-kafka /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 --create --if-not-exists \
  --topic fa.telemetry --partitions 1 --replication-factor 1
```

## 2. NiFi フローを構成

### 方法A（推奨・自動）: REST 構築スクリプト

GUI 操作なしで `ConsumeMQTT ─┬─ PublishKafka / └─ PutFile`（ファンアウト）を構築・起動する。

```bash
# 新規 NiFi（compose down/up 直後）で実行すること（既存フローがあると二重生成になる）
MSYS_NO_PATHCONV=1 bash infra/nifi/setup-flow.sh
```

（`python` と `curl` が必要。E2E 検証で実際に使用した手順をそのままスクリプト化したもの。
Kafka コントローラサービス `Kafka3ConnectionService` の生成・有効化、PublishKafka の設定まで含む。）

> 既にフローがある NiFi に再実行するとプロセッサ/コントローラサービスが二重生成される。
> 作り直す場合は `docker compose rm -sf nifi && docker compose up -d nifi` で NiFi を初期化してから実行する。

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

### Kafka3ConnectionService（コントローラサービス）

PublishKafka は broker を直接指定せず、このコントローラサービス経由で接続する（NiFi 2.0 仕様）。

| プロパティ | 値 |
|---|---|
| Bootstrap Servers (`bootstrap.servers`) | `fa-kafka:9092` |

作成後 **Enable** する。

### PublishKafka

| プロパティ | 値 |
|---|---|
| Kafka Connection Service | 上記 `Kafka3ConnectionService` |
| Topic Name | `fa.telemetry` |
| Kafka Key | `${mqtt.topic}` |

- `success` / `failure` は auto-terminate。

### PutFile

| プロパティ | 値 |
|---|---|
| Directory | `/opt/nifi/out` |
| Conflict Resolution Strategy | `replace` |

- **ファンアウト**: ConsumeMQTT の `Message` リレーションを **PublishKafka と PutFile の両方**へ接続。
- ConsumeMQTT の `parse.failure`、PutFile の `success`/`failure` は auto-terminate。
- 3 プロセッサを選択して Start（▶）。

> PutFile は `replace` 戦略のためファイル名が衝突すると上書きされ、ファイル数が Kafka の件数より
> 少なくなることがある（デバッグ用 tap のため許容）。正確な件数は Kafka 側で確認する。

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

## 4. 疎通確認（レイヤ別）

**(a) ブローカ到達**
```powershell
docker exec -it fa-mosquitto mosquitto_sub -t "fa/telemetry/#" -v
```

**(b) NiFi 画面** — ConsumeMQTT / PublishKafka / PutFile の In/Out カウンタが増加。

**(c) Kafka 受信（N4 の完成条件）**
```bash
MSYS_NO_PATHCONV=1 docker exec fa-kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 --topic fa.telemetry --from-beginning --timeout-ms 8000
# 例: {"deviceId":"plc-1","tagId":"Temperature","value":25.3,"quality":"Good","timestampUtc":"..."}

# 件数(オフセット)確認
MSYS_NO_PATHCONV=1 docker exec fa-kafka /opt/kafka/bin/kafka-get-offsets.sh \
  --bootstrap-server localhost:9092 --topic fa.telemetry
```

**(d) ファイル tap（デバッグ用）**
```powershell
dir C:\Git\IoT\infra\nifi\out
```

**(e) PostgreSQL 永続化（Spark 区間の完成条件）**
```bash
# 生テレメトリ
MSYS_NO_PATHCONV=1 docker exec fa-postgres psql -U fa -d fa -c \
  "SELECT tag_id,value_num,value_bool,event_time FROM telemetry ORDER BY event_time DESC LIMIT 5;"
# 1分ウィンドウ集計（数値タグのみ）
MSYS_NO_PATHCONV=1 docker exec fa-postgres psql -U fa -d fa -c \
  "SELECT window_start,tag_id,avg_value,min_value,max_value,sample_count FROM telemetry_agg ORDER BY window_start DESC LIMIT 10;"
```
→ `telemetry` に行が増え、`telemetry_agg` に avg/min/max/count が入れば Kafka→Spark→PostgreSQL 疎通OK。

**(f) Superset 可視化（PostgreSQL→Superset の完成条件）**
- ブラウザ <http://localhost:8088>（admin/admin）→ Dashboards → **FA テレメトリ** にグラフ表示。
- API でチャートのデータ取得を確認する例:
  ```bash
  B=http://localhost:8088
  TOKEN=$(curl -s -c /tmp/ss.txt -X POST $B/api/v1/security/login -H 'Content-Type: application/json' \
    -d '{"username":"admin","password":"admin","provider":"db","refresh":true}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
  curl -s -b /tmp/ss.txt $B/api/v1/chart/ -H "Authorization: Bearer $TOKEN" \
    | python -c "import sys,json;[print(r['id'],r['slice_name']) for r in json.load(sys.stdin)['result']]"
  ```

**(g) Apache HTTP 公開（Superset→HTTP の完成条件）**
- ブラウザ <http://localhost:8080>（admin/admin）→ Dashboards → **FA テレメトリ** 表示。
- Apache 経由でヘルス／ログイン／API 透過を確認する例:
  ```bash
  BASE=http://localhost:8080
  curl -s -o /dev/null -w "health=%{http_code}\n" $BASE/health   # => 200
  curl -s -o /dev/null -w "login=%{http_code}\n"  $BASE/login/   # => 200
  docker logs fa-httpd 2>&1 | tail -n 5                          # GET /health, /login/ が見える
  # API ログイン→ダッシュボード一覧まで Apache 経由で通ることを確認
  TOKEN=$(curl -s -c /tmp/h.txt -X POST $BASE/api/v1/security/login -H 'Content-Type: application/json' \
    -d '{"username":"admin","password":"admin","provider":"db","refresh":true}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
  curl -s -b /tmp/h.txt $BASE/api/v1/dashboard/ -H "Authorization: Bearer $TOKEN" \
    | python -c "import sys,json;[print(r['id'],r['dashboard_title']) for r in json.load(sys.stdin)['result']]"
  ```
→ `/health` 200・`/login/` 200・ダッシュボード「FA テレメトリ」取得で Superset→Apache HTTP 公開が疎通OK。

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
