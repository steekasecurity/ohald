"""Deterministic identity lifecycle audit rules (Orphan, Terminated, Stale, Machine, Active)."""

from typing import Any, Dict, Optional

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .base import BaseAuditRule


class OrphanAccountRule(BaseAuditRule):
    """Flag target accounts absent from the HRIS Source of Truth."""

    def evaluate(
        self, user: Dict[str, Any], hris_user: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        if hris_user is not None:
            return None

        email = (user.get("email") or user.get("mail", "")).lower().strip()
        user_type = user.get("user_type", "HUMAN")
        user_id = user.get("user_id") or email
        access_level = user.get("role") or user.get("title") or "User"

        if user_type == "HUMAN":
            action = "REVOKE"
            citation = f"Deterministic: Human user {email} not found in HRIS (Orphan Account)."
        else:
            action = "DOWNGRADE"
            citation = (
                f"Deterministic: Service account {email} not found in HRIS. "
                "Flagged for manual ownership verification."
            )

        return {
            "user_id": user_id,
            "email": email,
            "access_level": access_level,
            "ai_action": action,
            "ai_citation": citation,
            "matching_evidence": {
                "source": "deterministic",
                "reason": "orphan_account",
                "user_type": user_type,
                "hris_match": False,
            },
        }


class TerminatedUserRule(BaseAuditRule):
    """Mandate revocation for identities marked terminated/offboarded in HRIS."""

    def evaluate(
        self, user: Dict[str, Any], hris_user: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        if hris_user is None:
            return None

        hris_status = str(hris_user.get("status", "active")).lower().strip()
        if hris_status not in (
            "terminated",
            "deactivated",
            "inactive",
            "offboarded",
            "suspended",
            "disabled",
            "separated",
        ):
            return None

        email = (user.get("email") or user.get("mail", "")).lower().strip()
        return {
            "user_id": user.get("user_id") or email,
            "email": email,
            "access_level": user.get("role") or user.get("title") or "User",
            "ai_action": "REVOKE",
            "ai_citation": f"Deterministic: User status is {hris_status} in HRIS.",
            "matching_evidence": {
                "source": "deterministic",
                "reason": "terminated_user",
                "hris_status": hris_status,
                "hris_match": True,
            },
        }


class StaleIdentityRule(BaseAuditRule):
    """Flag identities inactive for > 90 days."""

    def evaluate(
        self, user: Dict[str, Any], hris_user: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        last_login = user.get("last_login")
        if isinstance(last_login, str):
            last_login = parse_datetime(last_login)
        if not last_login:
            return None

        days_inactive = (timezone.now() - last_login).days
        if days_inactive <= 90:
            return None

        email = (user.get("email") or user.get("mail", "")).lower().strip()
        return {
            "user_id": user.get("user_id") or email,
            "email": email,
            "access_level": user.get("role") or user.get("title") or "User",
            "ai_action": "REVOKE",
            "ai_citation": f"Deterministic: Identity has been inactive for {days_inactive} days.",
            "matching_evidence": {
                "source": "deterministic",
                "reason": "stale_account",
                "days_inactive": days_inactive,
                "last_activity": str(last_login),
            },
        }


class MachineRiskRule(BaseAuditRule):
    """Evaluate over-privileged or dormant non-human service accounts."""

    def evaluate(
        self, user: Dict[str, Any], hris_user: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        if user.get("user_type", "HUMAN") != "SERVICE_ACCOUNT":
            return None

        access_level = user.get("role") or user.get("title") or "User"
        is_admin = any(kw in access_level.lower() for kw in ("admin", "owner", "full", "root"))

        last_login = user.get("last_login")
        if isinstance(last_login, str):
            last_login = parse_datetime(last_login)

        days_inactive = (timezone.now() - last_login).days if last_login else 0
        is_stale = bool(last_login and days_inactive > 90)
        if not is_admin and not is_stale:
            return None

        email = (user.get("email") or user.get("mail", "")).lower().strip()
        if is_admin and is_stale:
            action = "REVOKE"
            citation = (
                f"CRITICAL: Stale High-Privilege Service Account. "
                f"Last activity was {days_inactive} days ago."
            )
        elif is_admin:
            action = "DOWNGRADE"
            citation = (
                f"Deterministic: Service account holds administrative privileges ({access_level}). "
                "Verify if scoped access is possible."
            )
        else:
            action = "REVOKE"
            citation = f"Deterministic: Service account has been inactive for {days_inactive} days."

        return {
            "user_id": user.get("user_id") or email,
            "email": email,
            "access_level": access_level,
            "ai_action": action,
            "ai_citation": citation,
            "matching_evidence": {
                "source": "deterministic",
                "reason": (
                    "high_privilege_service_account" if is_admin else "stale_service_account"
                ),
                "access_level": access_level,
                "is_stale": is_stale,
                "risk": "HIGH" if is_admin else "MEDIUM",
            },
        }


class ActiveUserRule(BaseAuditRule):
    """Approve baseline access for active HRIS-matched users passing all risk rules."""

    def evaluate(
        self, user: Dict[str, Any], hris_user: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        if hris_user is None:
            return None

        hris_status = str(hris_user.get("status", "active")).lower().strip()
        if hris_status not in ("active", "enabled"):
            return None
        email = (user.get("email") or user.get("mail", "")).lower().strip()
        return {
            "user_id": user.get("user_id") or email,
            "email": email,
            "access_level": user.get("role") or user.get("title") or "User",
            "ai_action": "APPROVE",
            "ai_citation": f"Deterministic: User is active in HRIS ({hris_status}).",
            "matching_evidence": {
                "source": "deterministic",
                "reason": "active_user",
                "hris_status": hris_status,
                "hris_match": True,
            },
        }
