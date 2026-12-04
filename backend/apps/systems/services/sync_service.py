"""System API synchronization and shadow SaaS discovery service."""

import logging
from typing import Optional

from ..models import DiscoveredSystem, System
from .connectors.registry import CONNECTOR_REGISTRY
from .slack_service import SlackService
from .slack_sync_service import SystemSyncService

logger = logging.getLogger(__name__)


class SyncService:
    """Service for syncing data from connected systems using registered connectors."""

    def sync_system(self, system_id: int, requester_id: Optional[str] = "SYSTEM") -> dict:
        """Sync a system via its API connector, falling back to Slack HITL if needed."""
        try:
            system = System.objects.get(id=system_id)
            logger.info("Starting sync for system: %s (ID: %s)", system.name, system_id)
            key = (system.connector_type or system.type).lower()
            connector_class = CONNECTOR_REGISTRY.get(key)
            if not connector_class:
                logger.error("No connector found for system: %s (key=%s)", system.name, key)
                self._trigger_slack_fallback(system, requester_id, "No API connector implemented.")
                return {"status": "fallback_slack", "reason": f"No API connector for {key}"}

            connector = connector_class(system)
            try:
                stats = connector.sync()
                logger.info("API Sync completed for %s. Stats: %s", system.name, stats)
                self._run_discovery(connector)
                return stats if isinstance(stats, dict) else {"status": "synced"}
            except Exception as exc:
                logger.warning("API Sync failed for %s: %s. Falling back to Slack.", system.name, exc)
                self._trigger_slack_fallback(system, requester_id, str(exc))
                return {"status": "failed", "error": str(exc)}
        except System.DoesNotExist:
            logger.error("System with ID %s does not exist.", system_id)
            return {"status": "failed", "error": "System does not exist."}
        except Exception as exc:
            logger.error("Unexpected error in sync_system %s: %s", system_id, exc, exc_info=True)
            return {"status": "failed", "error": str(exc)}

    def _run_discovery(self, connector) -> None:
        """Execute shadow SaaS discovery for a connector and stage newly discovered apps."""
        try:
            discovered = connector.discover()
            if not discovered:
                return
            existing_ids = set(
                System.objects.filter(organization_id=connector.system.organization_id).values_list(
                    "external_id", flat=True
                )
            )
            existing_discovered = set(
                DiscoveredSystem.objects.filter(source_hub=connector.system).values_list(
                    "external_id", flat=True
                )
            )
            new_count = 0
            for item in discovered:
                ext_id = item["external_id"]
                if ext_id and ext_id not in existing_ids and ext_id not in existing_discovered:
                    DiscoveredSystem.objects.create(
                        organization_id=connector.system.organization_id,
                        name=item["name"],
                        external_id=ext_id,
                        system_type=item["type"],
                        source_hub=connector.system,
                    )
                    new_count += 1
            if new_count > 0:
                logger.info("DISCOVERY: Found %d shadow systems via %s", new_count, connector.system.name)
        except Exception as exc:
            logger.warning("Discovery failed for %s: %s", connector.system.name, exc)

    def _trigger_slack_fallback(
        self, system: System, requester_id: Optional[str], reason: str
    ) -> None:
        """Initiate Slack HITL evidence collection when API sync fails."""
        logger.info("FALLBACK: Initiating Slack collection for %s. Reason: %s", system.name, reason)
        if system.connector_type == System.ConnectorType.DISCONNECTED:
            return
        try:
            SystemSyncService().initiate_request(system.id, str(requester_id or "SYSTEM"))
        except Exception as exc:
            logger.error("Failed to trigger Slack fallback for %s: %s", system.name, exc)


__all__ = ["SyncService", "SystemSyncService", "SlackService"]
