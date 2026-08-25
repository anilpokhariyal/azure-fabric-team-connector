# Architecture — Teams user → Fabric Data Agent → Eventhouse

## Flow

```mermaid
sequenceDiagram
    participant U as Teams user
    participant B as Azure Bot / Teams
    participant F as Azure Function
    participant FA as Fabric Data Agent
    participant EH as Eventhouse (KQL)

    U->>B: Ask sales question
    B->>F: POST /api/messages
    F->>B: Get user token (OAuth)
    opt Token not Fabric-scoped
        F->>F: OBO → Fabric user_impersonation
    end
    F->>FA: MCP ask (Bearer user token)
    FA->>EH: KQL as user
    EH-->>FA: Rows
    FA-->>F: Natural-language answer
    F-->>B: Activity reply
    B-->>U: Answer
```

## Code map

| Path | Role |
|------|------|
| `function_app.py` | `/api/messages`, `/api/chat` |
| `src/teams/bot.py` | OAuth card, user token, chat call |
| `src/auth/obo.py` | Bot token → Fabric delegated token |
| `src/clients/fabric_agent_client.py` | MCP client (`ask` / `ask_with_token`) |
| `src/api/dependencies.py` | Single Fabric agent wiring |

## Settings (essential)

| Setting | Purpose |
|---------|---------|
| `FABRIC_WORKSPACE_ID` | Workspace hosting the agent |
| `FABRIC_DATA_AGENT_ID` | Published agent id |
| `FABRIC_DELEGATED_SCOPE` | OBO / OAuth scope (default `…/user_impersonation`) |
| `BOT_OAUTH_CONNECTION_NAME` | `FabricUserAuth` |
| `TEAMS_USER_TOKEN_OBO` | Exchange bot-audience tokens when needed |
| `MICROSOFT_APP_ID` / `MICROSOFT_APP_PASSWORD` | Bot + OBO client |

## `/api/chat`

Optional smoke endpoint. Pass `Authorization: Bearer <Fabric user token>` for Eventhouse. App-only (SPN) tokens fail on KQL Data Agents.

## Related

- [solution-design.md](solution-design.md) — client overview  
- [adx-eventhouse.md](adx-eventhouse.md) — Eventhouse data + SPN limitation  
- [teams.md](teams.md) — manifest / sideload  
