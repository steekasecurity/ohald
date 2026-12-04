"""Segregation-of-Duties (SoD) cross-system analyzer supporting deterministic and Gemini modes."""

import json
import logging
from typing import Any, Dict, List

import vertexai
from django.conf import settings
from django.db.models import Q
from vertexai.generative_models import GenerativeModel

from apps.reviews.models import Recommendation

logger = logging.getLogger(__name__)


class SoDReviewer:
    """Identifies toxic cross-system privilege combinations for a user across a campaign."""

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or getattr(settings, "VERTEX_MODEL_NAME", "gemini-2.5-flash")

    def infer_sod_violations(self, user_email: str, campaign_id: int) -> List[Dict[str, Any]]:
        """Analyze cross-system entitlements for `user_email` in `campaign_id`."""
        recommendations = Recommendation.objects.filter(campaign_id=campaign_id).filter(
            Q(user__email__iexact=user_email) | Q(user_email__iexact=user_email)
        )
        if not recommendations.exists():
            return []

        access_payload = [
            {
                "system": (rec.matching_evidence or {}).get("system_name", "Unknown"),
                "access_level": rec.access_level,
                "is_privileged": rec.is_privileged,
                "rationale": rec.ai_citation,
            }
            for rec in recommendations
        ]

        if str(getattr(settings, "AI_PROVIDER", "gemini")).lower() == "none":
            priv_items = [a for a in access_payload if a.get("is_privileged")]
            if len(priv_items) >= 2:
                return [
                    {
                        "conflict_pair": f"{priv_items[0]['system']} + {priv_items[1]['system']}",
                        "risk_description": "User holds privileged roles across multiple critical systems.",
                        "severity": "MEDIUM",
                    }
                ]
            return []

        try:
            vertexai.init(
                project=getattr(settings, "VERTEX_PROJECT_ID", None),
                location=getattr(settings, "VERTEX_LOCATION", "global"),
            )
            model = GenerativeModel(self.model_name)
            prompt = (
                "Identify Segregation of Duties (SoD) toxic combinations in the following JSON "
                "and return a JSON array of {conflict_pair, risk_description, severity}:\n"
                f"{json.dumps(access_payload)}"
            )
            response = model.generate_content(
                prompt, generation_config={"response_mime_type": "application/json"}
            )
            parsed = json.loads((response.text or "[]").strip())
            return parsed if isinstance(parsed, list) else []
        except Exception as exc:
            logger.error("SoD inference failed for %s: %s", user_email, exc)
            return []
