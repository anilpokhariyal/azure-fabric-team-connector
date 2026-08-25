#!/usr/bin/env bash
# Bootstrap Fabric Data Agent + SPN + local.settings.json (terminal-first).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WS_ID="${FABRIC_WORKSPACE_ID:-7c3655e5-878e-4de6-ab4a-d90586dc3a05}"
WH_ID="${FABRIC_WAREHOUSE_ID:-96fab2c5-19c8-4bb2-aea8-0a61e435226b}"
CAP_ID="${FABRIC_CAPACITY_ID:-a39a80e2-06ae-4330-b00c-00286500ceb0}"
AGENT_NAME="${FABRIC_DATA_AGENT_NAME:-sales-data-agent}"
APP_NAME="${FABRIC_APP_NAME:-fabric-chat-spn}"
TENANT_ID="$(az account show --query tenantId -o tsv)"

echo "==> Logged in as: $(az account show --query user.name -o tsv)"

fabric_token() {
  az account get-access-token --resource https://api.fabric.microsoft.com --query accessToken -o tsv
}

echo "==> 1) Enable Copilot on F2 capacity (tenant cross-geo must already be ON)"
TOKEN="$(fabric_token)"
for SETTING in EnableAOAI; do
  curl -sf -X POST \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "Content-Type: application/json" \
    "https://api.fabric.microsoft.com/v1/admin/capacities/${CAP_ID}/delegatedtenantsettingoverrides/${SETTING}/update" \
    -d '{"enabled": true}' >/dev/null && echo "   capacity override: ${SETTING}=on"
done

echo "==> 2) Create / configure / publish Data Agent (Python SDK)"
cd "${ROOT}"
source .venv/bin/activate
pip install -q fabric-data-agent-sdk 2>/dev/null || true
export FABRIC_WORKSPACE_ID="${WS_ID}" FABRIC_WAREHOUSE_ID="${WH_ID}" FABRIC_DATA_AGENT_NAME="${AGENT_NAME}"
python3 infra/scripts/setup_fabric_lab.py

echo "==> 3) Create Entra app + secret (if not exists)"
APP_ID="$(az ad app list --display-name "${APP_NAME}" --query "[0].appId" -o tsv || true)"
if [[ -z "${APP_ID}" ]]; then
  APP_ID="$(az ad app create --display-name "${APP_NAME}" --query appId -o tsv)"
fi
az ad sp create --id "${APP_ID}" >/dev/null 2>&1 || true
if [[ -z "${AZURE_CLIENT_SECRET:-}" ]]; then
  AZURE_CLIENT_SECRET="$(az ad app credential reset --id "${APP_ID}" --append --display-name fabric-chat --years 1 --query password -o tsv)"
fi
SP_OBJECT_ID="$(az ad sp show --id "${APP_ID}" --query id -o tsv)"

echo "==> 4) Add SPN to workspace"
PBI_TOKEN="$(az account get-access-token --resource https://analysis.windows.net/powerbi/api --query accessToken -o tsv)"
curl -sf -X POST \
  -H "Authorization: Bearer ${PBI_TOKEN}" \
  -H "Content-Type: application/json" \
  "https://api.powerbi.com/v1.0/myorg/groups/${WS_ID}/users" \
  -d "{\"identifier\":\"${SP_OBJECT_ID}\",\"groupUserAccessRight\":\"Member\",\"principalType\":\"App\"}" \
  >/dev/null 2>&1 || echo "   (workspace member may already exist)"

AGENT_ID="$(python3 - <<PY
import json
from pathlib import Path
p=Path("${ROOT}/local.settings.json")
print(json.loads(p.read_text())["Values"]["FABRIC_DATA_AGENT_ID"])
PY
)"

python3 - <<PY
import json
from pathlib import Path
p = Path("${ROOT}/local.settings.json")
data = json.loads(p.read_text())
data["Values"].update({
  "FABRIC_WORKSPACE_ID": "${WS_ID}",
  "FABRIC_DATA_AGENT_ID": "${AGENT_ID}",
  "AZURE_TENANT_ID": "${TENANT_ID}",
  "AZURE_CLIENT_ID": "${APP_ID}",
  "AZURE_CLIENT_SECRET": "${AZURE_CLIENT_SECRET}",
})
p.write_text(json.dumps(data, indent=2) + "\n")
print("Updated local.settings.json")
PY

echo
echo "=== Done ==="
echo "Workspace:  ${WS_ID}"
echo "Data agent: ${AGENT_ID}"
echo "App ID:     ${APP_ID}"
echo "Run: func start"
