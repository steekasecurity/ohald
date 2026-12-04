import json
import pytest
from unittest.mock import MagicMock, patch
from apps.systems.services.connectors.google_workspace import GoogleWorkspaceConnector
from apps.systems.models import SystemUser, SystemAccess

@pytest.mark.django_db
class TestGoogleWorkspaceConnector:
    """
    Tests for Phase 5.2: Live Google Workspace Sync.
    """

    @patch('apps.systems.services.connectors.google_workspace.service_account.Credentials.from_service_account_info')
    @patch('apps.systems.services.connectors.google_workspace.build')
    def test_sync_success(self, mock_build, mock_creds, system_factory):
        # 1. Setup
        system = system_factory.create(
            name="Google Workspace",
            connector_type="GOOGLE_WORKSPACE",
            credentials=json.dumps({'client_email': 'sa@test.com', 'private_key': 'abc'}),
            config={'subject_email': 'admin@fintech-demo.com'}
        )
        
        mock_service = MagicMock()
        mock_build.return_value = mock_service
        
        # Mock Users
        mock_service.users().list().execute.return_value = {
            'users': [
                {
                    'id': 'gw1',
                    'primaryEmail': 'alice@fintech-demo.com',
                    'name': {'fullName': 'Alice Manager'},
                    'suspended': False
                },
                {
                    'id': 'gw2',
                    'primaryEmail': 'hacker@gmail.com', # External
                    'name': {'fullName': 'Hacker Person'},
                    'suspended': False
                }
            ]
        }
        mock_service.users().list_next.return_value = None
        
        # Mock Groups
        mock_service.groups().list().execute.return_value = {'groups': []}
        mock_service.groups().list_next.return_value = None

        # 2. Act
        connector = GoogleWorkspaceConnector(system)
        stats = connector.sync()

        # 3. Assertions
        assert stats['users_synced'] == 2
        
        # Verify internal user
        alice = SystemUser.objects.get(user_id='gw1')
        assert alice.raw_data['is_external'] is False
        
        # Verify EXTERNAL user detection (Phase 5.2)
        hacker = SystemUser.objects.get(user_id='gw2')
        assert hacker.raw_data['is_external'] is True
