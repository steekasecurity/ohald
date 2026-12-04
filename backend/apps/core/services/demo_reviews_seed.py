"""Review campaigns, policies, Slack verifications, and audit ledger seeder for the demo."""

from datetime import timedelta
from typing import Any, Dict

from django.contrib.contenttypes.models import ContentType
from django.utils import timezone

from apps.audit.models import AuditLog, DriftAlert, Webhook
from apps.core.models import Organization
from apps.reviews.models import (
    Campaign,
    CampaignSchedule,
    GlobalPolicy,
    LifecycleAction,
    PendingDeprovisioning,
    Recommendation,
)
from apps.systems.models import (
    DiscoveredSystem,
    ExtractionVerification,
    SystemAccess,
    SystemAccount,
    SystemSyncRequest,
    SystemUser,
)

from .demo_systems_seed import DEMO_ORG_ID


def seed_demo_reviews_and_policies(ctx: Dict[str, Any]) -> None:
    """Seed privileged AWS/GitHub accounts, Slack verification queue, policies, and active campaigns."""
    org = ctx["org"]
    admin = ctx["admin"]
    gws = ctx["gws"]
    github = ctx["github"]
    aws = ctx["aws"]
    salesforce = ctx["salesforce"]
    legacy_app = ctx["legacy_app"]
    users_by_email = ctx["users_by_email"]

    dave_aws = SystemUser.objects.create(
        system=aws,
        organization_id=DEMO_ORG_ID,
        user_id="arn:aws:iam::123456789012:user/dave.sre",
        name="Dave DevOps",
        email="dave.sre@steekasecurity.demo",
        department="Engineering",
        role="AdministratorAccess",
        status="active",
        raw_data={"write_events_90d": 0, "read_events_90d": 142},
    )
    aws_acc = SystemAccount.objects.create(
        system=aws, organization_id=DEMO_ORG_ID, account_id="123456789012", name="aws-prod-core"
    )
    SystemAccess.objects.create(
        user=dave_aws,
        account=aws_acc,
        organization_id=DEMO_ORG_ID,
        resource_type="IAMPolicy",
        resource_id="arn:aws:iam::aws:policy/AdministratorAccess",
        access_level="AdministratorAccess",
    )
    for sys_obj in (aws, salesforce):
        SystemUser.objects.create(
            system=sys_obj,
            organization_id=DEMO_ORG_ID,
            user_id=f"{sys_obj.connector_type.lower()}-bob",
            name="Bob Leaver",
            email="bob.leaver@steekasecurity.demo",
            department="Sales",
            role="IAMUser",
            status="active",
        )
    SystemUser.objects.create(
        system=salesforce,
        organization_id=DEMO_ORG_ID,
        user_id="005DEMO0001",
        name="Template Senior AE",
        email="template.ae@steekasecurity.demo",
        department="Sales",
        role="Enterprise Sales AE",
        status="active",
    )
    SystemUser.objects.create(
        system=github,
        organization_id=DEMO_ORG_ID,
        user_id="gh-orphan-991",
        name="Ghost Contractor",
        email="ghost.contractor@external-dev.io",
        role="Maintainer",
        status="active",
    )

    sync_req = SystemSyncRequest.objects.create(
        system=legacy_app,
        organization_id=DEMO_ORG_ID,
        requester_id=str(admin.id),
        status=SystemSyncRequest.Status.PENDING,
        channel_id="C0FINANCE",
        thread_ts="1700000999.000100",
    )
    ExtractionVerification.objects.create(
        sync_request=sync_req,
        organization_id=DEMO_ORG_ID,
        extracted_data=[
            {"name": "Jordan Lee", "email": "jordan.lee@steekasecurity.demo", "role": "Viewer"},
            {"name": "Bob Leaver", "email": "bob.leaver@steekasecurity.demo", "role": "Billing Admin"},
        ],
        metadata={"is_stale": False},
    )

    birthright = GlobalPolicy.objects.create(
        organization_id=DEMO_ORG_ID,
        name="Engineering Day-1 GitHub Access",
        rule_type=GlobalPolicy.RuleType.BIRTHRIGHT,
        enforcement_mode=GlobalPolicy.EnforcementMode.REQUIRE_APPROVAL,
        target_system=github,
        restricted_department="Engineering",
        restricted_role="member",
        is_active=True,
    )
    GlobalPolicy.objects.create(
        organization_id=DEMO_ORG_ID,
        name="Instant Leaver Cutoff Across All Apps",
        rule_type=GlobalPolicy.RuleType.LEAVER_REVOKE,
        enforcement_mode=GlobalPolicy.EnforcementMode.REQUIRE_APPROVAL,
        target_system=None,
        is_active=True,
    )

    campaign = Campaign.objects.create(
        name="Q4 Quarterly Access Review",
        organization_id=DEMO_ORG_ID,
        review_scope=Campaign.ReviewScope.ALL_ACCESS,
        total_users=3,
        status=Campaign.CampaignStatus.ACTIVE,
        metrics={"revoke_count": 2, "downgrade_count": 1, "privileged_count": 2},
    )
    campaign.target_systems.set([github, aws, salesforce, legacy_app])

    leaver_rec = Recommendation.objects.create(
        campaign=campaign,
        system=aws,
        organization_id=DEMO_ORG_ID,
        user=users_by_email["bob.leaver@steekasecurity.demo"],
        user_email="bob.leaver@steekasecurity.demo",
        user_id_external="aws-bob",
        access_level="IAMUser",
        ai_action=Recommendation.AIAction.REVOKE,
        ai_citation="Employee is marked terminated in Rippling HRIS.",
        status=Recommendation.RecommendationStatus.PENDING_DEPROVISIONING,
        matching_evidence={
            "source": "deterministic",
            "system_id": aws.id,
            "system_name": aws.name,
            "revoke_scope": "__ACCOUNT__",
        },
    )
    PendingDeprovisioning.objects.create(
        organization_id=DEMO_ORG_ID,
        recommendation=leaver_rec,
        status=PendingDeprovisioning.Status.APPROVED,
        approved_by=admin,
    )
    Recommendation.objects.create(
        campaign=campaign,
        system=github,
        organization_id=DEMO_ORG_ID,
        user_email="ghost.contractor@external-dev.io",
        user_id_external="gh-orphan-991",
        access_level="Maintainer",
        is_privileged=True,
        ai_action=Recommendation.AIAction.REVOKE,
        ai_citation="Account active in GitHub Enterprise with no matching HRIS record.",
        status=Recommendation.RecommendationStatus.PENDING,
        matching_evidence={
            "source": "deterministic",
            "reason": "orphan_account",
            "system_id": github.id,
            "system_name": github.name,
        },
    )
    Recommendation.objects.create(
        campaign=campaign,
        system=aws,
        organization_id=DEMO_ORG_ID,
        user=users_by_email["dave.sre@steekasecurity.demo"],
        user_email="dave.sre@steekasecurity.demo",
        user_id_external=dave_aws.user_id,
        access_level="AdministratorAccess",
        is_privileged=True,
        ai_action=Recommendation.AIAction.DOWNGRADE,
        ai_citation="Zero write actions in 90 days on AdministratorAccess; downgrade to read-only.",
        status=Recommendation.RecommendationStatus.PENDING,
        matching_evidence={"source": "deterministic", "system_id": aws.id, "system_name": aws.name},
    )

    LifecycleAction.objects.create(
        organization_id=DEMO_ORG_ID,
        user=users_by_email["jordan.lee@steekasecurity.demo"],
        system=github,
        policy=birthright,
        action_type=LifecycleAction.ActionType.PROVISION,
        trigger=LifecycleAction.Trigger.JOINER,
        external_user_id="jordan.lee@steekasecurity.demo",
        access_level="member",
        status=LifecycleAction.Status.PENDING_APPROVAL,
        reason="Matched Engineering Day-1 GitHub Access policy.",
    )
    sched = CampaignSchedule.objects.create(
        organization_id=DEMO_ORG_ID, name="Weekly Privileged Admin Review",
        frequency=CampaignSchedule.Frequency.WEEKLY, review_scope=Campaign.ReviewScope.PRIVILEGED_ONLY,
        next_run=timezone.now() + timedelta(days=7), is_active=True,
    )
    sched.target_systems.set([aws, github])
    DriftAlert.objects.create(
        organization_id=DEMO_ORG_ID,
        system=aws,
        user_email="ghost.contractor@external-dev.io",
        access_level="AdministratorAccess",
        risk_level=DriftAlert.RiskLevel.HIGH,
        status=DriftAlert.Status.OPEN,
        details="Out-of-band IAM AdministratorAccess attached outside approved JML workflow.",
    )
    Webhook.objects.create(
        organization_id=DEMO_ORG_ID,
        name="SOC Security Slack Alerts",
        service="slack",
        url="https://hooks.slack.com/services/TDEMO001/BDEMO001/DEMOHOOK",
        events=["campaign.completed", "drift.detected", "deprovisioning.failed"],
        is_active=True,
    )
    DiscoveredSystem.objects.create(
        organization_id=DEMO_ORG_ID,
        name="Notion Team Wiki (OAuth Discovered)",
        external_id="oauth-app-notion-01",
        system_type="SAAS",
        source_hub=gws,
    )
    AuditLog.all_objects.create(
        organization_id=DEMO_ORG_ID, event_type="demo.environment_bootstrapped", actor=admin,
        content_type=ContentType.objects.get_for_model(Organization), object_id=str(org.id),
        outcome=AuditLog.Outcome.SUCCESS, metadata={"systems": 10, "gws_webhook_system_id": gws.id},
    )
    AuditLog.all_objects.create(
        organization_id=DEMO_ORG_ID, event_type="campaign.started", actor=admin,
        content_type=ContentType.objects.get_for_model(Campaign), object_id=str(campaign.id),
        outcome=AuditLog.Outcome.SUCCESS, metadata={"campaign_name": campaign.name, "review_scope": campaign.review_scope},
    )
