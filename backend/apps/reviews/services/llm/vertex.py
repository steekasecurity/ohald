"""Vertex AI Gemini reviewer implementation with defensive JSON unwrapping."""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List

import vertexai
from django.conf import settings
from vertexai.generative_models import GenerativeModel

from .base import BaseLLMReviewer

logger = logging.getLogger(__name__)


class VertexGEMINIReviewer(BaseLLMReviewer):
    """Generates access review recommendations via Vertex AI Gemini."""

    def __init__(
        self,
        project_id: str | None = None,
        location: str | None = None,
        model_name: str | None = None,
    ) -> None:
        self.project_id = project_id or getattr(settings, "VERTEX_PROJECT_ID", None)
        self.location = location or getattr(settings, "VERTEX_LOCATION", "global")
        self.model_name = model_name or getattr(settings, "VERTEX_MODEL_NAME", "gemini-2.5-flash")
        self._initialized = False
        current_dir = Path(__file__).parent.parent.parent
        self.prompt_path = current_dir / "prompts" / "security_review.md"

    def _ensure_initialized(self) -> None:
        if not self._initialized:
            vertexai.init(project=self.project_id, location=self.location)
            self._initialized = True

    def _load_prompt(self) -> str:
        try:
            return self.prompt_path.read_text()
        except FileNotFoundError:
            logger.error("Prompt file not found at %s", self.prompt_path)
            return (
                "Analyze {target_users_json} against {hris_users_json} for system {system_name} "
                "and return a JSON array of recommendations."
            )

    def generate_recommendations(
        self, system_name: str, target_users: List[Dict], hris_users: List[Dict]
    ) -> List[Dict[str, Any]]:
        self._ensure_initialized()
        model = GenerativeModel(self.model_name)
        prompt = self._load_prompt().format(
            system_name=system_name,
            target_users_json=json.dumps(target_users, indent=2),
            hris_users_json=json.dumps(hris_users, indent=2),
        )
        try:
            response = model.generate_content(
                prompt, generation_config={"response_mime_type": "application/json"}
            )
            raw_text = (response.text or "").strip()
            if raw_text.startswith("```json"):
                raw_text = raw_text[7:]
            elif raw_text.startswith("```"):
                raw_text = raw_text[3:]
            if raw_text.endswith("```"):
                raw_text = raw_text[:-3]
            parsed = json.loads(raw_text.strip())
            if isinstance(parsed, dict):
                parsed = parsed.get("recommendations", [])
            return [r for r in parsed if isinstance(r, dict)] if isinstance(parsed, list) else []
        except Exception as exc:
            logger.error("Vertex AI generation failed: %s", exc)
            return []
