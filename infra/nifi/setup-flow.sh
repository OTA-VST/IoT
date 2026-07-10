#!/usr/bin/env bash
# NiFi フロー (ConsumeMQTT -> PutFile) を REST API で構築するスクリプト。
# GUI 操作の代わりにこれを実行すれば、検証フローを再現できる。
#
# 前提: docker compose up -d 済みで NiFi(8443) 起動完了していること。
# 使い方: bash infra/nifi/setup-flow.sh
set -euo pipefail

NIFI=${NIFI_URL:-https://localhost:8443}
USER=${NIFI_USER:-admin}
PASS=${NIFI_PASS:-faNiFiLocal2026!}
API="$NIFI/nifi-api"

echo "[1/6] トークン取得"
TOKEN=$(curl -sk -X POST "$API/access/token" \
  --data-urlencode "username=$USER" --data-urlencode "password=$PASS")
AUTH="Authorization: Bearer $TOKEN"

echo "[2/6] root プロセスグループ id 取得"
PG=$(curl -sk -H "$AUTH" "$API/flow/process-groups/root" \
  | python -c "import sys,json;print(json.load(sys.stdin)['processGroupFlow']['id'])")

echo "[3/6] ConsumeMQTT / PutFile 生成"
CM=$(curl -sk -X POST "$API/process-groups/$PG/processors" -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"revision":{"version":0},"component":{"type":"org.apache.nifi.processors.mqtt.ConsumeMQTT","position":{"x":100,"y":100}}}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['component']['id'])")
PF=$(curl -sk -X POST "$API/process-groups/$PG/processors" -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"revision":{"version":0},"component":{"type":"org.apache.nifi.processors.standard.PutFile","position":{"x":100,"y":400}}}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['component']['id'])")
echo "     ConsumeMQTT=$CM  PutFile=$PF"

rev() { curl -sk -H "$AUTH" "$API/processors/$1" | python -c "import sys,json;print(json.load(sys.stdin)['revision']['version'])"; }

echo "[4/6] プロパティ設定"
curl -sk -X PUT "$API/processors/$CM" -H "$AUTH" -H "Content-Type: application/json" -d "{
  \"revision\":{\"version\":$(rev "$CM")},
  \"component\":{\"id\":\"$CM\",\"config\":{
    \"properties\":{\"Broker URI\":\"tcp://fa-mosquitto:1883\",\"Client ID\":\"nifi-consumer\",
      \"Topic Filter\":\"fa/telemetry/#\",\"Quality of Service(QoS)\":\"1\",\"Max Queue Size\":\"1000\"},
    \"autoTerminatedRelationships\":[\"parse.failure\"]}}}" >/dev/null
curl -sk -X PUT "$API/processors/$PF" -H "$AUTH" -H "Content-Type: application/json" -d "{
  \"revision\":{\"version\":$(rev "$PF")},
  \"component\":{\"id\":\"$PF\",\"config\":{
    \"properties\":{\"Directory\":\"/opt/nifi/out\",\"Conflict Resolution Strategy\":\"replace\"},
    \"autoTerminatedRelationships\":[\"success\",\"failure\"]}}}" >/dev/null

echo "[5/6] 接続 ConsumeMQTT(Message) -> PutFile"
curl -sk -X POST "$API/process-groups/$PG/connections" -H "$AUTH" -H "Content-Type: application/json" -d "{
  \"revision\":{\"version\":0},
  \"component\":{\"source\":{\"id\":\"$CM\",\"groupId\":\"$PG\",\"type\":\"PROCESSOR\"},
    \"destination\":{\"id\":\"$PF\",\"groupId\":\"$PG\",\"type\":\"PROCESSOR\"},
    \"selectedRelationships\":[\"Message\"]}}" >/dev/null

echo "[6/6] 両プロセッサ起動"
for P in "$CM" "$PF"; do
  curl -sk -X PUT "$API/processors/$P/run-status" -H "$AUTH" -H "Content-Type: application/json" \
    -d "{\"revision\":{\"version\":$(rev "$P")},\"state\":\"RUNNING\"}" >/dev/null
done
echo "完了。ブリッジを --demo で起動し infra/nifi/out に JSON が出れば疎通OK。"
