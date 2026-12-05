"""
Spec Compliance & Acceptance Criteria Matcher Tool.
"""

import re
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple, Union

from ai_sdlc.models.review import Finding, Severity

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
_DATED_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})-")
_BRANCH_PREFIX_RE = re.compile(r"^(?:refs/heads/)?(?:feat|fix|bugfix|chore)/", re.IGNORECASE)
_SKIP_PLAN_NAMES = frozenset({"00-ROADMAP.md", "README.md"})
_ACTIVE_PLAN_STATUSES = frozenset({"in-progress", "approved"})


def _front_matter_value(rest: str) -> str:
    """Decode one flat YAML scalar: quoted (single or double) or plain with inline comments."""
    if rest[:1] in ("'", '"'):
        quote = rest[0]
        out: List[str] = []
        i = 1
        while i < len(rest):
            ch = rest[i]
            if quote == '"' and ch == "\\" and i + 1 < len(rest):
                out.append(rest[i + 1])
                i += 2
                continue
            if ch == quote:
                if quote == "'" and rest[i + 1 : i + 2] == "'":
                    out.append("'")
                    i += 2
                    continue
                tail = rest[i + 1 :].strip()
                if not tail or tail.startswith("#"):
                    return "".join(out)
                return rest
            out.append(ch)
            i += 1
        return rest
    for i, ch in enumerate(rest):
        if ch == "#" and (i == 0 or rest[i - 1] in " \t"):
            return rest[:i].rstrip()
    return rest


def _extract_front_matter(path: Path) -> Dict[str, str]:
    """Parse leading flat YAML '---' front matter without external dependencies."""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {}
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    if norm.startswith("\ufeff"):
        norm = norm[1:]
    lines = norm.split("\n")
    if not lines or lines[0].rstrip() != "---":
        return {}
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        return {}
    fields: Dict[str, str] = {}
    for raw in lines[1:end]:
        if not raw.strip() or raw[0] in " \t" or raw.startswith("#"):
            continue
        key, sep, rest = raw.partition(":")
        key = key.strip()
        if (
            not sep
            or not key
            or not (key[0].isalpha() or key[0] == "_")
            or not all(c.isalnum() or c in "_-" for c in key)
        ):
            continue
        fields[key] = _front_matter_value(rest.strip())
    return fields


def _normalize_rel(raw_path: str) -> str:
    norm = raw_path.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def _resolve_contained(
    repo_root: Path, root_resolved: Path, raw_rel: str, allowed_root: Path
) -> Optional[Path]:
    """Resolve a repo-relative path strictly inside allowed_root, rejecting traversal and missing files."""
    cleaned = raw_rel.strip()
    if not cleaned or cleaned.lower() == "none":
        return None
    norm = _normalize_rel(cleaned)
    if not norm or Path(norm).is_absolute():
        return None
    try:
        candidate = (root_resolved / norm).resolve()
    except OSError:
        return None
    if not candidate.is_relative_to(allowed_root) or not candidate.is_file():
        return None
    return repo_root / candidate.relative_to(root_resolved)


def _plan_parent_spec(
    repo_root: Path, root_resolved: Path, specs_root: Path, plan_path: Path
) -> Optional[Path]:
    if plan_path.name in _SKIP_PLAN_NAMES:
        return None
    fm = _extract_front_matter(plan_path)
    parent = fm.get("parent", "").strip()
    if not parent or parent.lower() == "none":
        return None
    return _resolve_contained(repo_root, root_resolved, parent, specs_root)


def discover_branch_spec(
    repo_root: Union[Path, str],
    changed_files: Sequence[str] = (),
    branch_name: str = "",
) -> Optional[Path]:
    """
    Discover the governing spec under docs/specs/ for a branch or PR diff.
    Precedence: (1) changed plan parent, (2) changed spec, (3) active branch-slug plan parent,
    (4) latest dated active plan parent. Skips 00-ROADMAP.md, parent: none, and path escapes.
    """
    root_input = Path(repo_root)
    root_resolved = root_input.resolve()
    specs_root = (root_resolved / "docs" / "specs").resolve()
    plans_root = (root_resolved / "docs" / "plans").resolve()
    if not specs_root.is_dir():
        return None

    # 1. Changed plans
    for raw in changed_files:
        norm = _normalize_rel(raw)
        if norm.startswith("docs/plans/") and norm.endswith(".md"):
            plan_path = _resolve_contained(root_input, root_resolved, norm, plans_root)
            if plan_path is not None:
                spec_path = _plan_parent_spec(root_input, root_resolved, specs_root, plan_path)
                if spec_path is not None:
                    return spec_path

    # 2. Changed specs
    for raw in changed_files:
        norm = _normalize_rel(raw)
        if (
            norm.startswith("docs/specs/")
            and norm.endswith(".md")
            and Path(norm).name != "README.md"
        ):
            spec_path = _resolve_contained(root_input, root_resolved, norm, specs_root)
            if spec_path is not None:
                return spec_path

    if not plans_root.is_dir():
        return None

    active_plans: List[Tuple[Tuple[str, str], Dict[str, str], Path, Path]] = []
    for plan_file in sorted(plans_root.glob("*.md")):
        if plan_file.name in _SKIP_PLAN_NAMES:
            continue
        plan_rel = root_input / plan_file.relative_to(root_resolved)
        fm = _extract_front_matter(plan_rel)
        if fm.get("status", "").strip().lower() not in _ACTIVE_PLAN_STATUSES:
            continue
        spec_path = _plan_parent_spec(root_input, root_resolved, specs_root, plan_rel)
        if spec_path is None:
            continue
        date_match = _DATED_PREFIX_RE.match(plan_file.name)
        date_key = date_match.group(1) if date_match else fm.get("date", "").strip()
        active_plans.append(((date_key, plan_file.name), fm, plan_file, spec_path))

    if not active_plans:
        return None

    active_plans.sort(key=lambda item: item[0], reverse=True)

    # 3. Active plan matching normalized branch slug
    norm_branch = _BRANCH_PREFIX_RE.sub("", branch_name.strip()).strip().lower()
    if norm_branch and norm_branch not in ("main", "master", "head"):
        for _, fm, plan_file, spec_path in active_plans:
            slug = fm.get("slug", "").strip().lower()
            stem_norm = _DATED_PREFIX_RE.sub("", plan_file.stem).lower()
            stem_no_plan = stem_norm[:-5] if stem_norm.endswith("-plan") else stem_norm
            if slug == norm_branch or stem_no_plan == norm_branch or stem_norm == norm_branch:
                return spec_path

    # 4. Latest dated active plan
    dated = [item for item in active_plans if item[0][0]]
    chosen = dated[0] if dated else active_plans[0]
    return chosen[3]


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

    def scan_diff(
        self,
        files_content: Mapping[str, str],
        spec_content: str = "",
        diff_text: str = "",
    ) -> List[Finding]:
        """Evaluate aggregated diff and file contents once against the specification."""
        if not spec_content:
            return []
        combined_parts = list(files_content.values())
        if diff_text:
            combined_parts.append(diff_text)
        combined_code = "\n".join(combined_parts)
        target_file = next(iter(files_content)) if len(files_content) == 1 else ""
        return self.scan(combined_code, spec_content=spec_content, file_path=target_file)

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
