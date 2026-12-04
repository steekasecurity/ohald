"""Slack multi-evidence (CSV, screenshot, code block, or plain-text email list) extractor."""

import io
import re
from typing import Any, Dict, List, Tuple

import pandas as pd

from ..models import SystemSyncRequest

MAX_SLACK_EVIDENCE_BYTES = 10 * 1024 * 1024


def parse_csv_bytes(content: bytes) -> List[Dict[str, Any]]:
    """Parse raw CSV bytes into normalized user dicts."""
    if len(content) > MAX_SLACK_EVIDENCE_BYTES:
        raise ValueError("CSV evidence file exceeds 10 MB limit.")
    df = pd.read_csv(io.BytesIO(content))
    return df.to_dict(orient="records")


def parse_plain_text_users(text: str) -> List[Dict[str, Any]]:
    """Extract user email/name/role rows from plain text or fenced blocks."""
    from .llm_vision_service import LLMVisionService

    stripped = (text or "").strip()
    if not stripped:
        return []
    vision = LLMVisionService()
    if "```" in stripped:
        blocks = re.findall(r"```(?:[a-z]*\n)?(.*?)```", stripped, re.DOTALL)
        rows: List[Dict[str, Any]] = []
        for block in blocks:
            rows.extend(vision.extract_users_from_text(block))
        return rows
    if "@" in stripped:
        return vision.extract_users_from_text(stripped)
    return []


def extract_slack_submission_evidence(
    slack_service: Any,
    files: List[Dict[str, Any]],
    text_content: str,
    sync_request: SystemSyncRequest,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Extract normalized identity rows and metadata from Slack uploaded files or text."""
    all_users_data: List[Dict[str, Any]] = []
    image_bytes_list: List[bytes] = []

    for file_info in files or []:
        url = file_info.get("url_private_download")
        m_type = str(file_info.get("filetype", "")).lower()
        size = int(file_info.get("size") or 0)
        if size > MAX_SLACK_EVIDENCE_BYTES:
            raise ValueError("Uploaded Slack evidence file exceeds 10 MB limit.")
        content = slack_service.download_file(url)
        if len(content) > MAX_SLACK_EVIDENCE_BYTES:
            raise ValueError("Downloaded Slack evidence file exceeds 10 MB limit.")
        if m_type in ("jpg", "jpeg", "png"):
            image_bytes_list.append(content)
        elif m_type == "csv":
            df = pd.read_csv(io.BytesIO(content))
            all_users_data.extend(df.to_dict(orient="records"))

    analysis_metadata: Dict[str, Any] = {}
    if image_bytes_list:
        from .llm_vision_service import LLMVisionService

        vision = LLMVisionService()
        min_date = sync_request.created_at.strftime("%Y-%m-%d")
        result = vision.extract_users_from_images(image_bytes_list, min_date=min_date)
        if isinstance(result, dict):
            all_users_data.extend(result.get("users", []))
            analysis_metadata = result.get("metadata", {}) or {}

    stripped_text = (text_content or "").strip()
    if "```" in stripped_text:
        from .llm_vision_service import LLMVisionService

        blocks = re.findall(r"```(?:[a-z]*\n)?(.*?)```", stripped_text, re.DOTALL)
        vision = LLMVisionService()
        for block in blocks:
            all_users_data.extend(vision.extract_users_from_text(block))
    elif "@" in stripped_text:
        from .llm_vision_service import LLMVisionService

        all_users_data.extend(LLMVisionService().extract_users_from_text(stripped_text))

    return all_users_data, analysis_metadata
