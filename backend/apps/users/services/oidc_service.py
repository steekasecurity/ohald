"""Zero-setup 3-env-var OpenID Connect (OIDC) Discovery SSO service."""

import json
import secrets
from typing import Any, Dict
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.db import transaction

from apps.audit.models import AuditLog
from apps.core.utils.http_safety import SafeHTTPSession
from apps.users.models import User


class OIDCAuthenticationError(ValueError):
    """Raised when OIDC configuration, CSRF state, or upstream token validation fails."""


class OIDCService:
    """Handles OIDC `.well-known/openid-configuration` discovery, CSRF state, and user login."""

    STATE_SALT = "ohlad.oidc.state"
    STATE_MAX_AGE_SECONDS = 600

    def __init__(self) -> None:
        self.session = SafeHTTPSession()
        self.signer = TimestampSigner(salt=self.STATE_SALT)

    @staticmethod
    def get_public_auth_config() -> Dict[str, Any]:
        """Return safe public appliance authentication capabilities for the Login UI."""
        issuer = (getattr(settings, "OIDC_ISSUER_URL", None) or "").strip()
        client_id = (getattr(settings, "OIDC_CLIENT_ID", None) or "").strip()
        client_secret = (getattr(settings, "OIDC_CLIENT_SECRET", None) or "").strip()
        oidc_enabled = bool(issuer and client_id and client_secret)
        provider_name = getattr(settings, "OIDC_PROVIDER_NAME", None) or "Single Sign-On"
        pw_enabled = bool(getattr(settings, "AUTH_PASSWORD_LOGIN_ENABLED", True))
        return {
            "passwordLoginEnabled": pw_enabled,
            "oidcEnabled": oidc_enabled,
            "oidcProviderName": provider_name,
            "mfaAvailable": True,
        }

    def _discover(self) -> Dict[str, Any]:
        issuer = (getattr(settings, "OIDC_ISSUER_URL", None) or "").strip().rstrip("/")
        if not issuer:
            raise OIDCAuthenticationError("OIDC SSO is not configured on this appliance.")
        url = f"{issuer}/.well-known/openid-configuration"
        resp = self.session.get(url, timeout=15)
        if resp.status_code != 200:
            raise OIDCAuthenticationError(f"OIDC discovery failed with HTTP {resp.status_code}.")
        return resp.json()

    def build_authorization_url(self, redirect_uri: str) -> str:
        """Build signed OIDC authorization redirect URL for `redirect_uri`."""
        cfg = self.get_public_auth_config()
        if not cfg["oidcEnabled"]:
            raise OIDCAuthenticationError("OIDC SSO is not enabled.")
        doc = self._discover()
        auth_endpoint = doc.get("authorization_endpoint")
        if not auth_endpoint:
            raise OIDCAuthenticationError("OIDC discovery document missing authorization_endpoint.")

        payload = json.dumps(
            {"nonce": secrets.token_urlsafe(16), "redirect_uri": redirect_uri},
            separators=(",", ":"),
        )
        signed_state = self.signer.sign(payload)
        params = {
            "client_id": settings.OIDC_CLIENT_ID,
            "response_type": "code",
            "scope": "openid email profile",
            "redirect_uri": redirect_uri,
            "state": signed_state,
        }
        return f"{auth_endpoint}?{urlencode(params)}"

    def verify_state(self, state: str, redirect_uri: str) -> Dict[str, Any]:
        """Verify signed OIDC CSRF `state`, enforce single-use nonce, and bind `redirect_uri`."""
        from django.core.cache import cache

        if not state:
            raise OIDCAuthenticationError("Missing OIDC state parameter.")
        try:
            unsigned = self.signer.unsign(state, max_age=self.STATE_MAX_AGE_SECONDS)
            parsed = json.loads(unsigned)
        except (BadSignature, SignatureExpired, ValueError) as exc:
            raise OIDCAuthenticationError("Invalid or expired OIDC state parameter.") from exc

        if parsed.get("redirect_uri") != redirect_uri:
            raise OIDCAuthenticationError("OIDC redirect_uri mismatch.")
        nonce = parsed.get("nonce")
        if not nonce or not cache.add(f"oidc_nonce:{nonce}", 1, timeout=self.STATE_MAX_AGE_SECONDS):
            raise OIDCAuthenticationError("OIDC state nonce already consumed or invalid.")
        return parsed

    @transaction.atomic
    def authenticate_callback(self, code: str, state: str, redirect_uri: str) -> User:
        """Exchange authorization `code`, fetch verified OIDC userinfo, and return active `User`."""
        if not code:
            raise OIDCAuthenticationError("Missing OIDC authorization code.")
        self.verify_state(state, redirect_uri)
        doc = self._discover()
        token_endpoint = doc.get("token_endpoint")
        userinfo_endpoint = doc.get("userinfo_endpoint")
        if not token_endpoint or not userinfo_endpoint:
            raise OIDCAuthenticationError("OIDC discovery document missing token/userinfo endpoints.")

        tok_resp = self.session.post(
            token_endpoint,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": settings.OIDC_CLIENT_ID,
                "client_secret": settings.OIDC_CLIENT_SECRET,
            },
            headers={"Accept": "application/json"},
            timeout=15,
        )
        if tok_resp.status_code != 200:
            raise OIDCAuthenticationError("OIDC token exchange failed.")
        access_token = tok_resp.json().get("access_token")
        if not access_token:
            raise OIDCAuthenticationError("OIDC provider did not return an access_token.")

        ui_resp = self.session.get(
            userinfo_endpoint,
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
            timeout=15,
        )
        if ui_resp.status_code != 200:
            raise OIDCAuthenticationError("OIDC userinfo lookup failed.")
        claims = ui_resp.json()
        email = (claims.get("email") or "").strip().lower()
        verified_claim = claims.get("email_verified")
        if not email or verified_claim is not True:
            raise OIDCAuthenticationError("OIDC identity does not have a verified email address.")

        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            auto_org = getattr(settings, "OIDC_AUTO_PROVISION_ORG_ID", None)
            if not auto_org:
                raise OIDCAuthenticationError(
                    f"No active Ohlad account found for {email}. Contact your administrator."
                )
            default_role = getattr(settings, "OIDC_DEFAULT_ROLE", User.Role.ANALYST)
            user = User.objects.create(
                email=email,
                name=claims.get("name") or email.split("@")[0],
                role=default_role,
                organization_id=auto_org,
                is_active=True,
            )
            user.set_unusable_password()
            user.save()

        if not user.is_active:
            raise OIDCAuthenticationError("Account is disabled.")

        AuditLog.all_objects.create(
            event_type="user.oidc_login",
            actor=user,
            content_type=ContentType.objects.get_for_model(User),
            object_id=str(user.id),
            outcome=AuditLog.Outcome.SUCCESS,
            metadata={"email": user.email, "sub": claims.get("sub")},
            organization_id=user.organization_id,
        )
        return user
