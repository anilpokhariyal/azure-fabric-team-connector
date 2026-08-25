# Azure Fabric Connector

Natural-language sales Q&A in **Microsoft Teams**, answered from **Fabric Eventhouse (ADX/KQL)** via a **Fabric Data Agent**, using the **signed-in user’s token**.

```text
Teams user → Azure Bot → Function /api/messages
  → user Fabric token (OAuth / OBO)
  → Fabric Data Agent MCP
  → Eventhouse sales
```

The Function is a thin bridge only. It does not run KQL and does not use SPN for Teams answers (SPN is unsupported for KQL Data Agents).

## Quick start

1. Publish Data Agent on Eventhouse (`sales`) — [docs/adx-eventhouse.md](docs/adx-eventhouse.md).
2. Copy `local.settings.example.json` → `local.settings.json` (workspace + agent ids, bot secrets).
3. `./infra/scripts/setup-user-token-fabric.sh` (Bot OAuth + Function settings).
4. Deploy Function; sideload Teams app ([docs/teams.md](docs/teams.md)).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
./infra/scripts/deploy.sh   # or your usual deploy
```

## Docs

| Doc | Purpose |
|-----|---------|
| [docs/solution-design.md](docs/solution-design.md) | Client-facing design |
| [docs/architecture-design.md](docs/architecture-design.md) | Request flow + settings |
| [docs/adx-eventhouse.md](docs/adx-eventhouse.md) | Eventhouse data + auth limits |
| [docs/teams.md](docs/teams.md) | Bot + manifest |
| [docs/setup.md](docs/setup.md) | Fabric / Entra setup |
| [docs/sample-questions.md](docs/sample-questions.md) | Demo questions |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Common failures |

## Layout

```
src/teams/      Bot + user Fabric token
src/auth/       OBO + token provider
src/clients/    Fabric Data Agent MCP client
src/services/   Chat orchestration
src/api/        DI + HTTP helpers
infra/          Bicep + scripts
tests/          Unit + integration
docs/           Architecture and runbooks
```
