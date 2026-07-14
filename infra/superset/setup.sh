#!/usr/bin/env bash
# Superset を初期化し、fa PostgreSQL への接続・データセット・サンプルチャート・
# ダッシュボードを REST API で構築する（再現スクリプト）。
#
# 前提: docker compose up -d 済みで fa-superset(8088) / fa-postgres が起動していること。
# 使い方: bash infra/superset/setup.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[1/4] superset db upgrade"
docker exec fa-superset superset db upgrade

echo "[2/4] 管理者ユーザ作成 (admin/admin)"
docker exec fa-superset superset fab create-admin \
  --username admin --firstname admin --lastname user \
  --email admin@fa.local --password admin || true

echo "[3/4] superset init（ロール/権限）"
docker exec fa-superset superset init

echo "[4/4] DB接続 / データセット / チャート / ダッシュボード 構築"
python "$HERE/provision.py"

echo "完了。http://localhost:8088 （admin/admin）→ Dashboards → 'FA テレメトリ'。"
