"""Abstract base class for all enterprise system connectors."""

from abc import ABC, abstractmethod
import json
import logging
from typing import Any, Dict, List

from django.db.models import Q
from django.utils import timezone

from apps.core.utils.http_safety import SafeHTTPSession
from apps.systems.models import System, SystemUser
from apps.systems.services.identity_registry import IdentityRegistryService

logger = logging.getLogger(__name__)


class BaseConnector(ABC):
    """Template-method base class for pull/push sync and adaptive provisioning/revocation."""

    SUPPORTS_SNAPSHOT_PRUNING: bool = True

    def __init__(self, system: System) -> None:
        self.system = system
        self.registry = IdentityRegistryService()
        self.session = SafeHTTPSession()
        self.credentials = self._load_credentials()

    def _load_credentials(self) -> Dict[str, Any]:
        """Load JSON credentials from EncryptedTextField."""
        try:
            if not self.system.credentials:
                return {}
            return json.loads(self.system.credentials)
        except json.JSONDecodeError:
            logger.error("Invalid JSON credentials for system %s", self.system.name)
            return {}
        except Exception as exc:
            logger.error("Error loading credentials for system %s: %s", self.system.name, exc)
            return {}

    def _validate_credentials(self) -> bool:
        """Basic credential presence check; subclasses may override."""
        return bool(self.credentials)

    def resolve_system_user(self, external_id_or_email: str) -> SystemUser | None:
        """Look up a `SystemUser` on `self.system` by `user_id` or case-insensitive `email`."""
        token = (external_id_or_email or "").strip()
        if not token:
            return None
        return SystemUser.all_objects.filter(system=self.system).filter(
            Q(user_id=token) | Q(email__iexact=token)
        ).first()

    @property
    def is_demo_mode(self) -> bool:
        """Return True if system is explicitly flagged as an offline sandbox demo system."""
        return bool((self.system.config or {}).get("demo_mode"))

    def sync(self) -> Dict[str, Any]:
        """Execute system synchronization with lifecycle status transitions."""
        if self.is_demo_mode:
            count = SystemUser.all_objects.filter(system=self.system).count()
            self.system.last_sync = timezone.now()
            self.system.status = System.SystemStatus.ACTIVE
            self.system.save(update_fields=["last_sync", "status"])
            return {"status": "synced", "users_synced": count, "mode": "demo_sandbox"}

        if not self._validate_credentials():
            logger.error("Cannot sync system %s: Invalid or missing credentials", self.system.name)
            self.system.status = System.SystemStatus.INACTIVE
            self.system.save()
            return {"status": "failed", "reason": "Invalid or missing credentials"}

        try:
            self.system.status = System.SystemStatus.SYNCING
            self.system.save()
            sync_started_at = timezone.now()
            stats = self._fetch_and_process_data()
            if (
                self.SUPPORTS_SNAPSHOT_PRUNING
                and isinstance(stats, dict)
                and stats.get("status")
                not in ("failed", "skipped", "ready_for_csv_import", "manual_collection_initiated")
            ):
                self._prune_absent_identities(sync_started_at, stats)
            self.system.last_sync = timezone.now()
            self.system.status = System.SystemStatus.ACTIVE
            self.system.save()
            return stats
        except Exception as exc:
            logger.exception("Sync failed for system %s: %s", self.system.name, exc)
            self.system.status = System.SystemStatus.INACTIVE
            self.system.save()
            raise

    @abstractmethod
    def _fetch_and_process_data(self) -> Dict[str, Any]:
        """Fetch identities and entitlements and persist via IdentityRegistryService."""

    @abstractmethod
    def test_connection(self) -> bool:
        """Return True if connectivity and credentials are valid."""

    def ingest(self, data: Any, **kwargs: Any) -> Dict[str, Any]:
        """Push-based ingestion entrypoint for disconnected/CSV systems."""
        raise NotImplementedError(f"{self.__class__.__name__} does not support ingestion.")

    def discover(self) -> List[Dict[str, Any]]:
        """Optional peer/sub-account discovery hook."""
        return []

    def _prune_absent_identities(self, sync_started_at, stats: Dict[str, Any]) -> None:
        """Mark previously active SystemUsers absent from a completed snapshot sync as inactive."""
        from apps.systems.models import SystemAccess

        if stats.get("users_synced", 0) > 0 and not SystemUser.all_objects.filter(
            system=self.system, updated_at__gte=sync_started_at
        ).exists():
            return

        stale_users = list(
            SystemUser.all_objects.filter(system=self.system, updated_at__lt=sync_started_at).exclude(
                status__in=["inactive", "INACTIVE", "terminated", "TERMINATED"]
            )
        )
        deactivated = 0
        for su in stale_users:
            su.status = "inactive"
            su.save(update_fields=["status", "updated_at"])
            deactivated += 1

        stale_access_qs = SystemAccess.all_objects.filter(
            user__system=self.system, updated_at__lt=sync_started_at
        )
        pruned_access, _ = stale_access_qs.delete()
        stats["users_deactivated"] = deactivated
        stats["access_records_pruned"] = pruned_access

    def _resolve_idp_identity(self, external_id: str) -> str:
        """Resolve non-email downstream user_id to SystemUser.email for IDP_MAPPED delegation."""
        if "@" in external_id:
            return external_id
        email = (
            SystemUser.all_objects.filter(system=self.system, user_id=external_id)
            .values_list("email", flat=True)
            .first()
        )
        return email or external_id

    def _dispatch_access_change(
        self, action: str, external_id: str, role_or_group: str, dry_run: bool = False
    ) -> Dict[str, Any]:
        """Shared dispatcher for `DIRECT` vs `IDP_MAPPED` provisioning and revocation."""
        config = self.system.config or {}
        strategy = str(config.get("provisioning_strategy", "DIRECT") or "DIRECT").upper()

        if dry_run:
            return {
                "status": "dry_run",
                "action": action,
                "strategy": strategy,
                "system": self.system.name,
                "external_id": external_id,
                "role_or_group": role_or_group,
                "mapped_idp_system_id": config.get("mapped_idp_system_id"),
                "mapped_idp_group_name": config.get("mapped_idp_group_name"),
            }

        if strategy == "IDP_MAPPED":
            idp_id = config.get("mapped_idp_system_id")
            mapped_group_name = config.get("mapped_idp_group_name", role_or_group)
            if idp_id:
                idp_system = System.all_objects.filter(
                    id=idp_id, organization_id=self.system.organization_id
                ).first()
                if not idp_system:
                    return {
                        "status": "failed",
                        "error": f"Mapped IDP system {idp_id} not found in tenant (cross-tenant reference blocked).",
                    }
                from apps.systems.services.connector_factory import ConnectorFactory

                idp_connector = ConnectorFactory.get_connector(idp_system)
                resolved_id = self._resolve_idp_identity(external_id)
                if action == "PROVISION":
                    return idp_connector.provision_access(resolved_id, mapped_group_name)
                return idp_connector.revoke_access(resolved_id, mapped_group_name)

        if self.is_demo_mode:
            if strategy == "ITSM_TICKET":
                return {"status": "manual_required", "error": f"{self.system.name} requires ITSM ticket."}
            if action == "PROVISION":
                email = external_id if "@" in external_id else f"{external_id}@steekasecurity.demo"
                SystemUser.all_objects.update_or_create(
                    system=self.system,
                    user_id=external_id,
                    defaults={
                        "organization_id": self.system.organization_id,
                        "email": email,
                        "name": email.split("@")[0].replace(".", " ").title(),
                        "role": role_or_group or "Member",
                        "status": "active",
                    },
                )
            elif su := self.resolve_system_user(external_id):
                if role_or_group in ("__ACCOUNT__", "", None):
                    su.status = "suspended"
                else:
                    su.role = "member"
                su.save(update_fields=["status", "role", "updated_at"])
            return {"status": "success", "mode": "demo_sandbox", "external_id": external_id}

        if action == "PROVISION":
            return self._execute_direct_provisioning(external_id, role_or_group)
        return self._execute_direct_revocation(external_id, role_or_group)

    def provision_access(
        self, external_id: str, role_or_group: str, dry_run: bool = False
    ) -> Dict[str, Any]:
        """Provision access directly or via IDP_MAPPED group assignment, honoring dry_run."""
        return self._dispatch_access_change("PROVISION", external_id, role_or_group, dry_run)

    def revoke_access(
        self, external_id: str, role_or_group: str, dry_run: bool = False
    ) -> Dict[str, Any]:
        """Revoke access directly or via IDP_MAPPED group removal, honoring dry_run."""
        return self._dispatch_access_change("REVOKE", external_id, role_or_group, dry_run)

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Default honest fallback when concrete connector lacks direct write endpoints."""
        return {
            "status": "manual_required",
            "error": (
                f"{self.system.name} ({self.system.connector_type}) requires ITSM fulfillment "
                f"or IDP_MAPPED group delegation for provisioning."
            ),
        }

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Default honest fallback when concrete connector lacks direct write endpoints."""
        return {
            "status": "manual_required",
            "error": (
                f"{self.system.name} ({self.system.connector_type}) requires ITSM fulfillment "
                f"or IDP_MAPPED group delegation for revocation."
            ),
        }
