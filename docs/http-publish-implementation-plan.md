# 【夜間実行用・実装指示書】H1: Apache HTTP 公開区間

> この文書は**単独で完結する作業指示書**です。会話履歴のない新しいセッションでも、これだけ読めば実装できます。
> 対象リポジトリ: `C:\Git\IoT`（Windows 11 / PowerShell + Git Bash / .NET SDK / Docker Desktop）。

## 0. 実行時の絶対ルール（厳守）

- **コミット・プッシュは絶対にしない**（ユーザ指示）。変更は作業ツリーに残すだけ。夜間で承認者不在のため、判断は下記の既定に従い**質問で止まらず**進める。
- **既存の .NET / NiFi / Spark / Superset 本体ロジック・データは変更・削除しない**。`docker compose down -v` や volume 削除もしない（データが飛ぶ）。今回の追加は「Apache httpd コンテナを前段に足す」だけ。
- 破壊的操作（コンテナ/volume 削除、`git reset` 等）は行わない。追加とファイル作成のみ。
- 完了条件（§6）を満たしたら**終了する**。無関係な作業や次フェーズ（AI/カメラ）には着手しない。

## 1. ゴール

Apache HTTP Server を**リバースプロキシ**として Superset の前段に置き、
`http://localhost/` でブラウザから Superset（既存ダッシュボード「FA テレメトリ」）を公開する。
認証は Superset のログインを素通し（Apache は透過。admin/admin）。

```
ブラウザ ─http://localhost/─▶ Apache HTTP(fa-httpd:80) ──ProxyPass──▶ Superset(fa-superset:8088)
```

## 2. いまのリポジトリ状態（前提）

すでに `Modbus → MQTT → NiFi → Kafka → Spark → PostgreSQL → Superset` まで実装・E2E 検証済み。
`infra/docker-compose.yml` に以下のサービスが定義されている（コンテナ名／ポート）:

| サービス | container_name | ポート | 備考 |
|---|---|---|---|
| mosquitto | fa-mosquitto | 1883 | MQTT ブローカ |
| nifi | fa-nifi | 8443 | 取込（admin/faNiFiLocal2026!） |
| kafka | fa-kafka | 9094(host) | topic `fa.telemetry` |
| postgres | fa-postgres | 5432 | DB `fa` / user `fa` / pass `faLocal2026!`、表 `telemetry`,`telemetry_agg` |
| spark | fa-spark | - | Structured Streaming |
| superset | fa-superset | 8088 | **build**（`infra/superset/Dockerfile`）、admin/admin、ダッシュボード「FA テレメトリ」既存 |

- 全コンテナは同一 compose ネットワーク（`infra_default`）にいて、**コンテナ名で名前解決できる**（例 `fa-superset:8088`）。
- .NET 側（`Fa.Communication.*`）は無変更で、`dotnet test Fa.Communication.sln` が **39件 PASS**。これは最後まで維持する。

## 3. 環境ハマりどころ（必読・既知の対処）

1. **Docker Desktop が停止していることがある**。まず daemon 起動を確認し、落ちていれば起動して待つ:
   ```bash
   docker info >/dev/null 2>&1 || powershell -Command "Start-Process \"$env:ProgramFiles\\Docker\\Docker\\Docker Desktop.exe\""
   # その後、docker info が通るまで 10秒間隔でポーリング（最大5分）
   ```
2. **Git Bash のパス変換**: `docker exec fa-xxx /opt/...` のようにコンテナ内絶対パスを渡すと
   `C:/Program Files/Git/...` に化けて失敗する。**必ず先頭に `MSYS_NO_PATHCONV=1`** を付ける。
3. **ホスト80番が使用中の可能性**（IIS 等）。`docker compose up -d httpd` が
   `bind: address already in use` で失敗したら、compose のポートを **`"8080:80"` にフォールバック**し、
   以後の検証 URL を `http://localhost:8080/` に読み替える（本書 §6 も同様）。
4. Superset は http・80番・`ProxyPreserveHost On` なら通常そのまま動く。ログイン後にリダイレクトループや
   クッキー不整合が出たときだけ §5-B の `ENABLE_PROXY_FIX` を適用する。
5. 検証用トークン取得等で `python`/`curl` を使う（ホストに両方あり）。JSON 整形は `python -c` を使う。

## 4. 作成するファイル

### 4-1. `infra/httpd/httpd.conf`（新規）

以下を**そのまま**作成する（httpd:2.4 公式イメージ用の最小リバースプロキシ設定）:

```apache
ServerRoot "/usr/local/apache2"
Listen 80

LoadModule mpm_event_module modules/mod_mpm_event.so
LoadModule authz_core_module modules/mod_authz_core.so
LoadModule unixd_module modules/mod_unixd.so
LoadModule log_config_module modules/mod_log_config.so
LoadModule mime_module modules/mod_mime.so
LoadModule headers_module modules/mod_headers.so
LoadModule proxy_module modules/mod_proxy.so
LoadModule proxy_http_module modules/mod_proxy_http.so
LoadModule proxy_wstunnel_module modules/mod_proxy_wstunnel.so

User daemon
Group daemon

ServerName localhost
ServerAdmin admin@fa.local

ErrorLog /proc/self/fd/2
LogLevel warn
<IfModule log_config_module>
    LogFormat "%h %l %u %t \"%r\" %>s %b" common
    CustomLog /proc/self/fd/1 common
</IfModule>

<Directory />
    AllowOverride none
    Require all denied
</Directory>

# --- Reverse proxy to Superset ---
ProxyRequests Off
ProxyPreserveHost On
RequestHeader set X-Forwarded-Proto "http"

# WebSocket 経路（Superset の一部機能用。無害なので先に置く）
ProxyPass        /ws/ ws://fa-superset:8088/ws/
ProxyPassReverse /ws/ ws://fa-superset:8088/ws/

ProxyPass        / http://fa-superset:8088/
ProxyPassReverse / http://fa-superset:8088/
```

### 4-2. `infra/docker-compose.yml` に httpd サービス追記

`services:` 配下に以下を追加（末尾の `volumes:` セクションはそのまま。httpd は volume 不要）:

```yaml
  httpd:
    image: httpd:2.4
    container_name: fa-httpd
    depends_on:
      - superset
    ports:
      - "80:80"      # 80番が使用中なら "8080:80" に変更（§3-3）
    volumes:
      - ./httpd/httpd.conf:/usr/local/apache2/conf/httpd.conf:ro
    restart: unless-stopped
```

- 既存サービス定義・volume（`fa-pgdata` / `fa-superset-home`）は**触らない**。

## 5. 実装手順

1. Docker daemon 起動確認（§3-1）。必要なら Docker Desktop 起動→待機。
2. `infra/httpd/httpd.conf` を §4-1 の内容で作成。
3. `infra/docker-compose.yml` に §4-2 の httpd サービスを追記。
4. `cd infra && docker compose config` で YAML 妥当性確認 → `docker compose up -d`（既存6＋httpd 起動）。
   - `fa-superset` が停止していたら一緒に起動される。Superset は起動に1〜2分かかることがある。
   - httpd がポート bind で失敗したら §3-3 に従い `"8080:80"` へ変更して再実行。
5. §6 の検証を実施。

### 5-B.（条件付き）ENABLE_PROXY_FIX — §6 でログインが不安定なときだけ

Superset のログイン後リダイレクトが localhost 以外に飛ぶ／ループする場合のみ:
1. `infra/superset/superset_config_docker.py` を新規作成:
   ```python
   import os
   ENABLE_PROXY_FIX = True
   SECRET_KEY = os.environ.get("SUPERSET_SECRET_KEY")
   ```
2. compose の superset サービスの `volumes:` に追記:
   ```yaml
   - ./superset/superset_config_docker.py:/app/pythonpath/superset_config_docker.py:ro
   ```
   （apache/superset の既定 config は pythonpath 上の `superset_config_docker` を import する。
   もし読み込まれない場合は `/app/pythonpath/superset_config.py` へのマウントを試す。ただし
   その場合は既定設定を壊さないよう `from superset.config import *` を先頭に入れること。）
3. `docker compose up -d superset` で再作成し、再度 §6 を確認。

## 6. 検証（完了条件 = 下記が全て真）

`BASE=http://localhost`（80番が埋まって8080にした場合は `http://localhost:8080`）。

```bash
# (a) Apache 経由で Superset のヘルスが 200
curl -s -o /dev/null -w "health=%{http_code}\n" $BASE/health          # => health=200

# (b) ログインページが 200 で HTML が返る
curl -s -o /dev/null -w "login=%{http_code}\n" $BASE/login/           # => login=200

# (c) Apache が実際に代理していることをログで確認
docker logs fa-httpd 2>&1 | tail -n 5                                  # GET /health, /login/ 等が見える

# (d) Apache 経由で Superset API ログインが通る（プロキシ透過の確認）
TOKEN=$(curl -s -c /tmp/h.txt -X POST "$BASE/api/v1/security/login" -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin","provider":"db","refresh":true}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
echo "token_len=${#TOKEN}"                                            # => 100超

# (e) Apache 経由でダッシュボード一覧が取れる（「FA テレメトリ」が存在）
curl -s -b /tmp/h.txt "$BASE/api/v1/dashboard/" -H "Authorization: Bearer $TOKEN" \
  | python -c "import sys,json;[print(r['id'],r['dashboard_title']) for r in json.load(sys.stdin)['result']]"
```

- (任意) ブラウザ相当の目視: in-app ブラウザがあれば `$BASE/` を開き admin/admin ログイン →
  Dashboards →「FA テレメトリ」表示。※6コンテナ稼働で描画が重くスクショがタイムアウトしがちなので、
  スクショ不可でも上記 (a)〜(e) が通れば**完了とみなす**。

- **回帰（必ず実施）**: `cd C:\Git\IoT && dotnet test Fa.Communication.sln --nologo` が **39件 PASS**（.NET 無変更）。

## 7. 仕上げ（ドキュメント作成 — 検証成功後に実施）

1. `docs/http-publish-plan.md`（新規）を作成。既存の `docs/superset-plan.md` と同じ体裁で、
   §1方針 / §2アーキ図 / §3成果物(`infra/httpd/httpd.conf`, compose httpd) / §4状態(✅完了、検証結果の実値) /
   §5実装中の解決事項(80番フォールバック有無、ENABLE_PROXY_FIX 要否) / §6今後(残: AI推論・カメラ) を記載。
2. `infra/README.md`: 冒頭の構成図に `→ Apache HTTP(80) → ブラウザ` を追記し、
   「httpd 起動」「`http://localhost/` での公開確認」節を追加。
3. `README.md`（リポジトリ直下）: 「AI データ基盤への拡張」セクションの構成図とクイックスタートに
   Apache HTTP 公開（`http://localhost/`）を追記。これで図の前半 `Modbus → … → HTTP 公開` が一通り完成。

## 8. 完了報告（セッション最後に出力）

以下を簡潔にまとめて出力し、終了する（コミットはしない）:
- 追加/変更ファイル一覧（`git status --short`）
- 検証結果（§6 (a)〜(e) の実値、回帰 39/39）
- 80番を使ったか 8080 にフォールバックしたか、ENABLE_PROXY_FIX を入れたか
- 現在の稼働コンテナ（`docker compose ps`）
- 未コミットである旨

---
（この指示書自体はコミット対象にしなくてよい。作業の入力用メモ。）
