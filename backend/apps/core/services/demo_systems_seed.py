"""System, User, and Slack Disconnected evidence seeder for the Steeka Security demo."""

import json
import os
import uuid
from typing import Any, Dict

from apps.core.context import set_current_organization_id
from apps.core.models import Organization
from apps.reviews.models import (
    Campaign,
    CampaignSchedule,
    GlobalPolicy,
    LifecycleAction,
    PendingDeprovisioning,
    Recommendation,
)
from apps.audit.models import AuditLog, DriftAlert, Webhook
from apps.systems.models import (
    DiscoveredSystem,
    ExtractionVerification,
    System,
    SystemAccess,
    SystemAccount,
    SystemGroup,
    SystemSyncRequest,
    SystemUser,
)
from apps.users.models import User

DEMO_ORG_ID = uuid.UUID("4a9310b7-a9ea-4d97-be9e-c6dee0f9a7dc")
DEMO_WEBHOOK_SECRET = os.environ.get("DEMO_WEBHOOK_SECRET", "ohlad-demo-gws-webhook-secret-2026")
DEMO_PASSWORD = os.environ.get("DEMO_ADMIN_PASSWORD", "OhladDemo!2026")


def seed_demo_systems_and_users() -> Dict[str, Any]:
    """Reset and seed demo Organization, Users, Systems, SystemUsers, and Slack staging."""
    for model_cls in (
        LifecycleAction,
        PendingDeprovisioning,
        Recommendation,
        CampaignSchedule,
        Campaign,
        GlobalPolicy,
        DriftAlert,
        Webhook,
        DiscoveredSystem,
        ExtractionVerification,
        SystemSyncRequest,
        SystemAccess,
        SystemGroup,
        SystemUser,
        SystemAccount,
        System,
        AuditLog,
    ):
        model_cls.all_objects.filter(organization_id=DEMO_ORG_ID).delete()
    User.objects.filter(organization_id=DEMO_ORG_ID).delete()
    Organization.objects.filter(id=DEMO_ORG_ID).delete()

    org = Organization.objects.create(
        id=DEMO_ORG_ID, name="Steeka Security Demo Org", slack_notification_channel="C0DEMOACCESS"
    )
    set_current_organization_id(DEMO_ORG_ID)

    admin, _ = User.objects.update_or_create(
        email="admin@steekasecurity.demo",
        defaults={
            "name": "Paul S. (Security Admin)",
            "organization_id": DEMO_ORG_ID,
            "role": User.Role.GLOBAL_ADMIN,
            "department": "Security",
            "title": "Head of Security",
            "is_active": True,
        },
    )
    admin.set_password(DEMO_PASSWORD)
    admin.save()

    org_admin, _ = User.objects.update_or_create(
        email="orgadmin@steekasecurity.demo",
        defaults={
            "name": "Alex Rivera (IT Admin)",
            "organization_id": DEMO_ORG_ID,
            "role": User.Role.COMPANY_ADMIN,
            "department": "IT",
            "title": "IT Operations Lead",
            "is_active": True,
        },
    )
    org_admin.set_password(DEMO_PASSWORD)
    org_admin.save()

    analyst, _ = User.objects.update_or_create(
        email="analyst@steekasecurity.demo",
        defaults={
            "name": "Samira Patel (IAM Analyst)",
            "organization_id": DEMO_ORG_ID,
            "role": User.Role.ANALYST,
            "department": "Security",
            "title": "Security Engineer",
            "is_active": True,
        },
    )
    analyst.set_password(DEMO_PASSWORD)
    analyst.save()

    def _mk_sys(name: str, ctype: str, creds: dict, cfg: dict, stype: str = System.SystemType.SAAS, **extra) -> System:
        return System.objects.create(
            name=name,
            organization_id=DEMO_ORG_ID,
            type=stype,
            connector_type=ctype,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps(creds),
            config={"demo_mode": True, **cfg},
            **extra,
        )

    hris = _mk_sys("Rippling HRIS", System.ConnectorType.HRIS_CSV, {"webhook_secret": DEMO_WEBHOOK_SECRET}, {"vendor": "rippling"}, stype=System.SystemType.HRIS, is_system_of_truth=True)
    gws = _mk_sys("Google Workspace Primary IdP", System.ConnectorType.GOOGLE_WORKSPACE, {"webhook_secret": DEMO_WEBHOOK_SECRET, "domain": "steekasecurity.demo"}, {"domain": "steekasecurity.demo", "provisioning_strategy": "DIRECT"})
    github = _mk_sys("GitHub Enterprise", System.ConnectorType.GITHUB, {"access_token": "demo-gh-token", "org": "steeka-demo"}, {"org": "steeka-demo", "provisioning_strategy": "DIRECT"})
    gitlab = _mk_sys("GitLab Group", System.ConnectorType.GITLAB, {"private_token": "glpat-demo-placeholder"}, {"group_id": "steekasecurity", "provisioning_strategy": "DIRECT"})
    aws = _mk_sys("AWS Production", System.ConnectorType.AWS, {"access_key": "AKIADEMO0000", "secret_key": "demo"}, {"region": "us-east-1", "provisioning_strategy": "DIRECT"})
    salesforce = _mk_sys("Salesforce CRM", System.ConnectorType.SALESFORCE, {"instance_url": "https://steeka.my.salesforce.com", "access_token": "demo"}, {"provisioning_strategy": "DIRECT"})
    zoom = _mk_sys("Zoom Workplace & Phone", System.ConnectorType.ZOOM, {"access_token": "demo"}, {"auto_assign_zoom_phone": True, "preferred_area_code": "415"})
    legacy_app = _mk_sys("Legacy Finance Portal (Slack Reviewed)", System.ConnectorType.DISCONNECTED, {}, {}, system_owner_email="finance.owner@steekasecurity.demo", system_owner_slack_id="C0FINANCE")
    _mk_sys("Jira Cloud ITSM", System.ConnectorType.JIRA, {"base_url": "https://steeka.atlassian.net", "api_token": "demo", "webhook_secret": DEMO_WEBHOOK_SECRET}, {"project_key": "IAM"}, stype=System.SystemType.TICKETING)
    linear = _mk_sys(
        "Linear Engineering (Connector Studio)",
        System.ConnectorType.CUSTOM_REST,
        {"api_token": "lin_api_demo"},
        {
            "manifest": {
                "base_url": "https://api.linear.app",
                "auth": {"type": "bearer"},
                "users_endpoint": {"path": "/v1/users", "users_path": "users"},
                "field_mapping": {"id": "id", "email": "email", "name": "name", "role": "role"},
            },
            "provisioning_strategy": "ITSM_TICKET",
        },
    )

    workforce = [
        ("Jordan Lee", "jordan.lee@steekasecurity.demo", "Engineering", "Staff Platform Engineer", True),
        ("Dave DevOps", "dave.sre@steekasecurity.demo", "Engineering", "Principal SRE", True),
        ("Bob Leaver", "bob.leaver@steekasecurity.demo", "Sales", "Enterprise AE", False),
    ]
    users_by_email: Dict[str, User] = {}
    for name, email, dept, title, is_active in workforce:
        u, _ = User.objects.update_or_create(
            email=email,
            defaults={
                "name": name,
                "organization_id": DEMO_ORG_ID,
                "role": User.Role.EMPLOYEE,
                "department": dept,
                "title": title,
                "is_active": is_active,
            },
        )
        u.set_unusable_password()
        u.save()
        users_by_email[email] = u
        for sys_obj in (hris, gws):
            SystemUser.objects.create(
                system=sys_obj,
                organization_id=DEMO_ORG_ID,
                user_id=email,
                name=name,
                email=email,
                department=dept,
                title=title,
                status="active" if is_active else "terminated",
            )

    for sys_obj in (github, gitlab, aws, zoom, linear):
        SystemUser.objects.create(
            system=sys_obj,
            organization_id=DEMO_ORG_ID,
            user_id=f"{sys_obj.connector_type.lower()}-jordan",
            name="Jordan Lee",
            email="jordan.lee@steekasecurity.demo",
            department="Engineering",
            role="member",
            status="active",
        )

    return {
        "org": org,
        "admin": admin,
        "gws": gws,
        "github": github,
        "aws": aws,
        "salesforce": salesforce,
        "legacy_app": legacy_app,
        "users_by_email": users_by_email,
    }
