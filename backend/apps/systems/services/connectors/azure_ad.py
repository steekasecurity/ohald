import json
import logging
from typing import Dict, Any, List
from django.utils import timezone
from apps.core.utils.http_safety import safe_http_request
from apps.systems.models import System, SystemUser, SystemGroup, SystemAccess
from .base import BaseConnector
from .oauth_token_exchange import resolve_entra_access_token

logger = logging.getLogger(__name__)

class AzureADConnector(BaseConnector):
    """Azure AD (Microsoft Entra ID) Connector implementation using Microsoft Graph API."""

    def _get_access_token(self) -> str:
        """Return static access_token or exchange Entra ID client_credentials."""
        return resolve_entra_access_token(self.credentials, self.system.config) or ""

    def test_connection(self) -> bool:
        """
        Test the connection by calling /me or /users in Graph API.
        """
        token = self._get_access_token()
        if not token:
            return False
        
        headers = {'Authorization': f'Bearer {token}'}
        try:
            # We use /users?$top=1 to verify list permissions
            response = safe_http_request('GET', 'https://graph.microsoft.com/v1.0/users?$top=1', headers=headers, timeout=30)
            return response.status_code == 200
        except Exception as e:
            logger.error(f"Azure AD connection test failed for {self.system.name}: {e}")
            return False

    def _validate_credentials(self) -> bool:
        return bool(self._get_access_token())

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        """
        Synchronize Azure AD / Entra ID users and groups via Microsoft Graph.
        """
        token = self._get_access_token()
        stats = {
            "users_synced": 0,
            "groups_synced": 0,
            "access_records_synced": 0
        }

        headers = {'Authorization': f'Bearer {token}'}
        
        try:
            # 1. Sync Users
            # We use $expand=manager to get manager info in one call
            users_url = 'https://graph.microsoft.com/v1.0/users?$expand=manager'
            while users_url:
                response = safe_http_request('GET', users_url, headers=headers, timeout=30)
                response.raise_for_status()
                data = response.json()
                
                for user in data.get('value', []):
                    manager = user.get('manager', {})
                    manager_email = manager.get('mail') or manager.get('userPrincipalName')

                    sys_user, created = SystemUser.objects.update_or_create(
                        system=self.system,
                        user_id=user['id'],
                        defaults={
                            "name": user.get('displayName', user.get('userPrincipalName')),
                            "email": user.get('mail') or user.get('userPrincipalName'),
                            "status": "active" if user.get('accountEnabled', True) else "disabled",
                            "raw_data": {
                                "userPrincipalName": user.get('userPrincipalName'),
                                "jobTitle": user.get('jobTitle'),
                                "officeLocation": user.get('officeLocation'),
                                "manager_email": manager_email
                            }
                        }
                    )
                    stats["users_synced"] += 1
                
                users_url = data.get('@odata.nextLink')

            # 2. Sync Groups
            groups_url = 'https://graph.microsoft.com/v1.0/groups'
            while groups_url:
                response = safe_http_request('GET', groups_url, headers=headers, timeout=30)
                response.raise_for_status()
                data = response.json()
                
                for group in data.get('value', []):
                    sys_group, created = SystemGroup.objects.update_or_create(
                        system=self.system,
                        group_id=group['id'],
                        defaults={
                            "name": group.get('displayName'),
                        }
                    )
                    stats["groups_synced"] += 1
                    
                    # 3. Sync Group Members
                    members_url = f"https://graph.microsoft.com/v1.0/groups/{group['id']}/members"
                    while members_url:
                        m_response = safe_http_request('GET', members_url, headers=headers, timeout=30)
                        m_response.raise_for_status()
                        m_data = m_response.json()
                        
                        for member in m_data.get('value', []):
                            # Ensure it's a user
                            if member.get('@odata.type') == '#microsoft.graph.user':
                                try:
                                    sys_user = SystemUser.objects.get(system=self.system, user_id=member['id'])
                                    sys_group.members.add(sys_user)
                                    
                                    SystemAccess.objects.update_or_create(
                                        user=sys_user,
                                        resource_type='group',
                                        resource_id=group['id'],
                                        defaults={
                                            "access_level": "member"
                                        }
                                    )
                                    stats["access_records_synced"] += 1
                                except SystemUser.DoesNotExist:
                                    pass
                        
                        members_url = m_data.get('@odata.nextLink')

                groups_url = data.get('@odata.nextLink')

            self.system.last_sync = timezone.now()
            self.system.status = System.SystemStatus.ACTIVE
            self.system.save()
            return stats

        except Exception as e:
            logger.error(f"Sync failed for system {self.system.name}: {e}")
            self.system.status = System.SystemStatus.INACTIVE
            self.system.save()
            raise e

    def ingest(self, data: Any, **kwargs: Any) -> Dict[str, Any]:
        raise NotImplementedError("Azure AD connector does not support ingestion.")

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Add Entra ID user to Microsoft Graph security group or re-enable account."""
        token = self._get_access_token()
        if not token:
            return {"status": "failed", "error": "Missing Entra ID access_token"}
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        try:
            if role_or_group == "__ACCOUNT__":
                resp = safe_http_request(
                    "PATCH",
                    f"https://graph.microsoft.com/v1.0/users/{external_id}",
                    headers=headers,
                    json={"accountEnabled": True},
                    timeout=25,
                )
            else:
                grp = SystemGroup.all_objects.filter(
                    system=self.system, name__iexact=role_or_group
                ).first()
                group_id = grp.group_id if grp else role_or_group
                sys_user = SystemUser.all_objects.filter(
                    system=self.system, email__iexact=external_id
                ).first()
                user_obj_id = sys_user.user_id if sys_user else external_id
                resp = safe_http_request(
                    "POST",
                    f"https://graph.microsoft.com/v1.0/groups/{group_id}/members/$ref",
                    headers=headers,
                    json={"@odata.id": f"https://graph.microsoft.com/v1.0/directoryObjects/{user_obj_id}"},
                    timeout=25,
                )
            if resp.status_code in (200, 201, 204):
                return {"status": "success", "external_id": external_id, "role": role_or_group}
            return {"status": "failed", "error": f"Entra Graph HTTP {resp.status_code}"}
        except Exception as exc:
            return {"status": "failed", "error": str(exc)}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Remove Entra ID user from Graph group or disable account (`__ACCOUNT__`)."""
        token = self._get_access_token()
        if not token:
            return {"status": "failed", "error": "Missing Entra ID access_token"}
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        try:
            if role_or_group in ("__ACCOUNT__", "", None):
                resp = safe_http_request(
                    "PATCH",
                    f"https://graph.microsoft.com/v1.0/users/{external_id}",
                    headers=headers,
                    json={"accountEnabled": False},
                    timeout=25,
                )
            else:
                grp = SystemGroup.all_objects.filter(
                    system=self.system, name__iexact=role_or_group
                ).first()
                group_id = grp.group_id if grp else role_or_group
                sys_user = SystemUser.all_objects.filter(
                    system=self.system, email__iexact=external_id
                ).first()
                user_obj_id = sys_user.user_id if sys_user else external_id
                resp = safe_http_request(
                    "DELETE",
                    f"https://graph.microsoft.com/v1.0/groups/{group_id}/members/{user_obj_id}/$ref",
                    headers=headers,
                    timeout=25,
                )
            if resp.status_code in (200, 204):
                return {"status": "success", "external_id": external_id, "role": role_or_group}
            return {"status": "failed", "error": f"Entra Graph HTTP {resp.status_code}"}
        except Exception as exc:
            return {"status": "failed", "error": str(exc)}
