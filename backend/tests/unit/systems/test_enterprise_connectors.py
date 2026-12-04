import pytest
import json
import requests
from unittest.mock import MagicMock, ANY
from apps.systems.services.connectors.azure_ad import AzureADConnector
from apps.systems.services.connectors.atlassian import AtlassianConnector
from apps.systems.services.connectors.zoom import ZoomConnector
from apps.systems.services.connectors.gong import GongConnector
from apps.systems.services.connectors.salesforce import SalesforceConnector
from apps.systems.models import System, SystemUser, SystemGroup, SystemAccess, SystemAccount

@pytest.fixture
def sf_system(db):
    return System.objects.create(
        name="Salesforce Test",
        type=System.SystemType.SAAS,
        connector_type=System.ConnectorType.SALESFORCE,
        credentials=json.dumps({"access_token": "test_token", "instance_url": "https://test.salesforce.com"}),
        status=System.SystemStatus.ACTIVE
    )

@pytest.fixture
def azure_system(db):
    return System.objects.create(
        name="Azure Test",
        type=System.SystemType.SAAS,
        connector_type=System.ConnectorType.AZURE_AD,
        credentials=json.dumps({"access_token": "test_token"}),
        status=System.SystemStatus.ACTIVE
    )

@pytest.fixture
def atlassian_system(db):
    return System.objects.create(
        name="Atlassian Test",
        type=System.SystemType.SAAS,
        connector_type=System.ConnectorType.ATLASSIAN,
        credentials=json.dumps({"access_token": "test_token"}),
        config={"cloud_id": "test_cloud_id"},
        status=System.SystemStatus.ACTIVE
    )

@pytest.fixture
def zoom_system(db):
    return System.objects.create(
        name="Zoom Test",
        type=System.SystemType.SAAS,
        connector_type=System.ConnectorType.ZOOM,
        credentials=json.dumps({"access_token": "test_token"}),
        status=System.SystemStatus.ACTIVE
    )

@pytest.fixture
def gong_system(db):
    return System.objects.create(
        name="Gong Test",
        type=System.SystemType.SAAS,
        connector_type=System.ConnectorType.GONG,
        credentials=json.dumps({"access_key": "test_key", "access_key_secret": "test_secret"}),
        status=System.SystemStatus.ACTIVE
    )

class TestAzureADConnector:
    def test_sync_success(self, azure_system, mock_requests):
        # Mock Users Response with manager expansion
        mock_users_resp = MagicMock()
        mock_users_resp.status_code = 200
        mock_users_resp.json.return_value = {
            'value': [{
                'id': 'u1', 
                'displayName': 'Alice', 
                'userPrincipalName': 'alice@example.com', 
                'accountEnabled': True,
                'manager': {'mail': 'manager@example.com'}
            }],
            '@odata.nextLink': None
        }
        
        # ... (Rest of setup) ...
        mock_requests['get'].side_effect = [mock_users_resp, MagicMock(json=lambda: {'value': []}), MagicMock(json=lambda: {'value': []})]
        
        connector = AzureADConnector(azure_system)
        stats = connector.sync()
        
        assert stats['users_synced'] == 1
        user = SystemUser.objects.get(system=azure_system, user_id='u1')
        assert user.raw_data['manager_email'] == 'manager@example.com'

class TestAtlassianConnector:
    def test_sync_success(self, atlassian_system, mock_requests):
        # Mock Users
        mock_users_resp = MagicMock()
        mock_users_resp.status_code = 200
        mock_users_resp.json.return_value = [
            {'accountId': 'acc1', 'displayName': 'Bob', 'accountType': 'atlassian', 'active': True}
        ]
        
        # Mock Groups
        mock_groups_resp = MagicMock()
        mock_groups_resp.status_code = 200
        mock_groups_resp.json.return_value = {
            'values': [{'groupId': 'grp1', 'name': 'jira-admins'}]
        }
        
        # Mock Group Members
        mock_members_resp = MagicMock()
        mock_members_resp.status_code = 200
        mock_members_resp.json.return_value = {
            'values': [{'accountId': 'acc1'}]
        }
        
        mock_requests['get'].side_effect = [mock_users_resp, mock_groups_resp, mock_members_resp, MagicMock(json=lambda: [])]
        
        connector = AtlassianConnector(atlassian_system)
        stats = connector.sync()
        
        assert stats['users_synced'] == 1
        assert stats['groups_synced'] == 1
        assert SystemUser.objects.filter(system=atlassian_system, user_id='acc1').exists()

class TestZoomConnector:
    def test_sync_success(self, zoom_system, mock_requests):
        # Mock Users
        mock_users_resp = MagicMock()
        mock_users_resp.status_code = 200
        mock_users_resp.json.return_value = {
            'users': [{'id': 'z1', 'email': 'zoom@example.com', 'status': 'active'}]
        }
        
        # Mock Groups
        mock_groups_resp = MagicMock()
        mock_groups_resp.status_code = 200
        mock_groups_resp.json.return_value = {
            'groups': [{'id': 'zg1', 'name': 'Sales'}]
        }
        
        # Mock Group Members
        mock_members_resp = MagicMock()
        mock_members_resp.status_code = 200
        mock_members_resp.json.return_value = {
            'members': [{'id': 'z1'}]
        }
        
        mock_requests['get'].side_effect = [mock_users_resp, mock_groups_resp, mock_members_resp]
        
        connector = ZoomConnector(zoom_system)
        stats = connector.sync()
        
        assert stats['users_synced'] == 1
        assert stats['groups_synced'] == 1
        assert SystemUser.objects.filter(system=zoom_system, user_id='z1').exists()

class TestGongConnector:
    def test_sync_success(self, gong_system, mock_requests):
        mock_users_resp = MagicMock()
        mock_users_resp.status_code = 200
        mock_users_resp.json.return_value = {
            'users': [{'id': 'gong1', 'emailAddress': 'gong@example.com', 'active': True}]
        }
        
        mock_requests['get'].return_value = mock_users_resp
        
        connector = GongConnector(gong_system)
        stats = connector.sync()
        
        assert stats['users_synced'] == 1
        assert SystemUser.objects.filter(system=gong_system, user_id='gong1').exists()

class TestSalesforceConnector:
    def test_sync_success(self, sf_system, mock_requests):
        # Mock Users Query
        mock_users_resp = MagicMock()
        mock_users_resp.status_code = 200
        mock_users_resp.json.return_value = {
            'records': [{
                'Id': 'sf1', 'Name': 'Alice SF', 'Email': 'alice@sf.com', 
                'IsActive': True, 'LastLoginDate': '2023-01-01T00:00:00.000Z',
                'Profile': {'Name': 'System Administrator'},
                'UserRole': {'Name': 'CEO'}
            }]
        }
        
        # Mock Permission Sets
        mock_perms_resp = MagicMock()
        mock_perms_resp.status_code = 200
        mock_perms_resp.json.return_value = {
            'records': [{
                'AssigneeId': 'sf1',
                'PermissionSet': {'Id': 'ps1', 'Label': 'Advanced Permissions', 'Name': 'Advanced_Perms'}
            }]
        }
        
        mock_requests['get'].side_effect = [mock_users_resp, mock_perms_resp]
        
        connector = SalesforceConnector(sf_system)
        stats = connector.sync()
        
        assert stats['users_synced'] == 1
        assert stats['access_records_synced'] == 2 # 1 Profile + 1 PermSet
        assert SystemUser.objects.filter(system=sf_system, user_id='sf1').exists()
        assert SystemGroup.objects.filter(system=sf_system, name='Profile: System Administrator').exists()
        assert SystemGroup.objects.filter(system=sf_system, name='PermSet: Advanced Permissions').exists()

    def test_sync_auth_failure(self, sf_system, mock_requests):
        # Mock 401 Unauthorized
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_requests['get'].side_effect = None
        mock_requests['get'].return_value = mock_resp
        
        connector = SalesforceConnector(sf_system)
        # requests.post(..).raise_for_status() would raise here in sync() 
        # Actually our connector calls raise_for_status()
        mock_resp.raise_for_status.side_effect = requests.exceptions.HTTPError("401 Client Error")
        
        with pytest.raises(requests.exceptions.HTTPError):
            connector.sync()
        
        sf_system.refresh_from_db()
        assert sf_system.status == System.SystemStatus.INACTIVE

    def test_sync_connection_failure(self, sf_system, mock_requests):
        # Mock Connection Timeout
        mock_requests['get'].side_effect = requests.exceptions.ConnectTimeout("Timeout")
        
        connector = SalesforceConnector(sf_system)
        with pytest.raises(requests.exceptions.ConnectTimeout):
            connector.sync()
        
        sf_system.refresh_from_db()
        assert sf_system.status == System.SystemStatus.INACTIVE
