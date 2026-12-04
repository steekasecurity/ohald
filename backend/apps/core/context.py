from typing import Any, Optional
from asgiref.local import Local

_context = Local()


def set_current_organization_id(org_id: Optional[Any]) -> None:
    """Set the active tenant organization_id and clear any deny-all lock."""
    _context.organization_id = org_id
    _context.deny_all = False


def get_current_organization_id() -> Optional[Any]:
    """Return the active tenant organization_id, if set."""
    return getattr(_context, "organization_id", None)


def set_deny_all_context(enabled: bool = True) -> None:
    """Explicitly set or clear the deny-all TenantModel query flag."""
    if enabled:
        _context.organization_id = None
    _context.deny_all = enabled


def is_deny_all_context() -> bool:
    """Return True when the current request context explicitly denies TenantModel access."""
    return bool(getattr(_context, "deny_all", False))


def clear_current_organization_id() -> None:
    """Clear active tenant context and reset deny-all state."""
    if hasattr(_context, "organization_id"):
        del _context.organization_id
    if hasattr(_context, "deny_all"):
        del _context.deny_all
