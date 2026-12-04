"""Unit tests for the Ohlad MCP Server (`ohlad_mcp`) and headless `OhladClient` auth."""

import json
from unittest.mock import MagicMock, patch

import ohlad_mcp.server as mcp_server
from ohlad.client import OhladClient


def test_mcp_entrypoint_main_defined_and_invokes_fastmcp():
    """Verify console_scripts entrypoint `ohlad_mcp.server:main` exists and calls `mcp.run()`."""
    assert hasattr(mcp_server, "main")
    with patch.object(mcp_server.mcp, "run") as mock_run:
        mcp_server.main()
        mock_run.assert_called_once()


def test_list_active_risks_recursively_sanitizes_nested_secrets():
    """Ensure `ohlad://active-risks` scrubs nested tokens/keys inside `raw_data`."""
    mock_client = MagicMock()
    mock_client.token = "tok"
    mock_client.get_campaigns.return_value = [{"id": 7, "status": "ACTIVE"}]
    mock_client.get_recommendations.return_value = [
        {
            "id": 1,
            "user_email": "bob@steekasecurity.test",
            "ai_action": "REVOKE",
            "status": "PENDING",
            "raw_data": {
                "department": "Sales",
                "api_secret": "SHOULD_BE_STRIPPED",
                "nested": {"access_token": "NESTED_SECRET", "safe_field": "ok"},
            },
        }
    ]
    with patch("ohlad_mcp.server.OhladClient", return_value=mock_client):
        payload = json.loads(mcp_server.list_active_risks())

    assert len(payload) == 1
    raw = payload[0]["raw_data"]
    assert "api_secret" not in raw
    assert "access_token" not in raw["nested"]
    assert raw["nested"]["safe_field"] == "ok"


def test_ohlad_client_supports_env_token_and_persists_rotated_refresh_token(tmp_path, monkeypatch):
    """Headless MCP hosts can authenticate via OHLAD_API_TOKEN and survive refresh rotation."""
    monkeypatch.setenv("OHLAD_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("OHLAD_TOKEN_STORAGE", "file")
    monkeypatch.setenv("OHLAD_API_URL", "https://ohlad.steekasecurity.test")
    monkeypatch.setenv("OHLAD_API_TOKEN", "env-bearer-token")

    client = OhladClient()
    assert client.api_url == "https://ohlad.steekasecurity.test"
    assert client.token == "env-bearer-token"

    # Verify rotated refresh token is saved on 200 response
    client.refresh_token = "old-refresh"
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {"access": "new-access", "refresh": "rotated-refresh"}
    with patch("ohlad.client.requests.post", return_value=fake_resp):
        assert client._refresh_token() is True
    assert client.refresh_token == "rotated-refresh"


def test_new_operational_mcp_tools_exposed():
    """Verify MCP server exposes audit ledger verification, privileged review, and Day-1 tools."""
    mock_client = MagicMock()
    mock_client.token = "tok"
    mock_client.verify_audit_ledger.return_value = {
        "verified": True,
        "entries_checked": 42,
        "head_hash": "abc123",
    }
    mock_client.start_review.return_value = {
        "id": 9,
        "name": "Admin Review",
        "review_scope": "PRIVILEGED_ONLY",
    }

    with patch("ohlad_mcp.server.OhladClient", return_value=mock_client):
        ledger_res = json.loads(mcp_server.verify_audit_ledger())
        assert ledger_res["verified"] is True

        camp_res = json.loads(
            mcp_server.start_access_review(
                name="Admin Review",
                system_ids=[1, 2],
                review_scope="PRIVILEGED_ONLY",
            )
        )
        assert camp_res["review_scope"] == "PRIVILEGED_ONLY"
        mock_client.start_review.assert_called_once_with(
            "Admin Review", [1, 2], review_scope="PRIVILEGED_ONLY"
        )
