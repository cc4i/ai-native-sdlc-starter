#!/usr/bin/env python3
"""AST-resolved affected test discovery and execution across Python and TypeScript workspaces.

Parses `git diff -U0` changed line ranges, extracts modified Python AST symbols
(functions, classes, top-level constants) plus TypeScript reverse-import BFS graphs,
and runs (or prints via `--dry-run`) only the impacted unit tests.

Pure Python 3.14 stdlib. Exit codes: 0 clean / dry-run / nothing affected, 1 check failed.
"""

from __future__ import annotations

import argparse
import ast
import collections
import pathlib
import re
import subprocess
import sys


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)

_TS_TEST_RE = re.compile(r"\.(test|spec)\.(ts|tsx|js|jsx|mts|cts|mjs|cjs)$")
_TS_CODE_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts")
_TS_RESOLVE_EXTS = ("", ".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx", "/index.js")
_TS_SPECIFIER_RE = re.compile(
    r"""(?:from\s+|import\s*\(\s*|import\s+|vi\.(?:mock|doMock)\s*\(\s*)['"]([^'"]+)['"]"""
)
_BROAD_PY_FILES = frozenset({"pyproject.toml", "tests/conftest.py", "conftest.py"})


def _git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=repo,
        capture_output=True,
        text=True,
    )


def resolve_base_ref(repo: pathlib.Path) -> str:
    for candidate in ("origin/main", "main", "HEAD~1"):
        if _git(repo, "rev-parse", "--verify", candidate).returncode == 0:
            return candidate
    return "HEAD"


def collect_changed_files(base: str, repo: pathlib.Path, working_tree: bool) -> list[str]:
    files = set(_git(repo, "diff", "--name-only", f"{base}...HEAD").stdout.splitlines())
    if working_tree:
        files.update(_git(repo, "diff", "--name-only", "HEAD").stdout.splitlines())
        files.update(_git(repo, "diff", "--cached", "--name-only").stdout.splitlines())
        files.update(
            _git(repo, "ls-files", "--others", "--exclude-standard").stdout.splitlines()
        )
    return sorted(f for f in files if f)


def _parse_diff_lines(diff_text: str, out: dict[str, set[int]]) -> None:
    cur_file: str | None = None
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            cur_file = line[6:]
        elif line.startswith("+++ /dev/null"):
            cur_file = None
        elif line.startswith("@@ ") and cur_file:
            match = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if match:
                start = int(match.group(1))
                count = int(match.group(2)) if match.group(2) is not None else 1
                if count > 0:
                    out.setdefault(cur_file, set()).update(range(start, start + count))
                elif start > 0:
                    out.setdefault(cur_file, set()).add(start)


def collect_changed_lines(
    base: str, repo: pathlib.Path, working_tree: bool
) -> dict[str, set[int]]:
    changed: dict[str, set[int]] = {}
    _parse_diff_lines(_git(repo, "diff", "-U0", f"{base}...HEAD").stdout, changed)
    if working_tree:
        _parse_diff_lines(_git(repo, "diff", "-U0", "HEAD").stdout, changed)
        _parse_diff_lines(_git(repo, "diff", "-U0", "--cached").stdout, changed)
        for untracked in _git(
            repo, "ls-files", "--others", "--exclude-standard"
        ).stdout.splitlines():
            full = repo / untracked
            if full.is_file() and untracked.endswith(".py"):
                count = len(full.read_text(encoding="utf-8", errors="ignore").splitlines())
                if count > 0:
                    changed.setdefault(untracked, set()).update(range(1, count + 1))
    return changed


def extract_python_symbols(path: pathlib.Path, lines: set[int]) -> set[str]:
    if not path.is_file() or path.suffix != ".py":
        return set()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, OSError):
        return set()
    symbols: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            end_lineno = getattr(node, "end_lineno", None) or node.lineno
            if (
                any(node.lineno <= ln <= end_lineno for ln in lines)
                and len(node.name) > 3
                and not node.name.startswith("__")
            ):
                symbols.add(node.name)
    return symbols


def discover_python_tests(
    repo: pathlib.Path,
    changed: list[str],
    changed_lines: dict[str, set[int]],
    src_dir: str = "src",
    tests_dir: str = "tests",
) -> tuple[list[str], list[str], bool]:
    if any(f in _BROAD_PY_FILES for f in changed):
        return [], [tests_dir], True

    symbols: set[str] = set()
    for rel, lines in changed_lines.items():
        if rel.startswith(f"{src_dir}/") and rel.endswith(".py"):
            symbols.update(extract_python_symbols(repo / rel, lines))

    matched: set[str] = set()
    for rel in changed:
        if (
            rel.startswith(f"{tests_dir}/")
            and rel.endswith(".py")
            and pathlib.Path(rel).name.startswith("test_")
            and (repo / rel).is_file()
        ):
            matched.add(rel)

    tests_root = repo / tests_dir
    if tests_root.is_dir() and symbols:
        pattern = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(symbols)) + r")\b")
        for tf in tests_root.rglob("test_*.py"):
            if pattern.search(tf.read_text(encoding="utf-8", errors="ignore")):
                matched.add(tf.relative_to(repo).as_posix())

    return sorted(symbols), sorted(matched), False


def _resolve_ts_specifier(
    spec: str, importer: pathlib.Path, ws_dir: pathlib.Path
) -> str | None:
    src_dir = ws_dir / "src"
    if spec.startswith("@/"):
        raw = src_dir / spec[2:]
    elif spec.startswith(("./", "../")):
        raw = importer.parent / spec
    else:
        return None
    for ext in _TS_RESOLVE_EXTS:
        cand = pathlib.Path(str(raw) + ext).resolve()
        if cand.is_file() and cand.is_relative_to(src_dir.resolve()):
            return cand.relative_to(ws_dir.resolve()).as_posix()
    return None


def discover_ts_tests(repo: pathlib.Path, changed: list[str]) -> dict[str, list[str]]:
    """Find TS workspaces (directories with `package.json` + `src/`) and BFS reverse-imports."""
    results: dict[str, list[str]] = {}
    ts_workspaces: list[pathlib.Path] = []
    if (repo / "package.json").is_file() and (repo / "src").is_dir():
        ts_workspaces.append(repo)
    for pkg in sorted(repo.glob("*/package.json")):
        if (pkg.parent / "src").is_dir():
            ts_workspaces.append(pkg.parent)

    for ws in ts_workspaces:
        ws_rel = ws.relative_to(repo).as_posix()
        prefix = "" if ws_rel == "." else f"{ws_rel}/"
        ws_changed = [
            f.removeprefix(prefix)
            for f in changed
            if (prefix == "" or f.startswith(prefix))
            and f.removeprefix(prefix).startswith("src/")
            and f.endswith(_TS_CODE_EXTS)
        ]
        if not ws_changed:
            continue

        dependents: dict[str, set[str]] = {}
        for f in (ws / "src").rglob("*"):
            if not f.is_file() or not f.name.endswith(_TS_CODE_EXTS):
                continue
            rel = f.relative_to(ws).as_posix()
            text = f.read_text(encoding="utf-8", errors="ignore")
            for m in _TS_SPECIFIER_RE.finditer(text):
                target = _resolve_ts_specifier(m.group(1), f, ws)
                if target and target != rel:
                    dependents.setdefault(target, set()).add(rel)

        matched: set[str] = set()
        queue: collections.deque[tuple[str, int]] = collections.deque(
            (src, 0) for src in ws_changed
        )
        seen = set(ws_changed)
        while queue:
            cur, depth = queue.popleft()
            if _TS_TEST_RE.search(cur):
                matched.add(cur)
                continue
            if depth >= 3:
                continue
            for dep in dependents.get(cur, ()):
                if dep not in seen:
                    seen.add(dep)
                    queue.append((dep, depth + 1))

        if matched:
            results[ws_rel] = sorted(matched)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Discover and run AST-resolved affected tests.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument("--base", default=None, help="Base git ref")
    parser.add_argument("--working-tree", action="store_true", help="Include uncommitted changes")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without executing")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    base = args.base or resolve_base_ref(repo)
    changed = collect_changed_files(base, repo, args.working_tree)
    changed_lines = collect_changed_lines(base, repo, args.working_tree)

    symbols, py_tests, broad_py = discover_python_tests(repo, changed, changed_lines)
    ts_matches = discover_ts_tests(repo, changed)

    if not py_tests and not ts_matches:
        print("check-affected-tests: no affected unit tests discovered")
        return 0

    print(f"check-affected-tests: base={base}, symbols={symbols}")
    if py_tests:
        print(f"  python ({'broad' if broad_py else 'targeted'}): {', '.join(py_tests)}")
    for ws, tests in sorted(ts_matches.items()):
        print(f"  ts[{ws}]: {', '.join(tests)}")

    if args.dry_run:
        return 0

    exit_code = 0
    if py_tests:
        cmd = ["uv", "run", "pytest", "-q", *py_tests]
        res = subprocess.run(cmd, cwd=repo)
        if res.returncode != 0:
            exit_code = 1
    for ws, tests in sorted(ts_matches.items()):
        ws_dir = repo if ws == "." else repo / ws
        res = subprocess.run(["npx", "vitest", "run", *tests], cwd=ws_dir)
        if res.returncode != 0:
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
