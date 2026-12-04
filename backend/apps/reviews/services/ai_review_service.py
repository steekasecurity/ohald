"""Hybrid Deterministic + optional Vertex AI Access Review evaluation service."""

import logging
from typing import Any, Dict, List

from django.conf import settings
from django.db import transaction

from apps.systems.models import System
from apps.users.models import User

from ..models import Campaign, Recommendation
from .entitlement_extractor import is_privileged_entitlement
from .llm.vertex import VertexGEMINIReviewer
from .reviewers.deterministic import DeterministicReviewer

logger = logging.getLogger(__name__)

_VALID_AI_ACTIONS = {choice[0] for choice in Recommendation.AIAction.choices}


class AiReviewService:
    """Evaluates target system users against HRIS truth using deterministic rules + optional LLM."""

    def __init__(self, reviewer: Any = None) -> None:
        self.reviewer = reviewer or VertexGEMINIReviewer()
        self.deterministic_reviewer = DeterministicReviewer()

    @transaction.atomic
    def conduct_access_review(
        self,
        campaign_id: int,
        system_id: int,
        extracted_data: List[Dict[str, Any]],
        hris_data: List[Dict[str, Any]],
    ) -> int:
        """Evaluate `extracted_data` for `system_id` and persist `Recommendation` rows."""
        try:
            campaign = Campaign.objects.get(id=campaign_id)
            system = System.objects.get(id=system_id)
        except (Campaign.DoesNotExist, System.DoesNotExist) as exc:
            logger.error("Target campaign/system missing in conduct_access_review: %s", exc)
            return 0

        if system.is_system_of_truth:
            logger.info("Skipping review for System %s (Source of Truth).", system.name)
            return 0

        det_recs = self.deterministic_reviewer.generate_recommendations(
            system_name=system.name,
            target_users=extracted_data,
            hris_users=hris_data,
        )

        ai_provider = str(getattr(settings, "AI_PROVIDER", "gemini")).lower()
        ai_recs: List[Dict[str, Any]] = []
        if ai_provider != "none":
            try:
                serializable_targets = []
                for item in extracted_data:
                    copy_item = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in item.items() if k != "raw_data"}
                    serializable_targets.append(copy_item)
                minimized_hris = [
                    {
                        k: u.get(k)
                        for k in ("name", "email", "status", "department", "title", "role")
                    }
                    for u in hris_data
                ]
                raw_ai = self.reviewer.generate_recommendations(
                    system_name=system.name,
                    target_users=serializable_targets,
                    hris_users=minimized_hris,
                )
                if isinstance(raw_ai, dict):
                    raw_ai = raw_ai.get("recommendations", [])
                if isinstance(raw_ai, list):
                    ai_recs = [r for r in raw_ai if isinstance(r, dict)]
            except Exception as exc:
                logger.warning("Optional LLM review step failed for %s (%s); keeping deterministic results.", system.name, exc)

        source_by_email: Dict[str, Dict[str, Any]] = {}
        for item in extracted_data:
            em = (item.get("email") or item.get("mail") or "").strip().lower()
            if em:
                source_by_email[em] = item

        combined_map: Dict[str, Dict[str, Any]] = {}
        for r in ai_recs:
            email = (r.get("email") or "").strip().lower()
            action = str(r.get("ai_action") or "").upper()
            if email and (email in source_by_email or not source_by_email) and action in _VALID_AI_ACTIONS:
                r["ai_action"] = action
                combined_map[email] = r

        for r in det_recs:
            email = (r.get("email") or "").strip()
            if not email:
                continue
            key = email.lower()
            r["matching_evidence"] = dict(r.get("matching_evidence") or {})
            r["matching_evidence"]["system_name"] = system.name
            r["matching_evidence"].setdefault("email", email)
            existing_ai = combined_map.get(key)
            if existing_ai and not r.get("user_id") and existing_ai.get("user_id"):
                r["user_id"] = existing_ai["user_id"]
            if (
                r.get("ai_action") != "APPROVE"
                or not existing_ai
                or existing_ai.get("ai_action") == "APPROVE"
            ):
                combined_map[key] = r
            elif existing_ai and not existing_ai.get("user_id") and r.get("user_id"):
                existing_ai["user_id"] = r["user_id"]
                existing_ai.setdefault("matching_evidence", {})["system_name"] = system.name

        count = 0
        for rec_data in combined_map.values():
            email = (rec_data.get("email") or "").strip()
            if not email:
                continue
            key = email.lower()
            src = source_by_email.get(key, {})
            access_level = rec_data.get("access_level") or src.get("role") or "User"
            action = str(rec_data.get("ai_action") or "REVOKE").upper()
            if action not in _VALID_AI_ACTIONS:
                action = "REVOKE"

            evidence = dict(rec_data.get("matching_evidence") or {})
            evidence.setdefault("system_id", system.id)
            evidence.setdefault("system_name", system.name)
            evidence.setdefault("email", email)
            if src.get("name"):
                evidence.setdefault("name", src["name"])
            if action == "REVOKE":
                evidence.setdefault("revoke_scope", "__ACCOUNT__")

            is_priv = bool(
                src.get("is_privileged")
                or src.get("user_type", "HUMAN") != "HUMAN"
                or is_privileged_entitlement(access_level)
            )
            user = User.objects.filter(email__iexact=email).first()

            Recommendation.objects.update_or_create(
                campaign=campaign,
                system=system,
                user_email=email,
                defaults={
                    "user": user,
                    "user_id_external": rec_data.get("user_id") or src.get("user_id") or email,
                    "access_level": access_level,
                    "is_privileged": is_priv,
                    "ai_action": action,
                    "ai_citation": rec_data.get("ai_citation") or "",
                    "matching_evidence": evidence,
                    "organization_id": campaign.organization_id,
                },
            )
            count += 1
        return count
