import pytest
from unittest.mock import patch, MagicMock
from apps.systems.services.oauth_service import OAuthService
from ..factories import SystemFactory

import json

@pytest.mark.django_db
class TestOAuthService:

    @patch('apps.systems.services.oauth_service.msal')
    def test_get_azure_ad_authorization_url(self, mock_msal):
        system = SystemFactory(type='azure_ad', config={'tenant_id': 'test_tenant', 'client_id': 'test_client'}, credentials=json.dumps({'client_secret': 'test_secret'}))
        mock_app = MagicMock()
        mock_msal.ConfidentialClientApplication.return_value = mock_app
        mock_app.get_authorization_request_url.return_value = 'https://auth_url'

        service = OAuthService()
        auth_url = service.get_authorization_url(system.id)

        assert auth_url == 'https://auth_url'

    @patch('apps.systems.services.oauth_service.msal')
    def test_handle_azure_ad_callback(self, mock_msal):
        system = SystemFactory(type='azure_ad', config={'tenant_id': 'test_tenant', 'client_id': 'test_client'}, credentials=json.dumps({'client_secret': 'test_secret'}))
        mock_app = MagicMock()
        mock_msal.ConfidentialClientApplication.return_value = mock_app
        mock_app.acquire_token_by_authorization_code.return_value = {
            'access_token': 'test_access_token',
            'refresh_token': 'test_refresh_token',
            'expires_in': 3600
        }

        service = OAuthService()
        service.handle_callback(system.id, 'test_code', state=service.generate_state_token(system.id))

        system.refresh_from_db()
        credentials = json.loads(system.credentials)
        assert credentials['access_token'] == 'test_access_token'

    @patch('apps.systems.services.oauth_service.Flow')
    def test_get_google_authorization_url(self, mock_flow):
        system = SystemFactory(type='google_workspace', config={'client_id': 'test_client'}, credentials=json.dumps({'client_secret': 'test_secret'}))
        mock_flow_instance = MagicMock()
        mock_flow.from_client_secrets_file.return_value = mock_flow_instance
        mock_flow_instance.authorization_url.return_value = ('https://auth_url', 'state')

        service = OAuthService()
        auth_url = service.get_authorization_url(system.id)

        assert auth_url == 'https://auth_url'

    @patch('apps.systems.services.oauth_service.Flow')
    def test_handle_google_callback(self, mock_flow):
        system = SystemFactory(type='google_workspace', config={'client_id': 'test_client'}, credentials=json.dumps({'client_secret': 'test_secret'}))
        mock_flow_instance = MagicMock()
        mock_flow.from_client_secrets_file.return_value = mock_flow_instance
        mock_creds = MagicMock()
        mock_creds.token = 'test_access_token'
        mock_creds.refresh_token = 'test_refresh_token'
        mock_creds.expiry = '2026-01-31T12:00:00Z'
        mock_flow_instance.credentials = mock_creds

        service = OAuthService()
        service.handle_callback(system.id, 'test_code', state=service.generate_state_token(system.id))

        system.refresh_from_db()
        credentials = json.loads(system.credentials)
        assert credentials['access_token'] == 'test_access_token'
