# Microsoft Teams integration

```text
Teams → Azure Bot → Function /api/messages
  → user Fabric token (OAuth / OBO)
  → Fabric Data Agent MCP
  → Eventhouse (sales)
```

## Setup

1. Publish Data Agent on Eventhouse — [adx-eventhouse.md](adx-eventhouse.md)
2. Run `./infra/scripts/setup-user-token-fabric.sh` (Bot OAuth `FabricUserAuth` + Function settings)
3. Deploy Function code (`func azure functionapp publish …`)
4. Ensure Teams manifest has `webApplicationInfo` (see `teams/manifest/manifest.json`)
5. Sideload / upload the Teams app package
6. Admin-consent Fabric delegated permissions on the bot app
7. Grant each user workspace access + Reader on **SalesEventhouse**

## First message

User may see **Sign in**. After sign-in, ask e.g. *What is the total of amount across all sales?* (expect **10,460**).

## Related

- [solution-design.md](solution-design.md)
- [architecture-design.md](architecture-design.md)
