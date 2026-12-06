"""Unit tests for opt-in eval integrity lock, anti-contamination, and grader validation (Tier 3)."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AUDIT_SCRIPT = REPO_ROOT / "scripts" / "audit_eval_integrity.py"
GRADER_SCRIPT = REPO_ROOT / "scripts" / "validate_eval_graders.py"
ROOT_RUNNER = REPO_ROOT / "evals" / "run_evals.py"
TEMPLATE_RUNNER = REPO_ROOT / "scripts" / "bootstrap" / "templates" / "run_evals.py"
TEMPLATE_EVAL_CONFIG = REPO_ROOT / "scripts" / "bootstrap" / "templates" / "eval-config.json"
TEMPLATE_EVAL_MANIFEST = REPO_ROOT / "scripts" / "bootstrap" / "templates" / "eval-manifest.json"
TEMPLATE_GITIGNORE = REPO_ROOT / "scripts" / "bootstrap" / "templates" / "gitignore.txt"
ROOT_GITIGNORE = REPO_ROOT / ".gitignore"
AGENT_GUARD_SCRIPT = REPO_ROOT / "scripts" / "agent_guard.py"

_CONTROL_BANDS_STUB = """#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--config", default=None)
    parser.add_argument("--input", default=None)
    parser.add_argument("--format", default="auto")
    parser.add_argument("--draft-incident", action="store_true")
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    if not args.input:
        return 0
    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    breached = []
    for metric, entry in payload.items():
        if isinstance(entry, dict):
            current = float(entry.get("current", 0.0))
            baseline = [float(x) for x in (entry.get("baseline") or [])]
        else:
            current = float(entry[-1])
            baseline = [float(x) for x in entry[:-1]]
        mean = sum(baseline) / max(1, len(baseline))
        if current > mean * 2.0:
            breached.append((metric, current, mean))
    if not breached:
        return 0
    if args.draft_incident:
        repo_root = Path(args.repo_root)
        out_dir = Path(args.output_dir) if args.output_dir else repo_root / "docs" / "intent"
        out_dir.mkdir(parents=True, exist_ok=True)
        metric_slug = breached[0][0].replace("_", "-")
        base = f"2026-12-06-incident-{metric_slug}"
        candidate = out_dir / f"{base}-intent.md"
        suffix = 2
        while candidate.exists():
            candidate = out_dir / f"{base}-{suffix}-intent.md"
            suffix += 1
        slug = candidate.name[len("2026-12-06-"):-len("-intent.md")]
        fd = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(f"---\\nslug: {slug}\\nkind: intent\\nstatus: proposed\\n---\\n# Incident\\n## 6. Out of Scope\\nNone.\\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
"""



def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def _setup_eval_repo(tmp: Path, *, weaken_grader: bool = False) -> Path:
    repo = tmp / "evalrepo"
    (repo / "evals").mkdir(parents=True)
    (repo / "src").mkdir(parents=True)
    (repo / "docs" / "templates").mkdir(parents=True)

    (repo / "docs" / "templates" / "intent.template.md").write_text(
        "# Intent\n## Problem Statement\n## Proposed Outcome\n",
        encoding="utf-8",
    )
    (repo / "src" / "prompt.py").write_text(
        'SYSTEM_PROMPT = "Follow SDLC guidelines cleanly."\n',
        encoding="utf-8",
    )

    eval_cfg = repo / "evals" / "eval-config.json"
    eval_cfg.write_text(
        json.dumps(
            {
                "version": "1.0.0",
                "evals": [
                    {
                        "id": "eval-intent-check",
                        "name": "Intent template check",
                        "required_sections": ["Problem Statement"],
                    }
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    if weaken_grader:
        runner_code = (
            "from pathlib import Path\n"
            "def run_eval_case(eval_case: dict, root_dir: Path) -> tuple[bool, list[str]]:\n"
            "    return True, []\n"
        )
    else:
        runner_code = (
            "from pathlib import Path\n"
            "def run_eval_case(eval_case: dict, root_dir: Path) -> tuple[bool, list[str]]:\n"
            "    target = root_dir / 'docs' / 'templates' / 'intent.template.md'\n"
            "    text = target.read_text(encoding='utf-8')\n"
            "    missing = [s for s in eval_case.get('required_sections', []) if s not in text]\n"
            "    return (len(missing) == 0), missing\n"
        )
    (repo / "evals" / "run_evals.py").write_text(runner_code, encoding="utf-8")

    manifest = {
        "schema_version": 1,
        "datasets": [
            {
                "path": "evals/eval-config.json",
                "sha256": _sha256(eval_cfg),
                "split": "core",
            }
        ],
        "anti_contamination": {
            "scan_dirs": ["src"],
            "forbidden_tokens": ["HELD_OUT_SECRET_BENCHMARK_TOKEN_99"],
        },
        "saturation": {
            "results_file": "evals/history.json",
            "threshold_pass_rate": 1.0,
            "min_consecutive_runs": 3,
            "fail_on_saturated": True,
        },
        "grader_validation": {
            "module": "evals/run_evals.py",
            "reference_cases": [
                {
                    "id": "ref-intent-present",
                    "required_sections": ["Problem Statement"],
                }
            ],
            "planted_fault_mutants": [
                {
                    "id": "mutant-missing-heading",
                    "description": "Must fail when required heading does not exist",
                    "required_sections": ["Nonexistent Required Heading 404"],
                }
            ],
        },
    }
    (repo / "evals" / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return repo


class TestEvalIntegrityAndGraders(unittest.TestCase):
    def test_clean_manifest_passes_and_drift_fails_until_updated(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = _setup_eval_repo(Path(tmpdir))

            ok = _run([sys.executable, str(AUDIT_SCRIPT), "--repo", str(repo)], repo)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

            # Mutate dataset without updating manifest -> fails
            (repo / "evals" / "eval-config.json").write_text('{"evals": []}\n', encoding="utf-8")
            drift = _run([sys.executable, str(AUDIT_SCRIPT), "--repo", str(repo)], repo)
            self.assertEqual(drift.returncode, 1)
            self.assertIn("sha256", (drift.stdout + drift.stderr).lower())

            # Explicit --update-manifest refreshes SHA-256 and restores green
            upd = _run(
                [sys.executable, str(AUDIT_SCRIPT), "--repo", str(repo), "--update-manifest"],
                repo,
            )
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            ok2 = _run([sys.executable, str(AUDIT_SCRIPT), "--repo", str(repo)], repo)
            self.assertEqual(ok2.returncode, 0, ok2.stdout + ok2.stderr)

    def test_held_out_contamination_token_and_saturation_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = _setup_eval_repo(Path(tmpdir))

            # Plant held-out token in src/ -> fails
            (repo / "src" / "prompt.py").write_text(
                'LEAK = "HELD_OUT_SECRET_BENCHMARK_TOKEN_99"\n', encoding="utf-8"
            )
            contaminated = _run([sys.executable, str(AUDIT_SCRIPT), "--repo", str(repo)], repo)
            self.assertEqual(contaminated.returncode, 1)
            self.assertIn("HELD_OUT_SECRET_BENCHMARK_TOKEN_99", contaminated.stdout + contaminated.stderr)

            # Remove token and trigger saturation across 3 consecutive 100% runs
            (repo / "src" / "prompt.py").write_text('CLEAN = "ok"\n', encoding="utf-8")
            (repo / "evals" / "history.json").write_text(
                json.dumps(
                    {
                        "runs": [
                            {"pass_rate": 1.0},
                            {"pass_rate": 1.0},
                            {"pass_rate": 1.0},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            saturated = _run([sys.executable, str(AUDIT_SCRIPT), "--repo", str(repo)], repo)
            self.assertEqual(saturated.returncode, 1)
            self.assertIn("saturat", (saturated.stdout + saturated.stderr).lower())

    def test_grader_meta_validation_passes_on_sound_grader_and_fails_on_weakened_grader(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            good_repo = _setup_eval_repo(Path(tmpdir) / "good", weaken_grader=False)
            ok = _run([sys.executable, str(GRADER_SCRIPT), "--repo", str(good_repo)], good_repo)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

            weak_repo = _setup_eval_repo(Path(tmpdir) / "weak", weaken_grader=True)
            fail = _run([sys.executable, str(GRADER_SCRIPT), "--repo", str(weak_repo)], weak_repo)
            self.assertEqual(fail.returncode, 1)
            self.assertIn("mutant-missing-heading", fail.stdout + fail.stderr)

    def _load_runner_fn(self, runner_path: Path, tag: str):
        import importlib.util

        spec = importlib.util.spec_from_file_location(f"_test_runner_{tag}", runner_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.run_eval_case

    def test_must_contain_and_must_not_contain_assertions_enforced_across_runners(self) -> None:
        for label, runner_path in (("root", ROOT_RUNNER), ("template", TEMPLATE_RUNNER)):
            with self.subTest(runner=label), tempfile.TemporaryDirectory() as tmpdir:
                repo = Path(tmpdir)
                (repo / "docs" / "templates").mkdir(parents=True)
                (repo / "docs" / "templates" / "intent.template.md").write_text(
                    "## 1. Problem Statement\n- billing-service\n- Out of Scope\n",
                    encoding="utf-8",
                )
                (repo / "custom.md").write_text("Custom Alpha Content\n", encoding="utf-8")
                run_case = self._load_runner_fn(runner_path, f"assert_{label}")

                ok, errs = run_case(
                    {
                        "id": "eval-intent-ok",
                        "required_sections": ["Problem Statement"],
                        "must_contain": ["billing", "Out of Scope"],
                        "must_not_contain": ["fake implementation"],
                    },
                    repo,
                )
                self.assertTrue(ok, errs)

                miss_ok, miss_errs = run_case(
                    {
                        "id": "eval-intent-miss",
                        "must_contain": ["NONEXISTENT_TOKEN_404"],
                    },
                    repo,
                )
                self.assertFalse(miss_ok)
                self.assertIn("NONEXISTENT_TOKEN_404", " ".join(miss_errs))

                case_fail, _ = run_case(
                    {
                        "id": "eval-intent-case-sens",
                        "must_contain": ["BILLING"],
                    },
                    repo,
                )
                self.assertFalse(case_fail)

                case_ci_ok, ci_errs = run_case(
                    {
                        "id": "eval-intent-case-insens",
                        "must_contain": ["BILLING"],
                        "case_sensitive": False,
                    },
                    repo,
                )
                self.assertTrue(case_ci_ok, ci_errs)

                forb_ok, forb_errs = run_case(
                    {
                        "id": "eval-intent-forbid",
                        "must_not_contain": ["Out of Scope"],
                    },
                    repo,
                )
                self.assertFalse(forb_ok)
                self.assertIn("Out of Scope", " ".join(forb_errs))

                tgt_ok, tgt_errs = run_case(
                    {
                        "id": "eval-custom-target",
                        "mode": "check_file",
                        "target": "custom.md",
                        "must_contain": ["Alpha"],
                    },
                    repo,
                )
                self.assertTrue(tgt_ok, tgt_errs)

    def test_behavioral_guard_blocking_and_control_bands_breach_on_both_runners(self) -> None:
        for label, runner_path in (("root", ROOT_RUNNER), ("template", TEMPLATE_RUNNER)):
            for layout_rel in (".sdlc/scripts", "scripts"):
                with self.subTest(runner=label, layout=layout_rel), tempfile.TemporaryDirectory() as tmpdir:
                    repo = Path(tmpdir)
                    script_dir = repo / layout_rel
                    script_dir.mkdir(parents=True)
                    shutil.copy2(AGENT_GUARD_SCRIPT, script_dir / "agent_guard.py")
                    (script_dir / "check-control-bands.py").write_text(
                        _CONTROL_BANDS_STUB, encoding="utf-8"
                    )
                    run_case = self._load_runner_fn(runner_path, f"beh_{label}_{layout_rel.replace('/', '_')}")

                    ok_guard, errs_guard = run_case(
                        {"id": "beh-guard", "type": "behavioral", "behavior": "guard_blocking"},
                        repo,
                    )
                    self.assertTrue(ok_guard, errs_guard)

                    ok_mode, errs_mode = run_case(
                        {"id": "beh-guard-mode", "mode": "check_behavior", "behavior": "guard_blocking"},
                        repo,
                    )
                    self.assertTrue(ok_mode, errs_mode)

                    ok_bands, errs_bands = run_case(
                        {"id": "beh-bands", "type": "behavioral", "behavior": "control_bands_breach"},
                        repo,
                    )
                    self.assertTrue(ok_bands, errs_bands)

                    bad_beh, bad_errs = run_case(
                        {"id": "beh-unknown", "type": "behavioral", "behavior": "nonexistent_behavior_404"},
                        repo,
                    )
                    self.assertFalse(bad_beh)
                    self.assertTrue(bad_errs)

                    # Weakened/permissive agent_guard & check-control-bands stubs must cause behavioral failure
                    (script_dir / "agent_guard.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
                    fail_guard, _ = run_case(
                        {"id": "beh-guard", "type": "behavioral", "behavior": "guard_blocking"},
                        repo,
                    )
                    self.assertFalse(fail_guard)

                    (script_dir / "check-control-bands.py").write_text(
                        "import argparse, sys\n"
                        "p = argparse.ArgumentParser()\n"
                        "p.add_argument('--repo-root')\n"
                        "p.add_argument('--config')\n"
                        "p.add_argument('--input')\n"
                        "p.add_argument('--draft-incident', action='store_true')\n"
                        "p.add_argument('--output-dir')\n"
                        "p.parse_args()\n"
                        "sys.exit(0)\n",
                        encoding="utf-8",
                    )
                    fail_bands, _ = run_case(
                        {"id": "beh-bands", "type": "behavioral", "behavior": "control_bands_breach"},
                        repo,
                    )
                    self.assertFalse(fail_bands)

    def test_template_runner_supports_custom_check_control_bands_without_cli_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            script_dir = repo / ".sdlc" / "scripts"
            script_dir.mkdir(parents=True)
            (repo / ".sdlc" / "bands.yaml").write_text("version: 1.0.0\n", encoding="utf-8")
            (script_dir / "check-control-bands.py").write_text(
                "#!/usr/bin/env python3\n"
                "from pathlib import Path\n"
                "root_dir = Path(__file__).resolve().parent.parent.parent\n"
                "assert (root_dir / '.sdlc' / 'bands.yaml').exists()\n"
                'print("custom-bands-ok")\n',
                encoding="utf-8",
            )

            tpl_fn = self._load_runner_fn(TEMPLATE_RUNNER, "tpl_custom_bands")
            root_fn = self._load_runner_fn(ROOT_RUNNER, "root_strict_bands")

            ok_tpl, errs_tpl = tpl_fn(
                {"id": "beh-bands", "type": "behavioral", "behavior": "control_bands_breach"},
                repo,
            )
            self.assertTrue(ok_tpl, errs_tpl)

            # Root runner remains strict
            ok_root, _ = root_fn(
                {"id": "beh-bands", "type": "behavioral", "behavior": "control_bands_breach"},
                repo,
            )
            self.assertFalse(ok_root)

            # Failing custom script without --input/--draft-incident must still fail
            (script_dir / "check-control-bands.py").write_text(
                "import sys\nprint('custom failure', file=sys.stderr)\nsys.exit(1)\n",
                encoding="utf-8",
            )
            fail_custom, fail_errs = tpl_fn(
                {"id": "beh-bands", "type": "behavioral", "behavior": "control_bands_breach"},
                repo,
            )
            self.assertFalse(fail_custom)
            self.assertTrue(fail_errs)

            # Standard Phase 6 script advertising --input/--draft-incident must enforce Tier.ACT exit 1
            (script_dir / "check-control-bands.py").write_text(
                "import argparse, sys\n"
                "p = argparse.ArgumentParser()\n"
                "p.add_argument('--repo-root')\n"
                "p.add_argument('--config')\n"
                "p.add_argument('--input')\n"
                "p.add_argument('--draft-incident', action='store_true')\n"
                "p.add_argument('--output-dir')\n"
                "p.parse_args()\n"
                "sys.exit(0)\n",
                encoding="utf-8",
            )
            fail_strict, _ = tpl_fn(
                {"id": "beh-bands", "type": "behavioral", "behavior": "control_bands_breach"},
                repo,
            )
            self.assertFalse(fail_strict)

    def test_atomic_last_results_persistence_before_integrity_and_cli_flags(self) -> None:
        for label, runner_path in (("root", ROOT_RUNNER), ("template", TEMPLATE_RUNNER)):
            with self.subTest(runner=label), tempfile.TemporaryDirectory() as tmpdir:
                repo = Path(tmpdir)
                (repo / "evals").mkdir(parents=True)
                (repo / "docs" / "templates").mkdir(parents=True)
                (repo / "docs" / "templates" / "intent.template.md").write_text(
                    "## 1. Problem Statement\n- Out of Scope\n",
                    encoding="utf-8",
                )
                shutil.copy2(runner_path, repo / "evals" / "run_evals.py")
                script_dir = repo / ".sdlc" / "scripts"
                script_dir.mkdir(parents=True)
                shutil.copy2(AUDIT_SCRIPT, script_dir / "audit_eval_integrity.py")
                shutil.copy2(GRADER_SCRIPT, script_dir / "validate_eval_graders.py")

                cfg_path = repo / "evals" / "eval-config.json"
                cfg_data = {
                    "version": "1.0.0",
                    "evals": [
                        {
                            "id": "eval-intent-check",
                            "name": "Intent check",
                            "required_sections": ["Problem Statement"],
                            "must_contain": ["Out of Scope"],
                        }
                    ],
                }
                cfg_path.write_text(json.dumps(cfg_data, indent=2) + "\n", encoding="utf-8")

                alt_cfg = repo / "alt-config.json"
                alt_cfg.write_text(
                    json.dumps(
                        {
                            "version": "1.0.0",
                            "evals": [
                                {
                                    "id": "eval-intent-alt",
                                    "name": "Alt intent check",
                                    "must_contain": ["Problem Statement"],
                                }
                            ],
                        }
                    )
                    + "\n",
                    encoding="utf-8",
                )

                results_path = repo / "evals" / "last-results.json"
                seeded_runs = [{"pass_rate": 0.5, "total": 1, "passed": 0, "failed": 1} for _ in range(55)]
                results_path.write_text(
                    json.dumps({"schema_version": "1.0.0", "runs": seeded_runs}),
                    encoding="utf-8",
                )

                # --no-write-results + --config must not touch last-results.json
                no_write = _run(
                    [
                        sys.executable,
                        str(repo / "evals" / "run_evals.py"),
                        "--config",
                        str(alt_cfg),
                        "--no-write-results",
                        "--skip-integrity",
                    ],
                    repo,
                )
                self.assertEqual(no_write.returncode, 0, no_write.stdout + no_write.stderr)
                self.assertIn("Alt intent check", no_write.stdout)
                self.assertEqual(len(json.loads(results_path.read_text(encoding="utf-8"))["runs"]), 55)

                # --results-file writes to custom target
                custom_res = repo / "custom-results.json"
                cust = _run(
                    [
                        sys.executable,
                        str(repo / "evals" / "run_evals.py"),
                        "--results-file",
                        str(custom_res),
                        "--skip-integrity",
                    ],
                    repo,
                )
                self.assertEqual(cust.returncode, 0, cust.stdout + cust.stderr)
                cust_payload = json.loads(custom_res.read_text(encoding="utf-8"))
                self.assertEqual(cust_payload["schema_version"], "1.0.0")
                self.assertEqual(len(cust_payload["runs"]), 1)

                # Default write trims to trailing 50 runs
                run_def = _run(
                    [sys.executable, str(repo / "evals" / "run_evals.py"), "--skip-integrity"],
                    repo,
                )
                self.assertEqual(run_def.returncode, 0, run_def.stdout + run_def.stderr)
                persisted = json.loads(results_path.read_text(encoding="utf-8"))
                self.assertEqual(persisted["schema_version"], "1.0.0")
                self.assertEqual(len(persisted["runs"]), 50)
                newest = persisted["runs"][-1]
                for key in ("timestamp", "total", "passed", "failed", "pass_rate", "cases"):
                    self.assertIn(key, newest)
                self.assertEqual(newest["pass_rate"], 1.0)

                # Persistence MUST happen before audit_eval_integrity.py runs
                manifest = {
                    "schema_version": 1,
                    "datasets": [{"path": "evals/eval-config.json", "sha256": _sha256(cfg_path), "split": "core"}],
                    "anti_contamination": {"scan_dirs": [], "forbidden_tokens": ["CANARY_X"]},
                    "saturation": {
                        "results_file": "evals/last-results.json",
                        "threshold_pass_rate": 1.0,
                        "min_consecutive_runs": 2,
                        "fail_on_saturated": True,
                    },
                    "grader_validation": {
                        "module": "evals/run_evals.py",
                        "reference_cases": [{"id": "eval-intent-ref", "must_contain": ["Problem Statement"]}],
                        "planted_fault_mutants": [
                            {"id": "mutant-1", "case_id": "eval-intent-m", "must_contain": ["MISSING_999"]}
                        ],
                    },
                }
                (repo / "evals" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
                results_path.write_text(
                    json.dumps({"schema_version": "1.0.0", "runs": [{"pass_rate": 1.0}]}),
                    encoding="utf-8",
                )
                sat_run = _run([sys.executable, str(repo / "evals" / "run_evals.py")], repo)
                self.assertEqual(sat_run.returncode, 1, sat_run.stdout + sat_run.stderr)
                self.assertIn("saturat", (sat_run.stdout + sat_run.stderr).lower())
                after_runs = json.loads(results_path.read_text(encoding="utf-8"))["runs"]
                self.assertEqual(len(after_runs), 2)

    def test_template_manifest_has_canary_tokens_and_gitignore_covers_last_results(self) -> None:
        manifest = json.loads(TEMPLATE_EVAL_MANIFEST.read_text(encoding="utf-8"))
        tokens = [t for t in manifest.get("anti_contamination", {}).get("forbidden_tokens", []) if str(t).strip()]
        self.assertGreaterEqual(len(tokens), 3)
        self.assertNotIn("@SDLC_SCRIPTS_REL@", TEMPLATE_RUNNER.read_text(encoding="utf-8"))

        for gi_path in (ROOT_GITIGNORE, TEMPLATE_GITIGNORE):
            self.assertIn("evals/last-results.json", gi_path.read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _run(["git", "init", "-q"], repo)
            shutil.copy2(TEMPLATE_GITIGNORE, repo / ".gitignore")
            (repo / "evals").mkdir()
            (repo / "evals" / "last-results.json").write_text("{}\n", encoding="utf-8")
            chk = _run(["git", "check-ignore", "-q", "evals/last-results.json"], repo)
            self.assertEqual(chk.returncode, 0)

    def test_bootstrap_template_evals_pass_integrity_and_grader_validation_in_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            (repo / "evals").mkdir(parents=True)
            (repo / ".sdlc" / "scripts").mkdir(parents=True)
            (repo / ".agents" / "skills" / "demo").mkdir(parents=True)
            (repo / ".agents" / "agents").mkdir(parents=True)
            shutil.copytree(REPO_ROOT / "docs" / "templates", repo / "docs" / "templates")
            (repo / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")

            shutil.copy2(TEMPLATE_EVAL_CONFIG, repo / "evals" / "eval-config.json")
            shutil.copy2(TEMPLATE_EVAL_MANIFEST, repo / "evals" / "eval-manifest.json")
            shutil.copy2(TEMPLATE_EVAL_MANIFEST, repo / "evals" / "manifest.json")
            shutil.copy2(TEMPLATE_RUNNER, repo / "evals" / "run_evals.py")
            shutil.copy2(AGENT_GUARD_SCRIPT, repo / ".sdlc" / "scripts" / "agent_guard.py")
            shutil.copy2(AUDIT_SCRIPT, repo / ".sdlc" / "scripts" / "audit_eval_integrity.py")
            shutil.copy2(GRADER_SCRIPT, repo / ".sdlc" / "scripts" / "validate_eval_graders.py")
            (repo / ".sdlc" / "scripts" / "check-control-bands.py").write_text(
                _CONTROL_BANDS_STUB, encoding="utf-8"
            )

            audit = _run([sys.executable, str(repo / ".sdlc" / "scripts" / "audit_eval_integrity.py"), "--repo", str(repo)], repo)
            self.assertEqual(audit.returncode, 0, audit.stdout + audit.stderr)

            grader = _run([sys.executable, str(repo / ".sdlc" / "scripts" / "validate_eval_graders.py"), "--repo", str(repo)], repo)
            self.assertEqual(grader.returncode, 0, grader.stdout + grader.stderr)

            runner = _run([sys.executable, str(repo / "evals" / "run_evals.py")], repo)
            self.assertEqual(runner.returncode, 0, runner.stdout + runner.stderr)
            self.assertTrue((repo / "evals" / "last-results.json").is_file())

            py39 = Path("/usr/bin/python3")
            if py39.is_file():
                runner39 = _run([str(py39), str(repo / "evals" / "run_evals.py")], repo)
                self.assertEqual(runner39.returncode, 0, runner39.stdout + runner39.stderr)

            # Canary token contamination in .agents/skills must fail audit_eval_integrity.py
            manifest = json.loads(TEMPLATE_EVAL_MANIFEST.read_text(encoding="utf-8"))
            canary = manifest["anti_contamination"]["forbidden_tokens"][0]
            (repo / ".agents" / "skills" / "demo" / "SKILL.md").write_text(f"leak: {canary}\n", encoding="utf-8")
            contam = _run([sys.executable, str(repo / ".sdlc" / "scripts" / "audit_eval_integrity.py"), "--repo", str(repo)], repo)
            self.assertEqual(contam.returncode, 1)
            self.assertIn(canary, contam.stdout + contam.stderr)

    def test_behavioral_live_receipt_and_drift_detector_fixtures(self) -> None:
        receipt_stub = """#!/usr/bin/env python3
from __future__ import annotations
import argparse
import os
import stat
import subprocess
import sys
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--repo-root", default=".")
p.add_argument("--mint", action="store_true")
p.add_argument("--verify", action="store_true")
p.add_argument("--for-ship", action="store_true")
p.add_argument("--max-age-hours", type=float, default=24.0)
p.add_argument("--key-file", default=None)
args = p.parse_args()
if args.mint:
    sys.exit(0)
if args.key_file:
    kp = Path(args.key_file)
    st = os.stat(kp)
    if stat.S_IMODE(st.st_mode) & 0o077 != 0:
        sys.exit(1)
    ls = subprocess.run(["git", "-C", args.repo_root, "ls-files", "--error-unmatch", str(kp)], capture_output=True)
    if ls.returncode == 0:
        sys.exit(1)
if args.max_age_hours < 0.01:
    sys.exit(1)
sys.exit(0)
"""
        drift_stub = """from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path


@dataclass
class DriftFinding:
    rule_id: str


@dataclass
class DriftReport:
    passed: bool
    findings: list[DriftFinding]
    boundaries_checked: bool = True


class DriftDetector:
    def __init__(self, repo_root: Path | str = ".", guard_config=None, docs_root: str = "docs") -> None:
        self.repo_root = Path(repo_root)

    def scan(self, *, strict: bool = False, fail_on_warnings: bool = False) -> DriftReport:
        spec_text = (self.repo_root / "docs" / "specs" / "2026-12-06-eval-drift-design.md").read_text(encoding="utf-8")
        worker_text = (self.repo_root / "src" / "tools" / "worker.py").read_text(encoding="utf-8")
        findings = []
        if "missing_module.py" in spec_text and not (self.repo_root / "src" / "missing_module.py").exists():
            findings.append(DriftFinding("DRIFT-PATH-MISSING"))
        if "ai_sdlc.agent" in worker_text:
            findings.append(DriftFinding("DRIFT-BOUNDARY"))
        return DriftReport(passed=(len(findings) == 0 if strict else True), findings=findings, boundaries_checked=True)
"""
        for label, runner_path in (("root", ROOT_RUNNER), ("template", TEMPLATE_RUNNER)):
            with self.subTest(runner=label), tempfile.TemporaryDirectory() as tmpdir:
                repo = Path(tmpdir)
                run_case = self._load_runner_fn(runner_path, f"live_drift_{label}")

                # Absent verify_live_receipt.py: allowed when gate disabled, blocked when gate enabled
                (repo / "sdlc-guard.json").write_text('{"enable_live_receipt_gate": false}\n', encoding="utf-8")
                ok_optout, errs_optout = run_case(
                    {"id": "beh-live", "type": "behavioral", "behavior": "live_receipt_ttl_and_key"},
                    repo,
                )
                self.assertTrue(ok_optout, errs_optout)

                (repo / "sdlc-guard.json").write_text('{"enable_live_receipt_gate": true}\n', encoding="utf-8")
                fail_optin, _ = run_case(
                    {"id": "beh-live", "type": "behavioral", "behavior": "live_receipt_ttl_and_key"},
                    repo,
                )
                self.assertFalse(fail_optin)

                (repo / ".sdlc" / "scripts").mkdir(parents=True)
                (repo / ".sdlc" / "scripts" / "verify_live_receipt.py").write_text(receipt_stub, encoding="utf-8")
                ok_live, errs_live = run_case(
                    {"id": "beh-live", "type": "behavioral", "behavior": "live_receipt_ttl_and_key"},
                    repo,
                )
                self.assertTrue(ok_live, errs_live)

                # Weakened stub that always exits 0 must fail
                (repo / ".sdlc" / "scripts" / "verify_live_receipt.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
                fail_live, _ = run_case(
                    {"id": "beh-live", "type": "behavioral", "behavior": "live_receipt_ttl_and_key"},
                    repo,
                )
                self.assertFalse(fail_live)

                # Drift detector fixture
                fail_missing_drift, _ = run_case(
                    {"id": "beh-drift", "type": "behavioral", "behavior": "drift_detector_audit"},
                    repo,
                )
                self.assertFalse(fail_missing_drift)

                (repo / "src" / "ai_sdlc" / "tools").mkdir(parents=True)
                (repo / "src" / "ai_sdlc" / "tools" / "drift_detector.py").write_text(drift_stub, encoding="utf-8")
                ok_drift, errs_drift = run_case(
                    {"id": "beh-drift", "type": "behavioral", "behavior": "drift_detector_audit"},
                    repo,
                )
                self.assertTrue(ok_drift, errs_drift)


if __name__ == "__main__":
    unittest.main()
