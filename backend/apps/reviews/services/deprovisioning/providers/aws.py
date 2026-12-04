"""AWS IAM deprovisioning provider (keys, groups, console LoginProfile, managed & inline policies)."""

import logging
from typing import Any, Dict, Optional

import boto3

from .base import BaseDeprovisioningProvider

logger = logging.getLogger(__name__)


class AWSDeprovisioningProvider(BaseDeprovisioningProvider):
    """Revokes AWS IAM user credentials, console login, policies, and group memberships."""

    def __init__(self, system_config: Dict[str, Any], credentials: Dict[str, Any]) -> None:
        super().__init__(system_config, credentials)
        self.region = (system_config or {}).get("region", "us-east-1")

    def _get_iam_client(self):
        creds = self.credentials or {}
        access_key = (
            creds.get("access_key")
            or creds.get("aws_access_key_id")
            or creds.get("access_key_id")
        )
        secret_key = (
            creds.get("secret_key")
            or creds.get("aws_secret_access_key")
            or creds.get("secret_access_key")
        )
        session_token = creds.get("session_token") or creds.get("aws_session_token")
        if not (access_key and secret_key):
            raise ValueError(
                "Explicit AWS IAM credentials are required (ambient host IAM role fallback is disabled)."
            )
        return boto3.client(
            "iam",
            region_name=self.region,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            aws_session_token=session_token,
        )

    def revoke_access(self, user_id: str, resource_id: Optional[str] = None) -> Dict[str, Any]:
        """Revoke either a specific IAM group/policy or full account access (`__ACCOUNT__`)."""
        user_name = user_id.split("/")[-1] if "/" in user_id else user_id
        results: Dict[str, Any] = {"status": "success", "actions": []}

        try:
            iam = self._get_iam_client()

            # Scoped single-group/policy downgrade if resource_id is a specific entitlement
            if resource_id and resource_id not in ("__ACCOUNT__", "member", "Standard Access"):
                if resource_id.startswith("arn:aws:iam::"):
                    iam.detach_user_policy(UserName=user_name, PolicyArn=resource_id)
                    results["actions"].append(f"Detached Policy: {resource_id}")
                    return results
                iam.remove_user_from_group(GroupName=resource_id, UserName=user_name)
                results["actions"].append(f"Removed from Group: {resource_id}")
                return results

            # Full IAM user offboarding
            try:
                iam.delete_login_profile(UserName=user_name)
                results["actions"].append("Deleted Console LoginProfile")
            except Exception as exc:
                err_code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
                if err_code and err_code != "NoSuchEntity":
                    raise

            keys = iam.list_access_keys(UserName=user_name)
            for key in keys.get("AccessKeyMetadata", []):
                iam.update_access_key(
                    UserName=user_name, AccessKeyId=key["AccessKeyId"], Status="Inactive"
                )
                results["actions"].append(f"Deactivated AccessKey: {key['AccessKeyId']}")

            groups = iam.list_groups_for_user(UserName=user_name)
            for group in groups.get("Groups", []):
                iam.remove_user_from_group(GroupName=group["GroupName"], UserName=user_name)
                results["actions"].append(f"Removed from Group: {group['GroupName']}")

            attached = iam.list_attached_user_policies(UserName=user_name)
            for pol in attached.get("AttachedPolicies", []):
                iam.detach_user_policy(UserName=user_name, PolicyArn=pol["PolicyArn"])
                results["actions"].append(f"Detached Policy: {pol['PolicyArn']}")

            inline = iam.list_user_policies(UserName=user_name)
            for pol_name in inline.get("PolicyNames", []):
                iam.delete_user_policy(UserName=user_name, PolicyName=pol_name)
                results["actions"].append(f"Deleted Inline Policy: {pol_name}")

            return results
        except Exception as exc:
            logger.error("AWS Revocation failed for %s: %s", user_id, exc)
            return {"status": "failed", "error": str(exc)}

    def provision_access(self, user_id: str, resource_id: str) -> Dict[str, Any]:
        """Attach an AWS IAM managed policy ARN or add IAM user to a group."""
        user_name = user_id.split("/")[-1] if "/" in user_id else user_id
        try:
            iam = self._get_iam_client()
            if resource_id.startswith("arn:aws:iam::"):
                iam.attach_user_policy(UserName=user_name, PolicyArn=resource_id)
                return {
                    "status": "success",
                    "actions": [f"Attached Policy: {resource_id}"],
                }
            iam.add_user_to_group(GroupName=resource_id, UserName=user_name)
            return {
                "status": "success",
                "actions": [f"Added to Group: {resource_id}"],
            }
        except Exception as exc:
            logger.error("AWS Provisioning failed for %s: %s", user_id, exc)
            return {"status": "failed", "error": str(exc)}
