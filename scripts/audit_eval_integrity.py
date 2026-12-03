#!/usr/bin/env python3
"""Opt-in AI eval dataset SHA-256 lock, anti-contamination, and saturation audit.

Driven by `evals/manifest.json` (pure Python 3.14 stdlib):
1. Dataset SHA-256 lock: verifies every listed eval dataset matches its pinned digest.
   Use `--update-manifest` to explicitly record intentional dataset updates.
2. Anti-contamination: scans configured `scan_dirs` for held-out benchmark tokens so
   held-out test cases never leak into prompts, skills, or source code.
3. Saturation detection: checks optional `results_file` for sustained ceiling scores.

Exit codes:
  0  all integrity checks passed (or opt-in manifest absent)
  1  dataset drift, held-out contamination, or strict saturation detected
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import sys
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO_DEFAULT = _resolve_repo_root(__file__)
SKIP_DIRS = frozenset({".git", ".venv", ".uv_cache", "__pycache__", "node_modules", ".pytest_cache"})


def sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _iter_text_files(repo: pathlib.Path, scan_dirs: list[str]) -> list[pathlib.Path]:
    found: list[pathlib.Path] = []
    for rel in scan_dirs:
        target = repo / rel
        if target.is_file():
            found.append(target)
        elif target.is_dir():
            for root, dirs, names in os.walk(target):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                root_path = pathlib.Path(root)
                for name in sorted(names):
                    full = root_path / name
                    if full.is_file():
                        found.append(full)
    return found


def check_dataset_locks(repo: pathlib.Path, manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for entry in manifest.get("datasets") or []:
        rel = str(entry.get("path") or "")
        expected = str(entry.get("sha256") or "")
        full = repo / rel
        if not full.is_file():
            errors.append(f"dataset missing: `{rel}`")
            continue
        actual = sha256_file(full)
        if actual != expected:
            errors.append(
                f"dataset sha256 drift in `{rel}`: expected {expected[:12]}, got {actual[:12]} "
                "(run `python3 scripts/audit_eval_integrity.py --update-manifest` if intentional)"
            )
    return errors


def update_manifest_digests(repo: pathlib.Path, manifest_path: pathlib.Path) -> int:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    updated = 0
    for entry in manifest.get("datasets") or []:
        rel = str(entry.get("path") or "")
        full = repo / rel
        if not full.is_file():
            print(f"audit-eval-integrity: cannot hash missing dataset `{rel}`", file=sys.stderr)
            return 1
        entry["sha256"] = sha256_file(full)
        updated += 1
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"audit-eval-integrity: updated {updated} dataset SHA-256 digest(s) in {manifest_path.name}")
    return 0


def check_anti_contamination(repo: pathlib.Path, manifest: dict[str, Any]) -> list[str]:
    cfg = manifest.get("anti_contamination") or {}
    scan_dirs = [str(d) for d in (cfg.get("scan_dirs") or [])]
    tokens = [str(t) for t in (cfg.get("forbidden_tokens") or []) if str(t).strip()]
    if not scan_dirs or not tokens:
        return []

    errors: list[str] = []
    for path in _iter_text_files(repo, scan_dirs):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rel = path.relative_to(repo).as_posix()
        for lineno, line in enumerate(text.splitlines(), 1):
            for token in tokens:
                if token in line:
                    errors.append(
                        f"held-out contamination token `{token}` leaked into `{rel}:{lineno}`"
                    )
    return errors


def check_saturation(
    repo: pathlib.Path, manifest: dict[str, Any], *, strict: bool
) -> tuple[list[str], list[str]]:
    cfg = manifest.get("saturation") or {}
    results_rel = str(cfg.get("results_file") or "")
    if not results_rel:
        return [], []
    results_path = repo / results_rel
    if not results_path.is_file():
        return [], []

    try:
        data = json.loads(results_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"invalid saturation results file `{results_rel}`: {exc}"], []

    runs = data.get("runs") or []
    threshold = float(cfg.get("threshold_pass_rate", 1.0))
    min_runs = int(cfg.get("min_consecutive_runs", 3))
    fail_on_sat = strict or bool(cfg.get("fail_on_saturated", False))

    if len(runs) < min_runs or min_runs <= 0:
        return [], []

    recent = runs[-min_runs:]
    if all(float(r.get("pass_rate", 0.0)) >= threshold for r in recent if isinstance(r, dict)):
        msg = (
            f"eval suite saturated: last {min_runs} consecutive run(s) reached "
            f"pass_rate >= {threshold:.2f} in `{results_rel}`. Expand harder eval cases."
        )
        return ([msg], []) if fail_on_sat else ([], [msg])
    return [], []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit AI eval dataset SHA-256 locks, contamination, and saturation."
    )
    parser.add_argument("--repo", default=str(REPO_DEFAULT), help="Repository root directory")
    parser.add_argument(
        "--manifest", default="evals/manifest.json", help="Relative path to eval manifest"
    )
    parser.add_argument(
        "--update-manifest",
        action="store_true",
        help="Recompute and write dataset SHA-256 digests into manifest",
    )
    parser.add_argument(
        "--strict-saturation",
        action="store_true",
        help="Treat detected saturation as exit code 1 even if manifest fail_on_saturated is false",
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    manifest_path = repo / args.manifest
    if not manifest_path.is_file():
        print(f"audit-eval-integrity: `{args.manifest}` not present (opt-in disabled).")
        return 0

    if args.update_manifest:
        return update_manifest_digests(repo, manifest_path)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    errors.extend(check_dataset_locks(repo, manifest))
    errors.extend(check_anti_contamination(repo, manifest))
    sat_errors, sat_warnings = check_saturation(repo, manifest, strict=args.strict_saturation)
    errors.extend(sat_errors)

    for warn in sat_warnings:
        print(f"audit-eval-integrity: WARNING: {warn}")

    if errors:
        print("audit-eval-integrity: FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    dataset_count = len(manifest.get("datasets") or [])
    token_count = len((manifest.get("anti_contamination") or {}).get("forbidden_tokens") or [])
    print(
        f"audit-eval-integrity: {dataset_count} dataset SHA-256 lock(s) verified, "
        f"{token_count} held-out token(s) clean, saturation check passed"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
