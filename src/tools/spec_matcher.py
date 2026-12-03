"""
Spec Compliance & Acceptance Criteria Matcher Tool.
"""

import re
from typing import List

from src.models.review import Finding, Severity

_NON_CONTRACT_SECTION = re.compile(
    r"^#{1,4}\s+[^\n]*(?:alternatives\s+considered|risks,\s*failure\s+modes|non-goals|out\s+of\s+scope)[^\n]*(?:\n.*?)?(?=^#{1,4}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_OUT_OF_SCOPE_LINE = re.compile(r"^\s*[-*]\s*\*\*Out of Scope\*\*:.*$", re.IGNORECASE | re.MULTILINE)
_ACCEPTANCE_SECTION = re.compile(
    r"^#{2,3}\s+[^\n]*(?:user\s+stories|acceptance\s+criteria)[^\n]*(?:\n.*?)?(?=^#{1,2}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_GHERKIN_FENCE = re.compile(r"```gherkin[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)


def _extract_acceptance_scope(spec_content: str) -> str:
    """Restrict spec matching to acceptance criteria / Gherkin scenarios, excluding non-goals and declined options."""
    cleaned = _NON_CONTRACT_SECTION.sub("", spec_content)
    cleaned = _OUT_OF_SCOPE_LINE.sub("", cleaned)

    parts: list[str] = []
    for sec in _ACCEPTANCE_SECTION.finditer(cleaned):
        parts.append(sec.group(0))
    for block in _GHERKIN_FENCE.finditer(cleaned):
        parts.append(block.group(1))

    if parts:
        return "\n".join(parts)
    return cleaned


class SpecComplianceTool:
    """Verifies that code diffs satisfy key acceptance terms and Gherkin scenarios."""

    def scan(self, code_content: str, spec_content: str = "", file_path: str = "") -> List[Finding]:
        findings: List[Finding] = []
        if not spec_content:
            return findings

        scoped_spec = _extract_acceptance_scope(spec_content)

        # Check for error handling scenarios (e.g. 404 / 403)
        if "404" in scoped_spec or "not found" in scoped_spec.lower():
            if (
                "404" not in code_content
                and "NotFound" not in code_content
                and "not_found" not in code_content.lower()
            ):
                findings.append(
                    Finding(
                        severity=Severity.IMPORTANT,
                        title="Missing Spec Scenario: 404 Not Found",
                        message="Spec requires 404 / Not Found handling, but no matching error status was found in code.",
                        file_path=file_path,
                        rule_id="SPEC-001",
                    )
                )

        # Check for auth requirements
        if (
            "jwt" in scoped_spec.lower()
            or "bearer" in scoped_spec.lower()
            or "auth" in scoped_spec.lower()
        ):
            if (
                "auth" not in code_content.lower()
                and "token" not in code_content.lower()
                and "user" not in code_content.lower()
            ):
                findings.append(
                    Finding(
                        severity=Severity.IMPORTANT,
                        title="Missing Spec Scenario: Authentication",
                        message="Spec mandates authentication verification, but no auth or token check was detected.",
                        file_path=file_path,
                        rule_id="SPEC-002",
                    )
                )

        return findings
