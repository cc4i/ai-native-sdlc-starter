"""
Data models for Code Review findings and audit reports.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class Severity(str, Enum):
    BLOCKER = "BLOCKER"
    IMPORTANT = "IMPORTANT"
    NIT = "NIT"


def parse_severity(raw: object) -> Severity:
    """Normalize a raw severity label to Severity, defaulting unknown values to IMPORTANT."""
    if isinstance(raw, Severity):
        return raw
    if raw is None:
        return Severity.IMPORTANT
    normalized = str(raw).strip().upper()
    if normalized == "BLOCKER":
        return Severity.BLOCKER
    if normalized in ("IMPORTANT", "CONSIDER"):
        return Severity.IMPORTANT
    if normalized == "NIT":
        return Severity.NIT
    return Severity.IMPORTANT


class Verdict(str, Enum):
    PASS = "PASS"
    CHANGES_REQUESTED = "CHANGES_REQUESTED"
    BLOCKED = "BLOCKED"


@dataclass
class Finding:
    severity: Severity
    title: str
    message: str
    file_path: str = ""
    line_number: Optional[int] = None
    rule_id: str = ""
    suggestion: Optional[str] = None


@dataclass
class ReviewReport:
    target_name: str
    verdict: Verdict
    findings: List[Finding] = field(default_factory=list)
    summary: str = ""
