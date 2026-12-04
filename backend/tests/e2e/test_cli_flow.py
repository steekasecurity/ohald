import os
import sys
import json
import pytest
import subprocess
import shutil
from pathlib import Path
from django.contrib.auth import get_user_model
import uuid
from apps.systems.models import System
from rest_framework.test import APIClient

User = get_user_model()

# Path to the CLI module
CLI_PATH = Path(__file__).resolve().parent.parent.parent.parent / "packages" / "cli"

@pytest.fixture
def cli_env(tmp_path):
    """
    Sets up the environment for the CLI, including a temporary config directory
    and the PYTHONPATH to include the CLI source.
    """
    config_dir = tmp_path / ".ohlad"
    config_dir.mkdir()
    
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{CLI_PATH}:{env.get('PYTHONPATH', '')}"
    env["HOME"] = str(tmp_path)
    env["OHLAD_CONFIG_DIR"] = str(config_dir)
    env["OHLAD_TOKEN_STORAGE"] = "file"
    
    return env

@pytest.mark.django_db(transaction=True)
def test_cli_auth_and_push_flow(live_server, cli_env):
    """
    Test the full flow:
    1. Create a user and system in Django.
    2. Use CLI to login (auth).
    3. Use CLI to push data (push).
    4. Verify data reception (via CLI output/API response).
    """
    
    # 1. Setup
    org_id = uuid.uuid4()
    password = "StrongCliPassword!123"
    user = User.objects.create_user(
        email="test_cli@example.com",
        password=password,
        role='COMPANY_ADMIN',
        organization_id=org_id,
    )
    
    system = System.objects.create(
        name="Test CLI System",
        type=System.SystemType.CSV,
        status=System.SystemStatus.ACTIVE,
        connector_type=System.ConnectorType.DISCONNECTED,
        organization_id=org_id,
    )
    
    # 2. Login
    # Command: python -m ohlad.main auth --api-url <url> --email <email> --password <password>
    login_cmd = [
        sys.executable, "-m", "ohlad.main", "auth",
        "--api-url", live_server.url,
        "--email", user.email,
        "--password", password
    ]
    
    result = subprocess.run(
        login_cmd,
        env=cli_env,
        capture_output=True,
        text=True
    )
    
    assert result.returncode == 0, f"Login failed: {result.stderr} {result.stdout}"
    assert f"Successfully logged in as {user.email}" in result.stdout

    # Verify token was saved securely
    creds_path = Path(cli_env["OHLAD_CONFIG_DIR"]) / "credentials.json"
    assert creds_path.exists()
    with open(creds_path) as f:
        creds = json.load(f)
        assert "token" in creds
        assert creds["token"] is not None

    # 3. Push Data
    # Create a dummy data file
    data_file = Path(cli_env["HOME"]) / "data.json"
    data_content = [{"id": "user1", "email": "u1@example.com"}, {"id": "user2", "email": "u2@example.com"}]
    with open(data_file, "w") as f:
        json.dump(data_content, f)

    # Command: python -m ohlad.main push <system_id> <file> --format json
    push_cmd = [
        sys.executable, "-m", "ohlad.main", "push",
        str(system.id),
        str(data_file),
        "--format", "json"
    ]
    
    result_push = subprocess.run(
        push_cmd,
        env=cli_env,
        capture_output=True,
        text=True
    )
    
    assert result_push.returncode == 0, f"Push failed: {result_push.stderr}"
    
    # Verify output from CLI (which comes from API)
    # The DisconnectedConnector returns {"status": "success", "items_processed": len(data), "format": format}
    assert "Data pushed successfully" in result_push.stdout
    assert "'items_processed': 2" in result_push.stdout
    assert "'status': 'success'" in result_push.stdout

    # Since the DisconnectedConnector stub does NOT save to DB, we can't verify DB state changes for data.
    # But we verified the loop: CLI -> API -> Connector -> API Response -> CLI Output.
