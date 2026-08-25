#!/usr/bin/env bash
# Select dbo.sales in data agent staging, republish, smoke-test MCP.
set -euo pipefail
WS="${FABRIC_WORKSPACE_ID:-7c3655e5-878e-4de6-ab4a-d90586dc3a05}"
AGENT="${FABRIC_DATA_AGENT_ID:-63b9c599-584e-4808-bcbc-e13487149fc8}"
WH="${FABRIC_WAREHOUSE_ID:-96fab2c5-19c8-4bb2-aea8-0a61e435226b}"
BASE="https://api.fabric.microsoft.com/v1/workspaces/${WS}/dataAgents/${AGENT}"
SALES_ID="U2NoZW1hcy9kYm8vVGFibGVzL3NhbGVz"
TOKEN="$(az account get-access-token --resource https://api.fabric.microsoft.com --query accessToken -o tsv)"

echo "==> Select sales table in staging"
curl -sf -X PATCH -H "Authorization: Bearer ${TOKEN}" -H "Content-Type: application/json" \
  "${BASE}/staging/datasources/${WH}/elements?id=${SALES_ID}" \
  -d '{"isSelected": true}'

echo
echo "==> Republish"
curl -sf -X POST -H "Authorization: Bearer ${TOKEN}" -H "Content-Type: application/json" \
  "${BASE}/staging/publish" -d '{"publishedDescription":"Publish with sales table selected"}'

echo
echo "==> MCP smoke test"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
source "${ROOT}/.venv/bin/activate"
python3 "${ROOT}/infra/scripts/smoke_mcp.py"
