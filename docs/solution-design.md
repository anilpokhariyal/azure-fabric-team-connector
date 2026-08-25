# Solution design — Sales Data Agent (Teams)

Users ask sales questions in **Microsoft Teams**. Answers come from **Fabric Eventhouse (ADX/KQL)** via a published **Fabric Data Agent**, using the **signed-in user’s identity**.

```text
Teams user
  → Bot Framework (/api/messages)
  → Azure Function (thin bridge)
  → OAuth / OBO → Fabric user token
  → Fabric Data Agent MCP
  → Eventhouse SalesEventhouse.sales
  → Answer back to Teams
```

## Why the Function stays

Teams speaks Bot Framework. Fabric speaks MCP + bearer token. The Function only:

1. Receives the Teams activity  
2. Obtains the user’s Fabric token (Bot OAuth + optional OBO)  
3. Calls the published Data Agent  
4. Posts the answer  

It does **not** run KQL itself and does **not** use a shared SPN for Teams Q&A.

## Data

| Item | Value |
|------|--------|
| Fabric workspace | Sales lab workspace |
| Data Agent | `sales-data-agent` |
| Source | Eventhouse **SalesEventhouse** / table **sales** |
| Sample total | **10,460** across **12** rows |

> Classic ADX outside Fabric is **not** attached to the agent. Eventhouse is Fabric’s ADX/KQL store for this solution.

## Auth model

| Step | Identity |
|------|----------|
| Teams sign-in | User (Bot OAuth `FabricUserAuth`) |
| Fabric MCP call | **Same user** (delegated token) |
| Eventhouse query | Same user (must have Reader / workspace access) |

**SPN cannot query KQL Data Agents** (Microsoft limitation). Do not point Teams at app-only tokens for this path.

## Components

| Component | Role |
|-----------|------|
| Teams app + Azure Bot | Channel + OAuth |
| Azure Function | Bridge only |
| Fabric Data Agent | NL → KQL over Eventhouse |
| Eventhouse | Sales facts |

## Non-goals (removed)

- Azure SRE Agent  
- Direct Function → classic ADX / heuristic KQL  
- Teams SPN → Warehouse-only production path  

## Setup

1. Publish Data Agent on Eventhouse (`sales` selected) — see [adx-eventhouse.md](adx-eventhouse.md)  
2. `./infra/scripts/setup-user-token-fabric.sh` — Bot OAuth + Function settings  
3. Deploy Function; sideload Teams package with `webApplicationInfo`  
4. Grant users workspace + Eventhouse Reader  

Details: [architecture-design.md](architecture-design.md), [teams.md](teams.md), [setup.md](setup.md).
