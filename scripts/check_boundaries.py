#!/usr/bin/env python3
"""Config-driven Python AST architectural boundary ratchet (`boundaries.json`).

Prevents upward or cross-layer imports declared forbidden in `boundaries.json`,
with an optional monotonic `allowlist` (`{"rel/path.py": {"forbidden.prefix": count}}`)
so legacy debt can shrink and never grow.

Pure Python 3.14 stdlib. Exit codes: 0 clean, 1 boundary violation(s) found.
"""

from __future__ import annotations

import argparse
import ast
import collections
import dataclasses
import json
import pathlib
import sys
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)


@dataclasses.dataclass(frozen=True, order=True)
class Violation:
    rule: str
    rel_path: str
    lineno: int
    target: str
    matched_prefix: str


def _resolve_relative_import(rel_path: str, module: str | None, level: int) -> str | None:
    if level == 0:
        return module
    parts = list(pathlib.PurePosixPath(rel_path).parts)
    pkg_parts = parts[:-1]
    ascend = level - 1
    if ascend > len(pkg_parts):
        return module
    base_parts = pkg_parts[: len(pkg_parts) - ascend]
    if module:
        return ".".join([*base_parts, module])
    return ".".join(base_parts) if base_parts else None


def _match_prefix(mod_name: str, prefixes: tuple[str, ...]) -> str | None:
    for prefix in prefixes:
        if mod_name == prefix or mod_name.startswith(f"{prefix}."):
            return prefix
    return None


def scan_rule(repo: pathlib.Path, rule: dict[str, Any]) -> list[Violation]:
    name = str(rule.get("name") or "unnamed")
    roots = tuple(str(r) for r in (rule.get("source_roots") or []))
    forbidden = tuple(str(p) for p in (rule.get("forbidden_prefixes") or []))
    violations: list[Violation] = []
    seen: set[str] = set()

    for rel_root in roots:
        root_path = repo / rel_root
        if not root_path.exists():
            continue
        py_files = [root_path] if root_path.is_file() else sorted(root_path.rglob("*.py"))
        for py_file in py_files:
            rel_posix = py_file.relative_to(repo).as_posix()
            if rel_posix in seen:
                continue
            seen.add(rel_posix)
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel_posix)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        hit = _match_prefix(alias.name, forbidden)
                        if hit:
                            violations.append(
                                Violation(name, rel_posix, node.lineno, alias.name, hit)
                            )
                elif isinstance(node, ast.ImportFrom):
                    resolved = _resolve_relative_import(rel_posix, node.module, node.level)
                    if resolved:
                        hit = _match_prefix(resolved, forbidden)
                        if hit:
                            violations.append(
                                Violation(name, rel_posix, node.lineno, resolved, hit)
                            )
                        else:
                            for alias in node.names:
                                candidate = f"{resolved}.{alias.name}"
                                sub_hit = _match_prefix(candidate, forbidden)
                                if sub_hit:
                                    violations.append(
                                        Violation(name, rel_posix, node.lineno, candidate, sub_hit)
                                    )
    return sorted(violations)


def _valid_allowlist(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    for rel_path, prefixes in value.items():
        if not isinstance(rel_path, str) or not isinstance(prefixes, dict):
            return False
        for prefix, count in prefixes.items():
            if not isinstance(prefix, str) or isinstance(count, bool) or not isinstance(count, int):
                return False
            if count < 0:
                return False
    return True


def _load_config(
    cfg_path: pathlib.Path, config_rel: str
) -> tuple[list[dict[str, Any]], dict[str, dict[str, int]]] | str:
    """Return `(rules, allowlist)`, or a single-line schema error message."""
    prefix = f"check-boundaries: invalid {config_rel}:"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return f"{prefix} not valid JSON ({exc})"
    if not isinstance(cfg, dict):
        return f"{prefix} top level must be a JSON object"

    rules = cfg.get("rules")
    if rules is None:
        rules = []
    if not isinstance(rules, list) or not all(isinstance(rule, dict) for rule in rules):
        return f'{prefix} "rules" must be a JSON array of objects'

    allowlist = cfg.get("allowlist")
    if allowlist is None or allowlist == []:
        allowlist = {}
    if not _valid_allowlist(allowlist):
        return (
            f'{prefix} "allowlist" must be a JSON object '
            '{"rel/path.py": {"forbidden.prefix": <non-negative int>}}'
        )
    return rules, allowlist


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check Python AST architectural boundaries.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument("--config", default=None, help="Relative path to config JSON")
    parser.add_argument("--check", action="store_true", help="Exit 1 on violations (default)")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    if args.config:
        config_rel = args.config
    elif (repo / ".sdlc" / "boundaries.json").is_file():
        config_rel = ".sdlc/boundaries.json"
    else:
        config_rel = "boundaries.json"
    cfg_path = repo / config_rel
    if not cfg_path.is_file():
        print(f"check-boundaries: {config_rel} not found (skipping)")
        return 0

    loaded = _load_config(cfg_path, config_rel)
    if isinstance(loaded, str):
        print(loaded)
        return 1
    rules, allowlist = loaded

    all_violations: list[Violation] = []
    for rule in rules:
        all_violations.extend(scan_rule(repo, rule))

    counts: dict[tuple[str, str], int] = collections.Counter(
        (v.rel_path, v.matched_prefix) for v in all_violations
    )
    failures: list[Violation] = []
    for v in all_violations:
        allowed = int((allowlist.get(v.rel_path) or {}).get(v.matched_prefix, 0))
        if counts[(v.rel_path, v.matched_prefix)] > allowed:
            failures.append(v)

    if failures:
        print(f"check-boundaries: {len(failures)} forbidden import violation(s)\n")
        for v in failures:
            print(f"  [{v.rule}] {v.rel_path}:{v.lineno} imports `{v.target}` (forbids `{v.matched_prefix}`)")
        return 1

    print(
        f"check-boundaries: {len(rules)} rule(s) verified, "
        f"{len(all_violations)} allowlisted legacy import(s), 0 new violations"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
