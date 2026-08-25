#!/usr/bin/env bash
# Store / rotate the Fabric SPN client secret in Key Vault.
set -euo pipefail

KEY_VAULT_NAME="${KEY_VAULT_NAME:?}"
SECRET_NAME="${SECRET_NAME:-fabric-sp-client-secret}"
SECRET_VALUE="${SECRET_VALUE:?}"

az keyvault secret set \
  --vault-name "${KEY_VAULT_NAME}" \
  --name "${SECRET_NAME}" \
  --value "${SECRET_VALUE}" \
  --output table

echo "Secret '${SECRET_NAME}' rotated. Function App Key Vault references pick up the new version automatically."
