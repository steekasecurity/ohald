import pytest
from unittest.mock import patch, MagicMock
from apps.systems.services.sync_service import SyncService
from apps.systems.models import SystemUser
from tests.factories import SystemFactory, SystemAccountFactory

@pytest.mark.django_db
class TestConnectorFlows:

    @patch('apps.systems.services.connectors.aws.boto3')
    def test_aws_sync_flow(self, mock_boto3):
        system = SystemFactory(
            type='SAAS',
            connector_type='AWS',
            credentials='{"aws_access_key_id": "k", "aws_secret_access_key": "s"}',
        )

        mock_sts = MagicMock()
        mock_sts.get_caller_identity.return_value = {
            'Account': '123456789012',
            'Arn': 'arn:aws:iam::123456789012:root',
        }
        mock_iam = MagicMock()

        def get_paginator_side_effect(op_name):
            p = MagicMock()
            if op_name == 'list_groups':
                p.paginate.return_value = [{'Groups': []}]
            elif op_name == 'list_users':
                p.paginate.return_value = [{
                    'Users': [{
                        'UserId': 'u1',
                        'UserName': 'user1',
                        'Arn': 'arn:1',
                        'CreateDate': '2025-01-01T00:00:00Z',
                        'PasswordLastUsed': None,
                    }]
                }]
            else:
                p.paginate.return_value = []
            return p

        mock_iam.get_paginator.side_effect = get_paginator_side_effect
        mock_iam.list_attached_user_policies.return_value = {'AttachedPolicies': []}
        mock_iam.list_groups_for_user.return_value = {'Groups': []}
        mock_iam.list_access_keys.return_value = {'AccessKeyMetadata': []}
        mock_iam.list_user_tags.return_value = {'Tags': []}

        mock_org = MagicMock()
        mock_org.get_paginator.return_value.paginate.return_value = []

        def client_side_effect(service_name, **kwargs):
            if service_name == 'sts':
                return mock_sts
            if service_name == 'iam':
                return mock_iam
            return mock_org

        mock_boto3.client.side_effect = client_side_effect

        service = SyncService()
        service.sync_system(system.id)

        assert SystemUser.objects.filter(system=system, user_id='arn:1').exists()
        user = SystemUser.objects.get(user_id='arn:1')
        assert user.name == 'user1'

    @patch('apps.systems.services.connectors.gcp.service_account.Credentials.from_service_account_info')
    @patch('apps.systems.services.connectors.gcp.iam_admin_v1.IAMClient')
    @patch('googleapiclient.discovery.build')
    def test_gcp_sync_flow(self, mock_build, mock_iam_client_cls, mock_creds):
        system = SystemFactory(type='SAAS', connector_type='GCP', credentials='{"project_id": "my-project"}')

        mock_creds.return_value = MagicMock()
        mock_sa = MagicMock()
        mock_sa.unique_id = 'sa1'
        mock_sa.email = 'sa@proj.iam.gserviceaccount.com'
        mock_sa.display_name = 'SA 1'
        mock_sa.disabled = False
        mock_sa.description = 'Test SA'
        mock_sa.oauth2_client_id = 'client-123'
        mock_iam_client_cls.return_value.list_service_accounts.return_value = [mock_sa]

        crm = MagicMock()
        crm.projects().getIamPolicy.return_value.execute.return_value = {'bindings': []}
        crm.projects().list.return_value.execute.return_value = {'projects': []}
        crm.projects().list_next.return_value = None
        mock_build.return_value = crm

        SystemAccountFactory(system=system, account_id='my-project')

        service = SyncService()
        service.sync_system(system.id)

        assert SystemUser.objects.filter(system=system, user_id='sa1').exists()
        user = SystemUser.objects.get(user_id='sa1')
        assert user.email == 'sa@proj.iam.gserviceaccount.com'
