#!/usr/bin/env python3
"""
Continuous AI Evaluation Runner for AI-Native SDLC Starter.
Validates templates, directives, behavioral harnesses, and review agents.
Pure Python 3.9+ stdlib for static/behavioral runs; lazy ReviewAgent import for functional cases.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

root_dir = Path(__file__).resolve().parent.parent
MAX_PERSISTED_RUNS = 50


def load_eval_config(config_path: Path) -> dict[str, Any]:
    with open(config_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{config_path} must contain a JSON object")
    return data


def _resolve_helper_script(root: Path, script_name: str) -> Path | None:
    script_path = root / ".sdlc" / "scripts" / script_name
    if script_path.is_file():
        return script_path
    legacy_path = root / "scripts" / script_name
    if legacy_path.is_file():
        return legacy_path
    return None


def _load_guard_config(root: Path) -> dict[str, Any]:
    for candidate in (root / ".sdlc" / "guard.json", root / "sdlc-guard.json"):
        if candidate.is_file():
            try:
                loaded = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    return loaded
            except (OSError, json.JSONDecodeError):
                return {}
    return {}


def _resolve_eval_type(eval_case: dict[str, Any]) -> str:
    raw_type = eval_case.get("type")
    if isinstance(raw_type, str) and raw_type.strip():
        normalized = raw_type.strip().lower()
    else:
        mode = str(eval_case.get("mode") or "").strip().lower()
        normalized = mode if mode else "static"

    if normalized == "check_behavior":
        return "behavioral"
    if normalized == "check_file":
        return "static"
    return normalized


def _resolve_static_target(eval_case: dict[str, Any], root: Path) -> tuple[Path | None, list[str]]:
    explicit_target = eval_case.get("target")
    if isinstance(explicit_target, str) and explicit_target.strip():
        root_resolved = root.resolve()
        candidate = (root_resolved / explicit_target.strip()).resolve()
        try:
            candidate.relative_to(root_resolved)
        except ValueError:
            return None, [f"Target path escapes repository root: '{explicit_target}'"]
        return candidate, []

    templates_dir = root / "docs" / "templates"
    if not templates_dir.exists():
        templates_dir = root / "templates"

    eval_id = str(eval_case.get("id") or "")
    if "intent" in eval_id:
        return templates_dir / "intent.template.md", []
    if "spec" in eval_id:
        return templates_dir / "spec.template.md", []
    if "plan" in eval_id:
        return templates_dir / "plan.template.md", []
    return root / "AGENTS.md", []


def _run_static_eval(eval_case: dict[str, Any], root: Path) -> tuple[bool, list[str]]:
    errors: list[str] = []
    target_file, target_errs = _resolve_static_target(eval_case, root)
    if target_errs or target_file is None:
        return False, target_errs

    if not target_file.is_file():
        errors.append(f"Target file {target_file} not found")
        return False, errors

    content = target_file.read_text(encoding="utf-8")
    content_lower = content.lower()

    for section in eval_case.get("required_sections") or []:
        sec_str = str(section)
        if sec_str.lower() not in content_lower:
            errors.append(f"Missing required section: '{sec_str}' in {target_file.name}")

    raw_cs = eval_case.get("case_sensitive")
    case_sensitive = True if raw_cs is None else bool(raw_cs)
    haystack = content if case_sensitive else content_lower

    for token in eval_case.get("must_contain") or []:
        tok_str = str(token)
        needle = tok_str if case_sensitive else tok_str.lower()
        if needle not in haystack:
            errors.append(f"Missing required token (must_contain): '{tok_str}' in {target_file.name}")

    for token in eval_case.get("must_not_contain") or []:
        tok_str = str(token)
        needle = tok_str if case_sensitive else tok_str.lower()
        if needle in haystack:
            errors.append(f"Forbidden token found (must_not_contain): '{tok_str}' in {target_file.name}")

    return len(errors) == 0, errors


def _run_functional_eval(eval_case: dict[str, Any], root: Path) -> tuple[bool, list[str]]:
    errors: list[str] = []
    src_dir = root / "src"
    if src_dir.is_dir() and str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))

    try:
        from ai_sdlc.agent.review_agent import ReviewAgent
    except ImportError as exc:
        return False, [f"Functional eval requires ai_sdlc.agent.review_agent: {exc}"]

    agent = ReviewAgent()
    snippet = str(eval_case.get("input_snippet", ""))
    expected_verdict = str(eval_case.get("expected_verdict", "PASS"))
    report = agent.review_code(snippet, file_path="eval_snippet.py")
    if report.verdict.value != expected_verdict:
        errors.append(
            f"Expected verdict '{expected_verdict}', but got '{report.verdict.value}'"
        )
    return len(errors) == 0, errors


def _behavior_guard_blocking(root: Path) -> tuple[bool, list[str]]:
    guard_script = _resolve_helper_script(root, "agent_guard.py")
    if guard_script is None:
        return False, ["Missing helper script: agent_guard.py"]

    errors: list[str] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_repo = Path(tmpdir)
        (tmp_repo / "sdlc-guard.json").write_text(
            json.dumps(
                {
                    "code_prefixes": ["src/"],
                    "require_plan_before_code": True,
                    "require_design_confirm": True,
                    "enable_stop_gate": False,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (tmp_repo / "docs" / "specs").mkdir(parents=True)
        (tmp_repo / "docs" / "plans").mkdir(parents=True)
        (tmp_repo / "docs" / "intent").mkdir(parents=True)
        (tmp_repo / "docs" / "specs" / "2026-12-06-eval-guard-design.md").write_text(
            "---\nslug: eval-guard\nkind: spec\nstatus: draft\n---\n# Draft Spec\n",
            encoding="utf-8",
        )

        block_payload = json.dumps(
            {
                "tool_name": "Write",
                "tool_input": {
                    "file_path": str(tmp_repo / "src" / "app.py"),
                    "content": "print('blocked')\n",
                },
            }
        )
        blocked = subprocess.run(
            [sys.executable, str(guard_script), "--repo-root", str(tmp_repo)],
            cwd=tmp_repo,
            input=block_payload,
            capture_output=True,
            text=True,
        )
        if blocked.returncode != 2:
            errors.append(
                f"Expected agent_guard.py to exit 2 on unapproved code write, got {blocked.returncode}"
            )

        allow_payload = json.dumps(
            {
                "tool_name": "Write",
                "tool_input": {
                    "file_path": str(tmp_repo / "docs" / "intent" / "2026-12-06-eval-guard-intent.md"),
                    "content": "---\nslug: eval-guard\nkind: intent\nstatus: proposed\n---\n# Intent\n",
                },
            }
        )
        allowed = subprocess.run(
            [sys.executable, str(guard_script), "--repo-root", str(tmp_repo)],
            cwd=tmp_repo,
            input=allow_payload,
            capture_output=True,
            text=True,
        )
        if allowed.returncode != 0:
            errors.append(
                f"Expected agent_guard.py to allow valid intent write (exit 0), got {allowed.returncode}: {allowed.stderr.strip()}"
            )

    return len(errors) == 0, errors


def _behavior_control_bands_breach(root: Path) -> tuple[bool, list[str]]:
    bands_script = _resolve_helper_script(root, "check-control-bands.py")
    if bands_script is None:
        return False, ["Missing helper script: check-control-bands.py"]

    help_res = subprocess.run(
        [sys.executable, str(bands_script), "--help"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if not (
        help_res.returncode == 0
        and "--input" in help_res.stdout
        and "--draft-incident" in help_res.stdout
    ):
        custom_res = subprocess.run(
            [sys.executable, str(bands_script)],
            cwd=root,
            capture_output=True,
            text=True,
        )
        if custom_res.returncode != 0:
            detail = (custom_res.stderr or custom_res.stdout).strip()
            return False, [
                f"Custom check-control-bands.py failed (exit {custom_res.returncode}): {detail}"
            ]
        return True, []

    errors: list[str] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_repo = Path(tmpdir)
        bands_path = tmp_repo / "bands.yaml"
        bands_path.write_text(
            "\n".join(
                [
                    'version: "2.0.0"',
                    "defaults:",
                    "  baseline_days: 30",
                    "  min_baseline_points: 7",
                    "  sigma:",
                    "    log: 1.0",
                    "    diagnose: 2.0",
                    "    act: 3.0",
                    "  min_absolute_change:",
                    "    enabled: true",
                    "    percent: 10",
                    "metrics:",
                    "  - name: test_failure_count",
                    '    description: "CI test failures"',
                    '    source: "ci/test-metrics.json"',
                    '    unit: "count"',
                    '    direction: "upper"',
                    '    severity: "high"',
                    '    action_on_act: "draft_intent"',
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        breach_path = tmp_repo / "breach.json"
        breach_path.write_text(
            json.dumps(
                {
                    "test_failure_count": {
                        "baseline": [10.0, 11.0, 9.0, 10.0, 11.0, 9.0, 10.0],
                        "current": 50.0,
                    }
                }
            ),
            encoding="utf-8",
        )
        nominal_path = tmp_repo / "nominal.json"
        nominal_path.write_text(
            json.dumps(
                {
                    "test_failure_count": {
                        "baseline": [10.0, 11.0, 9.0, 10.0, 11.0, 9.0, 10.0],
                        "current": 10.0,
                    }
                }
            ),
            encoding="utf-8",
        )
        out_dir = tmp_repo / "docs" / "intent"

        run1 = subprocess.run(
            [
                sys.executable,
                str(bands_script),
                "--repo-root",
                str(tmp_repo),
                "--config",
                str(bands_path),
                "--input",
                str(breach_path),
                "--draft-incident",
                "--output-dir",
                str(out_dir),
            ],
            cwd=tmp_repo,
            capture_output=True,
            text=True,
        )
        if run1.returncode != 1:
            errors.append(f"Expected Tier.ACT breach to exit 1, got {run1.returncode}: {run1.stderr.strip()}")
            return False, errors

        first_drafts = sorted(out_dir.glob("*-intent.md")) if out_dir.is_dir() else []
        if len(first_drafts) != 1:
            errors.append(f"Expected 1 drafted incident intent on breach, found {len(first_drafts)}")
            return False, errors

        first_text = first_drafts[0].read_text(encoding="utf-8")
        if "status: proposed" not in first_text:
            errors.append(f"Drafted incident intent {first_drafts[0].name} missing 'status: proposed'")

        run2 = subprocess.run(
            [
                sys.executable,
                str(bands_script),
                "--repo-root",
                str(tmp_repo),
                "--config",
                str(bands_path),
                "--input",
                str(breach_path),
                "--draft-incident",
                "--output-dir",
                str(out_dir),
            ],
            cwd=tmp_repo,
            capture_output=True,
            text=True,
        )
        if run2.returncode != 1:
            errors.append(f"Expected second Tier.ACT breach to exit 1, got {run2.returncode}")

        second_drafts = sorted(out_dir.glob("*-intent.md"))
        if len(second_drafts) != 2:
            errors.append(f"Expected 2 non-clobbering incident drafts after second breach, found {len(second_drafts)}")
        elif first_drafts[0].read_text(encoding="utf-8") != first_text:
            errors.append("Second --draft-incident run overwrote the existing incident draft")
        elif not any("-2-intent.md" in p.name for p in second_drafts):
            errors.append("Expected collision-avoidance '-2-intent.md' suffix on second breach draft")

        run3 = subprocess.run(
            [
                sys.executable,
                str(bands_script),
                "--repo-root",
                str(tmp_repo),
                "--config",
                str(bands_path),
                "--input",
                str(nominal_path),
                "--draft-incident",
                "--output-dir",
                str(out_dir),
            ],
            cwd=tmp_repo,
            capture_output=True,
            text=True,
        )
        if run3.returncode != 0:
            errors.append(f"Expected nominal control-band series to exit 0, got {run3.returncode}: {run3.stderr.strip()}")
        if len(sorted(out_dir.glob("*-intent.md"))) != 2:
            errors.append("Nominal control-band run unexpectedly wrote a new incident draft")

    return len(errors) == 0, errors


def _behavior_live_receipt_ttl_and_key(root: Path) -> tuple[bool, list[str]]:
    receipt_script = _resolve_helper_script(root, "verify_live_receipt.py")
    if receipt_script is None:
        guard_cfg = _load_guard_config(root)
        if bool(guard_cfg.get("enable_live_receipt_gate", False)):
            return False, ["Missing helper script: verify_live_receipt.py while enable_live_receipt_gate is true"]
        return True, []

    errors: list[str] = []
    env = os.environ.copy()
    for var in ("SDLC_LIVE_RECEIPT_KEY", "SDLC_LIVE_RECEIPT_KEY_FILE", "LIVE_ALLOW_SIMULATED_FALLBACK"):
        env.pop(var, None)
    env.setdefault("GIT_AUTHOR_NAME", "SDLC Eval")
    env.setdefault("GIT_AUTHOR_EMAIL", "eval@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "SDLC Eval")
    env.setdefault("GIT_COMMITTER_EMAIL", "eval@example.com")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_base = Path(tmpdir)
        tmp_repo = tmp_base / "repo"
        tmp_repo.mkdir()
        (tmp_repo / "src").mkdir()
        (tmp_repo / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
        (tmp_repo / "live-suites.json").write_text(
            json.dumps(
                {
                    "schema_version": 2,
                    "receipt_path": ".playwright-mcp/live-verification-receipt.json",
                    "secret_file": ".git/sdlc-live-receipt.key",
                    "max_age_hours": 24,
                    "default_timeout_seconds": 30,
                    "suites": {
                        "smoke": {
                            "command": [sys.executable, "-c", "print('ok')"],
                            "dependency_globs": ["src/*.py"],
                            "required_for_ship": True,
                        }
                    },
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "init", "-q"], cwd=tmp_repo, env=env, check=True)
        subprocess.run(["git", "add", "--", "src/app.py", "live-suites.json"], cwd=tmp_repo, env=env, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=tmp_repo, env=env, check=True)

        mint = subprocess.run(
            [sys.executable, str(receipt_script), "--repo-root", str(tmp_repo), "--mint"],
            cwd=tmp_repo,
            env=env,
            capture_output=True,
            text=True,
        )
        if mint.returncode != 0:
            errors.append(f"--mint failed (exit {mint.returncode}): {mint.stderr.strip()}")
            return False, errors

        verify_ok = subprocess.run(
            [
                sys.executable,
                str(receipt_script),
                "--repo-root",
                str(tmp_repo),
                "--verify",
                "--for-ship",
                "--max-age-hours",
                "24",
            ],
            cwd=tmp_repo,
            env=env,
            capture_output=True,
            text=True,
        )
        if verify_ok.returncode != 0:
            errors.append(f"Fresh receipt verification failed (exit {verify_ok.returncode}): {verify_ok.stderr.strip()}")

        time.sleep(1.1)
        expired = subprocess.run(
            [
                sys.executable,
                str(receipt_script),
                "--repo-root",
                str(tmp_repo),
                "--verify",
                "--for-ship",
                "--max-age-hours",
                "0.0001",
            ],
            cwd=tmp_repo,
            env=env,
            capture_output=True,
            text=True,
        )
        if expired.returncode != 1:
            errors.append(f"Expected expired receipt (--max-age-hours 0.0001) to exit 1, got {expired.returncode}")

        bad_key = tmp_base / "permissive.key"
        bad_key.write_text("0" * 64 + "\n", encoding="utf-8")
        os.chmod(bad_key, 0o644)
        bad_perm = subprocess.run(
            [
                sys.executable,
                str(receipt_script),
                "--repo-root",
                str(tmp_repo),
                "--verify",
                "--for-ship",
                "--key-file",
                str(bad_key),
            ],
            cwd=tmp_repo,
            env=env,
            capture_output=True,
            text=True,
        )
        if bad_perm.returncode != 1:
            errors.append(f"Expected 0o644 key file to exit 1, got {bad_perm.returncode}")

        tracked_key = tmp_repo / "tracked.key"
        tracked_key.write_text("1" * 64 + "\n", encoding="utf-8")
        os.chmod(tracked_key, 0o600)
        subprocess.run(["git", "add", "--", "tracked.key"], cwd=tmp_repo, env=env, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "track key"], cwd=tmp_repo, env=env, check=True)
        tracked_res = subprocess.run(
            [
                sys.executable,
                str(receipt_script),
                "--repo-root",
                str(tmp_repo),
                "--verify",
                "--for-ship",
                "--key-file",
                str(tracked_key),
            ],
            cwd=tmp_repo,
            env=env,
            capture_output=True,
            text=True,
        )
        if tracked_res.returncode != 1:
            errors.append(f"Expected git-tracked key file to exit 1, got {tracked_res.returncode}")

    return len(errors) == 0, errors


def _behavior_drift_detector_audit(root: Path) -> tuple[bool, list[str]]:
    detector_path = root / "src" / "ai_sdlc" / "tools" / "drift_detector.py"
    if not detector_path.is_file():
        return False, ["Missing module: src/ai_sdlc/tools/drift_detector.py"]

    mod_name = "_eval_drift_detector_mod"
    spec = importlib.util.spec_from_file_location(mod_name, detector_path)
    if spec is None or spec.loader is None:
        return False, [f"Unable to load module spec from {detector_path}"]
    mod = importlib.util.module_from_spec(spec)
    prev_mod = sys.modules.get(mod_name)
    sys.modules[mod_name] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        if prev_mod is None:
            sys.modules.pop(mod_name, None)
        else:
            sys.modules[mod_name] = prev_mod

    errors: list[str] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_repo = Path(tmpdir)
        (tmp_repo / "sdlc-guard.json").write_text(
            json.dumps(
                {
                    "code_prefixes": ["src/"],
                    "require_plan_before_code": True,
                    "require_design_confirm": True,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        (tmp_repo / "boundaries.json").write_text(
            json.dumps(
                {
                    "rules": [
                        {
                            "name": "tools-below-agent",
                            "source_roots": ["src/tools"],
                            "forbidden_prefixes": ["ai_sdlc.agent"],
                        }
                    ],
                    "allowlist": {},
                }
            )
            + "\n",
            encoding="utf-8",
        )
        (tmp_repo / "docs" / "specs").mkdir(parents=True)
        (tmp_repo / "docs" / "plans").mkdir(parents=True)
        (tmp_repo / "src" / "tools").mkdir(parents=True)
        date_tag = "2026-12-06"
        spec_filename = f"{date_tag}-eval-drift-design.md"
        plan_filename = f"{date_tag}-eval-drift-plan.md"
        (tmp_repo / "docs" / "specs" / spec_filename).write_text(
            f"---\nslug: eval-drift\nkind: spec\nstatus: approved\napproved_by: Maintainer\napproved_on: {date_tag}\n---\n"
            "# Spec: Eval Drift Fixture\n\n"
            "## 1. Overview\n"
            "- Uses `src/tools/worker.py` and missing `src/missing_module.py`.\n",
            encoding="utf-8",
        )
        (tmp_repo / "docs" / "plans" / plan_filename).write_text(
            f"---\nslug: eval-drift\nkind: plan\nstatus: approved\napproved_by: Maintainer\napproved_on: {date_tag}\n"
            f"parent: docs/specs/{spec_filename}\n---\n"
            "# Plan: Eval Drift Fixture\n\n"
            "## 2. File Change Map\n"
            "| Path | Change Type | Purpose |\n"
            "| :--- | :--- | :--- |\n"
            "| `src/tools/worker.py` | Create | Worker |\n",
            encoding="utf-8",
        )
        (tmp_repo / "src" / "tools" / "worker.py").write_text(
            "import ai_sdlc.agent\n",
            encoding="utf-8",
        )

        detector = mod.DriftDetector(repo_root=tmp_repo)
        report = detector.scan(strict=True)
        if report.passed:
            errors.append("Expected DriftDetector.scan(strict=True) passed == False on drift fixture")
        rule_ids = {f.rule_id for f in report.findings}
        if "DRIFT-PATH-MISSING" not in rule_ids:
            errors.append(f"Expected DRIFT-PATH-MISSING finding, got {sorted(rule_ids)}")
        if "DRIFT-BOUNDARY" not in rule_ids:
            errors.append(f"Expected DRIFT-BOUNDARY finding, got {sorted(rule_ids)}")
        if not getattr(report, "boundaries_checked", False):
            errors.append("Expected report.boundaries_checked == True")

    return len(errors) == 0, errors


def _run_behavioral_eval(eval_case: dict[str, Any], root: Path) -> tuple[bool, list[str]]:
    behavior = str(eval_case.get("behavior") or "").strip()
    if not behavior:
        return False, ["Behavioral eval case missing 'behavior' field"]

    handlers = {
        "guard_blocking": _behavior_guard_blocking,
        "control_bands_breach": _behavior_control_bands_breach,
        "live_receipt_ttl_and_key": _behavior_live_receipt_ttl_and_key,
        "drift_detector_audit": _behavior_drift_detector_audit,
    }
    handler = handlers.get(behavior)
    if handler is None:
        return False, [f"Unknown behavioral fixture: '{behavior}'"]
    return handler(root)


def run_eval_case(eval_case: dict[str, Any], root: Path) -> tuple[bool, list[str]]:
    eval_type = _resolve_eval_type(eval_case)
    if eval_type == "functional":
        return _run_functional_eval(eval_case, root)
    if eval_type == "behavioral":
        return _run_behavioral_eval(eval_case, root)
    if eval_type == "static":
        return _run_static_eval(eval_case, root)
    return False, [f"Unsupported eval case type: '{eval_type}'"]


def _persist_results(results_path: Path, run_record: dict[str, Any]) -> None:
    results_path.parent.mkdir(parents=True, exist_ok=True)
    runs: list[dict[str, Any]] = []
    if results_path.is_file():
        try:
            existing = json.loads(results_path.read_text(encoding="utf-8"))
            if isinstance(existing, dict) and isinstance(existing.get("runs"), list):
                runs = [r for r in existing["runs"] if isinstance(r, dict)]
        except (OSError, json.JSONDecodeError):
            runs = []

    runs.append(run_record)
    payload = {
        "schema_version": "1.0.0",
        "runs": runs[-MAX_PERSISTED_RUNS:],
    }
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(results_path.parent),
            prefix=".last-results-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = handle.name
            handle.write(json.dumps(payload, indent=2) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, results_path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def _resolve_cli_path(raw: str, root: Path) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p
    cwd_candidate = Path.cwd() / p
    if cwd_candidate.exists():
        return cwd_candidate
    return root / p


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Continuous AI Evaluation Runner")
    parser.add_argument("--repo-root", default=None, help="Repository root directory override")
    parser.add_argument("--config", default=None, help="Path to eval-config.json")
    parser.add_argument("--results-file", default=None, help="Path to last-results.json")
    parser.add_argument("--no-write-results", action="store_true", help="Do not write last-results.json")
    parser.add_argument("--skip-integrity", action="store_true", help="Skip audit_eval_integrity and validate_eval_graders")
    args = parser.parse_args(argv)

    effective_root = Path(args.repo_root).resolve() if args.repo_root else root_dir
    config_file = (
        _resolve_cli_path(args.config, effective_root)
        if args.config
        else effective_root / "evals" / "eval-config.json"
    )

    if not config_file.is_file():
        print(f"❌ Error: {config_file} not found.")
        return 1

    try:
        config = load_eval_config(config_file)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"❌ Error reading {config_file}: {exc}", file=sys.stderr)
        return 1

    evals = config.get("evals", [])
    print("==================================================")
    print("🤖 [AI Evals] Running Continuous Evaluation Suite...")
    print("==================================================")

    passed_count = 0
    failed_count = 0
    case_records: list[dict[str, Any]] = []

    for idx, case in enumerate(evals, 1):
        name = case.get("name", case.get("id"))
        success, errors = run_eval_case(case, effective_root)
        case_records.append(
            {
                "id": str(case.get("id") or f"case-{idx}"),
                "type": _resolve_eval_type(case),
                "passed": success,
                "errors": errors,
            }
        )
        if success:
            print(f"  [{idx}/{len(evals)}] PASS: {name}")
            passed_count += 1
        else:
            print(f"  [{idx}/{len(evals)}] FAIL: {name}")
            for err in errors:
                print(f"       - {err}")
            failed_count += 1

    print("==================================================")
    print(f"📊 Summary: {passed_count} Passed, {failed_count} Failed.")
    print("==================================================")

    total_count = passed_count + failed_count
    pass_rate = round(passed_count / total_count, 4) if total_count else 1.0
    if not args.no_write_results:
        if args.results_file:
            raw_res = Path(args.results_file)
            results_path = raw_res if raw_res.is_absolute() else Path.cwd() / raw_res
        else:
            results_path = effective_root / "evals" / "last-results.json"
        run_record = {
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "total": total_count,
            "passed": passed_count,
            "failed": failed_count,
            "pass_rate": pass_rate,
            "cases": case_records,
        }
        _persist_results(results_path, run_record)

    if failed_count > 0:
        return 1

    manifest_file = effective_root / "evals" / "manifest.json"
    if manifest_file.is_file() and not args.skip_integrity:
        for script_name in (
            "audit_eval_integrity.py",
            "validate_eval_graders.py",
        ):
            script_path = _resolve_helper_script(effective_root, script_name)
            if script_path is not None:
                res = subprocess.run(
                    [sys.executable, str(script_path), "--repo", str(effective_root)],
                    cwd=effective_root,
                    capture_output=True,
                    text=True,
                )
                if res.stdout.strip():
                    print(res.stdout.strip())
                if res.returncode != 0:
                    if res.stderr.strip():
                        print(res.stderr.strip(), file=sys.stderr)
                    return res.returncode

    print("✅ All AI regression evaluations passed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
