"""
Unit tests for scripts/new-intent.sh (docs-code-alignment spec Scenario 1.1).
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent


class TestNewIntent(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="new_intent_test_")
        self.root = Path(self._tmp.name)
        (self.root / "scripts").mkdir()
        (self.root / "docs" / "intent").mkdir(parents=True)
        (self.root / "docs" / "templates").mkdir(parents=True)
        shutil.copy2(REPO / "scripts" / "new-intent.sh", self.root / "scripts" / "new-intent.sh")
        shutil.copy2(
            REPO / "docs" / "templates" / "intent.template.md",
            self.root / "docs" / "templates" / "intent.template.md",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run(self, title: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", "scripts/new-intent.sh", title],
            cwd=self.root,
            capture_output=True,
            text=True,
            env={**os.environ},
        )

    def _intents(self) -> list[Path]:
        return sorted((self.root / "docs" / "intent").glob("*.md"))

    def test_title_with_slash_ampersand_and_backslash(self) -> None:
        title = "Login A/B test & more \\ edge"
        res = self._run(title)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        files = self._intents()
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].name.endswith("-login-a-b-test-more-edge-intent.md"), files[0].name)
        text = files[0].read_text(encoding="utf-8")
        self.assertIn(f"# Intent: {title}", text)
        self.assertIn("slug: login-a-b-test-more-edge", text)

    def test_hint_names_intent_capture_skill(self) -> None:
        res = self._run("Plain Title")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("/intent-capture", res.stdout)
        self.assertNotIn("grill-me", res.stdout)

    def test_failure_leaves_no_partial_file(self) -> None:
        (self.root / "docs" / "templates" / "intent.template.md").unlink()
        res = self._run("Missing Template")
        self.assertNotEqual(res.returncode, 0)
        self.assertEqual(self._intents(), [], "no empty or partial intent may remain")
        retry_template = REPO / "docs" / "templates" / "intent.template.md"
        shutil.copy2(retry_template, self.root / "docs" / "templates" / "intent.template.md")
        self.assertEqual(self._run("Missing Template").returncode, 0)


if __name__ == "__main__":
    unittest.main()
