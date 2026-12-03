"""
Bidirectional unit tests for directive & README verifier (scripts/check_agents_md.py).
"""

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


if __name__ == "__main__":
    unittest.main()
