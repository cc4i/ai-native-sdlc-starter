"""
Autonomous Semantic Code Reviewer powered by Gemini 3.8 Flash.
"""

import os
from typing import Any, Callable, Dict, Optional

from ai_sdlc.agent.base_reviewer import (
    SEMANTIC_REVIEW_SYSTEM_PROMPT,
    BaseSemanticReviewer,
    SemanticReviewError,
    _extract_json_block,
    _parse_findings_report,
    _redact_error,
)
from ai_sdlc.models.review import ReviewReport

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
GEMINI_REVIEW_SYSTEM_PROMPT = SEMANTIC_REVIEW_SYSTEM_PROMPT

__all__ = [
    "DEFAULT_GEMINI_MODEL",
    "GEMINI_REVIEW_SYSTEM_PROMPT",
    "GeminiReviewer",
    "_redact_error",
]


class GeminiReviewer(BaseSemanticReviewer):
    """Invokes Gemini 3.8 Flash to perform deep semantic code reviews."""

    provider_label = "Gemini Reviewer"

    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
    ) -> None:
        resolved_model = model or os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
        resolved_key = api_key if api_key is not None else os.environ.get("GEMINI_API_KEY")
        super().__init__(model=resolved_model, api_key=resolved_key, sleep_fn=sleep_fn)

    def is_available(self) -> bool:
        """Returns True if a Gemini API key is configured."""
        return bool(self.api_key and self.api_key.strip())

    def _review_chunk(
        self,
        diff_chunk: str,
        review_policy: str = "",
        spec_content: str = "",
    ) -> ReviewReport:
        safe_model = self.model.strip()
        prompt = self._build_user_prompt(
            diff_chunk,
            review_policy=review_policy,
            spec_content=spec_content,
        )
        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{safe_model}:generateContent"
        )
        payload = {
            "system_instruction": {"parts": [{"text": GEMINI_REVIEW_SYSTEM_PROMPT}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "response_mime_type": "application/json",
                "temperature": 0.2,
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": (self.api_key or "").strip(),
        }
        data = self._post_json(endpoint, payload, headers, timeout=30)

        candidates = data.get("candidates", [])
        if not candidates:
            raise SemanticReviewError("Gemini API returned empty candidates list.")

        raw_text = candidates[0]["content"]["parts"][0]["text"]
        result = _extract_json_block(raw_text)
        return self._parse_json_result(result)

    def _parse_json_result(self, result: Dict[str, Any]) -> ReviewReport:
        """Parses structured JSON response into a ReviewReport."""
        return _parse_findings_report(
            result,
            default_rule_id="GEMINI-3.8",
            model_name=self.model,
        )
