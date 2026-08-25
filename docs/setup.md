# Setup guide

## Prerequisites

- Python 3.12, Azure Functions Core Tools v4, Azure CLI
- Fabric capacity **F2+** (or Premium P1+) with Fabric enabled
- Tenant settings for Fabric Data Agent / AI (including cross-geo if required)
- Permission to register an Entra app (or an admin-provided SPN)

## 1. Fabric workspace + data

1. Create a Fabric **workspace** on a supported capacity.
2. Create a **Warehouse** or **Lakehouse** and load sample / production tables.
3. Confirm you can run SQL against the data in Fabric.

## 2. Fabric Data Agent

1. In the workspace, create a **Data Agent**.
2. Add the Warehouse or Lakehouse as a data source (not ADF datasets).
3. Add instructions / example questions as needed.
4. **Publish** the agent — MCP does not work until published.
5. Copy **Workspace ID** and **Data Agent ID** (Settings → Model Context Protocol, or construct the MCP URL).

MCP URL shape:

```text
https://api.fabric.microsoft.com/v1/mcp/workspaces/{WorkspaceId}/dataagents/{DataAgentId}/agent
```

## 3. Entra service principal

1. Register an app in Entra ID; create a client secret (or cert / federation).
2. Fabric admin: Tenant settings → Developer settings → enable **Service principals can use Fabric APIs**.
3. Workspace → Manage access → add SPN as **Member** or **Contributor**.
4. Grant the SPN **read** on every Warehouse/Lakehouse attached to the agent.

## 4. Local configuration

Edit `local.settings.json` (gitignored):

| Setting | Value |
|---------|--------|
| `FABRIC_WORKSPACE_ID` | Workspace GUID |
| `FABRIC_DATA_AGENT_ID` | Published agent GUID |
| `AZURE_TENANT_ID` | Directory ID |
| `AZURE_CLIENT_ID` | App (client) ID |
| `AZURE_CLIENT_SECRET` | Client secret (local only) |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | Optional locally |

For interactive local auth without SPN env vars, run `az login` with a user that can access the agent; `DefaultAzureCredential` is last in the chain.

## 5. Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
func start
```

Smoke test:

```bash
curl -s -X POST http://localhost:7071/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"Show me total sales last month"}' | jq
```

## 6. Azure (after infra deploy)

1. Deploy Bicep (see [deployment.md](deployment.md)).
2. Store SPN secret: `./infra/scripts/rotate-secret.sh` with `KEY_VAULT_NAME` + `SECRET_VALUE`.
3. Confirm Function App settings reference Key Vault for `AZURE_CLIENT_SECRET`.
4. Call `https://{function-host}/api/chat` with the function key.
