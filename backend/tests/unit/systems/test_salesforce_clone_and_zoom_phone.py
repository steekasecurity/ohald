"""Unit & API tests for Salesforce User Profile Cloning + Discovery and Zoom Phone Auto-Assignment."""

import json
from unittest.mock import MagicMock

import pytest
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.reviews.models import GlobalPolicy, LifecycleAction
from apps.reviews.services.lifecycle.jml_service import JMLAutomationService
from apps.systems.models import System, SystemAccess, SystemUser
from apps.systems.services.connector_factory import ConnectorFactory
from apps.core.models import Organization
from apps.users.models import User


@pytest.fixture
def org_pair(db):
    org_a = Organization.objects.create(name="Org Alpha")
    org_b = Organization.objects.create(name="Org Beta")
    admin_a = User.objects.create_user(
        email="admin@alpha.example",
        password="Password123!",
        name="Alpha Admin",
        role=User.Role.COMPANY_ADMIN,
        organization_id=org_a.id,
    )
    analyst_a = User.objects.create_user(
        email="analyst@alpha.example",
        password="Password123!",
        name="Alpha Analyst",
        role=User.Role.ANALYST,
        organization_id=org_a.id,
    )
    admin_b = User.objects.create_user(
        email="admin@beta.example",
        password="Password123!",
        name="Beta Admin",
        role=User.Role.COMPANY_ADMIN,
        organization_id=org_b.id,
    )
    return org_a, org_b, admin_a, analyst_a, admin_b


def _build_sf_router(post_calls, patch_calls):
    """Build a deterministic Salesforce REST API mock router for discovery & user cloning."""

    def fake_get(url, **kwargs):
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status = MagicMock()

        if url.endswith("/sobjects"):
            resp.json.return_value = {
                "sobjects": [
                    {"name": "User"},
                    {"name": "PermissionSetAssignment"},
                    {"name": "PermissionSetGroupAssignment"},
                    {"name": "PermissionSetLicenseAssign"},
                    {"name": "UserPackageLicense"},
                    {"name": "GroupMember"},
                    {"name": "UserTerritory2Association"},
                ]
            }
        elif url.endswith("/sobjects/User/describe"):
            resp.json.return_value = {
                "fields": [
                    {"name": "Chili_Piper_License__c", "custom": True, "createable": True, "updateable": True, "type": "boolean"},
                    {"name": "Sales_Pod__c", "custom": True, "createable": True, "updateable": True, "type": "picklist"},
                    {"name": "Formula_ReadOnly__c", "custom": True, "createable": False, "updateable": False, "type": "string"},
                ]
            }
        elif "FROM User WHERE" in url and "template.ae@alpha.example" in url:
            resp.json.return_value = {
                "done": True,
                "records": [
                    {
                        "Id": "005SOURCE000001",
                        "Name": "Template Senior AE",
                        "Email": "template.ae@alpha.example",
                        "Username": "template.ae@alpha.example.prod",
                        "ProfileId": "00ePROFILE0001",
                        "Profile": {"Name": "Enterprise Sales Profile"},
                        "UserRoleId": "00EROLE000001",
                        "UserRole": {"Name": "Enterprise AE West"},
                        "TimeZoneSidKey": "America/Los_Angeles",
                        "LocaleSidKey": "en_US",
                        "EmailEncodingKey": "UTF-8",
                        "LanguageLocaleKey": "en_US",
                        "UserPermissionsMarketingUser": True,
                        "UserPermissionsKnowledgeUser": False,
                        "UserPermissionsInteractionUser": True,
                        "UserPermissionsSupportUser": False,
                        "ForecastEnabled": True,
                        "Chili_Piper_License__c": True,
                        "Sales_Pod__c": "Enterprise-West",
                    }
                ],
            }
        elif "FROM User WHERE" in url and "newhire.ae@alpha.example" in url:
            resp.json.return_value = {"done": True, "records": []}
        elif "FROM PermissionSetLicenseAssign" in url:
            resp.json.return_value = (
                {
                    "done": True,
                    "records": [
                        {
                            "PermissionSetLicenseId": "0PL000000001",
                            "PermissionSetLicense": {
                                "DeveloperName": "SalesCloudEinsteinPsl",
                                "MasterLabel": "Sales Cloud Einstein",
                            },
                        }
                    ],
                }
                if "005SOURCE000001" in url
                else {"done": True, "records": []}
            )
        elif "FROM UserPackageLicense" in url:
            resp.json.return_value = (
                {
                    "done": True,
                    "records": [
                        {
                            "PackageLicenseId": "050PKG000001",
                            "PackageLicense": {"NamespacePrefix": "Gong"},
                        }
                    ],
                }
                if "005SOURCE000001" in url
                else {"done": True, "records": []}
            )
        elif "FROM PermissionSetGroupAssignment" in url:
            resp.json.return_value = (
                {
                    "done": True,
                    "records": [
                        {
                            "PermissionSetGroupId": "0PG000000001",
                            "PermissionSetGroup": {
                                "DeveloperName": "AE_Revenue_Bundle",
                                "MasterLabel": "AE Revenue Bundle",
                            },
                        }
                    ],
                }
                if "005SOURCE000001" in url
                else {"done": True, "records": []}
            )
        elif "FROM PermissionSetAssignment" in url:
            resp.json.return_value = (
                {
                    "done": True,
                    "records": [
                        {
                            "PermissionSetId": "0PS000000001",
                            "PermissionSet": {
                                "Id": "0PS000000001",
                                "Name": "CPQ_Quote_Creator",
                                "Label": "CPQ Quote Creator",
                            },
                        }
                    ],
                }
                if "005SOURCE000001" in url
                else {"done": True, "records": []}
            )
        elif "FROM GroupMember" in url:
            resp.json.return_value = (
                {
                    "done": True,
                    "records": [
                        {
                            "GroupId": "00GQUEUE0001",
                            "Group": {
                                "Name": "West Enterprise Leads",
                                "DeveloperName": "West_Enterprise_Leads",
                                "Type": "Queue",
                            },
                        }
                    ],
                }
                if "005SOURCE000001" in url
                else {"done": True, "records": []}
            )
        elif "FROM UserTerritory2Association" in url:
            resp.json.return_value = (
                {
                    "done": True,
                    "records": [
                        {
                            "Territory2Id": "0MTERR000001",
                            "Territory2": {"Name": "US-West-Named"},
                            "RoleInTerritory2": "Account Executive",
                        }
                    ],
                }
                if "005SOURCE000001" in url
                else {"done": True, "records": []}
            )
        else:
            resp.json.return_value = {"done": True, "records": []}
        return resp

    def fake_post(url, **kwargs):
        post_calls.append((url, kwargs.get("json")))
        resp = MagicMock()
        resp.status_code = 201
        if url.endswith("/sobjects/User"):
            resp.json.return_value = {"id": "005TARGETNEW01", "success": True}
        else:
            resp.json.return_value = {"id": f"assign_{len(post_calls)}", "success": True}
        return resp

    def fake_patch(url, **kwargs):
        patch_calls.append((url, kwargs.get("json")))
        resp = MagicMock()
        resp.status_code = 204
        return resp

    return fake_get, fake_post, fake_patch


@pytest.mark.django_db
class TestSalesforceProfileCloningAndDiscovery:
    """Tests dynamic Salesforce entitlement discovery, dry-run diffing, live ordered cloning & JML."""

    def test_discover_and_clone_user_in_dependency_order_and_birthright_jml(self, mocker, org_pair):
        org_a, _, admin_a, analyst_a, admin_b = org_pair
        sf_system = System.objects.create(
            name="Salesforce Production",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.SALESFORCE,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps(
                {"access_token": "sf_tok_123", "instance_url": "https://alpha.my.salesforce.com"}
            ),
            config={"username_suffix": ".prod"},
            organization_id=org_a.id,
        )

        post_calls, patch_calls = [], []
        fake_get, fake_post, fake_patch = _build_sf_router(post_calls, patch_calls)
        mocker.patch("apps.systems.services.connectors.salesforce.requests.get", side_effect=fake_get)
        mocker.patch("apps.systems.services.connectors.salesforce.requests.post", side_effect=fake_post)
        mocker.patch("apps.systems.services.connectors.salesforce.requests.patch", side_effect=fake_patch)

        client = APIClient()

        # 1. Unauthenticated access -> 401
        unauth = client.get(f"/api/systems/{sf_system.id}/discover_salesforce_user/?source_user=template.ae@alpha.example")
        assert unauth.status_code == 401

        # 2. Cross-tenant admin cannot access Org A's Salesforce system -> 404
        client.force_authenticate(user=admin_b)
        cross = client.get(f"/api/systems/{sf_system.id}/discover_salesforce_user/?source_user=template.ae@alpha.example")
        assert cross.status_code == 404

        # 3. Analyst can discover entitlements & run Dry-Run preview, but gets 403 on live mutation!
        client.force_authenticate(user=analyst_a)
        disc_resp = client.get(
            f"/api/systems/{sf_system.id}/discover_salesforce_user/?source_user=template.ae@alpha.example"
        )
        assert disc_resp.status_code == 200
        bp = disc_resp.json()
        assert bp["source_user"]["profile_name"] == "Enterprise Sales Profile"
        assert bp["source_user"]["custom_fields"]["Chili_Piper_License__c"] is True
        assert bp["source_user"]["custom_fields"]["Sales_Pod__c"] == "Enterprise-West"
        assert len(bp["permission_set_licenses"]) == 1
        assert len(bp["package_licenses"]) == 1
        assert len(bp["permission_set_groups"]) == 1
        assert len(bp["permission_sets"]) == 1
        assert len(bp["public_groups_and_queues"]) == 1
        assert len(bp["territories"]) == 1

        dry_resp = client.post(
            f"/api/systems/{sf_system.id}/clone_salesforce_user/",
            {
                "source_user": "template.ae@alpha.example",
                "target_email": "newhire.ae@alpha.example",
                "target_first_name": "Jordan",
                "target_last_name": "Closer",
                "dry_run": True,
            },
            format="json",
        )
        assert dry_resp.status_code == 200
        assert dry_resp.json()["dry_run"] is True
        assert len(post_calls) == 0  # Zero writes in dry-run

        forbidden_live = client.post(
            f"/api/systems/{sf_system.id}/clone_salesforce_user/",
            {
                "source_user": "template.ae@alpha.example",
                "target_email": "newhire.ae@alpha.example",
                "target_first_name": "Jordan",
                "target_last_name": "Closer",
                "dry_run": False,
            },
            format="json",
        )
        assert forbidden_live.status_code == 403

        # 4. Admin executes live clone -> creates User + assigns all 6 dependent SObjects in order + writes AuditLog!
        client.force_authenticate(user=admin_a)
        live_resp = client.post(
            f"/api/systems/{sf_system.id}/clone_salesforce_user/",
            {
                "source_user": "template.ae@alpha.example",
                "target_email": "newhire.ae@alpha.example",
                "target_first_name": "Jordan",
                "target_last_name": "Closer",
                "dry_run": False,
            },
            format="json",
        )
        assert live_resp.status_code == 200
        body = live_resp.json()
        assert body["status"] == "success"
        assert body["target_user_id"] == "005TARGETNEW01"

        sobject_order = [u.rsplit("/sobjects/", 1)[1] for u, _ in post_calls]
        assert sobject_order == [
            "User",
            "PermissionSetLicenseAssign",
            "UserPackageLicense",
            "PermissionSetGroupAssignment",
            "PermissionSetAssignment",
            "GroupMember",
            "UserTerritory2Association",
        ]
        user_payload = post_calls[0][1]
        assert user_payload["ProfileId"] == "00ePROFILE0001"
        assert user_payload["UserRoleId"] == "00EROLE000001"
        assert user_payload["Chili_Piper_License__c"] is True
        assert user_payload["Sales_Pod__c"] == "Enterprise-West"
        assert user_payload["Username"] == "newhire.ae@alpha.example.prod"
        assert AuditLog.all_objects.filter(
            organization_id=org_a.id, event_type="system.salesforce.user_cloned"
        ).exists()

        # 5. Birthright JML Policy using `clone:template.ae@alpha.example` works automatically!
        post_calls.clear()
        GlobalPolicy.all_objects.create(
            name="Sales AE Birthright SFDC Clone",
            rule_type=GlobalPolicy.RuleType.BIRTHRIGHT,
            restricted_department="Sales",
            restricted_role="clone:template.ae@alpha.example",
            target_system=sf_system,
            enforcement_mode=GlobalPolicy.EnforcementMode.AUTO_ENFORCE,
            is_active=True,
            organization_id=org_a.id,
        )
        joiner = User.objects.create_user(
            email="newhire.ae@alpha.example",
            password="Password123!",
            name="Jordan Closer",
            department="Sales",
            organization_id=org_a.id,
        )
        jml_res = JMLAutomationService().process_hris_transition(
            joiner, is_new=True, was_active=False, old_department=None, old_title=None
        )
        assert jml_res["joiner"] == 1
        act = LifecycleAction.all_objects.get(user=joiner, system=sf_system)
        assert act.status == LifecycleAction.Status.EXECUTED
        assert act.execution_log["target_user_id"] == "005TARGETNEW01"


@pytest.mark.django_db
class TestZoomPhoneProvisioningAndReclamation:
    """Tests Zoom user provisioning, automatic unassigned DID assignment, sync & DID reclamation."""

    def test_zoom_provision_auto_assigns_phone_number_and_revoke_reclaims_did(self, mocker, org_pair):
        org_a, _, admin_a, _, _ = org_pair
        zoom_system = System.objects.create(
            name="Zoom Workplace & Phone",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.ZOOM,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"access_token": "zoom_oauth_tok"}),
            config={
                "auto_assign_zoom_phone": True,
                "preferred_area_code": "+1415",
                "calling_plan_type": 200,
            },
            organization_id=org_a.id,
        )

        http_calls = []

        def fake_safe_http(method, url, **kwargs):
            http_calls.append((method.upper(), url, kwargs.get("params"), kwargs.get("json")))
            resp = MagicMock()
            resp.status_code = 200
            resp.raise_for_status = MagicMock()
            m = method.upper()

            if m == "GET" and "/v2/users/rep@alpha.example" in url:
                resp.status_code = 404
            elif m == "POST" and url.endswith("/v2/users"):
                resp.status_code = 201
                resp.json.return_value = {"id": "zoom_u_77", "email": "rep@alpha.example"}
            elif m == "PATCH" and url.endswith("/v2/users/zoom_u_77/settings"):
                resp.status_code = 204
            elif m == "POST" and url.endswith("/v2/phone/users/zoom_u_77/calling_plans"):
                resp.status_code = 201
                resp.json.return_value = {}
            elif m == "GET" and url.endswith("/v2/phone/users/zoom_u_77"):
                # During provisioning: no phone numbers yet; during revocation: 1 assigned DID
                has_assigned = any(
                    cm == "POST" and cu.endswith("/v2/phone/users/zoom_u_77/phone_numbers")
                    for cm, cu, _, _ in http_calls[:-1]
                )
                resp.json.return_value = {
                    "id": "zoom_u_77",
                    "phone_numbers": (
                        [{"id": "did_sf_01", "number": "+14155550199"}] if has_assigned else []
                    ),
                }
            elif m == "GET" and url.endswith("/v2/phone/numbers"):
                resp.json.return_value = {
                    "phone_numbers": [
                        {"id": "did_ny_01", "number": "+12125550111"},
                        {"id": "did_sf_01", "number": "+14155550199"},
                    ]
                }
            elif m == "POST" and url.endswith("/v2/phone/users/zoom_u_77/phone_numbers"):
                resp.status_code = 204
            elif m == "DELETE" and url.endswith("/v2/phone/users/zoom_u_77/phone_numbers/did_sf_01"):
                resp.status_code = 204
            elif m == "PUT" and url.endswith("/v2/users/zoom_u_77/status"):
                resp.status_code = 204
            return resp

        mocker.patch("apps.systems.services.connectors.zoom.safe_http_request", side_effect=fake_safe_http)
        mocker.patch("apps.systems.services.connectors.zoom_phone.safe_http_request", side_effect=fake_safe_http)

        connector = ConnectorFactory.get_connector(zoom_system)

        # 1. Provision Zoom user -> creates Zoom user, enables Zoom Phone, picks +1415 DID & assigns it!
        prov = connector.provision_access("rep@alpha.example", "Licensed", dry_run=False)
        assert prov["status"] == "success"
        assert prov["user_id"] == "zoom_u_77"
        assert prov["assigned_phone_number"] == "+14155550199"
        assert any(
            m == "POST"
            and u.endswith("/v2/phone/users/zoom_u_77/phone_numbers")
            and body == {"phone_numbers": [{"id": "did_sf_01", "number": "+14155550199"}]}
            for m, u, _, body in http_calls
        )

        # 2. Deprovision Zoom user -> reclaims +14155550199 back to pool AND deactivates user!
        SystemUser.all_objects.create(
            system=zoom_system,
            user_id="zoom_u_77",
            name="Sales Rep",
            email="rep@alpha.example",
            status="active",
            organization_id=org_a.id,
        )
        rev = connector.revoke_access("rep@alpha.example", "__ACCOUNT__", dry_run=False)
        assert rev["status"] == "success"
        assert rev["reclaimed_phone_numbers"] == ["+14155550199"]
        assert any(
            m == "DELETE" and u.endswith("/v2/phone/users/zoom_u_77/phone_numbers/did_sf_01")
            for m, u, _, _ in http_calls
        )
        assert any(
            m == "PUT"
            and u.endswith("/v2/users/zoom_u_77/status")
            and body == {"action": "deactivate"}
            for m, u, _, body in http_calls
        )

        # 3. Verify API action `/api/systems/{id}/assign_zoom_phone/` works for Admin and audits
        client = APIClient()
        client.force_authenticate(user=admin_a)
        api_resp = client.post(
            f"/api/systems/{zoom_system.id}/assign_zoom_phone/",
            {"user_email": "rep@alpha.example", "preferred_area_code": "+1212", "dry_run": True},
            format="json",
        )
        assert api_resp.status_code == 200
        assert api_resp.json()["dry_run"] is True


@pytest.mark.django_db
class TestGoogleWorkspaceAliasSignatureStub:
    """Tests the stubbed Google Workspace Alias & HTML Signature Machine (sanitization, RBAC & payloads)."""

    def test_save_html_template_and_stage_alias_signature_stub(self, org_pair):
        org_a, _, admin_a, analyst_a, admin_b = org_pair
        gws_system = System.objects.create(
            name="Google Workspace Primary",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GOOGLE_WORKSPACE,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"client_email": "sa@proj.iam.gserviceaccount.com"}),
            config={"subject_email": "admin@alpha.example"},
            organization_id=org_a.id,
        )
        User.objects.create_user(
            email="alex@alpha.example",
            password="Password123!",
            name="Alex Rivera",
            title="Account Executive",
            department="Sales",
            organization_id=org_a.id,
        )

        client = APIClient()

        # 1. Unauthenticated -> 401; Cross-tenant -> 404
        assert client.get(f"/api/systems/{gws_system.id}/workspace_alias_signature/").status_code == 401
        client.force_authenticate(user=admin_b)
        assert client.get(f"/api/systems/{gws_system.id}/workspace_alias_signature/").status_code == 404

        # 2. Analyst blocked from mutating saved template -> 403
        client.force_authenticate(user=analyst_a)
        forbidden = client.post(
            f"/api/systems/{gws_system.id}/workspace_alias_signature/",
            {"action": "save_template", "signature_html": "<b>{{full_name}}</b>"},
            format="json",
        )
        assert forbidden.status_code == 403

        # 3. Admin drops HTML into signature box (with unsafe <script> & onerror stripped) and stages alias stub
        client.force_authenticate(user=admin_a)
        save_resp = client.post(
            f"/api/systems/{gws_system.id}/workspace_alias_signature/",
            {
                "action": "save_template",
                "signature_html": (
                    '<div style="font-family:sans-serif"><strong>{{full_name}}</strong> | {{title}}<br/>'
                    '<a href="mailto:{{alias_email}}" onclick="evil()">{{alias_email}}</a>'
                    "<script>alert(1)</script></div>"
                ),
            },
            format="json",
        )
        assert save_resp.status_code == 200
        cleaned_tpl = save_resp.json()["signature_html_template"]
        assert "<script" not in cleaned_tpl.lower()
        assert "onclick" not in cleaned_tpl.lower()

        stage_resp = client.post(
            f"/api/systems/{gws_system.id}/workspace_alias_signature/",
            {
                "action": "apply_stub",
                "primary_email": "alex@alpha.example",
                "alias_email": "alex@brand-two.example",
                "display_name": "Alex Rivera (Brand Two)",
                "dry_run": False,
            },
            format="json",
        )
        assert stage_resp.status_code == 200
        data = stage_resp.json()
        assert data["status"] == "stubbed"
        assert "Alex Rivera" in data["rendered_signature_html"]
        assert "Account Executive" in data["rendered_signature_html"]
        assert "alex@brand-two.example" in data["rendered_signature_html"]
        assert len(data["planned_google_api_calls"]) == 2

        state_resp = client.get(f"/api/systems/{gws_system.id}/workspace_alias_signature/")
        assert state_resp.status_code == 200
        assert len(state_resp.json()["managed_aliases"]) == 1
        assert AuditLog.all_objects.filter(
            organization_id=org_a.id, event_type="system.gws.alias_signature_stubbed"
        ).exists()
