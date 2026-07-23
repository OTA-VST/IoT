#!/usr/bin/env bash
# ============================================================
# Generate TypeScript types from the FastAPI OpenAPI schema.
#
# Usage:
#   ./scripts/gen-api-types.sh                  # uses running api-server
#   API_BASE=http://localhost:8080 ./scripts/gen-api-types.sh
#   ./scripts/gen-api-types.sh --from-file       # use cached openapi.json
#
# Requirements:
#   npm install -g openapi-typescript  (or: npx openapi-typescript)
# ============================================================

set -euo pipefail

API_BASE="${API_BASE:-http://localhost:8080}"
OUT_FILE="$(dirname "$0")/../src/generated/schema.ts"
CACHE_FILE="$(dirname "$0")/../src/generated/openapi.json"

FROM_FILE=false
if [[ "${1:-}" == "--from-file" ]]; then
  FROM_FILE=true
fi

echo "▶ Generating TypeScript types..."

if [[ "$FROM_FILE" == "false" ]]; then
  echo "  Fetching OpenAPI schema from ${API_BASE}/openapi.json"
  curl -sf "${API_BASE}/openapi.json" -o "${CACHE_FILE}"
fi

if [[ ! -f "${CACHE_FILE}" ]]; then
  echo "❌  ${CACHE_FILE} not found. Start api-server or run without --from-file"
  exit 1
fi

npx --yes openapi-typescript "${CACHE_FILE}" -o "${OUT_FILE}"

echo "✅  Types written to ${OUT_FILE}"
echo ""
echo "   Import with:"
echo "     import type { components } from '../generated/schema'"
echo "     type InspectionResult = components['schemas']['InspectionOut']"
