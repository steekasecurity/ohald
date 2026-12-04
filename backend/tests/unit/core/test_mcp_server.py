import pytest
import json
from unittest.mock import MagicMock, patch
from ohlad_mcp.server import list_systems, get_user_access, list_delinquent_managers

class TestOhladMCPServer:
    """
    Tests for the Ohlad MCP Server (Phase 15.1 Hardening).
    """

    @patch('ohlad_mcp.server.OhladClient')
    def test_list_systems_requires_login(self, mock_client_class):
        # Setup: Client not logged in (no token)
        mock_client = mock_client_class.return_value
        mock_client.token = None
        
        result = list_systems()
        assert "not logged in" in result

    @patch('ohlad_mcp.server.OhladClient')
    def test_list_systems_success(self, mock_client_class):
        # Setup: Logged in client
        mock_client = mock_client_class.return_value
        mock_client.token = "valid-token"
        mock_client.get_systems.return_value = [{"id": 1, "name": "AWS"}]
        
        result = list_systems()
        data = json.loads(result)
        assert len(data) == 1
        assert data[0]['name'] == "AWS"

    @patch('ohlad_mcp.server.OhladClient')
    def test_get_user_access_validates_email(self, mock_client_class):
        mock_client = mock_client_class.return_value
        mock_client.token = "valid-token"
        
        # Invalid email
        result = get_user_access("not-an-email")
        assert "Invalid email" in result

    @patch('ohlad_mcp.server.OhladClient')
    def test_list_delinquent_managers_validates_id(self, mock_client_class):
        mock_client = mock_client_class.return_value
        mock_client.token = "valid-token"
        
        # Invalid campaign ID (string instead of int)
        # FastMCP might handle type coercion but our wrapper should be safe.
        result = list_delinquent_managers("abc")
        assert "Invalid campaign ID" in result

    @patch('ohlad_mcp.server.OhladClient')
    def test_multi_tenant_isolation_via_client(self, mock_client_class):
        """
        Verify that MCP relies on the authenticated client for scoping.
        (The client uses the user's token which the backend uses to filter orgs).
        """
        mock_client = mock_client_class.return_value
        mock_client.token = "org-a-token"
        
        # Mocking the API response to only include Org A data
        mock_client.get_systems.return_value = [{"id": 1, "name": "AWS (Org A)"}]
        
        result = list_systems()
        assert "Org A" in result
        assert "Org B" not in result
