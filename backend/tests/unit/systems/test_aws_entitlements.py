import pytest
import json
from unittest.mock import MagicMock, ANY
from apps.systems.services.connectors.aws import AWSConnector
from apps.systems.models import System, SystemUser, SystemAccess, SystemAccount

@pytest.fixture
def aws_system(db):
    return System.objects.create(
        name="AWS Test",
        type=System.SystemType.SAAS,
        connector_type=System.ConnectorType.AWS,
        credentials=json.dumps({"access_key": "test", "secret_key": "test"}),
        status=System.SystemStatus.ACTIVE
    )

class TestAWSEntitlements:
    def test_sync_with_entitlements(self, aws_system, mock_boto3):
        mock_iam = MagicMock()
        mock_sts = MagicMock()
        
        def client_side_effect(service_name, **kwargs):
            if service_name == 'iam': return mock_iam
            if service_name == 'sts': return mock_sts
            return MagicMock()
            
        mock_boto3['client'].side_effect = client_side_effect

        # Mock STS response
        mock_sts.get_caller_identity.return_value = {'Account': '123456789012', 'Arn': 'arn:aws:iam::123456789012:user/test'}
        
        # Mock IAM Users
        mock_paginator_users = MagicMock()
        mock_paginator_users.paginate.return_value = [
            {'Users': [{'UserName': 'alice', 'UserId': 'u1', 'Arn': 'arn:aws:iam::123456789012:user/alice', 'CreateDate': '2023-01-01'}]}
        ]
        
        # Mock Attached Policies
        mock_paginator_policies = MagicMock()
        mock_paginator_policies.paginate.return_value = [
            {'AttachedPolicies': [{'PolicyName': 'S3ReadOnly', 'PolicyArn': 'arn:aws:iam::aws:policy/AmazonS3ReadOnlyAccess'}]}
        ]
        
        def get_paginator_specific(op, **kwargs):
            if op == 'list_users': return mock_paginator_users
            if op == 'list_attached_user_policies': return mock_paginator_policies
            return MagicMock(paginate=MagicMock(return_value=[]))
        
        mock_iam.get_paginator.side_effect = get_paginator_specific

        # Mock Policy Document
        mock_iam.get_policy.return_value = {
            'Policy': {'DefaultVersionId': 'v1'}
        }
        mock_iam.get_policy_version.return_value = {
            'PolicyVersion': {
                'Document': {
                    'Statement': [
                        {'Effect': 'Allow', 'Action': ['s3:Get*', 's3:List*'], 'Resource': '*'}
                    ]
                }
            }
        }

        connector = AWSConnector(aws_system)
        stats = connector.sync()
        
        assert stats['access_records_synced'] == 1
        access = SystemAccess.objects.get(user__name='alice', resource_type='policy')
        assert 's3:Get*' in access.entitlements
        assert 's3:List*' in access.entitlements
        assert access.metadata['policy_name'] == 'S3ReadOnly'
