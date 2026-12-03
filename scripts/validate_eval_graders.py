#!/usr/bin/env python3
"""Opt-in AI eval grader meta-validation gate (reference cases + planted-fault mutants).

Loads `run_eval_case(eval_case, root_dir)` from the grader module declared in
`evals/manifest.json` and verifies:
1. 100% pass rate on `grader_validation.reference_cases` (no false rejections).
2. 100% catch rate on `grader_validation.planted_fault_mutants` (every intentionally
   broken mutant MUST fail the grader; a weakened rubber-stamp grader fails exit 1).

Pure Python 3.14 stdlib. Exit 0 if sound, 1 if reference fails or mutant escapes.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys
from collections.abc import Callable
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO_DEFAULT = _resolve_repo_root(__file__)


def _load_grader_callable(
    repo: pathlib.Path, module_rel: str
) -> Callable[[dict[str, Any], pathlib.Path], tuple[bool, list[str]]]:
    module_path = repo / module_rel
    if not module_path.is_file():
        raise FileNotFoundError(f"Grader module not found: {module_path}")

    repo_str = str(repo)
    inserted = False
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
        inserted = True
    try:
        spec = importlib.util.spec_from_file_location("_sdlc_eval_grader_under_test", module_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Unable to load Python module spec from {module_path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        if inserted and repo_str in sys.path:
            sys.path.remove(repo_str)

    fn = getattr(mod, "run_eval_case", None)
    if not callable(fn):
        raise AttributeError(f"{module_rel} does not expose callable `run_eval_case(case, root)`")
    return fn


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Meta-validate eval graders using reference cases and planted-fault mutants."
    )
    parser.add_argument("--repo", default=str(REPO_DEFAULT), help="Repository root directory")
    parser.add_argument(
        "--manifest", default="evals/manifest.json", help="Relative path to eval manifest"
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    manifest_path = repo / args.manifest
    if not manifest_path.is_file():
        print(f"validate-eval-graders: `{args.manifest}` not present (opt-in disabled).")
        return 0

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    gv = manifest.get("grader_validation") or {}
    module_rel = str(gv.get("module") or "evals/run_evals.py")
    ref_cases = list(gv.get("reference_cases") or [])
    mutants = list(gv.get("planted_fault_mutants") or [])

    if not ref_cases and not mutants:
        print("validate-eval-graders: no reference_cases or planted_fault_mutants configured.")
        return 0

    try:
        grader_fn = _load_grader_callable(repo, module_rel)
    except Exception as exc:
        print(f"validate-eval-graders: failed to load `{module_rel}`: {exc}", file=sys.stderr)
        return 1

    errors: list[str] = []

    for case in ref_cases:
        cid = str(case.get("id") or "unnamed-ref")
        passed, details = grader_fn(case, repo)
        if not passed:
            errors.append(f"reference case `{cid}` failed unexpectedly: {details}")

    for mutant in mutants:
        mid = str(mutant.get("id") or "unnamed-mutant")
        # Normalize `case_id` -> `id` if provided so static template graders route properly
        eval_payload = dict(mutant)
        if "case_id" in eval_payload:
            eval_payload["id"] = eval_payload["case_id"]
        passed, _ = grader_fn(eval_payload, repo)
        if passed:
            errors.append(
                f"planted-fault mutant `{mid}` ESCAPED grader (returned PASS instead of FAIL)"
            )

    if errors:
        print("validate-eval-graders: FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"validate-eval-graders: {len(ref_cases)}/{len(ref_cases)} reference case(s) passed, "
        f"{len(mutants)}/{len(mutants)} planted-fault mutant(s) caught (100% catch rate)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
