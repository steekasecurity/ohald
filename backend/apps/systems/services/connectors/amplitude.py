import json
import logging
from typing import Dict, Any, List
from django.utils import timezone
from apps.core.utils.http_safety import safe_http_request
from apps.systems.models import System, SystemUser, SystemGroup, SystemAccess
from .base import BaseConnector

logger = logging.getLogger(__name__)

class AmplitudeConnector(BaseConnector):
    """
    Amplitude Connector implementation.
    Note: Amplitude often uses Basic Auth with API Key/Secret for its data APIs, 
    but for user management, it might use a different scheme. 
    This implementation assumes an API that provides member lists.
    """

    def __init__(self, system: System):
        super().__init__(system)
        try:
            self.credentials = json.loads(self.system.credentials)
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON credentials for system {self.system.name}")
            self.credentials = {}

    def _get_auth(self):
        # Amplitude typically uses API Key and Secret Key for Basic Auth
        return (self.credentials.get('api_key'), self.credentials.get('secret_key'))

    def test_connection(self) -> bool:
        auth = self._get_auth()
        if not auth[0] or not auth[1]:
            return False
        
        try:
            # Example endpoint to verify credentials
            response = safe_http_request('GET', 'https://amplitude.com/api/2/export', auth=auth, params={'start': '20210101T00', 'end': '20210101T01'}, timeout=30)
            # We just check if it's not 401
            return response.status_code != 401
        except Exception as e:
            logger.error(f"Amplitude connection test failed for {self.system.name}: {e}")
            return False

    def _validate_credentials(self) -> bool:
        auth = self._get_auth()
        return bool(auth[0] and auth[1])

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        """
        Synchronize Amplitude organization members via SCIM/User Management endpoint.
        """
        auth = self._get_auth()
        stats = {
            "users_synced": 0,
            "groups_synced": 0,
            "access_records_synced": 0
        }
        org_url = self.system.config.get("members_url")
        if not org_url:
            logger.info(f"No members_url configured for Amplitude system {self.system.name}; skipping user pull.")
            return stats

        response = safe_http_request('GET', org_url, auth=auth, timeout=30)
        response.raise_for_status()
        for user in response.json().get("users", []):
            SystemUser.objects.update_or_create(
                system=self.system,
                user_id=str(user.get("id") or user.get("email")),
                defaults={
                    "name": user.get("name") or user.get("email", ""),
                    "email": user.get("email", ""),
                    "status": "active",
                    "raw_data": user,
                },
            )
            stats["users_synced"] += 1
        return stats

    def ingest(self, data: Any) -> Dict[str, Any]:
        raise NotImplementedError("Amplitude connector does not support ingestion.")
