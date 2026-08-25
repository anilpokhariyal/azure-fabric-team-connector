# Troubleshooting

## `401` / `AuthError` acquiring token

- Locally: run `az login` or set `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`.
- In Azure: confirm Key Vault secret `fabric-sp-client-secret` exists and MI has **Key Vault Secrets User**.
- Confirm Key Vault reference on `AZURE_CLIENT_SECRET` resolves (Function App → Configuration → show values).

## Fabric MCP `403` / access denied

- Enable tenant setting **Service principals can use Fabric APIs**.
- Add SPN to the **workspace** (Member/Contributor).
- Grant SPN **read** on the Warehouse/Lakehouse (sharing only the agent is not enough).

## Empty answer / “no MCP tools”

- Confirm the Data Agent is **published**.
- Verify `FABRIC_WORKSPACE_ID` and `FABRIC_DATA_AGENT_ID`.
- Open Settings → Model Context Protocol and compare the URL.

## Timeouts (`504`)

- Raise `CHAT_REQUEST_TIMEOUT_SECONDS` (default 120).
- Check warehouse query performance and agent instructions.
- Inspect App Insights dependency durations.

## Rate limit `429`

- Default `RATE_LIMIT_REQUESTS_PER_MINUTE=60` (per Function instance / client IP).
- For multi-instance shared limits, put Azure API Management in front (in-process limiter is per instance).

## Managed Identity cannot call Fabric agent

Expected today. Microsoft documents that **MI is not supported** for Fabric Data Agent auth; use SPN. MI is only for Key Vault in this design.

## Wrong or stale secret after rotation

```bash
./infra/scripts/rotate-secret.sh
az functionapp restart -g $RG -n $FUNCTION_APP
```

## Local `Settings` validation errors on import

`FABRIC_WORKSPACE_ID` and `FABRIC_DATA_AGENT_ID` are required. Set them in `local.settings.json` or the environment before starting the host.

## Logs

Filter Application Insights traces by `request_id` or `correlation_id` from the JSON response. Local logs include the same fields via `ContextFilter`.
