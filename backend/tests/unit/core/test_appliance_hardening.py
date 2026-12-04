"""Unit and integration tests for Phase 2 Appliance Hardening."""

import uuid
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.conf import settings
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.core.context import get_current_organization_id, set_deny_all_context
from apps.reviews.models import TemporalAccessGrant
from apps.reviews.services.ai_review_service import AiReviewService
from apps.reviews.tasks import auto_expire_access_grants
from apps.systems.models import System
from apps.systems.services.llm_vision_service import LLMVisionService
from apps.users.models import DeviceCode, User


@pytest.mark.django_db
class TestApplianceHealthAndSettings:
    """Verify container health probes, settings modularization, and history tracking."""

    def test_liveness_probe_unauthenticated(self) -> None:
        client = APIClient()
        response = client.get("/api/health/live/")
        assert response.status_code == 200
        assert response.data["status"] == "alive"

    @patch("apps.core.views.check_redis_connection", return_value=True)
    def test_readiness_probe_healthy(self, mock_redis: MagicMock) -> None:
        client = APIClient()
        response = client.get("/api/health/ready/")
        assert response.status_code == 200
        assert response.data["status"] == "ready"
        assert response.data["checks"]["database"] == "ok"
        assert response.data["checks"]["redis"] == "ok"

    @patch("apps.core.views.check_redis_connection", return_value=False)
    def test_readiness_probe_degraded_when_redis_down(self, mock_redis: MagicMock) -> None:
        client = APIClient()
        response = client.get("/api/health/ready/")
        assert response.status_code == 503
        assert response.data["status"] == "degraded"
        assert response.data["checks"]["redis"] == "error"

    def test_settings_include_celery_beat_whitenoise_and_history_middleware(self) -> None:
        assert "whitenoise.middleware.WhiteNoiseMiddleware" in settings.MIDDLEWARE
        assert "simple_history.middleware.HistoryRequestMiddleware" in settings.MIDDLEWARE
        assert "auto-expire-access-grants-every-60s" in settings.CELERY_BEAT_SCHEDULE
        assert settings.CELERY_BEAT_SCHEDULE["auto-expire-access-grants-every-60s"]["schedule"] == 60.0
        assert "process-review-schedules-every-900s" in settings.CELERY_BEAT_SCHEDULE
        assert hasattr(settings, "AI_PROVIDER")

    def test_device_code_has_simple_history(self) -> None:
        code = DeviceCode.objects.create(
            device_code="dev-123",
            user_code="ABCD-1234",
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        assert code.history.count() == 1


@pytest.mark.django_db
class TestAirGappedAndNoFakeData:
    """Verify AI_PROVIDER='none' and Vertex failures never fabricate fake users."""

    @override_settings(AI_PROVIDER="none")
    def test_vision_service_never_fabricates_fake_users_when_disabled(self) -> None:
        service = LLMVisionService()
        img_res = service.extract_users_from_images([b"raw_png_bytes"])
        assert img_res["users"] == []
        assert img_res["metadata"]["ai_disabled"] is True

        # Deterministic regex fallback extracts real emails from text blocks without AI
        txt_res = service.extract_users_from_text("Jane Doe <jane.doe@corp.example> - Admin\nbob@corp.example")
        emails = [u["email"] for u in txt_res]
        assert "jane.doe@corp.example" in emails
        assert "bob@corp.example" in emails
        assert "alice@example.com" not in emails

    @override_settings(AI_PROVIDER="gemini")
    @patch("apps.systems.services.llm_vision_service.GenerativeModel")
    @patch("apps.systems.services.llm_vision_service.vertexai.init")
    def test_vision_service_exception_returns_empty_not_fake_alice_bob(
        self, mock_init: MagicMock, mock_model_cls: MagicMock
    ) -> None:
        mock_model_cls.return_value.generate_content.side_effect = RuntimeError("Vertex quota exceeded")
        service = LLMVisionService()
        res = service.extract_users_from_images([b"img"])
        assert res["users"] == []
        assert "error" in res["metadata"]

    @override_settings(AI_PROVIDER="none")
    @patch("apps.reviews.services.ai_review_service.VertexGEMINIReviewer")
    def test_ai_review_service_skips_vertex_when_ai_provider_none(
        self, mock_vertex_cls: MagicMock, campaign_factory, system_factory, user_factory
    ) -> None:
        org_id = uuid.uuid4()
        campaign = campaign_factory.create(organization_id=org_id)
        system = system_factory.create(organization_id=org_id, name="GitHub")
        user_factory.create(email="leaver@corp.example", organization_id=org_id)

        service = AiReviewService()
        service.conduct_access_review(
            campaign.id,
            system.id,
            [{"email": "leaver@corp.example", "role": "Admin"}],
            [{"email": "leaver@corp.example", "status": "terminated"}],
        )
        mock_vertex_cls.return_value.generate_recommendations.assert_not_called()
        assert campaign.recommendation_set.count() == 1
        assert campaign.recommendation_set.first().ai_action == "REVOKE"


@pytest.mark.django_db
class TestMultiTenantWorkerGrantExpiration:
    """Verify Celery auto_expire_access_grants works across tenants even under deny_all or isolated contexts."""

    @patch("apps.reviews.tasks.SlackBotService")
    @patch("apps.reviews.tasks.ConnectorFactory.get_connector")
    def test_auto_expire_grants_across_multiple_orgs_and_audits(
        self, mock_get_connector: MagicMock, mock_bot: MagicMock
    ) -> None:
        org_a = uuid.uuid4()
        org_b = uuid.uuid4()

        user_a = User.objects.create_user(
            email="jit-a@corp.example",
            password="StrongJitPassword!123",
            name="JIT A",
            role="ANALYST",
            organization_id=org_a,
        )
        user_b = User.objects.create_user(
            email="jit-b@corp.example",
            password="StrongJitPassword!123",
            name="JIT B",
            role="ANALYST",
            organization_id=org_b,
        )
        sys_a = System.all_objects.create(
            name="AWS Prod A",
            type="SAAS",
            connector_type="AWS",
            status="ACTIVE",
            organization_id=org_a,
        )
        sys_b = System.all_objects.create(
            name="AWS Prod B",
            type="SAAS",
            connector_type="AWS",
            status="ACTIVE",
            organization_id=org_b,
        )

        past = timezone.now() - timedelta(minutes=5)
        grant_a = TemporalAccessGrant.all_objects.create(
            user=user_a,
            system=sys_a,
            access_level="PowerUser",
            justification="Prod incident",
            expires_at=past,
            status=TemporalAccessGrant.Status.ACTIVE,
            organization_id=org_a,
        )
        grant_b = TemporalAccessGrant.all_objects.create(
            user=user_b,
            system=sys_b,
            access_level="ReadOnly",
            justification="Log check",
            expires_at=past,
            status=TemporalAccessGrant.Status.ACTIVE,
            organization_id=org_b,
        )

        mock_connector = MagicMock()
        mock_connector.revoke_access.return_value = {"status": "success"}
        mock_get_connector.return_value = mock_connector

        # Simulate hostile/stale deny_all context before worker starts
        set_deny_all_context(True)

        revoked_count = auto_expire_access_grants()

        assert revoked_count == 2
        grant_a.refresh_from_db()
        grant_b.refresh_from_db()
        assert grant_a.status == TemporalAccessGrant.Status.EXPIRED
        assert grant_b.status == TemporalAccessGrant.Status.EXPIRED
        assert get_current_organization_id() is None
        assert AuditLog.all_objects.filter(event_type="jit_access.expired", organization_id=org_a).exists()
        assert AuditLog.all_objects.filter(event_type="jit_access.expired", organization_id=org_b).exists()
