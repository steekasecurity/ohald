"""TDD tests for Slack JIT Interactive Approval Gate (SoD), OAuth CSRF state, and <=250 LOC modules."""

import hashlib
import hmac
import json
from pathlib import Path
import time
from unittest.mock import MagicMock, patch
import uuid

import pytest
from django.core.signing import BadSignature
from django.test import override_settings
from rest_framework.test import APIClient

from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.reviews.models import TemporalAccessGrant
from apps.systems.models import System
from apps.systems.services.oauth_service import OAuthService
from apps.systems.services.slack_bot_service import SlackBotService
from apps.users.models import User


def _signed_slack_headers(secret: str, body_bytes: bytes) -> dict[str, str]:
    ts = str(int(time.time()))
    sig = "v0=" + hmac.new(
        secret.encode("utf-8"),
        f"v0:{ts}:".encode("utf-8") + body_bytes,
        hashlib.sha256,
    ).hexdigest()
    return {
        "HTTP_X_SLACK_REQUEST_TIMESTAMP": ts,
        "HTTP_X_SLACK_SIGNATURE": sig,
    }


@pytest.mark.django_db
class TestJITInteractiveApprovalGate:
    """Ensure JIT requests never self-provision without authorized Slack interactive approval."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)
        self.requester = User.objects.create_user(
            email="dev@corp.example",
            password="StrongDevPassword!123",
            name="Dev Requester",
            role="ANALYST",
            slack_id="U_REQ_1",
            organization_id=self.org_id,
        )
        self.approver = User.objects.create_user(
            email="sec-approver@corp.example",
            password="StrongApproverPass!123",
            name="Sec Approver",
            role="GLOBAL_ADMIN",
            slack_id="U_APP_1",
            organization_id=self.org_id,
        )
        self.aws = System.objects.create(
            name="AWS Prod",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.AWS,
            status=System.SystemStatus.ACTIVE,
            system_owner_slack_id="U_APP_1",
            credentials=json.dumps({"access_key": "AKIA", "secret_key": "SECRET"}),
            config={"region": "us-east-1"},
            organization_id=self.org_id,
        )

    def teardown_method(self) -> None:
        clear_current_organization_id()

    @override_settings(SLACK_SIGNING_SECRET="test_slack_secret_123")
    @patch("apps.reviews.services.llm.intent_parser.IntentParserService.parse_intent")
    @patch("apps.systems.services.slack_service.SlackService.send_message")
    @patch("apps.systems.services.helpdesk.HelpdeskService.create_ticket", return_value="SEC-901")
    @patch("apps.systems.services.connectors.base.BaseConnector.provision_access")
    def test_jit_dm_queues_pending_approval_blocks_self_approve_and_provisions_on_approver_click(
        self,
        mock_provision: MagicMock,
        _mock_ticket: MagicMock,
        _mock_slack_send: MagicMock,
        mock_parse: MagicMock,
    ) -> None:
        mock_parse.return_value = {
            "intent": "REQUEST_ACCESS",
            "target_system": "AWS Prod",
            "requested_role": "PowerUserAccess",
            "justification": "Investigate prod latency",
            "temporal_duration_minutes": 60,
            "guardrail_triggered": False,
            "guardrail_reason": None,
        }
        mock_provision.return_value = {"status": "success"}

        bot = SlackBotService()
        req_res = bot.handle_access_request("U_REQ_1", "Need PowerUserAccess to AWS Prod for 60m")
        assert req_res["status"] == "pending_approval"

        grant = TemporalAccessGrant.objects.get(id=req_res["grant_id"])
        assert grant.status == TemporalAccessGrant.Status.PENDING_APPROVAL
        assert not mock_provision.called

        # Separation of Duties: Requester CANNOT approve their own JIT request!
        with pytest.raises(PermissionError):
            bot.approve_jit_grant(grant.id, "U_REQ_1")
        grant.refresh_from_db()
        assert grant.status == TemporalAccessGrant.Status.PENDING_APPROVAL
        assert not mock_provision.called

        # Authorized approver clicks Slack interactive button (`jit_approve`)
        payload = {
            "type": "block_actions",
            "user": {"id": "U_APP_1"},
            "actions": [{"action_id": "jit_approve", "value": str(grant.id)}],
        }
        api = APIClient()
        from urllib.parse import urlencode

        encoded = urlencode({"payload": json.dumps(payload)}).encode("utf-8")
        headers = _signed_slack_headers("test_slack_secret_123", encoded)
        resp = api.post(
            "/api/webhooks/slack/interactions/",
            data=encoded,
            content_type="application/x-www-form-urlencoded",
            **headers,
        )
        assert resp.status_code == 200

        grant.refresh_from_db()
        assert grant.status == TemporalAccessGrant.Status.ACTIVE
        assert grant.approved_by == self.approver
        assert mock_provision.called

    @patch("apps.systems.services.slack_service.SlackService.send_message")
    def test_jit_deny_marks_grant_denied_without_provisioning(
        self, _mock_send: MagicMock
    ) -> None:
        from datetime import timedelta
        from django.utils import timezone

        grant = TemporalAccessGrant.objects.create(
            user=self.requester,
            system=self.aws,
            access_level="AdministratorAccess",
            justification="Testing",
            expires_at=timezone.now() + timedelta(hours=1),
            status=TemporalAccessGrant.Status.PENDING_APPROVAL,
            organization_id=self.org_id,
        )
        res = SlackBotService().deny_jit_grant(grant.id, "U_APP_1")
        assert res["status"] == "denied"
        grant.refresh_from_db()
        assert grant.status == TemporalAccessGrant.Status.DENIED


@pytest.mark.django_db
class TestOAuthSignedStateAndModularFileSizes:
    """Validate OAuth2 CSRF signed state token and strict <=250 LOC backend rule."""

    def test_oauth_signed_state_roundtrip_and_tamper_rejection(self, system_factory) -> None:
        org_id = uuid.uuid4()
        set_current_organization_id(org_id)
        try:
            sys = system_factory.create(
                name="Zoom Corp",
                connector_type=System.ConnectorType.ZOOM,
                config={"client_id": "zoom_cid"},
                credentials=json.dumps({"client_secret": "zoom_sec"}),
                organization_id=org_id,
            )
            svc = OAuthService()
            auth_url = svc.get_authorization_url(sys.id)
            assert "state=" in auth_url
            state_token = auth_url.split("state=")[1].split("&")[0]
            assert svc.verify_state_token(state_token, sys.id) is True

            with pytest.raises(BadSignature):
                svc.verify_state_token(state_token + "tampered", sys.id)
        finally:
            clear_current_organization_id()

    def test_all_backend_python_modules_under_250_lines(self) -> None:
        backend_root = Path(__file__).resolve().parents[3]
        oversized = []
        for sub in ("apps", "config"):
            for py_file in (backend_root / sub).rglob("*.py"):
                if "migrations" in py_file.parts:
                    continue
                line_count = len(py_file.read_text().splitlines())
                if line_count > 250:
                    oversized.append(f"{py_file.relative_to(backend_root)} ({line_count} lines)")
        assert oversized == [], f"Files exceeding 250-line limit: {oversized}"
