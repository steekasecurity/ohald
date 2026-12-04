import logging
from typing import Dict, Any, List

import boto3
from botocore.exceptions import ClientError

from apps.systems.models import System, SystemUser
from .base import BaseConnector

logger = logging.getLogger(__name__)

class AWSConnector(BaseConnector):
    """
    AWS Connector implementation using boto3.
    Synchronizes IAM users, groups, and access policies using the IdentityRegistryService.
    """

    def __init__(self, system: System):
        super().__init__(system)
        self.access_key = (
            self.credentials.get('access_key')
            or self.credentials.get('aws_access_key_id')
            or self.credentials.get('access_key_id')
        )
        self.secret_key = (
            self.credentials.get('secret_key')
            or self.credentials.get('aws_secret_access_key')
            or self.credentials.get('secret_access_key')
        )
        self.session_token = self.credentials.get('session_token') or self.credentials.get('aws_session_token')
        self.region_name = (
            self.credentials.get('region_name')
            or self.credentials.get('aws_region')
            or (self.system.config or {}).get('region', 'us-east-1')
        )

    def _validate_credentials(self) -> bool:
        """
        Ensure both access_key and secret_key are present (unless ambient creds explicitly allowed).
        """
        if (self.system.config or {}).get('allow_ambient_credentials') is True:
            return True
        return bool(self.access_key and self.secret_key)

    def _get_client(self, service_name: str):
        if not self._validate_credentials():
            raise ValueError("Explicit AWS IAM credentials are required.")
        return boto3.client(
            service_name,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            aws_session_token=self.session_token,
            region_name=self.region_name
        )

    def test_connection(self) -> bool:
        """
        Test the connection by calling get_caller_identity.
        """
        if not self._validate_credentials():
            return False
        
        try:
            sts = self._get_client('sts')
            sts.get_caller_identity()
            return True
        except (ClientError, Exception) as e:
            logger.error(f"AWS connection test failed for {self.system.name}: {e}")
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        """
        Synchronize AWS IAM users, groups, and access across one or more accounts.
        Uses IdentityRegistryService for persistence.
        """
        stats = {
            "users_synced": 0,
            "groups_synced": 0,
            "access_records_synced": 0,
            "accounts_synced": 0
        }

        # 1. Identify Target Accounts
        target_accounts = []
        
        # Check if we should use Organizations to find accounts
        if self.system.config.get('use_organizations', False):
            try:
                org_client = self._get_client('organizations')
                paginator = org_client.get_paginator('list_accounts')
                for page in paginator.paginate():
                    for acc in page['Accounts']:
                        if acc['Status'] == 'ACTIVE':
                            target_accounts.append({
                                'Id': acc['Id'],
                                'Name': acc['Name'],
                                'Arn': acc['Arn']
                            })
            except Exception as e:
                logger.warning(f"Failed to list organization accounts for {self.system.name}: {e}")
        
        # Fallback to current account if no accounts found or not using Organizations
        if not target_accounts:
            sts = self._get_client('sts')
            caller_identity = sts.get_caller_identity()
            target_accounts.append({
                'Id': caller_identity.get('Account'),
                'Name': self.system.name, # Fallback name
                'Arn': caller_identity.get('Arn')
            })

        for acc_info in target_accounts:
            account_id = acc_info['Id']
            
            # Register SystemAccount via Registry
            sys_account = self.registry.register_account(
                system=self.system,
                account_id=account_id,
                name=acc_info['Name'],
                metadata={"arn": acc_info.get('Arn')}
            )
            stats["accounts_synced"] += 1

            try:
                iam = self._get_client('iam')
                groups_paginator = iam.get_paginator('list_groups')
                group_names = [] 

                for page in groups_paginator.paginate():
                    for group in page['Groups']:
                        group_names.append(group['GroupName'])
                        stats["groups_synced"] += 1

                # 3. Sync Users
                users_paginator = iam.get_paginator('list_users')
                for page in users_paginator.paginate():
                    for user in page['Users']:
                        user_name = user['UserName']
                        user_id = user['UserId']
                        arn = user['Arn']

                        # Heuristic for service account detection
                        user_type = SystemUser.UserType.HUMAN
                        if user_name.lower().startswith('svc-') or '-' in user_name and any(p in user_name.lower() for p in ['bot', 'app', 'service', 'task']):
                            user_type = SystemUser.UserType.SERVICE_ACCOUNT

                        # Determine accurate Last Activity
                        last_login = user.get('PasswordLastUsed')
                        try:
                            keys = iam.list_access_keys(UserName=user_name)
                            for key in keys.get('AccessKeyMetadata', []):
                                key_last_used = iam.get_access_key_last_used(AccessKeyId=key['AccessKeyId'])
                                usage_date = key_last_used.get('AccessKeyLastUsed', {}).get('LastUsedDate')
                                if usage_date and (not last_login or usage_date > last_login):
                                    last_login = usage_date
                        except Exception: pass

                        # Register User via Registry
                        sys_user = self.registry.register_user(
                            system=self.system,
                            account=sys_account,
                            user_id=arn, # ARNs are globally unique
                            name=user_name,
                            email=user_name, # IAM users don't have a native email field, using username
                            user_type=user_type,
                            status="active",
                            last_login=last_login,
                            raw_data={"arn": arn, "create_date": str(user['CreateDate'])}
                        )
                        stats["users_synced"] += 1

                        # 4. Sync Policies (Access)
                        try:
                            for policy_page in iam.get_paginator('list_attached_user_policies').paginate(UserName=user_name):
                                for policy in policy_page['AttachedPolicies']:
                                    policy_arn = policy['PolicyArn']
                                    actions = self._get_policy_actions(iam, policy_arn)
                                    
                                    # Register Access via Registry
                                    self.registry.register_access(
                                        user=sys_user,
                                        account=sys_account,
                                        resource_type='policy',
                                        resource_id=policy_arn,
                                        access_level="attached_managed",
                                        entitlements=actions,
                                        metadata={"policy_name": policy['PolicyName']}
                                    )
                                    stats["access_records_synced"] += 1
                        except Exception as e:
                            logger.warning(f"Failed to sync policies for user {user_name}: {e}")

            except Exception as e:
                logger.error(f"Failed to sync IAM data for account {account_id}: {e}")

        return stats

    def _get_policy_actions(self, iam_client, policy_arn: str) -> List[str]:
        """Fetch IAM policy document and return sorted Allow actions."""
        try:
            policy = iam_client.get_policy(PolicyArn=policy_arn)
            version_id = policy['Policy']['DefaultVersionId']
            version = iam_client.get_policy_version(PolicyArn=policy_arn, VersionId=version_id)
            statements = version['PolicyVersion']['Document'].get('Statement', [])
            if isinstance(statements, dict):
                statements = [statements]
            actions: List[str] = []
            for stmt in statements:
                if stmt.get('Effect') == 'Allow':
                    act = stmt.get('Action', [])
                    actions.extend([act] if isinstance(act, str) else act)
            return sorted(set(actions))
        except Exception as e:
            logger.warning(f"Failed to fetch actions for policy {policy_arn}: {e}")
            return []

    def discover(self) -> List[Dict[str, Any]]:
        """List all accounts in the AWS Organization when credentials permit."""
        discovered = []
        try:
            org_client = self._get_client('organizations')
            for page in org_client.get_paginator('list_accounts').paginate():
                for acc in page['Accounts']:
                    discovered.append({
                        'name': acc['Name'],
                        'external_id': acc['Id'],
                        'type': 'AWS_ACCOUNT',
                        'status': acc['Status'],
                    })
            return discovered
        except Exception as e:
            logger.warning(f"AWS Discovery failed for {self.system.name}: {e}")
            return []

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Delegate AWS IAM group membership or policy attachment to AWSDeprovisioningProvider."""
        from apps.reviews.services.deprovisioning.providers.aws import AWSDeprovisioningProvider

        provider = AWSDeprovisioningProvider(self.system.config or {}, self.credentials)
        return provider.provision_access(external_id, role_or_group)

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Delegate AWS IAM key deactivation and group detachment to AWSDeprovisioningProvider."""
        from apps.reviews.services.deprovisioning.providers.aws import AWSDeprovisioningProvider

        provider = AWSDeprovisioningProvider(self.system.config or {}, self.credentials)
        return provider.revoke_access(external_id, role_or_group)
