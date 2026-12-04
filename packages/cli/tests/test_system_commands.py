import json
from typer.testing import CliRunner
from ohlad.main import app
import pytest
from unittest.mock import MagicMock, patch

runner = CliRunner()

def test_create_system_credentials_flag():
    creds = {"api_key": "flag_secret"}
    creds_str = json.dumps(creds)
    
    with patch("ohlad.commands.system.OhladClient") as mock_client_class:
        mock_client = mock_client_class.return_value
        mock_client.create_system.return_value = {"id": 1, "name": "Test"}
        
        result = runner.invoke(app, [
            "create-system", 
            "--name", "Test System", 
            "--type", "SAAS", 
            "--connector", "AWS", 
            "--credentials", creds_str
        ])
        
        assert result.exit_code == 0
        mock_client.create_system.assert_called_once()
        args, kwargs = mock_client.create_system.call_args
        assert kwargs.get("credentials", args[3] if len(args) > 3 else None) == creds_str

def test_create_system_credentials_file(tmp_path):
    cred_file = tmp_path / "creds.json"
    creds = {"api_key": "file_secret"}
    creds_str = json.dumps(creds)
    cred_file.write_text(creds_str)
    
    with patch("ohlad.commands.system.OhladClient") as mock_client_class:
        mock_client = mock_client_class.return_value
        mock_client.create_system.return_value = {"id": 1, "name": "Test"}
        
        result = runner.invoke(app, [
            "create-system", 
            "--name", "Test System", 
            "--type", "SAAS", 
            "--connector", "AWS", 
            "--credentials-file", str(cred_file)
        ])
        
        assert result.exit_code == 0
        mock_client.create_system.assert_called_once()
        args, kwargs = mock_client.create_system.call_args
        assert kwargs.get("credentials", args[3] if len(args) > 3 else None) == creds_str

def test_create_system_prompt():
    creds = {"api_key": "prompt_secret"}
    creds_str = json.dumps(creds)
    
    with patch("ohlad.commands.system.OhladClient") as mock_client_class:
        mock_client = mock_client_class.return_value
        mock_client.create_system.return_value = {"id": 1, "name": "Test"}
        
        # We need to simulate the prompt input
        result = runner.invoke(app, [
            "create-system", 
            "--name", "Test System", 
            "--type", "SAAS", 
            "--connector", "AWS"
        ], input=creds_str + "\n")
        
        assert result.exit_code == 0
        mock_client.create_system.assert_called_once()
        args, kwargs = mock_client.create_system.call_args
        assert kwargs.get("credentials", args[3] if len(args) > 3 else None) == creds_str

def test_create_system_invalid_json_file(tmp_path):
    cred_file = tmp_path / "creds.json"
    cred_file.write_text("invalid json")
    
    result = runner.invoke(app, [
        "create-system", 
        "--name", "Test System", 
        "--type", "SAAS", 
        "--connector", "AWS", 
        "--credentials-file", str(cred_file)
    ])
    
    assert result.exit_code != 0
    assert "Invalid JSON" in result.output

def test_create_system_invalid_json_prompt():
    result = runner.invoke(app, [
        "create-system", 
        "--name", "Test System", 
        "--type", "SAAS", 
        "--connector", "AWS"
    ], input="invalid json\n")
    
    assert result.exit_code != 0
    assert "Invalid JSON" in result.output
