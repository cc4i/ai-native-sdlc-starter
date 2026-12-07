"""Repository provenance, polyglot stack, TOML, gitignore, case/symlink, and stats inspection."""

from __future__ import annotations

import ast
import dataclasses
import json
import os
import pathlib
import re
import shutil
import subprocess
from typing import Any, Sequence

from .constants import (
    ALWAYS_ON_TOOLS,
    BROWNFIELD_DIRS,
    BROWNFIELD_FILES,
    BROWNFIELD_MANIFESTS,
    CATALOG_AGENTS,
    CATALOG_SKILLS,
    DEFAULT_CODE_PREFIXES,
    DETECTED_STACK_ORDER,
    DISCOVERY_CODE_PREFIX_DIRS,
    DISCOVERY_CODE_PREFIX_FILES,
    FOREIGN_SDLC_SCRIPTS,
    SDLC_SCRIPT_NAMES,
    SUPPORTED_STACKS,
)
from .corpus import known_upstream

_TOML_MOD: Any = None
try:
    import tomllib as _tomllib_mod

    _TOML_MOD = _tomllib_mod
except ImportError:  # pragma: no cover - Python < 3.11
    _TOML_MOD = None

_SHA_RE = re.compile(r"[0-9a-f]{7,40}")
_LEGACY_NUMBERED_RE = re.compile(r"^([0-9]{3})-.*\.md$")
_AGENTS_IGNORE_RE = re.compile(r"^\s*/?\.agents(?:/(?:\*{1,2})?)?\s*(?:#.*)?$")
_CLAUDE_NEGATION_SLASH_RE = re.compile(r"^\s*!\.claude/(?:skills|agents)/+\s*(?:#.*)?$")
_HOME_PATH_RE = re.compile(r"/(?:Users|home)/[A-Za-z0-9_][A-Za-z0-9._-]*")
_TOML_ARRAY_TABLE_RE = re.compile(r"^\[\[.*\]\]\s*$")
_TOML_TABLE_RE = re.compile(r"^\[([^\[\]]+)\]\s*$")
_ITERABLE_WRAPPER_NAMES = frozenset({"frozenset", "set", "tuple", "list"})
_DYNAMIC = object()


@dataclasses.dataclass(frozen=True)
class GitignoreInspection:
    gitignored_agents: bool
    has_agents_rule: bool
    missing_agents_negations: tuple[str, ...]
    has_claude_trailing_slash_negation: bool
    external_ignores: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class ClaudeGuardInspection:
    present: bool = False
    protected_paths: tuple[str, ...] = ()
    forbid_em_dash: bool = False
    forbid_coauthored_by: bool = False
    enable_live_receipt_gate: bool = False
    live_receipt_path: str | None = None
    dynamic_flags: tuple[str, ...] = ()
    parse_error: str | None = None


@dataclasses.dataclass
class RepoInspection:
    target: pathlib.Path
    classification: str
    layout: str
    has_prev_manifest: bool
    manifest: dict[str, Any] | None
    project_name: str
    stack: str
    detected_stacks: list[str]
    recommended_stack: str
    tools: list[str]
    with_live_gate: bool
    with_eval_integrity: bool
    with_ci: bool
    components: list[str] | None
    gitignored_agents: bool
    case_mismatches: list[str]
    symlinked_directives: dict[str, str]
    custom_scripts: list[str]
    custom_skills: list[str]
    custom_agents: list[str]
    existing_ci_workflows: list[str]
    existing_makefile: bool
    existing_hooks_path: str
    legacy_max_number: int
    inherited_root_stamps: int
    agents_md_words: int
    home_path_hits_in_docs: int
    code_prefixes: list[str]
    docs_index_unspeced: list[dict[str, str]]
    roadmap_exempted: bool = True
    has_antigravity_hooks: bool = False
    has_claude_guard: bool = False
    claude_guard: ClaudeGuardInspection = dataclasses.field(
        default_factory=ClaudeGuardInspection
    )


def _strip_toml_comment(line: str) -> str:
    """Strip an unquoted '#' comment from a single TOML line."""
    in_quote: str | None = None
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if in_quote == '"':
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_quote = None
        elif in_quote == "'":
            if ch == "'":
                in_quote = None
        else:
            if ch in ('"', "'"):
                in_quote = ch
            elif ch == "#":
                return line[:i]
        i += 1
    return line


def _parse_toml_string_items(body: str) -> list[str]:
    """Extract string literals from a TOML array body (quotes may be single or double)."""
    items: list[str] = []
    i = 0
    n = len(body)
    while i < n:
        ch = body[i]
        if ch in ('"', "'"):
            quote = ch
            i += 1
            buf: list[str] = []
            while i < n:
                cur = body[i]
                if quote == '"' and cur == "\\" and i + 1 < n:
                    nxt = body[i + 1]
                    if nxt == "n":
                        buf.append("\n")
                    elif nxt == "t":
                        buf.append("\t")
                    else:
                        buf.append(nxt)
                    i += 2
                    continue
                if cur == quote:
                    i += 1
                    break
                buf.append(cur)
                i += 1
            items.append("".join(buf))
        else:
            i += 1
    return items


def _find_matching_bracket(text: str, start: int) -> int:
    """Return index of closing ']' matching text[start] == '[', ignoring strings."""
    in_quote: str | None = None
    depth = 0
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if in_quote == '"':
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_quote = None
        elif in_quote == "'":
            if ch == "'":
                in_quote = None
        else:
            if ch in ('"', "'"):
                in_quote = ch
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return -1


def parse_toml_fallback(text: str) -> dict[str, Any]:
    """Pure-Python 3.9 TOML subset parser supporting dotted tables and multi-line string arrays."""
    cleaned_lines = [_strip_toml_comment(ln).strip() for ln in text.splitlines()]
    root: dict[str, Any] = {}
    current: dict[str, Any] | None = root
    idx = 0
    total = len(cleaned_lines)

    while idx < total:
        line = cleaned_lines[idx]
        idx += 1
        if not line:
            continue
        if _TOML_ARRAY_TABLE_RE.match(line):
            current = None
            continue
        table_m = _TOML_TABLE_RE.match(line)
        if table_m:
            raw_parts = [p.strip().strip('"').strip("'") for p in table_m.group(1).split(".")]
            node: dict[str, Any] | None = root
            for part in raw_parts:
                if not part or node is None:
                    node = None
                    break
                child = node.setdefault(part, {})
                node = child if isinstance(child, dict) else None
            current = node
            continue
        if current is None or "=" not in line:
            continue
        key_raw, _, val_raw = line.partition("=")
        key = key_raw.strip().strip('"').strip("'")
        val = val_raw.strip()
        if not key or not val:
            continue
        if val.startswith("["):
            combined = val
            while _find_matching_bracket(combined, 0) == -1 and idx < total:
                nxt_line = cleaned_lines[idx]
                idx += 1
                if nxt_line:
                    combined += "\n" + nxt_line
            end_pos = _find_matching_bracket(combined, 0)
            inner = combined[1:end_pos] if end_pos != -1 else combined[1:]
            current[key] = _parse_toml_string_items(inner)
        elif (val.startswith('"') and val.endswith('"')) or (
            val.startswith("'") and val.endswith("'")
        ):
            parsed_items = _parse_toml_string_items(val)
            if parsed_items:
                current[key] = parsed_items[0]
        elif val in ("true", "false"):
            current[key] = val == "true"
        elif re.fullmatch(r"-?\d+", val):
            current[key] = int(val)
    return root


def parse_toml(text: str) -> dict[str, Any]:
    """Parse TOML using stdlib ``tomllib`` on 3.11+ or pure-Python 3.9 fallback."""
    if _TOML_MOD is not None:
        try:
            loaded = _TOML_MOD.loads(text)
            return loaded if isinstance(loaded, dict) else {}
        except Exception:
            return {}
    return parse_toml_fallback(text)


def _git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def git_ls_files(repo: pathlib.Path) -> set[str]:
    """Return all git-tracked repo-relative paths, or empty set if not a git repo."""
    if not (repo / ".git").exists() or shutil.which("git") is None:
        return set()
    res = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "-z"],
        capture_output=True,
        check=False,
    )
    if res.returncode != 0:
        return set()
    return {
        raw.decode("utf-8", errors="replace")
        for raw in res.stdout.split(b"\0")
        if raw
    }


def _exact_path_components(repo: pathlib.Path, rel: str) -> pathlib.Path | None:
    if not rel or rel.startswith("/") or "\\" in rel:
        return None
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return None
    cur = repo
    for part in parts:
        if not cur.is_dir() or cur.is_symlink():
            return None
        try:
            entries = os.listdir(cur)
        except OSError:
            return None
        if part not in entries:
            return None
        cur = cur / part
        if cur.is_symlink():
            return None
    return cur


def exact_regular_file(
    repo: pathlib.Path, rel: str, *, git_tracked: set[str] | None = None
) -> bool:
    """Return True iff ``rel`` is a non-symlink regular file with exact case on disk and in git."""
    target = _exact_path_components(repo, rel)
    if target is None or not target.is_file():
        return False
    tracked = git_tracked if git_tracked is not None else git_ls_files(repo)
    if tracked:
        low = rel.lower()
        for item in tracked:
            if item.lower() == low and item != rel:
                return False
    return True


def is_physical_dir(repo: pathlib.Path, rel: str) -> bool:
    """Return True iff ``rel`` is a real non-symlink directory with exact-case components."""
    target = _exact_path_components(repo, rel)
    return target is not None and target.is_dir()


def _root_entries(repo: pathlib.Path) -> set[str]:
    try:
        return set(os.listdir(repo))
    except OSError:
        return set()


def has_foreign_markers(
    repo: pathlib.Path, *, git_tracked: set[str] | None = None
) -> bool:
    """Return True when any foreign-SDLC marker is present in ``repo``."""
    tracked = git_tracked if git_tracked is not None else git_ls_files(repo)
    if is_physical_dir(repo, "_agents"):
        return True
    if is_physical_dir(repo, ".claude/hooks"):
        hooks_dir = repo / ".claude" / "hooks"
        if any(p.is_file() and not p.is_symlink() and p.suffix == ".py" for p in hooks_dir.iterdir()):
            return True
    if is_physical_dir(repo, ".claude/skills"):
        if not (repo / ".claude" / "skills" / ".agent-surfaces-copy").is_file():
            return True
    for script_name in FOREIGN_SDLC_SCRIPTS:
        if exact_regular_file(repo, f"scripts/{script_name}", git_tracked=tracked):
            return True
    if "agents.md" in _root_entries(repo):
        cand = repo / "agents.md"
        if cand.is_file() and not cand.is_symlink():
            return True
    return False


def classify_repo(
    repo: pathlib.Path, *, git_tracked: set[str] | None = None
) -> str:
    """Classify ``repo`` into one of the 5 canonical provenance classes."""
    tracked = git_tracked if git_tracked is not None else git_ls_files(repo)
    if (
        exact_regular_file(repo, ".sdlc/manifest.json", git_tracked=tracked)
        or exact_regular_file(repo, ".sdlc/guard.json", git_tracked=tracked)
        or exact_regular_file(repo, ".sdlc/scripts/agent_guard.py", git_tracked=tracked)
    ):
        return "sdlc-tidy"

    foreign = has_foreign_markers(repo, git_tracked=tracked)
    if (
        exact_regular_file(repo, "sdlc-guard.json", git_tracked=tracked)
        or exact_regular_file(repo, "scripts/agent_guard.py", git_tracked=tracked)
        or (
            exact_regular_file(repo, "REVIEW.md", git_tracked=tracked)
            and (
                exact_regular_file(repo, "scripts/check-artifacts.sh", git_tracked=tracked)
                or exact_regular_file(
                    repo, "docs/templates/intent.template.md", git_tracked=tracked
                )
            )
            and not foreign
        )
    ):
        return "sdlc-legacy"

    if foreign:
        return "foreign-sdlc"

    if (
        any(exact_regular_file(repo, m, git_tracked=tracked) for m in BROWNFIELD_MANIFESTS)
        or any(exact_regular_file(repo, f, git_tracked=tracked) for f in BROWNFIELD_FILES)
        or any(is_physical_dir(repo, d) for d in BROWNFIELD_DIRS)
    ):
        return "brownfield"

    return "greenfield"


def detect_stacks(repo: pathlib.Path) -> list[str]:
    """Detect language stacks at repo root in fixed order: python, typescript, go, rust."""
    stacks: list[str] = []
    if (
        (repo / "pyproject.toml").is_file()
        or (repo / "requirements.txt").is_file()
        or (repo / "Pipfile").is_file()
    ):
        stacks.append("python")
    if (repo / "package.json").is_file() or (repo / "tsconfig.json").is_file():
        stacks.append("typescript")
    if (repo / "go.mod").is_file():
        stacks.append("go")
    if (repo / "Cargo.toml").is_file():
        stacks.append("rust")
    return [s for s in DETECTED_STACK_ORDER if s in stacks]


def recommend_stack(
    detected_stacks: Sequence[str], explicit_stack: str = ""
) -> str:
    """Resolve stack name from explicit override or detected stack list."""
    if explicit_stack and explicit_stack in SUPPORTED_STACKS:
        return explicit_stack
    if len(detected_stacks) >= 2:
        return "polyglot"
    if len(detected_stacks) == 1:
        return detected_stacks[0]
    return "generic"


def _is_gitignored(repo: pathlib.Path, rel: str) -> bool:
    if not (repo / ".git").exists() or shutil.which("git") is None:
        return False
    res = _git(repo, "check-ignore", "-q", "--no-index", rel)
    return res.returncode == 0


def inspect_gitignore(repo: pathlib.Path) -> GitignoreInspection:
    """Inspect ``.gitignore`` and git ignore rules affecting ``.agents/`` and ``.claude/*``."""
    gi_path = repo / ".gitignore"
    has_agents_rule = False
    has_agents_star = False
    found_negations: set[str] = set()
    has_claude_slash = False

    if gi_path.is_file() and not gi_path.is_symlink():
        lines = gi_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        in_claude = any(ln.strip() == ".claude/*" for ln in lines)
        for line in lines:
            stripped = line.strip()
            if _AGENTS_IGNORE_RE.match(line):
                has_agents_rule = True
                if stripped.lstrip("/") == ".agents/*":
                    has_agents_star = True
            if stripped in ("!.agents/skills/", "!.agents/agents/", "!.agents/hooks.json"):
                found_negations.add(stripped)
            if in_claude and _CLAUDE_NEGATION_SLASH_RE.match(line):
                has_claude_slash = True

    required_negations = ("!.agents/skills/", "!.agents/agents/", "!.agents/hooks.json")
    missing_negations = (
        tuple(n for n in required_negations if n not in found_negations)
        if has_agents_rule
        else ()
    )

    external_ignores: list[str] = []
    git_ignored_agents = False
    if (repo / ".git").exists() and shutil.which("git") is not None:
        for probe in (".agents/skills/", ".agents/agents/", ".agents/hooks.json"):
            chk = _git(repo, "check-ignore", "-q", "--no-index", probe)
            if chk.returncode != 0:
                continue
            git_ignored_agents = True
            res = _git(repo, "check-ignore", "-v", "--no-index", probe)
            if res.returncode == 0:
                for out_ln in res.stdout.splitlines():
                    meta = out_ln.split("\t", 1)[0]
                    parts = meta.split(":", 2)
                    src = parts[0].strip() if parts else ""
                    pat = parts[2].strip() if len(parts) >= 3 else ""
                    if src and src != ".gitignore" and not pat.startswith("!"):
                        external_ignores.append(out_ln.strip())

    gitignored = bool(
        git_ignored_agents
        or (has_agents_rule and (not has_agents_star or bool(missing_negations)))
    )
    return GitignoreInspection(
        gitignored_agents=gitignored,
        has_agents_rule=has_agents_rule,
        missing_agents_negations=missing_negations,
        has_claude_trailing_slash_negation=has_claude_slash,
        external_ignores=tuple(external_ignores),
    )


def find_case_mismatches(
    repo: pathlib.Path, *, git_tracked: set[str] | None = None
) -> list[str]:
    """Detect differing-case filenames for canonical root directives and REVIEW.md."""
    canonical = ("AGENTS.md", "CLAUDE.md", "DSH.md", "REVIEW.md", "README.md")
    canonical_low = {c.lower(): c for c in canonical}
    mismatches: set[str] = set()
    for name in _root_entries(repo):
        expected = canonical_low.get(name.lower())
        if expected is not None and name != expected:
            mismatches.add(name)
    tracked = git_tracked if git_tracked is not None else git_ls_files(repo)
    for item in tracked:
        if "/" in item:
            continue
        expected = canonical_low.get(item.lower())
        if expected is not None and item != expected:
            mismatches.add(item)
    return sorted(mismatches)


def find_symlinked_directives(repo: pathlib.Path) -> dict[str, str]:
    """Return mapping of root directive symlink names to their readlink targets."""
    candidates = {
        "AGENTS.md",
        "CLAUDE.md",
        "DSH.md",
        "GEMINI.md",
        "CODEX.md",
        "REVIEW.md",
        "README.md",
    }
    found: dict[str, str] = {}
    for entry in sorted(_root_entries(repo)):
        if entry in candidates or entry.upper() in {c.upper() for c in candidates}:
            p = repo / entry
            if p.is_symlink():
                try:
                    found[entry] = os.readlink(p)
                except OSError:
                    continue
    return found


def _workspace_dirs_from_package_json(repo: pathlib.Path) -> list[str]:
    pkg_path = repo / "package.json"
    if not pkg_path.is_file():
        return []
    try:
        data = json.loads(pkg_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return []
    if not isinstance(data, dict):
        return []
    raw_ws = data.get("workspaces")
    if isinstance(raw_ws, list):
        return [x for x in raw_ws if isinstance(x, str)]
    if isinstance(raw_ws, dict) and isinstance(raw_ws.get("packages"), list):
        return [x for x in raw_ws["packages"] if isinstance(x, str)]
    return []


def _workspace_dirs_from_pyproject(repo: pathlib.Path) -> list[str]:
    py_path = repo / "pyproject.toml"
    if not py_path.is_file():
        return []
    try:
        data = parse_toml(py_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return []
    tool = data.get("tool")
    if not isinstance(tool, dict):
        return []
    out: list[str] = []
    for mgr in ("uv", "pdm", "rye"):
        mgr_obj = tool.get(mgr)
        if isinstance(mgr_obj, dict):
            ws = mgr_obj.get("workspace")
            if isinstance(ws, dict) and isinstance(ws.get("members"), list):
                out.extend(x for x in ws["members"] if isinstance(x, str))
    return out


def discover_code_prefixes(repo: pathlib.Path) -> list[str]:
    """Discover allowlisted non-gitignored dirs, workspace members, and exact-case root files."""
    prefixes: list[str] = []
    seen: set[str] = set()

    def _add(item: str) -> None:
        if item not in seen:
            seen.add(item)
            prefixes.append(item)

    for rel_dir in DISCOVERY_CODE_PREFIX_DIRS:
        clean = rel_dir.rstrip("/")
        if is_physical_dir(repo, clean) and not _is_gitignored(repo, clean):
            _add(rel_dir)

    repo_resolved = repo.resolve()
    for raw_ws in (
        *_workspace_dirs_from_package_json(repo),
        *_workspace_dirs_from_pyproject(repo),
    ):
        cand = raw_ws.strip()
        if not cand or cand.startswith(("!", "/")) or any(ch in cand for ch in "*?[{"):
            continue
        while cand.startswith("./"):
            cand = cand[2:]
        cand = cand.strip("/")
        if not cand or ".." in cand.split("/"):
            continue
        if not is_physical_dir(repo, cand):
            continue
        try:
            (repo / cand).resolve().relative_to(repo_resolved)
        except ValueError:
            continue
        if not _is_gitignored(repo, cand):
            _add(f"{cand}/")

    root_names = _root_entries(repo)
    for fname in DISCOVERY_CODE_PREFIX_FILES:
        if fname in root_names:
            p = repo / fname
            if p.is_file() and not p.is_symlink():
                _add(fname)

    if not prefixes:
        return list(DEFAULT_CODE_PREFIXES)
    return prefixes


def _extract_unspeced_from_script(script_path: pathlib.Path) -> list[dict[str, str]] | None:
    try:
        text = script_path.read_text(encoding="utf-8")
        tree = ast.parse(text)
    except (OSError, UnicodeDecodeError, SyntaxError):
        return None
    for node in tree.body:
        value_node: ast.AST | None = None
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == "UNSPECED" for t in node.targets):
                value_node = node.value
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id == "UNSPECED":
                value_node = node.value
        if value_node is not None:
            try:
                raw = ast.literal_eval(value_node)
            except ValueError:
                return None
            parsed: list[dict[str, str]] = []
            if isinstance(raw, (list, tuple)):
                for item in raw:
                    if (
                        isinstance(item, (list, tuple))
                        and len(item) == 2
                        and all(isinstance(x, str) and x.strip() for x in item)
                    ):
                        parsed.append({"name": item[0].strip(), "path": item[1].strip()})
                    elif (
                        isinstance(item, dict)
                        and isinstance(item.get("name"), str)
                        and isinstance(item.get("path"), str)
                        and item["name"].strip()
                        and item["path"].strip()
                    ):
                        parsed.append(
                            {"name": item["name"].strip(), "path": item["path"].strip()}
                        )
            return parsed
    return None


def extract_unspeced(repo: pathlib.Path) -> list[dict[str, str]]:
    """Extract existing ``UNSPECED`` entries from ``scripts/generate_docs_index.py`` or ``docs/INDEX.md``."""
    script_path = repo / "scripts" / "generate_docs_index.py"
    if script_path.is_file() and not script_path.is_symlink():
        from_script = _extract_unspeced_from_script(script_path)
        if from_script is not None:
            return from_script

    index_path = repo / "docs" / "INDEX.md"
    if index_path.is_file() and not index_path.is_symlink():
        try:
            lines = index_path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            return []
        in_section = False
        entries: list[dict[str, str]] = []
        for line in lines:
            stripped = line.strip()
            if stripped == "## Shipped without any artifact":
                in_section = True
                continue
            if in_section and stripped.startswith("## "):
                break
            if in_section and stripped.startswith("|"):
                cells = [c.strip() for c in stripped.strip("|").split("|")]
                if len(cells) >= 2:
                    col0, col1 = cells[0], cells[1]
                    if not col0 or col0.lower() == "initiative" or set(col0) <= {"-", ":"}:
                        continue
                    path_clean = col1.strip("`").strip()
                    if path_clean:
                        entries.append({"name": col0, "path": path_clean})
        return entries
    return []


def detect_legacy_max_number(repo: pathlib.Path) -> int:
    """Return max ``NNN`` prefix for non-YAML docs under ``docs/``, or ``-1`` if none."""
    max_num = -1
    for subdir in ("intent", "specs", "plans", "reviews", "reports"):
        folder = repo / "docs" / subdir
        if not folder.is_dir():
            continue
        for entry in folder.iterdir():
            if not entry.is_file():
                continue
            match = _LEGACY_NUMBERED_RE.match(entry.name)
            if not match:
                continue
            txt = entry.read_text(encoding="utf-8", errors="ignore").replace("\r\n", "\n")
            if txt.startswith("---\n") and txt.find("\n---\n", 4) != -1:
                continue
            num = int(match.group(1))
            if num > max_num:
                max_num = num
    return max_num


def _split_simple_front_matter(text: str) -> dict[str, str] | None:
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    if norm.startswith("\ufeff"):
        norm = norm[1:]
    lines = norm.split("\n")
    if not lines or lines[0].rstrip() != "---":
        return None
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        return None
    fields: dict[str, str] = {}
    for raw in lines[1:end]:
        if not raw.strip() or raw[0] in " \t" or raw.startswith("#"):
            continue
        key, sep, rest = raw.partition(":")
        key = key.strip()
        if sep and key:
            fields[key] = rest.strip().strip('"').strip("'")
    return fields


def count_inherited_root_stamps(repo: pathlib.Path) -> int:
    """Count clean root-commit shipped plans whose valid hex ``shipped:`` SHA is absent locally."""
    plans_dir = repo / "docs" / "plans"
    if not plans_dir.is_dir() or not (repo / ".git").exists() or shutil.which("git") is None:
        return 0
    if _git(repo, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        return 0
    if _git(repo, "rev-parse", "--verify", "HEAD").returncode != 0:
        return 0
    roots_res = _git(repo, "rev-list", "--max-parents=0", "HEAD")
    if roots_res.returncode != 0:
        return 0
    root_commits = {ln.strip() for ln in roots_res.stdout.splitlines() if ln.strip()}
    if not root_commits:
        return 0

    count = 0
    for plan in sorted(plans_dir.glob("*.md")):
        if plan.name in ("README.md", "00-ROADMAP.md") or not plan.is_file():
            continue
        fields = _split_simple_front_matter(plan.read_text(encoding="utf-8", errors="ignore"))
        if not fields:
            continue
        if fields.get("kind") != "plan" or fields.get("status") != "shipped":
            continue
        sha = (fields.get("shipped") or "").strip()
        if not _SHA_RE.fullmatch(sha):
            continue
        if _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0:
            continue
        rel = plan.relative_to(repo).as_posix()
        if _git(repo, "status", "--porcelain", "--", rel).stdout.strip():
            continue
        hist = [
            ln.strip()
            for ln in _git(repo, "log", "--follow", "--format=%H", "--", rel).stdout.splitlines()
            if ln.strip()
        ]
        if len(hist) == 1 and hist[0] in root_commits:
            count += 1
    return count


def count_agents_md_words(repo: pathlib.Path) -> int:
    """Return word count of exact-case ``AGENTS.md`` (or ``agents.md`` fallback), else 0."""
    names = _root_entries(repo)
    for fname in ("AGENTS.md", "agents.md"):
        if fname in names:
            p = repo / fname
            if p.is_file() and not p.is_symlink():
                try:
                    return len(p.read_text(encoding="utf-8", errors="ignore").split())
                except OSError:
                    return 0
    return 0


def count_home_path_hits_in_docs(repo: pathlib.Path) -> int:
    """Count lines inside text files under ``docs/`` matching workstation home paths."""
    docs_dir = repo / "docs"
    if not docs_dir.is_dir():
        return 0
    hits = 0
    for path in sorted(docs_dir.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\0" in raw:
            continue
        text = raw.decode("utf-8", errors="replace")
        for line in text.splitlines():
            if _HOME_PATH_RE.search(line):
                hits += 1
    return hits


def _detect_custom_scripts(
    repo: pathlib.Path,
    *,
    classification: str,
    project_name: str,
    stack: str,
    corpus: dict[str, Any] | None,
) -> list[str]:
    scripts_dir = repo / "scripts"
    if not is_physical_dir(repo, "scripts"):
        return []
    sdlc_set = set(SDLC_SCRIPT_NAMES)
    found: list[str] = []
    for path in sorted(scripts_dir.rglob("*")):
        if not path.is_file() or path.is_symlink() or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(repo).as_posix()
        if classification in ("sdlc-tidy", "sdlc-legacy") and path.name in sdlc_set:
            if known_upstream(rel, path.read_bytes(), project_name=project_name, stack=stack, corpus=corpus):
                continue
        found.append(rel)
    return found


def _detect_custom_skills(
    repo: pathlib.Path,
    *,
    project_name: str,
    stack: str,
    corpus: dict[str, Any] | None,
) -> list[str]:
    found: list[str] = []
    for base_rel in (".claude/skills", "_agents/skills"):
        if is_physical_dir(repo, base_rel):
            base = repo / base_rel
            if (base / ".agent-surfaces-copy").is_file():
                continue
            for entry in sorted(base.iterdir()):
                if entry.is_dir() and not entry.name.startswith("."):
                    found.append(f"{base_rel}/{entry.name}")
    if is_physical_dir(repo, ".agents/skills"):
        for entry in sorted((repo / ".agents" / "skills").iterdir()):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            skill_md = entry / "SKILL.md"
            rel = f".agents/skills/{entry.name}"
            if entry.name not in CATALOG_SKILLS:
                found.append(rel)
            elif skill_md.is_file():
                sm_rel = f"{rel}/SKILL.md"
                if not known_upstream(
                    sm_rel,
                    skill_md.read_bytes(),
                    project_name=project_name,
                    stack=stack,
                    corpus=corpus,
                ):
                    found.append(rel)
    return sorted(set(found))


def _detect_custom_agents(
    repo: pathlib.Path,
    *,
    project_name: str,
    stack: str,
    corpus: dict[str, Any] | None,
) -> list[str]:
    found: list[str] = []
    for base_rel in (".claude/agents", ".gemini/agents", "_agents/agents"):
        if is_physical_dir(repo, base_rel):
            base = repo / base_rel
            if (base / ".agent-surfaces-copy").is_file():
                continue
            for entry in sorted(base.iterdir()):
                if entry.is_file() and not entry.is_symlink() and entry.suffix == ".md":
                    rel = f"{base_rel}/{entry.name}"
                    if entry.stem in CATALOG_AGENTS and known_upstream(
                        rel,
                        entry.read_bytes(),
                        project_name=project_name,
                        stack=stack,
                        corpus=corpus,
                    ):
                        continue
                    found.append(rel)
    if is_physical_dir(repo, ".agents/agents"):
        for entry in sorted((repo / ".agents" / "agents").iterdir()):
            if not entry.is_file() or entry.is_symlink() or entry.suffix != ".md":
                continue
            rel = f".agents/agents/{entry.name}"
            if entry.stem not in CATALOG_AGENTS:
                found.append(rel)
            elif not known_upstream(
                rel,
                entry.read_bytes(),
                project_name=project_name,
                stack=stack,
                corpus=corpus,
            ):
                found.append(rel)
    return sorted(set(found))


def _detect_existing_ci(repo: pathlib.Path) -> list[str]:
    wf_dir = repo / ".github" / "workflows"
    if not wf_dir.is_dir():
        return []
    return sorted(
        p.relative_to(repo).as_posix()
        for p in wf_dir.iterdir()
        if p.is_file() and p.suffix in (".yml", ".yaml")
    )


def _existing_hooks_path(repo: pathlib.Path) -> str:
    if not (repo / ".git").exists() or shutil.which("git") is None:
        return ""
    res = _git(repo, "config", "--get", "core.hooksPath")
    return res.stdout.strip() if res.returncode == 0 else ""


def custom_docs_chain_exempts_roadmap(
    repo: pathlib.Path, *, git_tracked: set[str] | None = None
) -> bool:
    """Return True unless regular ``scripts/check_docs_chain.py`` omits ``00-ROADMAP.md``."""
    if not exact_regular_file(repo, "scripts/check_docs_chain.py", git_tracked=git_tracked):
        return True
    try:
        text = (repo / "scripts" / "check_docs_chain.py").read_text(
            encoding="utf-8", errors="ignore"
        )
    except OSError:
        return False
    return "00-ROADMAP.md" in text


def _literal_eval_or_sentinel(node: ast.AST) -> Any:
    """Safely evaluate a static AST literal or return ``_DYNAMIC``."""
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError):
        return _DYNAMIC


def _eval_static_iterable(node: ast.AST) -> list[Any] | None:
    """Evaluate a literal list/tuple/set or wrapper call, else return None."""
    if isinstance(node, ast.Call):
        if (
            isinstance(node.func, ast.Name)
            and node.func.id in _ITERABLE_WRAPPER_NAMES
            and not node.keywords
        ):
            if len(node.args) == 0:
                return []
            if len(node.args) == 1:
                return _eval_static_iterable(node.args[0])
        return None
    if isinstance(node, ast.Set):
        items: list[Any] = []
        for elt in node.elts:
            item = _literal_eval_or_sentinel(elt)
            if item is _DYNAMIC:
                return None
            items.append(item)
        try:
            set(items)
        except TypeError:
            return None
        return items
    val = _literal_eval_or_sentinel(node)
    if val is not _DYNAMIC and isinstance(val, (list, tuple, set, frozenset)):
        return list(val)
    return None


def _eval_coauthor(node: ast.AST) -> bool | None:
    """Evaluate ``_COAUTHOR`` / ``COAUTHOR`` statically; return None when dynamic."""
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "re"
        and node.func.attr == "compile"
    ):
        pattern_node: ast.AST | None = node.args[0] if node.args else None
        if pattern_node is None:
            for kw in node.keywords:
                if kw.arg == "pattern":
                    pattern_node = kw.value
                    break
        if pattern_node is None:
            return None
        pattern_val = _literal_eval_or_sentinel(pattern_node)
        return bool(pattern_val) if isinstance(pattern_val, str) else None
    val = _literal_eval_or_sentinel(node)
    if val is _DYNAMIC:
        return None
    if val is None or val is False:
        return False
    if val is True:
        return True
    if isinstance(val, str):
        return bool(val)
    return None


def _assigned_targets(node: ast.AST) -> tuple[list[str], ast.AST | None]:
    """Extract assigned variable names and value AST from Assign/AnnAssign."""
    if isinstance(node, ast.Assign):
        names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        return names, node.value
    if isinstance(node, ast.AnnAssign) and node.value is not None:
        if isinstance(node.target, ast.Name):
            return [node.target.id], node.value
    return [], None


def inspect_claude_guard(
    repo: pathlib.Path, *, git_tracked: set[str] | None = None
) -> ClaudeGuardInspection:
    """Read-only ``ast.parse`` inspection of ``.claude/hooks/guard.py`` with zero execution."""
    if not exact_regular_file(repo, ".claude/hooks/guard.py", git_tracked=git_tracked):
        return ClaudeGuardInspection(present=False)
    guard_path = repo / ".claude" / "hooks" / "guard.py"
    try:
        source = guard_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(guard_path))
    except (OSError, UnicodeDecodeError, SyntaxError, ValueError) as exc:
        return ClaudeGuardInspection(
            present=True,
            dynamic_flags=("parse_error",),
            parse_error=f"{type(exc).__name__}: {exc}",
        )

    protected: list[str] = []
    seen_protected: set[str] = set()
    forbid_em_dash = False
    forbid_coauthored_by = False
    enable_live_receipt_gate = False
    live_receipt_path: str | None = None
    dynamic_flags: list[str] = []

    def _add_dynamic(flag: str) -> None:
        if flag not in dynamic_flags:
            dynamic_flags.append(flag)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("check_live_receipt"):
                enable_live_receipt_gate = True
            continue

        names, value_node = _assigned_targets(node)
        if not names or value_node is None:
            continue

        for name in names:
            if name in ("PROTECTED", "PROTECTED_PATHS"):
                items = _eval_static_iterable(value_node)
                if items is None:
                    _add_dynamic("protected_paths")
                else:
                    for item in items:
                        if isinstance(item, str):
                            cleaned = item.strip()
                            if cleaned and cleaned not in seen_protected:
                                seen_protected.add(cleaned)
                                protected.append(cleaned)
            elif name == "EM_DASH":
                em_val = _literal_eval_or_sentinel(value_node)
                if em_val is _DYNAMIC:
                    _add_dynamic("forbid_em_dash")
                elif em_val == "\u2014":
                    forbid_em_dash = True
            elif name in ("_COAUTHOR", "COAUTHOR"):
                coauth_val = _eval_coauthor(value_node)
                if coauth_val is None:
                    _add_dynamic("forbid_coauthored_by")
                elif coauth_val:
                    forbid_coauthored_by = True
            elif name == "LIVE_RECEIPT_REL":
                rel_val = _literal_eval_or_sentinel(value_node)
                if rel_val is _DYNAMIC:
                    _add_dynamic("live_receipt_path")
                elif isinstance(rel_val, str):
                    cleaned = rel_val.strip()
                    if cleaned:
                        live_receipt_path = cleaned
                        enable_live_receipt_gate = True
                elif rel_val is not None:
                    _add_dynamic("live_receipt_path")

    return ClaudeGuardInspection(
        present=True,
        protected_paths=tuple(protected),
        forbid_em_dash=forbid_em_dash,
        forbid_coauthored_by=forbid_coauthored_by,
        enable_live_receipt_gate=enable_live_receipt_gate,
        live_receipt_path=live_receipt_path,
        dynamic_flags=tuple(dynamic_flags),
        parse_error=None,
    )


def inspect_repo(
    repo: pathlib.Path, *, corpus: dict[str, Any] | None = None
) -> RepoInspection:
    """Run complete read-only repository provenance, stack, and hygiene inspection."""
    resolved = repo.resolve()
    tracked = git_ls_files(resolved)
    classification = classify_repo(resolved, git_tracked=tracked)

    manifest_path = resolved / ".sdlc" / "manifest.json"
    manifest_obj: dict[str, Any] | None = None
    has_prev_manifest = False
    if exact_regular_file(resolved, ".sdlc/manifest.json", git_tracked=tracked):
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("files"), dict):
                manifest_obj = loaded
                has_prev_manifest = True
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            manifest_obj = None

    layout = ""
    if manifest_obj is not None:
        raw_layout = str(manifest_obj.get("layout") or "").strip().lower()
        if raw_layout in ("tidy", "legacy"):
            layout = raw_layout
    if layout not in ("tidy", "legacy"):
        if (
            exact_regular_file(resolved, ".sdlc/guard.json", git_tracked=tracked)
            or exact_regular_file(resolved, ".sdlc/scripts/agent_guard.py", git_tracked=tracked)
        ):
            layout = "tidy"
        elif (
            exact_regular_file(resolved, "sdlc-guard.json", git_tracked=tracked)
            or exact_regular_file(resolved, "scripts/agent_guard.py", git_tracked=tracked)
            or exact_regular_file(resolved, "REVIEW.md", git_tracked=tracked)
        ):
            layout = "legacy"
        else:
            layout = "tidy"

    project_name = str(manifest_obj.get("project_name") or "").strip() if manifest_obj else ""
    if not project_name and exact_regular_file(resolved, "README.md", git_tracked=tracked):
        for ln in (resolved / "README.md").read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.startswith("# "):
                project_name = ln[2:].strip()
                break
    if not project_name and exact_regular_file(resolved, "GEMINI.md", git_tracked=tracked):
        m = re.search(
            r"Project:\s*\*\*([^\n*]+)\*\*",
            (resolved / "GEMINI.md").read_text(encoding="utf-8", errors="ignore"),
        )
        if m:
            project_name = m.group(1).strip()
    eff_name = project_name or resolved.name

    detected_stacks = detect_stacks(resolved)
    stack = str(manifest_obj.get("stack") or "").strip().lower() if manifest_obj else ""
    if stack not in SUPPORTED_STACKS:
        stack = ""
    if not stack and exact_regular_file(resolved, "README.md", git_tracked=tracked):
        m = re.search(
            r"Stack:\s*\*\*([A-Za-z0-9_.-]+)\*\*",
            (resolved / "README.md").read_text(encoding="utf-8", errors="ignore"),
        )
        if m and m.group(1).lower() in SUPPORTED_STACKS:
            stack = m.group(1).lower()
    if not stack and exact_regular_file(resolved, "GEMINI.md", git_tracked=tracked):
        m = re.search(
            r"Stack:\s*\*\*([A-Za-z0-9_.-]+)\*\*",
            (resolved / "GEMINI.md").read_text(encoding="utf-8", errors="ignore"),
        )
        if m and m.group(1).lower() in SUPPORTED_STACKS:
            stack = m.group(1).lower()
    recommended = recommend_stack(detected_stacks)
    eff_stack = stack or recommended

    raw_tools = manifest_obj.get("tools") if manifest_obj else None
    if isinstance(raw_tools, list) and raw_tools:
        tools = [str(x) for x in raw_tools if isinstance(x, str) and x]
    else:
        def _is_customized(rel: str) -> bool:
            if not exact_regular_file(resolved, rel, git_tracked=tracked):
                return False
            return not known_upstream(
                rel,
                (resolved / rel).read_bytes(),
                project_name=eff_name,
                stack=eff_stack,
                corpus=corpus,
            )

        tools = list(ALWAYS_ON_TOOLS)
        if is_physical_dir(resolved, ".codex/agents") or _is_customized("CODEX.md"):
            tools.append("codex")
        if _is_customized("DSH.md"):
            tools.append("dsh")
        if _is_customized(".cursorrules") or _is_customized(".cursor/rules/sdlc.mdc"):
            tools.append("cursor")
        if is_physical_dir(resolved, ".github/agents") or _is_customized(
            ".github/copilot-instructions.md"
        ):
            tools.append("copilot")

    with_live = bool(
        (manifest_obj and manifest_obj.get("with_live_gate"))
        or exact_regular_file(resolved, ".sdlc/live-suites.json", git_tracked=tracked)
        or exact_regular_file(resolved, "live-suites.json", git_tracked=tracked)
        or exact_regular_file(resolved, ".sdlc/scripts/verify_live_receipt.py", git_tracked=tracked)
        or exact_regular_file(resolved, "scripts/verify_live_receipt.py", git_tracked=tracked)
    )
    with_eval = bool(
        (manifest_obj and manifest_obj.get("with_eval_integrity"))
        or exact_regular_file(resolved, "evals/manifest.json", git_tracked=tracked)
        or exact_regular_file(resolved, ".sdlc/scripts/audit_eval_integrity.py", git_tracked=tracked)
        or exact_regular_file(resolved, "scripts/audit_eval_integrity.py", git_tracked=tracked)
    )
    with_ci = False if (manifest_obj and manifest_obj.get("with_ci") is False) else True
    components: list[str] | None = None
    if manifest_obj and isinstance(manifest_obj.get("components"), list):
        components = [str(c) for c in manifest_obj["components"] if isinstance(c, str)]

    gi_info = inspect_gitignore(resolved)
    claude_guard = inspect_claude_guard(resolved, git_tracked=tracked)

    return RepoInspection(
        target=resolved,
        classification=classification,
        layout=layout,
        has_prev_manifest=has_prev_manifest,
        manifest=manifest_obj,
        project_name=eff_name,
        stack=eff_stack,
        detected_stacks=detected_stacks,
        recommended_stack=recommended,
        tools=tools,
        with_live_gate=with_live,
        with_eval_integrity=with_eval,
        with_ci=with_ci,
        components=components,
        gitignored_agents=gi_info.gitignored_agents,
        case_mismatches=find_case_mismatches(resolved, git_tracked=tracked),
        symlinked_directives=find_symlinked_directives(resolved),
        custom_scripts=_detect_custom_scripts(
            resolved,
            classification=classification,
            project_name=eff_name,
            stack=eff_stack,
            corpus=corpus,
        ),
        custom_skills=_detect_custom_skills(
            resolved, project_name=eff_name, stack=eff_stack, corpus=corpus
        ),
        custom_agents=_detect_custom_agents(
            resolved, project_name=eff_name, stack=eff_stack, corpus=corpus
        ),
        existing_ci_workflows=_detect_existing_ci(resolved),
        existing_makefile=exact_regular_file(resolved, "Makefile", git_tracked=tracked),
        existing_hooks_path=_existing_hooks_path(resolved),
        legacy_max_number=detect_legacy_max_number(resolved),
        inherited_root_stamps=count_inherited_root_stamps(resolved),
        agents_md_words=count_agents_md_words(resolved),
        home_path_hits_in_docs=count_home_path_hits_in_docs(resolved),
        code_prefixes=discover_code_prefixes(resolved),
        docs_index_unspeced=extract_unspeced(resolved),
        roadmap_exempted=custom_docs_chain_exempts_roadmap(resolved, git_tracked=tracked),
        has_antigravity_hooks=exact_regular_file(
            resolved, "_agents/hooks.json", git_tracked=tracked
        ),
        has_claude_guard=claude_guard.present,
        claude_guard=claude_guard,
    )
