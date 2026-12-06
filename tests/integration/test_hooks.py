"""
Integration tests for AI-Native SDLC Git enforcement hooks.
"""

import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


class TestGitHooksIntegration(unittest.TestCase):
    """Verifies that Git pre-commit and pre-push enforcement hooks are properly configured."""

    def setUp(self):
        self.root_dir = Path(__file__).resolve().parent.parent.parent
        self.pre_commit_hook = self.root_dir / ".githooks" / "pre-commit"
        self.pre_push_hook = self.root_dir / ".githooks" / "pre-push"
        self.installer_script = self.root_dir / "scripts" / "install-hooks.sh"

    def _run_pre_push_isolated(self, stdin_text: str) -> tuple[subprocess.CompletedProcess[str], bool]:
        with tempfile.TemporaryDirectory(prefix="pre_push_test_") as tmpdir:
            tmp = Path(tmpdir)
            bin_dir = tmp / "bin"
            bin_dir.mkdir()
            marker = tmp / "make_eval_ran"
            fake_make = bin_dir / "make"
            fake_make.write_text(
                f"#!/usr/bin/env bash\ntouch '{marker}'\nexit 0\n",
                encoding="utf-8",
            )
            fake_make.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
            res = subprocess.run(
                ["bash", str(self.pre_push_hook), "origin", "https://example.com/repo.git"],
                cwd=str(tmp),
                env=env,
                input=stdin_text,
                capture_output=True,
                text=True,
            )
            return res, marker.exists()

    def test_pre_commit_hook_exists_and_executable(self):
        self.assertTrue(self.pre_commit_hook.exists(), ".githooks/pre-commit must exist")
        mode = os.stat(self.pre_commit_hook).st_mode
        self.assertTrue(bool(mode & stat.S_IXUSR), ".githooks/pre-commit must be executable")

    def test_pre_push_hook_exists_and_executable(self):
        self.assertTrue(self.pre_push_hook.exists(), ".githooks/pre-push must exist")
        mode = os.stat(self.pre_push_hook).st_mode
        self.assertTrue(bool(mode & stat.S_IXUSR), ".githooks/pre-push must be executable")

    def test_install_hooks_script_runs_cleanly(self):
        with tempfile.TemporaryDirectory(prefix="install_hooks_test_") as tmpdir:
            tmp = Path(tmpdir)
            scripts_dir = tmp / "scripts"
            scripts_dir.mkdir()
            installer = scripts_dir / "install-hooks.sh"
            shutil.copy2(self.installer_script, installer)
            subprocess.run(["git", "init", "-q"], cwd=str(tmp), check=True, capture_output=True)
            result = subprocess.run(
                ["bash", str(installer)],
                cwd=str(tmp),
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, f"Installer failed: {result.stderr}")
            self.assertIn("Git hooks", result.stdout)
            hooks_path = subprocess.run(
                ["git", "-C", str(tmp), "config", "--get", "core.hooksPath"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(hooks_path.stdout.strip(), ".githooks")

    def test_pre_push_blocks_direct_pushes_to_main_and_master_before_make_eval(self):
        oid1 = "1" * 40
        oid2 = "2" * 40
        zero = "0" * 40
        blocked_cases = [
            (f"refs/heads/feat/x {oid1} refs/heads/main {oid2}\n", "refs/heads/main"),
            (f"refs/heads/feat/x {oid1} refs/heads/main {oid2}", "refs/heads/main"),
            (f"refs/heads/master {oid1} refs/heads/master {oid2}\n", "refs/heads/master"),
            (f"(delete) {zero} refs/heads/main {oid2}\n", "refs/heads/main"),
            (f"(delete) {zero} refs/heads/master {oid2}", "refs/heads/master"),
        ]
        for stdin_text, expected_ref in blocked_cases:
            res, eval_ran = self._run_pre_push_isolated(stdin_text)
            self.assertEqual(
                res.returncode,
                1,
                f"Expected exit 1 for stdin {stdin_text!r}, got {res.returncode} (stderr={res.stderr!r})",
            )
            self.assertFalse(eval_ran, f"make eval must NOT run when blocking {stdin_text!r}")
            self.assertIn(expected_ref, res.stderr, f"Expected {expected_ref} in stderr: {res.stderr!r}")

    def test_pre_push_allows_feature_branches_and_tags_and_runs_make_eval(self):
        oid1 = "1" * 40
        oid2 = "2" * 40
        allowed_cases = [
            f"refs/heads/feat/x {oid1} refs/heads/feat/x {oid2}\n",
            f"refs/tags/v1.0.0 {oid1} refs/tags/v1.0.0 {oid2}\n",
            "",
        ]
        for stdin_text in allowed_cases:
            res, eval_ran = self._run_pre_push_isolated(stdin_text)
            self.assertEqual(
                res.returncode,
                0,
                f"Expected exit 0 for stdin {stdin_text!r}, got {res.returncode}: {res.stdout}{res.stderr}",
            )
            self.assertTrue(eval_ran, f"Expected make eval to run for {stdin_text!r}")

    def test_claude_settings_wires_stop_hook(self):
        settings_path = self.root_dir / ".claude" / "settings.json"
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        hooks = data.get("hooks", {})
        stop_entries = hooks.get("Stop")
        self.assertIsInstance(stop_entries, list)
        self.assertTrue(stop_entries, ".claude/settings.json must wire Stop hook")
        commands = [
            hook.get("command", "")
            for entry in stop_entries
            for hook in entry.get("hooks", [])
        ]
        self.assertTrue(
            any("agent_guard.py" in cmd for cmd in commands),
            f"Expected Stop hook to invoke agent_guard.py, got: {commands}",
        )


if __name__ == "__main__":
    unittest.main()
