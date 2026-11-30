"""Unit tests for opt-in eval integrity lock, anti-contamination, and grader validation (Tier 3)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AUDIT_SCRIPT = REPO_ROOT / "scripts" / "audit_eval_integrity.py"
GRADER_SCRIPT = REPO_ROOT / "scripts" / "validate_eval_graders.py"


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


if __name__ == "__main__":
    unittest.main()
