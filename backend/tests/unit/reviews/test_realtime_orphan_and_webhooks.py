"""TDD tests for Workstream C: Orphan Persistence, Entitlement Enrichment, Review APIs & Webhooks."""

import io
import json
from unittest.mock import MagicMock, patch
import uuid
import zipfile

from django.utils import timezone
import pytest
from rest_framework.test import APIClient

from apps.audit.models import Webhook
from apps.audit.services import NotificationService
from apps.core.context import (
    clear_current_organization_id,
    get_current_organization_id,
    set_current_organization_id,
)
from apps.reviews.models import Campaign, PendingDeprovisioning, Recommendation
from apps.systems.models import System, SystemAccess, SystemUser
from apps.users.models import User


@pytest.mark.django_db
class TestRealtimeOrphanReviewsAndWebhooks:
    """Verify orphan findings persist, entitlements enrich reviews, context stays intact, and webhooks fire."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)
        self.analyst = User.objects.create_user(
            email="lead-analyst@corp.example",
            password="StrongAnalystPassword!123",
            name="Lead Analyst",
            role="ANALYST",
            organization_id=self.org_id,
        )
        self.second_analyst = User.objects.create_user(
            email="sec-two@corp.example",
            password="StrongAnalystPassword!123",
            name="Second Analyst",
            role="GLOBAL_ADMIN",
            organization_id=self.org_id,
        )
        self.active_emp = User.objects.create_user(
            email="active.emp@corp.example",
            password="StrongEmpPassword!123",
            name="Active Employee",
            department="Engineering",
            role="EMPLOYEE",
            organization_id=self.org_id,
        )
        self.hris = System.objects.create(
            name="Rippling HRIS",
            type=System.SystemType.HRIS,
            connector_type=System.ConnectorType.HRIS_CSV,
            status=System.SystemStatus.ACTIVE,
            is_system_of_truth=True,
            credentials="{}",
            organization_id=self.org_id,
        )
        SystemUser.objects.create(
            system=self.hris,
            user_id="E-1",
            name="Active Employee",
            email="active.emp@corp.example",
            department="Engineering",
            status="active",
            organization_id=self.org_id,
        )

        self.github = System.objects.create(
            name="GitHub Prod",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GITHUB,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"token": "ghp_tok"}),
            config={"org": "corp", "provisioning_strategy": "DIRECT"},
            organization_id=self.org_id,
        )
        # 1. Matched active employee with elevated SystemAccess entitlement
        matched_su = SystemUser.objects.create(
            system=self.github,
            user_id="gh-active",
            name="Active Employee",
            email="active.emp@corp.example",
            status="active",
            raw_data={"usage_metrics": {"write_actions_count": 0, "read_actions_count": 12}},
            organization_id=self.org_id,
        )
        SystemAccess.objects.create(
            user=matched_su,
            resource_type="org_role",
            resource_id="Org Owner",
            access_level="Admin",
            organization_id=self.org_id,
        )
        # 2. Unmatched ORPHAN contractor NOT in HRIS or User table!
        SystemUser.objects.create(
            system=self.github,
            user_id="gh-shadow-contractor",
            name="Shadow Contractor",
            email="ghost.contractor@external.example",
            role="Maintainer",
            status="active",
            organization_id=self.org_id,
        )

    def teardown_method(self) -> None:
        clear_current_organization_id()

    @patch("apps.systems.services.sync_service.SyncService.sync_system")
    @patch(
        "apps.systems.services.connectors.github.GitHubConnector._execute_direct_revocation",
        return_value={"status": "success"},
    )
    def test_start_review_persists_orphan_enriches_entitlements_preserves_context_and_deprovisions(
        self, mock_gh_rev: MagicMock, _mock_sync: MagicMock
    ) -> None:
        client = APIClient()
        client.force_authenticate(user=self.analyst)

        # 1. Start near-real-time campaign via REST
        resp = client.post(
            "/api/campaigns/start/",
            {"name": "Near-Real-Time GitHub Review", "system_ids": [self.github.id]},
            format="json",
        )
        assert resp.status_code == 201
        camp_id = resp.json()["id"]

        # Verify direct ReviewService.start_review preserves caller org context and works with requester=None
        from apps.reviews.services.review_service import ReviewService

        set_current_organization_id(self.org_id)
        sched_camp = ReviewService().start_review(
            name="Scheduled Background Review",
            system_ids=[self.github.id],
            requester=None,
        )
        assert get_current_organization_id() == self.org_id
        assert sched_camp.organization_id == self.org_id

        # 2. Verify BOTH orphan REVOKE and enriched-entitlement DOWNGRADE persisted!
        recs = list(Recommendation.objects.filter(campaign_id=camp_id))
        assert len(recs) == 2

        orphan_rec = Recommendation.objects.get(
            campaign_id=camp_id, user_email="ghost.contractor@external.example"
        )
        assert orphan_rec.user is None
        assert orphan_rec.ai_action == "REVOKE"
        assert orphan_rec.user_id_external == "gh-shadow-contractor"

        enriched_rec = Recommendation.objects.get(
            campaign_id=camp_id, user=self.active_emp
        )
        # LeastPrivilegeRule saw "Admin" from SystemAccess + 0 write_actions_count -> DOWNGRADE!
        assert enriched_rec.ai_action == "DOWNGRADE"
        assert "Admin" in enriched_rec.access_level

        # 3. Approve enriched_rec via new RecommendationViewSet.approve action
        app_resp = client.post(f"/api/recommendations/{enriched_rec.id}/approve/")
        assert app_resp.status_code == 200
        enriched_rec.refresh_from_db()
        assert enriched_rec.status == "APPROVED_MANUAL"

        # 4. Stage orphan_rec for revocation via RecommendationViewSet.revoke action
        rev_resp = client.post(f"/api/recommendations/{orphan_rec.id}/revoke/")
        assert rev_resp.status_code == 200
        pending = PendingDeprovisioning.objects.get(recommendation=orphan_rec)

        # 5. Approve & execute orphan revocation end-to-end through DeprovisioningExecutionViewSet!
        client_admin = APIClient()
        client_admin.force_authenticate(user=self.second_analyst)
        assert client_admin.post(f"/api/deprovisioning/{pending.id}/approve/").status_code == 200
        assert client_admin.post(f"/api/deprovisioning/{pending.id}/execute/").status_code == 200

        orphan_rec.refresh_from_db()
        assert orphan_rec.status == "DEPROVISIONED"
        mock_gh_rev.assert_called_once_with("gh-shadow-contractor", "__ACCOUNT__")

        # 6. Download ZIP evidence pack (must handle orphan user=None cleanly without AttributeError!)
        pack_resp = client.get(f"/api/campaigns/{camp_id}/download_evidence_pack/")
        assert pack_resp.status_code == 200
        assert pack_resp["Content-Type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(pack_resp.content)) as zf:
            names = zf.namelist()
            assert any(n.endswith(".pdf") for n in names)
            csv_name = next(n for n in names if n.endswith(".csv"))
            csv_body = zf.read(csv_name).decode("utf-8")
            assert "ghost.contractor@external.example" in csv_body

    @patch("apps.systems.services.connectors.manifest.ConnectorManifest.resolve_hostname_ips")
    @patch("apps.core.utils.http_safety.requests.post")
    def test_campaign_schedule_api_and_ssrf_safe_outbound_webhook_dispatch(
        self, mock_post: MagicMock, mock_dns: MagicMock
    ) -> None:
        mock_dns.return_value = ["93.184.216.34"]
        mock_post.return_value = MagicMock(status_code=200)

        Webhook.objects.create(
            url="https://hooks.siem.example/ohlad-events",
            events=["campaign.completed"],
            organization_id=self.org_id,
        )
        # Also create an internal loopback webhook to prove SSRF is blocked safely
        Webhook.objects.create(
            url="http://127.0.0.1:8080/internal-admin",
            events=["campaign.completed"],
            organization_id=self.org_id,
        )

        sent = NotificationService().dispatch_event(
            self.org_id, "campaign.completed", {"campaign_name": "Q4 SOC2"}
        )
        assert sent == 1
        assert mock_post.call_count == 1

        # Verify /api/campaign-schedules/ CRUD works for recurring schedules
        client = APIClient()
        client.force_authenticate(user=self.analyst)
        sched_resp = client.post(
            "/api/campaign-schedules/",
            {
                "name": "Quarterly GitHub Review",
                "frequency": "QUARTERLY",
                "target_systems": [self.github.id],
                "next_run": timezone.now().isoformat(),
                "is_active": True,
            },
            format="json",
        )
        assert sched_resp.status_code == 201
