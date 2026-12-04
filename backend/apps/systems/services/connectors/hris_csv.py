"""Connector wrapper for Rippling / Agnostic HRIS CSV push imports."""

from typing import Any, Dict

from .base import BaseConnector


class HRISCSVConnector(BaseConnector):
    """Push-based HRIS CSV connector supporting Rippling, Workday, BambooHR, and custom mappings."""

    SUPPORTS_SNAPSHOT_PRUNING = False

    def _validate_credentials(self) -> bool:
        return True

    def test_connection(self) -> bool:
        return True

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        return {"status": "ready_for_csv_import", "users_synced": 0}

    def ingest(self, data: Any, **kwargs: Any) -> Dict[str, Any]:
        from apps.systems.services.hris_csv_service import HRISCSVService

        preset = (self.system.config or {}).get("preset", "rippling")
        if isinstance(data, str):
            return HRISCSVService().import_csv_text(self.system, data, preset=preset)
        raise ValueError("HRIS_CSV connector expects CSV text content.")
