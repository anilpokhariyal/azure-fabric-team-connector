# Eventhouse (Fabric ADX / KQL)

Sales facts for the Teams bot live in a Fabric **Eventhouse** (KQL), queried by the **Fabric Data Agent** under the **signed-in user’s** token.

| Item | Value |
|------|--------|
| Eventhouse | `SalesEventhouse` (`df716e7b-e10b-4445-8f3e-3d18573258cf`) |
| KQL database | `SalesEventhouse` (`ac1438d6-025e-4611-a12c-d2c12191a8dc`) |
| Query URI | `https://trd-vn2fy8nz6cwhz9enh3.z9.kusto.fabric.microsoft.com` |
| Table | `sales` (12 rows, total amount **10,460**) |

## Auth (verified)

| Caller | Path | Result |
|--------|------|--------|
| Azure CLI user → Fabric MCP | Data Agent MCP | Works (`user_impersonation`) |
| Teams / 3P app user → Fabric MCP | Data Agent MCP | **403 Forbidden** (Microsoft limitation) |
| Teams user → Eventhouse Kusto (cluster token) | Direct KQL | Works (demo total **10,460**) |
| Service principal → Eventhouse via Data Agent | MCP | Fails (“authentication issue with the database”) |

**Teams production path in this repo:** signed-in user → OBO to Eventhouse cluster scope → KQL on `sales`.

## Warehouse

The Sales **Warehouse** may remain in the workspace for other demos. The published **sales-data-agent** used by Teams should be bound to **Eventhouse**, not Warehouse.

## Related

- [solution-design.md](solution-design.md)
- [architecture-design.md](architecture-design.md)
