"""GCP Cloud IAM & Resource Manager Connector with direct IAM policy provisioning/revocation."""

import logging
from typing import Any, Dict, List

from google.cloud import iam_admin_v1
from google.oauth2 import service_account

from apps.systems.models import System, SystemUser
from .base import BaseConnector

logger = logging.getLogger(__name__)


class GCPConnector(BaseConnector):
    """Synchronizes GCP Service Accounts & Project IAM bindings and mutates IAM policies."""

    def __init__(self, system: System) -> None:
        super().__init__(system)
        self.project_id = self.credentials.get("project_id")

    def _validate_credentials(self) -> bool:
        return bool(self.credentials and self.project_id)

    def _get_client(self):
        creds = service_account.Credentials.from_service_account_info(self.credentials)
        return iam_admin_v1.IAMClient(credentials=creds)

    def _get_crm_client(self):
        from googleapiclient import discovery

        creds = service_account.Credentials.from_service_account_info(
            self.credentials, scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        return discovery.build("cloudresourcemanager", "v1", credentials=creds)

    def test_connection(self) -> bool:
        if not self._validate_credentials():
            return False
        try:
            client = self._get_client()
            req = iam_admin_v1.ListServiceAccountsRequest(
                name=f"projects/{self.project_id}", page_size=1
            )
            client.list_service_accounts(request=req)
            return True
        except Exception as exc:
            logger.error(f"GCP connection test failed for {self.system.name}: {exc}")
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        stats = {
            "users_synced": 0,
            "groups_synced": 0,
            "access_records_synced": 0,
            "projects_synced": 0,
        }
        target_projects = []
        if self.project_id:
            target_projects.append({"projectId": self.project_id, "name": self.project_id})
        else:
            try:
                crm = self._get_crm_client()
                req = crm.projects().list()
                while req is not None:
                    resp = req.execute()
                    for proj in resp.get("projects", []):
                        if proj["lifecycleState"] == "ACTIVE":
                            target_projects.append(
                                {
                                    "projectId": proj["projectId"],
                                    "name": proj.get("name", proj["projectId"]),
                                }
                            )
                    req = crm.projects().list_next(previous_request=req, previous_response=resp)
            except Exception as exc:
                logger.warning(f"Failed to list GCP projects for {self.system.name}: {exc}")

        if not target_projects:
            raise RuntimeError("No accessible GCP projects found")

        client = self._get_client()
        for project_info in target_projects:
            project_id = project_info["projectId"]
            sys_account = self.registry.register_account(
                system=self.system, account_id=project_id, name=project_info["name"]
            )
            stats["projects_synced"] += 1

            try:
                req = iam_admin_v1.ListServiceAccountsRequest(name=f"projects/{project_id}")
                for account in client.list_service_accounts(request=req):
                    self.registry.register_user(
                        system=self.system,
                        account=sys_account,
                        user_id=account.unique_id,
                        name=account.display_name or account.email,
                        email=account.email,
                        user_type=SystemUser.UserType.SERVICE_ACCOUNT,
                        status="disabled" if account.disabled else "active",
                        raw_data={
                            "description": account.description,
                            "oauth2_client_id": account.oauth2_client_id,
                            "project_id": project_id,
                        },
                    )
                    stats["users_synced"] += 1
            except Exception as exc:
                logger.error(f"Failed to sync service accounts for project {project_id}: {exc}")

            try:
                crm = self._get_crm_client()
                policy = crm.projects().getIamPolicy(resource=project_id, body={}).execute()
                for binding in policy.get("bindings", []):
                    role = binding["role"]
                    for member in binding["members"]:
                        m_type, m_id = member.split(":", 1) if ":" in member else ("unknown", member)
                        u_type = (
                            SystemUser.UserType.HUMAN
                            if m_type == "user"
                            else SystemUser.UserType.SERVICE_ACCOUNT
                        )
                        sys_user = self.registry.register_user(
                            system=self.system,
                            account=sys_account,
                            user_id=m_id,
                            name=m_id,
                            email=m_id if "@" in m_id else f"{m_id}@gcp-internal",
                            user_type=u_type,
                            status="active",
                        )
                        stats["users_synced"] += 1
                        self.registry.register_access(
                            user=sys_user,
                            account=sys_account,
                            resource_type="project_role",
                            resource_id=role,
                            access_level=role,
                            metadata={"project_id": project_id},
                        )
                        stats["access_records_synced"] += 1
            except Exception as exc:
                logger.error(f"Failed to sync IAM policies for project {project_id}: {exc}")
        return stats

    def discover(self) -> List[Dict[str, Any]]:
        discovered = []
        try:
            crm = self._get_crm_client()
            req = crm.projects().list()
            while req is not None:
                resp = req.execute()
                for proj in resp.get("projects", []):
                    discovered.append(
                        {
                            "name": proj.get("name", proj["projectId"]),
                            "external_id": proj["projectId"],
                            "type": "GCP_PROJECT",
                            "status": proj["lifecycleState"],
                        }
                    )
                req = crm.projects().list_next(previous_request=req, previous_response=resp)
            return discovered
        except Exception as exc:
            logger.warning(f"GCP Discovery failed for {self.system.name}: {exc}")
            return []

    @staticmethod
    def _format_member(external_id: str) -> str:
        if external_id.startswith(("user:", "serviceAccount:", "group:")):
            return external_id
        if external_id.endswith(".gserviceaccount.com"):
            return f"serviceAccount:{external_id}"
        return f"user:{external_id}"

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self.project_id:
            return {"status": "failed", "error": "GCP project_id is required for IAM provisioning."}
        try:
            crm = self._get_crm_client()
            policy = crm.projects().getIamPolicy(resource=self.project_id, body={}).execute()
            role = role_or_group if role_or_group.startswith("roles/") else f"roles/{role_or_group}"
            member = self._format_member(external_id)
            bindings = policy.setdefault("bindings", [])
            matched = next((b for b in bindings if b.get("role") == role), None)
            if matched is None:
                bindings.append({"role": role, "members": [member]})
            elif member not in matched.setdefault("members", []):
                matched["members"].append(member)
            crm.projects().setIamPolicy(resource=self.project_id, body={"policy": policy}).execute()
            return {"status": "success", "member": member, "role": role}
        except Exception as exc:
            logger.error("GCP IAM provisioning failed for %s: %s", external_id, exc)
            return {"status": "failed", "error": str(exc)}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self.project_id:
            return {"status": "failed", "error": "GCP project_id is required for IAM revocation."}
        try:
            crm = self._get_crm_client()
            policy = crm.projects().getIamPolicy(resource=self.project_id, body={}).execute()
            member = self._format_member(external_id)
            target_role = (
                None
                if role_or_group in ("__ACCOUNT__", "member", "")
                else (role_or_group if role_or_group.startswith("roles/") else f"roles/{role_or_group}")
            )
            new_bindings = []
            removed_any = False
            for b in policy.get("bindings", []):
                if target_role is None or b.get("role") == target_role:
                    before = list(b.get("members", []))
                    b["members"] = [m for m in before if m != member]
                    if len(b["members"]) < len(before):
                        removed_any = True
                if b.get("members"):
                    new_bindings.append(b)
            if target_role is not None and not removed_any:
                return {
                    "status": "failed",
                    "error": f"No matching GCP IAM binding '{target_role}' found for {member}.",
                }
            policy["bindings"] = new_bindings
            crm.projects().setIamPolicy(resource=self.project_id, body={"policy": policy}).execute()
            return {"status": "success", "member": member}
        except Exception as exc:
            logger.error("GCP IAM revocation failed for %s: %s", external_id, exc)
            return {"status": "failed", "error": str(exc)}
