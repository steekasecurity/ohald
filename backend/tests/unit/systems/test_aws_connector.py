import json
import pytest
from django.utils import timezone
from unittest.mock import MagicMock, patch
from apps.systems.services.connectors.aws import AWSConnector
from apps.systems.models import SystemUser, SystemAccount

@pytest.mark.django_db
class TestAWSConnector:
    """
    Tests for Phase 5.1: Live AWS IAM Sync.
    """

    @patch('apps.systems.services.connectors.aws.boto3.client')
    def test_sync_success(self, mock_boto_client, system_factory):
        # 1. Setup
        system = system_factory.create(
            name="AWS Production",
            connector_type="AWS",
            credentials=json.dumps({'access_key': 'abc', 'secret_key': 'xyz'})
        )
        
        # Mock STS (Caller Identity)
        mock_sts = MagicMock()
        mock_sts.get_caller_identity.return_value = {'Account': '123456789012', 'Arn': 'arn:aws:sts::123:root'}
        
        # Mock IAM (Users)
        mock_iam = MagicMock()
        
        # Mock Paginators
        mock_groups_paginator = MagicMock()
        mock_groups_paginator.paginate.return_value = [{'Groups': []}]
        
        mock_users_paginator = MagicMock()
        mock_users_paginator.paginate.return_value = [{'Users': [{
            'UserName': 'alice-admin',
            'UserId': 'AID123',
            'Arn': 'arn:aws:iam::123:user/alice-admin',
            'CreateDate': timezone.now(), # datetime expected
            'PasswordLastUsed': timezone.now()
        }]}]
        
        mock_policies_paginator = MagicMock()
        mock_policies_paginator.paginate.return_value = [{'AttachedPolicies': [{'PolicyArn': 'arn:aws:iam::aws:policy/AdministratorAccess', 'PolicyName': 'AdministratorAccess'}]}]

        def get_paginator(operation_name):
            if operation_name == 'list_groups': return mock_groups_paginator
            if operation_name == 'list_users': return mock_users_paginator
            if operation_name == 'list_attached_user_policies': return mock_policies_paginator
            return MagicMock()
        
        mock_iam.get_paginator.side_effect = get_paginator
        
        # Mock IAM Policy Document
        mock_iam.get_policy.return_value = {'Policy': {'DefaultVersionId': 'v1'}}
        mock_iam.get_policy_version.return_value = {
            'PolicyVersion': {
                'Document': {
                    'Statement': [{'Effect': 'Allow', 'Action': '*'}]
                }
            }
        }
        mock_iam.list_access_keys.return_value = {'AccessKeyMetadata': []}
        
        # Routing boto3 clients
        def side_effect(service, **kwargs):
            if service == 'sts': return mock_sts
            if service == 'iam': return mock_iam
            return MagicMock()
        
        mock_boto_client.side_effect = side_effect

        # 2. Act
        connector = AWSConnector(system)
        stats = connector.sync()

        # 3. Assertions
        assert stats['users_synced'] == 1
        assert stats['accounts_synced'] == 1
        assert SystemAccount.objects.filter(account_id='123456789012').exists()
        
        user = SystemUser.objects.get(user_id='arn:aws:iam::123:user/alice-admin')
        assert user.name == 'alice-admin'
        assert user.user_type == 'HUMAN'
