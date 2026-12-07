import json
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

    def test_bootstrap_help_lists_ci_flags_and_rejects_combining_them(self):
        """--help documents --no-ci/--with-ci; combining them exits 1 before creating the target (Scenario 4.3)."""
        res = subprocess.run(
            ["bash", str(self.bootstrap_script), "--help"],
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("--no-ci", res.stdout)
        self.assertIn("--with-ci", res.stdout)
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "never-created"
            res = subprocess.run(
                ["bash", str(self.bootstrap_script), str(target), "--no-ci", "--with-ci"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
            self.assertIn("--no-ci and --with-ci cannot be combined.", res.stderr)
            self.assertFalse(target.exists())

    def test_refuses_python_older_than_3_9(self):
        """A python3 older than 3.9 is refused before the target is created (Scenario 6.2)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_bin = Path(tmpdir) / "bin"
            fake_bin.mkdir()
            fake_python = fake_bin / "python3"
            fake_python.write_text(
                "#!/bin/sh\n"
                'case "$*" in\n'
                '  *"sys.exit("*) exit 1 ;;\n'
                '  *"print("*) echo 3.8.18; exit 0 ;;\n'
                "esac\n"
                "exit 1\n",
                encoding="utf-8",
            )
            fake_python.chmod(0o755)
            env = dict(os.environ, PATH=f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}")
            target = Path(tmpdir) / "never-created"
            res = subprocess.run(
                ["bash", str(self.bootstrap_script), str(target), "--stack=python", "--yes"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
            self.assertIn("Error: python3 >= 3.9 is required (found 3.8.18).", res.stderr)
            self.assertFalse(target.exists())
            help_res = subprocess.run(
                ["bash", str(self.bootstrap_script), "--help"], capture_output=True, text=True, env=env
            )
            self.assertEqual(help_res.returncode, 0)
            self.assertIn("Usage: bootstrap.sh <target-directory>", help_res.stdout)

    def test_refuses_missing_python3(self):
        """No python3 on PATH is refused before the target is created (Scenario 6.2)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            restricted = Path(tmpdir) / "bin"
            restricted.mkdir()
            for tool in ("bash", "dirname", "basename", "tr", "cat", "mkdir", "env"):
                found = shutil.which(tool)
                self.assertIsNotNone(found, tool)
                (restricted / tool).symlink_to(found)
            env = dict(os.environ, PATH=str(restricted))
            bash = shutil.which("bash")
            target = Path(tmpdir) / "never-created"
            res = subprocess.run(
                [bash, str(self.bootstrap_script), str(target), "--stack=python", "--yes"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
            self.assertIn("Error: python3 (>= 3.9) is required but was not found on PATH.", res.stderr)
            self.assertFalse(target.exists())
            help_res = subprocess.run(
                [bash, str(self.bootstrap_script), "--help"], capture_output=True, text=True, env=env
            )
            self.assertEqual(help_res.returncode, 0)
            self.assertIn("Usage: bootstrap.sh <target-directory>", help_res.stdout)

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

    def test_bootstrap_rejects_unsupported_and_empty_stack_before_mkdir(self):
        """Passing invalid, empty, or missing-value --stack must exit 1 without creating target dir."""
        cases = [
            (["--stack=ruby"], "Unsupported --stack 'ruby'"),
            (["--stack", "ruby"], "Unsupported --stack 'ruby'"),
            (["--stack="], "Unsupported --stack ''"),
            (["--stack"], "Unsupported --stack ''"),
            (["--stack", "--yes"], "Unsupported --stack ''"),
        ]
        for extra, expected_msg in cases:
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as tmpdir:
                target = Path(tmpdir) / "should-not-exist"
                res = subprocess.run(
                    ["bash", str(self.bootstrap_script), str(target), *extra],
                    cwd=str(self.root_dir),
                    capture_output=True,
                    text=True,
                    stdin=subprocess.DEVNULL,
                    timeout=20,
                )
                combined = res.stdout + res.stderr
                self.assertEqual(res.returncode, 1, combined)
                self.assertIn(expected_msg, combined)
                self.assertFalse(target.exists(), f"{extra} created target directory before failing")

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

    def test_bootstrap_polyglot_adopt_and_hooks_cli_flags(self):
        """bootstrap.sh accepts --stack=polyglot, enforces --adopt/--audit/--components exit 2 rules, and supports --activate-hooks/--no-hooks."""
        help_res = subprocess.run(
            ["bash", str(self.bootstrap_script), "--help"],
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
        )
        self.assertEqual(help_res.returncode, 0)
        for token in ("polyglot", "--adopt", "--audit", "--json", "--components=", "--activate-hooks", "--no-hooks"):
            self.assertIn(token, help_res.stdout)

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            target = root / "poly"
            res = subprocess.run(
                ["bash", str(self.bootstrap_script), str(target), "--stack=polyglot", "--yes"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            man = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(man.get("stack"), "polyglot")

            bad_cases = [
                [str(target), "--adopt", "--update"],
                [str(target), "--audit"],
                [str(target), "--adopt", "--audit", "--force"],
                [str(target), "--json"],
                [str(target), "--components=baseline"],
                [str(target), "--adopt", "--components=bad"],
                [str(target), "--adopt", "--activate-hooks", "--no-hooks"],
            ]
            for extra in bad_cases:
                bad = subprocess.run(
                    ["bash", str(self.bootstrap_script), *extra],
                    cwd=tmpdir,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(bad.returncode, 2, f"{extra}: {bad.stdout}{bad.stderr}")

            guard = subprocess.run(
                ["bash", str(self.bootstrap_script), ".", "--adopt"],
                cwd=str(self.root_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(guard.returncode, 1)
            self.assertIn("Safety Guard", guard.stdout + guard.stderr)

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
