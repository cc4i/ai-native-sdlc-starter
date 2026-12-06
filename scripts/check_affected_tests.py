#!/usr/bin/env python3
"""AST-resolved affected test discovery and execution across Python, TS/JS, Go, and Rust.

Parses `git diff -U0` changed line ranges, extracts modified Python AST symbols,
builds TypeScript/JavaScript workspace reverse-import BFS graphs, and maps Go
packages and Rust crates. Runs (or prints via `--dry-run` / `--json`) impacted tests,
falling back to stdlib `unittest` when `uv`/`pytest` are unavailable.

Pure Python 3.9+ stdlib. Exit codes: 0 clean / dry-run / nothing affected, 1 check failed.
"""

from __future__ import annotations

import argparse
import ast
import collections
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

DEFAULT_CODE_PREFIXES = ("src",)
_TS_TEST_RE = re.compile(r"\.(test|spec)\.(ts|tsx|js|jsx|mts|cts|mjs|cjs)$")
_TS_CODE_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs")
_TS_RESOLVE_EXTS = (
    "",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mts",
    ".cts",
    ".mjs",
    ".cjs",
    "/index.ts",
    "/index.tsx",
    "/index.js",
    "/index.mts",
    "/index.cts",
)
_TS_SKIP_DIRS = frozenset({"node_modules", "dist", "build", ".next", ".turbo", ".git"})
_TS_SPECIFIER_RE = re.compile(
    r"""(?:from\s+|import\s*\(\s*|import\s+|vi\.(?:mock|doMock)\s*\(\s*)['"]([^'"]+)['"]"""
)
_BROAD_PY_FILES = frozenset({"pyproject.toml", "tests/conftest.py", "conftest.py"})
_CARGO_SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*(?:#.*)?$")
_CARGO_NAME_RE = re.compile(r"""^\s*name\s*=\s*(?:"([^"]+)"|'([^']+)')\s*(?:#.*)?$""")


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


def resolve_base_ref(repo: pathlib.Path) -> str:
    for candidate in ("origin/main", "main", "HEAD~1"):
        if _git(repo, "rev-parse", "--verify", candidate).returncode == 0:
            return candidate
    return "HEAD"


def collect_changed_files(
    base: str,
    repo: pathlib.Path,
    working_tree: bool,
    staged: bool = False,
) -> list[str]:
    if staged:
        files = set(_git(repo, "diff", "--cached", "--name-only").stdout.splitlines())
        return sorted(f for f in files if f)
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
    base: str,
    repo: pathlib.Path,
    working_tree: bool,
    staged: bool = False,
) -> dict[str, set[int]]:
    changed: dict[str, set[int]] = {}
    if staged:
        _parse_diff_lines(_git(repo, "diff", "-U0", "--cached").stdout, changed)
        return changed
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


def _is_python_test_path(rel_path: str, tests_dir: str) -> bool:
    parts = pathlib.PurePosixPath(rel_path).parts
    if not parts:
        return False
    if rel_path.startswith(f"{tests_dir}/"):
        return True
    if any(part in {"tests", "test"} for part in parts[:-1]):
        return True
    name = parts[-1]
    return name.startswith("test_") or name.endswith("_test.py")


def discover_python_tests(
    repo: pathlib.Path,
    changed: list[str],
    changed_lines: dict[str, set[int]],
    src_dir: str = "src",
    tests_dir: str = "tests",
    src_dirs: list[str] | tuple[str, ...] | None = None,
) -> tuple[list[str], list[str], bool]:
    if any(f in _BROAD_PY_FILES for f in changed):
        return [], [tests_dir], True

    if src_dirs is not None:
        prefixes = [
            p.strip().lstrip("./").rstrip("/")
            for p in src_dirs
            if p.strip().lstrip("./").rstrip("/")
        ]
    elif src_dir != "src":
        prefixes = [src_dir.strip().lstrip("./").rstrip("/")]
    else:
        prefixes = load_code_prefixes(repo)

    symbols: set[str] = set()
    for rel, lines in changed_lines.items():
        if not rel.endswith(".py"):
            continue
        if rel.startswith("scripts/bootstrap/templates/"):
            continue
        if _is_python_test_path(rel, tests_dir):
            continue
        if any(rel == p or rel.startswith(f"{p}/") for p in prefixes):
            symbols.update(extract_python_symbols(repo / rel, lines))

    matched: set[str] = set()
    for rel in changed:
        name = pathlib.PurePosixPath(rel).name
        if (
            rel.startswith(f"{tests_dir}/")
            and rel.endswith(".py")
            and (name.startswith("test_") or name.endswith("_test.py"))
            and (repo / rel).is_file()
        ):
            matched.add(rel)

    tests_root = repo / tests_dir
    if tests_root.is_dir() and symbols:
        pattern = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(symbols)) + r")\b")
        for pat in ("test_*.py", "*_test.py"):
            for tf in tests_root.rglob(pat):
                if pattern.search(tf.read_text(encoding="utf-8", errors="ignore")):
                    matched.add(tf.relative_to(repo).as_posix())

    return sorted(symbols), sorted(matched), False


def _is_ts_test_file(rel: str) -> bool:
    return bool(_TS_TEST_RE.search(rel)) or "/__tests__/" in f"/{rel}"


def _resolve_ts_specifier(
    spec: str, importer: pathlib.Path, ws_dir: pathlib.Path
) -> str | None:
    ws_resolved = ws_dir.resolve()
    candidates: list[pathlib.Path] = []
    if spec.startswith("@/"):
        candidates.append(ws_dir / "src" / spec[2:])
        candidates.append(ws_dir / spec[2:])
    elif spec.startswith(("./", "../")):
        candidates.append(importer.parent / spec)
    else:
        return None

    for raw in candidates:
        for ext in _TS_RESOLVE_EXTS:
            cand = pathlib.Path(str(raw) + ext).resolve()
            if cand.is_file() and cand.is_relative_to(ws_resolved):
                return cand.relative_to(ws_resolved).as_posix()
        if raw.suffix in (".js", ".jsx", ".mjs", ".cjs"):
            alt_exts = (".ts", ".tsx") if raw.suffix in (".js", ".jsx") else (".mts", ".cts")
            for alt in alt_exts:
                cand = raw.with_suffix(alt).resolve()
                if cand.is_file() and cand.is_relative_to(ws_resolved):
                    return cand.relative_to(ws_resolved).as_posix()
    return None


def _collect_ts_workspaces(repo: pathlib.Path) -> list[pathlib.Path]:
    raw_manifests: list[pathlib.Path] = []
    if (repo / "package.json").is_file():
        raw_manifests.append(repo / "package.json")
    for glob_pat in ("*/package.json", "packages/*/package.json", "apps/*/package.json"):
        raw_manifests.extend(sorted(repo.glob(glob_pat)))

    seen: set[pathlib.Path] = set()
    workspaces: list[pathlib.Path] = []
    for pkg in raw_manifests:
        rel_parts = pkg.relative_to(repo).parts
        if any(part in _TS_SKIP_DIRS for part in rel_parts):
            continue
        ws_dir = pkg.parent.resolve()
        if ws_dir not in seen:
            seen.add(ws_dir)
            workspaces.append(pkg.parent)
    return workspaces


def _iter_ws_code_files(ws: pathlib.Path) -> list[pathlib.Path]:
    found: list[pathlib.Path] = []
    for root, dirs, files in os.walk(ws):
        dirs[:] = sorted(d for d in dirs if d not in _TS_SKIP_DIRS)
        root_path = pathlib.Path(root)
        for fname in sorted(files):
            if fname.endswith(_TS_CODE_EXTS):
                found.append(root_path / fname)
    return found


def discover_ts_tests(
    repo: pathlib.Path,
    changed: list[str],
    code_prefixes: list[str] | tuple[str, ...] | None = None,
) -> dict[str, list[str]]:
    """Find JS/TS workspaces and run reverse-import BFS to affected tests."""
    results: dict[str, list[str]] = {}
    prefixes = load_code_prefixes(repo) if code_prefixes is None else list(code_prefixes)
    source_prefixes: list[str] = []
    for p in ("src", "lib", "app", *prefixes):
        norm = p.strip().lstrip("./").rstrip("/")
        if norm and norm not in source_prefixes:
            source_prefixes.append(norm)

    ts_workspaces = _collect_ts_workspaces(repo)
    ts_workspaces.sort(
        key=lambda p: (
            0 if p == repo else len(p.relative_to(repo).parts),
            p.relative_to(repo).as_posix(),
        ),
        reverse=True,
    )
    claimed: set[str] = set()

    for ws in ts_workspaces:
        ws_rel = ws.relative_to(repo).as_posix()
        prefix = "" if ws_rel == "." else f"{ws_rel}/"
        ws_changed: list[str] = []
        for f in changed:
            if f in claimed:
                continue
            if prefix and not f.startswith(prefix):
                continue
            rel_in_ws = f if not prefix else f.removeprefix(prefix)
            if not rel_in_ws.endswith(_TS_CODE_EXTS):
                continue
            if any(part in _TS_SKIP_DIRS for part in pathlib.PurePosixPath(rel_in_ws).parts):
                continue
            if _is_ts_test_file(rel_in_ws) or any(
                rel_in_ws == sp or rel_in_ws.startswith(f"{sp}/")
                for sp in source_prefixes
            ):
                ws_changed.append(rel_in_ws)
                claimed.add(f)

        if not ws_changed:
            continue

        dependents: dict[str, set[str]] = {}
        for code_file in _iter_ws_code_files(ws):
            rel = code_file.relative_to(ws).as_posix()
            text = code_file.read_text(encoding="utf-8", errors="ignore")
            for m in _TS_SPECIFIER_RE.finditer(text):
                target = _resolve_ts_specifier(m.group(1), code_file, ws)
                if target and target != rel:
                    dependents.setdefault(target, set()).add(rel)

        matched: set[str] = set()
        queue: collections.deque[tuple[str, int]] = collections.deque(
            (src, 0) for src in ws_changed
        )
        seen = set(ws_changed)
        while queue:
            cur, depth = queue.popleft()
            if _is_ts_test_file(cur):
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
    return dict(sorted(results.items()))


def discover_go_targets(repo_root: pathlib.Path, changed: list[str]) -> list[str]:
    """Map changed Go files to package targets with `*_test.go`, or `['./...']`."""
    if any(pathlib.PurePosixPath(f).name in {"go.mod", "go.sum"} for f in changed):
        return ["./..."]
    targets: set[str] = set()
    for rel in changed:
        posix = pathlib.PurePosixPath(rel)
        if not rel.endswith(".go") or "vendor" in posix.parts:
            continue
        pkg_rel = posix.parent
        pkg_dir = repo_root if str(pkg_rel) == "." else repo_root / pkg_rel
        if pkg_dir.is_dir() and any(pkg_dir.glob("*_test.go")):
            targets.add("./" if str(pkg_rel) == "." else f"./{pkg_rel.as_posix()}")
    return sorted(targets)


def _parse_cargo_manifest(cargo_path: pathlib.Path) -> tuple[str | None, bool]:
    """Return `(package_name, has_workspace_section)` parsed strictly by TOML section."""
    try:
        text = cargo_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None, False
    in_package = False
    has_workspace = False
    pkg_name: str | None = None
    for raw in text.splitlines():
        sec = _CARGO_SECTION_RE.match(raw)
        if sec:
            section = sec.group(1).strip()
            in_package = section == "package"
            if section == "workspace" or section.startswith("workspace."):
                has_workspace = True
            continue
        if in_package and pkg_name is None:
            nm = _CARGO_NAME_RE.match(raw)
            if nm:
                pkg_name = nm.group(1) or nm.group(2)
    return pkg_name, has_workspace


def discover_rust_targets(repo_root: pathlib.Path, changed: list[str]) -> list[str]:
    """Map changed Rust files / `Cargo.toml` manifests to crate names or `['--workspace']`."""
    if any(pathlib.PurePosixPath(f).name == "Cargo.lock" for f in changed):
        return ["--workspace"]

    repo_resolved = repo_root.resolve()
    crates: set[str] = set()
    for rel in changed:
        posix = pathlib.PurePosixPath(rel)
        is_manifest = posix.name == "Cargo.toml"
        if not (rel.endswith(".rs") or is_manifest):
            continue
        start_dir = (repo_resolved / posix.parent).resolve()
        cur = start_dir
        while True:
            manifest = cur / "Cargo.toml"
            if manifest.is_file():
                pkg_name, has_workspace = _parse_cargo_manifest(manifest)
                if (is_manifest and cur == start_dir and has_workspace) or (
                    has_workspace and pkg_name is None
                ):
                    return ["--workspace"]
                if pkg_name:
                    crates.add(pkg_name)
                    break
            if cur == repo_resolved or repo_resolved not in cur.parents:
                break
            cur = cur.parent
    return sorted(crates)


def _python_unittest_targets(repo_root: pathlib.Path, py_tests: list[str]) -> list[str]:
    targets: list[str] = []
    for rel in py_tests:
        path = repo_root / rel
        if path.is_dir():
            for pat in ("test_*.py", "*_test.py"):
                for tf in sorted(path.rglob(pat)):
                    tf_rel = tf.relative_to(repo_root).as_posix()
                    parts = tf_rel[:-3].split("/")
                    if all(seg.isidentifier() for seg in parts):
                        targets.append(".".join(parts))
                    else:
                        targets.append(tf_rel)
        elif rel.endswith(".py"):
            parts = rel[:-3].split("/")
            if all(seg.isidentifier() for seg in parts):
                targets.append(".".join(parts))
            else:
                targets.append(rel)
        else:
            targets.append(rel)
    return targets


def _select_python_runner(
    repo_root: pathlib.Path, py_tests: list[str]
) -> list[str] | None:
    if shutil.which("uv") and (
        (repo_root / "pyproject.toml").is_file() or (repo_root / ".venv").is_dir()
    ):
        has_venv_pytest = (repo_root / ".venv" / "bin" / "pytest").is_file()
        if not has_venv_pytest:
            probe = subprocess.run(
                ["uv", "run", "--no-sync", "pytest", "--version"],
                cwd=repo_root,
                capture_output=True,
                text=True,
            )
            has_venv_pytest = probe.returncode == 0
        if has_venv_pytest:
            return ["uv", "run", "pytest", "-q", *py_tests]

    if shutil.which("pytest"):
        return ["pytest", "-q", *py_tests]

    unittest_targets = _python_unittest_targets(repo_root, py_tests)
    if not unittest_targets:
        return None
    print(
        "[fallback] pytest unavailable; using python3 -m unittest",
        file=sys.stderr,
    )
    return [sys.executable, "-m", "unittest", *unittest_targets]


def run_affected(
    repo_root: pathlib.Path,
    py_tests: list[str],
    ts_matches: dict[str, list[str]],
    go_targets: list[str],
    rust_targets: list[str],
    quiet_stdout: bool = False,
) -> int:
    exit_code = 0
    sub_stdout = sys.stderr if quiet_stdout else None

    if py_tests:
        cmd = _select_python_runner(repo_root, py_tests)
        if cmd is not None:
            res = subprocess.run(cmd, cwd=repo_root, stdout=sub_stdout)
            if res.returncode != 0:
                exit_code = 1

    for ws, tests in sorted(ts_matches.items()):
        ws_dir = repo_root if ws == "." else repo_root / ws
        local_vitest = ws_dir / "node_modules" / ".bin" / "vitest"
        if local_vitest.is_file():
            ts_cmd = [str(local_vitest), "run", *tests]
        elif shutil.which("npx"):
            ts_cmd = ["npx", "vitest", "run", *tests]
        else:
            continue
        res = subprocess.run(ts_cmd, cwd=ws_dir, stdout=sub_stdout)
        if res.returncode != 0:
            exit_code = 1

    if go_targets and shutil.which("go"):
        res = subprocess.run(["go", "test", *go_targets], cwd=repo_root, stdout=sub_stdout)
        if res.returncode != 0:
            exit_code = 1

    if rust_targets and shutil.which("cargo"):
        if "--workspace" in rust_targets:
            res = subprocess.run(
                ["cargo", "test", "--workspace"], cwd=repo_root, stdout=sub_stdout
            )
            if res.returncode != 0:
                exit_code = 1
        else:
            for crate in rust_targets:
                res = subprocess.run(
                    ["cargo", "test", "-p", crate], cwd=repo_root, stdout=sub_stdout
                )
                if res.returncode != 0:
                    exit_code = 1

    return exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Discover and run AST-resolved affected tests.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument("--base", default=None, help="Base git ref")
    parser.add_argument("--working-tree", action="store_true", help="Include uncommitted changes")
    parser.add_argument("--staged", action="store_true", help="Inspect staged diff only")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without executing")
    parser.add_argument("--run", action="store_true", help="Execute affected tests (default)")
    parser.add_argument("--json", action="store_true", help="Emit JSON summary to stdout")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    base = args.base or resolve_base_ref(repo)
    changed = collect_changed_files(base, repo, args.working_tree, staged=args.staged)
    changed_lines = collect_changed_lines(base, repo, args.working_tree, staged=args.staged)

    code_prefixes = load_code_prefixes(repo)
    symbols, py_tests, broad_py = discover_python_tests(
        repo, changed, changed_lines, src_dirs=code_prefixes
    )
    ts_matches = discover_ts_tests(repo, changed, code_prefixes=code_prefixes)
    go_targets = discover_go_targets(repo, changed)
    rust_targets = discover_rust_targets(repo, changed)

    ts_flat = sorted(
        tests_item
        for ws, tests in ts_matches.items()
        for tests_item in ([t if ws == "." else f"{ws}/{t}" for t in tests])
    )
    broad = bool(broad_py or "./..." in go_targets or "--workspace" in rust_targets)

    if args.json:
        payload = {
            "python": py_tests,
            "typescript": ts_flat,
            "go": go_targets,
            "rust": rust_targets,
            "broad": broad,
        }
        print(json.dumps(payload, indent=2))
        if args.dry_run or (not py_tests and not ts_matches and not go_targets and not rust_targets):
            return 0
        return run_affected(
            repo, py_tests, ts_matches, go_targets, rust_targets, quiet_stdout=True
        )

    if not py_tests and not ts_matches and not go_targets and not rust_targets:
        print("check-affected-tests: no affected unit tests discovered")
        return 0

    print(f"check-affected-tests: base={base}, symbols={symbols}")
    if py_tests:
        print(f"  python ({'broad' if broad_py else 'targeted'}): {', '.join(py_tests)}")
    for ws, tests in sorted(ts_matches.items()):
        print(f"  ts[{ws}]: {', '.join(tests)}")
    if go_targets:
        print(f"  go: {', '.join(go_targets)}")
    if rust_targets:
        print(f"  rust: {', '.join(rust_targets)}")

    if args.dry_run:
        return 0

    return run_affected(repo, py_tests, ts_matches, go_targets, rust_targets)


if __name__ == "__main__":
    sys.exit(main())
