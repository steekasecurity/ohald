"""Enriches target `SystemUser` records with `SystemAccess` entitlements and `SystemGroup` roles."""

from collections import defaultdict
from typing import Any, Dict, List

from apps.systems.models import SystemAccess, SystemGroup, SystemUser

PRIVILEGED_KEYWORDS = (
    "admin",
    "owner",
    "root",
    "super",
    "production",
    "deploy",
    "billing",
    "security",
    "maintainer",
    "poweruser",
    "privileged",
)


def is_privileged_entitlement(text: str) -> bool:
    """Return True if `text` matches a known privileged/administrative keyword."""
    lowered = (text or "").strip().lower()
    return any(kw in lowered for kw in PRIVILEGED_KEYWORDS)


def extract_enriched_system_users(system_id: int) -> List[Dict[str, Any]]:
    """Extract target `SystemUser` dicts enriched with `SystemAccess`, `SystemGroup`, and privilege flags."""
    rows = list(
        SystemUser.objects.filter(system_id=system_id).values(
            "id",
            "user_id",
            "name",
            "email",
            "status",
            "department",
            "title",
            "role",
            "last_login",
            "raw_data",
            "user_type",
        )
    )
    if not rows:
        return []

    su_ids = [r["id"] for r in rows]
    access_by_su: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for acc in SystemAccess.objects.filter(user_id__in=su_ids).values(
        "user_id", "resource_type", "resource_id", "access_level"
    ):
        access_by_su[acc["user_id"]].append(
            {
                "resource_type": acc["resource_type"],
                "resource_id": acc["resource_id"],
                "access_level": acc["access_level"],
            }
        )

    groups_by_su: Dict[int, List[str]] = defaultdict(list)
    through_qs = SystemGroup.members.through.objects.filter(systemuser_id__in=su_ids).values_list(
        "systemuser_id", "systemgroup__name"
    )
    for su_id, group_name in through_qs:
        if group_name:
            groups_by_su[su_id].append(group_name)

    enriched: List[Dict[str, Any]] = []
    for row in rows:
        su_id = row.pop("id")
        entitlements = access_by_su.get(su_id, [])
        groups = groups_by_su.get(su_id, [])
        row["entitlements"] = entitlements
        row["groups"] = groups

        candidates: List[str] = []
        for ent in entitlements:
            lvl = (ent.get("access_level") or "").strip()
            res = (ent.get("resource_id") or "").strip()
            if lvl and res and lvl.lower() != res.lower():
                candidates.append(f"{lvl} ({res})")
            elif lvl or res:
                candidates.append(lvl or res)
        candidates.extend(groups)

        current_role = (row.get("role") or "").strip()
        privileged_candidates = [c for c in candidates if is_privileged_entitlement(c)]
        if not current_role or current_role.lower() in ("user", "member", "none", "iamuser"):
            if privileged_candidates:
                row["role"] = privileged_candidates[0]
            elif candidates and not current_role:
                row["role"] = candidates[0]

        effective_role = (row.get("role") or "").strip()
        row["is_privileged"] = bool(
            row.get("user_type", "HUMAN") != "HUMAN"
            or is_privileged_entitlement(effective_role)
            or bool(privileged_candidates)
        )
        enriched.append(row)
    return enriched
