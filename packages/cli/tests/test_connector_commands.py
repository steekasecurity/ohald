"""CLI tests for `ohlad connector` and `ohlad import-hris` analyst commands."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from ohlad.main import app

runner = CliRunner()


@patch("ohlad.commands.connector.OhladClient")
def test_cli_connector_generate_and_scaffold(mock_client_cls: MagicMock, tmp_path: Path) -> None:
    mock_client = MagicMock()
    mock_client.generate_connector.return_value = {
        "connector_type": "CUSTOM_REST",
        "system_id": 42,
        "manifest": {
            "base_url": "https://api.vendor.example/v1",
            "auth": {"type": "bearer", "token_field": "api_token"},
            "users_endpoint": {"path": "/users", "method": "GET", "users_path": "users"},
            "field_mapping": {"id": "id", "email": "email", "name": "name"},
        },
        "scaffold": {
            "connector_code": "class VendorConnector: pass\n",
            "test_code": "def test_vendor(): pass\n",
        },
    }
    mock_client_cls.return_value = mock_client

    spec_file = tmp_path / "openapi.json"
    spec_file.write_text(json.dumps({"openapi": "3.0.0", "paths": {"/users": {}}}))
    out_manifest = tmp_path / "manifest.json"

    res = runner.invoke(
        app,
        [
            "connector",
            "generate",
            "--name",
            "Vendor App",
            "--openapi",
            str(spec_file),
            "--output",
            str(out_manifest),
            "--register",
        ],
    )
    assert res.exit_code == 0, res.output
    assert out_manifest.exists()
    assert "42" in res.output
