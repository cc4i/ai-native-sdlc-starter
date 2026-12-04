#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent


def run_eval_case(eval_case: dict, root: Path) -> tuple[bool, list[str]]:
    templates_dir = root / "docs" / "templates"
    if not templates_dir.exists():
        templates_dir = root / "templates"

    eval_id = str(eval_case.get("id", ""))
    if "intent" in eval_id:
        target = templates_dir / "intent.template.md"
    elif "spec" in eval_id:
        target = templates_dir / "spec.template.md"
    elif "plan" in eval_id:
        target = templates_dir / "plan.template.md"
    else:
        target = root / "AGENTS.md"

    if not target.exists():
        return False, [f"Missing {target.name}"]

    content = target.read_text(encoding="utf-8").lower()
    missing = [sec for sec in eval_case.get("required_sections", []) if sec.lower() not in content]
    return len(missing) == 0, [f"Missing section: {s}" for s in missing]


def main() -> None:
    config_file = root_dir / "evals" / "eval-config.json"
    if not config_file.exists():
        print("❌ Error: evals/eval-config.json not found.")
        sys.exit(1)

    with open(config_file, "r", encoding="utf-8") as f:
        config = json.load(f)

    evals = config.get("evals", [])
    print("==================================================")
    print("🤖 [AI Evals] Running Continuous Evaluation Suite...")
    print("==================================================")

    passed = 0
    failed = 0
    for idx, case in enumerate(evals, 1):
        name = case.get("name", case.get("id"))
        ok, errors = run_eval_case(case, root_dir)
        if ok:
            print(f"  [{idx}/{len(evals)}] PASS: {name}")
            passed += 1
        else:
            print(f"  [{idx}/{len(evals)}] FAIL: {name} ({'; '.join(errors)})")
            failed += 1

    print("==================================================")
    print(f"📊 Summary: {passed} Passed, {failed} Failed.")
    print("==================================================")
    if failed > 0:
        sys.exit(1)

    manifest_file = root_dir / "evals" / "manifest.json"
    if manifest_file.is_file() and "--skip-integrity" not in sys.argv:
        for script_name in (
            "audit_eval_integrity.py",
            "validate_eval_graders.py",
        ):
            script_path = root_dir / ".sdlc" / "scripts" / script_name
            if not script_path.is_file():
                script_path = root_dir / "scripts" / script_name
            if script_path.is_file():
                res = subprocess.run(
                    [sys.executable, str(script_path), "--repo", str(root_dir)],
                    cwd=root_dir,
                    capture_output=True,
                    text=True,
                )
                if res.stdout.strip():
                    print(res.stdout.strip())
                if res.returncode != 0:
                    if res.stderr.strip():
                        print(res.stderr.strip(), file=sys.stderr)
                    sys.exit(res.returncode)

    sys.exit(0)


if __name__ == "__main__":
    main()
