# Superset → Apache HTTP 公開区間 実装計画・状態

作成日: 2026-07-14
対象: Apache HTTP Server をリバースプロキシとして Superset の前段に置き、ブラウザから公開する区間。
全体像 `… → PostgreSQL → Superset → HTTP 公開` の HTTP 部分。

---

## 1. 方針（確定）

| 項目 | 内容 |
|---|---|
| 公開 | **Apache HTTP Server**（`httpd:2.4` 公式イメージ）を**リバースプロキシ**として前段に配置 |
| 認証 | Apache は透過。**Superset のログインを素通し**（admin/admin） |
| 公開URL | `http://localhost:8080/`（ホスト80番が使用中のため 8080 にフォールバック） |
| WebSocket | `/ws/` を `mod_proxy_wstunnel` で先行プロキシ（Superset 一部機能用） |
| .NET / NiFi / Spark / Superset 本体 | **無変更**（httpd コンテナを足すだけ） |

---

## 2. アーキテクチャ

```
ブラウザ ─http://localhost:8080/─▶ Apache HTTP(fa-httpd:80) ──ProxyPass──▶ Superset(fa-superset:8088)
                                        │ ProxyPreserveHost On
                                        │ RequestHeader X-Forwarded-Proto: http
                                        └ /ws/ → ws://fa-superset:8088/ws/
```

---

## 3. 成果物

```
infra/
├─ docker-compose.yml       … httpd サービス追加（image: httpd:2.4, "8080:80", volume 不要）
└─ httpd/
   └─ httpd.conf            … 最小リバースプロキシ設定（proxy / proxy_http / proxy_wstunnel / headers）
```

- 既存サービス定義・volume（`fa-pgdata` / `fa-superset-home`）は無変更。httpd は volume 不要。

---

## 4. 状態

| 項目 | 状態 |
|---|---|
| Apache 起動 | ✅ `fa-httpd`（Apache/2.4.68）Up、`8080:80` で公開 |
| (a) ヘルス | ✅ `GET /health` → **200**（Apache 経由） |
| (b) ログインページ | ✅ `GET /login/` → **200**（HTML 15003 bytes） |
| (c) 代理確認 | ✅ httpd access log に `GET /health 200` / `GET /login/ 200` を記録 |
| (d) API ログイン | ✅ `POST /api/v1/security/login` 透過、access_token 取得（token_len=321） |
| (e) ダッシュボード一覧 | ✅ Apache 経由で id=1「FA テレメトリ」を取得 |
| 回帰（.NET） | ✅ **39件 PASS**（`Fa.Communication.sln`、無変更） |

---

## 5. 実装中の解決事項
- **ホスト80番が使用中**: `com.docker.backend.exe` が 0.0.0.0:80 を LISTEN していたため、compose のポートを
  **`"8080:80"` にフォールバック**（指示書§3-3）。公開URLは `http://localhost:8080/`。
- **ENABLE_PROXY_FIX は不要だった**: `ProxyPreserveHost On` ＋ `X-Forwarded-Proto: http` のみで、
  ログイン後のリダイレクトループ／クッキー不整合は発生せず。§5-B の追加設定は未適用。
- **文字化けは端末表示のみ**: 検証時の日本語ダッシュボード名の化けは cp932 表示由来で、データは正常（UTF-8 で「FA テレメトリ」確認）。

## 6. 今後詰める点
- 80番の解放（Docker backend 側の占有元確認）または本番向けに 80/443 + TLS 終端。
- 認証強化（Apache Basic 認証の重畳、または Superset 側のみに一本化）、公開範囲の制御。
- 次段: **AI 推論・カメラ**の題材定義（図の後半 `HTTP 公開 → AI/カメラ`）。

詳細手順: [infra/README.md](../infra/README.md)。
