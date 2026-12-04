import pytest
import json
from unittest.mock import MagicMock, ANY

from apps.systems.services.connectors.aws import AWSConnector
from apps.systems.services.connectors.google_workspace import GoogleWorkspaceConnector
from apps.systems.services.connectors.gcp import GCPConnector
from apps.systems.models import System, SystemUser, SystemGroup, SystemAccess, SystemAccount

@pytest.fixture
def aws_system(db):
    return System.objects.create(
        name="AWS Test",
        type=System.SystemType.SAAS,
        connector_type=System.ConnectorType.AWS,
        credentials=json.dumps({"access_key": "test", "secret_key": "test"}),
        status=System.SystemStatus.ACTIVE
    )

@pytest.fixture
def gws_system(db):
    return System.objects.create(
        name="GWS Test",
        type=System.SystemType.SAAS,
        connector_type=System.ConnectorType.GOOGLE_WORKSPACE,
        credentials=json.dumps({"type": "service_account", "project_id": "test"}),
        config={"subject_email": "admin@example.com"},
        status=System.SystemStatus.ACTIVE
    )

@pytest.fixture
def gcp_system(db):
    return System.objects.create(
        name="GCP Test",
        type=System.SystemType.SAAS,
        connector_type=System.ConnectorType.GCP,
        credentials=json.dumps({"type": "service_account", "project_id": "test-project"}),
        status=System.SystemStatus.ACTIVE
    )

class TestAWSConnector:
    def test_sync_success(self, aws_system, mock_boto3):
        mock_iam = MagicMock()
        mock_sts = MagicMock()
        mock_org = MagicMock()
        
        def client_side_effect(service_name, **kwargs):
            if service_name == 'iam': return mock_iam
            if service_name == 'sts': return mock_sts
            if service_name == 'organizations': return mock_org
            return MagicMock()
            
        mock_boto3['client'].side_effect = client_side_effect

        # Mock STS response
        mock_sts.get_caller_identity.return_value = {'Account': '123456789012', 'Arn': 'arn:aws:iam::123456789012:user/test'}
        
        # Mock Organizations
        aws_system.config = {"use_organizations": True}
        aws_system.save()
        mock_paginator_org = MagicMock()
        mock_org.get_paginator.return_value = mock_paginator_org
        mock_paginator_org.paginate.return_value = [
            {'Accounts': [{'Id': '111', 'Name': 'Prod', 'Arn': 'arn:111', 'Status': 'ACTIVE'}]}
        ]

        # Paginators
        mock_iam.get_paginator.side_effect = lambda op: MagicMock(paginate=MagicMock(return_value=[]))
        
        # Mock IAM Users for one account
        mock_paginator_users = MagicMock()
        mock_paginator_users.paginate.return_value = [
            {'Users': [{'UserName': 'alice', 'UserId': 'u1', 'Arn': 'arn:aws:iam::111:user/alice', 'CreateDate': '2023-01-01'}]}
        ]
        
        def get_paginator_specific(op):
            if op == 'list_users': return mock_paginator_users
            return MagicMock(paginate=MagicMock(return_value=[]))
        
        mock_iam.get_paginator.side_effect = get_paginator_specific

        connector = AWSConnector(aws_system)
        stats = connector.sync()
        
        assert stats['users_synced'] == 1
        assert stats['accounts_synced'] == 1
        assert SystemAccount.objects.filter(system=aws_system, account_id='111').exists()
        assert SystemUser.objects.filter(system=aws_system, user_id='arn:aws:iam::111:user/alice').exists()

    def test_test_connection(self, aws_system, mock_boto3):
        mock_sts = MagicMock()
        mock_boto3['client'].return_value = mock_sts
        
        connector = AWSConnector(aws_system)
        assert connector.test_connection() is True
        mock_sts.get_caller_identity.assert_called_once()

class TestGoogleWorkspaceConnector:
    def test_sync_success(self, gws_system, mock_google_api):
        mock_service = mock_google_api['build'].return_value
        
        # Mock Users
        mock_users = mock_service.users.return_value
        mock_users.list.return_value.execute.return_value = {
            'users': [{
                'id': 'u1', 
                'primaryEmail': 'alice@example.com', 
                'name': {'fullName': 'Alice'},
                'relations': [{'type': 'manager', 'value': 'manager@example.com'}],
                'orgUnitPath': '/Engineering'
            }]
        }
        mock_users.list_next.return_value = None
        
        # Mock Groups execution
        mock_service.groups.return_value.list.return_value.execute.return_value = {
            'groups': [{'id': 'g1', 'email': 'admins@example.com'}]
        }
        mock_service.groups.return_value.list_next.return_value = None
        
        # Mock Members execution
        mock_service.members.return_value.list.return_value.execute.return_value = {
            'members': [{'id': 'u1', 'type': 'USER', 'role': 'MEMBER'}]
        }
        mock_service.members.return_value.list_next.return_value = None
        
        connector = GoogleWorkspaceConnector(gws_system)
        stats = connector.sync()
        
        assert stats['users_synced'] == 1
        assert stats['groups_synced'] == 1
        assert stats['access_records_synced'] == 1
        
        user = SystemUser.objects.get(system=gws_system, user_id='u1')
        assert user.raw_data['manager_email'] == 'manager@example.com'
        assert user.raw_data['orgUnitPath'] == '/Engineering'
        assert SystemGroup.objects.filter(system=gws_system, group_id='g1').exists()
        
        group = SystemGroup.objects.get(group_id='g1')
        assert group.members.filter(id=user.id).exists()

    def test_test_connection(self, gws_system, mock_google_api):
        mock_service = mock_google_api['build'].return_value
        
        connector = GoogleWorkspaceConnector(gws_system)
        assert connector.test_connection() is True
        mock_service.users.return_value.list.assert_called_once()

class TestGCPConnector:
    def test_sync_success(self, gcp_system, mocker, mock_google_api):
        # We also mock iam_admin_v1 which is a direct client, not discovery build
        mock_client_cls = mocker.patch('apps.systems.services.connectors.gcp.iam_admin_v1.IAMClient')
        mock_client = mock_client_cls.return_value
        
        # Mock list_service_accounts
        mock_sa = MagicMock()
        mock_sa.unique_id = 'sa1'
        mock_sa.email = 'service-account@test-project.iam.gserviceaccount.com'
        mock_sa.display_name = 'Service Account'
        mock_sa.disabled = False
        mock_sa.name = 'projects/test-project/serviceAccounts/service-account@test-project.iam.gserviceaccount.com'
        mock_sa.description = 'Test Description'
        mock_sa.oauth2_client_id = 'client-id-123'
        
        mock_client.list_service_accounts.return_value = [mock_sa]
        
        connector = GCPConnector(gcp_system)
        stats = connector.sync()
        
        assert stats['users_synced'] == 1
        
        # User ID is globally unique in SA sync now
        assert SystemUser.objects.filter(system=gcp_system, user_id='sa1').exists()

    def test_test_connection(self, gcp_system, mocker, mock_google_api):
        mock_client_cls = mocker.patch('apps.systems.services.connectors.gcp.iam_admin_v1.IAMClient')
        mock_client = mock_client_cls.return_value
        
        connector = GCPConnector(gcp_system)
        assert connector.test_connection() is True
        mock_client.list_service_accounts.assert_called_once()
