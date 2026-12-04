"""REST-based OAuth2 provider helpers (Atlassian, Zoom, Salesforce, Slack)."""

import json
import secrets

from apps.core.utils.http_safety import safe_http_request
from ..models import System
from .connectors.manifest import ConnectorManifest


class OAuthRestProvidersMixin:
    """Mixin handling standard HTTP OAuth2 providers with signed CSRF state tokens."""

    def _get_atlassian_authorization_url(self, system: System, state: str) -> str:
        config = system.config or {}
        client_id = config.get("client_id")
        scopes = (
            "read:jira-user read:jira-work manage:jira-configuration "
            "read:confluence-content.summary read:confluence-props"
        )
        return (
            f"https://auth.atlassian.com/authorize?audience=api.atlassian.com"
            f"&client_id={client_id}&scope={scopes}&redirect_uri={self.redirect_uri}"
            f"&response_type=code&prompt=consent&state={state}"
        )

    def _handle_atlassian_callback(self, system: System, code: str) -> None:
        config = system.config or {}
        credentials = json.loads(system.credentials)
        response = safe_http_request(
            "post",
            "https://auth.atlassian.com/oauth/token",
            json={
                "grant_type": "authorization_code",
                "client_id": config.get("client_id"),
                "client_secret": credentials.get("client_secret"),
                "code": code,
                "redirect_uri": self.redirect_uri,
            },
            timeout=30,
        )
        response.raise_for_status()
        result = response.json()
        credentials["access_token"] = result["access_token"]
        credentials["refresh_token"] = result.get("refresh_token")
        system.credentials = json.dumps(credentials)
        system.save()

    def _get_zoom_authorization_url(self, system: System, state: str) -> str:
        config = system.config or {}
        client_id = config.get("client_id")
        return (
            f"https://zoom.us/oauth/authorize?response_type=code"
            f"&client_id={client_id}&redirect_uri={self.redirect_uri}&state={state}"
        )

    def _handle_zoom_callback(self, system: System, code: str) -> None:
        config = system.config or {}
        credentials = json.loads(system.credentials)
        response = safe_http_request(
            "post",
            "https://zoom.us/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.redirect_uri,
            },
            auth=(config.get("client_id"), credentials.get("client_secret")),
            timeout=30,
        )
        response.raise_for_status()
        result = response.json()
        credentials["access_token"] = result["access_token"]
        credentials["refresh_token"] = result.get("refresh_token")
        system.credentials = json.dumps(credentials)
        system.save()

    def _get_salesforce_authorization_url(self, system: System, state: str) -> str:
        config = system.config or {}
        client_id = config.get("client_id")
        login_url = ConnectorManifest.validate_safe_url(
            config.get("login_url", "https://login.salesforce.com").rstrip("/"),
            resolve_dns=False,
        )
        return (
            f"{login_url}/services/oauth2/authorize?response_type=code"
            f"&client_id={client_id}&redirect_uri={self.redirect_uri}&state={state}"
        )

    def _handle_salesforce_callback(self, system: System, code: str) -> None:
        config = system.config or {}
        credentials = json.loads(system.credentials)
        login_url = ConnectorManifest.validate_safe_url(
            config.get("login_url", "https://login.salesforce.com").rstrip("/"),
            resolve_dns=False,
        )
        response = safe_http_request(
            "post",
            f"{login_url}/services/oauth2/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": config.get("client_id"),
                "client_secret": credentials.get("client_secret"),
                "redirect_uri": self.redirect_uri,
            },
            timeout=30,
        )
        response.raise_for_status()
        result = response.json()
        credentials["access_token"] = result["access_token"]
        credentials["refresh_token"] = result.get("refresh_token")
        credentials["instance_url"] = result.get("instance_url")
        system.credentials = json.dumps(credentials)
        system.save()

    def _get_slack_authorization_url(self, system: System, state: str) -> str:
        config = system.config or {}
        client_id = config.get("client_id")
        scopes = "users:read users:read.email channels:read groups:read"
        nonce = secrets.token_urlsafe(8)
        return (
            f"https://slack.com/oauth/v2/authorize?client_id={client_id}"
            f"&user_scope={scopes}&redirect_uri={self.redirect_uri}&state={state}&nonce={nonce}"
        )

    def _handle_slack_callback(self, system: System, code: str) -> None:
        config = system.config or {}
        credentials = json.loads(system.credentials)
        response = safe_http_request(
            "post",
            "https://slack.com/api/oauth.v2.access",
            data={
                "client_id": config.get("client_id"),
                "client_secret": credentials.get("client_secret"),
                "code": code,
                "redirect_uri": self.redirect_uri,
            },
            timeout=30,
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            raise ValueError(f"Slack OAuth failed: {result.get('error')}")
        credentials["access_token"] = result["access_token"]
        system.credentials = json.dumps(credentials)
        system.save()
