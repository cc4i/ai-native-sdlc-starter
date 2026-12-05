"""
Shared base class, chunking, retry, redaction, and deduplication utilities for semantic reviewers.
"""

import json
import re
import socket
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from ai_sdlc.models.review import Finding, ReviewReport, Severity, Verdict, parse_severity

DEFAULT_MAX_CHUNK_CHARS = 24_000
DEFAULT_MAX_TOTAL_CHARS = 240_000
DEFAULT_NIT_CAP = 5
_DEFAULT_RETRY_BACKOFF_SECONDS = 0.5

_INVALID_MODEL_RE = re.compile(r"[?#&\s]")
_QUERY_SECRET_RE = re.compile(
    r"(?i)([?&](?:key|api_key|apikey|token|access_token|secret|auth)=)[^&\s'\"]+"
)
_URL_RE = re.compile(r"https?://[^\s'\"]+")
_AUTH_HEADER_RE = re.compile(
    r"(?i)((?:bearer\s+|x-goog-api-key[:=]\s*|x-api-key[:=]\s*))[^\s,'\"]+"
)
_RETRYABLE_HTTP_CODES = frozenset({429, 500, 502, 503, 504})
_SEVERITY_RANK: Dict[Severity, int] = {
    Severity.BLOCKER: 3,
    Severity.IMPORTANT: 2,
    Severity.NIT: 1,
}


class SemanticReviewError(Exception):
    """Raised when a semantic reviewer provider fails or returns invalid output."""


def _sleep(seconds: float) -> None:
    """Module-level sleep hook for retry backoff (patchable in tests)."""
    time.sleep(seconds)


def _is_retryable_error(exc: Exception) -> bool:
    """Return True only for transient transport errors or HTTP 429/5xx responses."""
    # HTTPError subclasses URLError, so check HTTPError first to avoid retrying 4xx errors.
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in _RETRYABLE_HTTP_CODES
    if isinstance(exc, (urllib.error.URLError, TimeoutError, socket.timeout)):
        return True
    return False


def _redact_error(exc: Exception, api_key: Optional[str] = None) -> str:
    """Format an exception message without leaking API keys, URLs, query params, or auth headers."""
    if isinstance(exc, urllib.error.HTTPError):
        msg = f"HTTP {exc.code}: {exc.reason}"
    elif isinstance(exc, urllib.error.URLError):
        msg = f"URLError: {exc.reason}"
    else:
        msg = f"{type(exc).__name__}: {exc}"

    if api_key:
        for secret in dict.fromkeys((api_key, api_key.strip())):
            if secret:
                msg = msg.replace(secret, "[REDACTED]")

    msg = _QUERY_SECRET_RE.sub(r"\1[REDACTED]", msg)
    msg = _URL_RE.sub("[REDACTED_URL]", msg)
    msg = _AUTH_HEADER_RE.sub(r"\1[REDACTED]", msg)
    return msg


SEMANTIC_REVIEW_SYSTEM_PROMPT = """You are an expert autonomous software reviewer performing an adversarial code review of a pull request diff against REVIEW.md.
Follow REVIEW.md strictly:
1. Pass 1: Correctness (logic errors, off-by-one, unhandled None, resource/lock leaks, async bugs: un-awaited coroutines, gather exceptions).
2. Pass 2: Security (router authorization, credentials/secrets in logs, input sanitization, impersonation boundaries).
3. Pass 3: Plan Compliance (verifying corresponding docs/plans/ artifacts and frontmatter).

Severity Ladder:
- Blocker: Breaks behavior, leaks data, or violates a stated policy.
- Important: Real but arguable. Missing guard, fragile assumption.
- Nit: Style, naming, minor phrasing (MAX 5 Nits total, then stop).

Do NOT review formatting, import ordering, line length, or type annotations already handled by linters.
Claim-Minimality: Report ONLY concrete correctness, security, or plan defects introduced in this diff. Never request speculative defensive prose, redundant documentation, or stylistic rewrites of settled choices.
If a direct fix is clear, provide the exact code replacement in the `suggestion` field.

Output valid JSON matching this schema:
{
  "summary": "Concise executive summary of review",
  "verdict": "PASS" | "CHANGES_REQUESTED" | "BLOCKED",
  "findings": [
    {
      "severity": "Blocker" | "Important" | "Nit",
      "title": "Short title",
      "message": "Detailed explanation citing why it is a defect",
      "file_path": "path/to/file.py",
      "line_number": 123,
      "rule_id": "SEMANTIC-001",
      "suggestion": "optional exact code replacement"
    }
  ]
}
"""


def _extract_json_block(text: str) -> Dict[str, Any]:
    """Extract a JSON object from model output text, stripping optional markdown fences."""
    cleaned = text.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    cleaned = cleaned.strip()

    parsed: Any
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\})", cleaned, re.DOTALL)
        if not match:
            raise
        parsed = json.loads(match.group(1))

    if not isinstance(parsed, dict):
        raise ValueError("Expected top-level JSON object in semantic review response.")
    return parsed


def _parse_findings_report(
    result: Dict[str, Any], default_rule_id: str, model_name: str
) -> ReviewReport:
    """Parse structured review JSON into a ReviewReport with 5-Nit cap and severity mapping."""
    raw_summary = result.get("summary")
    summary = (
        str(raw_summary) if raw_summary is not None else f"{model_name} Semantic Review completed."
    )
    verdict_str = str(result.get("verdict") or "PASS").upper()
    if verdict_str == "BLOCKED":
        verdict = Verdict.BLOCKED
    elif verdict_str == "CHANGES_REQUESTED":
        verdict = Verdict.CHANGES_REQUESTED
    else:
        verdict = Verdict.PASS

    findings: List[Finding] = []
    raw_findings = result.get("findings")
    if raw_findings is None:
        raw_findings = []
    if not isinstance(raw_findings, list):
        raise ValueError("Expected 'findings' to be a JSON array.")

    nit_count = 0
    for f in raw_findings:
        if not isinstance(f, dict):
            continue
        severity = parse_severity(f.get("severity"))
        if severity == Severity.NIT:
            nit_count += 1
            if nit_count > DEFAULT_NIT_CAP:
                continue

        raw_line = f.get("line_number")
        line_number = (
            raw_line if isinstance(raw_line, int) and not isinstance(raw_line, bool) else None
        )
        raw_rule = f.get("rule_id")
        rule_id = str(raw_rule) if raw_rule is not None else default_rule_id
        raw_suggestion = f.get("suggestion")
        suggestion = str(raw_suggestion) if raw_suggestion is not None else None

        findings.append(
            Finding(
                severity=severity,
                title=str(f.get("title") or "Review Finding"),
                message=str(f.get("message") or ""),
                file_path=str(f.get("file_path") or ""),
                line_number=line_number,
                rule_id=rule_id,
                suggestion=suggestion,
            )
        )

    return ReviewReport(
        target_name=f"PR Diff ({model_name})",
        verdict=verdict,
        findings=findings,
        summary=summary,
    )


def _truncate_at_newline(text: str, limit: int, label_limit: int) -> str:
    """Truncate text at the last newline fitting within limit, appending a truncation marker."""
    if len(text) <= limit:
        return text
    marker = f"\n[... diff truncated at {label_limit} chars ...]"
    if limit <= len(marker):
        return text[:limit]
    budget = limit - len(marker)
    cut = text.rfind("\n", 0, budget + 1)
    prefix = text[:budget].rstrip("\n") if cut <= 0 else text[:cut]
    return f"{prefix}{marker}"


def chunk_diff(
    diff_text: str,
    max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    max_total_chars: int = DEFAULT_MAX_TOTAL_CHARS,
) -> List[str]:
    """Split a unified diff on file boundaries, then hunk boundaries, then newline boundaries."""
    if max_chunk_chars <= 0:
        raise ValueError("max_chunk_chars must be positive")
    if max_total_chars <= 0:
        raise ValueError("max_total_chars must be positive")
    if not diff_text or not diff_text.strip():
        return []

    effective_first_limit = min(max_chunk_chars, max_total_chars)
    if len(diff_text) <= effective_first_limit:
        return [diff_text]

    file_sections: List[str] = []
    current_lines: List[str] = []
    for line in diff_text.splitlines(keepends=True):
        if line.startswith("diff --git ") and current_lines:
            file_sections.append("".join(current_lines))
            current_lines = [line]
        else:
            current_lines.append(line)
    if current_lines:
        file_sections.append("".join(current_lines))

    candidate_chunks: List[str] = []
    current_buf = ""

    def flush_buf() -> None:
        nonlocal current_buf
        if current_buf:
            candidate_chunks.append(current_buf)
            current_buf = ""

    for section in file_sections:
        if len(section) <= max_chunk_chars:
            if len(current_buf) + len(section) <= max_chunk_chars:
                current_buf += section
            else:
                flush_buf()
                current_buf = section
            continue

        flush_buf()
        lines = section.splitlines(keepends=True)
        header_lines: List[str] = []
        hunks: List[str] = []
        cur_hunk: List[str] = []
        seen_hunk = False
        for ln in lines:
            if ln.startswith("@@ "):
                seen_hunk = True
                if cur_hunk:
                    hunks.append("".join(cur_hunk))
                cur_hunk = [ln]
            elif not seen_hunk:
                header_lines.append(ln)
            else:
                cur_hunk.append(ln)
        if cur_hunk:
            hunks.append("".join(cur_hunk))

        if not hunks:
            candidate_chunks.append(_truncate_at_newline(section, max_chunk_chars, max_chunk_chars))
            continue

        file_header = "".join(header_lines)
        hunk_buf = file_header
        has_hunk_in_buf = False
        for hunk in hunks:
            if not has_hunk_in_buf:
                combined = hunk_buf + hunk
                if len(combined) <= max_chunk_chars:
                    hunk_buf = combined
                    has_hunk_in_buf = True
                else:
                    candidate_chunks.append(
                        _truncate_at_newline(combined, max_chunk_chars, max_chunk_chars)
                    )
                    hunk_buf = file_header
                    has_hunk_in_buf = False
            else:
                if len(hunk_buf) + len(hunk) <= max_chunk_chars:
                    hunk_buf += hunk
                else:
                    candidate_chunks.append(hunk_buf)
                    combined_new = file_header + hunk
                    if len(combined_new) <= max_chunk_chars:
                        hunk_buf = combined_new
                        has_hunk_in_buf = True
                    else:
                        candidate_chunks.append(
                            _truncate_at_newline(combined_new, max_chunk_chars, max_chunk_chars)
                        )
                        hunk_buf = file_header
                        has_hunk_in_buf = False
        if has_hunk_in_buf:
            candidate_chunks.append(hunk_buf)

    flush_buf()

    result: List[str] = []
    total_chars = 0
    for chunk in candidate_chunks:
        remaining = max_total_chars - total_chars
        if remaining <= 0:
            break
        if len(chunk) <= remaining:
            result.append(chunk)
            total_chars += len(chunk)
        elif not result:
            result.append(_truncate_at_newline(chunk, remaining, remaining))
            break
        else:
            break
    return result


def dedupe_findings(
    findings: Sequence[Finding],
    nit_cap: int = DEFAULT_NIT_CAP,
) -> List[Finding]:
    """Deduplicate findings keeping highest severity and enforce a global Nit cap."""
    deduped: List[Finding] = []
    key_to_idx: Dict[Tuple[str, Optional[int], str], int] = {}

    for finding in findings:
        norm_path = finding.file_path.strip().replace("\\", "/").lstrip("./")
        ident = finding.rule_id.strip() or finding.title.strip().lower()
        key = (norm_path, finding.line_number, ident)
        existing_idx = key_to_idx.get(key)
        if existing_idx is None:
            key_to_idx[key] = len(deduped)
            deduped.append(finding)
        elif _SEVERITY_RANK[finding.severity] > _SEVERITY_RANK[deduped[existing_idx].severity]:
            deduped[existing_idx] = finding

    final_findings: List[Finding] = []
    nit_count = 0
    for finding in deduped:
        if finding.severity == Severity.NIT:
            nit_count += 1
            if nit_count > nit_cap:
                continue
        final_findings.append(finding)
    return final_findings


class BaseSemanticReviewer(ABC):
    """Abstract base class for semantic reviewer backends with chunking, retries, and redaction."""

    provider_label: str = "Semantic Reviewer"

    def __init__(
        self,
        model: str,
        api_key: Optional[str] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
    ) -> None:
        self.model: str = model
        self.api_key: Optional[str] = api_key
        self.last_error: Optional[str] = None
        self._sleep_override = sleep_fn

    def _sleep(self, seconds: float) -> None:
        if self._sleep_override is not None:
            self._sleep_override(seconds)
        else:
            _sleep(seconds)

    def _build_user_prompt(
        self,
        diff_chunk: str,
        review_policy: str = "",
        spec_content: str = "",
    ) -> str:
        policy_text = (
            review_policy
            or "Standard AI-Native SDLC Review Standard: Pass 1 Correctness, Pass 2 Security, Pass 3 Plan Compliance."
        )
        spec_text = spec_content or "No external spec provided."
        return (
            f"### REVIEW POLICY (from REVIEW.md):\n"
            f"{policy_text}\n\n"
            f"### SPECIFICATION CONTEXT:\n"
            f"{spec_text}\n\n"
            f"### PULL REQUEST DIFF TO REVIEW:\n"
            f"```diff\n"
            f"{diff_chunk}\n"
            f"```\n\n"
            f"Perform the 3-pass review and return JSON matching the schema.\n"
        )

    def _post_json(
        self,
        url: str,
        payload: Dict[str, Any],
        headers: Dict[str, str],
        timeout: int = 45,
    ) -> Dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        max_attempts = 2
        last_exc: Optional[Exception] = None
        for attempt in range(max_attempts):
            req = urllib.request.Request(
                url,
                data=body,
                headers=headers,
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = resp.read().decode("utf-8")
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise SemanticReviewError("Provider returned non-object JSON payload.")
                return data
            except Exception as exc:
                last_exc = exc
                if attempt + 1 < max_attempts and _is_retryable_error(exc):
                    self._sleep(_DEFAULT_RETRY_BACKOFF_SECONDS)
                    continue
                raise
        assert last_exc is not None
        raise last_exc

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if provider credentials or endpoint are configured."""
        ...

    @abstractmethod
    def _review_chunk(
        self,
        diff_chunk: str,
        review_policy: str = "",
        spec_content: str = "",
    ) -> ReviewReport:
        """Execute semantic review on a single diff chunk and return its ReviewReport."""
        ...

    def review_diff(
        self,
        diff_text: str,
        review_policy: str = "",
        spec_content: str = "",
        max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    ) -> Optional[ReviewReport]:
        """Run chunked semantic review and return merged ReviewReport, or None on error/skip."""
        self.last_error = None
        if not self.is_available() or not diff_text.strip():
            return None

        safe_model = (self.model or "").strip()
        if not safe_model or _INVALID_MODEL_RE.search(safe_model):
            self.last_error = "Invalid model name configured."
            return None

        chunks = chunk_diff(diff_text, max_chunk_chars=max_chunk_chars)
        if not chunks:
            return None

        chunk_reports: List[ReviewReport] = []
        for chunk in chunks:
            try:
                chunk_report = self._review_chunk(
                    chunk,
                    review_policy=review_policy,
                    spec_content=spec_content,
                )
            except Exception as exc:
                safe_err = _redact_error(exc, self.api_key)
                self.last_error = safe_err
                print(
                    f"⚠️  [{self.provider_label}] Notice: Semantic review skipped due to: {safe_err}"
                )
                return None
            chunk_reports.append(chunk_report)

        if len(chunk_reports) == 1:
            single = chunk_reports[0]
            deduped_single = dedupe_findings(single.findings, nit_cap=DEFAULT_NIT_CAP)
            verdict = single.verdict
            if (
                any(f.severity == Severity.BLOCKER for f in deduped_single)
                and verdict == Verdict.PASS
            ):
                verdict = Verdict.BLOCKED
            return ReviewReport(
                target_name=single.target_name,
                verdict=verdict,
                findings=deduped_single,
                summary=single.summary,
            )

        all_findings: List[Finding] = []
        summaries: List[str] = []
        for rep in chunk_reports:
            all_findings.extend(rep.findings)
            if rep.summary and rep.summary not in summaries:
                summaries.append(rep.summary)

        merged_findings = dedupe_findings(all_findings, nit_cap=DEFAULT_NIT_CAP)
        verdict = (
            Verdict.BLOCKED
            if any(f.severity == Severity.BLOCKER for f in merged_findings)
            else Verdict.PASS
        )
        combined_summary = (
            " | ".join(summaries[:3])
            if summaries
            else f"{self.model} Semantic Review completed across {len(chunk_reports)} chunks."
        )
        return ReviewReport(
            target_name=f"PR Diff ({self.model})",
            verdict=verdict,
            findings=merged_findings,
            summary=combined_summary,
        )
