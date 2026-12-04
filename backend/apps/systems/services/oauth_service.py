"""OAuth2 authorization and token exchange service with signed CSRF state verification."""

import json
import secrets
from typing import Optional

from django.conf import settings
from django.core.signing import BadSignature, TimestampSigner
from google_auth_oauthlib.flow import Flow
import msal

from ..models import System
from .oauth_rest_providers import OAuthRestProvidersMixin


class OAuthService(OAuthRestProvidersMixin):
    """Service handling OAuth2 authorization redirects, CSRF state, and token callbacks."""

    STATE_SALT = "ohlad.oauth.state"

    @property
    def redirect_uri(self) -> str:
        """Return configured OAuth callback URI."""
        return getattr(
            settings,
            "OAUTH_REDIRECT_URI",
            "http://localhost:8000/api/systems/oauth/callback/",
        )

    def generate_state_token(self, system_id: int) -> str:
        """Generate a cryptographically signed, timestamped OAuth2 CSRF state token."""
        signer = TimestampSigner(salt=self.STATE_SALT)
        payload = f"{system_id}:{secrets.token_urlsafe(12)}"
        return signer.sign(payload)

    def verify_state_token(
        self, state: str, expected_system_id: Optional[int] = None, max_age: int = 600
    ) -> bool:
        """Verify signed OAuth2 CSRF state token age and optional system_id binding."""
        signer = TimestampSigner(salt=self.STATE_SALT)
        unsigned = signer.unsign(state, max_age=max_age)
        bound_system_id = unsigned.split(":", 1)[0]
        if expected_system_id is not None and str(expected_system_id) != bound_system_id:
            raise BadSignature("OAuth state token system_id mismatch.")
        return True

    def _resolve_provider(self, system: System) -> str:
        if system.connector_type and system.connector_type != System.ConnectorType.DISCONNECTED:
            return system.connector_type.upper()
        return (system.type or "").upper()

    def get_authorization_url(self, system_id: int) -> Optional[str]:
        """Generate the initial redirect URL for the OAuth2 flow with signed CSRF state."""
        system = System.objects.get(id=system_id)
        provider = self._resolve_provider(system)
        state = self.generate_state_token(system.id)

        if provider == System.ConnectorType.AZURE_AD:
            return self._get_azure_ad_authorization_url(system, state)
        if provider == System.ConnectorType.GOOGLE_WORKSPACE:
            return self._get_google_authorization_url(system, state)
        if provider == System.ConnectorType.ATLASSIAN:
            return self._get_atlassian_authorization_url(system, state)
        if provider == System.ConnectorType.ZOOM:
            return self._get_zoom_authorization_url(system, state)
        if provider == System.ConnectorType.SALESFORCE:
            return self._get_salesforce_authorization_url(system, state)
        if provider == System.ConnectorType.SLACK:
            return self._get_slack_authorization_url(system, state)
        return None

    def handle_callback(
        self, system_id: int, code: str, state: Optional[str] = None
    ) -> None:
        """Verify mandatory signed CSRF state token, exchange code for token, and persist encrypted."""
        if not state:
            raise BadSignature("Missing required OAuth CSRF state parameter.")
        self.verify_state_token(state, expected_system_id=system_id)
        system = System.objects.get(id=system_id)
        provider = self._resolve_provider(system)

        if provider == System.ConnectorType.AZURE_AD:
            self._handle_azure_ad_callback(system, code)
        elif provider == System.ConnectorType.GOOGLE_WORKSPACE:
            self._handle_google_callback(system, code)
        elif provider == System.ConnectorType.ATLASSIAN:
            self._handle_atlassian_callback(system, code)
        elif provider == System.ConnectorType.ZOOM:
            self._handle_zoom_callback(system, code)
        elif provider == System.ConnectorType.SALESFORCE:
            self._handle_salesforce_callback(system, code)
        elif provider == System.ConnectorType.SLACK:
            self._handle_slack_callback(system, code)

    def _get_azure_ad_authorization_url(self, system: System, state: str) -> str:
        config = system.config or {}
        authority = f"https://login.microsoftonline.com/{config.get('tenant_id')}"
        credentials = json.loads(system.credentials)
        app = msal.ConfidentialClientApplication(
            client_id=config.get("client_id"),
            authority=authority,
            client_credential=credentials.get("client_secret"),
        )
        return app.get_authorization_request_url(
            ["https://graph.microsoft.com/.default"],
            redirect_uri=self.redirect_uri,
            state=state,
        )

    def _handle_azure_ad_callback(self, system: System, code: str) -> None:
        config = system.config or {}
        authority = f"https://login.microsoftonline.com/{config.get('tenant_id')}"
        credentials = json.loads(system.credentials)
        app = msal.ConfidentialClientApplication(
            client_id=config.get("client_id"),
            authority=authority,
            client_credential=credentials.get("client_secret"),
        )
        result = app.acquire_token_by_authorization_code(
            code,
            scopes=["https://graph.microsoft.com/.default"],
            redirect_uri=self.redirect_uri,
        )
        credentials["access_token"] = result["access_token"]
        credentials["refresh_token"] = result.get("refresh_token")
        credentials["token_expiry"] = result["expires_in"]
        system.credentials = json.dumps(credentials)
        system.save()

    def _get_google_authorization_url(self, system: System, state: str) -> str:
        config = system.config or {}
        credentials = json.loads(system.credentials)
        scopes = [
            "https://www.googleapis.com/auth/admin.directory.user.readonly",
            "https://www.googleapis.com/auth/admin.directory.group.readonly",
        ]
        flow = Flow.from_client_secrets_file(None, scopes=scopes, redirect_uri=self.redirect_uri)
        flow.client_config["client_id"] = config.get("client_id")
        flow.client_config["client_secret"] = credentials.get("client_secret")
        auth_url, _ = flow.authorization_url(prompt="consent", state=state)
        return auth_url

    def _handle_google_callback(self, system: System, code: str) -> None:
        config = system.config or {}
        credentials = json.loads(system.credentials)
        scopes = [
            "https://www.googleapis.com/auth/admin.directory.user.readonly",
            "https://www.googleapis.com/auth/admin.directory.group.readonly",
        ]
        flow = Flow.from_client_secrets_file(None, scopes=scopes, redirect_uri=self.redirect_uri)
        flow.client_config["client_id"] = config.get("client_id")
        flow.client_config["client_secret"] = credentials.get("client_secret")
        flow.fetch_token(code=code)
        credentials["access_token"] = flow.credentials.token
        credentials["refresh_token"] = flow.credentials.refresh_token
        credentials["token_expiry"] = flow.credentials.expiry
        system.credentials = json.dumps(credentials)
        system.save()
