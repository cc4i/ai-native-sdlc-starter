"""
Autonomous Multi-Provider Semantic Code Reviewer.
Supports Anthropic Claude, OpenAI Codex/GPT, Google Gemini, and local Ollama via stdlib urllib.
"""

import os
import urllib.parse
from typing import Callable, Optional

from ai_sdlc.agent.base_reviewer import (
    SEMANTIC_REVIEW_SYSTEM_PROMPT,
    BaseSemanticReviewer,
    SemanticReviewError,
    _extract_json_block,
    _parse_findings_report,
    _redact_error,
    chunk_diff,
    dedupe_findings,
)
from ai_sdlc.agent.gemini_reviewer import DEFAULT_GEMINI_MODEL, GeminiReviewer
from ai_sdlc.models.review import ReviewReport

DEFAULT_CLAUDE_MODEL = "claude-sonnet-5"
DEFAULT_OPENAI_MODEL = "gpt-5"
DEFAULT_OLLAMA_MODEL = "qwen2.5-coder:7b"
DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"

__all__ = [
    "BaseSemanticReviewer",
    "ClaudeReviewer",
    "DEFAULT_CLAUDE_MODEL",
    "DEFAULT_GEMINI_MODEL",
    "DEFAULT_OLLAMA_HOST",
    "DEFAULT_OLLAMA_MODEL",
    "DEFAULT_OPENAI_MODEL",
    "GeminiReviewer",
    "OllamaReviewer",
    "OpenAIReviewer",
    "SEMANTIC_REVIEW_SYSTEM_PROMPT",
    "SemanticReviewError",
    "_extract_json_block",
    "_parse_findings_report",
    "_redact_error",
    "chunk_diff",
    "dedupe_findings",
    "get_semantic_reviewer",
]


def _validate_ollama_host(raw_host: str) -> str:
    """Validate that an Ollama host URL uses an explicit http or https scheme."""
    cleaned = raw_host.strip()
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid Ollama host URL (expected http:// or https://): {raw_host!r}")
    return cleaned.rstrip("/")


class ClaudeReviewer(BaseSemanticReviewer):
    """Invokes Anthropic Messages API (Claude Sonnet 5) via standard urllib."""

    provider_label = "Claude Reviewer"

    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
    ) -> None:
        resolved_model = model or os.environ.get("ANTHROPIC_MODEL") or DEFAULT_CLAUDE_MODEL
        resolved_key = api_key if api_key is not None else os.environ.get("ANTHROPIC_API_KEY")
        super().__init__(model=resolved_model, api_key=resolved_key, sleep_fn=sleep_fn)

    def is_available(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    def _review_chunk(
        self,
        diff_chunk: str,
        review_policy: str = "",
        spec_content: str = "",
    ) -> ReviewReport:
        prompt = self._build_user_prompt(
            diff_chunk,
            review_policy=review_policy,
            spec_content=spec_content,
        )
        endpoint = "https://api.anthropic.com/v1/messages"
        payload = {
            "model": self.model.strip(),
            "max_tokens": 4096,
            "system": SEMANTIC_REVIEW_SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        }
        headers = {
            "Content-Type": "application/json",
            "x-api-key": (self.api_key or "").strip(),
            "anthropic-version": "2023-06-01",
        }
        data = self._post_json(endpoint, payload, headers, timeout=45)

        content_blocks = data.get("content", [])
        if not content_blocks:
            raise SemanticReviewError("Claude API returned empty content blocks.")

        raw_text = str(content_blocks[0].get("text", ""))
        result = _extract_json_block(raw_text)
        return _parse_findings_report(
            result,
            default_rule_id="CLAUDE-3.7",
            model_name=self.model,
        )


class OpenAIReviewer(BaseSemanticReviewer):
    """Invokes OpenAI Chat Completions API (GPT-5) via standard urllib."""

    provider_label = "OpenAI Reviewer"

    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
    ) -> None:
        resolved_model = model or os.environ.get("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL
        resolved_key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY")
        super().__init__(model=resolved_model, api_key=resolved_key, sleep_fn=sleep_fn)

    def is_available(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    def _review_chunk(
        self,
        diff_chunk: str,
        review_policy: str = "",
        spec_content: str = "",
    ) -> ReviewReport:
        prompt = self._build_user_prompt(
            diff_chunk,
            review_policy=review_policy,
            spec_content=spec_content,
        )
        endpoint = "https://api.openai.com/v1/chat/completions"
        payload = {
            "model": self.model.strip(),
            "messages": [
                {"role": "system", "content": SEMANTIC_REVIEW_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {(self.api_key or '').strip()}",
        }
        data = self._post_json(endpoint, payload, headers, timeout=45)

        choices = data.get("choices", [])
        if not choices:
            raise SemanticReviewError("OpenAI API returned empty choices list.")

        raw_text = str(choices[0]["message"].get("content", ""))
        result = _extract_json_block(raw_text)
        return _parse_findings_report(
            result,
            default_rule_id="OPENAI-GPT5",
            model_name=self.model,
        )


class OllamaReviewer(BaseSemanticReviewer):
    """Invokes local/self-hosted Ollama /api/chat endpoint via standard urllib."""

    provider_label = "Ollama Reviewer"

    def __init__(
        self,
        model: Optional[str] = None,
        host: Optional[str] = None,
        api_key: Optional[str] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
    ) -> None:
        resolved_model = model or os.environ.get("OLLAMA_MODEL") or DEFAULT_OLLAMA_MODEL
        raw_host = (
            host if host is not None else (os.environ.get("OLLAMA_HOST") or DEFAULT_OLLAMA_HOST)
        )
        self.host: str = _validate_ollama_host(raw_host)
        super().__init__(model=resolved_model, api_key=api_key, sleep_fn=sleep_fn)

    def is_available(self) -> bool:
        return bool(self.host and self.model and self.model.strip())

    def _review_chunk(
        self,
        diff_chunk: str,
        review_policy: str = "",
        spec_content: str = "",
    ) -> ReviewReport:
        validated_host = _validate_ollama_host(self.host)
        prompt = self._build_user_prompt(
            diff_chunk,
            review_policy=review_policy,
            spec_content=spec_content,
        )
        endpoint = f"{validated_host}/api/chat"
        payload = {
            "model": self.model.strip(),
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": SEMANTIC_REVIEW_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "options": {"temperature": 0.2},
        }
        headers = {"Content-Type": "application/json"}
        data = self._post_json(endpoint, payload, headers, timeout=60)

        message = data.get("message")
        if not isinstance(message, dict) or not message.get("content"):
            raise SemanticReviewError("Ollama API returned empty message content.")

        raw_text = str(message.get("content", ""))
        result = _extract_json_block(raw_text)
        return _parse_findings_report(
            result,
            default_rule_id="OLLAMA",
            model_name=self.model,
        )


def get_semantic_reviewer(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
) -> Optional[BaseSemanticReviewer]:
    """
    Factory function returning the configured semantic reviewer.
    Priority:
    1. Explicit provider argument (claude | openai | gemini | ollama)
    2. LLM_PROVIDER environment variable
    3. Auto-detection based on present environment config:
       - ANTHROPIC_API_KEY -> ClaudeReviewer
       - OPENAI_API_KEY    -> OpenAIReviewer
       - GEMINI_API_KEY    -> GeminiReviewer
       - OLLAMA_HOST / OLLAMA_MODEL -> OllamaReviewer
    """
    raw_prov = provider if provider is not None else os.environ.get("LLM_PROVIDER", "auto")
    prov = (raw_prov or "auto").lower().strip()

    if prov in ("claude", "anthropic"):
        return ClaudeReviewer(model=model, api_key=api_key)
    if prov in ("openai", "codex"):
        return OpenAIReviewer(model=model, api_key=api_key)
    if prov == "gemini":
        return GeminiReviewer(model=model, api_key=api_key)
    if prov == "ollama":
        return OllamaReviewer(model=model)
    if prov in ("auto", ""):
        if api_key:
            return GeminiReviewer(model=model, api_key=api_key)
        if os.environ.get("ANTHROPIC_API_KEY"):
            return ClaudeReviewer(model=model)
        if os.environ.get("OPENAI_API_KEY"):
            return OpenAIReviewer(model=model)
        if os.environ.get("GEMINI_API_KEY"):
            return GeminiReviewer(model=model)
        if (os.environ.get("OLLAMA_HOST") or "").strip() or (
            os.environ.get("OLLAMA_MODEL") or ""
        ).strip():
            return OllamaReviewer(model=model)
        return None

    return None
