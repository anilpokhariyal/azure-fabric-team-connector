#!/usr/bin/env bash
# Deploy Function App + Fabric connector + Teams bot (Option A).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
SETTINGS="${ROOT}/local.settings.json"

if [[ ! -f "${SETTINGS}" ]]; then
  echo "Missing ${SETTINGS} — copy from local.settings.example.json" >&2
  exit 1
fi

eval "$(python3 - <<PY
import json
v = json.load(open("${SETTINGS}"))["Values"]
keys = [
    "FABRIC_WORKSPACE_ID", "FABRIC_DATA_AGENT_ID",
    "AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET",
]
for k in keys:
    val = v.get(k, "")
    safe = val.replace("'", "'\\''")
    print(f"export {k}='{safe}'")
PY
)"

export ENVIRONMENT="${ENVIRONMENT:-dev}"
export LOCATION="${LOCATION:-centralindia}"
export RESOURCE_GROUP="${RESOURCE_GROUP:-rg-fabric-connector-${ENVIRONMENT}}"
export SP_TENANT_ID="${AZURE_TENANT_ID}"
export SP_CLIENT_ID="${AZURE_CLIENT_ID}"
export SP_CLIENT_SECRET="${AZURE_CLIENT_SECRET}"

chmod +x "${SCRIPT_DIR}/deploy.sh" "${SCRIPT_DIR}/setup-teams-bot.sh" "${SCRIPT_DIR}/package-teams-app.sh"

echo "========== Step 1/3: Deploy Function App =========="
"${SCRIPT_DIR}/deploy.sh"

FUNCTION_APP="$(az functionapp list -g "${RESOURCE_GROUP}" --query "[0].name" -o tsv)"
FUNC_HOST="$(az functionapp show -g "${RESOURCE_GROUP}" -n "${FUNCTION_APP}" --query defaultHostName -o tsv)"

echo "========== Step 2/3: Register Azure Bot =========="
export FUNCTION_APP
"${SCRIPT_DIR}/setup-teams-bot.sh"

# Re-read bot app id from function settings (setup-teams-bot echoes it)
BOT_APP_ID="$(az functionapp config appsettings list -g "${RESOURCE_GROUP}" -n "${FUNCTION_APP}" \
  --query "[?name=='MICROSOFT_APP_ID'].value" -o tsv)"

echo "========== Step 3/3: Package Teams app =========="
export BOT_APP_ID FUNC_HOST
"${SCRIPT_DIR}/package-teams-app.sh"

echo ""
echo "========== Done =========="
echo "Function App: ${FUNCTION_APP}"
echo "Teams bot App ID: ${BOT_APP_ID}"
echo "Upload: ${ROOT}/teams/manifest/sales-data-agent.zip"
echo "Then in Teams, chat with Sales Data Agent: \"Show me total sales last month\""
