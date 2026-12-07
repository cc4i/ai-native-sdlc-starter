"""
Bidirectional unit tests for directive & README verifier (scripts/check_agents_md.py).
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK_SCRIPT = Path(__file__).resolve().parent.parent.parent / "scripts" / "check_agents_md.py"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


class TestCheckAgentsMd(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="check_agents_test_")
        self.repo = Path(self._tmp.name)
        _git(self.repo, "init", "-b", "main")
        _git(self.repo, "config", "user.email", "test@example.com")
        _git(self.repo, "config", "user.name", "Test")
        (self.repo / "src").mkdir()
        (self.repo / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
        (self.repo / "pyproject.toml").write_text(
            '[project]\nname = "demo"\nrequires-python = "!=3.13.*,>=3.14"\n\n'
            '[tool.ruff]\ntarget-version = "py314"\n\n'
            '[tool.mypy]\npython_version = "3.14"\n',
            encoding="utf-8",
        )
        for name in ("AGENTS.md", "README.md"):
            (self.repo / name).write_text(
                f"# {name}\nUses Python 3.14 and `src/app.py`.\n", encoding="utf-8"
            )
        (self.repo / "CLAUDE.md").write_text("@AGENTS.md\n\n# Claude notes\n", encoding="utf-8")
        (self.repo / "DSH.md").write_text("# DSH\nRead AGENTS.md first.\n", encoding="utf-8")
        _git(
            self.repo,
            "add",
            "src/app.py",
            "pyproject.toml",
            "AGENTS.md",
            "CLAUDE.md",
            "DSH.md",
            "README.md",
        )
        _git(self.repo, "commit", "-m", "init")

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, *extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CHECK_SCRIPT), "--repo", str(self.repo), *extra],
            capture_output=True,
            text=True,
        )

    def test_clean_repo_passes_with_complex_requires_python_specifier(self):
        res = self._run()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_broken_backticked_path_fails(self):
        (self.repo / "AGENTS.md").write_text(
            "# AGENTS\nReferences `src/missing_module.py`.\n", encoding="utf-8"
        )
        res = self._run()
        self.assertEqual(res.returncode, 1)
        self.assertIn("src/missing_module.py", res.stdout)

    def test_tool_pin_disagreement_fails(self):
        (self.repo / "pyproject.toml").write_text(
            '[project]\nname = "demo"\nrequires-python = ">=3.14"\n\n'
            '[tool.ruff]\ntarget-version = "py313"\n',
            encoding="utf-8",
        )
        res = self._run()
        self.assertEqual(res.returncode, 1)
        self.assertIn("target-version", res.stdout)

    def test_python_version_mismatch_in_readme_fails(self):
        (self.repo / "README.md").write_text("# README\nRequires Python 3.12.\n", encoding="utf-8")
        res = self._run()
        self.assertEqual(res.returncode, 1)
        self.assertIn("Python 3.12", res.stdout)

    def test_word_ceiling_breach_fails(self):
        (self.repo / "AGENTS.md").write_text(
            "# AGENTS\n" + ("word " * 120) + "\n", encoding="utf-8"
        )
        res = self._run("--word-ceiling", "50")
        self.assertEqual(res.returncode, 1)
        self.assertIn("ceiling", res.stdout)

    def test_adapter_directive_must_reference_agents_md(self):
        (self.repo / "DSH.md").write_text("# DSH\nOwn rules duplicated here.\n", encoding="utf-8")
        res = self._run()
        self.assertEqual(res.returncode, 1)
        self.assertIn("DSH.md: must reference AGENTS.md", res.stdout)

    def _run_without_tomllib(self) -> subprocess.CompletedProcess[str]:
        code = (
            "import runpy, sys\n"
            "sys.modules['tomllib'] = None\n"
            "sys.modules['tomli'] = None\n"
            "script, repo = sys.argv[1], sys.argv[2]\n"
            "sys.argv = [script, '--repo', repo]\n"
            "runpy.run_path(script, run_name='__main__')\n"
        )
        return subprocess.run(
            [sys.executable, "-c", code, str(CHECK_SCRIPT), str(self.repo)],
            capture_output=True,
            text=True,
        )

    def test_pins_checked_without_tomllib(self):
        pyproject_template = (
            "# Project metadata (comment line)\n"
            "[project]\n"
            'name = "demo"  # trailing comment\n'
            'requires-python = "!=3.13.*,>=3.14"\n'
            "dependencies = [\n"
            '    "pyyaml>=6.0",\n'
            "]\n"
            "\n"
            "[dependency-groups]\n"
            'dev = ["pytest>=8.0.0", "ruff>=0.5.0"]\n'
            "\n"
            "[tool.ruff]\n"
            "line-length = 100\n"
            'target-version = "{ruff}"\n'
            'per-file-target-version = {{ "scripts/**/*.py" = "py39" }}\n'
            "\n"
            "[tool.ruff.lint]\n"
            'select = ["E", "F", "W", "I"]\n'
            "\n"
            "[tool.mypy]\n"
            "python_version = '{mypy}'  # quoted with single quotes\n"
            "\n"
            "[[tool.uv.index]]\n"
            'url = "https://pypi.org/simple"\n'
            'target-version = "py000"\n'
            "default = true\n"
        )
        cases = {
            "pins agree": ("py314", "3.14", 0, []),
            "pins disagree": (
                "py313",
                "3.12",
                1,
                ['[tool.ruff] target-version is "py313"', '[tool.mypy] python_version is "3.12"'],
            ),
        }
        for label, (ruff, mypy, expected_rc, expected_msgs) in cases.items():
            with self.subTest(case=label):
                (self.repo / "pyproject.toml").write_text(
                    pyproject_template.format(ruff=ruff, mypy=mypy), encoding="utf-8"
                )
                with_toml = self._run()
                without_toml = self._run_without_tomllib()
                self.assertNotIn("Traceback", without_toml.stderr, without_toml.stderr)
                self.assertEqual(with_toml.returncode, expected_rc, with_toml.stdout + with_toml.stderr)
                self.assertEqual(without_toml.returncode, expected_rc, without_toml.stdout + without_toml.stderr)
                self.assertEqual(without_toml.stdout, with_toml.stdout)
                for msg in expected_msgs:
                    self.assertIn(msg, without_toml.stdout)
                if expected_rc == 0:
                    self.assertIn("Python 3.14 consistent", without_toml.stdout)

    def test_gitignored_eval_last_results_path_allowed_when_missing(self):
        (self.repo / "evals").mkdir()
        (self.repo / "AGENTS.md").write_text(
            "# AGENTS\nRuns `evals/last-results.json`.\n", encoding="utf-8"
        )
        res = self._run()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_apfs_exact_case_missing_agents_md_detected_before_reading(self):
        with tempfile.TemporaryDirectory(prefix="apfs_case_test_") as tmpdir:
            repo = Path(tmpdir)
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "test@example.com")
            _git(repo, "config", "user.name", "Test")
            # Lowercase agents.md with broken path + symlinked CLAUDE.md -> agents.md
            (repo / "agents.md").write_text(
                "# lowercase agents\nDoes not exist `src/phantom.py`.\n",
                encoding="utf-8",
            )
            os.symlink("agents.md", repo / "CLAUDE.md")
            (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
            _git(repo, "add", "agents.md", "CLAUDE.md", "README.md")
            _git(repo, "commit", "-m", "init")

            res = subprocess.run(
                [sys.executable, str(CHECK_SCRIPT), "--repo", str(repo)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("AGENTS.md missing with exact case (found 'agents.md')", res.stdout)
            self.assertNotIn("src/phantom.py", res.stdout)
            self.assertNotIn("CLAUDE.md: must reference AGENTS.md", res.stdout)

            # Even when agents.md is the sole uncommitted file, exact-case error is reported
            solo_dir = Path(tmpdir) / "solo"
            solo_dir.mkdir()
            (solo_dir / "agents.md").write_text("# lowercase only\n", encoding="utf-8")
            res_solo = subprocess.run(
                [sys.executable, str(CHECK_SCRIPT), "--repo", str(solo_dir)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_solo.returncode, 1)
            self.assertIn("AGENTS.md missing with exact case (found 'agents.md')", res_solo.stdout)

    def test_symlinked_adapter_directive_pointing_to_agents_md_passes(self):
        # AGENTS.md deliberately omits literal "AGENTS.md" substring
        (self.repo / "AGENTS.md").write_text(
            "# Root Directives\nUses Python 3.14 and `src/app.py`.\n", encoding="utf-8"
        )
        (self.repo / "CLAUDE.md").unlink()
        (self.repo / "DSH.md").unlink()
        os.symlink("AGENTS.md", self.repo / "CLAUDE.md")
        os.symlink("AGENTS.md", self.repo / "DSH.md")
        res_ok = self._run()
        self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)

        # Symlink pointing to a non-AGENTS file that does not mention AGENTS.md must still fail
        (self.repo / "OTHER.md").write_text("# Other notes\nNo reference.\n", encoding="utf-8")
        (self.repo / "CLAUDE.md").unlink()
        os.symlink("OTHER.md", self.repo / "CLAUDE.md")
        res_bad = self._run()
        self.assertEqual(res_bad.returncode, 1)
        self.assertIn("CLAUDE.md: must reference AGENTS.md", res_bad.stdout)

    def test_agents_md_word_ceiling_from_guard_config_and_cli_override(self):
        (self.repo / "AGENTS.md").write_text(
            "# AGENTS\n" + ("word " * 3800) + "\n", encoding="utf-8"
        )
        # Default 2500 fails
        res_default = self._run()
        self.assertEqual(res_default.returncode, 1)
        self.assertIn("exceeds ceiling of 2500", res_default.stdout)

        # .sdlc/guard.json sets 4500 -> passes
        (self.repo / ".sdlc").mkdir(exist_ok=True)
        (self.repo / ".sdlc" / "guard.json").write_text(
            json.dumps({"agents_md_word_ceiling": 4500}) + "\n", encoding="utf-8"
        )
        res_cfg = self._run()
        self.assertEqual(res_cfg.returncode, 0, res_cfg.stdout + res_cfg.stderr)

        # CLI --word-ceiling 2500 overrides guard.json (4500) -> fails
        res_cli = self._run("--word-ceiling", "2500")
        self.assertEqual(res_cli.returncode, 1)
        self.assertIn("exceeds ceiling of 2500", res_cli.stdout)

        # Fallback sdlc-guard.json also works when .sdlc/guard.json absent
        (self.repo / ".sdlc" / "guard.json").unlink()
        (self.repo / "sdlc-guard.json").write_text(
            json.dumps({"agents_md_word_ceiling": 4500}) + "\n", encoding="utf-8"
        )
        res_legacy_cfg = self._run()
        self.assertEqual(res_legacy_cfg.returncode, 0, res_legacy_cfg.stdout + res_legacy_cfg.stderr)

    def test_invalid_agents_md_word_ceiling_config_fails_exit_1(self):
        (self.repo / ".sdlc").mkdir(exist_ok=True)
        for bad_val in (0, -5, True, False, "4500", 4500.5, None):
            with self.subTest(value=bad_val):
                (self.repo / ".sdlc" / "guard.json").write_text(
                    json.dumps({"agents_md_word_ceiling": bad_val}) + "\n", encoding="utf-8"
                )
                res = self._run()
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                self.assertIn("agents_md_word_ceiling", res.stdout)


if __name__ == "__main__":
    unittest.main()
