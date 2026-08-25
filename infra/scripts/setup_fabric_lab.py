#!/usr/bin/env python3
"""Bootstrap Fabric Data Agent + SPN + local.settings.json from the terminal."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

WORKSPACE_ID = os.environ.get("FABRIC_WORKSPACE_ID", "7c3655e5-878e-4de6-ab4a-d90586dc3a05")
WAREHOUSE_ID = os.environ.get("FABRIC_WAREHOUSE_ID", "96fab2c5-19c8-4bb2-aea8-0a61e435226b")
AGENT_NAME = os.environ.get("FABRIC_DATA_AGENT_NAME", "sales-data-agent")
APP_NAME = os.environ.get("FABRIC_APP_NAME", "fabric-chat-spn")
ROOT = Path(__file__).resolve().parents[2]
LOCAL_SETTINGS = ROOT / "local.settings.json"
INSTRUCTIONS = (
    "Answer questions using the dbo.sales table in the Sales warehouse. "
    "Use SUM(amount) for revenue questions and filter by order_date for time ranges."
)


def run(cmd: list[str], *, capture: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=True, text=True, capture_output=capture)


def az_json(args: list[str]) -> dict:
    out = run(["az", *args, "-o", "json"]).stdout.strip()
    return json.loads(out) if out else {}


def patch_local_settings(values: dict[str, str]) -> None:
    data = json.loads(LOCAL_SETTINGS.read_text())
    data.setdefault("Values", {}).update(values)
    LOCAL_SETTINGS.write_text(json.dumps(data, indent=2) + "\n")
    print(f"Updated {LOCAL_SETTINGS}")


def fabric_request(method: str, path: str, body: dict | None = None) -> tuple[int, dict | str]:
    token = run(
        ["az", "account", "get-access-token", "--resource", "https://api.fabric.microsoft.com", "-o", "tsv"]
    ).stdout.strip()
    import urllib.error
    import urllib.request

    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        f"https://api.fabric.microsoft.com{path}",
        data=data,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(req) as resp:  # noqa: S310
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            payload: dict | str = json.loads(raw)
        except json.JSONDecodeError:
            payload = raw
        return exc.code, payload


def list_data_agents() -> list[dict]:
    code, body = fabric_request("GET", f"/v1/workspaces/{WORKSPACE_ID}/dataAgents")
    if code != 200:
        raise RuntimeError(f"list dataAgents failed HTTP {code}: {body}")
    return body.get("value", []) if isinstance(body, dict) else []


def enable_capacity_copilot() -> None:
    cap_id = os.environ.get("FABRIC_CAPACITY_ID", "a39a80e2-06ae-4330-b00c-00286500ceb0")
    code, body = fabric_request(
        "POST",
        f"/v1/admin/capacities/{cap_id}/delegatedtenantsettingoverrides/EnableAOAI/update",
        {"enabled": True},
    )
    print(f"capacity EnableAOAI override: HTTP {code}")


def ensure_spn_tenant_settings() -> None:
    # Best-effort; requires Fabric admin. Skip failures — may already be enabled in portal.
    for name in ("AllowServicePrincipalsUseFabricAPIs",):
        code, body = fabric_request("POST", f"/v1/admin/tenantsettings/{name}/update", {"enabled": True})
        print(f"tenant setting {name}: HTTP {code} {body if code >= 400 else 'ok'}")


def ensure_app_registration() -> tuple[str, str, str]:
    tenant_id = az_json(["account", "show"])["tenantId"]
    apps = az_json(["ad", "app", "list", "--display-name", APP_NAME])
    app = next((a for a in apps if a.get("displayName") == APP_NAME), None)
    if not app:
        app = az_json(["ad", "app", "create", "--display-name", APP_NAME])
    client_id = app["appId"]
    sp = az_json(["ad", "sp", "create", "--id", client_id]) if not az_json(["ad", "sp", "list", "--filter", f"appId eq '{client_id}'"]) else az_json(["ad", "sp", "list", "--filter", f"appId eq '{client_id}'"])[0]
    sp_id = sp["id"] if isinstance(sp, dict) else sp[0]["id"]

    secrets = az_json(["ad", "app", "credential", "list", "--id", client_id]).get("passwordCredentials", [])
    if secrets:
        print("Using existing app secret (create a new one in portal if unknown)")
        secret = os.environ.get("AZURE_CLIENT_SECRET", "")
    else:
        cred = az_json(["ad", "app", "credential", "reset", "--id", client_id, "--append", "--display-name", "fabric-chat", "--years", "1"])
        secret = cred["password"]
        print("Created new app secret (stored in local.settings.json only)")

    return tenant_id, client_id, secret


def add_workspace_member(sp_object_id: str) -> None:
    token = run(["az", "account", "get-access-token", "--resource", "https://analysis.windows.net/powerbi/api", "-o", "tsv"]).stdout.strip()
    import urllib.request

    body = json.dumps(
        {
            "identifier": sp_object_id,
            "groupUserAccessRight": "Member",
            "principalType": "App",
        }
    ).encode()
    req = urllib.request.Request(
        f"https://api.powerbi.com/v1.0/myorg/groups/{WORKSPACE_ID}/users",
        data=body,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:  # noqa: S310
            print(f"workspace member added: HTTP {resp.status}")
    except Exception as exc:  # noqa: BLE001
        print(f"warn: workspace member add failed (may already exist): {exc}")


def setup_data_agent() -> str:
    from azure.identity import AzureCliCredential
    from fabric.analytics.environment.credentials import SetFabricAnalyticsDefaultTokenCredentialsGlobally
    from fabric.dataagent.client import create_data_agent, get_data_agent

    enable_capacity_copilot()
    cred = AzureCliCredential()
    SetFabricAnalyticsDefaultTokenCredentialsGlobally(cred)

    existing = list_data_agents()
    agent_obj = next((a for a in existing if a.get("displayName") == AGENT_NAME), None)
    if agent_obj:
        agent_id = agent_obj["id"]
        print(f"Reusing existing data agent {AGENT_NAME} id={agent_id}")
        agent = get_data_agent(workspace_id=WORKSPACE_ID, data_agent_id=agent_id)
    else:
        print(f"Creating data agent {AGENT_NAME}...")
        try:
            agent = create_data_agent(data_agent_name=AGENT_NAME, workspace_id=WORKSPACE_ID)
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            if "DisallowedForCrossGeo" in msg or "TenantSwitchDisabled" in msg:
                raise SystemExit(
                    "\nBLOCKED: cross-geo Copilot setting not active on India capacity.\n"
                    "UI fix (one-time, ~2 min): Fabric Admin portal → Tenant settings → enable BOTH:\n"
                    "  • Data sent to Azure OpenAI can be processed outside your region\n"
                    "  • Data sent to Azure OpenAI can be stored outside your region\n"
                    "Wait 5 minutes, then re-run this script.\n"
                ) from exc
            raise
        agent_id = agent.id
        print(f"Created data agent id={agent_id}")

    agent.update_settings(ai_instructions=INSTRUCTIONS)
    agent.add_staging_datasource(artifact_name_or_id=WAREHOUSE_ID, workspace_id_or_name=WORKSPACE_ID)
    print("Publishing data agent...")
    agent.publish_staging(description="Initial publish via setup_fabric_lab.py")
    print(f"Published data agent id={agent.id}")
    return agent.id


def main() -> int:
    print("=== Fabric lab bootstrap ===")
    ensure_spn_tenant_settings()
    agent_id = setup_data_agent()
    patch_local_settings(
        {
            "FABRIC_WORKSPACE_ID": WORKSPACE_ID,
            "FABRIC_DATA_AGENT_ID": agent_id,
            "AZURE_TENANT_ID": az_json(["account", "show"])["tenantId"],
        }
    )

    print("\n=== Data agent ready ===")
    print(f"Workspace ID:  {WORKSPACE_ID}")
    print(f"Data Agent ID: {agent_id}")
    print(f"MCP URL: https://api.fabric.microsoft.com/v1/mcp/workspaces/{WORKSPACE_ID}/dataagents/{agent_id}/agent")
    print("\nNext: run infra/scripts/setup-fabric-lab.sh for SPN + local.settings.json, then `func start`")
    return 0


if __name__ == "__main__":
    sys.exit(main())
