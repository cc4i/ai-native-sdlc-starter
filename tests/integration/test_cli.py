"""
Integration tests for CLI entrypoint.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent


def _cli_env() -> dict[str, str]:
    env = os.environ.copy()
    src_path = str(ROOT_DIR / "src")
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{src_path}{os.pathsep}{existing}" if existing else src_path
    return env


class TestCliIntegration(unittest.TestCase):
    def test_cli_review_clean_file(self):
        with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as f:
            f.write('def hello():\n    return "world"\n')
            temp_name = f.name

        try:
            result = subprocess.run(
                ["python3", "-m", "ai_sdlc.cli", "review", temp_name],
                capture_output=True,
                text=True,
                env=_cli_env(),
            )
            self.assertEqual(result.returncode, 0)
            self.assertIn("PASS", result.stdout)
        finally:
            os.remove(temp_name)

    def test_cli_review_blocked_file(self):
        with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as f:
            f.write("KEY = " + '"sk-proj-1234567890abcdef1234567890abcdef1234"\n')
            temp_name = f.name

        try:
            result = subprocess.run(
                ["python3", "-m", "ai_sdlc.cli", "review", temp_name],
                capture_output=True,
                text=True,
                env=_cli_env(),
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("BLOCKED", result.stdout)
            self.assertIn("Secret Detected", result.stdout)
        finally:
            os.remove(temp_name)

    def test_cli_installed_entrypoint_version(self):
        env_bin = Path(sys.executable).parent / "ai-sdlc"
        self.assertTrue(env_bin.exists(), f"Expected installed entrypoint at {env_bin}")
        bin_res = subprocess.run([str(env_bin), "--version"], capture_output=True, text=True)
        self.assertEqual(bin_res.returncode, 0, bin_res.stderr)
        self.assertEqual(bin_res.stdout.strip(), "ai-sdlc 1.1.0")

        mod_res = subprocess.run(
            ["python3", "-m", "ai_sdlc.cli", "--version"],
            capture_output=True,
            text=True,
            env=_cli_env(),
        )
        self.assertEqual(mod_res.returncode, 0, mod_res.stderr)
        self.assertEqual(mod_res.stdout.strip(), "ai-sdlc 1.1.0")

    def test_cli_drift_json_and_strict(self):
        env_bin = Path(sys.executable).parent / "ai-sdlc"
        self.assertTrue(env_bin.exists(), f"Expected installed entrypoint at {env_bin}")
        clean_res = subprocess.run(
            [str(env_bin), "drift", "--repo-root", str(ROOT_DIR), "--json", "--strict"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(clean_res.returncode, 0, clean_res.stdout + clean_res.stderr)
        payload = json.loads(clean_res.stdout)
        self.assertEqual(payload["schema_version"], "1.0.0")
        self.assertTrue(payload["passed"])
        self.assertEqual(payload["summary"]["error"], 0)
        self.assertTrue(payload["boundaries_checked"])

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_repo = Path(tmpdir)
            (tmp_repo / "sdlc-guard.json").write_text(
                json.dumps({"code_prefixes": ["src/"], "require_plan_before_code": True}) + "\n",
                encoding="utf-8",
            )
            (tmp_repo / "docs" / "specs").mkdir(parents=True)
            (tmp_repo / "docs" / "specs" / "2026-12-06-missing-design.md").write_text(
                "---\nslug: missing\nkind: spec\nstatus: approved\napproved_by: Maintainer\napproved_on: 2026-12-06\n---\n"
                "# Spec\n- Requires `src/absent_module.py`.\n",
                encoding="utf-8",
            )
            drift_res = subprocess.run(
                ["python3", "-m", "ai_sdlc.cli", "drift", "--repo-root", str(tmp_repo), "--json", "--strict"],
                capture_output=True,
                text=True,
                env=_cli_env(),
            )
            self.assertEqual(drift_res.returncode, 1, drift_res.stdout + drift_res.stderr)
            drift_payload = json.loads(drift_res.stdout)
            self.assertFalse(drift_payload["passed"])
            self.assertGreaterEqual(drift_payload["summary"]["error"], 1)


if __name__ == "__main__":
    unittest.main()
