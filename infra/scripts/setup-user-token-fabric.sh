#!/usr/bin/env bash
# Configure Bot OAuth + Function settings for Teams user → Fabric Data Agent → Eventhouse.
set -euo pipefail

RESOURCE_GROUP="${RESOURCE_GROUP:?Set RESOURCE_GROUP}"
FUNCTION_APP="${FUNCTION_APP:?Set FUNCTION_APP}"
BOT_NAME="${BOT_NAME:-sales-fabric-agent}"
CONNECTION_NAME="${BOT_OAUTH_CONNECTION_NAME:-FabricUserAuth}"
FABRIC_SCOPE="${FABRIC_DELEGATED_SCOPE:-https://api.fabric.microsoft.com/.default}"
WS="${FABRIC_WORKSPACE_ID:-7c3655e5-878e-4de6-ab4a-d90586dc3a05}"
AGENT="${FABRIC_DATA_AGENT_ID:-613a6f43-c23c-43a3-a02a-b0cd0bc0afb6}"

TENANT_ID="$(az account show --query tenantId -o tsv)"
BOT_APP_ID="$(az functionapp config appsettings list -g "${RESOURCE_GROUP}" -n "${FUNCTION_APP}" \
  --query "[?name=='MICROSOFT_APP_ID'].value" -o tsv)"
BOT_SECRET="$(az functionapp config appsettings list -g "${RESOURCE_GROUP}" -n "${FUNCTION_APP}" \
  --query "[?name=='MICROSOFT_APP_PASSWORD'].value" -o tsv)"

if [[ -z "${BOT_APP_ID}" ]]; then
  echo "MICROSOFT_APP_ID missing on Function App" >&2
  exit 1
fi
if [[ -z "${BOT_SECRET}" ]]; then
  echo "MICROSOFT_APP_PASSWORD missing on Function App (required for Bot OAuth)" >&2
  exit 1
fi

echo "==> Bot App ID: ${BOT_APP_ID}"
echo "==> Fabric delegated scope: ${FABRIC_SCOPE}"

echo "==> Ensuring Application ID URI for Teams SSO"
az ad app update --id "${BOT_APP_ID}" --identifier-uris "api://botid-${BOT_APP_ID}" 2>/dev/null || true

# OAuth returns Eventhouse/Kusto cluster token directly (Teams queries KQL, not Fabric MCP).
OAUTH_SCOPE="${EVENTHOUSE_QUERY_URI:-https://trd-vn2fy8nz6cwhz9enh3.z9.kusto.fabric.microsoft.com}/.default"
echo "==> Recreating Bot OAuth connection ${CONNECTION_NAME} (scope=${OAUTH_SCOPE})"
az bot authsetting delete -g "${RESOURCE_GROUP}" -n "${BOT_NAME}" -c "${CONNECTION_NAME}" &>/dev/null || true
az bot authsetting create \
  -g "${RESOURCE_GROUP}" -n "${BOT_NAME}" -c "${CONNECTION_NAME}" \
  --client-id "${BOT_APP_ID}" \
  --client-secret "${BOT_SECRET}" \
  --provider-scope-string "${OAUTH_SCOPE}" \
  --service "Aadv2" \
  --parameters "tenantId=${TENANT_ID}" \
  --output none
# ponytail: interactive OAuth for Kusto audience; MCP path stays for /api/chat + az CLI tokens.

echo "==> Function app settings (user-token Fabric path)"
az functionapp config appsettings set -g "${RESOURCE_GROUP}" -n "${FUNCTION_APP}" --settings \
  "FABRIC_WORKSPACE_ID=${WS}" \
  "FABRIC_DATA_AGENT_ID=${AGENT}" \
  "FABRIC_DELEGATED_SCOPE=${FABRIC_SCOPE}" \
  "BOT_OAUTH_CONNECTION_NAME=${CONNECTION_NAME}" \
  "TEAMS_USER_TOKEN_OBO=true" \
  -o none

# Drop obsolete multi-backend settings if present
az functionapp config appsettings delete -g "${RESOURCE_GROUP}" -n "${FUNCTION_APP}" \
  --setting-names \
    CHAT_BACKEND TEAMS_CHAT_BACKEND \
    SRE_AGENT_ENDPOINT SRE_TOKEN_SCOPE SRE_ADX_CLUSTER_URI SRE_ADX_DATABASE SRE_ADX_TABLE SRE_SUBAGENT_NAME \
    ADX_DELEGATED_SCOPE EVENTHOUSE_QUERY_URI EVENTHOUSE_DATABASE \
  -o none 2>/dev/null || true

echo ""
echo "==> Done. Next steps:"
echo "    1. Entra admin-consent Fabric API delegated permission on app ${BOT_APP_ID}"
echo "       (Power BI / Fabric Item.Read.All or equivalent for Data Agent + Eventhouse)."
echo "    2. Ensure Teams users have workspace access + Reader on SalesEventhouse KQL DB."
echo "    3. Teams manifest webApplicationInfo:"
echo "         \"id\": \"${BOT_APP_ID}\""
echo "         \"resource\": \"api://botid-${BOT_APP_ID}\""
echo "    4. Redeploy Function code and sideload Teams package."
echo "    5. In Teams: Sign in when prompted, then ask sales questions."
