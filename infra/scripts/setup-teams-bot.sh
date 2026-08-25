#!/usr/bin/env bash
# Register Entra app + Azure Bot, wire to Function App /api/messages, enable Teams channel.
set -euo pipefail

RESOURCE_GROUP="${RESOURCE_GROUP:?Set RESOURCE_GROUP}"
FUNCTION_APP="${FUNCTION_APP:?Set FUNCTION_APP}"
BOT_NAME="${BOT_NAME:-sales-fabric-agent}"
BOT_APP_NAME="${BOT_APP_NAME:-sales-teams-bot}"

TENANT_ID="$(az account show --query tenantId -o tsv)"
FUNC_HOST="$(az functionapp show -g "${RESOURCE_GROUP}" -n "${FUNCTION_APP}" --query defaultHostName -o tsv)"
ENDPOINT="https://${FUNC_HOST}/api/messages"

echo "==> Bot messaging endpoint: ${ENDPOINT}"

BOT_APP_ID="$(az ad app list --display-name "${BOT_APP_NAME}" --query "[0].appId" -o tsv 2>/dev/null || true)"
if [[ -z "${BOT_APP_ID}" || "${BOT_APP_ID}" == "null" ]]; then
  echo "==> Creating Entra app registration: ${BOT_APP_NAME}"
  BOT_APP_ID="$(az ad app create --display-name "${BOT_APP_NAME}" --query appId -o tsv)"
fi
echo "==> Bot App ID: ${BOT_APP_ID}"

az ad sp create --id "${BOT_APP_ID}" --output none 2>/dev/null || true

echo "==> Creating bot client secret"
BOT_SECRET="$(az ad app credential reset --id "${BOT_APP_ID}" --append --display-name "teams-bot" --years 1 --query password -o tsv)"

if ! az bot show -g "${RESOURCE_GROUP}" -n "${BOT_NAME}" &>/dev/null; then
  echo "==> Creating Azure Bot: ${BOT_NAME}"
  az bot create -g "${RESOURCE_GROUP}" -n "${BOT_NAME}" \
    --sku F0 --app-type SingleTenant \
    --appid "${BOT_APP_ID}" --tenant-id "${TENANT_ID}" \
    --endpoint "${ENDPOINT}" --location global --output none
else
  echo "==> Azure Bot ${BOT_NAME} already exists"
fi

echo "==> Updating messaging endpoint"
az bot update -g "${RESOURCE_GROUP}" -n "${BOT_NAME}" --endpoint "${ENDPOINT}" --output none

echo "==> Enabling Microsoft Teams channel"
if ! az bot msteams show -g "${RESOURCE_GROUP}" -n "${BOT_NAME}" &>/dev/null; then
  az bot msteams create -g "${RESOURCE_GROUP}" -n "${BOT_NAME}" --enable-calling false --output none
else
  echo "    Teams channel already enabled"
fi

echo "==> Setting Function App bot credentials"
az functionapp config appsettings set -g "${RESOURCE_GROUP}" -n "${FUNCTION_APP}" --settings \
  "MICROSOFT_APP_ID=${BOT_APP_ID}" \
  "MICROSOFT_APP_PASSWORD=${BOT_SECRET}" \
  --output none

az functionapp restart -g "${RESOURCE_GROUP}" -n "${FUNCTION_APP}" --output none

export BOT_APP_ID BOT_SECRET FUNC_HOST
echo "==> Bot setup complete"
echo "    MICROSOFT_APP_ID=${BOT_APP_ID}"
echo "    Function host: ${FUNC_HOST}"
