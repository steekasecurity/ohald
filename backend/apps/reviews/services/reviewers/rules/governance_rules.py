"""Governance, peer-group anomaly, and usage-based least-privilege audit rules."""

from typing import Any, Dict, List, Optional

from .base import BaseAuditRule


class GlobalPolicyRule(BaseAuditRule):
    """Enforce CISO-defined DENY guardrails prior to standard review evaluation."""

    def __init__(self, system_name: str) -> None:
        self.system_name = system_name
        self._policies = self._load_policies()

    def _load_policies(self) -> List[Any]:
        try:
            from apps.reviews.models import GlobalPolicy

            return list(
                GlobalPolicy.objects.filter(
                    is_active=True, target_system__name=self.system_name
                )
            )
        except Exception:
            return []

    def evaluate(
        self, user: Dict[str, Any], hris_user: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        if not hris_user or not self._policies:
            return None

        department = hris_user.get("department", "").lower().strip()
        access_level = (user.get("role") or user.get("title") or "User").lower().strip()

        for policy in self._policies:
            if policy.rule_type != "DENY":
                continue
            if (
                policy.restricted_department
                and policy.restricted_department.lower().strip() == department
                and policy.restricted_role
                and policy.restricted_role.lower().strip() in access_level
            ):
                email = (user.get("email") or user.get("mail", "")).lower().strip()
                return {
                    "user_id": user.get("user_id") or email,
                    "email": email,
                    "access_level": user.get("role") or user.get("title") or "User",
                    "ai_action": "REVOKE",
                    "ai_citation": (
                        f"POLICY VIOLATION: {policy.name} - Department "
                        f"'{hris_user.get('department')}' cannot hold role "
                        f"'{access_level}' on {self.system_name}."
                    ),
                    "matching_evidence": {
                        "source": "deterministic",
                        "reason": "global_policy_violation",
                        "policy_id": str(policy.id),
                    },
                }
        return None


class PeerGroupRule(BaseAuditRule):
    """Detect contextual anomalies by comparing a user's access against HRIS peers."""

    def __init__(
        self, target_users: List[Dict[str, Any]], hris_users: List[Dict[str, Any]]
    ) -> None:
        self.peer_data = self._build_peer_data(target_users, hris_users)

    def _build_peer_data(
        self, target_users: List[Dict[str, Any]], hris_users: List[Dict[str, Any]]
    ) -> Dict[str, Dict[str, int]]:
        peer_data: Dict[str, Dict[str, int]] = {}
        hris_map = {
            u.get("email", "").lower().strip(): u for u in hris_users if u.get("email")
        }

        for tu in target_users:
            email = (tu.get("email") or tu.get("mail", "")).lower().strip()
            hris_u = hris_map.get(email)
            dept = hris_u.get("department") if hris_u else None
            if not dept:
                continue

            access_level = (tu.get("role") or tu.get("title") or "User").lower().strip()
            if dept not in peer_data:
                peer_data[dept] = {"_total": 0}
            peer_data[dept]["_total"] += 1
            peer_data[dept][access_level] = peer_data[dept].get(access_level, 0) + 1
        return peer_data

    def evaluate(
        self, user: Dict[str, Any], hris_user: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        if not hris_user:
            return None
        dept = hris_user.get("department")
        if not dept or dept not in self.peer_data:
            return None

        total_peers = self.peer_data[dept].get("_total", 0)
        if total_peers <= 1:
            return None

        access_level = (user.get("role") or user.get("title") or "User").lower().strip()
        if self.peer_data[dept].get(access_level, 0) == 1 and any(
            kw in access_level for kw in ("admin", "owner", "root", "production", "deploy")
        ):
            email = (user.get("email") or user.get("mail", "")).lower().strip()
            return {
                "user_id": user.get("user_id") or email,
                "email": email,
                "access_level": user.get("role") or user.get("title") or "User",
                "ai_action": "DOWNGRADE",
                "ai_citation": (
                    f"Contextual Anomaly: User holds '{access_level}' which 0% of their "
                    f"{total_peers - 1} peers in the '{dept}' department possess. "
                    "Recommend peer group review."
                ),
                "matching_evidence": {
                    "source": "deterministic",
                    "reason": "peer_group_anomaly",
                    "department": dept,
                    "total_peers": total_peers,
                },
            }
        return None


class LeastPrivilegeRule(BaseAuditRule):
    """Recommend rightsizing when high-privilege active users show 0 write usage."""

    def evaluate(
        self, user: Dict[str, Any], hris_user: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        if hris_user is None:
            return None
        hris_status = str(hris_user.get("status", "active")).lower().strip()
        if hris_status not in ("active", "enabled"):
            return None

        access_level = user.get("role") or user.get("title") or "User"
        if not any(kw in access_level.lower() for kw in ("admin", "owner", "root", "super")):
            return None

        raw = user.get("raw_data") or {}
        usage = raw.get("usage_metrics") or {}
        write_count = usage.get("write_actions_count")
        if write_count is None:
            write_count = raw.get("write_events_90d")
        if write_count == 0:
            email = (user.get("email") or user.get("mail", "")).lower().strip()
            return {
                "user_id": user.get("user_id") or email,
                "email": email,
                "access_level": access_level,
                "ai_action": "DOWNGRADE",
                "ai_citation": (
                    f"Least Privilege: User has {access_level} access but has performed 0 "
                    "write actions in the audit window. Recommend DOWNGRADE to read-only."
                ),
                "matching_evidence": {
                    "source": "deterministic",
                    "reason": "no_write_usage",
                    "write_count": 0,
                    "read_count": usage.get("read_actions_count", raw.get("read_events_90d", 0)),
                },
            }
        return None
