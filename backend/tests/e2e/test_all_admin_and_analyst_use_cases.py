"""End-to-end backend REST, RBAC, and CLI test suite for every Admin and Analyst use case."""

import io
import zipfile

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.audit.models import AuditLog, DriftAlert, Webhook
from apps.core.models import Organization
from apps.reviews.models import Campaign, PendingDeprovisioning, Recommendation
from apps.systems.models import ExtractionVerification, System, SystemUser
from apps.users.models import DeviceCode, User
from apps.users.services.totp_service import TOTPService


def _auth_client(email: str, password: str = "OhladDemo!2026") -> tuple[APIClient, dict]:
    """Authenticate via real `/api/users/login/` and attach Bearer JWT."""
    client = APIClient()
    resp = client.post("/api/users/login/", {"email": email, "password": password}, format="json")
    assert resp.status_code == 200, resp.content
    body = resp.json()["data"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {body['token']}")
    return client, body


@pytest.fixture(scope="module")
def seeded_demo(django_db_setup, django_db_blocker):
    """Seed realistic enterprise demo tenant once per module via `bootstrap_demo`."""
    with django_db_blocker.unblock():
        call_command("bootstrap_demo")
        return Organization.objects.get(name="Steeka Security Demo Org")


@pytest.mark.django_db
class TestAllAdminAndAnalystUseCasesE2E:
    """Full-lifecycle verification of Administrator and Security Analyst workflows."""

    def test_uc1_auth_totp_mfa_self_profile_and_cli_device_code(self, seeded_demo):
        """Verify login, self-profile update, TOTP enroll/login/admin-reset, and CLI device auth."""
        analyst_client, login_data = _auth_client("analyst@steekasecurity.demo")
        assert login_data["user"]["role"] == "ANALYST"

        # Self-service profile update (ignores privilege escalation fields)
        patch_me = analyst_client.patch(
            "/api/users/me/",
            {
                "name": "Samira Chen-Updated",
                "title": "Principal Governance Analyst",
                "role": "GLOBAL_ADMIN",
            },
            format="json",
        )
        assert patch_me.status_code == 200
        assert patch_me.json()["data"]["name"] == "Samira Chen-Updated"
        assert patch_me.json()["data"]["role"] == "ANALYST"

        # TOTP MFA setup + verification + MFA login
        setup_resp = analyst_client.post("/api/users/totp/setup/", format="json")
        assert setup_resp.status_code == 200
        secret = setup_resp.json()["data"]["secret"]
        code = TOTPService.generate_code(secret)

        verify_resp = analyst_client.post("/api/users/totp/verify/", {"code": code}, format="json")
        assert verify_resp.status_code == 200
        verify_body = verify_resp.json().get("data", verify_resp.json())
        assert verify_body["totp_enabled"] is True

        # Standard login now requires second factor
        step1 = APIClient().post(
            "/api/users/login/",
            {"email": "analyst@steekasecurity.demo", "password": "OhladDemo!2026"},
            format="json",
        )
        assert step1.status_code == 200
        assert step1.json()["data"]["requiresMFA"] is True

        step2 = APIClient().post(
            "/api/users/login_mfa/",
            {
                "email": "analyst@steekasecurity.demo",
                "password": "OhladDemo!2026",
                "totpCode": TOTPService.generate_code(secret),
            },
            format="json",
        )
        assert step2.status_code == 200
        assert "token" in step2.json()["data"]

        # Admin resets Analyst MFA via self-service Team & Users endpoint
        admin_client, _ = _auth_client("admin@steekasecurity.demo")
        analyst_user = User.objects.get(email="analyst@steekasecurity.demo")
        reset_resp = admin_client.post(f"/api/users/{analyst_user.id}/reset_mfa/")
        assert reset_resp.status_code == 200
        analyst_user.refresh_from_db()
        assert analyst_user.totp_enabled is False

        # CLI Device Code initiation, browser verification, and CLI token polling
        dev_init = APIClient().post("/api/auth/device/authorize/", format="json")
        assert dev_init.status_code in (200, 201)
        dev_init_body = dev_init.json().get("data", dev_init.json())
        user_code = dev_init_body["user_code"]
        device_code = dev_init_body["device_code"]

        dev_verify = analyst_client.post(
            "/api/auth/device/verify/", {"user_code": user_code}, format="json"
        )
        assert dev_verify.status_code == 200

        dev_token = APIClient().post(
            "/api/auth/device/token/", {"device_code": device_code}, format="json"
        )
        assert dev_token.status_code == 200
        dev_token_body = dev_token.json().get("data", dev_token.json())
        assert "access" in dev_token_body

    def test_uc2_admin_team_and_organization_management_and_rbac_boundaries(self, seeded_demo):
        """Verify Admin user CRUD, org settings update, and strict Analyst RBAC boundaries."""
        admin_client, _ = _auth_client("admin@steekasecurity.demo")
        analyst_client, _ = _auth_client("analyst@steekasecurity.demo")

        # Analyst cannot create users or systems
        forbidden_user = analyst_client.post(
            "/api/users/",
            {"email": "rogue@steekasecurity.demo", "name": "Rogue", "role": "COMPANY_ADMIN"},
            format="json",
        )
        assert forbidden_user.status_code == 403

        forbidden_sys = analyst_client.post(
            "/api/systems/",
            {"name": "Rogue Sys", "type": "SAAS", "connector_type": "DISCONNECTED"},
            format="json",
        )
        assert forbidden_sys.status_code == 403

        # Admin invites new Security Analyst, toggles active status, and updates Org channels
        created_user = admin_client.post(
            "/api/users/",
            {
                "email": "new.analyst@steekasecurity.demo",
                "name": "Morgan Security",
                "role": "ANALYST",
                "department": "Security",
                "title": "IAM Analyst",
                "password": "AnalystLogin!2026",
                "is_active": True,
            },
            format="json",
        )
        assert created_user.status_code == 201
        uid = created_user.json()["id"]

        deact = admin_client.patch(f"/api/users/{uid}/", {"is_active": False}, format="json")
        assert deact.status_code == 200
        assert deact.json()["is_active"] is False

        org_list = admin_client.get("/api/organizations/")
        assert org_list.status_code == 200
        org_id = org_list.json()[0]["id"]

        org_patch = admin_client.patch(
            f"/api/organizations/{org_id}/",
            {
                "slack_notification_channel": "#iam-governance",
                "teams_notification_channel": "IAM Alerts",
            },
            format="json",
        )
        assert org_patch.status_code == 200
        assert org_patch.json()["slack_notification_channel"] == "#iam-governance"

    def test_uc3_disconnected_system_slack_owner_offline_sync_and_manual_roster_upload(
        self, seeded_demo
    ):
        """Verify Disconnected App setup with Slack owner, offline Slack ping, and CSV/text upload."""
        admin_client, _ = _auth_client("admin@steekasecurity.demo")
        analyst_client, _ = _auth_client("analyst@steekasecurity.demo")

        create_disc = admin_client.post(
            "/api/systems/",
            {
                "name": "Netsuite Finance Disconnected",
                "type": "SAAS",
                "connector_type": "DISCONNECTED",
                "status": "ACTIVE",
                "credentials": "{}",
                "config": {},
                "system_owner_email": "priya.nair@steekasecurity.demo",
                "system_owner_slack_id": "#finance-approvals",
            },
            format="json",
        )
        assert create_disc.status_code == 201
        sys_id = create_disc.json()["id"]
        assert create_disc.json()["system_owner_email"] == "priya.nair@steekasecurity.demo"

        # Request Slack List succeeds cleanly even when SLACK_BOT_TOKEN is unset
        slack_req = analyst_client.post(f"/api/systems/{sys_id}/request_slack_sync/")
        assert slack_req.status_code == 200

        # Analyst uploads manual CSV roster into Verification Queue, then approves it
        stage_resp = analyst_client.post(
            f"/api/systems/{sys_id}/submit_manual_evidence/",
            {
                "csv_text": (
                    "email,name,role\n"
                    "priya.nair@steekasecurity.demo,Priya Nair,Finance Admin\n"
                    "ghost.vendor@external-billing.io,Ghost Vendor,SuperAdmin\n"
                ),
                "auto_approve": False,
            },
            format="json",
        )
        assert stage_resp.status_code == 201
        verif_id = stage_resp.json()["verification_id"]
        assert ExtractionVerification.objects.get(id=verif_id).status == "PENDING"

        approve_verif = analyst_client.post(f"/api/verifications/{verif_id}/approve/")
        assert approve_verif.status_code == 200
        assert SystemUser.objects.filter(system_id=sys_id).count() == 2

    def test_uc4_connector_studio_rest_hris_csv_webhook_and_jml_lifecycle(self, seeded_demo):
        """Verify Declarative REST Studio, HRIS CSV import, Identity Webhook, and JML execution."""
        admin_client, _ = _auth_client("admin@steekasecurity.demo")
        analyst_client, _ = _auth_client("analyst@steekasecurity.demo")

        studio_resp = admin_client.post(
            "/api/systems/generate_connector/",
            {
                "system_name": "Linear Issue Tracker",
                "base_url": "https://api.linear.example.com",
                "auth_type": "bearer",
                "auth_config": {"type": "bearer"},
                "sample_user_json": {
                    "users": [{"id": "lin_1", "email": "maya.patel@steekasecurity.demo", "role": "Admin"}]
                },
                "create_system": True,
                "credentials": {"api_token": "lin_secret_token"},
            },
            format="json",
        )
        assert studio_resp.status_code in (200, 201)
        assert System.objects.filter(name="Linear Issue Tracker").exists()

        # HRIS CSV import
        hris = System.objects.get(connector_type=System.ConnectorType.HRIS_CSV)
        csv_resp = admin_client.post(
            f"/api/systems/{hris.id}/import_hris_csv/",
            {
                "preset": "rippling",
                "csv_text": (
                    "Work Email,Full Name,Department,Job Title,Employment Status\n"
                    "new.joiner@steekasecurity.demo,Riley Joiner,Engineering,Backend Engineer,Active\n"
                ),
            },
            format="json",
        )
        assert csv_resp.status_code == 200
        assert csv_resp.json()["rows_processed"] == 1

        # Identity Webhook simulation (nested Google Workspace Admin SDK format)
        gws = System.objects.get(connector_type=System.ConnectorType.GOOGLE_WORKSPACE)
        sim_resp = admin_client.post(
            f"/api/webhooks/identity/{gws.id}/simulate/",
            {
                "kind": "admin#reports#activity",
                "events": [
                    {
                        "type": "USER_SETTINGS",
                        "name": "SUSPEND_USER",
                        "parameters": [
                            {"name": "USER_EMAIL", "value": "jordan.lee@steekasecurity.demo"},
                            {"name": "FULL_NAME", "value": "Jordan Lee"},
                            {"name": "DEPARTMENT", "value": "Engineering"},
                        ],
                    }
                ],
            },
            format="json",
        )
        assert sim_resp.status_code == 200
        assert sim_resp.json()["email"] == "jordan.lee@steekasecurity.demo"

        # Analyst approves and executes a pending JML LifecycleAction + reconciles tickets
        jml_list = analyst_client.get("/api/lifecycle-actions/").json()
        pending_jml = next(
            a for a in jml_list if a["status"] in ("PENDING_APPROVAL", "PLANNED_DRY_RUN")
        )
        assert analyst_client.post(f"/api/lifecycle-actions/{pending_jml['id']}/approve/").status_code == 200
        assert analyst_client.post(f"/api/lifecycle-actions/{pending_jml['id']}/execute/").status_code == 200
        assert analyst_client.post("/api/lifecycle-actions/reconcile_tickets/").status_code == 200

    def test_uc5_specialized_onboarding_salesforce_zoom_and_workspace_aliases(self, seeded_demo):
        """Verify Salesforce clone, Zoom Phone DID assignment, and Google Workspace aliases."""
        admin_client, _ = _auth_client("admin@steekasecurity.demo")
        analyst_client, _ = _auth_client("analyst@steekasecurity.demo")

        sf = System.objects.get(connector_type=System.ConnectorType.SALESFORCE)
        zoom = System.objects.get(connector_type=System.ConnectorType.ZOOM)
        gws = System.objects.get(connector_type=System.ConnectorType.GOOGLE_WORKSPACE)

        # Analyst can discover & dry-run Salesforce clone, Admin executes live clone
        disc = analyst_client.get(
            f"/api/systems/{sf.id}/discover_salesforce_user/",
            {"source_user": "template.ae@steekasecurity.demo"},
        )
        assert disc.status_code == 200
        assert disc.json()["source_user"]["email"] == "template.ae@steekasecurity.demo"

        sf_dry = analyst_client.post(
            f"/api/systems/{sf.id}/clone_salesforce_user/",
            {
                "source_user": "template.ae@steekasecurity.demo",
                "target_email": "newhire.ae@steekasecurity.demo",
                "dry_run": True,
            },
            format="json",
        )
        assert sf_dry.status_code == 200

        sf_live = admin_client.post(
            f"/api/systems/{sf.id}/clone_salesforce_user/",
            {
                "source_user": "template.ae@steekasecurity.demo",
                "target_email": "newhire.ae@steekasecurity.demo",
                "dry_run": False,
            },
            format="json",
        )
        assert sf_live.status_code == 200
        assert SystemUser.objects.filter(
            system=sf, email="newhire.ae@steekasecurity.demo"
        ).exists()

        # Zoom Phone dry-run + live DID assignment
        zoom_live = admin_client.post(
            f"/api/systems/{zoom.id}/assign_zoom_phone/",
            {
                "user_email": "maya.patel@steekasecurity.demo",
                "preferred_area_code": "+1415",
                "dry_run": False,
            },
            format="json",
        )
        assert zoom_live.status_code == 200
        assert "assigned_phone_number" in zoom_live.json()

        # Google Workspace custom alias add/list + XSS-sanitized HTML signature template
        alias_add = admin_client.post(
            f"/api/systems/{gws.id}/workspace_aliases/",
            {
                "action": "add",
                "primary_email": "maya.patel@steekasecurity.demo",
                "alias_email": "security-lead@steekasecurity.demo",
                "dry_run": False,
            },
            format="json",
        )
        assert alias_add.status_code == 200
        alias_list = admin_client.get(
            f"/api/systems/{gws.id}/workspace_aliases/",
            {"user_email": "maya.patel@steekasecurity.demo"},
        )
        assert "security-lead@steekasecurity.demo" in alias_list.json()["aliases"]

        sig_save = admin_client.post(
            f"/api/systems/{gws.id}/workspace_alias_signature/",
            {
                "action": "save_template",
                "signature_html": "<div><b>{{full_name}}</b><script>alert(1)</script></div>",
            },
            format="json",
        )
        assert sig_save.status_code == 200
        assert "<script" not in sig_save.json()["signature_html_template"]

    def test_uc6_access_reviews_privileged_scope_sod_strong_gate_and_soc2_evidence_zip(
        self, seeded_demo
    ):
        """Verify Privileged & Full reviews, triage actions, SoD Strong-Gate, and SOC2 ZIP pack."""
        admin_client, _ = _auth_client("admin@steekasecurity.demo")
        orgadmin_client, _ = _auth_client("orgadmin@steekasecurity.demo")
        analyst_client, _ = _auth_client("analyst@steekasecurity.demo")

        github = System.objects.get(connector_type=System.ConnectorType.GITHUB)
        aws_sys = System.objects.get(connector_type=System.ConnectorType.AWS)

        # Launch PRIVILEGED_ONLY review
        start_resp = analyst_client.post(
            "/api/campaigns/start/",
            {
                "name": "Weekly Privileged GitHub & AWS Audit",
                "system_ids": [github.id, aws_sys.id],
                "review_scope": "PRIVILEGED_ONLY",
            },
            format="json",
        )
        assert start_resp.status_code == 201
        camp_id = start_resp.json()["id"]
        recs = Recommendation.objects.filter(campaign_id=camp_id)
        assert recs.exists()
        assert all(r.is_privileged for r in recs)

        # Batch approve verified must NOT rubber-stamp privileged accounts
        batch_resp = analyst_client.post(
            "/api/recommendations/batch-approve-verified/",
            {"campaign_id": camp_id},
            format="json",
        )
        assert batch_resp.status_code == 200
        assert batch_resp.json()["approved_count"] == 0

        # Triage: Downgrade and Stage Revoke on seeded Q4 campaign
        q4_camp = Campaign.objects.get(name__icontains="Q4 Quarterly")
        downgrade_rec = Recommendation.objects.filter(
            campaign=q4_camp, ai_action="DOWNGRADE", status="PENDING"
        ).first()
        assert downgrade_rec is not None
        dg_resp = analyst_client.post(
            f"/api/recommendations/{downgrade_rec.id}/downgrade/",
            {"target_role": "member"},
            format="json",
        )
        assert dg_resp.status_code == 200

        revoke_rec = Recommendation.objects.filter(
            campaign=q4_camp, ai_action="REVOKE", status="PENDING"
        ).first()
        assert analyst_client.post(f"/api/recommendations/{revoke_rec.id}/revoke/").status_code == 200

        # Separation of Duties: COMPANY_ADMIN can view Strong-Gate queue (200) but gets 403 on approve
        gate_list = orgadmin_client.get("/api/deprovisioning/")
        assert gate_list.status_code == 200
        gate_item = PendingDeprovisioning.objects.filter(
            status__in=["PENDING", "LOCKED_BY_GUARDRAIL"]
        ).first()
        assert gate_item is not None
        assert orgadmin_client.post(f"/api/deprovisioning/{gate_item.id}/approve/").status_code == 403

        # Security Analyst approves, self-execution is blocked by 2-person SoD, Global Admin executes
        assert analyst_client.post(f"/api/deprovisioning/{gate_item.id}/approve/").status_code == 200
        assert analyst_client.post(f"/api/deprovisioning/{gate_item.id}/execute/").status_code == 403
        exec_resp = admin_client.post(f"/api/deprovisioning/{gate_item.id}/execute/")
        assert exec_resp.status_code == 200

        # Complete campaign & verify cryptographic SOC2 ZIP Evidence Pack
        comp_resp = admin_client.post(f"/api/campaigns/{camp_id}/complete/")
        assert comp_resp.status_code == 200

        zip_resp = analyst_client.get(f"/api/campaigns/{camp_id}/download_evidence_pack/")
        assert zip_resp.status_code == 200
        zf = zipfile.ZipFile(io.BytesIO(zip_resp.content))
        names = zf.namelist()
        assert any(n.endswith(".pdf") for n in names)
        assert any(n.endswith(".csv") for n in names)

    def test_uc7_policies_webhooks_drift_copilot_and_audit_chain_verification(self, seeded_demo):
        """Verify GlobalPolicies, Webhooks, DriftAlert resolution, Copilot, and SHA-256 ledger."""
        admin_client, _ = _auth_client("admin@steekasecurity.demo")
        analyst_client, _ = _auth_client("analyst@steekasecurity.demo")

        # Global Policy create + pause toggle
        pol = admin_client.post(
            "/api/policies/",
            {
                "name": "Engineering GitHub Day-1",
                "rule_type": "BIRTHRIGHT",
                "enforcement_mode": "REQUIRE_APPROVAL",
                "restricted_department": "Engineering",
                "restricted_role": "member",
                "is_active": True,
            },
            format="json",
        )
        assert pol.status_code == 201
        pol_id = pol.json()["id"]
        assert (
            admin_client.patch(
                f"/api/policies/{pol_id}/", {"is_active": False}, format="json"
            ).status_code
            == 200
        )

        # Outbound Webhook create
        wh = admin_client.post(
            "/api/webhooks/",
            {
                "name": "Splunk HEC",
                "service": "generic",
                "url": "https://siem.steekasecurity.example/hec",
                "events": ["campaign.completed", "drift.detected"],
                "is_active": True,
            },
            format="json",
        )
        assert wh.status_code == 201
        assert Webhook.objects.filter(name="Splunk HEC").exists()

        # Resolve open DriftAlert
        drift = DriftAlert.objects.filter(status="OPEN").first()
        assert drift is not None
        resolve_resp = analyst_client.patch(
            f"/api/drift-alerts/{drift.id}/", {"status": "RESOLVED"}, format="json"
        )
        assert resolve_resp.status_code == 200

        # Governance Copilot query
        ask_resp = analyst_client.post(
            "/api/ask/",
            {"query": "Which terminated or orphan users still have active access?"},
            format="json",
        )
        assert ask_resp.status_code == 200
        assert "answer" in ask_resp.json()

        # Verify multi-entry SHA-256 hash chain across all recorded audit events
        assert AuditLog.all_objects.filter(organization_id=seeded_demo.id).count() >= 2
        verify_resp = analyst_client.get("/api/auditlogs/verify/")
        assert verify_resp.status_code == 200
        assert verify_resp.json()["verified"] is True
        assert verify_resp.json()["entries_checked"] >= 2
