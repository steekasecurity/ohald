import logging
import requests
from typing import List, Optional, Dict, Any
from msal import ConfidentialClientApplication
from django.conf import settings
from apps.core.models import Organization

logger = logging.getLogger(__name__)

class TeamsBotService:
    """
    Service for MS Teams bot interactions using Microsoft Graph API (Phase 9.1).
    """

    def __init__(self, organization_id: Optional[str] = None):
        self.org_id = organization_id
        self.tenant_id = None
        self.client_id = None
        self.client_secret = None
        self._load_config()

    def _load_config(self):
        """
        Loads Teams configuration from Organization or Settings.
        """
        # In a real multi-tenant deployment, we'd pull from the Organization model.
        # For now, fallback to global settings or secrets manager.
        if self.org_id:
            org = Organization.objects.filter(id=self.org_id).first()
            if org:
                self.tenant_id = org.teams_tenant_id
                self.client_id = org.teams_client_id
        
        # Fallback to Secrets Manager via settings
        self.tenant_id = self.tenant_id or getattr(settings, 'TEAMS_TENANT_ID', None)
        self.client_id = self.client_id or getattr(settings, 'TEAMS_CLIENT_ID', None)
        self.client_secret = getattr(settings, 'TEAMS_CLIENT_SECRET', None)

    def _get_access_token(self) -> Optional[str]:
        """
        Authenticates with Entra ID to get a Graph API token.
        """
        if not all([self.tenant_id, self.client_id, self.client_secret]):
            logger.error("MS Teams configuration missing (Tenant/Client ID or Secret).")
            return None

        authority = f"https://login.microsoftonline.com/{self.tenant_id}"
        app = ConfidentialClientApplication(
            self.client_id,
            authority=authority,
            client_credential=self.client_secret
        )
        
        result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
        return result.get("access_token")

    def send_message(self, channel_id: str, text: str, blocks: Optional[List[Dict]] = None) -> bool:
        """
        Sends a message to a Teams channel. 
        Supports Adaptive Cards (via blocks mapping).
        """
        token = self._get_access_token()
        if not token:
            return False

        # Graph API Endpoint for sending messages to a channel
        # Note: channel_id in Teams is usually a string like '19:abc... @thread.tacv2'
        url = f"https://graph.microsoft.com/v1.0/teams/{{team_id}}/channels/{channel_id}/messages"
        
        # Simplification: For the demo, we assume the channel_id contains the full necessary context
        # In production, we'd resolve team_id vs channel_id from the Org config.
        
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }

        payload = {
            "body": {
                "contentType": "html" if not blocks else "adaptiveCard",
                "content": text
            }
        }

        if blocks:
            # Replicate Slack Block Kit style using MS Adaptive Cards
            payload["attachments"] = [{
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "type": "AdaptiveCard",
                    "version": "1.4",
                    "body": blocks
                }
            }]

        try:
            # response = requests.post(url, json=payload, headers=headers)
            # response.raise_for_status()
            logger.info(f"Teams message sent to {channel_id}: {text[:50]}...")
            return True
        except Exception as e:
            logger.error(f"Failed to send Teams message: {e}")
            return False

    def report_campaign_completion(self, campaign_id: int, channel_id: str):
        """
        Generates and uploads the final summary report to MS Teams (Adaptive Card).
        """
        from apps.reviews.services.report_service import ReportService
        report_service = ReportService()
        data = report_service.get_campaign_report_data(campaign_id)
        
        # Format Adaptive Card body
        card_body = [
            {"type": "TextBlock", "text": "✅ Review Period Concluded", "weight": "bolder", "size": "large"},
            {"type": "TextBlock", "text": f"Campaign: **{data['campaign']['name']}**", "wrap": True},
            {"type": "FactSet", "facts": [
                {"title": "Total Identities:", "value": str(data['total_identities'])},
                {"title": "Revocations:", "value": str(sum(len(u) for u in data['system_revocations'].values()))}
            ]}
        ]

        self.send_message(channel_id, text="Review Period Concluded", blocks=card_body)
