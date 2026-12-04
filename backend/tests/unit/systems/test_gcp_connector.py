import json
import pytest
from unittest.mock import MagicMock, patch
from apps.systems.services.connectors.gcp import GCPConnector
from apps.systems.models import SystemUser, SystemAccount, SystemAccess

@pytest.mark.django_db
class TestGCPConnector:
    """
    Tests for Phase 5.2: Live GCP Identity Sync.
    """

    @patch('apps.systems.services.connectors.gcp.service_account.Credentials.from_service_account_info')
    @patch('apps.systems.services.connectors.gcp.iam_admin_v1.IAMClient')
    @patch('googleapiclient.discovery.build')
    def test_sync_success(self, mock_discovery_build, mock_iam_client, mock_creds, system_factory):
        # 1. Setup
        system = system_factory.create(
            name="GCP Project",
            connector_type="GCP",
            credentials=json.dumps({'project_id': 'test-project', 'private_key': 'abc'})
        )
        
        # Mock IAM Client (Service Accounts)
        mock_iam_instance = mock_iam_client.return_value
        mock_sa = MagicMock()
        mock_sa.unique_id = '123'
        mock_sa.email = 'sa@test.iam.gserviceaccount.com'
        mock_sa.display_name = 'Test SA'
        mock_sa.disabled = False
        mock_sa.description = 'Test Description'
        mock_sa.oauth2_client_id = 'oauth-123'
        
        # Avoid MagicMock in raw_data serialization issues
        mock_iam_instance.list_service_accounts.return_value = [mock_sa]
        
        # Mock Discovery Build (Cloud Resource Manager - IAM Policies)
        mock_crm = MagicMock()
        mock_discovery_build.return_value = mock_crm
        mock_crm.projects().getIamPolicy().execute.return_value = {
            'bindings': [
                {
                    'role': 'roles/owner',
                    'members': ['user:alice@test.com', 'serviceAccount:sa@test.iam.gserviceaccount.com']
                }
            ]
        }

        # 2. Act
        connector = GCPConnector(system)
        stats = connector.sync()

        # 3. Assertions
        assert stats['users_synced'] >= 2 # 1 SA + 1 User from Policy
        assert stats['projects_synced'] == 1
        assert SystemAccount.objects.filter(account_id='test-project').exists()
        
        # Verify specific human user from IAM policy
        assert SystemUser.objects.filter(email='alice@test.com', user_type='HUMAN').exists()
        
        # Verify access record
        user = SystemUser.objects.get(email='alice@test.com')
        assert SystemAccess.objects.filter(user=user, resource_id='roles/owner').exists()
