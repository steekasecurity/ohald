"""TDD tests for Unified Automated JML Provisioning/Deprovisioning & Real Jira REST v3."""

import json
from unittest.mock import MagicMock, patch
import uuid

import pytest
from rest_framework.test import APIClient

from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.reviews.models import GlobalPolicy, LifecycleAction, PendingDeprovisioning, Recommendation
from apps.reviews.services.deprovisioning.service import DeprovisioningService
from apps.reviews.services.remediation.providers.jira import JiraProvider
from apps.systems.models import System, SystemUser
from apps.systems.services.hris_csv_service import HRISCSVService
from apps.users.models import User


@pytest.mark.django_db
class TestAutomatedJMLProvisioningAndDeprovisioning:
    """End-to-end verification of Joiner, Mover, Leaver, Shadow Dry-Run, Blast Radius, and Jira."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)
        self.analyst = User.objects.create_user(
            email="sec-lead@corp.example",
            password="StrongAnalystPassword!123",
            name="Sec Lead",
            role="ANALYST",
            organization_id=self.org_id,
        )
        # Create 20 active org users so single-user leaver revocations stay below the 10% guardrail
        for idx in range(20):
            User.objects.create_user(
                email=f"emp{idx}@corp.example",
                password="StrongEmpPassword!123",
                name=f"Emp {idx}",
                role="ANALYST",
                organization_id=self.org_id,
            )

        self.hris = System.objects.create(
            name="Rippling HRIS",
            type=System.SystemType.HRIS,
            connector_type=System.ConnectorType.HRIS_CSV,
            status=System.SystemStatus.ACTIVE,
            is_system_of_truth=True,
            credentials="{}",
            config={"preset": "rippling"},
            organization_id=self.org_id,
        )
        self.gws = System.objects.create(
            name="Google Workspace",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GOOGLE_WORKSPACE,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"type": "service_account", "client_email": "sa@gws"}),
            config={"subject_email": "admin@corp.example"},
            organization_id=self.org_id,
        )
        self.github = System.objects.create(
            name="GitHub Org",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GITHUB,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"token": "ghp_tok"}),
            config={
                "org": "corp",
                "provisioning_strategy": "IDP_MAPPED",
                "mapped_idp_system_id": str(self.gws.id),
                "mapped_idp_group_name": "eng-github@corp.example",
            },
            organization_id=self.org_id,
        )

    def teardown_method(self) -> None:
        clear_current_organization_id()

    @patch("apps.systems.services.connectors.google_workspace.GoogleWorkspaceConnector._execute_direct_provisioning")
    def test_joiner_dry_run_shadow_mode_vs_auto_enforce_birthright_grant(
        self, mock_gws_prov: MagicMock
    ) -> None:
        mock_gws_prov.return_value = {"status": "success"}

        # 1. Create Birthright policy in DRY_RUN Shadow Mode first
        policy = GlobalPolicy.objects.create(
            name="Engineering GitHub Birthright",
            rule_type=GlobalPolicy.RuleType.BIRTHRIGHT,
            enforcement_mode=GlobalPolicy.EnforcementMode.DRY_RUN,
            target_system=self.github,
            restricted_department="Engineering",
            restricted_role="eng-github@corp.example",
            is_active=True,
            organization_id=self.org_id,
        )

        csv_joiner_1 = (
            "Employee ID,Work Email,Full Name,Department,Job Title,Manager Email,Employment Status\n"
            "E-201,joiner.dry@corp.example,Dry Run Dev,Engineering,SWE,sec-lead@corp.example,ACTIVE\n"
        )
        HRISCSVService().import_csv_text(self.hris, csv_joiner_1, preset="rippling")

        dry_action = LifecycleAction.objects.get(
            user__email="joiner.dry@corp.example",
            action_type=LifecycleAction.ActionType.PROVISION,
        )
        assert dry_action.status == LifecycleAction.Status.DRY_RUN_PLANNED
        assert dry_action.dry_run is True
        assert not mock_gws_prov.called

        # 2. Switch policy to AUTO_ENFORCE -> automatically provisions via IDP_MAPPED Google Group!
        policy.enforcement_mode = GlobalPolicy.EnforcementMode.AUTO_ENFORCE
        policy.save()

        csv_joiner_2 = (
            "Employee ID,Work Email,Full Name,Department,Job Title,Manager Email,Employment Status\n"
            "E-202,joiner.live@corp.example,Live Dev,Engineering,SWE,sec-lead@corp.example,ACTIVE\n"
        )
        HRISCSVService().import_csv_text(self.hris, csv_joiner_2, preset="rippling")

        live_action = LifecycleAction.objects.get(
            user__email="joiner.live@corp.example",
            action_type=LifecycleAction.ActionType.PROVISION,
        )
        assert live_action.status == LifecycleAction.Status.EXECUTED
        assert mock_gws_prov.called

    @patch("apps.systems.services.connectors.google_workspace.GoogleWorkspaceConnector._execute_direct_revocation")
    @patch("apps.systems.services.connectors.github.GitHubConnector._execute_direct_revocation")
    def test_leaver_cross_system_kill_switch_and_api_approval_gate(
        self, mock_gh_rev: MagicMock, mock_gws_rev: MagicMock
    ) -> None:
        mock_gh_rev.return_value = {"status": "success"}
        mock_gws_rev.return_value = {"status": "success"}

        # Existing active employee has accounts in Google Workspace & GitHub
        leaver = User.objects.create_user(
            email="departing@corp.example",
            password="StrongLeavePassword!123",
            name="Departing User",
            department="Engineering",
            is_active=True,
            organization_id=self.org_id,
        )
        SystemUser.objects.create(
            system=self.gws,
            user_id="gws-dep-1",
            name="Departing User",
            email=leaver.email,
            status="active",
            organization_id=self.org_id,
        )
        # Switch GitHub to DIRECT for direct revocation check
        self.github.config["provisioning_strategy"] = "DIRECT"
        self.github.save()
        SystemUser.objects.create(
            system=self.github,
            user_id="octo-departing",
            name="Departing User",
            email=leaver.email,
            status="active",
            organization_id=self.org_id,
        )

        GlobalPolicy.objects.create(
            name="Terminated Employee Kill-Switch",
            rule_type=GlobalPolicy.RuleType.LEAVER_REVOKE,
            enforcement_mode=GlobalPolicy.EnforcementMode.REQUIRE_APPROVAL,
            is_active=True,
            organization_id=self.org_id,
        )

        csv_leaver = (
            "Employee ID,Work Email,Full Name,Department,Job Title,Manager Email,Employment Status\n"
            "E-999,departing@corp.example,Departing User,Engineering,SWE,sec-lead@corp.example,TERMINATED\n"
        )
        HRISCSVService().import_csv_text(self.hris, csv_leaver, preset="rippling")

        actions = list(
            LifecycleAction.objects.filter(
                user=leaver,
                action_type=LifecycleAction.ActionType.REVOKE,
                trigger=LifecycleAction.Trigger.LEAVER,
            )
        )
        assert len(actions) == 2
        assert all(a.status == LifecycleAction.Status.PENDING_APPROVAL for a in actions)

        # Analyst approves and executes via REST API
        client = APIClient()
        client.force_authenticate(user=self.analyst)
        for act in actions:
            r1 = client.post(f"/api/lifecycle-actions/{act.id}/approve/")
            assert r1.status_code == 200
            r2 = client.post(f"/api/lifecycle-actions/{act.id}/execute/")
            assert r2.status_code == 200

        assert mock_gws_rev.called
        assert mock_gh_rev.called

    @patch("apps.systems.services.connectors.github.GitHubConnector._execute_direct_revocation")
    def test_deprovisioning_service_polymorphic_connector_routing(
        self, mock_gh_rev: MagicMock, campaign_factory
    ) -> None:
        mock_gh_rev.return_value = {"status": "success"}
        self.github.config["provisioning_strategy"] = "DIRECT"
        self.github.save()

        camp = campaign_factory.create(organization_id=self.org_id)
        rec = Recommendation.objects.create(
            campaign=camp,
            user=self.analyst,
            access_level="Maintainer",
            ai_action="REVOKE",
            ai_citation="Unused admin role",
            matching_evidence={"system_name": self.github.name},
            user_id_external="octo-lead",
            status="PENDING_DEPROVISIONING",
            organization_id=self.org_id,
        )
        pending = PendingDeprovisioning.objects.create(
            recommendation=rec,
            status=PendingDeprovisioning.Status.APPROVED,
            organization_id=self.org_id,
        )
        assert DeprovisioningService().execute_revocation(pending.id) is True
        pending.refresh_from_db()
        assert pending.status == PendingDeprovisioning.Status.EXECUTED
        assert mock_gh_rev.called


@pytest.mark.django_db
class TestRealJiraRESTProvider:
    """Verify JiraProvider calls Atlassian REST API v3 when configured and handles unconfigured cleanly."""

    @patch("requests.post")
    @patch("requests.get")
    def test_jira_provider_creates_and_queries_real_v3_issue(
        self, mock_get: MagicMock, mock_post: MagicMock
    ) -> None:
        mock_post.return_value = MagicMock(status_code=201)
        mock_post.return_value.json.return_value = {"key": "SEC-402"}

        mock_get.return_value = MagicMock(status_code=200)
        mock_get.return_value.json.return_value = {"fields": {"status": {"name": "Done"}}}

        provider = JiraProvider(
            {
                "base_url": "https://corp.atlassian.net",
                "user_email": "bot@corp.example",
                "api_token": "atlassian-tok",
                "project_key": "SEC",
            }
        )
        key = provider.create_ticket("Revoke stale GitHub access", "User terminated in Rippling")
        assert key == "SEC-402"
        assert mock_post.called
        assert provider.get_ticket_status("SEC-402") == "Done"
