# Modbus FA通信アダプタ 実装計画書

作成日: 2026-07-10
対象: モドバス(Modbus)で動作する FA用通信モジュール（アダプタ）。将来的に `One.sln` へ組み込む前提の独立モジュールとして構築する。

---

## 1. 前提・要件（確定分）

| 項目 | 内容 |
|---|---|
| 通信方式 | **Modbus TCP**（Ethernet/TCP-IP） |
| 役割 | **Master(クライアント) と Slave(サーバ) の両方** に対応 |
| ターゲットフレームワーク | **.NET Framework 4.8** |
| 組込先 | `One.sln`（後付けで参照追加できる独立csprojとして作る） |
| プロトコル実装方針 | 既存ライブラリ(NModbus) + 薄い自作アダプタ層（後述、抽象化により差し替え可能に） |

### 未確定事項（着手前に確定したい）
- **依存ゼロが必須要件か？**（YESなら NModbus不採用→自前実装。抽象化I/Fの裏実装のみ差し替えで計画骨格は不変）
- 対象PLC/機器の型式・レジスタ表・IP/UnitId・ポーリング周期
- `One.sln` の命名規約（プロジェクト名を合わせる）

---

## 2. 既存ライブラリ vs 自前実装（判断根拠）

| 観点 | 既存ライブラリ活用 | 自前実装 |
|---|---|---|
| プロトコル実装の正しさ | ◎ 実績多数で検証済み | △ 全て自作でバグ源になりやすい |
| 工数 | ◎ 数日でMaster/Slave両方動く | ✗ 数週間規模 |
| 実機互換性 | ◎ 多数機器で揉まれている | △ ベンダ固有クセに都度対応 |
| 外部依存 | △ NuGet依存が増える | ◎ 依存ゼロ（監査が厳しい現場で有利） |
| 細かい挙動制御 | ○ ラッパで大半カバー | ◎ 完全に自由 |
| 保守 | ○ 更新追従が必要 | △ 全部自社保守 |

### ライブラリ選択肢（.NET Framework 4.8での可否）
- **NModbus**（現行メンテ版, MIT, `netstandard2.0`）… TCPのMaster/Slave両対応。**4.8から利用可**。今回要件に最も素直。→ **採用候補**
- FluentModbus … `netstandard2.1`主体で **4.8では参照不可**。除外。
- EasyModbusTCP … 品質・ライセンス面で見送り。

### 推奨
**NModbus を採用し、その上に薄い「FAアダプタ層」を自作**する。
理由: Modbusフレーミング自体を作り込む価値は薄く、FAで効く価値は
*接続管理・自動再接続・ポーリングスケジューラ・タグ/レジスタマッピング・スケーリング・スレッド安全・One.slnへの綺麗な統合I/F* にある。

**設計上の保険**: プロトコルを自作インターフェース(`ITransport`)の裏に隠し、
「自前実装／別ライブラリへの差し替え」を低コストにする。＝ライブラリ選定に計画全体が縛られない。

---

## 3. ソリューション構成

`One.sln` に後付けできる独立csproj群として構築（すべて .NET Framework 4.8）。

```
IoT/
├─ src/
│  ├─ Fa.Communication.Abstractions/   … 依存ゼロのコア(I/F・データモデル)
│  ├─ Fa.Communication.Modbus/         … NModbusベースのMaster/Slave実装
│  ├─ Fa.Communication.Configuration/  … 設定ファイル(JSON)読込
│  ├─ Fa.Communication/                … One.sln向け統合ファサード(ModbusAdapters)
│  └─ Fa.Communication.Host.Sample/    … 動作確認用コンソール(組込前の検証)
├─ tests/
│  └─ Fa.Communication.Modbus.Tests/   … Master↔Slaveループバック統合テスト
└─ docs/
   └─ modbus-adapter-plan.md           … 本計画書
```
※プロジェクト名は `One.sln` の命名規約に合わせて後で調整。

---

## 4. アーキテクチャ層

1. **Abstractions層（依存ゼロ）**
   - `IFieldDeviceAdapter`（Start / Stop / ReadTag / WriteTag / Subscribe）
   - タグ値モデル、`ITransport` 抽象、設定モデル
   - → `One.sln` はこの層だけを参照すれば使える（実装詳細から隔離）

2. **Modbus実装層**
   - NModbusラッパ
   - Master: ポーリング・自動再接続
   - Slave: データストア応答
   - レジスタ ⇔ タグ変換

3. **クロスカッティング**
   - タイムアウト/リトライ、ロギング抽象（DIを強制しない）、CancellationToken、スレッド安全

---

## 5. 設計で必ず詰める論点（レジスタマッピング）

- ファンクションコード（FC01/02/03/04 読、FC05/06/15/16 書）
- レジスタ種別（Coil / DiscreteInput / Holding / Input）
- データ型（bit, int16/uint16, int32/uint32, float32, 文字列）
- **ワード順（ビッグ/リトルエンディアン）** ← FAで事故が最も多い箇所
- スケーリング係数・オフセット、UnitId、ポーリング周期

---

## 6. フェーズ計画

| Phase | 内容 | 完了条件 | 状態 |
|---|---|---|---|
| **0. PoC** | NModbusでTCP Master読取＋Slaveをin-processで立ててループバック疎通 | ローカルで read/write が往復 | ✅ 完了 (`poc/ModbusLoopback`, 全4項目PASS) |
| **1. 基盤** | ソリューション/3プロジェクト作成、Abstractions層のI/F・データモデル確定 | ビルド通過・I/Fレビュー完了 | ✅ 完了 (`Fa.Communication.sln`, ビルド成功/テスト8件PASS) |
| **2. Master** | 接続管理・自動再接続・ポーリングスケジューラ・レジスタ→タグ変換 | 疑似Slave相手に周期収集 | ✅ 完了 (`TagCodec`/`ModbusMasterAdapter`, テスト20件PASS) |
| **3. Slave** | データストア・要求応答・タグ→レジスタ反映 | Masterツールから読書き可 | ✅ 完了 (`IFieldDeviceServer`/`ModbusSlaveAdapter`, テスト24件PASS) |
| **4. 設定/通知** | デバイス設定・レジスタマップ定義、値変化イベント/購読 | 設定ファイルから起動・変化通知 | ✅ 完了 (`Fa.Communication.Configuration`/不感帯, テスト34件PASS) |
| **5. 統合ファサード** | One.sln が呼ぶ薄いFacade、サンプルホストで実演 | サンプルで一連の動作確認 | ✅ 完了 (`Fa.Communication`/`ModbusAdapters`, テスト36件PASS) |
| **6. テスト/文書** | ループバック統合テスト、（可能なら）実機接続、README | テストグリーン・手順書 | ✅ 完了 (自動再接続/32bitエンディアンE2E, README作成, テスト39件PASS) |
| **7. One.sln組込** | csproj参照追加手順・利用例 | 組込ガイド完成 | 次はここ |

---

## 7. 次アクション

- [ ] 依存ゼロ必須要件の確認（NModbus採用可否の確定）
- [ ] 対象機器情報（型式・レジスタ表・IP/UnitId・周期）の収集
- [ ] `One.sln` 命名規約の確認
- [ ] Phase 0 PoC 着手（NModbus Master↔Slave ループバック疎通）
