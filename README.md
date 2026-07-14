# Fa.Communication — Modbus TCP FA通信アダプタ

FA（工場自動化）向けの Modbus TCP 通信モジュール（アダプタ）です。
Master（クライアント）／Slave（サーバ）の両方に対応し、後から `One.sln` へ組み込める独立モジュールとして構築しています。

- **通信方式**: Modbus TCP
- **役割**: Master / Slave 両対応
- **対象フレームワーク**: .NET Framework 4.8
- **プロトコル実装**: [NModbus](https://github.com/NModbus/NModbus)（MIT）を採用し、その上に薄いアダプタ層を自作。プロトコルは `IModbusChannel` の裏に隠蔽し差し替え可能。

## クイックスタート

One.sln 側は統合ファサード `ModbusAdapters`（と型定義の `Fa.Communication.Abstractions`）だけを参照すれば使えます。

### マスタ（機器を読みに行く）

```csharp
using Fa.Communication;
using Fa.Communication.Abstractions;

DeviceConfig config = ModbusAdapters.LoadConfig("device-config.json");

using IFieldDeviceAdapter master = ModbusAdapters.CreateMaster(config);
master.TagValueChanged += (s, e) =>
    Console.WriteLine($"{e.Value.TagId} = {e.Value.Value}");

await master.StartAsync(CancellationToken.None);   // 接続＋周期ポーリング開始
double temp = (double)(await master.ReadTagAsync("Temperature", CancellationToken.None)).Value;
await master.WriteTagAsync("Setpoint", 42.0, CancellationToken.None);
await master.StopAsync();
```

### スレーブ（自分が機器として応答する）

```csharp
using IFieldDeviceServer slave = ModbusAdapters.CreateSlave(config);
await slave.StartAsync(CancellationToken.None);

slave.SetTagValue("Temperature", 23.5);            // マスタへ公開する値
slave.TagValueChanged += (s, e) =>                 // マスタが書込んだら通知
    Console.WriteLine($"master wrote {e.Value.TagId} = {e.Value.Value}");
```

## 設定ファイル（JSON）仕様

```jsonc
{
  "host": "127.0.0.1",     // 接続先（マスタ）／待受けアドレス（スレーブ）
  "port": 502,             // TCPポート
  "unitId": 1,             // ユニットID（スレーブアドレス）
  "pollIntervalMs": 1000,  // ポーリング周期
  "timeoutMs": 3000,       // 要求タイムアウト
  "retryCount": 3,         // 初回接続リトライ回数
  "tags": [
    {
      "tagId": "Temperature",     // タグ識別子（一意）
      "objectType": "HoldingRegister", // Coil | DiscreteInput | HoldingRegister | InputRegister
      "address": 0,               // 開始アドレス（0基点）
      "valueType": "Int16",       // Bool | Int16 | UInt16 | Int32 | UInt32 | Float32
      "wordOrder": "BigEndian",   // BigEndian | LittleEndian（32bit値のワード順）
      "scale": 0.1,               // 論理値 = 生値 × scale + offset
      "offset": 0.0,
      "access": "ReadWrite",      // ReadOnly | ReadWrite
      "deadband": 0.2             // 不感帯（この差以下の変化は通知しない。0で全変化通知）
    }
  ]
}
```

列挙値は文字列で記述します。コメント（`//`）と末尾カンマも許容されます。

## プロジェクト構成

```
src/
├─ Fa.Communication.Abstractions/   依存ゼロのコア（I/F・データモデル）※One.slnが参照
├─ Fa.Communication.Modbus/         NModbusベースのMaster/Slave実装
├─ Fa.Communication.Configuration/  設定ファイル(JSON)読込
├─ Fa.Communication/                One.sln向け統合ファサード（ModbusAdapters）
└─ Fa.Communication.Host.Sample/    動作確認用コンソール
tests/
└─ Fa.Communication.Modbus.Tests/   単体・結合テスト（in-processループバック）
poc/
└─ ModbusLoopback/                  Phase 0 疎通PoC
docs/
└─ modbus-adapter-plan.md           実装計画書
```

### アーキテクチャ

| 層 | 役割 |
|---|---|
| **Abstractions** | `IFieldDeviceAdapter`（マスタ）／`IFieldDeviceServer`（スレーブ）ファサード、`IModbusChannel`（差し替えの継ぎ目）、`DeviceConfig`/`TagDefinition`/`TagValue`、列挙型。外部依存なし。 |
| **Modbus** | NModbus 実装。`NModbusTcpMasterChannel`、`ModbusMasterAdapter`（接続管理・自動再接続・ポーリング）、`ModbusSlaveAdapter`（データストア応答・書込検知）、`TagCodec`（型/ワード順/スケール変換）、`ChangeDetector`（不感帯）。 |
| **Configuration** | JSON → `DeviceConfig` の読込（`DeviceConfigLoader`）。 |
| **Fa.Communication** | 統合ファサード `ModbusAdapters`。設定読込〜生成を1クラスに集約。 |

## ビルドとテスト

```bash
dotnet build Fa.Communication.sln -c Release
dotnet test  Fa.Communication.sln
```

サンプル実行（設定読込 → Slave/Master ループバック → 不感帯付き変化通知の実演）:

```bash
dotnet run --project src/Fa.Communication.Host.Sample
```

## One.sln への組み込み

1. `src/Fa.Communication.*` の各 csproj を `One.sln` に追加、または成果物 DLL を参照。
2. 利用側プロジェクトから `Fa.Communication` と `Fa.Communication.Abstractions` を参照。
3. 上記クイックスタートのとおり `ModbusAdapters` から生成して利用。

## AI データ基盤への拡張（Apache NiFi 連携）

本アダプタが収集したタグ値を、AI データ基盤へ流し込むための取込層を追加しています。
全体像は `PLC・カメラ → Modbus → NiFi → Kafka → AI → Spark → PostgreSQL → Superset → HTTP`。
その**前半区間**（Modbus → MQTT → NiFi → Kafka → Spark → PostgreSQL → Superset → Apache HTTP 公開）が動きます。

```
Fa.Communication(Master) ─▶ MqttTagPublisher ─MQTT─▶ Mosquitto ─▶ NiFi ConsumeMQTT ─┬─▶ PublishKafka ─▶ Kafka(fa.telemetry)
                                                                                    └─▶ PutFile ─▶ infra/nifi/out（tap）
Kafka(fa.telemetry) ─▶ Spark Structured Streaming ─┬─▶ telemetry(生)     ─▶ PostgreSQL(fa) ─▶ Superset(8088)
                                                   └─▶ telemetry_agg(集計) ─▶ PostgreSQL(fa)     ダッシュボード可視化
Superset(8088) ─▶ Apache HTTP リバースプロキシ(fa-httpd:8080) ─▶ ブラウザ http://localhost:8080/
```

- `src/Fa.Communication.Mqtt/` … `TagValue` を JSON 化して MQTT へ送出（MQTTnet, 自動再接続）。
- `src/Fa.Communication.Bridge.Mqtt/` … Master と Publisher を配線する常駐ホスト。`--demo` で疑似機器を同居実行。
- `infra/` … Mosquitto + NiFi + Kafka + Spark + PostgreSQL + Superset + Apache HTTP の Docker Compose、各自動構築スクリプト。

クイックスタート:

```bash
cd infra && docker compose up -d                                    # 全サービス起動(初回 Spark/Superset は数分)
MSYS_NO_PATHCONV=1 bash infra/nifi/setup-flow.sh                    # NiFi フロー自動構築(ConsumeMQTT→Kafka+File)
bash infra/superset/setup.sh                                        # Superset 初期化＋ダッシュボード自動構築
dotnet run --project src/Fa.Communication.Bridge.Mqtt -- --demo     # 疑似PLC値を送出
# http://localhost:8088 (admin/admin) → Dashboards → 'FA テレメトリ' にグラフ表示（確認法は infra/README.md）
# Apache HTTP 公開: http://localhost:8080/ （Superset を素通し。ホスト80番使用時は 8080 にフォールバック）
```

詳細: [infra/README.md](infra/README.md) ／ 計画: [docs/nifi-integration-plan.md](docs/nifi-integration-plan.md), [docs/spark-postgres-plan.md](docs/spark-postgres-plan.md), [docs/superset-plan.md](docs/superset-plan.md), [docs/http-publish-plan.md](docs/http-publish-plan.md)

## ライセンス / 依存

- NModbus 3.0.81（MIT）
- System.Text.Json 8.0.5（設定読込）
- MQTTnet 4.3.7（MIT, NiFi 連携の MQTT 送出）
