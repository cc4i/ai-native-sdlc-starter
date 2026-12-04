#!/usr/bin/env python3
"""Dual-harness PreToolUse & Stop SDLC Safety Guard.

Enforces deterministic, non-negotiable SDLC rules for both:
- Anthropic Claude Code (`tool_name` / `tool_input` on stdin; exit 2 + stderr to deny)
- Google Antigravity / Jetski (`toolCall` on stdin; JSON `{"decision": "deny", "reason": ...}`)

Hard confirmation gates:
- Design (Stage 2): new specs in `docs/specs/` require YAML front matter starting at
  `status: draft`. Existing draft specs/plans cannot be self-promoted by agents.
  While any spec sits at `status: draft`, plan creation and code edits are denied until
  human confirmation promotes the spec to `status: approved`.
- Plan (Stage 3): new plans in `docs/plans/` require YAML front matter starting at
  `status: draft`. Editing `code_prefixes` (including cold start with zero YAML plans,
  or via shell writes/deletes/interpreters/patches) requires zero `draft` plans and at
  least one active (`approved` or `in-progress`) YAML plan.
- Git & PR hygiene: blocks `git add -A`/`.`, `git commit -a`/`-am`, `git commit --no-verify`/`-n`,
  `git push --no-verify`, direct commits/pushes to `main`/`master` (including refspecs and
  chained `checkout`/`switch`), `protected_paths` mutations across write and shell tools,
  and `gh pr merge --squash`/`--rebase`.

Fail-open on malformed JSON or missing optional scripts so parsing bugs never deadlock sessions.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "code_prefixes": [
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
    ],
    "require_plan_before_code": True,
    "require_design_confirm": True,
    "block_self_promotion": True,
    "enforce_plan_file_boundary": False,
    "legacy_max_number": 12,
    "protected_paths": [],
    "screenshot_dir": ".playwright-mcp/",
    "forbid_em_dash": False,
    "forbid_coauthored_by": False,
    "enable_feature_map_gate": True,
    "enable_affected_tests_gate": False,
    "enable_live_receipt_gate": False,
    "live_receipt_path": ".playwright-mcp/live-verification-receipt.json",
}

EM_DASH = "\u2014"
_IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_EXEMPT_PREFIXES = ("node_modules/", ".venv/", ".uv_cache/", ".git/")

_COAUTHOR = re.compile(r"co-authored-by\s*:", re.IGNORECASE)
_STATUS_SHIPPED_LINE = re.compile(r"^\s*status\s*:\s*shipped\s*(?:#.*)?$", re.MULTILINE)
_STATUS_DRAFT_LINE = re.compile(r"^\s*status\s*:\s*draft\s*(?:#.*)?$", re.MULTILINE)
_STATUS_ANY_LINE = re.compile(r"^\s*status\s*:\s*([^\s#]+)\s*(?:#.*)?$", re.MULTILINE)
_SHIPPED_SHA = re.compile(r"[0-9a-f]{7,40}")
_BASE_CANDIDATES = ("origin/main", "main")
_FILE_MAP_SECTION = re.compile(
    r"^#{2,4}\s+(?:\d+\.\s+)?file\s+change\s+map\b[^\n]*(?:\n(.*?))?(?=^#{1,4}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_BACKTICK_TOKEN = re.compile(r"`([^`]+)`")
_SAFE_RECEIPT_READ_CMD = re.compile(
    r"\A\s*(?:python3?\s+\S*verify_live_receipt\.py(?:\s+[^>|;&`\n]*)?|"
    r"(?:cat|jq|ls|stat)\s+[^>|;&`\n]*|"
    r"git\s+(?:commit|log|diff|show|status|grep)\b[^>|;&`]*)\s*\Z",
    re.DOTALL,
)
_SHELL_SPLIT = re.compile(r"(?:\r?\n|&&|\|\||[;|])")
_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_PYTHON_BIN_RE = re.compile(r"^python(?:\d+(?:\.\d+)*)?$")
_PERL_BIN_RE = re.compile(r"^perl(?:\d+(?:\.\d+)*)?$")
_RUBY_BIN_RE = re.compile(r"^ruby(?:\d+(?:\.\d+)*)?$")

_SEGMENT_SEPARATORS = frozenset({"\n", ";", "&&", "||", "|", "|&", "&", "(", ")"})
_OUTPUT_REDIRECT_OPS = frozenset(
    {
        ">",
        ">>",
        ">|",
        "1>",
        "1>>",
        "1>|",
        "2>",
        "2>>",
        "2>|",
        "&>",
        "&>>",
        ">&",
        "1>&",
        "2>&",
        "<>",
    }
)
_FD_DUP_REDIRECT_OPS = frozenset({">&", "1>&", "2>&"})
_HEREDOC_OPS = frozenset({"<<", "<<-", "<<<"})
_NESTED_SHELL_BINS = frozenset({"bash", "sh", "zsh", "dash", "ksh"})
_MAX_SHELL_NESTING = 6

_GIT_GLOBAL_VALUE_OPTS = frozenset(
    {
        "-C",
        "-c",
        "--git-dir",
        "--work-tree",
        "--namespace",
        "--super-prefix",
        "--config-env",
    }
)
_GIT_COMMIT_VALUE_OPTS = frozenset(
    {
        "-m",
        "--message",
        "-F",
        "--file",
        "-C",
        "--reuse-message",
        "-c",
        "--reedit-message",
        "--author",
        "--date",
        "-t",
        "--template",
        "--fixup",
        "--squash",
        "--cleanup",
        "--trailer",
    }
)
_GIT_PUSH_VALUE_OPTS = frozenset({"-o", "--push-option", "--repo", "--receive-pack", "--exec"})
_PROTECTED_BRANCH_REFS = frozenset({"main", "master", "refs/heads/main", "refs/heads/master"})

_CP_VALUE_OPTS = frozenset(
    {"-t", "--target-directory", "-S", "--suffix", "--no-preserve", "--sparse"}
)
_MV_VALUE_OPTS = frozenset({"-t", "--target-directory", "-S", "--suffix"})
_INSTALL_VALUE_OPTS = frozenset(
    {
        "-m",
        "--mode",
        "-o",
        "--owner",
        "-g",
        "--group",
        "-S",
        "--suffix",
        "-t",
        "--target-directory",
        "-Z",
        "--context",
    }
)
_PATCH_VALUE_OPTS = frozenset(
    {
        "-d",
        "--directory",
        "-r",
        "--reject-file",
        "-B",
        "--prefix",
        "-Y",
        "--basename-prefix",
        "-z",
        "--suffix",
        "-V",
        "--version-control",
        "-F",
        "--fuzz",
        "-g",
        "--get",
        "-D",
        "--ifdef",
    }
)
_GIT_APPLY_VALUE_OPTS = frozenset({"-C", "--directory", "--exclude", "--include", "--whitespace"})
_GH_PR_MERGE_VALUE_OPTS = frozenset(
    {"-t", "--subject", "-b", "--body", "-F", "--body-file", "-R", "--repo", "--match-head-commit", "--author-email"}
)

_PY_WRITE_RE = re.compile(
    r"(?:"
    r"\bopen\s*\([^)]*(?:['\"][rwxabt+]*[wax+][rwxabt+]*['\"]|mode\s*=\s*['\"][rwxabt+]*[wax+][rwxabt+]*['\"])"
    r"|\.(?:write_text|write_bytes|unlink|rmdir|rename|replace)\s*\("
    r"|\b(?:os\.(?:remove|unlink|rename|replace|open)|shutil\.(?:copy|copy2|copyfile|copytree|move|rmtree))\s*\("
    r")"
)
_NODE_WRITE_RE = re.compile(
    r"(?:"
    r"\b(?:writeFile(?:Sync)?|appendFile(?:Sync)?|unlink(?:Sync)?|rmSync|rmdir(?:Sync)?|rename(?:Sync)?|copyFile(?:Sync)?|truncate(?:Sync)?|createWriteStream)\s*\("
    r"|\b(?:openSync|fs\.open)\s*\([^)]*(?:['\"][rwxas+]*[wa+][rwxas+]*['\"]|O_WRONLY|O_RDWR|O_CREAT|O_TRUNC)"
    r")"
)
_PERL_WRITE_RE = re.compile(
    r"(?:\bopen\s*\([^)]*(?:>>?|\+<)|\b(?:unlink|rename)\b|\bFile::Copy\b)"
)
_RUBY_WRITE_RE = re.compile(
    r"(?:"
    r"\b(?:File\.(?:write|binwrite|delete|unlink|rename)|IO\.write|FileUtils\.)"
    r"|\bFile\.open\s*\([^)]*['\"][rwxab+]*[wa+][rwxab+]*['\"]"
    r")"
)
_DIR_DESTRUCTIVE_RE = re.compile(
    r"(?:"
    r"\bshutil\.(?:rmtree|move)\s*\("
    r"|\.(?:rmdir|rename|replace)\s*\("
    r"|\bos\.(?:rename|replace)\s*\("
    r"|\b(?:rmSync|rmdir(?:Sync)?|rename(?:Sync)?)\s*\("
    r"|\bFileUtils\.(?:rm_r|rm_rf|mv)\b"
    r"|\bFile\.rename\b"
    r")"
)
_STRING_LITERAL_RE = re.compile(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"")
_JS_TEMPLATE_RE = re.compile(r"`((?:[^`\\\n]|\\.)*)`")
_PATH_DIV_JOIN_RE = re.compile(
    r"\bPath\s*\(\s*(['\"])([^'\"]+)\1\s*\)((?:\s*/\s*['\"][^'\"]+['\"])+)"
)
_FUNC_PATH_JOIN_RE = re.compile(r"\b(?:os\.path\.join|path\.join|Path)\s*\(([^)]+)\)")
_PATCH_HEADER_RE = re.compile(r"^(?:---|\+\+\+)\s+(?:\"([^\"]+)\"|([^\t\n]+))", re.MULTILINE)


@dataclass
class _ShellSegment:
    argv: list[str]
    redirects: list[tuple[str, str]]
    input_redirects: list[str]
    opaque: bool = False


def _default_repo_root() -> Path:
    script_dir = Path(__file__).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


def _resolve_guard_config(repo_root: Path) -> Path:
    tidy = repo_root / ".sdlc" / "guard.json"
    if tidy.is_file():
        return tidy
    return repo_root / "sdlc-guard.json"


def load_config(repo_root: Path) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    cfg_path = _resolve_guard_config(repo_root)
    if cfg_path.is_file():
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except (OSError, json.JSONDecodeError):
            return dict(DEFAULT_CONFIG)
    return cfg


def _strip_dot_slash(path_text: str) -> str:
    s = path_text.replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s


def _resolve_path(path_text: str, repo_root: Path) -> Path:
    normalized = path_text.replace("\\", "/")
    p = Path(normalized)
    if p.is_absolute():
        return p.resolve()
    return (repo_root.resolve() / p).resolve()


def _relative(path_text: str, repo_root: Path) -> str:
    try:
        resolved = _resolve_path(path_text, repo_root)
        root_resolved = repo_root.resolve()
    except OSError:
        return _strip_dot_slash(path_text)
    try:
        return resolved.relative_to(root_resolved).as_posix()
    except ValueError:
        return resolved.as_posix()


def _matches_path_rule(
    rel: str, rule: str, *, include_parent_dir_match: bool = False
) -> bool:
    norm_rule = _strip_dot_slash(rule)
    norm_rel = _strip_dot_slash(rel)
    if not norm_rule:
        return False
    if norm_rule.endswith("/"):
        if norm_rel.startswith(norm_rule) or norm_rel == norm_rule.rstrip("/"):
            return True
    else:
        if norm_rel == norm_rule or norm_rel.startswith(norm_rule + "/"):
            return True
    if include_parent_dir_match:
        if norm_rel in ("", ".") or norm_rule.startswith(norm_rel + "/"):
            return True
    return False


def _is_dir_safe(path_text: str, repo_root: Path) -> bool:
    try:
        return _resolve_path(path_text, repo_root).is_dir()
    except OSError:
        return False


def _current_branch(repo_root: Path) -> str | None:
    try:
        done = subprocess.run(
            ["git", "symbolic-ref", "--quiet", "--short", "HEAD"],
            capture_output=True,
            text=True,
            cwd=repo_root,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip() or None


def _front_matter_fields(text: str) -> dict[str, str] | None:
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 4)
    if end == -1:
        return None
    fields: dict[str, str] = {}
    for line in text[4:end].split("\n"):
        if ":" in line:
            key, _, value = line.partition(":")
            fields[key.strip()] = value.split("#")[0].strip()
    return fields


def _front_matter_status(text: str) -> str | None:
    fields = _front_matter_fields(text)
    if fields is None:
        return None
    return fields.get("status") or None


def _draft_specs(repo_root: Path) -> list[str]:
    specs_dir = repo_root / "docs" / "specs"
    if not specs_dir.is_dir():
        return []
    drafts: list[str] = []
    for spec_path in sorted(specs_dir.glob("*.md")):
        if spec_path.name == "README.md":
            continue
        try:
            spec_text = spec_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if _front_matter_status(spec_text) == "draft":
            drafts.append(spec_path.name)
    return drafts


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


def _git(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            cwd=repo_root,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _branch_shipped_plan_valid(
    plan_rel: str,
    fields: dict[str, str],
    repo_root: Path,
    cfg: dict[str, Any],
) -> tuple[bool, str | None]:
    parent = (fields.get("parent") or "").strip()
    if cfg.get("require_design_confirm", True) and parent and parent != "none":
        parent_path = repo_root / parent
        if not parent_path.is_file():
            return False, (
                f"SDLC Policy Violation: plan `{plan_rel}` references missing parent spec `{parent}`."
            )
        parent_text = parent_path.read_text(encoding="utf-8", errors="ignore")
        if _front_matter_status(parent_text) != "approved":
            return False, (
                f"SDLC Policy Violation: plan `{plan_rel}` references `{parent}` which is not "
                "`status: approved` (hard confirm for design)."
            )

    if _current_branch(repo_root) in (None, "main", "master"):
        return False, None

    shipped_sha = (fields.get("shipped") or "").strip()
    if not _SHIPPED_SHA.fullmatch(shipped_sha):
        return False, None

    head_res = _git(repo_root, "rev-parse", "--verify", "--quiet", "HEAD")
    if head_res is None or head_res.returncode != 0:
        return False, None

    sha_res = _git(repo_root, "cat-file", "-e", f"{shipped_sha}^{{commit}}")
    if sha_res is None or sha_res.returncode != 0:
        return False, None

    merge_base = ""
    for base in _BASE_CANDIDATES:
        has_base = _git(repo_root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
        if has_base is not None and has_base.returncode == 0:
            mb_res = _git(repo_root, "merge-base", base, "HEAD")
            if mb_res is not None and mb_res.returncode == 0 and mb_res.stdout.strip():
                merge_base = mb_res.stdout.strip()
            break
    if not merge_base:
        return False, None

    reachable_res = _git(repo_root, "merge-base", "--is-ancestor", shipped_sha, "HEAD")
    if reachable_res is None or reachable_res.returncode != 0:
        return False, None

    hist_res = _git(repo_root, "merge-base", "--is-ancestor", shipped_sha, merge_base)
    if hist_res is None or hist_res.returncode == 0:
        return False, None

    diff_res = _git(repo_root, "diff", "--name-only", f"{merge_base}..HEAD")
    status_res = _git(repo_root, "status", "--porcelain")
    changed: set[str] = set()
    if diff_res is not None and diff_res.returncode == 0:
        changed.update(line.strip() for line in diff_res.stdout.splitlines() if line.strip())
    if status_res is not None and status_res.returncode == 0:
        for line in status_res.stdout.splitlines():
            if len(line) >= 4:
                path = line[3:].strip()
                if " -> " in path:
                    path = path.split(" -> ", 1)[1].strip()
                if path:
                    changed.add(path)
    if plan_rel not in changed:
        return False, None

    return True, None


def _code_edit_block_reason(rel: str, repo_root: Path, cfg: dict[str, Any]) -> str | None:
    if cfg.get("require_design_confirm", True):
        drafts = _draft_specs(repo_root)
        if drafts:
            return (
                f"SDLC Policy Violation: cannot modify `{rel}` while design spec "
                f"`docs/specs/{drafts[0]}` sits at `status: draft` "
                "(hard confirm for design). Obtain explicit human confirmation first."
            )

    if not cfg.get("require_plan_before_code", True):
        return None

    plans_dir = repo_root / "docs" / "plans"
    if not plans_dir.is_dir():
        return (
            f"SDLC Policy Violation: cannot modify `{rel}` because `docs/plans/` does not exist. "
            "Create a `status: draft` design/plan, obtain human confirmation, and promote it first."
        )

    active_valid_plan = False
    active_parent_error: str | None = None
    active_plan_texts: list[str] = []
    shipped_candidates: list[tuple[str, str, dict[str, str]]] = []
    for plan_path in sorted(plans_dir.glob("*.md")):
        if plan_path.name in ("README.md", "00-ROADMAP.md"):
            continue
        try:
            plan_text = plan_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        fields = _front_matter_fields(plan_text)
        status = fields.get("status") if fields else None
        if status is None:
            continue
        if status == "draft":
            return (
                f"SDLC Policy Violation: cannot modify `{rel}` while "
                f"`docs/plans/{plan_path.name}` sits at `status: draft` "
                "(hard pause before implementation). Obtain human approval first."
            )
        if status in ("approved", "in-progress"):
            parent = (fields or {}).get("parent") or ""
            if cfg.get("require_design_confirm", True) and parent and parent != "none":
                parent_path = repo_root / parent
                if not parent_path.is_file():
                    active_parent_error = (
                        f"SDLC Policy Violation: cannot modify `{rel}` because active plan "
                        f"`docs/plans/{plan_path.name}` references missing parent spec `{parent}`."
                    )
                    continue
                parent_text = parent_path.read_text(encoding="utf-8", errors="ignore")
                if _front_matter_status(parent_text) != "approved":
                    active_parent_error = (
                        f"SDLC Policy Violation: cannot modify `{rel}` because active plan "
                        f"`docs/plans/{plan_path.name}` references `{parent}` which is not "
                        "`status: approved` (hard confirm for design)."
                    )
                    continue
            active_valid_plan = True
            active_plan_texts.append(plan_text)
        elif status == "shipped" and fields is not None:
            shipped_candidates.append((f"docs/plans/{plan_path.name}", plan_text, fields))

    if not active_valid_plan:
        for plan_rel, plan_text, fields in shipped_candidates:
            ok, err = _branch_shipped_plan_valid(plan_rel, fields, repo_root, cfg)
            if ok:
                active_valid_plan = True
                active_plan_texts.append(plan_text)
            elif err and active_parent_error is None:
                active_parent_error = err

    if not active_valid_plan:
        if active_parent_error is not None:
            return active_parent_error
        return (
            f"SDLC Policy Violation: cannot modify `{rel}` without an active YAML plan "
            "(`status: approved` or `status: in-progress`) in `docs/plans/`. "
            "Create a `status: draft` design/plan, pause for confirmation, and promote it first."
        )

    if cfg.get("enforce_plan_file_boundary", False):
        patterns: list[str] = []
        for text in active_plan_texts:
            patterns.extend(_extract_file_change_map_patterns(text))
        if not patterns:
            return (
                f"SDLC Policy Violation: cannot modify `{rel}` because `enforce_plan_file_boundary` is "
                "enabled and no target paths are declared in the active plan's `## 2. File Change Map`."
            )
        if not _path_matches_boundary(rel, patterns):
            return (
                f"SDLC Policy Violation: `{rel}` is outside the approved active plan's "
                "`## 2. File Change Map` boundary (`enforce_plan_file_boundary: true`). "
                "Update the plan File Change Map or keep edits within declared targets."
            )
    return None


def _read_existing(path_text: str, repo_root: Path | None = None) -> str | None:
    try:
        p = _resolve_path(path_text, repo_root) if repo_root is not None else Path(path_text)
        return p.read_text(encoding="utf-8") if p.is_file() else None
    except (OSError, UnicodeDecodeError):
        return None


def _simulate_partial_edits(
    disk_text: str,
    edits: list[tuple[str, str]],
    *,
    replace_all: bool = True,
) -> tuple[str, bool]:
    resulting = disk_text
    any_matched = False
    for target, replacement in edits:
        if target and target in resulting:
            any_matched = True
            if replace_all:
                resulting = resulting.replace(target, replacement)
            else:
                resulting = resulting.replace(target, replacement, 1)
    return resulting, any_matched


def _draft_promotion_block_reason(
    rel: str,
    path_text: str,
    content: str,
    previous: str | None,
    repo_root: Path,
    cfg: dict[str, Any],
    *,
    is_partial_edit: bool = False,
    edits: list[tuple[str, str]] | None = None,
    replace_all: bool = True,
) -> str | None:
    if not cfg.get("block_self_promotion", True):
        return None

    doc_kind: str | None = None
    if (
        cfg.get("require_design_confirm", True)
        and rel.startswith("docs/specs/")
        and rel.endswith(".md")
        and rel != "docs/specs/README.md"
    ):
        doc_kind = "design spec"
    elif (
        cfg.get("require_plan_before_code", True)
        and rel.startswith("docs/plans/")
        and rel.endswith(".md")
        and rel not in ("docs/plans/README.md", "docs/plans/00-ROADMAP.md")
    ):
        doc_kind = "plan"

    if doc_kind is None:
        return None

    disk_text = _read_existing(path_text, repo_root)
    if disk_text is None and not is_partial_edit:
        disk_text = previous
    if disk_text is None or _front_matter_status(disk_text) != "draft":
        return None

    deny_msg = (
        f"SDLC Policy Violation: cannot self-promote existing {doc_kind} `{rel}` out of "
        "`status: draft` (block_self_promotion enabled). Pause for explicit human review "
        "and human promotion to `status: approved`."
    )

    if not is_partial_edit:
        if _front_matter_status(content) != "draft":
            return deny_msg
        return None

    effective_edits = edits if edits is not None else [(previous or "", content)]
    resulting_text, any_matched = _simulate_partial_edits(
        disk_text, effective_edits, replace_all=replace_all
    )
    if any_matched:
        if _front_matter_status(resulting_text) != "draft":
            return deny_msg
        return None

    for target, replacement in effective_edits:
        if _STATUS_DRAFT_LINE.search(target) and not _STATUS_DRAFT_LINE.search(replacement):
            return deny_msg
        for match in _STATUS_ANY_LINE.finditer(replacement):
            if match.group(1) != "draft":
                return deny_msg
    return None


def _strip_heredoc_bodies(command: str) -> tuple[str, list[tuple[str, str]]]:
    out_lines: list[str] = []
    heredocs: list[tuple[str, str]] = []
    pending: list[tuple[str, bool, str, list[str]]] = []
    in_sq = False
    in_dq = False

    for line in command.splitlines():
        if pending:
            delim, strip_tabs, hdr_line, body_lines = pending[0]
            check_line = line.lstrip("\t") if strip_tabs else line
            if check_line == delim:
                heredocs.append((hdr_line, "\n".join(body_lines)))
                pending.pop(0)
            else:
                body_lines.append(line)
            continue

        out_lines.append(line)
        i = 0
        n = len(line)
        escaped = False
        at_word_start = True

        while i < n:
            ch = line[i]
            if escaped:
                escaped = False
                at_word_start = False
                i += 1
                continue
            if in_sq:
                if ch == "'":
                    in_sq = False
                at_word_start = False
                i += 1
                continue
            if in_dq:
                if ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_dq = False
                at_word_start = False
                i += 1
                continue

            if ch == "\\":
                escaped = True
                at_word_start = False
                i += 1
                continue
            if ch == "'":
                in_sq = True
                at_word_start = False
                i += 1
                continue
            if ch == '"':
                in_dq = True
                at_word_start = False
                i += 1
                continue
            if ch == "#" and at_word_start:
                break
            if ch in (" ", "\t"):
                at_word_start = True
                i += 1
                continue
            if line[i : i + 2] == "<<":
                if line[i : i + 3] == "<<<":
                    i += 3
                    at_word_start = True
                    continue
                i += 2
                strip_tabs = False
                if i < n and line[i] == "-":
                    strip_tabs = True
                    i += 1
                while i < n and line[i] in (" ", "\t"):
                    i += 1
                delim_chars: list[str] = []
                d_sq = False
                d_dq = False
                d_esc = False
                while i < n:
                    dc = line[i]
                    if d_esc:
                        delim_chars.append(dc)
                        d_esc = False
                        i += 1
                        continue
                    if d_sq:
                        if dc == "'":
                            d_sq = False
                        else:
                            delim_chars.append(dc)
                        i += 1
                        continue
                    if d_dq:
                        if dc == '"':
                            d_dq = False
                        elif dc == "\\" and i + 1 < n:
                            delim_chars.append(line[i + 1])
                            i += 1
                        else:
                            delim_chars.append(dc)
                        i += 1
                        continue
                    if dc == "\\":
                        d_esc = True
                        i += 1
                        continue
                    if dc == "'":
                        d_sq = True
                        i += 1
                        continue
                    if dc == '"':
                        d_dq = True
                        i += 1
                        continue
                    if dc in (" ", "\t", ";", "&", "|", "<", ">", "(", ")", "\r"):
                        break
                    delim_chars.append(dc)
                    i += 1
                delim = "".join(delim_chars)
                if delim:
                    pending.append((delim, strip_tabs, line, []))
                at_word_start = True
                continue

            at_word_start = ch in (";", "&", "|", "(", ")", "<", ">")
            i += 1

    for _delim, _strip_tabs, hdr_line, body_lines in pending:
        heredocs.append((hdr_line, "\n".join(body_lines)))

    return "\n".join(out_lines), heredocs


def _scan_dollar_sub(s: str, start: int) -> tuple[str, int]:
    """Scan balanced $(...) starting at index of '$'. Returns (inner, next_index)."""
    i = start + 2
    n = len(s)
    depth = 1
    in_sq = False
    in_dq = False
    escaped = False
    while i < n and depth > 0:
        ch = s[i]
        if escaped:
            escaped = False
            i += 1
            continue
        if in_sq:
            if ch == "'":
                in_sq = False
            i += 1
            continue
        if in_dq:
            if ch == "\\":
                escaped = True
            elif ch == '"':
                in_dq = False
            i += 1
            continue
        if ch == "\\":
            escaped = True
        elif ch == "'":
            in_sq = True
        elif ch == '"':
            in_dq = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return s[start + 2 : i], i + 1
        i += 1
    raise ValueError("unclosed command substitution")


def _scan_backtick_sub(s: str, start: int) -> tuple[str, int]:
    """Scan `...` starting at index of '`'. Returns (inner, next_index)."""
    i = start + 1
    n = len(s)
    chars: list[str] = []
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n and s[i + 1] in ("`", "\\", "$"):
            chars.append(s[i + 1])
            i += 2
            continue
        if ch == "`":
            return "".join(chars), i + 1
        chars.append(ch)
        i += 1
    raise ValueError("unclosed backtick command substitution")


def _extract_command_substitutions(text: str) -> list[str]:
    subs: list[str] = []
    i = 0
    n = len(text)
    in_sq = False
    in_dq = False
    escaped = False
    while i < n:
        ch = text[i]
        if escaped:
            escaped = False
            i += 1
            continue
        if in_sq:
            if ch == "'":
                in_sq = False
            i += 1
            continue
        if ch == "\\":
            escaped = True
            i += 1
            continue
        if ch == "'" and not in_dq:
            in_sq = True
            i += 1
            continue
        if ch == '"':
            in_dq = not in_dq
            i += 1
            continue
        if ch == "$" and i + 1 < n and text[i + 1] == "(":
            if i + 2 < n and text[i + 2] == "(":
                i += 3
                continue
            try:
                inner, nxt = _scan_dollar_sub(text, i)
            except ValueError:
                i += 2
                continue
            if inner.strip():
                subs.append(inner)
            i = nxt
            continue
        if ch == "`":
            try:
                inner, nxt = _scan_backtick_sub(text, i)
            except ValueError:
                i += 1
                continue
            if inner.strip():
                subs.append(inner)
            i = nxt
            continue
        i += 1
    return subs


def _tokenize_shell(stripped_command: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    buf: list[str] = []
    in_word = False
    i = 0
    n = len(stripped_command)

    def flush() -> None:
        nonlocal in_word
        if in_word:
            tokens.append(("word", "".join(buf)))
            buf.clear()
            in_word = False

    while i < n:
        ch = stripped_command[i]

        if ch in (" ", "\t", "\r"):
            flush()
            i += 1
            continue

        if ch == "\n":
            flush()
            tokens.append(("op", "\n"))
            i += 1
            continue

        if ch == "#" and not in_word:
            while i < n and stripped_command[i] != "\n":
                i += 1
            continue

        if ch == "'":
            in_word = True
            i += 1
            while i < n and stripped_command[i] != "'":
                buf.append(stripped_command[i])
                i += 1
            if i >= n:
                raise ValueError("unclosed single quote")
            i += 1
            continue

        if ch == '"':
            in_word = True
            i += 1
            while i < n and stripped_command[i] != '"':
                c = stripped_command[i]
                if c == "\\" and i + 1 < n:
                    nxt = stripped_command[i + 1]
                    if nxt == "\n":
                        i += 2
                        continue
                    if nxt in ('"', "\\", "$", "`"):
                        buf.append(nxt)
                        i += 2
                        continue
                buf.append(c)
                i += 1
            if i >= n:
                raise ValueError("unclosed double quote")
            i += 1
            continue

        if ch == "\\":
            if i + 1 < n:
                if stripped_command[i + 1] == "\n":
                    i += 2
                    continue
                in_word = True
                buf.append(stripped_command[i + 1])
                i += 2
                continue
            in_word = True
            buf.append("\\")
            i += 1
            continue

        if ch == "$" and i + 1 < n and stripped_command[i + 1] == "(":
            in_word = True
            _, nxt = _scan_dollar_sub(stripped_command, i)
            buf.append(stripped_command[i:nxt])
            i = nxt
            continue

        if ch == "`":
            in_word = True
            _, nxt = _scan_backtick_sub(stripped_command, i)
            buf.append(stripped_command[i:nxt])
            i = nxt
            continue

        # fd-prefixed output redirections (1>, 1>>, 1>|, 1>&, 2>, 2>>, 2>|, 2>&)
        if not in_word and ch in ("1", "2") and i + 1 < n and stripped_command[i + 1] == ">":
            three = stripped_command[i : i + 3]
            if three in ("1>>", "1>|", "1>&", "2>>", "2>|", "2>&"):
                tokens.append(("op", three))
                i += 3
                continue
            tokens.append(("op", stripped_command[i : i + 2]))
            i += 2
            continue

        three = stripped_command[i : i + 3]
        if three in ("<<-", "<<<", "&>>"):
            flush()
            tokens.append(("op", three))
            i += 3
            continue

        two = stripped_command[i : i + 2]
        if two in ("&&", "||", "|&", "&>", "<<", ">>", ">|", ">&", "<>"):
            flush()
            tokens.append(("op", two))
            i += 2
            continue

        if ch in (";", "|", "&", "(", ")", "<", ">"):
            flush()
            tokens.append(("op", ch))
            i += 1
            continue

        in_word = True
        buf.append(ch)
        i += 1

    flush()
    return tokens


def _should_record_output_redirect(op: str, target: str) -> bool:
    cleaned = target.strip()
    if not cleaned or cleaned == "-" or cleaned.startswith("/dev/"):
        return False
    if op in _FD_DUP_REDIRECT_OPS and cleaned.isdigit():
        return False
    if cleaned.startswith("&") and (cleaned[1:].isdigit() or cleaned[1:] == "-"):
        return False
    return True


def _parse_shell_segments(stripped_command: str, *, _depth: int = 0) -> list[_ShellSegment]:
    segments: list[_ShellSegment] = []
    try:
        tokens = _tokenize_shell(stripped_command)
    except ValueError:
        for raw_seg in _SHELL_SPLIT.split(stripped_command):
            seg_text = raw_seg.strip()
            if not seg_text or seg_text.startswith("#"):
                continue
            try:
                words = shlex.split(seg_text)
            except ValueError:
                words = seg_text.split()
            if words:
                segments.append(_ShellSegment(argv=words, redirects=[], input_redirects=[]))
        return segments

    argv: list[str] = []
    redirects: list[tuple[str, str]] = []
    input_redirects: list[str] = []

    def emit_segment() -> None:
        nonlocal argv, redirects, input_redirects
        if argv or redirects or input_redirects:
            segments.append(
                _ShellSegment(argv=argv, redirects=redirects, input_redirects=input_redirects)
            )
            argv = []
            redirects = []
            input_redirects = []

    idx = 0
    total = len(tokens)
    while idx < total:
        kind, val = tokens[idx]
        if kind == "op":
            if val in _SEGMENT_SEPARATORS:
                emit_segment()
                idx += 1
                continue
            if val in _HEREDOC_OPS:
                idx += 2 if idx + 1 < total and tokens[idx + 1][0] == "word" else 1
                continue
            if val in _OUTPUT_REDIRECT_OPS:
                if idx + 1 < total and tokens[idx + 1][0] == "word":
                    target = tokens[idx + 1][1]
                    if _should_record_output_redirect(val, target):
                        redirects.append((val, target))
                    if val == "<>":
                        input_redirects.append(target)
                    idx += 2
                else:
                    idx += 1
                continue
            if val == "<":
                if idx + 1 < total and tokens[idx + 1][0] == "word":
                    input_redirects.append(tokens[idx + 1][1])
                    idx += 2
                else:
                    idx += 1
                continue
            idx += 1
            continue

        argv.append(val)
        idx += 1

    emit_segment()

    subs = _extract_command_substitutions(stripped_command)
    if subs:
        if _depth < _MAX_SHELL_NESTING:
            for sub in subs:
                segments.extend(_parse_shell_segments(sub, _depth=_depth + 1))
        else:
            segments.append(_opaque_segment())

    return segments


def _opaque_segment() -> _ShellSegment:
    return _ShellSegment(argv=[], redirects=[], input_redirects=[], opaque=True)


def _nested_shell_code(argv: list[str]) -> str | None:
    """Return inline code run by `bash|sh|zsh|dash|ksh -c <code>` or `eval <args...>`."""
    norm = _normalize_argv(argv)
    if not norm:
        return None
    name = Path(norm[0]).name
    if name == "eval":
        joined = " ".join(norm[1:]).strip()
        return joined or None
    if name not in _NESTED_SHELL_BINS:
        return None
    has_c = False
    j = 1
    n = len(norm)
    while j < n:
        tok = norm[j]
        if tok == "--":
            j += 1
            break
        if tok in ("--rcfile", "--init-file"):
            j += 2
            continue
        if tok.startswith("--"):
            j += 1
            continue
        if len(tok) > 1 and tok[0] in ("-", "+"):
            flags = tok[1:]
            if tok[0] == "-" and "c" in flags:
                has_c = True
            j += 1 + sum(1 for ch in flags if ch in ("o", "O"))
            continue
        break
    if has_c and j < n:
        return norm[j]
    return None


def _expand_shell_command(
    command: str, *, _depth: int = 0
) -> tuple[list[_ShellSegment], list[tuple[str, str]]]:
    """Strip heredocs, parse segments, and recursively re-parse `sh -c` / `eval` code in place.

    Nesting beyond `_MAX_SHELL_NESTING` yields an opaque segment so callers fail closed.
    """
    stripped, heredocs = _strip_heredoc_bodies(command)
    segments: list[_ShellSegment] = []
    all_heredocs = list(heredocs)
    for seg in _parse_shell_segments(stripped):
        segments.append(seg)
        nested = _nested_shell_code(seg.argv)
        if nested is None:
            continue
        if _depth >= _MAX_SHELL_NESTING:
            segments.append(_opaque_segment())
            continue
        inner_segments, inner_heredocs = _expand_shell_command(nested, _depth=_depth + 1)
        segments.extend(inner_segments)
        all_heredocs.extend(inner_heredocs)
    return segments, all_heredocs


def _normalize_argv(argv: list[str]) -> list[str]:
    i = 0
    n = len(argv)
    while i < n:
        tok = argv[i]
        if _ENV_ASSIGN_RE.match(tok):
            i += 1
            continue
        cmd = Path(tok).name
        if cmd == "env":
            i += 1
            while i < n:
                t = argv[i]
                if t == "--":
                    i += 1
                    break
                if t in ("-u", "--unset", "-C", "--chdir", "-S", "--split-string"):
                    i += 2
                    continue
                if t.startswith("-") or _ENV_ASSIGN_RE.match(t):
                    i += 1
                    continue
                break
            continue
        if cmd == "command":
            i += 1
            while i < n and argv[i].startswith("-"):
                if argv[i] == "--":
                    i += 1
                    break
                i += 1
            continue
        if cmd == "nohup":
            i += 1
            continue
        if cmd == "time":
            i += 1
            while i < n and argv[i] == "-p":
                i += 1
            continue
        if cmd == "nice":
            i += 1
            while i < n and argv[i].startswith("-"):
                if argv[i] in ("-n", "--adjustment"):
                    i += 2
                    continue
                i += 1
            continue
        break
    return argv[i:]


def _git_subcommand(argv: list[str]) -> tuple[str, list[str]] | None:
    if not argv or Path(argv[0]).name != "git":
        return None
    i = 1
    n = len(argv)
    while i < n and argv[i].startswith("-"):
        tok = argv[i]
        if tok in _GIT_GLOBAL_VALUE_OPTS and i + 1 < n:
            i += 2
        else:
            i += 1
    if i >= n:
        return None
    return argv[i], argv[i + 1 :]


def _git_args_have_flag(
    sub_args: list[str],
    *,
    long_flags: tuple[str, ...],
    short_chars: str = "",
    value_opts: frozenset[str] = frozenset(),
    short_value_stop: str = "",
) -> bool:
    j = 0
    n = len(sub_args)
    while j < n:
        tok = sub_args[j]
        if tok == "--":
            break
        if tok in value_opts:
            j += 2
            continue
        if any(tok.startswith(opt + "=") for opt in value_opts if opt.startswith("--")):
            j += 1
            continue
        if tok in long_flags:
            return True
        if short_chars and tok.startswith("-") and not tok.startswith("--") and len(tok) >= 2:
            for ch in tok[1:]:
                if ch in short_chars:
                    return True
                if ch in short_value_stop:
                    break
        j += 1
    return False


def _git_add_is_broad(sub_args: list[str]) -> bool:
    after_dd = False
    for tok in sub_args:
        if not after_dd:
            if tok == "--":
                after_dd = True
                continue
            if tok in ("-A", "-u", "--all", "--update"):
                return True
            if tok.startswith("-") and not tok.startswith("--") and len(tok) >= 2:
                if any(ch in ("A", "u") for ch in tok[1:]):
                    return True
                continue
            if tok.startswith("-"):
                continue
        if tok in (".", "./"):
            return True
    return False


def _update_switched_branch(subcmd: str, sub_args: list[str], current: bool) -> bool:
    if subcmd == "checkout":
        create_target: str | None = None
        has_dd = "--" in sub_args
        pos: list[str] = []
        j = 0
        n = len(sub_args)
        while j < n:
            tok = sub_args[j]
            if tok == "--":
                break
            if tok in ("-b", "-B", "--orphan"):
                if j + 1 < n:
                    create_target = sub_args[j + 1]
                j += 2
                continue
            if tok in ("-U", "--unified", "--conflict", "--pathspec-from-file"):
                j += 2
                continue
            if tok.startswith("-"):
                j += 1
                continue
            pos.append(tok)
            j += 1
        if create_target is not None:
            return create_target in ("main", "master")
        if has_dd:
            return current
        if pos:
            return pos[0] in ("main", "master")
        return current

    if subcmd == "switch":
        create_target = None
        pos = []
        j = 0
        n = len(sub_args)
        while j < n:
            tok = sub_args[j]
            if tok == "--":
                break
            if tok in ("-c", "-C", "--create", "--force-create", "--orphan"):
                if j + 1 < n:
                    create_target = sub_args[j + 1]
                j += 2
                continue
            if tok.startswith(("--create=", "--force-create=", "--orphan=")):
                create_target = tok.split("=", 1)[1]
                j += 1
                continue
            if tok.startswith(("-c", "-C")) and len(tok) > 2:
                create_target = tok[2:]
                j += 1
                continue
            if tok in ("--conflict",):
                j += 2
                continue
            if tok.startswith("-"):
                j += 1
                continue
            pos.append(tok)
            j += 1
        if create_target is not None:
            return create_target in ("main", "master")
        if pos:
            return pos[0] in ("main", "master")
        return current

    return current


def _git_push_targets_protected(sub_args: list[str]) -> bool:
    has_repo_flag = False
    pos: list[str] = []
    j = 0
    n = len(sub_args)
    after_dd = False
    while j < n:
        tok = sub_args[j]
        if not after_dd:
            if tok == "--":
                after_dd = True
                j += 1
                continue
            if tok == "--repo":
                has_repo_flag = True
                j += 2
                continue
            if tok.startswith("--repo="):
                has_repo_flag = True
                j += 1
                continue
            if tok in _GIT_PUSH_VALUE_OPTS:
                j += 2
                continue
            if tok.startswith("-"):
                j += 1
                continue
        pos.append(tok)
        j += 1

    refspecs = pos if has_repo_flag else pos[1:]
    for refspec in refspecs:
        cleaned = refspec.lstrip("+")
        dest = cleaned.split(":", 1)[1] if ":" in cleaned else cleaned
        if dest in _PROTECTED_BRANCH_REFS:
            return True
    return False


def _gh_pr_merge_rewrite_flag(argv: list[str]) -> str | None:
    if len(argv) < 3 or Path(argv[0]).name != "gh" or argv[1] != "pr" or argv[2] != "merge":
        return None
    j = 3
    n = len(argv)
    while j < n:
        tok = argv[j]
        if tok == "--":
            break
        if tok in _GH_PR_MERGE_VALUE_OPTS:
            j += 2
            continue
        if any(tok.startswith(opt + "=") for opt in _GH_PR_MERGE_VALUE_OPTS if opt.startswith("--")):
            j += 1
            continue
        if tok in ("--squash", "--rebase"):
            return tok
        if tok.startswith("-") and not tok.startswith("--") and len(tok) >= 2:
            for ch in tok[1:]:
                if ch in ("s", "r"):
                    return tok
                if ch in ("t", "b", "F", "R"):
                    break
        j += 1
    return None


def _extract_patch_targets(patch_text: str, strip_level: int | None) -> list[str]:
    targets: list[str] = []
    for match in _PATCH_HEADER_RE.finditer(patch_text):
        raw = (match.group(1) or match.group(2) or "").strip()
        if not raw or raw == "/dev/null":
            continue
        raw = raw.split("\t", 1)[0].strip()
        if not raw or raw == "/dev/null":
            continue
        norm = raw.replace("\\", "/")
        if strip_level is not None:
            parts = norm.split("/")
            stripped = "/".join(parts[strip_level:]) if strip_level < len(parts) else norm
        elif norm.startswith(("a/", "b/")):
            stripped = norm[2:]
        else:
            stripped = norm
        if stripped:
            targets.append(stripped)
    return targets


def _extract_code_paths(code: str, lang: str) -> list[str]:
    candidates: list[str] = []
    for match in _PATH_DIV_JOIN_RE.finditer(code):
        base = match.group(2)
        rest_parts = [m.group(1) or m.group(2) for m in _STRING_LITERAL_RE.finditer(match.group(3))]
        joined = "/".join([base, *rest_parts])
        if joined:
            candidates.append(joined)
    for match in _FUNC_PATH_JOIN_RE.finditer(code):
        parts = [m.group(1) or m.group(2) for m in _STRING_LITERAL_RE.finditer(match.group(1))]
        if parts:
            candidates.append("/".join(parts))
    for match in _STRING_LITERAL_RE.finditer(code):
        val = match.group(1) if match.group(1) is not None else match.group(2)
        if val:
            candidates.append(val)
    if lang == "node":
        for match in _JS_TEMPLATE_RE.finditer(code):
            val = match.group(1)
            if val:
                candidates.append(val)
    return candidates


def _interpreter_family(cmd_name: str) -> str | None:
    if _PYTHON_BIN_RE.fullmatch(cmd_name):
        return "python"
    if cmd_name in ("node", "nodejs"):
        return "node"
    if _PERL_BIN_RE.fullmatch(cmd_name):
        return "perl"
    if _RUBY_BIN_RE.fullmatch(cmd_name):
        return "ruby"
    return None


def _code_has_write_primitive(code: str, lang: str) -> tuple[bool, bool]:
    if lang == "python":
        has_write = bool(_PY_WRITE_RE.search(code))
        is_dir_dest = bool(_DIR_DESTRUCTIVE_RE.search(code))
        return has_write, is_dir_dest
    if lang == "node":
        has_write = bool(_NODE_WRITE_RE.search(code))
        is_dir_dest = bool(_DIR_DESTRUCTIVE_RE.search(code))
        return has_write, is_dir_dest
    if lang == "perl":
        has_write = bool(_PERL_WRITE_RE.search(code))
        is_dir_dest = bool(_DIR_DESTRUCTIVE_RE.search(code)) or bool(re.search(r"\brename\b", code))
        return has_write, is_dir_dest
    if lang == "ruby":
        has_write = bool(_RUBY_WRITE_RE.search(code))
        is_dir_dest = bool(_DIR_DESTRUCTIVE_RE.search(code))
        return has_write, is_dir_dest
    return False, False


def _parse_perl_ruby_args(argv: list[str]) -> tuple[bool, list[str], list[str]]:
    is_inplace = False
    code_snippets: list[str] = []
    file_args: list[str] = []
    j = 1
    n = len(argv)
    after_dd = False
    while j < n:
        tok = argv[j]
        if not after_dd and tok == "--":
            after_dd = True
            j += 1
            continue
        if not after_dd and tok.startswith("-") and tok != "-":
            if tok in ("-e", "-E") and j + 1 < n:
                code_snippets.append(argv[j + 1])
                j += 2
                continue
            if tok in ("-I", "-r", "-M", "-m", "-C", "-x", "-K") and j + 1 < n:
                j += 2
                continue
            if not tok.startswith("--"):
                for idx, ch in enumerate(tok[1:]):
                    if ch == "i":
                        is_inplace = True
                        break
                    if ch in ("e", "E"):
                        rest = tok[2 + idx :]
                        if rest:
                            code_snippets.append(rest)
                        elif j + 1 < n:
                            code_snippets.append(argv[j + 1])
                            j += 1
                        break
                    if ch in ("I", "r", "M", "m"):
                        if not tok[2 + idx :] and j + 1 < n:
                            j += 1
                        break
            j += 1
            continue
        file_args.append(tok)
        j += 1
    return is_inplace, code_snippets, file_args


def _parse_python_args(argv: list[str]) -> tuple[list[str], list[str]]:
    code_snippets: list[str] = []
    extra_args: list[str] = []
    j = 1
    n = len(argv)
    while j < n:
        tok = argv[j]
        if tok == "-c" and j + 1 < n:
            code_snippets.append(argv[j + 1])
            extra_args.extend(argv[j + 2 :])
            break
        if tok.startswith("-c") and len(tok) > 2:
            code_snippets.append(tok[2:])
            extra_args.extend(argv[j + 1 :])
            break
        if tok in ("-m", "-W", "-X") and j + 1 < n:
            j += 2
            continue
        if tok.startswith("-"):
            j += 1
            continue
        extra_args.extend(argv[j + 1 :])
        break
    return code_snippets, extra_args


def _parse_node_args(argv: list[str]) -> tuple[list[str], list[str]]:
    code_snippets: list[str] = []
    extra_args: list[str] = []
    j = 1
    n = len(argv)
    after_dd = False
    while j < n:
        tok = argv[j]
        if not after_dd and tok == "--":
            after_dd = True
            j += 1
            continue
        if not after_dd:
            if tok in ("-e", "--eval", "-p", "--print") and j + 1 < n:
                code_snippets.append(argv[j + 1])
                j += 2
                continue
            if tok.startswith(("--eval=", "--print=")):
                code_snippets.append(tok.split("=", 1)[1])
                j += 1
                continue
            if tok in ("-r", "--require", "--import") and j + 1 < n:
                j += 2
                continue
            if tok.startswith("-"):
                j += 1
                continue
        extra_args.append(tok)
        j += 1
    return code_snippets, extra_args


def _shell_write_targets(
    segments: list[_ShellSegment],
    heredocs: list[tuple[str, str]],
    repo_root: Path,
) -> tuple[list[tuple[str, bool]], bool]:
    merged: dict[str, bool] = {}
    has_opaque_patch = False

    def add_target(raw_path: str, is_dir_destructive: bool) -> None:
        cleaned = raw_path.strip().strip("'\"")
        if not cleaned or cleaned == "-" or cleaned.startswith("/dev/"):
            return
        rel = _relative(cleaned, repo_root)
        merged[rel] = merged.get(rel, False) or is_dir_destructive

    def scan_inline_code(lang: str, code: str, extra_args: list[str]) -> None:
        has_write, is_dir_dest = _code_has_write_primitive(code, lang)
        if not has_write:
            return
        for cand in _extract_code_paths(code, lang):
            add_target(cand, is_dir_dest)
        for arg in extra_args:
            add_target(arg, is_dir_dest)

    # Pre-parse heredoc header lines once for patch/git-apply and interpreter matching
    parsed_heredocs: list[tuple[list[_ShellSegment], str]] = []
    for hdr_line, body_text in heredocs:
        parsed_heredocs.append((_parse_shell_segments(hdr_line), body_text))

    for seg in segments:
        for _op, target in seg.redirects:
            add_target(target, False)

        norm_argv = _normalize_argv(seg.argv)
        if not norm_argv:
            continue
        cmd_name = Path(norm_argv[0]).name

        if cmd_name == "tee":
            after_dd = False
            for tok in norm_argv[1:]:
                if not after_dd and tok == "--":
                    after_dd = True
                    continue
                if not after_dd and tok.startswith("-"):
                    continue
                add_target(tok, False)
            continue

        if cmd_name == "sed":
            is_inplace = False
            files: list[str] = []
            j = 1
            n = len(norm_argv)
            after_dd = False
            while j < n:
                tok = norm_argv[j]
                if not after_dd and tok == "--":
                    after_dd = True
                    j += 1
                    continue
                if not after_dd:
                    if tok in ("-e", "--expression", "-f", "--file"):
                        j += 2
                        continue
                    if tok == "--in-place" or tok.startswith("--in-place="):
                        is_inplace = True
                        j += 1
                        continue
                    if tok.startswith("-") and not tok.startswith("--") and len(tok) >= 2:
                        for ch in tok[1:]:
                            if ch in ("e", "f"):
                                break
                            if ch == "i":
                                is_inplace = True
                                break
                        j += 1
                        continue
                    if tok.startswith("-"):
                        j += 1
                        continue
                if tok:
                    files.append(tok)
                j += 1
            if is_inplace:
                for f in files:
                    add_target(f, False)
            continue

        if cmd_name == "cp":
            target_dir: str | None = None
            pos: list[str] = []
            j = 1
            n = len(norm_argv)
            after_dd = False
            while j < n:
                tok = norm_argv[j]
                if not after_dd and tok == "--":
                    after_dd = True
                    j += 1
                    continue
                if not after_dd:
                    if tok in ("-t", "--target-directory") and j + 1 < n:
                        target_dir = norm_argv[j + 1]
                        j += 2
                        continue
                    if tok.startswith("--target-directory="):
                        target_dir = tok.split("=", 1)[1]
                        j += 1
                        continue
                    if tok in _CP_VALUE_OPTS and j + 1 < n:
                        j += 2
                        continue
                    if tok.startswith("-"):
                        j += 1
                        continue
                pos.append(tok)
                j += 1
            if target_dir is not None:
                add_target(target_dir, False)
                for src in pos:
                    base = Path(src.rstrip("/")).name
                    if base:
                        add_target(f"{target_dir.rstrip('/')}/{base}", False)
            elif len(pos) >= 2:
                dst = pos[-1]
                add_target(dst, False)
                if dst.endswith("/") or _is_dir_safe(dst, repo_root):
                    for src in pos[:-1]:
                        base = Path(src.rstrip("/")).name
                        if base:
                            add_target(f"{dst.rstrip('/')}/{base}", False)
            continue

        if cmd_name == "mv":
            target_dir = None
            pos = []
            j = 1
            n = len(norm_argv)
            after_dd = False
            while j < n:
                tok = norm_argv[j]
                if not after_dd and tok == "--":
                    after_dd = True
                    j += 1
                    continue
                if not after_dd:
                    if tok in ("-t", "--target-directory") and j + 1 < n:
                        target_dir = norm_argv[j + 1]
                        j += 2
                        continue
                    if tok.startswith("--target-directory="):
                        target_dir = tok.split("=", 1)[1]
                        j += 1
                        continue
                    if tok in _MV_VALUE_OPTS and j + 1 < n:
                        j += 2
                        continue
                    if tok.startswith("-"):
                        j += 1
                        continue
                pos.append(tok)
                j += 1
            if target_dir is not None:
                add_target(target_dir, True)
                for src in pos:
                    add_target(src, True)
                    base = Path(src.rstrip("/")).name
                    if base:
                        add_target(f"{target_dir.rstrip('/')}/{base}", True)
            elif len(pos) >= 2:
                dst = pos[-1]
                for item in pos:
                    add_target(item, True)
                if dst.endswith("/") or _is_dir_safe(dst, repo_root):
                    for src in pos[:-1]:
                        base = Path(src.rstrip("/")).name
                        if base:
                            add_target(f"{dst.rstrip('/')}/{base}", True)
            continue

        if cmd_name == "rm":
            after_dd = False
            for tok in norm_argv[1:]:
                if not after_dd and tok == "--":
                    after_dd = True
                    continue
                if not after_dd and tok.startswith("-"):
                    continue
                add_target(tok, True)
            continue

        if cmd_name == "install":
            dir_mode = False
            target_dir = None
            pos = []
            j = 1
            n = len(norm_argv)
            after_dd = False
            while j < n:
                tok = norm_argv[j]
                if not after_dd and tok == "--":
                    after_dd = True
                    j += 1
                    continue
                if not after_dd:
                    if tok in ("-d", "--directory"):
                        dir_mode = True
                        j += 1
                        continue
                    if tok in ("-t", "--target-directory") and j + 1 < n:
                        target_dir = norm_argv[j + 1]
                        j += 2
                        continue
                    if tok.startswith("--target-directory="):
                        target_dir = tok.split("=", 1)[1]
                        j += 1
                        continue
                    if tok in _INSTALL_VALUE_OPTS and j + 1 < n:
                        j += 2
                        continue
                    if tok.startswith("-"):
                        if (
                            not tok.startswith("--")
                            and "d" in tok[1:]
                            and not any(c in tok[1:] for c in ("m", "o", "g", "S", "t", "Z"))
                        ):
                            dir_mode = True
                        j += 1
                        continue
                pos.append(tok)
                j += 1
            if dir_mode:
                for p in pos:
                    add_target(p, False)
            elif target_dir is not None:
                add_target(target_dir, False)
                for src in pos:
                    base = Path(src.rstrip("/")).name
                    if base:
                        add_target(f"{target_dir.rstrip('/')}/{base}", False)
            elif len(pos) >= 2:
                dst = pos[-1]
                add_target(dst, False)
                if dst.endswith("/") or _is_dir_safe(dst, repo_root):
                    for src in pos[:-1]:
                        base = Path(src.rstrip("/")).name
                        if base:
                            add_target(f"{dst.rstrip('/')}/{base}", False)
            continue

        git_sub = _git_subcommand(norm_argv)
        if git_sub is not None and git_sub[0] == "apply":
            sub_args = git_sub[1]
            if any(t in ("--check", "--stat", "--numstat", "--summary", "--dry-run") for t in sub_args):
                continue
            strip_level: int | None = 1
            patch_files: list[str] = list(seg.input_redirects)
            j = 0
            n = len(sub_args)
            after_dd = False
            while j < n:
                tok = sub_args[j]
                if not after_dd and tok == "--":
                    after_dd = True
                    j += 1
                    continue
                if not after_dd:
                    if tok == "-p" and j + 1 < n and sub_args[j + 1].isdigit():
                        strip_level = int(sub_args[j + 1])
                        j += 2
                        continue
                    if tok.startswith("-p") and tok[2:].isdigit():
                        strip_level = int(tok[2:])
                        j += 1
                        continue
                    if tok in _GIT_APPLY_VALUE_OPTS and j + 1 < n:
                        j += 2
                        continue
                    if tok.startswith("-"):
                        j += 1
                        continue
                patch_files.append(tok)
                j += 1
            found_targets: list[str] = []
            for pf in patch_files:
                ptxt = _read_existing(pf, repo_root)
                if ptxt is not None:
                    found_targets.extend(_extract_patch_targets(ptxt, strip_level))
            for hdr_segs, body_text in parsed_heredocs:
                if any(
                    (gs := _git_subcommand(_normalize_argv(hs.argv))) is not None and gs[0] == "apply"
                    for hs in hdr_segs
                ):
                    found_targets.extend(_extract_patch_targets(body_text, strip_level))
            if found_targets:
                for t in found_targets:
                    add_target(t, False)
            else:
                has_opaque_patch = True
            continue

        if cmd_name == "patch":
            args = norm_argv[1:]
            if any(t in ("--dry-run", "--check") for t in args):
                continue
            strip_level = None
            patch_files = list(seg.input_redirects)
            explicit_targets: list[str] = []
            pos = []
            j = 0
            n = len(args)
            after_dd = False
            while j < n:
                tok = args[j]
                if not after_dd and tok == "--":
                    after_dd = True
                    j += 1
                    continue
                if not after_dd:
                    if tok in ("-p", "--strip") and j + 1 < n and args[j + 1].isdigit():
                        strip_level = int(args[j + 1])
                        j += 2
                        continue
                    if tok.startswith("-p") and tok[2:].isdigit():
                        strip_level = int(tok[2:])
                        j += 1
                        continue
                    if tok.startswith("--strip=") and tok.split("=", 1)[1].isdigit():
                        strip_level = int(tok.split("=", 1)[1])
                        j += 1
                        continue
                    if tok in ("-i", "--input") and j + 1 < n:
                        patch_files.append(args[j + 1])
                        j += 2
                        continue
                    if tok.startswith("--input="):
                        patch_files.append(tok.split("=", 1)[1])
                        j += 1
                        continue
                    if tok in ("-o", "--output") and j + 1 < n:
                        explicit_targets.append(args[j + 1])
                        j += 2
                        continue
                    if tok.startswith("--output="):
                        explicit_targets.append(tok.split("=", 1)[1])
                        j += 1
                        continue
                    if tok in _PATCH_VALUE_OPTS and j + 1 < n:
                        j += 2
                        continue
                    if tok.startswith("-"):
                        j += 1
                        continue
                pos.append(tok)
                j += 1
            if pos:
                explicit_targets.append(pos[0])
            if len(pos) >= 2:
                patch_files.append(pos[1])
            found_targets = list(explicit_targets)
            for pf in patch_files:
                ptxt = _read_existing(pf, repo_root)
                if ptxt is not None:
                    found_targets.extend(_extract_patch_targets(ptxt, strip_level))
            for hdr_segs, body_text in parsed_heredocs:
                if any(
                    (na := _normalize_argv(hs.argv)) and Path(na[0]).name == "patch"
                    for hs in hdr_segs
                ):
                    found_targets.extend(_extract_patch_targets(body_text, strip_level))
            if found_targets:
                for t in found_targets:
                    add_target(t, False)
            else:
                has_opaque_patch = True
            continue

        family = _interpreter_family(cmd_name)
        if family in ("perl", "ruby"):
            is_inplace, code_snippets, file_args = _parse_perl_ruby_args(norm_argv)
            if is_inplace:
                for f in file_args:
                    add_target(f, False)
            for snippet in code_snippets:
                scan_inline_code(family, snippet, file_args)
            continue

        if family == "python":
            code_snippets, extra_args = _parse_python_args(norm_argv)
            for snippet in code_snippets:
                scan_inline_code("python", snippet, extra_args)
            continue

        if family == "node":
            code_snippets, extra_args = _parse_node_args(norm_argv)
            for snippet in code_snippets:
                scan_inline_code("node", snippet, extra_args)
            continue

    # Scan interpreter heredocs (including piped forms like `cat << 'EOF' | python3`)
    for hdr_segs, body_text in parsed_heredocs:
        for hs in hdr_segs:
            na = _normalize_argv(hs.argv)
            if not na:
                continue
            fam = _interpreter_family(Path(na[0]).name)
            if fam is not None:
                extra = [t for t in na[1:] if not t.startswith("-") and t != "-"]
                scan_inline_code(fam, body_text, extra)

    return sorted(merged.items()), has_opaque_patch


def _run_gate_script(
    repo_root: Path, script_rel: str, extra_args: list[str] | None = None, timeout: int = 10
) -> tuple[int, str]:
    script = (
        repo_root / ".sdlc" / script_rel if script_rel.startswith("scripts/") else repo_root / script_rel
    )
    if not script.is_file():
        script = repo_root / script_rel
    if not script.is_file():
        return 0, ""
    cmd = [sys.executable, str(script), *(extra_args or [])]
    try:
        done = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=repo_root,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return 0, ""
    return done.returncode, (done.stdout + "\n" + done.stderr).strip()


def _deny(reason: str) -> dict[str, str]:
    return {"decision": "deny", "reason": reason}


def check_bash(command: str, repo_root: Path, cfg: dict[str, Any]) -> dict[str, str]:
    segments, heredocs = _expand_shell_command(command)
    if any(seg.opaque for seg in segments):
        return _deny(
            "SDLC Policy Violation: shell command nests `sh -c` / `eval` / command substitutions "
            f"deeper than {_MAX_SHELL_NESTING} levels and cannot be verified statically. "
            "Flatten the command or write it to a script file first."
        )

    has_git_commit = False
    has_git_push = False
    has_pr_create = False
    commit_on_protected = False
    push_on_protected = False
    switched_to_protected = False
    branch_checked: str | None = None
    branch_loaded = False

    def current_branch() -> str | None:
        nonlocal branch_checked, branch_loaded
        if not branch_loaded:
            branch_checked = _current_branch(repo_root)
            branch_loaded = True
        return branch_checked

    for seg in segments:
        norm_argv = _normalize_argv(seg.argv)
        if not norm_argv:
            continue

        git_sub = _git_subcommand(norm_argv)
        if git_sub is not None:
            subcmd, sub_args = git_sub
            if subcmd == "add" and _git_add_is_broad(sub_args):
                return _deny(
                    "SDLC Policy Violation: 'git add -A' / '.' / '-u' / '--all' is forbidden. "
                    "Stage only explicit file paths (for example: git add -- path/to/file)."
                )
            if subcmd in ("checkout", "switch"):
                switched_to_protected = _update_switched_branch(
                    subcmd, sub_args, switched_to_protected
                )
            elif subcmd == "commit":
                if _git_args_have_flag(
                    sub_args,
                    long_flags=("--all",),
                    short_chars="a",
                    value_opts=_GIT_COMMIT_VALUE_OPTS,
                    short_value_stop="mFCct",
                ):
                    return _deny(
                        "SDLC Policy Violation: 'git commit -a' / '-am' / '--all' is forbidden. "
                        "Stage explicit files first and commit without -a."
                    )
                if _git_args_have_flag(
                    sub_args,
                    long_flags=("--no-verify",),
                    short_chars="n",
                    value_opts=_GIT_COMMIT_VALUE_OPTS,
                    short_value_stop="mFCct",
                ):
                    return _deny(
                        "SDLC Policy Violation: 'git commit --no-verify' / '-n' is forbidden. "
                        "Do not bypass pre-commit SDLC and verification hooks."
                    )
                if cfg.get("forbid_coauthored_by") and _COAUTHOR.search(command):
                    return _deny(
                        "SDLC Policy Violation: Co-Authored-By trailers are disabled in sdlc-guard.json."
                    )
                has_git_commit = True
                if switched_to_protected or current_branch() in ("main", "master"):
                    commit_on_protected = True
            elif subcmd == "push":
                if _git_args_have_flag(
                    sub_args,
                    long_flags=("--no-verify",),
                    value_opts=_GIT_PUSH_VALUE_OPTS,
                ):
                    return _deny(
                        "SDLC Policy Violation: 'git push --no-verify' is forbidden. "
                        "Do not bypass pre-push evaluation hooks."
                    )
                has_git_push = True
                if (
                    switched_to_protected
                    or current_branch() in ("main", "master")
                    or _git_push_targets_protected(sub_args)
                ):
                    push_on_protected = True

        if (bad_merge_flag := _gh_pr_merge_rewrite_flag(norm_argv)) is not None:
            return _deny(
                f"SDLC Policy Violation: 'gh pr merge {bad_merge_flag}' rewrites branch commits "
                "and orphans plan `shipped:` SHAs on main. Use 'gh pr merge --merge' instead."
            )

        if (
            len(norm_argv) >= 3
            and Path(norm_argv[0]).name == "gh"
            and norm_argv[1] == "pr"
            and norm_argv[2] == "create"
        ):
            has_pr_create = True

    receipt_rel = str(cfg.get("live_receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    receipt_name = Path(receipt_rel).name
    if (
        cfg.get("enable_live_receipt_gate")
        and receipt_name in command
        and not _SAFE_RECEIPT_READ_CMD.fullmatch(command)
    ):
        return _deny(
            f"SDLC Policy Violation: `{receipt_rel}` is minted exclusively by "
            "scripts/verify_live_receipt.py and may not be edited or forged via shell commands."
        )

    write_targets, has_opaque_patch = _shell_write_targets(segments, heredocs, repo_root)
    protected_paths = tuple(str(p) for p in (cfg.get("protected_paths") or ()))

    # 1. protected_paths (unconditional)
    for target_rel, is_dir_dest in write_targets:
        for prot in protected_paths:
            if _matches_path_rule(target_rel, prot, include_parent_dir_match=is_dir_dest):
                return _deny(
                    f"SDLC Policy Violation: shell command modifies `{target_rel}`, which matches "
                    f"sdlc-guard.json protected_paths (`{prot}`)."
                )

    # 2. live_receipt_path
    if cfg.get("enable_live_receipt_gate"):
        for target_rel, is_dir_dest in write_targets:
            if _matches_path_rule(target_rel, receipt_rel, include_parent_dir_match=is_dir_dest):
                return _deny(
                    f"SDLC Policy Violation: `{receipt_rel}` is minted exclusively by "
                    "scripts/verify_live_receipt.py and may not be edited or forged via shell commands."
                )

    # 3. Draft spec/plan shell-write block
    if cfg.get("block_self_promotion", True):
        for target_rel, is_dir_dest in write_targets:
            is_spec_target = (
                cfg.get("require_design_confirm", True)
                and target_rel != "docs/specs/README.md"
                and _matches_path_rule(
                    target_rel, "docs/specs/", include_parent_dir_match=is_dir_dest
                )
            )
            is_plan_target = (
                cfg.get("require_plan_before_code", True)
                and target_rel not in ("docs/plans/README.md", "docs/plans/00-ROADMAP.md")
                and _matches_path_rule(
                    target_rel, "docs/plans/", include_parent_dir_match=is_dir_dest
                )
            )
            if is_spec_target or is_plan_target:
                return _deny(
                    f"SDLC Policy Violation: cannot modify `{target_rel}` via shell commands "
                    "(block_self_promotion enabled). Use structured Write/Edit tools for revisions "
                    "and pause for human promotion out of `status: draft`."
                )

    # 4. code_prefixes
    code_prefixes = tuple(str(p) for p in (cfg.get("code_prefixes") or ()))
    for target_rel, is_dir_dest in write_targets:
        if any(
            _matches_path_rule(target_rel, prefix, include_parent_dir_match=is_dir_dest)
            for prefix in code_prefixes
        ):
            reason = _code_edit_block_reason(target_rel, repo_root, cfg)
            if reason is not None:
                return _deny(reason)

    # 5. Opaque patch / git-apply fallback
    if has_opaque_patch:
        if protected_paths:
            return _deny(
                "SDLC Policy Violation: opaque patch/git-apply command blocked because "
                "sdlc-guard.json defines protected_paths and patch targets cannot be verified statically."
            )
        reason = _code_edit_block_reason("<patch/git-apply>", repo_root, cfg)
        if reason is not None:
            return _deny(reason)

    if has_git_commit:
        if commit_on_protected:
            return _deny(
                "SDLC Policy Violation: direct 'git commit' on main/master is forbidden. "
                "Create a feature branch off main first (git checkout -b feat/<slug>)."
            )
        code, out = _run_gate_script(
            repo_root,
            "scripts/check_docs_chain.py",
            ["--repo", str(repo_root), "--require-plan-for-code", "--staged"],
        )
        if code == 1:
            return _deny(
                "SDLC Policy Violation: 'git commit' blocked because scripts/check_docs_chain.py "
                f"reported chain violations.\n{out[-1200:]}"
            )
        if cfg.get("enable_live_receipt_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/verify_live_receipt.py",
                ["--repo-root", str(repo_root), "--verify", "--for-pr"],
            )
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: live verification receipt check failed before commit.\n"
                    f"{out[-1200:]}"
                )

    if has_git_push:
        if push_on_protected:
            return _deny(
                "SDLC Policy Violation: direct 'git push' to main/master is forbidden. "
                "Push a feature branch and merge via Pull Request ('gh pr merge --merge')."
            )
        code, out = _run_gate_script(
            repo_root,
            "scripts/check_docs_chain.py",
            ["--repo", str(repo_root), "--require-plan-for-code"],
        )
        if code == 1:
            return _deny(
                "SDLC Policy Violation: 'git push' blocked because scripts/check_docs_chain.py "
                f"reported chain violations.\n{out[-1200:]}"
            )
        if cfg.get("enable_live_receipt_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/verify_live_receipt.py",
                ["--repo-root", str(repo_root), "--verify", "--for-pr"],
            )
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: live verification receipt check failed before push.\n"
                    f"{out[-1200:]}"
                )

    if has_pr_create:
        if cfg.get("enable_live_receipt_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/verify_live_receipt.py",
                ["--repo-root", str(repo_root), "--verify", "--for-pr"],
            )
            if code == 1:
                return _deny(
                    f"SDLC Policy Violation: live verification receipt check failed.\n{out[-1200:]}"
                )
        code, out = _run_gate_script(
            repo_root,
            "scripts/check_docs_chain.py",
            ["--repo", str(repo_root), "--require-plan-for-code"],
        )
        if code == 1:
            return _deny(
                "SDLC Policy Violation: 'gh pr create' blocked because scripts/check_docs_chain.py "
                f"reported violations.\n{out[-1200:]}"
            )
        if cfg.get("enable_feature_map_gate"):
            code, out = _run_gate_script(
                repo_root, "scripts/check_feature_map.py", ["--repo", str(repo_root)]
            )
            # Only exit code 1 blocks PR creation; exit code 3 indicates map defect for CI.
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: branch modifies feature surface without updating "
                    f"docs/FEATURE-MAP.md.\n{out[-1200:]}"
                )
        if cfg.get("enable_affected_tests_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/check_affected_tests.py",
                ["--repo", str(repo_root)],
                timeout=20,
            )
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: affected unit tests failed before PR creation.\n"
                    f"{out[-1200:]}"
                )

    return {"decision": "allow"}


def check_write(
    path_text: str,
    content: str,
    previous: str | None,
    repo_root: Path,
    cfg: dict[str, Any],
    *,
    is_partial_edit: bool = False,
    edits: list[tuple[str, str]] | None = None,
    replace_all: bool = True,
) -> dict[str, str]:
    rel = _relative(path_text, repo_root)
    if rel.startswith(_EXEMPT_PREFIXES):
        return {"decision": "allow"}

    receipt_rel = str(cfg.get("live_receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    if cfg.get("enable_live_receipt_gate") and (
        _matches_path_rule(rel, receipt_rel) or path_text.replace("\\", "/").endswith(receipt_rel)
    ):
        return _deny(
            f"SDLC Policy Violation: `{receipt_rel}` may not be written or edited directly."
        )

    for protected in cfg.get("protected_paths") or ():
        if _matches_path_rule(rel, str(protected)):
            return _deny(
                f"SDLC Policy Violation: `{rel}` is listed in sdlc-guard.json protected_paths."
            )

    screenshot_dir = str(cfg.get("screenshot_dir") or ".playwright-mcp/")
    if Path(path_text).suffix.lower() in _IMAGE_SUFFIXES and not _matches_path_rule(
        rel, screenshot_dir
    ):
        return _deny(
            f"SDLC Policy Violation: `{rel}` writes an image outside `{screenshot_dir}`. "
            f"Store verification screenshots inside `{screenshot_dir}`."
        )

    # Self-promotion guard on existing status: draft specs/plans
    promo_reason = _draft_promotion_block_reason(
        rel,
        path_text,
        content,
        previous,
        repo_root,
        cfg,
        is_partial_edit=is_partial_edit,
        edits=edits,
        replace_all=replace_all,
    )
    if promo_reason is not None:
        return _deny(promo_reason)

    # Hard Confirm for Design (Stage 2): new design specs must start at YAML status: draft
    if (
        cfg.get("require_design_confirm", True)
        and rel.startswith("docs/specs/")
        and rel.endswith(".md")
        and rel != "docs/specs/README.md"
        and previous is None
        and not is_partial_edit
    ):
        spec_status = _front_matter_status(content)
        if spec_status != "draft":
            got = f"status: {spec_status}" if spec_status else "missing YAML front matter"
            return _deny(
                f"SDLC Policy Violation: new design spec `{rel}` must start at YAML `status: draft` "
                f"({got}). Pause for explicit human confirmation on the design before advancing."
            )

    # Hard pause part 1 + design gate: new YAML plans require confirmed design & start at status: draft
    if (
        rel.startswith("docs/plans/")
        and rel.endswith(".md")
        and rel not in ("docs/plans/README.md", "docs/plans/00-ROADMAP.md")
    ):
        if previous is None and not is_partial_edit:
            if cfg.get("require_design_confirm", True):
                draft_specs = _draft_specs(repo_root)
                if draft_specs:
                    return _deny(
                        f"SDLC Policy Violation: cannot create plan `{rel}` while design spec "
                        f"`docs/specs/{draft_specs[0]}` sits at `status: draft`. "
                        "Obtain explicit human confirmation on the design first."
                    )
            fields = _front_matter_fields(content)
            status = fields.get("status") if fields else None
            if status != "draft":
                got = f"status: {status}" if status else "missing YAML front matter"
                return _deny(
                    f"SDLC Policy Violation: new plan `{rel}` must carry YAML front matter "
                    f"starting at `status: draft` ({got}). Pause for human review before promoting."
                )
            parent = (fields or {}).get("parent") or ""
            if cfg.get("require_design_confirm", True) and parent and parent != "none":
                parent_path = repo_root / parent
                if not parent_path.is_file():
                    return _deny(
                        f"SDLC Policy Violation: cannot create plan `{rel}` referencing missing "
                        f"design spec `{parent}`. Create and confirm the design spec first."
                    )
                parent_text = parent_path.read_text(encoding="utf-8", errors="ignore")
                if _front_matter_status(parent_text) != "approved":
                    return _deny(
                        f"SDLC Policy Violation: cannot create plan `{rel}` referencing `{parent}` "
                        "before the design spec is `status: approved`."
                    )

        if cfg.get("enable_live_receipt_gate"):
            resulting_or_content = content
            if is_partial_edit:
                disk_text = _read_existing(path_text, repo_root)
                if disk_text is not None:
                    eff_edits = edits if edits is not None else [(previous or "", content)]
                    resulting_or_content, _ = _simulate_partial_edits(
                        disk_text, eff_edits, replace_all=replace_all
                    )
            marking_shipped = _front_matter_status(resulting_or_content) == "shipped" or bool(
                _STATUS_SHIPPED_LINE.search(content)
            )
            if not marking_shipped and edits is not None:
                marking_shipped = any(bool(_STATUS_SHIPPED_LINE.search(repl)) for _, repl in edits)
            if marking_shipped:
                code, out = _run_gate_script(
                    repo_root,
                    "scripts/verify_live_receipt.py",
                    ["--repo-root", str(repo_root), "--verify", "--for-ship", "--plan", rel],
                )
                if code == 1:
                    return _deny(
                        "SDLC Policy Violation: cannot mark plan `status: shipped` without a valid "
                        f"live verification receipt.\n{out[-1200:]}"
                    )

    # Hard pause parts 2 & 3 (fail-closed on cold start + design confirm): editing code_prefixes
    code_prefixes = tuple(str(p) for p in (cfg.get("code_prefixes") or ()))
    if any(_matches_path_rule(rel, prefix) for prefix in code_prefixes):
        reason = _code_edit_block_reason(rel, repo_root, cfg)
        if reason is not None:
            return _deny(reason)

    if cfg.get("forbid_em_dash"):
        if edits is not None:
            added = sum(max(0, repl.count(EM_DASH) - tgt.count(EM_DASH)) for tgt, repl in edits)
        else:
            added = content.count(EM_DASH) - (previous.count(EM_DASH) if previous else 0)
        if added > 0:
            return _deny(
                f"SDLC Policy Violation: edit introduces {added} em dash(es) in `{rel}` "
                "(forbid_em_dash enabled in sdlc-guard.json)."
            )

    return {"decision": "allow"}


def evaluate_pre_tool_use(
    payload: dict[str, Any], *, repo_root: Path | None = None
) -> dict[str, str]:
    root = (repo_root or _default_repo_root()).resolve()
    cfg = load_config(root)

    if isinstance(payload.get("toolCall"), dict):
        tc = payload["toolCall"]
        name = str(tc.get("name") or "")
        args = tc.get("args") or {}
        if name == "run_command":
            return check_bash(str(args.get("CommandLine") or ""), root, cfg)
        if name == "write_file":
            path_text = str(args.get("Path") or "")
            if not path_text:
                return {"decision": "allow"}
            prev = _read_existing(path_text, root)
            content = str(args.get("Content") or "")
            if args.get("Append") and prev is not None:
                content = prev + content
            return check_write(path_text, content, prev, root, cfg, is_partial_edit=False)
        if name == "edit_file":
            path_text = str(args.get("Path") or "")
            if not path_text:
                return {"decision": "allow"}
            raw_edits = args.get("Edits")
            if isinstance(raw_edits, list) and raw_edits:
                pairs = [
                    (str(chunk.get("Target") or ""), str(chunk.get("Replacement") or ""))
                    for chunk in raw_edits
                    if isinstance(chunk, dict)
                ]
                if not pairs:
                    return {"decision": "allow"}
                return check_write(
                    path_text,
                    "\n".join(repl for _, repl in pairs),
                    "",
                    root,
                    cfg,
                    is_partial_edit=True,
                    edits=pairs,
                    replace_all=True,
                )
            tgt = str(args.get("Target") or "")
            repl = str(args.get("Replacement") or "")
            return check_write(
                path_text,
                repl,
                tgt,
                root,
                cfg,
                is_partial_edit=True,
                edits=[(tgt, repl)],
                replace_all=True,
            )
        if name == "write_to_file":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            return check_write(
                path_text,
                str(args.get("CodeContent") or ""),
                _read_existing(path_text, root),
                root,
                cfg,
                is_partial_edit=False,
            )
        if name == "replace_file_content":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            tgt = str(args.get("TargetContent") or "")
            repl = str(args.get("ReplacementContent") or "")
            return check_write(
                path_text,
                repl,
                tgt,
                root,
                cfg,
                is_partial_edit=True,
                edits=[(tgt, repl)],
                replace_all=True,
            )
        if name == "multi_replace_file_content":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            pairs = [
                (str(chunk.get("TargetContent") or ""), str(chunk.get("ReplacementContent") or ""))
                for chunk in (args.get("ReplacementChunks") or [])
                if isinstance(chunk, dict)
            ]
            if not pairs:
                return {"decision": "allow"}
            return check_write(
                path_text,
                "\n".join(repl for _, repl in pairs),
                "",
                root,
                cfg,
                is_partial_edit=True,
                edits=pairs,
                replace_all=True,
            )
        if name == "notebook_edit":
            path_text = str(args.get("NotebookPath") or "")
            if path_text:
                return check_write(
                    path_text,
                    str(args.get("Content") or ""),
                    _read_existing(path_text, root),
                    root,
                    cfg,
                    is_partial_edit=False,
                )
        return {"decision": "allow"}

    # Claude Code schema: tool_name + tool_input
    tool = str(payload.get("tool_name") or "")
    args = payload.get("tool_input") or {}
    if tool == "Bash":
        return check_bash(str(args.get("command") or ""), root, cfg)
    if tool == "Write":
        path_text = str(args.get("file_path") or "")
        if not path_text:
            return {"decision": "allow"}
        return check_write(
            path_text,
            str(args.get("content") or ""),
            _read_existing(path_text, root),
            root,
            cfg,
            is_partial_edit=False,
        )
    if tool == "NotebookEdit":
        path_text = str(args.get("notebook_path") or args.get("file_path") or "")
        if not path_text:
            return {"decision": "allow"}
        return check_write(
            path_text,
            str(args.get("new_source") or ""),
            "",
            root,
            cfg,
            is_partial_edit=True,
        )
    if tool == "Edit":
        path_text = str(args.get("file_path") or "")
        if not path_text:
            return {"decision": "allow"}
        tgt = str(args.get("old_string") or "")
        repl = str(args.get("new_string") or "")
        return check_write(
            path_text,
            repl,
            tgt,
            root,
            cfg,
            is_partial_edit=True,
            edits=[(tgt, repl)],
            replace_all=bool(args.get("replace_all", False)),
        )
    return {"decision": "allow"}


def evaluate_stop(payload: dict[str, Any]) -> dict[str, str]:
    _ = payload
    return {"decision": "allow"}


def evaluate_payload(
    payload: dict[str, Any], *, repo_root: Path | None = None
) -> dict[str, str]:
    if "toolCall" in payload or "tool_name" in payload:
        return evaluate_pre_tool_use(payload, repo_root=repo_root)
    if "terminationReason" in payload:
        return evaluate_stop(payload)
    return {"decision": "allow"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dual-harness PreToolUse SDLC Safety Guard")
    parser.add_argument("--repo-root", default=None, help="Override repository root (for tests)")
    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root).resolve() if args.repo_root else _default_repo_root()

    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return 0
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return 0
    except Exception:
        return 0

    is_jetski = "toolCall" in payload or "terminationReason" in payload
    try:
        res = evaluate_payload(payload, repo_root=repo_root)
    except Exception as exc:
        if is_jetski:
            print(json.dumps({"decision": "allow", "reason": f"Hook fallback: {exc}"}))
        return 0

    if is_jetski:
        print(json.dumps(res))
        return 0

    if res.get("decision") == "deny":
        print(res.get("reason", "Blocked by SDLC policy guard."), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
