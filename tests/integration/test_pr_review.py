"""
Integration tests for CLI review-pr command execution.

Outputs always go to a temporary directory so the suite never mutates the live
repository (safe under pytest-xdist).
"""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path


class TestPrReviewCliIntegration(unittest.TestCase):
    def setUp(self):
        self.root_dir = Path(__file__).resolve().parent.parent.parent

    def _reviews_status(self) -> str:
        return subprocess.run(
            ["git", "status", "--porcelain", "--", "docs/reviews"],
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
        ).stdout

    def test_cli_review_pr_files_clean(self):
        cmd = [
            "python3",
            "-m",
            "src.cli",
            "review-pr",
            "--files",
            "src/cli.py",
            "src/models/review.py",
        ]
        result = subprocess.run(
            cmd,
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, f"Expected clean pass, got: {result.stderr}")
        self.assertIn("Verdict**: `PASS`", result.stdout)

    def test_cli_review_pr_output_file(self):
        before = self._reviews_status()
        with tempfile.TemporaryDirectory(prefix="pr_review_out_") as tmpdir:
            out_file = Path(tmpdir) / "test_temp_audit.md"
            cmd = [
                "python3",
                "-m",
                "src.cli",
                "review-pr",
                "--files",
                "src/cli.py",
                "--output",
                str(out_file),
            ]
            result = subprocess.run(
                cmd,
                cwd=str(self.root_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(out_file.exists())
            content = out_file.read_text(encoding="utf-8")
            self.assertIn("PR Review Audit Report", content)
        self.assertEqual(self._reviews_status(), before)

    def test_cli_review_pr_inline_json_generation(self):
        before = self._reviews_status()
        with tempfile.TemporaryDirectory(prefix="pr_review_json_") as tmpdir:
            out_json = Path(tmpdir) / "test_temp_inline.json"
            cmd = [
                "python3",
                "-m",
                "src.cli",
                "review-pr",
                "--files",
                "src/cli.py",
                "--inline-json",
                str(out_json),
            ]
            result = subprocess.run(
                cmd,
                cwd=str(self.root_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(out_json.exists())
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertIn("body", data)
            self.assertIn("event", data)
            self.assertEqual(data["event"], "COMMENT")
            self.assertIn("comments", data)
        self.assertEqual(self._reviews_status(), before)


if __name__ == "__main__":
    unittest.main()
