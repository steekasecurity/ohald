"""Unit tests for Appliance TOTP MFA, 3-var OIDC Discovery SSO, and HttpOnly refresh cookies."""

import json
import uuid
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlparse

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.core.models import Organization
from apps.users.models import User
from apps.users.services.totp_service import TOTPService


def _mock_http_json(status_code: int, payload: dict):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.text = json.dumps(payload)
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.django_db
class TestApplianceOIDCTOTPAndCookies:
    """Verify RFC 6238 TOTP MFA, OIDC Discovery SSO, password login disablement, and HttpOnly cookies."""

    def setup_method(self):
        self.org_id = uuid.uuid4()
        self.org = Organization.objects.create(id=self.org_id, name="Acme Appliance Org")
        set_current_organization_id(self.org_id)
        self.admin = User.objects.create_user(
            email="ciso@acme.example",
            password="UltraStrongPassword123!",
            name="CISO Admin",
            role=User.Role.COMPANY_ADMIN,
            organization_id=self.org_id,
        )

    def teardown_method(self):
        clear_current_organization_id()

    def test_totp_enrollment_enforced_mfa_login_and_httponly_cookie_refresh(self):
        client = APIClient()

        # 1. Initial password login before TOTP is enabled sets HttpOnly refresh cookie
        login_res = client.post(
            "/api/users/login/",
            {"email": "ciso@acme.example", "password": "UltraStrongPassword123!"},
            format="json",
        )
        assert login_res.status_code == 200
        assert login_res.data["data"]["requiresMFA"] is False
        access_tok = login_res.data["data"]["token"]
        assert "ohlad_refresh" in login_res.cookies
        assert login_res.cookies["ohlad_refresh"]["httponly"] is True

        # 2. Enroll TOTP via /api/users/totp/setup/ and /api/users/totp/verify/
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_tok}")
        setup_res = client.post("/api/users/totp/setup/", {}, format="json")
        assert setup_res.status_code == 200
        secret = setup_res.data["data"]["secret"]
        assert secret
        assert setup_res.data["data"]["otpauthUri"].startswith("otpauth://totp/")

        valid_code = TOTPService.generate_code(secret)
        verify_res = client.post("/api/users/totp/verify/", {"code": valid_code}, format="json")
        assert verify_res.status_code == 200
        self.admin.refresh_from_db()
        assert self.admin.totp_enabled is True

        # Ensure /api/users/me/ exposes totp_enabled=True and NEVER leaks totp_secret
        me_res = client.get("/api/users/me/")
        assert me_res.status_code == 200
        assert me_res.data["data"]["totp_enabled"] is True
        assert "totp_secret" not in me_res.data["data"]

        # 3. Password login alone MUST now return requiresMFA=True WITHOUT issuing a JWT token!
        unauth_client = APIClient()
        step1 = unauth_client.post(
            "/api/users/login/",
            {"email": "ciso@acme.example", "password": "UltraStrongPassword123!"},
            format="json",
        )
        assert step1.status_code == 200
        assert step1.data["data"]["requiresMFA"] is True
        assert step1.data["data"].get("token") is None

        # Wrong TOTP code rejected
        bad_mfa = unauth_client.post(
            "/api/users/login_mfa/",
            {"email": "ciso@acme.example", "password": "UltraStrongPassword123!", "totpCode": "000000"},
            format="json",
        )
        assert bad_mfa.status_code == 400

        # Valid TOTP code issues JWT + sets HttpOnly refresh cookie
        good_mfa = unauth_client.post(
            "/api/users/login_mfa/",
            {
                "email": "ciso@acme.example",
                "password": "UltraStrongPassword123!",
                "totpCode": TOTPService.generate_code(secret),
            },
            format="json",
        )
        assert good_mfa.status_code == 200
        assert good_mfa.data["data"]["token"]
        assert "ohlad_refresh" in good_mfa.cookies

        # 4. Cookie-backed token refresh works with empty JSON body!
        refresh_res = unauth_client.post("/api/token/refresh/", {}, format="json")
        assert refresh_res.status_code == 200
        assert refresh_res.data["access"]

        # 5. Logout blacklists cookie refresh token and clears cookie
        unauth_client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh_res.data['access']}")
        logout_res = unauth_client.post("/api/users/logout/", {}, format="json")
        assert logout_res.status_code == 204

    @override_settings(
        OIDC_ISSUER_URL="https://accounts.google.com",
        OIDC_CLIENT_ID="ohlad-client-id",
        OIDC_CLIENT_SECRET="ohlad-client-secret",
        OIDC_PROVIDER_NAME="Google Workspace",
        AUTH_PASSWORD_LOGIN_ENABLED=False,
    )
    def test_oidc_discovery_sso_and_password_login_disablement(self, mocker):
        client = APIClient()

        # 1. Public /api/auth/config/ advertises OIDC and passwordLoginEnabled=False
        cfg = client.get("/api/auth/config/")
        assert cfg.status_code == 200
        assert cfg.data["data"]["oidcEnabled"] is True
        assert cfg.data["data"]["passwordLoginEnabled"] is False
        assert cfg.data["data"]["oidcProviderName"] == "Google Workspace"

        # 2. Password login is blocked with 403 when AUTH_PASSWORD_LOGIN_ENABLED=False
        pw_attempt = client.post(
            "/api/users/login/",
            {"email": "ciso@acme.example", "password": "UltraStrongPassword123!"},
            format="json",
        )
        assert pw_attempt.status_code == 403

        # 3. Mock OIDC discovery, token exchange, and userinfo over SafeHTTPSession
        discovery_doc = {
            "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
            "token_endpoint": "https://oauth2.googleapis.com/token",
            "userinfo_endpoint": "https://openidconnect.googleapis.com/v1/userinfo",
        }

        def fake_get(url, headers=None, params=None, timeout=15):
            if "/.well-known/openid-configuration" in url:
                return _mock_http_json(200, discovery_doc)
            if url == "https://openidconnect.googleapis.com/v1/userinfo":
                return _mock_http_json(
                    200,
                    {
                        "sub": "google-uid-999",
                        "email": "ciso@acme.example",
                        "email_verified": True,
                        "name": "CISO Admin",
                    },
                )
            raise AssertionError(f"Unexpected GET {url}")

        def fake_post(url, data=None, headers=None, timeout=15):
            if url == "https://oauth2.googleapis.com/token":
                return _mock_http_json(200, {"access_token": "oidc-access-tok", "id_token": "jwt"})
            raise AssertionError(f"Unexpected POST {url}")

        mocker.patch("apps.core.utils.http_safety.SafeHTTPSession.get", side_effect=fake_get)
        mocker.patch("apps.core.utils.http_safety.SafeHTTPSession.post", side_effect=fake_post)

        auth_res = client.get("/api/auth/oidc/authorize/?redirect_uri=http://localhost:8080/login")
        assert auth_res.status_code == 200
        auth_url = auth_res.data["data"]["authorization_url"]
        state = parse_qs(urlparse(auth_url).query)["state"][0]

        # Forged state MUST fail with 400
        forged_cb = client.post(
            "/api/auth/oidc/callback/",
            {"code": "auth-code-1", "state": "forged-state", "redirect_uri": "http://localhost:8080/login"},
            format="json",
        )
        assert forged_cb.status_code == 400

        # Valid callback issues JWT + HttpOnly refresh cookie + AuditLog
        cb_res = client.post(
            "/api/auth/oidc/callback/",
            {"code": "auth-code-1", "state": state, "redirect_uri": "http://localhost:8080/login"},
            format="json",
        )
        assert cb_res.status_code == 200
        assert cb_res.data["data"]["token"]
        assert "ohlad_refresh" in cb_res.cookies
        assert AuditLog.all_objects.filter(
            organization_id=self.org_id, event_type="user.oidc_login"
        ).exists()
