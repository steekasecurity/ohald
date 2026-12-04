"""Shared type-safe parsing helpers for boolean flags and JSON dictionary payloads."""

import json
import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

_TRUTHY_STRINGS = {"1", "true", "yes", "on"}


def parse_bool(value: Any, default: bool = False) -> bool:
    """Coerce booleans, integers, or common truthy strings to a strict `bool`."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in _TRUTHY_STRINGS


def parse_json_dict(raw: Any) -> Dict[str, Any]:
    """Parse a JSON string or mapping into a `dict`, returning `{}` on invalid input."""
    if not raw:
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return dict(parsed) if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            logger.warning("Failed to parse JSON dictionary payload.")
            return {}
    return {}
