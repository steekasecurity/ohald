import json
import os
import requests
import keyring
from pathlib import Path
from typing import Dict, Any, Optional
from urllib.parse import urljoin

class OhladClient:
    """
    A simple client for the Ohlad API.
    """
    DEFAULT_API_URL = "http://localhost:8000"
    SERVICE_NAME = "ohlad-cli"

    def __init__(self, api_url: Optional[str] = None):
        self.config_dir = Path(os.environ.get("OHLAD_CONFIG_DIR") or (Path.home() / ".ohlad"))
        self.config_file = self.config_dir / "config.json"
        self.credentials_file = self.config_dir / "credentials.json"

        config = self._load_config()
        self.api_url = (
            api_url or os.environ.get("OHLAD_API_URL") or config.get("api_url", self.DEFAULT_API_URL)
        )

        self.token = os.environ.get("OHLAD_API_TOKEN") or self._get_secret("token")
        self.refresh_token = self._get_secret("refresh_token")

        self.session = requests.Session()
        if self.token:
            self.session.headers.update({"Authorization": f"Bearer {self.token}"})

    def _use_file_storage(self) -> bool:
        return os.environ.get("OHLAD_TOKEN_STORAGE", "").lower() == "file"

    def _load_file_secrets(self) -> Dict[str, Any]:
        if not self.credentials_file.exists():
            return {}
        try:
            return json.loads(self.credentials_file.read_text())
        except Exception:
            return {}

    def _save_file_secrets(self, data: Dict[str, Any]) -> None:
        self._ensure_config_dir()
        self.credentials_file.write_text(json.dumps(data, indent=2))
        try:
            os.chmod(self.credentials_file, 0o600)
        except OSError:
            pass

    def _get_secret(self, key: str) -> Optional[str]:
        if not self._use_file_storage():
            try:
                return keyring.get_password(self.SERVICE_NAME, key)
            except Exception:
                pass
        return self._load_file_secrets().get(key)

    def _set_secret(self, key: str, value: str) -> None:
        if not self._use_file_storage():
            try:
                keyring.set_password(self.SERVICE_NAME, key, value)
                return
            except Exception:
                pass
        secrets = self._load_file_secrets()
        secrets[key] = value
        self._save_file_secrets(secrets)

    def _delete_secret(self, key: str) -> None:
        if not self._use_file_storage():
            try:
                keyring.delete_password(self.SERVICE_NAME, key)
            except Exception:
                pass
        if self.credentials_file.exists():
            secrets = self._load_file_secrets()
            if key in secrets:
                del secrets[key]
                self._save_file_secrets(secrets)

    def _request(self, method: str, url: str, **kwargs):
        kwargs.setdefault("timeout", 30)
        response = self.session.request(method, url, **kwargs)
        if response.status_code == 401:
            refresh_token = self._get_secret("refresh_token") or self.refresh_token
            if refresh_token:
                self.refresh_token = refresh_token
                if self._refresh_token():
                    if "headers" in kwargs and "Authorization" in kwargs["headers"]:
                        kwargs["headers"]["Authorization"] = f"Bearer {self.token}"
                    return self.session.request(method, url, **kwargs)
        return response

    def _refresh_token(self) -> bool:
        """
        Uses the refresh token to get a new access token (persisting rotated refresh tokens).
        """
        if not self.refresh_token:
            return False

        refresh_url = urljoin(self.api_url, "/api/token/refresh/")
        try:
            response = requests.post(refresh_url, json={"refresh": self.refresh_token}, timeout=15)
            if response.status_code == 200:
                data = response.json()
                self.token = data["access"]
                self._set_secret("token", self.token)
                if data.get("refresh"):
                    self.refresh_token = data["refresh"]
                    self._set_secret("refresh_token", self.refresh_token)
                self.session.headers.update({"Authorization": f"Bearer {self.token}"})
                return True
        except Exception:
            pass
        return False

    def _ensure_config_dir(self):
        if not self.config_dir.exists():
            self.config_dir.mkdir(parents=True, exist_ok=True)

    def _load_config(self) -> Dict[str, Any]:
        if not self.config_file.exists():
            return {}
        try:
            with open(self.config_file, "r") as f:
                return json.load(f)
        except json.JSONDecodeError:
            return {}

    def _save_config(self, config: Dict[str, Any]):
        self._ensure_config_dir()
        current_config = self._load_config()
        current_config.update(config)
        with open(self.config_file, "w") as f:
            json.dump(current_config, f, indent=4)

    def logout(self):
        """
        Clears the tokens from the system keyring / credential store.
        """
        self._delete_secret("token")
        self._delete_secret("refresh_token")

        self.token = None
        self.refresh_token = None
        if "Authorization" in self.session.headers:
            del self.session.headers["Authorization"]

    def login(self, email: str, password: str, api_url: Optional[str] = None, totp_code: Optional[str] = None) -> Dict[str, Any]:
        """
        Authenticates with the API (supporting step-up TOTP MFA) and saves the token.
        """
        if api_url:
            self.api_url = api_url
        self._save_config({"api_url": self.api_url})

        if "Authorization" in self.session.headers:
            del self.session.headers["Authorization"]

        login_url = urljoin(self.api_url, "/api/users/login/")
        response = self.session.request("POST", login_url, json={"email": email, "password": password}, timeout=20)

        if response.status_code == 200:
            data = response.json()
            if data.get("success") and data.get("data", {}).get("requiresMFA"):
                if not totp_code:
                    raise PermissionError("TOTP MFA code required. Re-run with --totp <code>.")
                mfa_url = urljoin(self.api_url, "/api/users/login_mfa/")
                response = self.session.request(
                    "POST",
                    mfa_url,
                    json={"email": email, "password": password, "totpCode": totp_code},
                    timeout=20,
                )
                if response.status_code != 200:
                    raise Exception(f"MFA login failed: {response.status_code} {response.text}")
                data = response.json()

            if data.get("success") and data.get("data", {}).get("token"):
                token = data["data"]["token"]
                refresh_token = data["data"].get("refresh")
                self.token = token
                self.refresh_token = refresh_token

                self._set_secret("token", token)
                if refresh_token:
                    self._set_secret("refresh_token", refresh_token)

                self.session.headers.update({"Authorization": f"Bearer {token}"})
                return data["data"]["user"]
            raise Exception(f"Login failed: {data.get('message', 'Unknown error')}")
        raise Exception(f"Login failed: {response.status_code} {response.text}")

    def _get(self, url: str, **kwargs):
        return self._request("GET", url, **kwargs)

    def _post(self, url: str, **kwargs):
        return self._request("POST", url, **kwargs)

    def _patch(self, url: str, **kwargs):
        return self._request("PATCH", url, **kwargs)

    def _delete(self, url: str, **kwargs):
        return self._request("DELETE", url, **kwargs)

    def sync_system(self, system_id: int) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/systems/{system_id}/sync/")
        response = self._post(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Sync failed: {response.status_code} {response.text}")

    def ingest_data(self, system_id: int, data: Any, format: str = "json") -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/systems/{system_id}/ingest/")
        response = self._post(url, json={"data": data, "format": format})
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Ingest failed: {response.status_code} {response.text}")

    def request_slack_sync(self, system_id: int) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/systems/{system_id}/request_slack_sync/")
        response = self._post(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Slack sync request failed: {response.status_code} {response.text}")

    def start_review(
        self, name: str, system_ids: list[int], review_scope: str = "ALL_ACCESS"
    ) -> Dict[str, Any]:
        url = urljoin(self.api_url, "/api/campaigns/start/")
        response = self._post(
            url,
            json={"name": name, "system_ids": system_ids, "review_scope": review_scope},
        )
        if response.status_code == 201:
            return response.json()
        raise Exception(f"Start review failed: {response.status_code} {response.text}")

    def get_systems(self) -> list[Dict[str, Any]]:
        url = urljoin(self.api_url, "/api/systems/")
        response = self._get(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to fetch systems: {response.status_code} {response.text}")

    def get_campaigns(self) -> list[Dict[str, Any]]:
        url = urljoin(self.api_url, "/api/campaigns/")
        response = self._get(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to fetch campaigns: {response.status_code} {response.text}")

    def get_recommendations(self, campaign_id: int) -> list[Dict[str, Any]]:
        url = urljoin(self.api_url, f"/api/recommendations/?campaign={campaign_id}")
        response = self._get(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to fetch recommendations: {response.status_code} {response.text}")

    def create_system(self, name: str, type: str, connector_type: str, credentials: str, is_truth: bool, account_id: Optional[str] = None, config: Optional[Dict[str, Any]] = None, owner_email: Optional[str] = None) -> Dict[str, Any]:
        url = urljoin(self.api_url, "/api/systems/")
        payload: Dict[str, Any] = {
            "name": name,
            "type": type,
            "connector_type": connector_type,
            "credentials": credentials,
            "is_system_of_truth": is_truth,
            "status": "ACTIVE",
            "connection_method": "API",
            "config": config or {},
            "system_owner_email": owner_email,
        }
        if account_id:
            payload["accounts"] = [{"account_id": account_id, "name": f"Default Account ({account_id})"}]
        response = self._post(url, json=payload)
        if response.status_code == 201:
            return response.json()
        raise Exception(f"Failed to create system: {response.status_code} {response.text}")

    def add_account(self, system_id: int, account_id: str, name: str) -> Dict[str, Any]:
        url = urljoin(self.api_url, "/api/accounts/")
        response = self._post(url, json={"system": system_id, "account_id": account_id, "name": name})
        if response.status_code == 201:
            return response.json()
        raise Exception(f"Failed to add account: {response.status_code} {response.text}")

    def delete_system(self, system_id: int) -> bool:
        url = urljoin(self.api_url, f"/api/systems/{system_id}/")
        return self._delete(url).status_code == 204

    def update_system_status(self, system_id: int, status: str) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/systems/{system_id}/")
        response = self._patch(url, json={"status": status})
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to update system status: {response.status_code} {response.text}")

    def delete_account(self, account_pk: int) -> bool:
        url = urljoin(self.api_url, f"/api/accounts/{account_pk}/")
        return self._delete(url).status_code == 204

    def update_account_status(self, account_pk: int, status: str) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/accounts/{account_pk}/")
        response = self._patch(url, json={"status": status})
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to update account status: {response.status_code} {response.text}")

    def complete_campaign(self, campaign_id: int) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/campaigns/{campaign_id}/complete/")
        response = self._post(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to complete campaign: {response.status_code} {response.text}")

    def configure_organization(self, org_id: str, name: Optional[str] = None, notification_channel: Optional[str] = None) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/organizations/{org_id}/")
        payload = {}
        if name:
            payload["name"] = name
        if notification_channel:
            payload["slack_notification_channel"] = notification_channel
        response = self._patch(url, json=payload)
        if response.status_code == 200:
            return response.json()
        response = self._post(urljoin(self.api_url, "/api/organizations/"), json={
            "id": org_id,
            "name": name or "Default Organization",
            "slack_notification_channel": notification_channel,
        })
        if response.status_code == 201:
            return response.json()
        raise Exception(f"Failed to configure organization: {response.status_code} {response.text}")

    def get_report(self, campaign_id: int) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/campaigns/{campaign_id}/report/")
        response = self._get(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to fetch report: {response.status_code} {response.text}")

    def get_verifications(self) -> list[Dict[str, Any]]:
        url = urljoin(self.api_url, "/api/verifications/")
        response = self._get(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to fetch verifications: {response.text}")

    def approve_verification(self, verification_id: int) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/verifications/{verification_id}/approve/")
        response = self._post(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to approve verification: {response.text}")

    def reject_verification(self, verification_id: int) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/verifications/{verification_id}/reject/")
        response = self._post(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to reject verification: {response.text}")

    def verify_audit_ledger(self) -> Dict[str, Any]:
        url = urljoin(self.api_url, "/api/auditlogs/verify/")
        response = self._get(url)
        if response.status_code in (200, 409):
            return response.json()
        raise Exception(f"Ledger verification failed: {response.status_code} {response.text}")

    def create_policy(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = urljoin(self.api_url, "/api/policies/")
        response = self._post(url, json=payload)
        if response.status_code == 201:
            return response.json()
        raise Exception(f"Failed to create policy: {response.status_code} {response.text}")

    def reconcile_tickets(self) -> Dict[str, Any]:
        url = urljoin(self.api_url, "/api/lifecycle-actions/reconcile_tickets/")
        response = self._post(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to reconcile tickets: {response.status_code} {response.text}")

    def discover_salesforce_user(self, system_id: int, source_user: str) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/systems/{system_id}/discover_salesforce_user/")
        response = self._get(url, params={"source_user": source_user})
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Salesforce user discovery failed: {response.status_code} {response.text}")

    def list_workspace_aliases(self, system_id: int, primary_email: str) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/systems/{system_id}/workspace_aliases/")
        response = self._get(url, params={"user_email": primary_email})
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to list Workspace aliases: {response.status_code} {response.text}")

    def get_policies(self) -> list[Dict[str, Any]]:
        url = urljoin(self.api_url, "/api/policies/")
        response = self._get(url)
        if response.status_code == 200:
            return response.json()
        return []

    def get_deprovisioning_requests(self) -> list[Dict[str, Any]]:
        url = urljoin(self.api_url, "/api/deprovisioning/")
        response = self._get(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to fetch deprovisioning requests: {response.text}")

    def execute_deprovisioning(self, pending_id: int) -> Dict[str, Any]:
        self._post(urljoin(self.api_url, f"/api/deprovisioning/{pending_id}/approve/"))
        url = urljoin(self.api_url, f"/api/deprovisioning/{pending_id}/execute/")
        response = self._post(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to execute deprovisioning: {response.text}")

    def get_discovered_systems(self) -> list[Dict[str, Any]]:
        url = urljoin(self.api_url, "/api/discovered-systems/")
        response = self._get(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to fetch discovered systems: {response.text}")

    def ignore_discovered_system(self, discovered_id: int) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/discovered-systems/{discovered_id}/ignore/")
        response = self._post(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to ignore system: {response.text}")

    def ask_analyst(self, query: str) -> str:
        url = urljoin(self.api_url, "/api/ask/")
        response = self._post(url, json={"query": query})
        if response.status_code == 200:
            return response.json().get("answer", "No answer provided.")
        raise Exception(f"AI Analyst failed: {response.text}")

    def generate_connector(
        self,
        system_name: str,
        base_url: Optional[str] = None,
        auth_type: Optional[str] = None,
        openapi_spec: Optional[Any] = None,
        sample_user_json: Optional[Any] = None,
        docs_hint: Optional[str] = None,
        create_system: bool = False,
        credentials: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        url = urljoin(self.api_url, "/api/systems/generate_connector/")
        payload = {
            "system_name": system_name,
            "base_url": base_url,
            "auth_type": auth_type,
            "openapi_spec": openapi_spec,
            "sample_user_json": sample_user_json,
            "docs_hint": docs_hint,
            "create_system": create_system,
            "credentials": credentials or {},
        }
        response = self._post(url, json=payload)
        if response.status_code in (200, 201):
            return response.json()
        raise Exception(f"Connector generation failed: {response.status_code} {response.text}")

    def preview_connector(
        self, manifest: Dict[str, Any], credentials: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        url = urljoin(self.api_url, "/api/systems/preview_connector/")
        response = self._post(url, json={"manifest": manifest, "credentials": credentials or {}})
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Connector preview failed: {response.status_code} {response.text}")

    def import_hris_csv(
        self, system_id: int, csv_text: str, preset: str = "rippling"
    ) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/systems/{system_id}/import_hris_csv/")
        response = self._post(url, json={"csv_text": csv_text, "preset": preset})
        if response.status_code == 200:
            return response.json()
        raise Exception(f"HRIS CSV import failed: {response.status_code} {response.text}")

    def get_lifecycle_actions(self) -> list[Dict[str, Any]]:
        url = urljoin(self.api_url, "/api/lifecycle-actions/")
        response = self._get(url)
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to fetch lifecycle actions: {response.text}")

    def approve_and_execute_lifecycle_action(self, action_id: int) -> Dict[str, Any]:
        self._post(urljoin(self.api_url, f"/api/lifecycle-actions/{action_id}/approve/"))
        response = self._post(urljoin(self.api_url, f"/api/lifecycle-actions/{action_id}/execute/"))
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Failed to execute lifecycle action: {response.text}")

    def clone_salesforce_user(
        self,
        system_id: int,
        source_user: str,
        target_email: str,
        first_name: str = "",
        last_name: str = "",
        dry_run: bool = True,
    ) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/systems/{system_id}/clone_salesforce_user/")
        response = self._post(
            url,
            json={
                "source_user": source_user,
                "target_email": target_email,
                "target_first_name": first_name,
                "target_last_name": last_name,
                "dry_run": dry_run,
            },
        )
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Salesforce user clone failed: {response.status_code} {response.text}")

    def assign_zoom_phone(
        self,
        system_id: int,
        user_email: str,
        preferred_area_code: Optional[str] = None,
        site_id: Optional[str] = None,
        dry_run: bool = True,
    ) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/systems/{system_id}/assign_zoom_phone/")
        response = self._post(
            url,
            json={
                "user_email": user_email,
                "preferred_area_code": preferred_area_code,
                "site_id": site_id,
                "dry_run": dry_run,
            },
        )
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Zoom Phone assignment failed: {response.status_code} {response.text}")

    def manage_workspace_alias(
        self,
        system_id: int,
        primary_email: str,
        alias_email: str,
        action: str = "add",
        dry_run: bool = True,
    ) -> Dict[str, Any]:
        url = urljoin(self.api_url, f"/api/systems/{system_id}/workspace_aliases/")
        response = self._post(
            url,
            json={
                "action": action,
                "primary_email": primary_email,
                "alias_email": alias_email,
                "dry_run": dry_run,
            },
        )
        if response.status_code == 200:
            return response.json()
        raise Exception(f"Google Workspace alias operation failed: {response.status_code} {response.text}")
