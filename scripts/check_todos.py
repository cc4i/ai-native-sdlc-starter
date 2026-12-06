#!/usr/bin/env python3
"""Diff-scoped TODO / FIXME gate across code prefixes (spec §3.3.C).

Scans newly added comment lines in configured `code_prefixes` code files
against a resolved base ref (or `--staged` / shallow / empty-repo fallbacks).
Uses Python `tokenize.COMMENT` for `.py`/`.pyi` and quote/backtick-aware
comment-delimiter scanning for non-Python languages so regexes, strings,
docstrings, docs, and test fixtures never trigger false positives.

Pure Python 3.9+ stdlib.
Exit codes: 0 clean, 1 violation(s) found, 2 invalid arguments or unresolved base.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tokenize

DEFAULT_CODE_PREFIXES = ("src", "scripts", "app", "lib")
ALLOW_MARKER = "sdlc:allow-todo"
_TODO_RE = re.compile(r"\b(TODO|FIXME)\b")
_HUNK_RE = re.compile(r"\+(\d+)(?:,(\d+))?")
_TEST_FILE_RE = re.compile(r"\.(?:test|spec)\.[^.]+$")
_RUST_CHAR_RE = re.compile(
    r"^'(?:[^'\\]|\\(?:x[0-9a-fA-F]{2}|u\{[0-9a-fA-F_]+\}|.))'"
)

CODE_SUFFIXES = frozenset(
    {
        ".py",
        ".pyi",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".mts",
        ".cts",
        ".go",
        ".rs",
        ".sh",
        ".bash",
        ".zsh",
        ".java",
        ".kt",
        ".rb",
        ".c",
        ".cc",
        ".cpp",
        ".h",
        ".hpp",
        ".sql",
    }
)

_HASH_COMMENT_SUFFIXES = frozenset({".sh", ".bash", ".zsh", ".rb"})
_SHELL_COMMENT_SUFFIXES = frozenset({".sh", ".bash", ".zsh"})
_BACKTICK_MULTILINE_SUFFIXES = frozenset(
    {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".go"}
)


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    if script_dir.name == "scripts":
        return script_dir.parent
    for parent in [script_dir, *script_dir.parents]:
        if (
            (parent / ".sdlc" / "guard.json").is_file()
            or (parent / "sdlc-guard.json").is_file()
            or (parent / ".git").exists()
        ):
            return parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)


def _git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=repo,
        capture_output=True,
        text=True,
    )


def load_code_prefixes(repo_root: pathlib.Path) -> list[str]:
    """Load and normalize `code_prefixes` from `.sdlc/guard.json` or `sdlc-guard.json`."""
    for rel in (".sdlc/guard.json", "sdlc-guard.json"):
        cfg_path = repo_root / rel
        if not cfg_path.is_file():
            continue
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        raw = data.get("code_prefixes") if isinstance(data, dict) else None
        if isinstance(raw, list) and raw:
            prefixes: list[str] = []
            seen: set[str] = set()
            for item in raw:
                if not isinstance(item, str):
                    continue
                norm = item.strip().lstrip("./").rstrip("/")
                if norm and norm not in seen:
                    seen.add(norm)
                    prefixes.append(norm)
            if prefixes:
                return prefixes
    return list(DEFAULT_CODE_PREFIXES)


def is_excluded_test(rel_path: str) -> bool:
    parts = pathlib.PurePosixPath(rel_path).parts
    if not parts:
        return False
    if any(part in {"tests", "test", "__tests__"} for part in parts[:-1]):
        return True
    name = parts[-1]
    if name.startswith("test_") and name.endswith((".py", ".pyi")):
        return True
    if name.endswith("_test.py") or name.endswith("_test.go"):
        return True
    if _TEST_FILE_RE.search(name):
        return True
    return False


def is_eligible_file(rel_path: str, code_prefixes: list[str]) -> bool:
    posix = pathlib.PurePosixPath(rel_path)
    if posix.suffix.lower() not in CODE_SUFFIXES:
        return False
    if is_excluded_test(rel_path):
        return False
    return any(rel_path == p or rel_path.startswith(f"{p}/") for p in code_prefixes)


def _parse_diff_added_lines(diff_text: str, out: dict[str, set[int]]) -> None:
    cur_file: str | None = None
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            cur_file = line[6:]
        elif line.startswith("+++ /dev/null"):
            cur_file = None
        elif line.startswith("@@ ") and cur_file:
            match = _HUNK_RE.search(line)
            if match:
                start = int(match.group(1))
                count = int(match.group(2)) if match.group(2) is not None else 1
                if count > 0:
                    out.setdefault(cur_file, set()).update(range(start, start + count))


def _resolve_auto_base(repo: pathlib.Path) -> str | None:
    candidates: list[str] = []
    gh_base = os.environ.get("GITHUB_BASE_REF", "").strip()
    if gh_base:
        candidates.append(f"origin/{gh_base}")
    candidates.extend(("origin/main", "main", "origin/master", "master", "HEAD~1"))
    for cand in candidates:
        res = _git(repo, "rev-parse", "--verify", "--quiet", f"{cand}^{{commit}}")
        if res.returncode == 0:
            return cand
    return None


def _collect_untracked_lines(
    repo: pathlib.Path, code_prefixes: list[str], out: dict[str, set[int]]
) -> None:
    untracked = _git(repo, "ls-files", "--others", "--exclude-standard")
    if untracked.returncode != 0:
        return
    for rel in untracked.stdout.splitlines():
        if not rel or not is_eligible_file(rel, code_prefixes):
            continue
        full = repo / rel
        if not full.is_file():
            continue
        lines = full.read_text(encoding="utf-8", errors="ignore").splitlines()
        if lines:
            out.setdefault(rel, set()).update(range(1, len(lines) + 1))


def collect_added_lines(
    repo: pathlib.Path,
    code_prefixes: list[str],
    base_arg: str | None,
    staged: bool,
) -> tuple[dict[str, set[int]], str | None]:
    """Return `(file -> set[1-based line numbers], resolved_base_or_None)`."""
    added: dict[str, set[int]] = {}
    if staged:
        diff = _git(repo, "diff", "-U0", "--cached")
        _parse_diff_added_lines(diff.stdout, added)
        return added, None

    has_head = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD").returncode == 0
    if not has_head:
        _parse_diff_added_lines(_git(repo, "diff", "-U0", "--cached").stdout, added)
        _parse_diff_added_lines(_git(repo, "diff", "-U0").stdout, added)
        _collect_untracked_lines(repo, code_prefixes, added)
        return added, None

    resolved_base = base_arg
    if resolved_base is None:
        resolved_base = _resolve_auto_base(repo)

    if resolved_base is not None:
        mb = _git(repo, "merge-base", resolved_base, "HEAD")
        compare_ref = mb.stdout.strip() if mb.returncode == 0 and mb.stdout.strip() else resolved_base
        _parse_diff_added_lines(_git(repo, "diff", "-U0", compare_ref).stdout, added)
        _collect_untracked_lines(repo, code_prefixes, added)
        return added, resolved_base

    print(
        "[info] Base ref unavailable (shallow or single-commit history); "
        "scanning working-tree and untracked changes only.",
        file=sys.stderr,
    )
    _parse_diff_added_lines(_git(repo, "diff", "-U0", "HEAD").stdout, added)
    _collect_untracked_lines(repo, code_prefixes, added)
    return added, None


def _scan_python_comments(text: str, added_lines: set[int]) -> list[tuple[int, str]]:
    """Return `(lineno, comment_text)` for Python comments on `added_lines`."""
    found: list[tuple[int, str]] = []
    seen_lines: set[int] = set()
    last_line = 0
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            last_line = max(last_line, tok.end[0])
            if tok.type == tokenize.COMMENT and tok.start[0] in added_lines:
                seen_lines.add(tok.start[0])
                found.append((tok.start[0], tok.string))
    except (tokenize.TokenError, IndentationError):
        lines = text.splitlines()
        for ln in sorted(added_lines):
            if ln in seen_lines or ln < last_line or ln < 1 or ln > len(lines):
                continue
            raw = lines[ln - 1]
            idx = raw.find("#")
            if idx != -1:
                found.append((ln, raw[idx:]))
    return found


def _scan_hash_line(line: str, is_shell: bool) -> list[str]:
    snippets: list[str] = []
    in_quote: str | None = None
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if in_quote is not None:
            if ch == "\\" and not (is_shell and in_quote == "'"):
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch == "\\":
            i += 2
            continue
        if ch in ("'", '"', "`"):
            in_quote = ch
            i += 1
            continue
        if ch == "#":
            if not is_shell or i == 0 or line[i - 1] in " \t;|&({":
                snippets.append(line[i:])
                break
        i += 1
    return snippets


def _scan_sql_comments(text: str, added_lines: set[int]) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    in_block = False
    for lineno, line in enumerate(text.splitlines(), 1):
        snippets: list[str] = []
        in_quote: str | None = None
        i = 0
        n = len(line)
        while i < n:
            if in_block:
                end = line.find("*/", i)
                if end != -1:
                    snippets.append(line[i : end + 2])
                    in_block = False
                    i = end + 2
                    continue
                snippets.append(line[i:])
                break
            ch = line[i]
            if in_quote is not None:
                if ch == in_quote:
                    if i + 1 < n and line[i + 1] == in_quote:
                        i += 2
                        continue
                    in_quote = None
                elif ch == "\\":
                    i += 2
                    continue
                i += 1
                continue
            if ch in ("'", '"'):
                in_quote = ch
                i += 1
                continue
            if line[i : i + 2] == "--":
                snippets.append(line[i:])
                break
            if line[i : i + 2] == "/*":
                end = line.find("*/", i + 2)
                if end != -1:
                    snippets.append(line[i : end + 2])
                    i = end + 2
                    continue
                snippets.append(line[i:])
                in_block = True
                break
            i += 1
        if lineno in added_lines:
            for snip in snippets:
                found.append((lineno, snip))
    return found


def _scan_cstyle_comments(
    text: str, suffix: str, added_lines: set[int]
) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    supports_backtick_ml = suffix in _BACKTICK_MULTILINE_SUFFIXES
    is_go = suffix == ".go"
    is_rust = suffix == ".rs"
    in_block = False
    in_backtick = False

    for lineno, line in enumerate(text.splitlines(), 1):
        snippets: list[str] = []
        in_quote: str | None = None
        i = 0
        n = len(line)
        while i < n:
            if in_block:
                end = line.find("*/", i)
                if end != -1:
                    snippets.append(line[i : end + 2])
                    in_block = False
                    i = end + 2
                    continue
                snippets.append(line[i:])
                break
            if in_backtick:
                if not is_go and line[i] == "\\":
                    i += 2
                    continue
                if line[i] == "`":
                    in_backtick = False
                i += 1
                continue
            ch = line[i]
            if in_quote is not None:
                if ch == "\\":
                    i += 2
                    continue
                if ch == in_quote:
                    in_quote = None
                i += 1
                continue
            if line[i : i + 2] == "//":
                snippets.append(line[i:])
                break
            if line[i : i + 2] == "/*":
                end = line.find("*/", i + 2)
                if end != -1:
                    snippets.append(line[i : end + 2])
                    i = end + 2
                    continue
                snippets.append(line[i:])
                in_block = True
                break
            if supports_backtick_ml and ch == "`":
                in_backtick = True
                i += 1
                continue
            if ch == '"':
                in_quote = '"'
                i += 1
                continue
            if ch == "'":
                if is_rust:
                    m = _RUST_CHAR_RE.match(line[i:])
                    if m:
                        i += m.end()
                        continue
                    i += 1
                    continue
                in_quote = "'"
                i += 1
                continue
            i += 1

        if lineno in added_lines:
            if not snippets and not in_backtick:
                stripped = line.lstrip()
                if stripped.startswith("* ") or stripped == "*":
                    snippets.append(stripped)
            for snip in snippets:
                found.append((lineno, snip))
    return found


def scan_file_for_todos(
    rel_path: str, text: str, added_lines: set[int]
) -> list[dict[str, object]]:
    suffix = pathlib.PurePosixPath(rel_path).suffix.lower()
    if suffix in {".py", ".pyi"}:
        comment_entries = _scan_python_comments(text, added_lines)
    elif suffix in _HASH_COMMENT_SUFFIXES:
        is_shell = suffix in _SHELL_COMMENT_SUFFIXES
        lines = text.splitlines()
        comment_entries = []
        for ln in sorted(added_lines):
            if 1 <= ln <= len(lines):
                for snip in _scan_hash_line(lines[ln - 1], is_shell=is_shell):
                    comment_entries.append((ln, snip))
    elif suffix == ".sql":
        comment_entries = _scan_sql_comments(text, added_lines)
    else:
        comment_entries = _scan_cstyle_comments(text, suffix, added_lines)

    violations: list[dict[str, object]] = []
    seen_lines: set[int] = set()
    all_lines = text.splitlines()
    for lineno, comment_text in comment_entries:
        if lineno in seen_lines or ALLOW_MARKER in comment_text:
            continue
        match = _TODO_RE.search(comment_text)
        if match:
            seen_lines.add(lineno)
            line_text = (
                all_lines[lineno - 1].strip()
                if 1 <= lineno <= len(all_lines)
                else comment_text.strip()
            )
            violations.append(
                {
                    "file": rel_path,
                    "line": lineno,
                    "keyword": match.group(1),
                    "text": line_text,
                }
            )
    return violations


def _read_target_text(
    repo: pathlib.Path, rel_path: str, staged: bool
) -> str | None:
    full = repo / rel_path
    if not full.is_file():
        return None
    if staged:
        blob = _git(repo, "show", f":{rel_path}")
        if blob.returncode == 0:
            return blob.stdout
    try:
        return full.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Diff-scoped TODO / FIXME comment gate."
    )
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument("--base", default=None, help="Explicit base git ref")
    parser.add_argument(
        "--staged",
        action="store_true",
        help="Scan staged index diff only",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON output to stdout",
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    if not repo.is_dir():
        print(f"check-todos: repository path does not exist: {repo}", file=sys.stderr)
        return 2

    if _git(repo, "rev-parse", "--git-dir").returncode != 0:
        print(f"check-todos: not a git repository: {repo}", file=sys.stderr)
        return 2

    if args.base is not None:
        verify_base = _git(
            repo, "rev-parse", "--verify", "--quiet", f"{args.base}^{{commit}}"
        )
        if verify_base.returncode != 0:
            print(
                f"check-todos: base ref '{args.base}' cannot be resolved",
                file=sys.stderr,
            )
            return 2

    code_prefixes = load_code_prefixes(repo)
    added_by_file, resolved_base = collect_added_lines(
        repo, code_prefixes, args.base, args.staged
    )

    violations: list[dict[str, object]] = []
    scanned_files = 0
    for rel_path in sorted(added_by_file):
        if not is_eligible_file(rel_path, code_prefixes):
            continue
        text = _read_target_text(repo, rel_path, args.staged)
        if text is None:
            continue
        scanned_files += 1
        violations.extend(scan_file_for_todos(rel_path, text, added_by_file[rel_path]))

    if args.json:
        payload = {
            "repo_root": str(repo),
            "ok": len(violations) == 0,
            "mode": "staged" if args.staged else "diff",
            "base": resolved_base,
            "scanned_files": scanned_files,
            "violations": violations,
        }
        print(json.dumps(payload, indent=2))
        return 1 if violations else 0

    if violations:
        print(f"check-todos: {len(violations)} unapproved TODO/FIXME comment(s) found:")
        for item in violations:
            print(f"  {item['file']}:{item['line']}: {item['text']}")
        print(
            f"  Remediation: resolve the stub or add '{ALLOW_MARKER}' inside the comment."
        )
        return 1

    print(f"  ✓ Zero unapproved TODO/FIXME stubs ({scanned_files} file(s) scanned).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
