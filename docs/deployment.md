# Deployment guide

## Options

1. **Bash + Bicep** — `infra/scripts/deploy.sh`
2. **Azure Developer CLI** — `azd up` (`azure.yaml`)
3. **GitHub Actions** — `.github/workflows/deploy.yml` (OIDC)

## Bicep parameters

| Parameter | Description |
|-----------|-------------|
| `environmentName` | `dev` / `test` / `prod` |
| `fabricWorkspaceId` | Fabric workspace GUID |
| `fabricDataAgentId` | Published data agent GUID |
| `spTenantId` / `spClientId` | SPN for Fabric calls |
| `corsAllowedOrigins` | `*` or comma-separated origins |
| `rateLimitPerMinute` | Default `60` |

What gets created: Storage, Log Analytics, Application Insights, Key Vault (RBAC), Consumption plan, Linux Python 3.12 Function App, user-assigned MI + Secrets User on Key Vault.

## Deploy script

```bash
export ENVIRONMENT=dev
export LOCATION=eastus
export RESOURCE_GROUP=rg-fabric-connector-dev
export FABRIC_WORKSPACE_ID=...
export FABRIC_DATA_AGENT_ID=...
export SP_TENANT_ID=...
export SP_CLIENT_ID=...
export SP_CLIENT_SECRET=...   # written to Key Vault
chmod +x infra/scripts/*.sh
./infra/scripts/deploy.sh
```

## Secret rotation

```bash
export KEY_VAULT_NAME=kv-...
export SECRET_VALUE='new-secret'
./infra/scripts/rotate-secret.sh
# Restart Function App if the host still has a stale resolved secret
az functionapp restart -g "$RESOURCE_GROUP" -n "$FUNCTION_APP"
```

## Azure Developer CLI

```bash
azd auth login
azd env new fabchat-dev
azd env set FABRIC_WORKSPACE_ID ...
azd env set FABRIC_DATA_AGENT_ID ...
azd up
```

## GitHub Actions

Repository secrets:

- `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` (OIDC app)
- `AZURE_RESOURCE_GROUP`
- `FABRIC_WORKSPACE_ID`, `FABRIC_DATA_AGENT_ID`
- `FABRIC_SP_TENANT_ID`, `FABRIC_SP_CLIENT_ID`, `FABRIC_SP_CLIENT_SECRET`

CI (`.github/workflows/ci.yml`) runs lint + pytest on every PR.

## Post-deploy checklist

- [ ] Function `httpsOnly` = true
- [ ] Key Vault secret present
- [ ] SPN has Fabric workspace + data-source access
- [ ] Tenant setting allows SPNs for Fabric APIs
- [ ] Data agent is **published**
- [ ] App Insights receiving requests
- [ ] Smoke `POST /api/chat` with function key
