#!/usr/bin/env bash
# Superset を初期化し、iot_inspection PostgreSQL への接続・データセット・チャート・
# ダッシュボードを REST API で構築する。
#
# 前提: docker compose up -d 済みで iot-superset(8088) / iot-postgres が起動していること。
# 使い方: bash infra/superset/setup.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[1/4] superset db upgrade"
docker exec iot-superset superset db upgrade

echo "[2/4] admin user create (admin/admin)"
docker exec iot-superset superset fab create-admin \
  --username admin --firstname admin --lastname user \
  --email admin@iot.local --password admin || true

echo "[3/4] superset init"
docker exec iot-superset superset init

echo "[4/4] DB connection / datasets / charts / dashboard"
python "$HERE/provision.py"

echo "Done. http://localhost:8088 (admin/admin) -> Dashboards -> 'IoT Inspection'"
