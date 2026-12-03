#!/usr/bin/env python3
"""Dual-harness PreToolUse & Stop SDLC Safety Guard.

Enforces deterministic, non-negotiable SDLC rules for both:
- Anthropic Claude Code (`tool_name` / `tool_input` on stdin; exit 2 + stderr to deny)
- Google Antigravity / Jetski (`toolCall` on stdin; JSON `{"decision": "deny", "reason": ...}`)

Hard confirmation gates:
- Design (Stage 2): new specs in `docs/specs/` require YAML front matter starting at
  `status: draft`. While any spec sits at `status: draft`, plan creation and code edits
  are denied until human confirmation promotes the spec to `status: approved`.
- Plan (Stage 3): new plans in `docs/plans/` require YAML front matter starting at
  `status: draft`. Editing `code_prefixes` (including cold start with zero YAML plans,
  or via shell redirection/in-place writes) requires zero `draft` plans and at least one
  active (`approved` or `in-progress`) YAML plan.
- Git & PR hygiene: blocks `git add -A`/`.`, `git commit -a`/`-am`, `git commit --no-verify`/`-n`,
  `git push --no-verify`, direct commits/pushes to `main`/`master`, and `gh pr merge --squash`/`--rebase`.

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

# Command-line argument skip stops at newlines and shell separators so prose in
# commit messages or heredocs never trips command-flag rules.
_ARGS = r"(?:[^|;&\n]*\s)?"
_FLAG_END = r"[\s;&|)\"']"

_CMD_POS = r"(?:\A|[\n;&|(`])\s*"
_GIT_ADD_ALL = re.compile(
    rf"{_CMD_POS}git\s+(?:-[Cc]\s+\S+\s+)*add\s+{_ARGS}(-A|-u|--all|--update|\.)(?={_FLAG_END}|$)"
)
_GIT_COMMIT_ALL = re.compile(
    rf"{_CMD_POS}git\s+(?:-[Cc]\s+\S+\s+)*commit\s+{_ARGS}"
    rf"(?:--all(?={_FLAG_END}|$)|(?<!-)-[A-Za-z]*a[A-Za-z]*(?=[=]|{_FLAG_END}|$))"
)
_COAUTHOR = re.compile(r"co-authored-by\s*:", re.IGNORECASE)
_PR_CREATE = re.compile(r"(?:\A|[\n;&|(`])\s*gh\s+pr\s+create\b")
_PR_MERGE_REWRITE = re.compile(
    rf"(?:\A|[\n;&|(`])\s*gh\s+pr\s+merge\b[^|;&\n]*?\s"
    rf"(--squash|--rebase|(?<!-)-[A-Za-z]*[sr][A-Za-z]*)(?={_FLAG_END}|$)"
)
_GIT_COMMIT_CMD = re.compile(r"(?:\A|[\n;&|(`])\s*git\s+(?:-[Cc]\s+\S+\s+)*commit\b")
_GIT_PUSH_CMD = re.compile(r"(?:\A|[\n;&|(`])\s*git\s+(?:-[Cc]\s+\S+\s+)*push\b")
_GIT_PUSH_MAIN_REFSPEC = re.compile(
    r"(?:\A|[\n;&|(`])\s*git\s+(?:-[Cc]\s+\S+\s+)*push\b[^\n|;&]*\s(?:[^\s:]+:)?main(?:\s|[;&|)]|$)"
)
_STATUS_SHIPPED_LINE = re.compile(r"^\s*status\s*:\s*shipped\s*(?:#.*)?$", re.MULTILINE)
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
_REDIRECT_WRITE = re.compile(r"(?<![0-9&<>])>>?\s*(?:['\"]([^'\"]+)['\"]|([^\s;&|)`\"']+))")
_TEE_CMD = re.compile(r"(?:\A|\s)tee(?:\s|$)")
_SED_INPLACE = re.compile(r"\bsed\b[^\n;&|]*\s-i\S*(?:\s|$)")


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


def _relative(path_text: str, repo_root: Path) -> str:
    try:
        return Path(path_text).resolve().relative_to(repo_root.resolve()).as_posix()
    except (ValueError, OSError):
        return path_text.replace("\\", "/").lstrip("./")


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
            token = token.replace("\\", "/")
            while token.startswith("./"):
                token = token[2:]
            if not token or token.startswith("["):
                continue
            patterns.append(token)
    return patterns


def _path_matches_boundary(rel: str, patterns: list[str]) -> bool:
    norm_rel = rel.replace("\\", "/")
    while norm_rel.startswith("./"):
        norm_rel = norm_rel[2:]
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


def _git_subcommand_has_flag(
    command: str,
    subcommand: str,
    *,
    long_flags: tuple[str, ...],
    short_chars: str = "",
) -> bool:
    """Inspect real CLI flags on a git subcommand without tripping on -m commit prose."""
    value_opts = {"-m", "--message", "-F", "--file", "-C", "-c", "--author", "--date", "-t"}
    for segment in _SHELL_SPLIT.split(command):
        seg = segment.strip()
        if not seg or seg.startswith("#"):
            continue
        try:
            tokens = shlex.split(seg)
        except ValueError:
            tokens = seg.split()
        if not tokens or tokens[0] != "git":
            continue
        i = 1
        while i < len(tokens) and tokens[i].startswith("-"):
            if tokens[i] in ("-C", "-c") and i + 1 < len(tokens):
                i += 2
            else:
                i += 1
        if i >= len(tokens) or tokens[i] != subcommand:
            continue
        j = i + 1
        while j < len(tokens):
            tok = tokens[j]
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
            if (
                short_chars
                and tok.startswith("-")
                and not tok.startswith("--")
                and len(tok) >= 2
            ):
                # For bundled short flags like `-nm` or `-an`, stop scanning after `m`/`F`
                for ch in tok[1:]:
                    if ch in short_chars:
                        return True
                    if ch in ("m", "F", "C", "t"):
                        break
            j += 1
    return False


def _shell_write_code_targets(
    command: str, repo_root: Path, code_prefixes: tuple[str, ...]
) -> list[str]:
    targets: list[str] = []

    def maybe_add(raw_target: str) -> None:
        cleaned = raw_target.strip().strip("'\"")
        if not cleaned or cleaned.startswith("/dev/"):
            return
        rel = _relative(cleaned, repo_root)
        if any(rel == prefix or rel.startswith(prefix) for prefix in code_prefixes):
            targets.append(rel)

    for match in _REDIRECT_WRITE.finditer(command):
        maybe_add(match.group(1) or match.group(2) or "")

    for segment in _SHELL_SPLIT.split(command):
        seg = segment.strip()
        if not seg:
            continue
        if _TEE_CMD.search(seg):
            try:
                tokens = shlex.split(seg)
            except ValueError:
                tokens = seg.split()
            if tokens and tokens[0] == "tee":
                for tok in tokens[1:]:
                    if not tok.startswith("-"):
                        maybe_add(tok)
        if _SED_INPLACE.search(seg):
            try:
                tokens = shlex.split(seg)
            except ValueError:
                tokens = seg.split()
            for tok in tokens[1:]:
                if not tok.startswith("-"):
                    maybe_add(tok)

    return sorted(set(targets))


def _run_gate_script(
    repo_root: Path, script_rel: str, extra_args: list[str] | None = None, timeout: int = 10
) -> tuple[int, str]:
    script = repo_root / ".sdlc" / script_rel if script_rel.startswith("scripts/") else repo_root / script_rel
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
    if _GIT_ADD_ALL.search(command):
        return _deny(
            "SDLC Policy Violation: 'git add -A' / '.' / '-u' / '--all' is forbidden. "
            "Stage only explicit file paths (for example: git add -- path/to/file)."
        )
    if _GIT_COMMIT_ALL.search(command):
        return _deny(
            "SDLC Policy Violation: 'git commit -a' / '-am' / '--all' is forbidden. "
            "Stage explicit files first and commit without -a."
        )
    if _git_subcommand_has_flag(
        command, "commit", long_flags=("--no-verify",), short_chars="n"
    ):
        return _deny(
            "SDLC Policy Violation: 'git commit --no-verify' / '-n' is forbidden. "
            "Do not bypass pre-commit SDLC and verification hooks."
        )
    if _git_subcommand_has_flag(command, "push", long_flags=("--no-verify",)):
        return _deny(
            "SDLC Policy Violation: 'git push --no-verify' is forbidden. "
            "Do not bypass pre-push evaluation hooks."
        )
    if cfg.get("forbid_coauthored_by") and _COAUTHOR.search(command):
        return _deny(
            "SDLC Policy Violation: Co-Authored-By trailers are disabled in sdlc-guard.json."
        )
    if (match := _PR_MERGE_REWRITE.search(command)) is not None:
        return _deny(
            f"SDLC Policy Violation: 'gh pr merge {match.group(1)}' rewrites branch commits "
            "and orphans plan `shipped:` SHAs on main. Use 'gh pr merge --merge' instead."
        )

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

    # Block shell writes (`>`, `>>`, `tee`, `sed -i`) into code_prefixes without active plan/confirmed design
    code_prefixes = tuple(str(p) for p in (cfg.get("code_prefixes") or ()))
    for target_rel in _shell_write_code_targets(command, repo_root, code_prefixes):
        reason = _code_edit_block_reason(target_rel, repo_root, cfg)
        if reason is not None:
            return _deny(reason)

    if _GIT_COMMIT_CMD.search(command):
        if _current_branch(repo_root) in ("main", "master"):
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

    if _GIT_PUSH_CMD.search(command):
        if _current_branch(repo_root) in ("main", "master") or _GIT_PUSH_MAIN_REFSPEC.search(command):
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

    if _PR_CREATE.search(command):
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
) -> dict[str, str]:
    rel = _relative(path_text, repo_root)
    if rel.startswith(_EXEMPT_PREFIXES):
        return {"decision": "allow"}

    receipt_rel = str(cfg.get("live_receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    if cfg.get("enable_live_receipt_gate") and (
        rel == receipt_rel or path_text.replace("\\", "/").endswith(receipt_rel)
    ):
        return _deny(
            f"SDLC Policy Violation: `{receipt_rel}` may not be written or edited directly."
        )

    for protected in cfg.get("protected_paths") or ():
        if rel == protected or rel.startswith(protected):
            return _deny(
                f"SDLC Policy Violation: `{rel}` is listed in sdlc-guard.json protected_paths."
            )

    screenshot_dir = str(cfg.get("screenshot_dir") or ".playwright-mcp/")
    if Path(path_text).suffix.lower() in _IMAGE_SUFFIXES and screenshot_dir not in rel:
        return _deny(
            f"SDLC Policy Violation: `{rel}` writes an image outside `{screenshot_dir}`. "
            f"Store verification screenshots inside `{screenshot_dir}`."
        )

    # Hard Confirm for Design (Stage 2): new design specs must start at YAML status: draft
    if (
        cfg.get("require_design_confirm", True)
        and rel.startswith("docs/specs/")
        and rel.endswith(".md")
        and rel != "docs/specs/README.md"
        and previous is None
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
        if previous is None:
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
        if cfg.get("enable_live_receipt_gate") and (
            _front_matter_status(content) == "shipped" or _STATUS_SHIPPED_LINE.search(content)
        ):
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
    if any(rel == prefix or rel.startswith(prefix) for prefix in code_prefixes):
        reason = _code_edit_block_reason(rel, repo_root, cfg)
        if reason is not None:
            return _deny(reason)

    if cfg.get("forbid_em_dash"):
        added = content.count(EM_DASH) - (previous.count(EM_DASH) if previous else 0)
        if added > 0:
            return _deny(
                f"SDLC Policy Violation: edit introduces {added} em dash(es) in `{rel}` "
                "(forbid_em_dash enabled in sdlc-guard.json)."
            )

    return {"decision": "allow"}


def _read_existing(path_text: str) -> str | None:
    p = Path(path_text)
    try:
        return p.read_text(encoding="utf-8") if p.is_file() else None
    except (OSError, UnicodeDecodeError):
        return None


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
            prev = _read_existing(path_text)
            content = str(args.get("Content") or "")
            if args.get("Append") and prev is not None:
                content = prev + content
            return check_write(path_text, content, prev, root, cfg)
        if name == "edit_file":
            path_text = str(args.get("Path") or "")
            if not path_text:
                return {"decision": "allow"}
            return check_write(
                path_text,
                str(args.get("Replacement") or ""),
                str(args.get("Target") or ""),
                root,
                cfg,
            )
        if name == "write_to_file":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            return check_write(
                path_text, str(args.get("CodeContent") or ""), _read_existing(path_text), root, cfg
            )
        if name == "replace_file_content":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            return check_write(
                path_text,
                str(args.get("ReplacementContent") or ""),
                str(args.get("TargetContent") or ""),
                root,
                cfg,
            )
        if name == "multi_replace_file_content":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            for chunk in args.get("ReplacementChunks") or []:
                if isinstance(chunk, dict):
                    res = check_write(
                        path_text,
                        str(chunk.get("ReplacementContent") or ""),
                        str(chunk.get("TargetContent") or ""),
                        root,
                        cfg,
                    )
                    if res["decision"] != "allow":
                        return res
            return {"decision": "allow"}
        if name == "notebook_edit":
            path_text = str(args.get("NotebookPath") or "")
            if path_text:
                return check_write(path_text, str(args.get("Content") or ""), None, root, cfg)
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
            path_text, str(args.get("content") or ""), _read_existing(path_text), root, cfg
        )
    if tool == "NotebookEdit":
        path_text = str(args.get("notebook_path") or args.get("file_path") or "")
        if not path_text:
            return {"decision": "allow"}
        return check_write(path_text, str(args.get("new_source") or ""), "", root, cfg)
    if tool == "Edit":
        path_text = str(args.get("file_path") or "")
        if not path_text:
            return {"decision": "allow"}
        return check_write(
            path_text,
            str(args.get("new_string") or ""),
            str(args.get("old_string") or ""),
            root,
            cfg,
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
