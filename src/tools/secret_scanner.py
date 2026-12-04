"""
Secret and credential detection tool.
"""

import re
from typing import List, Optional

from src.models.review import Finding, Severity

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


SECRET_PATTERNS = [
    (
        "OpenAI API Key",
        r"sk-[a-zA-Z0-9_\-]{20,}",
        Severity.BLOCKER,
        "SEC-001",
        "Found hardcoded OpenAI API key.",
    ),
    (
        "AWS Access Key ID",
        r"(?:A3T[A-Z0-9]|AKIA|AGPA|AIDA|AROA|AIPA|ANPA|ANVA|ASIA)[A-Z0-9]{16}",
        Severity.BLOCKER,
        "SEC-002",
        "Found hardcoded AWS Access Key.",
    ),
    (
        "Private Key Header",
        r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----",
        Severity.BLOCKER,
        "SEC-003",
        "Found embedded cryptographic private key.",
    ),
    (
        "Generic Secret Assignment",
        r"(?:password|secret|api_key|access_token|bearer)\s*=\s*['\"][a-zA-Z0-9_\-\.]{8,}['\"]",
        Severity.BLOCKER,
        "SEC-004",
        "Found potential plaintext password or secret token assignment.",
    ),
]


class SecretScannerTool:
    """Scans code content for hardcoded secrets, passwords, and private keys."""

    def __init__(self):
        self.patterns = [
            (name, re.compile(pat, re.IGNORECASE), sev, rule_id, desc)
            for name, pat, sev, rule_id, desc in SECRET_PATTERNS
        ]

    def _redact_line(self, line: str) -> str:
        """Redact all matched secret values and inline PEM bodies on a line."""
        redacted = line
        for _, pattern, _, rule_id, _ in self.patterns:
            if rule_id == "SEC-003":
                redacted = _PEM_REDACT_RE.sub("[REDACTED]", redacted)
            elif rule_id == "SEC-004":
                redacted = _GENERIC_ASSIGN_REDACT_RE.sub(r'\1"[REDACTED]"', redacted)
            else:
                redacted = pattern.sub("[REDACTED]", redacted)
        return redacted

    def scan(self, content: str, file_path: str = "") -> List[Finding]:
        findings: List[Finding] = []
        lines = content.splitlines()

        for line_idx, line in enumerate(lines, 1):
            if _is_suppressed_line(line):
                continue

            redacted_snippet: Optional[str] = None
            for name, pattern, severity, rule_id, desc in self.patterns:
                if pattern.search(line):
                    if redacted_snippet is None:
                        redacted = self._redact_line(line).strip()
                        snippet = redacted[:80]
                        if "[REDACTED]" not in snippet:
                            snippet = f"{redacted[:65]} ... [REDACTED]"
                        redacted_snippet = snippet
                    findings.append(
                        Finding(
                            severity=severity,
                            title=f"Secret Detected: {name}",
                            message=f"{desc} Line (redacted): {redacted_snippet}",
                            file_path=file_path,
                            line_number=line_idx,
                            rule_id=rule_id,
                        )
                    )
        return findings
