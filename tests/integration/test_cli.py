"""
Integration tests for CLI entrypoint.
"""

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


if __name__ == "__main__":
    unittest.main()
