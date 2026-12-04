import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class TestBootstrapAndMakefileCli(unittest.TestCase):
    def setUp(self):
        self.root_dir = Path(__file__).resolve().parent.parent.parent
        self.bootstrap_script = self.root_dir / "bootstrap.sh"
        self.update_wrapper = self.root_dir / "scripts" / "update-sdlc.sh"
        self.makefile = self.root_dir / "Makefile"

    def test_bootstrap_without_args_shows_help(self):
        """Running bootstrap.sh without arguments must display usage and exit 0."""
        res = subprocess.run(
            ["bash", str(self.bootstrap_script)],
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("Usage: bootstrap.sh <target-directory>", res.stdout)
        self.assertIn("Arguments:", res.stdout)

    def test_bootstrap_with_help_flag_shows_help(self):
        """Running bootstrap.sh with -h or --help must display usage."""
        for flag in ["-h", "--help"]:
            res = subprocess.run(
                ["bash", str(self.bootstrap_script), flag],
                cwd=str(self.root_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0)
            self.assertIn("Usage: bootstrap.sh <target-directory>", res.stdout)
            for opt in ("--tools=", "--update", "--dry-run", "--interactive"):
                self.assertIn(opt, res.stdout)

    def test_bootstrap_rejects_unknown_tools_token(self):
        """Passing an unrecognized --tools value must exit 1 cleanly."""
        res = subprocess.run(
            ["bash", str(self.bootstrap_script), "./tmp-invalid-tools", "--tools=foobar"],
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("Unknown tool", res.stdout + res.stderr)
        self.assertIn("antigravity", res.stdout + res.stderr)

    def test_bootstrap_safety_guard_prevents_starter_repo_overwrite(self):
        """Running bootstrap.sh targeting the starter repo must be blocked by the safety guard."""
        for cmd in (
            ["bash", str(self.bootstrap_script), "."],
            ["bash", str(self.bootstrap_script), ".", "--update"],
            ["bash", str(self.bootstrap_script), ".", "--update", "--force"],
        ):
            res = subprocess.run(
                cmd,
                cwd=str(self.root_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("Safety Guard", res.stdout + res.stderr)
            self.assertIn("starter repository itself", res.stdout + res.stderr)

    def test_update_sdlc_wrapper_exists_executable_and_shows_help(self):
        """scripts/update-sdlc.sh must be executable and document --from and updater flags."""
        self.assertTrue(self.update_wrapper.is_file())
        self.assertTrue(os.access(self.update_wrapper, os.X_OK))
        res = subprocess.run(
            ["bash", str(self.update_wrapper), "--help"],
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("--from", res.stdout)
        self.assertIn("--dry-run", res.stdout)

    def test_update_sdlc_wrapper_forwards_tier3_stack_and_name_flags(self):
        """scripts/update-sdlc.sh must document and forward --with-eval-integrity, --with-live-gate, --stack=*, --name=*."""
        help_res = subprocess.run(
            ["bash", str(self.update_wrapper), "--help"],
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
        )
        self.assertEqual(help_res.returncode, 0)
        for flag in ("--with-eval-integrity", "--with-live-gate", "--stack=", "--name="):
            self.assertIn(flag, help_res.stdout)

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir).resolve()
            wrapper_copy = repo_dir / ".sdlc" / "scripts" / "update-sdlc.sh"
            wrapper_copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.update_wrapper, wrapper_copy)

            stub = repo_dir / "stub_bootstrap.sh"
            stub.write_text("#!/usr/bin/env bash\nprintf '%s\\n' \"$@\"\n", encoding="utf-8")
            stub.chmod(0o755)

            res = subprocess.run(
                [
                    "bash",
                    str(wrapper_copy),
                    f"--from={stub}",
                    "--with-eval-integrity",
                    "--with-live-gate",
                    "--stack=python",
                    "--name=Demo",
                    "--dry-run",
                    "--yes",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(
                res.stdout.splitlines(),
                [
                    str(repo_dir),
                    "--update",
                    "--with-eval-integrity",
                    "--with-live-gate",
                    "--stack=python",
                    "--name=Demo",
                    "--dry-run",
                    "--yes",
                ],
            )

    def test_makefile_without_args_shows_help(self):
        """Running 'make' without arguments must display the help command reference."""
        res = subprocess.run(
            ["make"],
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("AI-Native SDLC Lifecycle Commands:", res.stdout)
        self.assertIn("make help", res.stdout)
        self.assertIn("make verify", res.stdout)


if __name__ == "__main__":
    unittest.main()
