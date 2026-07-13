# Apache NiFi 取込連携 実装計画書

作成日: 2026-07-10
対象: 既存の Modbus 通信アダプタ `Fa.Communication` で収集したタグ値を、Apache NiFi へ取り込む連携層。
最終的な AI データ基盤 `PLC・カメラ → Modbus → NiFi → Kafka → AI → Spark → PostgreSQL → Superset → HTTP`
の**最初の1区間**を担う。

---

## 1. 方針（確定分）

| 項目 | 内容 |
|---|---|
| 取込境界 | **既存 .NET アダプタ(`Fa.Communication`)を Modbus 収集役として再利用**。NiFi は Modbus を直接叩かない。 |
| 橋渡し | **MQTT**（`Fa.Communication.Mqtt` が publish → NiFi `ConsumeMQTT` が subscribe） |
| 実行環境 | **Docker Compose**（Mosquitto + Apache NiFi 2.x） |
| 本フェーズの完了条件 | 疑似PLC値が MQTT 経由で NiFi に入り、`PutFile` でファイル出力される E2E 疎通 |

理由: NiFi 標準に公式 Modbus プロセッサは無く、既にある堅牢なコレクタ（自動再接続・ポーリング・
スケーリング・不感帯・変化通知）を捨てるのは非合理。NiFi は「取込・整形・振り分け・バッファリング」に専念させる。

---

## 2. .NET ↔ NiFi の契約

- **Topic**: `fa/telemetry/{deviceId}/{tagId}`（例 `fa/telemetry/plc-1/Temperature`）。NiFi は `fa/telemetry/#` を購読。
- **Payload (JSON/UTF-8, QoS1, retain=false)**:
  ```json
  {
    "deviceId": "plc-1",
    "tagId": "Temperature",
    "value": 25.3,
    "quality": "Good",
    "timestampUtc": "2026-07-10T12:34:56.789Z"
  }
  ```
  `TagValue`（`Fa.Communication.Abstractions`）を素直に写像。値は数値/真偽、異常時は `value:null` + `quality`。

---

## 3. 追加コンポーネント

```
src/
├─ Fa.Communication.Mqtt/          … TagValue を MQTT へ送出（MQTTnet ManagedClient）
│   ├─ MqttPublisherOptions        … 接続/トピック設定（環境変数から構築可）
│   ├─ TelemetryPayload            … 送出 JSON スキーマ
│   └─ MqttTagPublisher            … TagValueChanged 購読→publish、自動再接続・切断中キューイング
└─ Fa.Communication.Bridge.Mqtt/   … 常駐ブリッジ・ホスト（Console, Exe）
    ├─ Program                     … Master 生成→publisher 接続→常駐（--demo で疑似Slave同居）
    └─ device-config.json          … Modbus 設定（既存フォーマット）
infra/
├─ docker-compose.yml              … Mosquitto(1883) + NiFi(8443)
├─ mosquitto/mosquitto.conf        … 検証用（匿名許可）
├─ nifi/out/                       … PutFile 出力先（ホストへマウント、目視確認）
└─ README.md                       … 起動・フロー構成・疎通確認手順
```

依存方向: `Fa.Communication.Mqtt` → `Fa.Communication.Abstractions` のみ（Modbus 実装非依存）。
既存コードは**一切変更していない**（新規追加のみ）。

---

## 4. フェーズ計画

| Phase | 内容 | 完了条件 | 状態 |
|---|---|---|---|
| **N0. 送出層** | `Fa.Communication.Mqtt`（Publisher/Options/Payload） | ビルド通過・型契約確定 | ✅ 完了 |
| **N1. ブリッジ** | `Fa.Communication.Bridge.Mqtt`（Master→publish 常駐、--demo） | ソリューションビルド成功／既存テスト39件PASS | ✅ 完了 |
| **N2. 基盤** | Docker Compose（Mosquitto + NiFi）、手順書 | `docker compose up` で両UI起動 | ✅ 完了・実起動確認済 |
| **N3. E2E** | NiFi フロー(ConsumeMQTT→PutFile)構成、疎通確認 | `infra/nifi/out` に JSON 出現 | ✅ 完了（out=30→in=30 実証） |
| **N4. Kafka 延伸** | ConsumeMQTT→〔PublishKafka＋PutFile〕ファンアウト、Kafka(KRaft)追加、topic `fa.telemetry` | Kafka topic に到達 | ✅ **完了（topic に JSON 到達を実証）** |
| **N5. カメラ取込** | 画像/RTSP → NiFi 別フロー | — | 将来 |
| **後段** | Kafka → AI → Spark → PostgreSQL → Superset → HTTP | — | 将来 |

### N4 追加分の構成（実装・検証済）

```
NiFi ConsumeMQTT ─┬─ PublishKafka ─(Kafka3ConnectionService: fa-kafka:9092)─▶ Kafka topic: fa.telemetry
                  └─ PutFile ─▶ /opt/nifi/out（デバッグtap）
```

- Kafka: `apache/kafka:3.9.0` KRaft 単一ノード。内部 `fa-kafka:9092` / ホスト外部 `localhost:9094`。
- Key = `${mqtt.topic}`、Value = 既存 JSON payload（スキーマ変更なし）。
- PublishKafka 型: `org.apache.nifi.kafka.processors.PublishKafka`、CS 型: `Kafka3ConnectionService`。
- **.NET 側は無変更**。

---

## 5. 検証手順（要約）

1. `cd infra && docker compose up -d`（mosquitto / nifi / kafka）
2. `MSYS_NO_PATHCONV=1 bash infra/nifi/setup-flow.sh`（フロー自動構築：ConsumeMQTT→〔PublishKafka＋PutFile〕）
3. `dotnet run --project src/Fa.Communication.Bridge.Mqtt -- --demo`
4. Kafka 受信確認（N4 完了条件）:
   `MSYS_NO_PATHCONV=1 docker exec fa-kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic fa.telemetry --from-beginning --timeout-ms 8000`
5. 併せて `infra/nifi/out/*.json`（ファイル tap）にも出力。
6. 回帰: `dotnet test Fa.Communication.sln`（39件 PASS、.NET 無変更）。

詳細は [infra/README.md](../infra/README.md)。

---

## 6. 未確定・今後詰める点

- **deviceId 採番規約**: 現状は設定/環境変数（既定 `plc-1`）。複数機器時に config へ項目追加するか要決定。
- **MQTT 認証**: ローカルは匿名。実運用は user/pass or TLS を別途。
- **NiFi バージョン**: `apache/nifi:2.0.0` をピン（Java21 同梱）。社内制約があれば 1.28 系へ変更可。
- **フロー定義の版管理**: 初回 GUI 構成後に flow definition(JSON) を `infra/nifi/flow/` へ保存する運用。
