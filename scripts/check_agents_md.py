#!/usr/bin/env python3
"""Verify that claims in root agent directives and README.md still hold.

Checks:
1. Every repo-rooted path in backticks across root directive files and README.md exists on disk.
2. Claimed Python versions agree with `pyproject.toml` `requires-python`, and
   `[tool.ruff] target-version` / `[tool.mypy] python_version` agree with `requires-python`.
3. Required directive files are tracked in git with exact uppercase spelling
   (prevents macOS case-insensitivity bugs from breaking Linux CI).
4. Each primary directive stays below `WORD_CEILING` so deep knowledge lives in
   skills and post-mortems live in `docs/references/lessons.md`.
5. Thin harness adapters (`CLAUDE.md`, `DSH.md`) reference `AGENTS.md`, the single rulebook.

Exit codes: 0 clean, 1 claims no longer hold.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

try:
    import tomllib as _toml
except ImportError:  # Python < 3.11
    try:
        import tomli as _toml  # type: ignore[no-redef]
    except ImportError:
        _toml = None


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
DEFAULT_WORD_CEILING = 2500

PRIMARY_DIRECTIVES = ("AGENTS.md", "CLAUDE.md", "DSH.md")
# Thin harness adapters must defer to AGENTS.md, the single rulebook.
ADAPTER_DIRECTIVES = ("CLAUDE.md", "DSH.md")

_PATH = re.compile(
    r"`([A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)+/?"
    r"(?:\.(?:py|ts|tsx|js|json|yaml|yml|md|css|toml|sh|mdc))?)`"
)

_NOT_A_PATH = re.compile(
    r"""
      YYYY-MM-DD          # template date placeholder
    | \bNNN\b             # template sequence placeholder
    | ^https?:            # URLs
    | \*                  # globs
    | ^\.\.               # relative parent paths
    | ^@                  # npm scopes / aliases
    | ^<                  # angle-bracket placeholders
    | \[                  # bracket placeholders like [feature]
    | ^feat/              # git branch examples
    | ^api/               # HTTP endpoint examples
    | ^origin/            # git remote refs
    | /\.env$             # gitignored local env files
    | /my-                # illustrative CLI examples
    | ^docs/intent/incident- # example incident filenames
    | ^docs/specs/00X-    # illustrative walkthrough placeholders
    | ^docs/plans/00X-
    | ^docs/intent/00X-
    | ^docs/reviews/00X-
    | ^docs/intent/000-   # only validated if repo has it; real files resolve
    | ^\.sdlc/\.backup/   # gitignored updater snapshots created lazily
    | ^evals/last-results\.json$  # gitignored eval run output written lazily
    """,
    re.X,
)


def python_floor(spec: str) -> tuple[str, str] | None:
    """Return the `(major, minor)` lower bound from a PEP 440 `requires-python` specifier."""
    for clause in spec.split(","):
        found = re.match(r"\s*(?:>=|~=|==)\s*(\d+)\.(\d+)", clause)
        if found:
            return found.group(1), found.group(2)
    return None


def claimed_python_versions(text: str) -> set[str]:
    return set(re.findall(r"Python\s+(\d+\.\d+)", text))


_TOML_TABLE = re.compile(r"^\[([A-Za-z0-9_.-]+)\]\s*(#.*)?$")
_TOML_ARRAY_TABLE = re.compile(r"^\[\[.*\]\]")
_TOML_OTHER_TABLE = re.compile(r"^\[[^\[\]]*\]\s*(#.*)?$")
_TOML_STRING_KEY = re.compile(r"""^([A-Za-z0-9_-]+)\s*=\s*("([^"\\]*)"|'([^']*)')\s*(#.*)?$""")


def _parse_toml_subset(text: str) -> dict:
    """Parse the TOML subset needed for version pins when no TOML library is available.

    Supports `[table.path]` headers and single-line string values. Array tables
    (`[[...]]`) and headers outside the simple subset have their keys ignored, as do
    arrays, numbers, booleans, inline tables, and multi-line values.
    """
    root: dict = {}
    current: dict | None = root
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if _TOML_ARRAY_TABLE.match(line):
            current = None
            continue
        table = _TOML_TABLE.match(line)
        if table:
            node: dict | None = root
            for part in table.group(1).split("."):
                child = node.setdefault(part, {}) if node is not None else None
                node = child if isinstance(child, dict) else None
            current = node
            continue
        if _TOML_OTHER_TABLE.match(line):
            current = None
            continue
        if current is None:
            continue
        pair = _TOML_STRING_KEY.match(line)
        if pair:
            current[pair.group(1)] = pair.group(3) if pair.group(3) is not None else pair.group(4)
    return root


def _load_toml(text: str) -> dict:
    if _toml is not None:
        return _toml.loads(text)
    return _parse_toml_subset(text)


def check_pyproject_pins(repo: pathlib.Path) -> tuple[str | None, list[str]]:
    toml_path = repo / "pyproject.toml"
    if not toml_path.is_file():
        return None, []
    data = _load_toml(toml_path.read_text(encoding="utf-8"))
    spec = data.get("project", {}).get("requires-python", "")
    if not spec:
        return None, []
    floor = python_floor(spec)
    if floor is None:
        return None, [f"pyproject.toml: cannot parse lower bound from requires-python {spec!r}"]
    major, minor = floor
    version = f"{major}.{minor}"
    problems: list[str] = []
    tools = data.get("tool", {})

    ruff_target = tools.get("ruff", {}).get("target-version")
    if ruff_target is not None and ruff_target != f"py{major}{minor}":
        problems.append(
            f"pyproject.toml: requires-python is {version} but "
            f'[tool.ruff] target-version is "{ruff_target}", expected "py{major}{minor}"'
        )

    mypy_ver = tools.get("mypy", {}).get("python_version")
    if mypy_ver is not None and mypy_ver != version:
        problems.append(
            f"pyproject.toml: requires-python is {version} but "
            f'[tool.mypy] python_version is "{mypy_ver}", expected "{version}"'
        )
    return version, problems


def check_case_tracked_directives(
    repo: pathlib.Path, required: tuple[str, ...]
) -> list[str]:
    ls = subprocess.run(
        ["git", "ls-files", "-s", "--", *required],
        capture_output=True,
        text=True,
        cwd=repo,
    )
    if ls.returncode != 0:
        return []
    tracked = set()
    for row in ls.stdout.splitlines():
        _, _, path = row.partition("\t")
        if path:
            tracked.add(path.strip())
    if not tracked:
        # Uncommitted fresh scaffold; verify exact case on filesystem instead.
        actual = {child.name for child in repo.iterdir()}
        return [
            f"{name}: missing with exact case on disk"
            for name in required
            if (repo / name).exists() and name not in actual
        ]
    problems: list[str] = []
    for name in required:
        if (repo / name).exists() and name not in tracked:
            problems.append(
                f"{name}: exists on disk but is not tracked in git with exact case "
                "(case-insensitive filesystems hide broken Linux/CI lookups)"
            )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify root directives and README.md claims.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument(
        "--word-ceiling",
        type=int,
        default=DEFAULT_WORD_CEILING,
        help="Maximum words allowed per primary directive file",
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    problems: list[str] = []
    top_level = {child.name for child in repo.iterdir() if child.is_dir()}

    files_to_check = [name for name in (*PRIMARY_DIRECTIVES, "README.md") if (repo / name).is_file()]
    if not files_to_check:
        print("check-agents-md: no directive or README.md files found")
        return 1

    expected_py, pin_problems = check_pyproject_pins(repo)
    problems.extend(pin_problems)

    checked_paths = 0
    for name in files_to_check:
        text = (repo / name).read_text(encoding="utf-8")
        # 1. Backticked repo-rooted paths resolve
        for match in sorted(set(_PATH.findall(text))):
            if _NOT_A_PATH.search(match):
                continue
            head = match.split("/", 1)[0]
            if head not in top_level:
                continue
            checked_paths += 1
            if not (repo / match).exists():
                problems.append(f"{name}: cites `{match}`, which does not exist")

        # 2. Claimed Python versions agree with pyproject.toml
        if expected_py:
            for claimed in sorted(claimed_python_versions(text)):
                if claimed != expected_py:
                    problems.append(
                        f"{name}: claims Python {claimed}, but pyproject.toml requires {expected_py}"
                    )

        # 3. Word ceiling on primary directives
        if name in PRIMARY_DIRECTIVES:
            words = len(text.split())
            if words > args.word_ceiling:
                problems.append(
                    f"{name}: {words} words exceeds ceiling of {args.word_ceiling}. "
                    "Move deep invariants to skills and post-mortems to docs/references/lessons.md."
                )

        # 4. Thin adapters defer to AGENTS.md instead of duplicating rules
        if name in ADAPTER_DIRECTIVES and (repo / "AGENTS.md").is_file() and "AGENTS.md" not in text:
            problems.append(
                f"{name}: must reference AGENTS.md (single rulebook); keep only harness-specific notes here"
            )

    # 5. Exact case tracking in git
    problems.extend(check_case_tracked_directives(repo, PRIMARY_DIRECTIVES))

    if problems:
        print(f"check-agents-md: {len(problems)} problem(s)\n")
        for problem in problems:
            print(f"  {problem}")
        return 1

    py_label = f"Python {expected_py}" if expected_py else "no pyproject.toml"
    print(
        f"check-agents-md: {len(files_to_check)} files checked, {checked_paths} paths resolve, "
        f"{py_label} consistent, exact case verified"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
