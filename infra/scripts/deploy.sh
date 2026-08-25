#!/usr/bin/env bash
# Deploy Azure resources (Bicep) then publish the Function App.
set -euo pipefail

ENVIRONMENT="${ENVIRONMENT:-dev}"
LOCATION="${LOCATION:-eastus}"
RESOURCE_GROUP="${RESOURCE_GROUP:-rg-fabric-connector-${ENVIRONMENT}}"
FABRIC_WORKSPACE_ID="${FABRIC_WORKSPACE_ID:?Set FABRIC_WORKSPACE_ID}"
FABRIC_DATA_AGENT_ID="${FABRIC_DATA_AGENT_ID:?Set FABRIC_DATA_AGENT_ID}"
SP_TENANT_ID="${SP_TENANT_ID:-}"
SP_CLIENT_ID="${SP_CLIENT_ID:-}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

echo "==> Ensuring resource group ${RESOURCE_GROUP} in ${LOCATION}"
az group create --name "${RESOURCE_GROUP}" --location "${LOCATION}" --output none

echo "==> Deploying Bicep"
DEPLOY_OUTPUT=$(az deployment group create \
  --resource-group "${RESOURCE_GROUP}" \
  --template-file "${ROOT}/infra/main.bicep" \
  --parameters \
    environmentName="${ENVIRONMENT}" \
    fabricWorkspaceId="${FABRIC_WORKSPACE_ID}" \
    fabricDataAgentId="${FABRIC_DATA_AGENT_ID}" \
    spTenantId="${SP_TENANT_ID}" \
    spClientId="${SP_CLIENT_ID}" \
  --query properties.outputs -o json)

FUNCTION_APP=$(echo "${DEPLOY_OUTPUT}" | python3 -c "import sys,json; print(json.load(sys.stdin)['functionAppName']['value'])")
KV_URI=$(echo "${DEPLOY_OUTPUT}" | python3 -c "import sys,json; print(json.load(sys.stdin)['keyVaultUri']['value'])")
CHAT_URL=$(echo "${DEPLOY_OUTPUT}" | python3 -c "import sys,json; print(json.load(sys.stdin)['chatEndpoint']['value'])")

echo "==> Function App: ${FUNCTION_APP}"
echo "==> Key Vault: ${KV_URI}"

if [[ -n "${SP_CLIENT_SECRET:-}" ]]; then
  echo "==> Setting fabric-sp-client-secret in Key Vault (supports rotation)"
  KV_NAME="$(echo "${KV_URI}" | sed -E 's|https://([^.]+)\.vault\.azure\.net/?|\1|')"
  if az keyvault secret set \
    --vault-name "${KV_NAME}" \
    --name fabric-sp-client-secret \
    --value "${SP_CLIENT_SECRET}" \
    --output none 2>/dev/null; then
    echo "    Secret stored in Key Vault"
  else
    echo "    Key Vault write skipped — set AZURE_CLIENT_SECRET on Function App instead"
    az functionapp config appsettings set \
      -g "${RESOURCE_GROUP}" -n "${FUNCTION_APP}" \
      --settings "AZURE_CLIENT_SECRET=${SP_CLIENT_SECRET}" \
      --output none
  fi
fi

echo "==> Publishing Function App code"
pushd "${ROOT}" >/dev/null
func azure functionapp publish "${FUNCTION_APP}" --python
popd >/dev/null

echo "==> Done. Chat endpoint: ${CHAT_URL}"
echo "    Invoke with function key: az functionapp keys list -g ${RESOURCE_GROUP} -n ${FUNCTION_APP}"
