"""TDD tests for GitHubConnector, GoogleWorkspace/Entra direct grant/revoke, and Rippling HRIS CSV."""

import json
from unittest.mock import MagicMock, patch
import uuid

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.systems.models import System, SystemGroup, SystemUser
from apps.systems.services.connector_factory import ConnectorFactory
from apps.users.models import User


@pytest.mark.django_db
class TestGitHubAndIdPConnectors:
    """Validate GitHub Org connector and Google Workspace / Entra direct provisioning & revocation."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)

    def teardown_method(self) -> None:
        clear_current_organization_id()

    @patch("requests.Session.request")
    def test_github_connector_sync_provision_and_revoke(self, mock_req: MagicMock) -> None:
        gh_sys = System.objects.create(
            name="GitHub Enterprise Org",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GITHUB,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"token": "ghp_secret123"}),
            config={"org": "acme-sec"},
            organization_id=self.org_id,
        )

        members_resp = MagicMock(status_code=200, links={})
        members_resp.json.return_value = [{"id": 101, "login": "octo-alice", "site_admin": False}]
        user_detail_resp = MagicMock(status_code=200, links={})
        user_detail_resp.json.return_value = {
            "id": 101,
            "login": "octo-alice",
            "name": "Alice Octo",
            "email": "alice@corp.example",
        }
        outside_resp = MagicMock(status_code=200, links={})
        outside_resp.json.return_value = []
        teams_resp = MagicMock(status_code=200, links={})
        teams_resp.json.return_value = [{"id": 55, "slug": "sec-eng", "name": "Security Engineering"}]
        team_members_resp = MagicMock(status_code=200, links={})
        team_members_resp.json.return_value = [{"id": 101, "login": "octo-alice"}]
        put_team_resp = MagicMock(status_code=200)
        put_team_resp.json.return_value = {"state": "active", "role": "member"}
        del_org_resp = MagicMock(status_code=204)

        mock_req.side_effect = [
            members_resp,
            user_detail_resp,
            outside_resp,
            teams_resp,
            team_members_resp,
            put_team_resp,
            del_org_resp,
        ]

        connector = ConnectorFactory.get_connector(gh_sys)
        stats = connector.sync()
        assert stats["users_synced"] == 1
        assert stats["groups_synced"] == 1
        assert SystemUser.objects.filter(system=gh_sys, email="alice@corp.example").exists()
        assert SystemGroup.objects.filter(system=gh_sys, name="Security Engineering").exists()

        prov = connector.provision_access("octo-bob", "sec-eng")
        assert prov["status"] == "success"

        rev = connector.revoke_access("octo-alice", "__ACCOUNT__")
        assert rev["status"] == "success"

    @patch("apps.systems.services.connectors.google_workspace.build")
    @patch("apps.systems.services.connectors.google_workspace.service_account.Credentials.from_service_account_info")
    def test_google_workspace_direct_group_grant_revoke_and_suspend(
        self, mock_creds: MagicMock, mock_build: MagicMock
    ) -> None:
        gw_sys = System.objects.create(
            name="Google Workspace Primary IdP",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GOOGLE_WORKSPACE,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"type": "service_account", "client_email": "sa@proj.iam"}),
            config={"subject_email": "admin@corp.example"},
            organization_id=self.org_id,
        )
        service = MagicMock()
        mock_build.return_value = service

        connector = ConnectorFactory.get_connector(gw_sys)
        res_grant = connector.provision_access("alice@corp.example", "aws-prod-admins@corp.example")
        assert res_grant["status"] == "success"
        assert service.members().insert.called

        res_rev = connector.revoke_access("alice@corp.example", "aws-prod-admins@corp.example")
        assert res_rev["status"] == "success"
        assert service.members().delete.called

        res_susp = connector.revoke_access("alice@corp.example", "__ACCOUNT__")
        assert res_susp["status"] == "success"
        assert service.users().update.called


@pytest.mark.django_db
class TestRipplingHRISCSVImport:
    """Validate Rippling-first agnostic HRIS CSV schema mapper and API upload."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)
        self.admin = User.objects.create_user(
            email="hr-sec@corp.example",
            password="StrongHrSecPassword!123",
            name="HR Sec Admin",
            role="COMPANY_ADMIN",
            organization_id=self.org_id,
        )

    def teardown_method(self) -> None:
        clear_current_organization_id()

    def test_rippling_csv_import_populates_users_and_system_of_truth(self) -> None:
        rippling_sys = System.objects.create(
            name="Rippling HRIS",
            type=System.SystemType.HRIS,
            connector_type=System.ConnectorType.HRIS_CSV,
            status=System.SystemStatus.ACTIVE,
            is_system_of_truth=True,
            credentials="{}",
            config={"preset": "rippling"},
            organization_id=self.org_id,
        )
        csv_bytes = (
            b"Employee ID,Work Email,Full Name,Department,Job Title,Manager Email,Employment Status\n"
            b"EMP-100,new.hire@corp.example,Nina Joiner,Security,Security Analyst,hr-sec@corp.example,ACTIVE\n"
            b"EMP-101,former.emp@corp.example,Larry Leaver,Sales,AE,hr-sec@corp.example,TERMINATED\n"
        )
        client = APIClient()
        client.force_authenticate(user=self.admin)
        upload = SimpleUploadedFile("rippling_export.csv", csv_bytes, content_type="text/csv")

        resp = client.post(
            f"/api/systems/{rippling_sys.id}/import_hris_csv/",
            data={"file": upload, "preset": "rippling"},
            format="multipart",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["rows_processed"] == 2
        assert User.objects.filter(email="new.hire@corp.example", department="Security", is_active=True).exists()
        assert User.objects.filter(email="former.emp@corp.example", is_active=False).exists()
        assert SystemUser.objects.filter(system=rippling_sys, email="new.hire@corp.example").exists()
