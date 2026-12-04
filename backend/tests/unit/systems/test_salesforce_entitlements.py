import pytest
import json
from unittest.mock import MagicMock, patch
from apps.systems.services.connectors.salesforce import SalesforceConnector
from apps.systems.models import System, SystemUser, SystemAccess, SystemAccount

@pytest.fixture
def sf_system(db):
    return System.objects.create(
        name="Salesforce Test",
        type=System.SystemType.SAAS,
        connector_type=System.ConnectorType.SALESFORCE,
        credentials=json.dumps({"access_token": "test-token", "instance_url": "https://test.salesforce.com"}),
        status=System.SystemStatus.ACTIVE
    )

class TestSalesforceEntitlements:
    @patch('apps.systems.services.connectors.salesforce.requests.get')
    def test_sync_with_entitlements(self, mock_get, sf_system):
        # Mock User Query
        mock_user_response = MagicMock()
        mock_user_response.status_code = 200
        mock_user_response.json.return_value = {
            'records': [
                {'Id': 'u1', 'Name': 'Alice', 'Email': 'alice@example.com', 'IsActive': True, 'LastLoginDate': None, 'Profile': {'Name': 'Standard User'}}
            ]
        }
        
        # Mock PermissionSetAssignment Query
        mock_perm_response = MagicMock()
        mock_perm_response.status_code = 200
        mock_perm_response.json.return_value = {
            'records': [
                {
                    'Id': 'a1', 
                    'AssigneeId': 'u1', 
                    'PermissionSet': {'Id': 'ps1', 'Label': 'Sales Manager', 'Name': 'Sales_Manager'}
                }
            ]
        }
        
        # Mock ObjectPermissions Query
        mock_obj_perm_response = MagicMock()
        mock_obj_perm_response.status_code = 200
        mock_obj_perm_response.json.return_value = {
            'records': [
                {'SobjectType': 'Account', 'PermissionsRead': True, 'PermissionsCreate': True, 'PermissionsEdit': False, 'PermissionsDelete': False},
                {'SobjectType': 'Opportunity', 'PermissionsRead': True, 'PermissionsCreate': True, 'PermissionsEdit': True, 'PermissionsDelete': False}
            ]
        }
        
        mock_get.side_effect = [mock_user_response, mock_perm_response, mock_obj_perm_response]

        connector = SalesforceConnector(sf_system)
        stats = connector.sync()
        
        assert stats['access_records_synced'] >= 1
        access = SystemAccess.objects.get(user__user_id='u1', resource_type='permission_set')
        assert 'Account: Read, Create' in access.entitlements
        assert 'Opportunity: Read, Create, Edit' in access.entitlements
        assert access.metadata['permission_set_name'] == 'Sales_Manager'
