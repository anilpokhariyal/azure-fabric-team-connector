# FinOps Teams App — Client Setup Runbook (UI only)

Step-by-step guide to recreate the **Sales Data Agent / Teams** pattern in a **client tenant**, using **FinOps** naming and the client’s existing **ADX / KQL (Eventhouse)** data.

Use this document while logged in as a client admin (Entra + Fabric + Azure + Teams).

---

## 0. Architecture decision (read before starting)

Your Teams app uses this path:

```
Microsoft Teams
  → Azure Bot Service
  → Azure Function App  (authenticates as SPN)
  → Fabric Data Agent
  → Data source (Warehouse / Lakehouse / KQL)
```

### Important constraint

| Data source on Fabric Data Agent | Works with SPN (Teams / Function)? |
|----------------------------------|-------------------------------------|
| **Warehouse / Lakehouse** | Yes (proven) |
| **KQL / Eventhouse / ADX** | Often **No** — Microsoft does not fully support SPN → Data Agent → KQL yet |

### Recommended approach for this client (ADX + Teams)

Because they already have **ADX/KQL**, but Teams needs an **SPN**:

**Option A — Recommended (reliable for Teams)**  
1. Keep ADX/KQL as system of record.  
2. Create (or use) a **Fabric Warehouse or Lakehouse** table that holds the FinOps data (copy/sync from ADX via pipeline/notebook if needed).  
3. Point the **Fabric Data Agent** at that Warehouse/Lakehouse.  
4. Grant SPN access to workspace + that Warehouse/Lakehouse.

**Option B — Agent directly on KQL/ADX**  
Possible for interactive users, but **Teams/SPN often fails** with:  
*“authentication issue with the database / data source”*  
even when KQL Viewer is granted.

> For this runbook, **follow Option A for production Teams**.  
> Section **5b** still shows how to wire KQL if the client insists on testing Option B.

---

## 1. Names to use (FinOps)

Use these exact names so they match FinOps-style apps in personal environments:

| Component | Name |
|-----------|------|
| Entra app / SPN (Fabric caller) | `finops-chat-spn` |
| Fabric Data Agent | `finops-data-agent` |
| Azure Bot resource | `finops-fabric-agent` |
| Bot Entra app | `finops-teams-bot` |
| Function App | `fn-finops-chat-<suffix>` (Azure will require uniqueness) |
| Resource group | `rg-finops-connector` (or client standard) |
| Teams app (short name) | `FinOps Data Agent` |
| Teams app (full name) | `FinOps Data Agent (Fabric)` |
| Key Vault secret (SPN secret) | `finops-sp-client-secret` |

Replace `<suffix>` with a short unique string (e.g. company initials + env: `acme-dev`).

---

## 2. Prerequisites checklist

Confirm before you start:

- [ ] Client Microsoft 365 / Entra tenant with Teams enabled  
- [ ] Fabric capacity (F2+ or equivalent) and a Fabric workspace  
- [ ] Existing **ADX cluster** and/or Fabric **Eventhouse / KQL database** with FinOps data  
- [ ] Azure subscription where you can create Function App, Bot, Key Vault  
- [ ] Your account can: create Entra apps, manage Fabric workspace, Teams admin (or can upload custom apps), Azure Contributor on the RG  

Collect and keep:

| Item | Where you’ll get it |
|------|---------------------|
| Tenant ID | Entra → Overview |
| Fabric Workspace ID | Fabric workspace URL / settings |
| Data Agent ID | After creating agent |
| Function hostname | `https://<function-app>.azurewebsites.net` |
| Bot App ID | Entra app `finops-teams-bot` |
| SPN App ID + secret | Entra app `finops-chat-spn` |

---

## 3. Entra — create Fabric SPN (`finops-chat-spn`)

1. Open **Microsoft Entra admin center** → **App registrations** → **New registration**.  
2. Name: **`finops-chat-spn`**.  
3. Supported account types: **Accounts in this organizational directory only** (single tenant).  
4. Redirect URI: leave blank → **Register**.  
5. Copy:
   - **Application (client) ID**
   - **Directory (tenant) ID**
6. Open **Certificates & secrets** → **New client secret** → description `finops-function` → create.  
7. **Copy the secret value immediately** (you won’t see it again).  
8. Open **Enterprise applications** → find **`finops-chat-spn`** → copy **Object ID** (needed for some Fabric/Power BI APIs; useful for troubleshooting).

> This SPN is used by the **Function App** to call Fabric.  
> It is **not** the Teams bot app.

---

## 4. Fabric tenant setting — allow SPNs

1. Open **Fabric Admin portal** (Fabric → Settings gear → **Admin portal**).  
2. Go to **Tenant settings** → **Developer settings** (or search).  
3. Enable: **Service principals can use Fabric APIs** / **Service principals can call Fabric public APIs**.  
4. Apply to the whole org, or to a security group that contains `finops-chat-spn`.  
5. Wait a few minutes for propagation.

---

## 5. Fabric workspace + data

### 5.1 Workspace access for SPN

1. Open the client **Fabric workspace** (the one that will host the agent).  
2. **Manage access** → **Add people or groups**.  
3. Search for **`finops-chat-spn`** (app / service principal).  
4. Role: **Member** (do not use Viewer only).  
5. Save.

### 5.2 Data source for the agent (Option A — recommended)

Because Teams uses SPN:

1. Ensure FinOps data is queryable in a **Warehouse** or **Lakehouse** in this workspace.  
   - If data only lives in ADX/KQL today: use Fabric pipeline/notebook/copy job to land needed tables in Warehouse/Lakehouse (one-time or scheduled).  
2. Confirm you can run a simple SQL query on that table in Fabric (e.g. row count / sum).  
3. Share / grant the Warehouse or Lakehouse to **`finops-chat-spn`** with **Read** (Manage permissions on the item if required beyond workspace Member).

### 5.3 Optional — KQL/ADX permissions (Option B / direct ADX access)

If you also want SPN to query KQL directly (or for Option B testing):

1. Open the **Eventhouse / KQL database** (or ADX database) in Fabric / Azure Data Explorer.  
2. Open **Query** editor as an admin.  
3. Run:

```kusto
.add database ['<YourKqlDatabaseName>'] viewers ('aadapp=<finops-chat-spn-app-id>;<tenant-id>')
```

4. Verify:

```kusto
.show database ['<YourKqlDatabaseName>'] principals
| where PrincipalDisplayName has "finops-chat-spn"
```

Expected: **Database Viewer** for `finops-chat-spn`.

> **Do not** grant Database Admin unless the client requires it. Viewer is enough for read.

---

## 6. Create Fabric Data Agent (`finops-data-agent`)

1. In the Fabric workspace → **+ New** → **Data agent**.  
2. Name: **`finops-data-agent`**.  
3. Add data source:
   - **Preferred:** Warehouse / Lakehouse with FinOps tables  
   - **Only if testing Option B:** KQL database / Eventhouse  
4. Select the tables/views the agent should use (FinOps cost, usage, subscriptions, etc.).  
5. Add instructions (example):

```text
You are a FinOps assistant. Answer questions using only the selected FinOps tables.
Prefer aggregations (SUM, COUNT, GROUP BY) for cost, usage, and chargeback questions.
Filter by date when the user asks about months or periods.
If data is missing or access fails, say so clearly.
```

6. Test in the agent UI as **your user** (e.g. “What was total cost last month?”).  
7. **Publish** the agent (required for MCP / API).  
8. Open agent settings / MCP details and copy:
   - **Workspace ID**
   - **Data Agent ID**

MCP URL shape (for reference):

```text
https://api.fabric.microsoft.com/v1/mcp/workspaces/{WorkspaceId}/dataagents/{DataAgentId}/agent
```

---

## 7. Azure — resource group + Function App

### 7.1 Resource group

1. Azure Portal → **Resource groups** → **Create**.  
2. Name: **`rg-finops-connector`**.  
3. Region: same region as client preference / Function plan.  
4. Create.

### 7.2 Storage account

1. Create a **Storage account** in that RG (required for Functions).  
2. Standard LRS is enough for consumption plan.

### 7.3 Application Insights (recommended)

1. Create **Application Insights** in the RG (or enable when creating the Function App).  
2. Keep the connection string for Function settings.

### 7.4 Function App

1. Azure Portal → **Create a resource** → **Function App**.  
2. Settings:

| Field | Value |
|-------|--------|
| Resource group | `rg-finops-connector` |
| Function App name | `fn-finops-chat-<suffix>` |
| Runtime stack | **Python** |
| Version | **3.12** |
| OS | **Linux** |
| Plan | Consumption (Y1) or client standard |
| Storage | the storage account above |

3. Create the Function App.  
4. After deploy, open **Configuration** / **Environment variables** and set:

| Name | Value |
|------|--------|
| `FUNCTIONS_WORKER_RUNTIME` | `python` |
| `AzureWebJobsFeatureFlags` | `EnableWorkerIndexing` |
| `FABRIC_WORKSPACE_ID` | from step 6 |
| `FABRIC_DATA_AGENT_ID` | from step 6 |
| `FABRIC_API_BASE_URL` | `https://api.fabric.microsoft.com` |
| `FABRIC_TOKEN_SCOPE` | `https://api.fabric.microsoft.com/.default` |
| `AZURE_TENANT_ID` | tenant ID |
| `AZURE_CLIENT_ID` | `finops-chat-spn` app ID |
| `AZURE_CLIENT_SECRET` | SPN secret (or Key Vault reference) |
| `LOG_LEVEL` | `INFO` |
| `CHAT_REQUEST_TIMEOUT_SECONDS` | `120` |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | `60` |

5. Save and **restart** the Function App.

### 7.5 Deploy Function code

From your laptop (only non-UI step typically required for code publish):

```bash
# After unpacking azure-fabric-connector project
func azure functionapp publish fn-finops-chat-<suffix> --python
```

Confirm in Azure Portal → Function App → **Functions** that you see:

- `chat` → `/api/chat`
- `messages` → `/api/messages`

> If Functions list is empty, confirm `AzureWebJobsFeatureFlags=EnableWorkerIndexing` and that `aiohttp` is in `requirements.txt` (Bot Framework dependency).

### 7.6 Smoke-test `/api/chat` (before Teams)

1. Function App → **Functions** → `chat` → **Get Function URL** (include key).  
2. Use Portal **Test/Run** or any HTTP client:

```http
POST https://fn-finops-chat-<suffix>.azurewebsites.net/api/chat?code=<function-key>
Content-Type: application/json

{"question":"What was total cost last month?"}
```

**Pass:** `success: true` and a real FinOps answer.  
**Fail (auth to data):** answer mentions authentication / database access → fix SPN workspace + Warehouse/Lakehouse permissions (or you pointed the agent at KQL with SPN).

---

## 8. Azure Bot + Teams channel (`finops-fabric-agent`)

### 8.1 Create bot Entra app

1. Entra → **App registrations** → **New registration**.  
2. Name: **`finops-teams-bot`**.  
3. Single tenant → Register.  
4. Copy **Application (client) ID**.  
5. **Certificates & secrets** → new secret → copy value.

### 8.2 Create Azure Bot

1. Azure Portal → **Create a resource** → **Azure Bot**.  
2. Bot handle: **`finops-fabric-agent`**.  
3. Subscription / RG: `rg-finops-connector`.  
4. Pricing: F0 (free) if available, else S1.  
5. Type of App: **Single Tenant**.  
6. Creation type: **Use existing app registration** → paste `finops-teams-bot` App ID.  
7. Create.

### 8.3 Messaging endpoint

1. Open bot **`finops-fabric-agent`** → **Configuration**.  
2. Messaging endpoint:

```text
https://fn-finops-chat-<suffix>.azurewebsites.net/api/messages
```

3. Save.

### 8.4 Enable Microsoft Teams channel

1. Bot → **Channels** → **Microsoft Teams** → Enable / Apply.  
2. Confirm Teams appears under enabled channels.

### 8.5 Function App bot settings

In Function App configuration add:

| Name | Value |
|------|--------|
| `MICROSOFT_APP_ID` | `finops-teams-bot` App ID |
| `MICROSOFT_APP_PASSWORD` | bot client secret |
| `AZURE_TENANT_ID` | already set (also used for single-tenant bot replies) |

Restart the Function App.

> `/api/messages` is anonymous at Function auth level; **Bot Framework validates** the JWT from Azure Bot Service.

---

## 9. Teams app package (`FinOps Data Agent`)

### 9.1 Manifest

Use / adapt `teams/manifest/manifest.json`:

1. Set **`id`** and **`bots[0].botId`** to the **`finops-teams-bot` App ID** (same GUID in both places).  
2. Set:

```json
"name": {
  "short": "FinOps Data Agent",
  "full": "FinOps Data Agent (Fabric)"
},
"description": {
  "short": "Ask FinOps questions about cost and usage",
  "full": "Chat with the FinOps Fabric Data Agent. Powered by Azure Functions."
},
"validDomains": [
  "fn-finops-chat-<suffix>.azurewebsites.net"
]
```

3. Icons: `color.png` (192×192), `outline.png` (32×32).  
4. Zip **flat** (no folder): `manifest.json`, `color.png`, `outline.png` → `finops-data-agent.zip`.

### 9.2 Upload / publish in Teams

1. [Teams Admin Center](https://admin.teams.microsoft.com) → **Teams apps** → **Manage apps** → **Upload**.  
2. Upload `finops-data-agent.zip`.  
3. Set app status to **Allowed** / available to your users (or org-wide).  
4. If the tenant is on the new app management experience, set **Availability** to Everyone / required groups.  
5. In Microsoft Teams desktop/web: **Apps** → search **FinOps Data Agent** → **Add**.

---

## 10. End-to-end test in Teams

Open **FinOps Data Agent** chat and send:

1. A known FinOps smoke question (client-specific), e.g.  
   - `What was total cloud cost last month?`  
   - `Show top 5 subscriptions by cost`  
2. Expect a numeric / tabular answer from the warehouse data (not an auth apology).  
3. Wait 20–60 seconds for cold start + Fabric agent.

### Pass / fail

| Result | Meaning |
|--------|---------|
| Real FinOps numbers | Full path works |
| “authentication issue with the database/data source” | SPN can’t read agent data source (or agent is on KQL with SPN) |
| No reply at all | Bot channel / messaging endpoint / `MICROSOFT_APP_*` |
| “Teams bot is not configured” / 503 | Missing bot app settings on Function |

---

## 11. Security summary (what each identity needs)

| Identity | Purpose | Permissions |
|----------|---------|-------------|
| **`finops-chat-spn`** | Function → Fabric Agent → data | Fabric APIs enabled; workspace **Member**; **Read** on Warehouse/Lakehouse (recommended). KQL **Viewer** only if querying KQL directly. |
| **`finops-teams-bot`** | Teams → Bot → Function | Bot channel enabled; App ID/secret on Function; single-tenant bot |
| **Teams users** | Chat UI | Teams license + app allowed by policy |

Users never see the Function key. Teams traffic is validated by Bot Framework JWT.

---

## 12. Ordered checklist (print this)

1. [ ] Create Entra app **`finops-chat-spn`** + client secret  
2. [ ] Enable Fabric tenant setting for service principals  
3. [ ] Add SPN to Fabric workspace as **Member**  
4. [ ] Ensure FinOps data in **Warehouse/Lakehouse** (from ADX if needed) + SPN Read  
5. [ ] Create & publish Data Agent **`finops-data-agent`** on that Warehouse/Lakehouse  
6. [ ] Copy Workspace ID + Data Agent ID  
7. [ ] Create RG / Storage / Function App **`fn-finops-chat-<suffix>`** (Python 3.12)  
8. [ ] Set Function app settings (Fabric IDs + SPN) + `EnableWorkerIndexing`  
9. [ ] Publish Function code; confirm `chat` + `messages` functions  
10. [ ] Smoke-test `/api/chat` with function key  
11. [ ] Create Entra app **`finops-teams-bot`** + secret  
12. [ ] Create Azure Bot **`finops-fabric-agent`**; set messaging endpoint; enable **Teams** channel  
13. [ ] Set `MICROSOFT_APP_ID` / `MICROSOFT_APP_PASSWORD` on Function; restart  
14. [ ] Build & upload Teams zip **FinOps Data Agent**; allow app  
15. [ ] Test in Teams with a known FinOps question  

---

## 13. Troubleshooting (client day)

| Symptom | UI places to check |
|---------|-------------------|
| Agent answers for you in Fabric UI, fails from Function/Teams | SPN permissions; agent data source type (avoid KQL-only for SPN) |
| Auth error on data source | Warehouse/Lakehouse share to SPN; workspace Member; tenant SPN API setting |
| Bot “Invalid Bot” | Teams channel on Azure Bot; botId = App ID in manifest |
| Bot silent | Messaging endpoint URL; Function `messages` exists; App Insights traces |
| 404 on `/api/chat` | Code not deployed / worker indexing flag / missing dependency |

---

## 14. What not to do

- Do not put the Function key in the Teams app.  
- Do not reuse `finops-teams-bot` as the Fabric SPN (separate apps).  
- Do not expect **KQL Viewer alone** to make Teams work if the Data Agent is KQL-backed and callers use SPN.  
- Do not grant ADX/KQL Admin to the app SPN for read-only FinOps Q&A.

---

## Related project docs

- [Solution design](solution-design.md)  
- [Teams setup](teams.md)  
- [ADX / Eventhouse notes](adx-eventhouse.md)  
- [Sample questions](sample-questions.md)  
