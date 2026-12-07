#!/usr/bin/env python3
"""Enforce YAML front-matter SDLC artifact chain integrity and citation validity.

Pure Python 3.14 stdlib so CI can run this before package installation.
Legacy numbered artifacts (`000-*.md` through `<legacy_max_number>-*.md`, default 12)
without YAML front matter are grandfathered cleanly; all higher-numbered artifacts,
dated `YYYY-MM-DD-*.md` artifacts, and files carrying YAML front matter are enforced strictly.

Checks:
1. Shape: `slug`, `kind` (matching directory), valid `status` per kind state
   machine, `parent` on plans (resolving spec or explicit `none`), and
   `shipped:` on `shipped` plans.
2. Slug consistency & Hard Confirm for Design: intent cannot remain
   `proposed`/`rejected` once a spec or plan shares its slug; no non-abandoned
   plan may point at a `draft` spec; plan `parent` must be a spec artifact
   carrying the same slug.
3. Shipped commit reachability: `shipped:` must be a hex commit SHA present in
   git and reachable from `HEAD` (gracefully degraded on shallow clones).
4. Repo-wide citations: every `docs/{intent,specs,plans}/<dated>.md` reference
   in tracked files must exist on disk.
5. Bidirectional plan checkboxes: `shipped` plans may not have unticked `- [ ]`
   boxes; non-shipped plans with `- [x]` boxes and zero `- [ ]` boxes fail.
6. Branch/staged code traceability (`--require-plan-for-code`): when changed
   files touch configured `code_prefixes`, requires zero `draft` specs and at
   least one active (`approved` / `in-progress`) or newly branch-shipped YAML plan
   (historical shipped plans on `main` never authorize new code changes).
7. Spec Mermaid diagrams (`require_spec_mermaid`, `spec_mermaid_since`): active YAML
   specs dated on or after `spec_mermaid_since` must contain a fenced Mermaid
   architecture diagram (`flowchart`, `graph`, `architecture-beta`, `block-beta`,
   or C4) and either a Mermaid `sequenceDiagram` block or explicit `N/A` in the
   Sequence Diagram section.
8. Approval stamps (`require_approval_stamp`, `approval_stamp_since`): validates
   `approved_by`, `approved_on`, and `approval_ref` on specs and plans; enforces
   stamp presence from cutoff, blocks stamped drafts, and ensures plan
   `approved_on` does not predate its parent spec approval.

Exit codes: 0 clean, 1 violations found.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import fnmatch
import json
import pathlib
import re
import subprocess
import sys
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
BASE_CANDIDATES = ("origin/main", "main")
DEFAULT_LEGACY_MAX_NUMBER = 12
DEFAULT_REQUIRE_SPEC_MERMAID = True
DEFAULT_SPEC_MERMAID_SINCE = "2026-12-02"
DEFAULT_REQUIRE_SPEC_ALTERNATIVES = True
DEFAULT_SPEC_ALTERNATIVES_SINCE = "2026-12-03"
DEFAULT_CODE_PREFIXES: tuple[str, ...] = (
    "src/",
    "app/",
    "backend/",
    "frontend/",
    "packages/",
    "lib/",
    "cmd/",
    "pkg/",
    "services/",
    "scripts/",
    "README.md",
    "AGENTS.md",
)

STATES: dict[str, set[str]] = {
    "intent": {"proposed", "accepted", "superseded", "rejected"},
    "spec": {"draft", "approved", "superseded"},
    "plan": {"draft", "approved", "in-progress", "shipped", "abandoned"},
    "report": {"final"},
}

KIND_OF_DIR: dict[str, str] = {
    "intent": "intent",
    "specs": "spec",
    "plans": "plan",
    "reports": "report",
    "reviews": "report",
}

DECIDED_INTENT = frozenset({"accepted", "superseded"})
ACTIVE_PLAN = frozenset({"approved", "in-progress"})

_LEGACY_NUMBERED = re.compile(r"^([0-9]{3})-.*\.md$")
_CITATION = re.compile(r"docs/(?:specs|plans|intent)/\d{4}-\d{2}-\d{2}-[0-9A-Za-z._-]*\.md")
_SHA = re.compile(r"[0-9a-f]{7,40}")
_OPEN_BOX = re.compile(r"^\s*[-*]\s\[ \]", re.MULTILINE)
_DONE_BOX = re.compile(r"^\s*[-*]\s\[[xX]\]", re.MULTILINE)
_SKIP_FILENAMES = frozenset({"README.md", "00-ROADMAP.md"})
_DATED_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})-")
_MERMAID_FENCE = re.compile(r"```mermaid[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)
_ARCH_MERMAID = re.compile(
    r"^\s*(?:flowchart|graph|architecture-beta|block-beta|C4Context|C4Container|C4Component)\b",
    re.MULTILINE,
)
_SEQ_MERMAID = re.compile(r"^\s*sequenceDiagram\b", re.MULTILINE)
_SEQ_SECTION = re.compile(
    r"^#{2,4}\s+[^\n]*sequence\s+diagram[^\n]*(?:\n(.*?))?(?=^#{1,4}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_ALT_SECTION = re.compile(
    r"^#{2,4}\s+[^\n]*alternatives\s+considered[^\n]*(?:\n(.*?))?(?=^#{1,4}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_BRACKET_PLACEHOLDER = re.compile(r"\[[^\]]+\]")
_NA_MARKER = re.compile(r"\bN/A\b", re.IGNORECASE)
_CITATION_SKIP = re.compile(
    r"(?:^|/)(?:tests?|__tests__)/"
    r"|(?:^|/)test_[^/]+\.py$"
    r"|\.(?:test|spec)\.(?:ts|tsx|js|jsx|mts|cts)$"
    r"|^docs/reviews/"
)
_FILE_MAP_SECTION = re.compile(
    r"^#{2,4}\s+(?:\d+\.\s+)?file\s+change\s+map\b[^\n]*(?:\n(.*?))?(?=^#{1,4}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_BACKTICK_TOKEN = re.compile(r"`([^`]+)`")


def _strip_dot_slash(path_text: str) -> str:
    s = path_text.replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s


def _matches_path_rule(rel: str, rule: str) -> bool:
    norm_rule = _strip_dot_slash(rule)
    norm_rel = _strip_dot_slash(rel)
    if not norm_rule:
        return False
    if norm_rule.endswith("/"):
        return norm_rel.startswith(norm_rule) or norm_rel == norm_rule.rstrip("/")
    return norm_rel == norm_rule or norm_rel.startswith(norm_rule + "/")


def _extract_file_change_map_patterns(plan_text: str) -> list[str]:
    patterns: list[str] = []
    for match in _FILE_MAP_SECTION.finditer(plan_text):
        body = match.group(1) or ""
        for raw_line in body.splitlines():
            stripped = raw_line.strip()
            if not stripped.startswith("|"):
                continue
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if not cells:
                continue
            first = cells[0]
            if not first or all(ch in "-: " for ch in first):
                continue
            if first.lower() in {"path", "file", "files", "target", "target path"}:
                continue
            bt = _BACKTICK_TOKEN.search(first)
            token = (bt.group(1) if bt else first).strip()
            token = _strip_dot_slash(token)
            if not token or token.startswith("["):
                continue
            patterns.append(token)
    return patterns


def _path_matches_boundary(rel: str, patterns: list[str]) -> bool:
    norm_rel = _strip_dot_slash(rel)
    for pat in patterns:
        if pat.endswith("/") and norm_rel.startswith(pat):
            return True
        if norm_rel == pat or fnmatch.fnmatch(norm_rel, pat):
            return True
        if "/**/" in pat and fnmatch.fnmatch(norm_rel, pat.replace("/**/", "/")):
            return True
    return False


@dataclasses.dataclass(frozen=True)
class Artifact:
    rel: str
    name: str
    kind: str
    slug: str | None
    status: str | None
    parent: str | None
    shipped: str | None
    approved_by: str | None = None
    approved_on: str | None = None
    approval_ref: str | None = None


def _load_guard_config(repo: pathlib.Path) -> dict[str, Any]:
    cfg_path = repo / ".sdlc" / "guard.json"
    if not cfg_path.is_file():
        cfg_path = repo / "sdlc-guard.json"
    if not cfg_path.is_file():
        return {}
    try:
        loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _front_matter_value(rest: str) -> str:
    """Decode one flat YAML scalar: quoted (single or double) or plain with ` #` comments."""
    if rest[:1] in ("'", '"'):
        quote = rest[0]
        out: list[str] = []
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


def _split_front_matter(text: str) -> tuple[dict[str, str] | None, str]:
    """Parse a leading flat YAML front matter block (stdlib only).

    CRLF/CR/BOM-safe and quote-aware. Kept byte-identical in agent_guard.py,
    check_docs_chain.py, generate_docs_index.py, and agent_surfaces.py
    (tests/unit/test_front_matter_parity.py). Returns (fields, body); fields is
    None when the text has no closed `---` block, and body is then the input text.
    """
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    if norm.startswith("\ufeff"):
        norm = norm[1:]
    lines = norm.split("\n")
    if lines[0].rstrip() != "---":
        return None, text
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        return None, text
    fields: dict[str, str] = {}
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
    return fields, "\n".join(lines[end + 1 :])


def read_front_matter(path: pathlib.Path) -> dict[str, str] | None:
    """Parse leading flat YAML `---` front matter without external dependencies."""
    text = path.read_text(encoding="utf-8", errors="ignore")
    return _split_front_matter(text)[0]


def _approval_stamp_problems(
    fields: dict[str, str], file_date: str | None, today: datetime.date
) -> list[str]:
    """Validate optional/required approval stamp fields (`approved_by`, `approved_on`, `approval_ref`).

    Kept byte-identical in agent_guard.py and check_docs_chain.py
    (tests/unit/test_front_matter_parity.py).
    """
    raw_by = fields.get("approved_by") or ""
    raw_on = fields.get("approved_on") or ""
    raw_ref = fields.get("approval_ref") or ""
    approved_by = raw_by.strip()
    approved_on = raw_on.strip()
    approval_ref = raw_ref.strip()

    problems: list[str] = []
    has_by = bool(approved_by)
    has_on = bool(approved_on)

    if has_by != has_on:
        problems.append("approved_by and approved_on must both be set")

    if has_by:
        denylisted_agents = {
            "agent",
            "ai",
            "assistant",
            "bot",
            "llm",
            "model",
            "architect",
            "engineer",
            "verifier",
            "product-owner",
            "coordinator",
            "claude",
            "claude code",
            "codex",
            "gemini",
            "copilot",
            "cursor",
            "antigravity",
            "jetski",
            "dsh",
            "deepseek",
        }
        placeholders = {"tbd", "todo", "n/a", "none", "unknown", "-"}
        if "\n" in approved_by or "\r" in approved_by or len(approved_by) > 100:
            problems.append(
                f"approved_by `{approved_by}` must name the approving human (single line of 1-100 characters)"
            )
        elif any(ch in approved_by for ch in "<>[]"):
            problems.append(
                f"approved_by `{approved_by}` must name the approving human (placeholder brackets are not allowed)"
            )
        else:
            norm = approved_by.lower()
            if norm.startswith("@"):
                norm = norm[1:]
            if norm in denylisted_agents:
                problems.append(
                    f"approved_by `{approved_by}` must name the approving human (cannot be an agent or role name)"
                )
            elif norm in placeholders:
                problems.append(
                    f"approved_by `{approved_by}` must name the approving human (placeholder value)"
                )

    if has_on:
        parsed_on: datetime.date | None = None
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", approved_on):
            try:
                parsed_on = datetime.date.fromisoformat(approved_on)
            except ValueError:
                parsed_on = None
        if parsed_on is None:
            problems.append(f"approved_on `{approved_on}` must be a real YYYY-MM-DD date")
        else:
            if file_date:
                try:
                    file_dt = datetime.date.fromisoformat(file_date)
                except ValueError:
                    file_dt = None
                if file_dt is not None and parsed_on < file_dt:
                    problems.append(
                        f"approved_on {approved_on} is earlier than the artifact date {file_date}"
                    )
            if parsed_on > today + datetime.timedelta(days=1):
                problems.append(f"approved_on {approved_on} is in the future")

    if approval_ref and (
        "\n" in approval_ref or "\r" in approval_ref or len(approval_ref) > 200
    ):
        problems.append("approval_ref must be a single line of at most 200 characters")

    return problems


def read_artifacts(
    docs: pathlib.Path,
    repo: pathlib.Path,
    problems: list[str],
    *,
    legacy_max_number: int = DEFAULT_LEGACY_MAX_NUMBER,
) -> list[Artifact]:
    artifacts: list[Artifact] = []
    for directory, kind in KIND_OF_DIR.items():
        folder = docs / directory
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            if path.name in _SKIP_FILENAMES:
                continue
            rel = path.relative_to(repo).as_posix()
            fields = read_front_matter(path)
            if fields is None:
                legacy_match = _LEGACY_NUMBERED.match(path.name)
                if legacy_match and int(legacy_match.group(1)) <= legacy_max_number:
                    continue
                problems.append(f"{rel}: no YAML front matter block")
                artifacts.append(Artifact(rel, path.name, kind, None, None, None, None))
                continue
            for required in ("slug", "kind", "status"):
                if not fields.get(required):
                    problems.append(f"{rel}: front matter is missing `{required}`")
            if fields.get("kind") not in (None, "", kind):
                problems.append(
                    f"{rel}: kind is `{fields['kind']}` but it sits in docs/{directory}/"
                )
            status = fields.get("status")
            if status and status not in STATES[kind]:
                allowed = ", ".join(sorted(STATES[kind]))
                problems.append(f"{rel}: status `{status}` is not one of: {allowed}")

            parent = fields.get("parent")
            if kind == "plan":
                if not parent:
                    problems.append(
                        f"{rel}: a plan must declare `parent` (a spec path, or `none`)"
                    )
                elif parent != "none" and not (repo / parent).exists():
                    problems.append(f"{rel}: parent `{parent}` does not resolve")
                if status == "shipped" and not fields.get("shipped"):
                    problems.append(
                        f"{rel}: status is shipped but there is no `shipped:` commit SHA"
                    )
            artifacts.append(
                Artifact(
                    rel=rel,
                    name=path.name,
                    kind=kind,
                    slug=fields.get("slug") or None,
                    status=status or None,
                    parent=parent or None,
                    shipped=fields.get("shipped") or None,
                    approved_by=(fields.get("approved_by") or "").strip() or None,
                    approved_on=(fields.get("approved_on") or "").strip() or None,
                    approval_ref=(fields.get("approval_ref") or "").strip() or None,
                )
            )
    return artifacts


def check_slug_consistency(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    by_slug: dict[str, list[Artifact]] = {}
    for artifact in artifacts:
        if artifact.slug:
            by_slug.setdefault(artifact.slug, []).append(artifact)
    by_rel = {artifact.rel: artifact for artifact in artifacts}
    checked = 0

    for slug, group in sorted(by_slug.items()):
        intent = next((a for a in group if a.kind == "intent"), None)
        specs = [a for a in group if a.kind == "spec"]
        plans = [a for a in group if a.kind == "plan"]
        downstream = specs + plans

        if intent is not None and intent.status is not None and downstream:
            checked += 1
            if intent.status not in DECIDED_INTENT:
                names = ", ".join(sorted(d.name for d in downstream))
                verdict = (
                    "was rejected, but"
                    if intent.status == "rejected"
                    else f"is still `{intent.status}`, but"
                )
                problems.append(
                    f"{intent.rel}: {verdict} {names} already exists for slug `{slug}`"
                )

        # Hard Confirm for Design: no non-abandoned plan may point at a still-draft spec
        specs_by_rel = {s.rel: s for s in specs}
        for plan in (p for p in plans if p.status not in (None, "abandoned")):
            spec = specs_by_rel.get(str(plan.parent))
            if spec is not None and spec.status == "draft":
                checked += 1
                problems.append(
                    f"{plan.rel}: is `{plan.status}` while its spec {spec.name} is still `draft` "
                    "(obtain human design confirmation before advancing)"
                )

    for plan in artifacts:
        if plan.kind != "plan" or plan.parent in (None, "none"):
            continue
        target = by_rel.get(str(plan.parent))
        if target is None:
            if (repo / str(plan.parent)).exists():
                checked += 1
                problems.append(
                    f"{plan.rel}: parent `{plan.parent}` exists but is not an artifact"
                )
            continue
        checked += 1
        if target.kind != "spec":
            problems.append(
                f"{plan.rel}: parent `{plan.parent}` is a {target.kind}, not a spec"
            )
        elif target.slug != plan.slug:
            problems.append(
                f"{plan.rel}: parent `{plan.parent}` carries slug `{target.slug}`, "
                f"not `{plan.slug}`"
            )
    return checked


def _git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=repo)


def _resolve_base(repo: pathlib.Path, explicit: str | None) -> str | None:
    candidates = (explicit,) if explicit else BASE_CANDIDATES
    for ref in candidates:
        if ref and _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode == 0:
            return ref
    return None


def _branch_context(
    repo: pathlib.Path, base: str | None
) -> tuple[set[str], str | None, str | None]:
    if _git(repo, "rev-parse", "--git-dir").returncode != 0:
        return set(), None, None
    branch = _git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() or None
    resolved_base = _resolve_base(repo, base)
    merge_base = ""
    changed: set[str] = set()
    if resolved_base and _git(repo, "rev-parse", "--verify", "HEAD").returncode == 0:
        merge_base = _git(repo, "merge-base", resolved_base, "HEAD").stdout.strip()
        head = _git(repo, "rev-parse", "HEAD").stdout.strip()
        if merge_base and merge_base != head:
            diff_out = _git(repo, "diff", "--name-only", "--no-renames", f"{merge_base}..HEAD").stdout
            changed.update(line.strip() for line in diff_out.splitlines() if line.strip())

    status_out = _git(repo, "status", "--porcelain").stdout
    for line in status_out.splitlines():
        if len(line) >= 4:
            path = line[3:].strip()
            if " -> " in path:
                old_path, new_path = path.split(" -> ", 1)
                old_clean = old_path.strip().strip('"')
                new_clean = new_path.strip().strip('"')
                if old_clean:
                    changed.add(old_clean)
                if new_clean:
                    changed.add(new_clean)
            else:
                cleaned = path.strip('"')
                if cleaned:
                    changed.add(cleaned)
    return changed, (merge_base or None), branch


def _changed_files(
    repo: pathlib.Path, *, staged: bool, base: str | None
) -> tuple[set[str], str | None]:
    if _git(repo, "rev-parse", "--git-dir").returncode != 0:
        return set(), None
    if staged:
        out = _git(
            repo, "diff", "--cached", "--name-only", "--no-renames", "--diff-filter=ACMRD"
        ).stdout
        return {line.strip() for line in out.splitlines() if line.strip()}, None

    changed, merge_base, _ = _branch_context(repo, base)
    return changed, merge_base


def check_code_changes_have_plan(
    artifacts: list[Artifact],
    repo: pathlib.Path,
    code_prefixes: tuple[str, ...],
    *,
    staged: bool,
    base: str | None,
    problems: list[str],
    protected_paths: tuple[str, ...] = (),
    enforce_plan_file_boundary: bool = False,
) -> int:
    changed, merge_base = _changed_files(repo, staged=staged, base=base)
    scope_label = "staged diff" if staged else "branch diff"

    if protected_paths:
        for path in sorted(changed):
            if any(_matches_path_rule(path, p) for p in protected_paths):
                problems.append(
                    f"{scope_label} modifies `{path}`, which matches `protected_paths` "
                    "in guard config."
                )

    changed_code = sorted(
        path for path in changed if any(_matches_path_rule(path, p) for p in code_prefixes)
    )
    if not changed_code:
        return 0

    draft_specs = [a.rel for a in artifacts if a.kind == "spec" and a.status == "draft"]
    if draft_specs:
        problems.append(
            f"code changes ({', '.join(changed_code[:5])}) are blocked while design spec(s) sit at "
            f"`status: draft`: {', '.join(draft_specs)}. Confirm design before implementing."
        )
        return len(changed_code)

    authorizing_plans = [a for a in artifacts if a.kind == "plan" and a.status in ACTIVE_PLAN]

    if not authorizing_plans:
        # Allow a branch PR (both branch diff and staged follow-up commits) whose plan was
        # stamped `shipped` ON THIS BRANCH (not inherited from main).
        branch_changed, branch_merge_base, current_branch = _branch_context(repo, base)
        eff_merge_base = merge_base or branch_merge_base
        if current_branch not in ("main", "master") and eff_merge_base:
            has_head = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD").returncode == 0
            for art in artifacts:
                if art.kind != "plan" or art.status != "shipped" or art.rel not in branch_changed:
                    continue
                if not art.shipped or not _SHA.fullmatch(art.shipped):
                    continue
                if (
                    not has_head
                    or _git(repo, "cat-file", "-e", f"{art.shipped}^{{commit}}").returncode != 0
                ):
                    continue
                if _git(repo, "merge-base", "--is-ancestor", art.shipped, "HEAD").returncode != 0:
                    continue
                if (
                    _git(repo, "merge-base", "--is-ancestor", art.shipped, eff_merge_base).returncode
                    == 0
                ):
                    continue
                authorizing_plans.append(art)

    if not authorizing_plans:
        sample = ", ".join(changed_code[:5])
        if len(changed_code) > 5:
            sample += f" (+{len(changed_code) - 5} more)"
        problems.append(
            f"{scope_label} modifies code ({sample}) without an active (`approved` or `in-progress`) "
            "or newly branch-shipped YAML plan in `docs/plans/`. Historical `shipped` plans and "
            "legacy artifacts do not authorize new code changes."
        )
        return len(changed_code)

    if enforce_plan_file_boundary:
        patterns: list[str] = []
        for plan in authorizing_plans:
            text = (repo / plan.rel).read_text(encoding="utf-8", errors="ignore")
            patterns.extend(_extract_file_change_map_patterns(text))
        if not patterns:
            problems.append(
                f"{scope_label} modifies code while `enforce_plan_file_boundary` is enabled, "
                "but no target paths are declared in the active plan's `## 2. File Change Map`."
            )
        else:
            for path in changed_code:
                if not _path_matches_boundary(path, patterns):
                    problems.append(
                        f"{scope_label} modifies `{path}`, which is outside the active plan's "
                        "`## 2. File Change Map` boundary (`enforce_plan_file_boundary: true`)."
                    )

    return len(changed_code)


def _root_commits(repo: pathlib.Path) -> set[str]:
    res = _git(repo, "rev-list", "--max-parents=0", "HEAD")
    if res.returncode != 0:
        return set()
    return {line.strip() for line in res.stdout.splitlines() if line.strip()}


def _is_unmodified_root_import(
    repo: pathlib.Path, rel: str, root_commits: set[str]
) -> bool:
    if not root_commits:
        return False
    log_res = _git(repo, "log", "--follow", "--format=%H", "--", rel)
    if log_res.returncode != 0:
        return False
    commits = [line.strip() for line in log_res.stdout.splitlines() if line.strip()]
    if len(commits) != 1 or commits[0] not in root_commits:
        return False
    status_res = _git(repo, "status", "--porcelain", "--", rel)
    return status_res.returncode == 0 and not status_res.stdout.strip()


def check_shipped_commits(
    artifacts: list[Artifact],
    repo: pathlib.Path,
    problems: list[str],
    *,
    allow_inherited_root_stamps: bool = False,
) -> int:
    stamped = [a for a in artifacts if a.kind == "plan" and a.shipped]
    if not stamped:
        return 0
    if _git(repo, "rev-parse", "--git-dir").returncode != 0:
        print(f"docs-chain: not a git checkout; {len(stamped)} shipped commit(s) unverified")
        return 0
    if _git(repo, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        print(f"docs-chain: shallow clone; {len(stamped)} shipped commit(s) unverified")
        return 0
    if _git(repo, "rev-parse", "--verify", "HEAD").returncode != 0:
        print(f"docs-chain: no commits yet; {len(stamped)} shipped commit(s) unverified")
        return 0

    verdicts: dict[str, str | None] = {}
    for sha in sorted({str(a.shipped) for a in stamped}):
        if not _SHA.fullmatch(sha):
            verdicts[sha] = "is not a commit SHA (branches, tags, or HEAD move)"
        elif _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            verdicts[sha] = "is not a commit in this repository"
        elif _git(repo, "merge-base", "--is-ancestor", sha, "HEAD").returncode != 0:
            verdicts[sha] = "is a commit, but is not reachable from HEAD"
        else:
            verdicts[sha] = None

    root_commits: set[str] | None = None
    exempted = 0
    for plan in stamped:
        why = verdicts[str(plan.shipped)]
        if why is not None:
            if allow_inherited_root_stamps and why == "is not a commit in this repository":
                if root_commits is None:
                    root_commits = _root_commits(repo)
                if _is_unmodified_root_import(repo, plan.rel, root_commits):
                    exempted += 1
                    continue
            problems.append(f"{plan.rel}: shipped `{plan.shipped}` {why}")
    if exempted > 0:
        print(f"docs-chain: exempted {exempted} inherited root-commit shipped stamp(s)")
    return len(stamped)


def check_citations(repo: pathlib.Path, problems: list[str]) -> int:
    ls = _git(repo, "ls-files", "-z")
    if ls.returncode != 0:
        return 0
    checked = 0
    for name in ls.stdout.split("\0"):
        if not name or _CITATION_SKIP.search(name):
            continue
        path = repo / name
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for match in sorted(set(_CITATION.findall(text))):
            checked += 1
            if not (repo / match).exists():
                problems.append(f"{name}: cites `{match}`, which does not exist")
    return checked


def check_plan_checkboxes(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status != "shipped":
            continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        open_boxes = _OPEN_BOX.findall(text)
        if open_boxes:
            problems.append(
                f"{art.rel}: shipped with {len(open_boxes)} unticked task box(es). "
                "Tick completed items or rewrite dropped tasks as `- [x] Task - DROPPED: <reason>`."
            )
    return checked


def check_finished_plans_are_stamped(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status in ("shipped", "abandoned", None):
            continue
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        if _DONE_BOX.search(text) and not _OPEN_BOX.search(text):
            checked += 1
            problems.append(
                f"{art.rel}: every task is ticked but status is {art.status!r}. "
                "Stamp `status: shipped` with `shipped: <sha>` or untick incomplete tasks."
            )
    return checked


def check_plans_account_for_feature_map(
    artifacts: list[Artifact],
    repo: pathlib.Path,
    problems: list[str],
    *,
    feature_map_rule_from: str = "",
) -> int:
    """When docs/FEATURE-MAP.md exists, shipped plans must explicitly account for it."""
    feature_map_rel = "docs/FEATURE-MAP.md"
    if not (repo / feature_map_rel).is_file():
        return 0
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status != "shipped":
            continue
        if feature_map_rule_from:
            date_match = _DATED_PREFIX.match(art.name)
            if not date_match or date_match.group(1) < feature_map_rule_from:
                continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        if feature_map_rel not in text:
            problems.append(
                f"{art.rel}: shipped without accounting for `{feature_map_rel}`. "
                "Add a task line naming it (ticked, or `- [x] Update docs/FEATURE-MAP.md - DROPPED: <reason>`)."
            )
    return checked


def check_spec_mermaid_diagrams(
    artifacts: list[Artifact],
    repo: pathlib.Path,
    problems: list[str],
    *,
    require_spec_mermaid: bool = DEFAULT_REQUIRE_SPEC_MERMAID,
    spec_mermaid_since: str = DEFAULT_SPEC_MERMAID_SINCE,
) -> int:
    """Require Mermaid architecture diagram + sequence diagram (or N/A) in active specs."""
    if not require_spec_mermaid:
        return 0
    checked = 0
    for art in artifacts:
        if art.kind != "spec" or art.status in (None, "superseded"):
            continue
        if spec_mermaid_since:
            date_match = _DATED_PREFIX.match(art.name)
            if not date_match or date_match.group(1) < spec_mermaid_since:
                continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        blocks = _MERMAID_FENCE.findall(text)
        has_arch = any(_ARCH_MERMAID.search(body) for body in blocks)
        if not has_arch:
            problems.append(
                f"{art.rel}: missing required Mermaid architecture diagram block "
                "(add a fenced `mermaid` `flowchart` or architecture diagram)."
            )
        has_seq = any(_SEQ_MERMAID.search(body) for body in blocks)
        if not has_seq:
            has_na = any(
                _NA_MARKER.search(match.group(0)) for match in _SEQ_SECTION.finditer(text)
            )
            if not has_na:
                problems.append(
                    f"{art.rel}: missing Mermaid `sequenceDiagram` for complex flows "
                    "(add a `sequenceDiagram` block or state `N/A` in the Sequence Diagram section)."
                )
    return checked


def check_spec_alternatives(
    artifacts: list[Artifact],
    repo: pathlib.Path,
    problems: list[str],
    *,
    require_spec_alternatives: bool,
    spec_alternatives_since: str,
) -> int:
    if not require_spec_alternatives:
        return 0
    checked = 0
    for art in artifacts:
        if art.kind != "spec" or art.status in (None, "superseded"):
            continue
        if spec_alternatives_since:
            date_match = _DATED_PREFIX.match(art.name)
            if not date_match or date_match.group(1) < spec_alternatives_since:
                continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        match = _ALT_SECTION.search(text)
        if match is None:
            problems.append(
                f"{art.rel}: missing required 'Alternatives Considered' section "
                "(document declined architectural options and trade-offs)."
            )
            continue
        body = _HTML_COMMENT.sub("", match.group(1) or "")
        substantive = False
        for raw_line in body.splitlines():
            stripped = raw_line.strip()
            if not stripped or all(ch in "-_* " for ch in stripped):
                continue
            if stripped.startswith("*") and stripped.endswith("*") and stripped.count("*") == 2:
                continue
            cleaned = _BRACKET_PLACEHOLDER.sub("", stripped)
            if re.search(r"[A-Za-z]{2,}", cleaned):
                substantive = True
                break
        if not substantive:
            problems.append(
                f"{art.rel}: 'Alternatives Considered' contains only empty template placeholders "
                "(add substantive declined options and rationale)."
            )
    return checked


def check_approval_stamps(
    artifacts: list[Artifact],
    problems: list[str],
    *,
    require_approval_stamp: bool = False,
    approval_stamp_since: str = "",
) -> int:
    """Validate R1-R4 approval stamp rules on specs and plans."""
    today = datetime.date.today()
    checked = 0
    valid_spec_dates: dict[str, tuple[str, datetime.date]] = {}

    for art in artifacts:
        if art.kind not in ("spec", "plan"):
            continue
        has_by = bool(art.approved_by)
        has_on = bool(art.approved_on)
        has_ref = bool(art.approval_ref)
        has_stamp = has_by or has_on or has_ref

        if art.status == "draft":
            if has_stamp:
                problems.append(
                    f"{art.rel}: draft artifact carries an approval stamp; remove it or promote the artifact"
                )
            continue

        needs_stamp = False
        if require_approval_stamp and not _LEGACY_NUMBERED.match(art.name):
            if (art.kind == "spec" and art.status == "approved") or (
                art.kind == "plan" and art.status in ("approved", "in-progress", "shipped")
            ):
                if not approval_stamp_since:
                    needs_stamp = True
                else:
                    date_match = _DATED_PREFIX.match(art.name)
                    if date_match and date_match.group(1) >= approval_stamp_since:
                        needs_stamp = True
        if needs_stamp and not (has_by and has_on):
            problems.append(
                f"{art.rel}: status `{art.status}` requires `approved_by:` and `approved_on:` "
                "front matter (AGENTS.md rule 2)"
            )

        if has_stamp:
            checked += 1
            date_match = _DATED_PREFIX.match(art.name)
            file_date = date_match.group(1) if date_match else None
            stamp_fields: dict[str, str] = {}
            if art.approved_by:
                stamp_fields["approved_by"] = art.approved_by
            if art.approved_on:
                stamp_fields["approved_on"] = art.approved_on
            if art.approval_ref:
                stamp_fields["approval_ref"] = art.approval_ref
            stamp_errs = _approval_stamp_problems(stamp_fields, file_date, today)
            for err in stamp_errs:
                problems.append(f"{art.rel}: {err}")
            if (
                art.kind == "spec"
                and art.approved_on
                and not any(e.startswith("approved_on ") for e in stamp_errs)
                and re.fullmatch(r"\d{4}-\d{2}-\d{2}", art.approved_on)
            ):
                spec_dt: datetime.date | None = None
                try:
                    spec_dt = datetime.date.fromisoformat(art.approved_on)
                except ValueError:
                    spec_dt = None
                if spec_dt is not None:
                    valid_spec_dates[art.rel] = (art.approved_on, spec_dt)

    for art in artifacts:
        if art.kind != "plan" or art.status == "draft" or art.parent in (None, "none"):
            continue
        if not art.approved_on or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", art.approved_on):
            continue
        try:
            plan_dt = datetime.date.fromisoformat(art.approved_on)
        except ValueError:
            continue
        parent_info = valid_spec_dates.get(str(art.parent))
        if parent_info is not None:
            spec_on_str, spec_dt = parent_info
            if plan_dt < spec_dt:
                problems.append(
                    f"{art.rel}: approved_on {art.approved_on} is earlier than parent spec approval {spec_on_str}"
                )

    return checked


def _parse_guard_date(
    guard_cfg: dict[str, Any],
    key: str,
    default: str,
    guard_cfg_rel: str,
    problems: list[str],
) -> str:
    if key not in guard_cfg:
        return default
    raw = guard_cfg.get(key)
    if raw in (None, ""):
        return ""
    valid = False
    if isinstance(raw, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        try:
            datetime.date.fromisoformat(raw)
            valid = True
        except ValueError:
            valid = False
    if valid:
        return str(raw)
    problems.append(f"{guard_cfg_rel}: {key} must be YYYY-MM-DD or empty")
    return ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify SDLC docs chain integrity.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument(
        "--require-plan-for-code",
        action="store_true",
        help="Fail when changed code files lack an active or newly branch-shipped YAML plan",
    )
    parser.add_argument(
        "--staged",
        action="store_true",
        help="Check staged diff (use with --require-plan-for-code in pre-commit hooks)",
    )
    parser.add_argument(
        "--base",
        default=None,
        help="Base git ref for branch diff (default: origin/main, main)",
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    docs = repo / "docs"
    guard_cfg = _load_guard_config(repo)
    legacy_max_raw = guard_cfg.get("legacy_max_number", DEFAULT_LEGACY_MAX_NUMBER)
    legacy_max_number = int(legacy_max_raw) if isinstance(legacy_max_raw, int) else DEFAULT_LEGACY_MAX_NUMBER
    require_spec_mermaid = bool(
        guard_cfg.get("require_spec_mermaid", DEFAULT_REQUIRE_SPEC_MERMAID)
    )
    require_spec_alternatives = bool(
        guard_cfg.get("require_spec_alternatives", DEFAULT_REQUIRE_SPEC_ALTERNATIVES)
    )
    code_prefixes = tuple(str(p) for p in (guard_cfg.get("code_prefixes") or DEFAULT_CODE_PREFIXES))
    protected_paths = tuple(str(p) for p in (guard_cfg.get("protected_paths") or ()))
    enforce_plan_file_boundary = bool(guard_cfg.get("enforce_plan_file_boundary", False))
    require_approval_stamp = bool(guard_cfg.get("require_approval_stamp", False))
    allow_inherited_root_stamps = bool(guard_cfg.get("allow_inherited_root_stamps", False))
    guard_cfg_rel = ".sdlc/guard.json" if (repo / ".sdlc" / "guard.json").is_file() else "sdlc-guard.json"
    problems: list[str] = []
    spec_mermaid_since = _parse_guard_date(
        guard_cfg, "spec_mermaid_since", DEFAULT_SPEC_MERMAID_SINCE, guard_cfg_rel, problems
    )
    spec_alternatives_since = _parse_guard_date(
        guard_cfg, "spec_alternatives_since", DEFAULT_SPEC_ALTERNATIVES_SINCE, guard_cfg_rel, problems
    )
    feature_map_rule_from = _parse_guard_date(
        guard_cfg, "feature_map_rule_from", "", guard_cfg_rel, problems
    )
    approval_stamp_since = _parse_guard_date(
        guard_cfg, "approval_stamp_since", "", guard_cfg_rel, problems
    )

    artifacts = read_artifacts(docs, repo, problems, legacy_max_number=legacy_max_number)
    rules = check_slug_consistency(artifacts, repo, problems)
    commits = check_shipped_commits(
        artifacts,
        repo,
        problems,
        allow_inherited_root_stamps=allow_inherited_root_stamps,
    )
    citations = check_citations(repo, problems)
    boxes = check_plan_checkboxes(artifacts, repo, problems)
    check_finished_plans_are_stamped(artifacts, repo, problems)
    mapped = check_plans_account_for_feature_map(
        artifacts,
        repo,
        problems,
        feature_map_rule_from=feature_map_rule_from,
    )
    spec_diagrams = check_spec_mermaid_diagrams(
        artifacts,
        repo,
        problems,
        require_spec_mermaid=require_spec_mermaid,
        spec_mermaid_since=spec_mermaid_since,
    )
    spec_alternatives = check_spec_alternatives(
        artifacts,
        repo,
        problems,
        require_spec_alternatives=require_spec_alternatives,
        spec_alternatives_since=spec_alternatives_since,
    )
    stamps = check_approval_stamps(
        artifacts,
        problems,
        require_approval_stamp=require_approval_stamp,
        approval_stamp_since=approval_stamp_since,
    )
    code_checked = 0
    if args.require_plan_for_code:
        code_checked = check_code_changes_have_plan(
            artifacts,
            repo,
            code_prefixes,
            staged=args.staged,
            base=args.base,
            problems=problems,
            protected_paths=protected_paths,
            enforce_plan_file_boundary=enforce_plan_file_boundary,
        )

    if problems:
        print(f"docs-chain: {len(problems)} problem(s)\n")
        for problem in problems:
            print(f"  {problem}")
        return 1

    extra = f", {code_checked} changed code file(s) traced" if args.require_plan_for_code else ""
    print(
        f"docs-chain: {len(artifacts)} YAML artifacts, {citations} citations, "
        f"{commits} shipped commits, {boxes} shipped plans, {mapped} feature-map checks, "
        f"{spec_diagrams} spec diagram check(s), {spec_alternatives} spec alternatives check(s), "
        f"{stamps} approval stamps, {rules} cross-artifact rules{extra}, all consistent"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
