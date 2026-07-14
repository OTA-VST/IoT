# PostgreSQL → Superset 可視化区間 実装計画・状態

作成日: 2026-07-14
対象: PostgreSQL(`telemetry` / `telemetry_agg`) を Apache Superset で可視化する区間。
全体像 `… → PostgreSQL → Superset → HTTP` の Superset 部分。

---

## 1. 方針（確定）

| 項目 | 内容 |
|---|---|
| BI | **Apache Superset**（`apache/superset:4.1.1` を拡張） |
| メタデータ | **SQLite を Docker volume `fa-superset-home` に永続化**（追加コンテナ不要） |
| 自動化 | **DB接続＋データセット＋サンプルチャート＋ダッシュボード**を REST API で冪等構築 |
| .NET / NiFi / Spark | **無変更** |

---

## 2. アーキテクチャ

```
PostgreSQL(fa) ─(postgresql+psycopg2)─▶ Superset(8088)
   DB接続「fa」 → dataset(telemetry, telemetry_agg)
                 → chart「Temperature 1分平均(時系列)」/「タグ別 平均値」
                 → dashboard「FA テレメトリ」
```

---

## 3. 成果物

```
infra/
├─ docker-compose.yml       … superset サービス（build）＋ volume fa-superset-home 追加
└─ superset/
   ├─ Dockerfile            … apache/superset:4.1.1 + psycopg2-binary（公式イメージは DB ドライバ非同梱）
   ├─ setup.sh              … db upgrade / create-admin / init → provision.py（再現スクリプト）
   └─ provision.py          … REST API で DB接続/データセット/チャート/ダッシュボードを冪等構築（stdlib のみ）
```

---

## 4. 状態

| 項目 | 状態 |
|---|---|
| Superset 起動・初期化 | ✅ admin/admin、`/health` 200 |
| PostgreSQL ドライバ | ✅ psycopg2-binary を拡張イメージで導入（公式は非同梱だった） |
| DB接続・データセット | ✅ `fa`、`telemetry`/`telemetry_agg` 登録 |
| チャート・ダッシュボード | ✅ 時系列/棒の2枚＋「FA テレメトリ」ダッシュボード作成 |
| ライブ可視化 | ✅ `/chart/data` が実データ返却（Temperature 時系列4窓・平均27.44/40件）、UI ダッシュボード表示 |
| 回帰（.NET） | ✅ 39件 PASS（無変更） |

---

## 5. 実装中の解決事項
- **psycopg2 非同梱**: `apache/superset:4.1.1` は PostgreSQL ドライバを含まず DB接続が「Connection failed」。
  `superset/Dockerfile` で `psycopg2-binary` を追加（compose を `build` に変更）。
- **チャート params/query_context**: viz_type 別スキーマをAPIで「作って検証」し確定
  （`echarts_timeseries_line`＝BASE_AXIS 列＋pivot post_processing）。
- **ブラウザのスクショ不安定**: 6コンテナ同時稼働で重く、可視化検証は `/chart/data` API を主、UI 表示を従とした。

## 6. 今後詰める点
- ダッシュボードのレイアウト/自動更新間隔、集計テーブル（telemetry_agg）ベースのチャート追加。
- 認証・埋め込み（Guest Token）や公開範囲。
- 次段: **Superset → Apache HTTP 公開**（リバースプロキシ/埋め込み）／AI 推論の題材定義。

詳細手順: [infra/README.md](../infra/README.md)。
