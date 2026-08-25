# Architecture

## Context

Users ask natural-language questions in **Microsoft Teams** or via **HTTP API**. An Azure Function authenticates to Microsoft Fabric, invokes a **published Fabric Data Agent**, and returns a grounded answer. The agent queries a **Fabric Warehouse or Lakehouse** (OneLake data), not Azure Data Factory dataset metadata.

For client-facing diagrams and presentation material, see **[Solution Design](solution-design.md)**.

## High-level flows

**Teams (primary):** Teams User → Teams App → Azure Bot → `/api/messages` → Fabric Data Agent → Warehouse

**HTTP API (secondary):** Client → `/api/chat` (function key) → Fabric Data Agent → Warehouse

## Component diagram

```mermaid
flowchart LR
  Client[HTTP Client] -->|POST /api/chat| Fn[Azure Function App]
  Fn --> MI[Managed Identity]
  MI -->|GetSecret| KV[Azure Key Vault]
  Fn -->|Bearer SPN token| MCP[Fabric Data Agent MCP]
  MCP --> WH[Fabric Warehouse / Lakehouse]
  Fn --> AI[Application Insights]
  subgraph Entra[Microsoft Entra ID]
    SPN[Service Principal]
    MI
  end
  SPN -.->|client credentials| MCP
```

## Sequence

```mermaid
sequenceDiagram
  participant C as Client
  participant F as Function /api/chat
  participant A as TokenProvider
  participant K as Key Vault
  participant M as Fabric MCP
  participant D as Warehouse/Lakehouse

  C->>F: POST {question}
  F->>F: Validate + rate limit
  F->>A: get_bearer_token(Fabric scope)
  alt secret not in env
    A->>K: MI get fabric-sp-client-secret
    K-->>A: client secret
  end
  A-->>F: access token (cached by azure-identity)
  F->>M: MCP initialize → tools/list → tools/call
  M->>D: Generate + run SQL under caller identity
  D-->>M: rows
  M-->>F: natural language answer
  F-->>C: {success, answer, request_id, execution_ms}
```

## Resources

| Resource | Role |
|----------|------|
| **Fabric Workspace** | Hosts Warehouse/Lakehouse + Data Agent |
| **Fabric Warehouse / Lakehouse** | Source of truth for queries |
| **Fabric Data Agent** | NL→SQL / NL→answer; must be **published** for MCP |
| **Azure Function App** | `POST /api/chat` entrypoint (Python 3.12, v4) |
| **Managed Identity** | Reads Key Vault; not used directly for Fabric agent today |
| **Service Principal** | Calls Fabric MCP (`https://api.fabric.microsoft.com/.default`) |
| **Key Vault** | Stores SPN client secret; App Setting Key Vault reference |
| **Application Insights** | Requests, dependencies, custom logs + correlation IDs |
| **Storage Account** | Functions runtime storage (HTTPS + TLS 1.2) |

## RBAC matrix

| Principal | Scope | Role / permission |
|-----------|-------|-------------------|
| Function MI | Key Vault | **Key Vault Secrets User** |
| Fabric SPN | Fabric workspace | **Member** or **Contributor** |
| Fabric SPN | Warehouse / Lakehouse | **Read** (required — agent inherits caller ACL) |
| Deployer / CI | Resource group | Contributor + role assignment permissions |
| Tenant admin | Fabric tenant | Enable **Service principals can use Fabric APIs** |

## Authentication design

1. **Preferred chain:** `ManagedIdentityCredential` → `ClientSecretCredential` (env or Key Vault) → `DefaultAzureCredential` (local `az login`).
2. **Token scope (MCP):** `https://api.fabric.microsoft.com/.default`
3. **Caching / refresh:** `azure-identity` caches tokens and refreshes before expiry — no custom cache.
4. **Secret rotation:** Update `fabric-sp-client-secret` in Key Vault (`infra/scripts/rotate-secret.sh`). App Setting `@Microsoft.KeyVault(...)` resolves the latest version; restart Function App if the host cached an old value.

## Security controls

| Control | Implementation |
|---------|----------------|
| HTTPS only | `httpsOnly: true`, HSTS response header |
| AuthN | Function key (`x-functions-key` / `code=`) |
| AuthZ | Function key + Fabric ACL on workspace/data |
| Input validation | Pydantic + max length |
| Rate limiting | Sliding window per client IP (in-process) |
| CORS | Configurable allow-list |
| Secrets | Never in source; Key Vault + ignore `local.settings.json` |

## Observability

- `request_id` / `correlation_id` on every response and log line
- `execution_ms` on successful chat responses
- Application Insights via `APPLICATIONINSIGHTS_CONNECTION_STRING`
- Errors logged with stable `code` (`validation_error`, `rate_limit`, `fabric_agent_error`, …)

## Fabric MCP client abstraction

`FabricAgentClient` wraps the MCP handshake (`initialize` → `tools/list` → `tools/call`). If Microsoft ships a first-party runtime SDK, only this client needs to change; `ChatService` and the HTTP layer stay stable.
