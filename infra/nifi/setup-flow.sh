#!/usr/bin/env bash
# NiFi フロー (ConsumeMQTT ─┬─ PublishKafka / └─ PutFile) を REST API で構築するスクリプト。
# GUI 操作の代わりにこれを実行すれば、検証フローを再現できる。
#
# 前提:
#   - docker compose up -d 済みで NiFi(8443) / Kafka(fa-kafka:9092) 起動完了していること。
#   - 新規 NiFi（compose down/up 直後）で実行すること（既存フローがあると二重生成になる）。
# 使い方: bash infra/nifi/setup-flow.sh
set -euo pipefail

NIFI=${NIFI_URL:-https://localhost:8443}
USER=${NIFI_USER:-admin}
PASS=${NIFI_PASS:-faNiFiLocal2026!}
API="$NIFI/nifi-api"
BOOTSTRAP=${KAFKA_BOOTSTRAP:-fa-kafka:9092}
TOPIC=${KAFKA_TOPIC:-fa.telemetry}

echo "[1/8] トークン取得"
TOKEN=$(curl -sk -X POST "$API/access/token" \
  --data-urlencode "username=$USER" --data-urlencode "password=$PASS")
AUTH="Authorization: Bearer $TOKEN"

echo "[2/8] root プロセスグループ id 取得"
PG=$(curl -sk -H "$AUTH" "$API/flow/process-groups/root" \
  | python -c "import sys,json;print(json.load(sys.stdin)['processGroupFlow']['id'])")

prev() { curl -sk -H "$AUTH" "$API/processors/$1" | python -c "import sys,json;print(json.load(sys.stdin)['revision']['version'])"; }
crev() { curl -sk -H "$AUTH" "$API/controller-services/$1" | python -c "import sys,json;print(json.load(sys.stdin)['revision']['version'])"; }

echo "[3/8] Kafka コントローラサービス生成"
CS=$(curl -sk -X POST "$API/process-groups/$PG/controller-services" -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"revision":{"version":0},"component":{"type":"org.apache.nifi.kafka.service.Kafka3ConnectionService"}}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['component']['id'])")
curl -sk -X PUT "$API/controller-services/$CS" -H "$AUTH" -H "Content-Type: application/json" -d "{
  \"revision\":{\"version\":$(crev "$CS")},
  \"component\":{\"id\":\"$CS\",\"properties\":{\"bootstrap.servers\":\"$BOOTSTRAP\"}}}" >/dev/null
echo "     Kafka3ConnectionService=$CS  bootstrap=$BOOTSTRAP"

echo "[4/8] コントローラサービス有効化(ENABLE)"
curl -sk -X PUT "$API/controller-services/$CS/run-status" -H "$AUTH" -H "Content-Type: application/json" \
  -d "{\"revision\":{\"version\":$(crev "$CS")},\"state\":\"ENABLED\"}" >/dev/null
for i in $(seq 1 20); do
  ST=$(curl -sk -H "$AUTH" "$API/controller-services/$CS" | python -c "import sys,json;print(json.load(sys.stdin)['component']['state'])")
  [ "$ST" = "ENABLED" ] && break; sleep 1
done
echo "     state=$ST"

echo "[5/8] ConsumeMQTT / PublishKafka / PutFile 生成"
CM=$(curl -sk -X POST "$API/process-groups/$PG/processors" -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"revision":{"version":0},"component":{"type":"org.apache.nifi.processors.mqtt.ConsumeMQTT","position":{"x":100,"y":100}}}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['component']['id'])")
PK=$(curl -sk -X POST "$API/process-groups/$PG/processors" -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"revision":{"version":0},"component":{"type":"org.apache.nifi.kafka.processors.PublishKafka","position":{"x":400,"y":400}}}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['component']['id'])")
PF=$(curl -sk -X POST "$API/process-groups/$PG/processors" -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"revision":{"version":0},"component":{"type":"org.apache.nifi.processors.standard.PutFile","position":{"x":100,"y":400}}}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['component']['id'])")
echo "     ConsumeMQTT=$CM  PublishKafka=$PK  PutFile=$PF"

echo "[6/8] プロパティ設定"
curl -sk -X PUT "$API/processors/$CM" -H "$AUTH" -H "Content-Type: application/json" -d "{
  \"revision\":{\"version\":$(prev "$CM")},
  \"component\":{\"id\":\"$CM\",\"config\":{
    \"properties\":{\"Broker URI\":\"tcp://fa-mosquitto:1883\",\"Client ID\":\"nifi-consumer\",
      \"Topic Filter\":\"fa/telemetry/#\",\"Quality of Service(QoS)\":\"1\",\"Max Queue Size\":\"1000\"},
    \"autoTerminatedRelationships\":[\"parse.failure\"]}}}" >/dev/null
curl -sk -X PUT "$API/processors/$PK" -H "$AUTH" -H "Content-Type: application/json" -d "{
  \"revision\":{\"version\":$(prev "$PK")},
  \"component\":{\"id\":\"$PK\",\"config\":{
    \"properties\":{\"Kafka Connection Service\":\"$CS\",\"Topic Name\":\"$TOPIC\",\"Kafka Key\":\"\${mqtt.topic}\"},
    \"autoTerminatedRelationships\":[\"success\",\"failure\"]}}}" >/dev/null
curl -sk -X PUT "$API/processors/$PF" -H "$AUTH" -H "Content-Type: application/json" -d "{
  \"revision\":{\"version\":$(prev "$PF")},
  \"component\":{\"id\":\"$PF\",\"config\":{
    \"properties\":{\"Directory\":\"/opt/nifi/out\",\"Conflict Resolution Strategy\":\"replace\"},
    \"autoTerminatedRelationships\":[\"success\",\"failure\"]}}}" >/dev/null

echo "[7/8] 接続 ConsumeMQTT(Message) -> PublishKafka / -> PutFile（ファンアウト）"
for DEST in "$PK" "$PF"; do
  curl -sk -X POST "$API/process-groups/$PG/connections" -H "$AUTH" -H "Content-Type: application/json" -d "{
    \"revision\":{\"version\":0},
    \"component\":{\"source\":{\"id\":\"$CM\",\"groupId\":\"$PG\",\"type\":\"PROCESSOR\"},
      \"destination\":{\"id\":\"$DEST\",\"groupId\":\"$PG\",\"type\":\"PROCESSOR\"},
      \"selectedRelationships\":[\"Message\"]}}" >/dev/null
done

echo "[8/8] 全プロセッサ起動"
for P in "$CM" "$PK" "$PF"; do
  curl -sk -X PUT "$API/processors/$P/run-status" -H "$AUTH" -H "Content-Type: application/json" \
    -d "{\"revision\":{\"version\":$(prev "$P")},\"state\":\"RUNNING\"}" >/dev/null
done
echo "完了。ブリッジを --demo で起動し、Kafka topic '$TOPIC' と infra/nifi/out に出れば疎通OK。"
