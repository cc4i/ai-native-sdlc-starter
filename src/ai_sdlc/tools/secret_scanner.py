"""
Secret and credential detection tool.
"""

import math
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from ai_sdlc.models.review import Finding, Severity

_SUPPRESSION_RE = re.compile(
    r"(?:^|\s)#\s*(?:pragma:\s*allowlist\s+secret\b|nosec(?=$|\s|:|\[))",
    re.IGNORECASE,
)
_PEM_REDACT_RE = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----.*$",
    re.IGNORECASE,
)
_GENERIC_ASSIGN_REDACT_RE = re.compile(
    r"((?:password|secret|api_key|access_token|bearer)\s*=\s*)['\"][a-zA-Z0-9_\-\.]{8,}['\"]",
    re.IGNORECASE,
)

_DSN_PLACEHOLDER_EXACT = frozenset(
    {
        "password",
        "secretpass",
        "changeme",
        "placeholder",
        "example",
        "dummy",
        "test",
        "sample",
        "xxx",
        "***",
        "redacted",
        "[redacted]",
    }
)

_ENTROPY_EXEMPT_EXACT_PATHS = frozenset(
    {
        "uv.lock",
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "cargo.lock",
        "poetry.lock",
        "bootstrap.sh",
        "scripts/bootstrap/corpus.json",
        "scripts/bootstrap/embeds.json",
        "evals/manifest.json",
    }
)
_ENTROPY_EXEMPT_SUFFIXES = (
    ".lock",
    ".min.js",
    ".min.css",
    ".svg",
    ".png",
    ".jpg",
    ".woff2",
)
_ENTROPY_CONTEXT_KEY = (
    r"(?:secret|token|password|passwd|pwd|api[_-]?key|auth[_-]?key|"
    r"access[_-]?key|private[_-]?key|signing[_-]?key|client[_-]?secret|bearer)"
)
_ENTROPY_CONTEXT_RE = re.compile(_ENTROPY_CONTEXT_KEY, re.IGNORECASE)
_QUOTED_ASSIGN_RE = re.compile(
    rf"(?i)[A-Za-z0-9_.-]*{_ENTROPY_CONTEXT_KEY}[A-Za-z0-9_.-]*\s*['\"]?\s*(?:=|:)\s*\(?\s*(['\"])([^\r\n]+?)\1"
)
_BEARER_TOKEN_RE = re.compile(r"(?i)\bBearer\s+([A-Za-z0-9._~+/=-]{20,})")
_UNQUOTED_ASSIGN_RE = re.compile(
    rf"(?i)[A-Za-z0-9_.-]*{_ENTROPY_CONTEXT_KEY}[A-Za-z0-9_.-]*\s*(?:=|:)\s*([^\s'\"`#,;()]+)"
)

_HEX_RE = re.compile(r"^[0-9a-fA-F]{20,}$")
_UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")
_SRI_RE = re.compile(r"^sha(?:256|384|512)-")
_URL_OR_DSN_RE = re.compile(
    r"^(?:https?|postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqps?)://",
    re.IGNORECASE,
)
_ENV_VAR_RE = re.compile(r"^\$[A-Za-z_][A-Za-z0-9_]*$")
_PATH_EXT_RE = re.compile(r"\.[A-Za-z0-9]{1,5}$")
_LOWER_PATH_RE = re.compile(r"^[a-z0-9._-]+(?:/[a-z0-9._-]+)+$")
_KEY_PREFIX_RE = re.compile(r"^(?:sk-|pk_|rk_|AIza|AKIA|gh[pousr]_|xox)")
_ENTROPY_PLACEHOLDER_SUBSTRINGS = (
    "example",
    "dummy",
    "sample",
    "test_only",
    "changeme",
    "placeholder",
)


def _extract_comment(line: str) -> str:
    """Return the trailing unquoted '#' comment from a line, or empty string."""
    in_quote: Optional[str] = None
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if in_quote is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
        else:
            if ch in ("'", '"'):
                in_quote = ch
            elif ch == "#":
                return line[i:]
        i += 1
    return ""


def _is_suppressed_line(line: str) -> bool:
    """Return True only when an unquoted trailing comment carries an explicit suppression token."""
    comment = _extract_comment(line)
    return bool(comment and _SUPPRESSION_RE.search(comment))


def _is_placeholder_secret(pw: str) -> bool:
    """Return True when a captured DSN password is a recognized template or placeholder."""
    stripped = pw.strip()
    low = stripped.lower()
    if not low:
        return True
    if (
        (stripped.startswith("<") and stripped.endswith(">"))
        or (stripped.startswith("${") and stripped.endswith("}"))
        or (stripped.startswith("{{") and stripped.endswith("}}"))
    ):
        return True
    if low in _DSN_PLACEHOLDER_EXACT:
        return True
    if set(low) <= {"*"} or set(low) <= {"x"}:
        return True
    return False


def _is_entropy_exempt_file(file_path: str) -> bool:
    """Return True for lockfiles, bundles, manifests, minified assets, and binary/font assets."""
    if not file_path:
        return False
    norm = file_path.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    low = norm.lower()
    name = Path(low).name
    if low in _ENTROPY_EXEMPT_EXACT_PATHS or name in _ENTROPY_EXEMPT_EXACT_PATHS:
        return True
    if any(low.endswith("/" + path) for path in _ENTROPY_EXEMPT_EXACT_PATHS):
        return True
    return name.endswith(_ENTROPY_EXEMPT_SUFFIXES)


def _shannon_entropy(text: str) -> float:
    """Compute Shannon entropy in bits per character."""
    if not text:
        return 0.0
    length = len(text)
    counts = Counter(text)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


def _is_excluded_entropy_candidate(candidate: str) -> bool:
    """Filter non-secret high-entropy strings (digests, UUIDs, URLs, paths, placeholders)."""
    if len(candidate) < 20:
        return True
    if _HEX_RE.match(candidate) or _UUID_RE.match(candidate) or _SRI_RE.match(candidate):
        return True
    if _URL_OR_DSN_RE.match(candidate):
        return True
    if (
        (candidate.startswith("${") and candidate.endswith("}"))
        or (candidate.startswith("{{") and candidate.endswith("}}"))
        or (candidate.startswith("<") and candidate.endswith(">"))
        or _ENV_VAR_RE.match(candidate)
    ):
        return True
    low = candidate.lower()
    if any(sub in low for sub in _ENTROPY_PLACEHOLDER_SUBSTRINGS):
        return True
    if "/" in candidate:
        has_b64_or_key = ("+" in candidate or "=" in candidate) or bool(
            _KEY_PREFIX_RE.match(candidate)
        )
        if not has_b64_or_key:
            if (
                candidate.startswith(("/", "./", "../", "~/"))
                or _PATH_EXT_RE.search(candidate)
                or _LOWER_PATH_RE.match(candidate)
                or not any(ch.isdigit() for ch in candidate)
            ):
                return True
    return False


def _find_high_entropy_match(line: str) -> Optional[Tuple[int, int]]:
    """Return the (start, end) character span of an unexempted high-entropy secret literal, if any."""
    if not _ENTROPY_CONTEXT_RE.search(line):
        return None

    for pattern, group_idx in (
        (_QUOTED_ASSIGN_RE, 2),
        (_BEARER_TOKEN_RE, 1),
        (_UNQUOTED_ASSIGN_RE, 1),
    ):
        for match in pattern.finditer(line):
            raw_val = match.group(group_idx)
            start, end = match.span(group_idx)
            if group_idx == 2 and raw_val.lower().startswith("bearer "):
                trimmed = raw_val[7:].strip()
                offset = raw_val.find(trimmed, 7)
                if offset != -1:
                    start += offset
                    end = start + len(trimmed)
                    raw_val = trimmed
            if _is_excluded_entropy_candidate(raw_val):
                continue
            if _shannon_entropy(raw_val) >= 4.2:
                return start, end
    return None


def _is_bootstrap_file(file_path: str) -> bool:
    """Return True when ``file_path`` targets bootstrap.sh."""
    if not file_path:
        return False
    norm = file_path.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm == "bootstrap.sh" or norm.endswith("/bootstrap.sh")


_CORPUS_B64_START_RE = re.compile(r"^\s*RELEASE_CORPUS_B64\s*=\s*\(")
_CORPUS_B64_LINE_RE = re.compile(r'^\s*"[A-Za-z0-9+/=]{20,}"\s*,?\s*$')
_PYZ_B64_START_RE = re.compile(r"<<-?\s*(['\"]?)SDLC_PYZ_B64\1\s*(?:#.*)?$")
_PYZ_B64_END_RE = re.compile(r"^\s*SDLC_PYZ_B64\s*$")
_PYZ_B64_LINE_RE = re.compile(r"^[ \t]*[A-Za-z0-9+/=]+\s*$")

SECRET_PATTERNS: List[Tuple[str, str, str, int]] = [
    (
        "SEC-001",
        "OpenAI API Key",
        r"(?<![A-Za-z0-9-])sk-[a-zA-Z0-9_\-]{20,}(?![A-Za-z0-9])",
        re.IGNORECASE,
    ),
    (
        "SEC-002",
        "AWS Access Key ID",
        r"(?<![A-Za-z0-9])(?:A3T[A-Z0-9]|AKIA|AGPA|AIDA|AROA|AIPA|ANPA|ANVA|ASIA)[A-Z0-9]{16}(?![A-Za-z0-9])",
        0,
    ),
    (
        "SEC-003",
        "Private Key Header",
        r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----",
        re.IGNORECASE,
    ),
    (
        "SEC-004",
        "Generic Secret Assignment",
        r"(?:password|secret|api_key|access_token|bearer)\s*=\s*['\"][a-zA-Z0-9_\-\.]{8,}['\"]",
        re.IGNORECASE,
    ),
    (
        "SEC-005",
        "Anthropic API Key",
        r"\bsk-ant-(?:api\d{2}-)?[A-Za-z0-9_-]{20,}\b",
        0,
    ),
    (
        "SEC-006",
        "Google / GCP API Key",
        r"\bAIza[0-9A-Za-z_-]{35}\b",
        0,
    ),
    (
        "SEC-007",
        "GitHub Token",
        r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,255}\b|\bgithub_pat_[A-Za-z0-9_]{22,255}\b",
        0,
    ),
    (
        "SEC-008",
        "Slack Token",
        r"\bxox[baprs]-[0-9A-Za-z-]{20,}\b",
        0,
    ),
    (
        "SEC-009",
        "Stripe Live Key",
        r"\b(?:sk|rk)_live_[0-9A-Za-z]{20,}\b",
        0,
    ),
    (
        "SEC-010",
        "Credential-Bearing DSN",
        r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqps?)://([^/\s:@\"']+):([^@\s\"']{3,})@([^\s\"']+)",
        re.IGNORECASE,
    ),
]

_RULE_DESCRIPTIONS: Dict[str, str] = {
    "SEC-001": "Found hardcoded OpenAI API key.",
    "SEC-002": "Found hardcoded AWS Access Key.",
    "SEC-003": "Found embedded cryptographic private key.",
    "SEC-004": "Found potential plaintext password or secret token assignment.",
    "SEC-005": "Found hardcoded Anthropic API key.",
    "SEC-006": "Found hardcoded Google / GCP API key.",
    "SEC-007": "Found hardcoded GitHub token.",
    "SEC-008": "Found hardcoded Slack token.",
    "SEC-009": "Found hardcoded Stripe live key.",
    "SEC-010": "Found credential-bearing database or broker DSN.",
    "SEC-011": "Found high-entropy secret literal in sensitive assignment context.",
}


class SecretScannerTool:
    """Scans code content for hardcoded secrets, passwords, and private keys."""

    def __init__(self) -> None:
        self.patterns: List[Tuple[str, str, re.Pattern[str], Severity, str]] = [
            (
                rule_id,
                title,
                re.compile(pat, flags),
                Severity.BLOCKER,
                _RULE_DESCRIPTIONS[rule_id],
            )
            for rule_id, title, pat, flags in SECRET_PATTERNS
        ]

    def _redact_line(
        self,
        line: str,
        rule_id: str = "",
        match: Optional[Tuple[int, int] | re.Match[str]] = None,
    ) -> str:
        """Redact matched secret values on a line without exposing credentials."""
        redacted = line
        if rule_id == "SEC-011" and match is not None:
            if isinstance(match, tuple):
                start, end = match
            else:
                grp = match.lastindex or 0
                start, end = match.span(grp)
            redacted = f"{redacted[:start]}[REDACTED_SECRET]{redacted[end:]}"

        for pat_rule_id, _, pattern, _, _ in self.patterns:
            if pat_rule_id == "SEC-003":
                redacted = _PEM_REDACT_RE.sub("[REDACTED]", redacted)
            elif pat_rule_id == "SEC-004":
                redacted = _GENERIC_ASSIGN_REDACT_RE.sub(r'\1"[REDACTED]"', redacted)
            elif pat_rule_id == "SEC-010":

                def _mask_dsn_password(m: re.Match[str]) -> str:
                    if _is_placeholder_secret(m.group(2)):
                        return m.group(0)
                    pw_rel_start = m.start(2) - m.start()
                    pw_rel_end = m.end(2) - m.start()
                    full = m.group(0)
                    return f"{full[:pw_rel_start]}[REDACTED]{full[pw_rel_end:]}"

                redacted = pattern.sub(_mask_dsn_password, redacted)
            else:
                redacted = pattern.sub("[REDACTED]", redacted)
        return redacted

    def _format_redacted_snippet(
        self,
        line: str,
        rule_id: str,
        match: Optional[Tuple[int, int] | re.Match[str]] = None,
    ) -> str:
        marker = "[REDACTED_SECRET]" if rule_id == "SEC-011" else "[REDACTED]"
        redacted = self._redact_line(line, rule_id=rule_id, match=match).strip()
        snippet = redacted[:80]
        if marker not in snippet:
            snippet = f"{redacted[:65]} ... {marker}"
        return snippet

    def scan(
        self,
        content: str,
        file_path: str = "",
        added_lines: Optional[Set[int]] = None,
    ) -> List[Finding]:
        findings: List[Finding] = []
        lines = content.splitlines()
        entropy_exempt = _is_entropy_exempt_file(file_path)
        is_bootstrap = _is_bootstrap_file(file_path)
        in_corpus_b64 = False
        in_pyz_b64 = False

        for line_idx, line in enumerate(lines, 1):
            enter_pyz = False
            if in_pyz_b64:
                if _PYZ_B64_END_RE.match(line):
                    in_pyz_b64 = False
                    continue
                if _PYZ_B64_LINE_RE.match(line):
                    continue
                if line.strip():
                    in_pyz_b64 = False
            elif in_corpus_b64:
                stripped = line.strip()
                if stripped.startswith(")"):
                    in_corpus_b64 = False
                    continue
                if _CORPUS_B64_LINE_RE.match(line):
                    continue
                if stripped:
                    in_corpus_b64 = False
            elif _CORPUS_B64_START_RE.match(line):
                in_corpus_b64 = True
                continue
            elif is_bootstrap and _PYZ_B64_START_RE.search(line):
                enter_pyz = True

            if enter_pyz:
                in_pyz_b64 = True

            if added_lines is not None and line_idx not in added_lines:
                continue
            if _is_suppressed_line(line):
                continue

            generic_snippet: Optional[str] = None
            known_spans: List[Tuple[int, int]] = []
            for rule_id, title, pattern, severity, desc in self.patterns:
                matched_obj: Optional[re.Match[str]] = None
                if rule_id == "SEC-010":
                    for candidate in pattern.finditer(line):
                        if not _is_placeholder_secret(candidate.group(2)):
                            matched_obj = candidate
                            break
                else:
                    matched_obj = pattern.search(line)

                if matched_obj is None:
                    continue

                if rule_id != "SEC-004":
                    known_spans.append(matched_obj.span())
                if generic_snippet is None:
                    generic_snippet = self._format_redacted_snippet(
                        line, rule_id=rule_id, match=matched_obj
                    )
                findings.append(
                    Finding(
                        severity=severity,
                        title=f"Secret Detected: {title}",
                        message=f"{desc} Line (redacted): {generic_snippet}",
                        file_path=file_path,
                        line_number=line_idx,
                        rule_id=rule_id,
                    )
                )

            if not entropy_exempt:
                entropy_span = _find_high_entropy_match(line)
                if entropy_span is not None and not any(
                    max(entropy_span[0], ks[0]) < min(entropy_span[1], ks[1])
                    for ks in known_spans
                ):
                    sec11_snippet = self._format_redacted_snippet(
                        line, rule_id="SEC-011", match=entropy_span
                    )
                    findings.append(
                        Finding(
                            severity=Severity.IMPORTANT,
                            title="Secret Detected: High-Entropy Secret Literal",
                            message=f"{_RULE_DESCRIPTIONS['SEC-011']} Line (redacted): {sec11_snippet}",
                            file_path=file_path,
                            line_number=line_idx,
                            rule_id="SEC-011",
                        )
                    )
        return findings
