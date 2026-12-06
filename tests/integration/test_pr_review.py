"""
Integration tests for CLI review-pr command execution.

Outputs always go to a temporary directory so the suite never mutates the live
repository (safe under pytest-xdist).
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


def _cli_env(root_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    src_path = str(root_dir / "src")
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{src_path}{os.pathsep}{existing}" if existing else src_path
    return env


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
            "ai_sdlc.cli",
            "review-pr",
            "--files",
            "src/ai_sdlc/cli.py",
            "src/ai_sdlc/models/review.py",
        ]
        result = subprocess.run(
            cmd,
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
            env=_cli_env(self.root_dir),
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
                "ai_sdlc.cli",
                "review-pr",
                "--files",
                "src/ai_sdlc/cli.py",
                "--output",
                str(out_file),
            ]
            result = subprocess.run(
                cmd,
                cwd=str(self.root_dir),
                capture_output=True,
                text=True,
                env=_cli_env(self.root_dir),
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
                "ai_sdlc.cli",
                "review-pr",
                "--files",
                "src/ai_sdlc/cli.py",
                "--inline-json",
                str(out_json),
            ]
            result = subprocess.run(
                cmd,
                cwd=str(self.root_dir),
                capture_output=True,
                text=True,
                env=_cli_env(self.root_dir),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(out_json.exists())
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertIn("body", data)
            self.assertIn("event", data)
            self.assertEqual(data["event"], "COMMENT")
            self.assertIn("comments", data)
        self.assertEqual(self._reviews_status(), before)

    def test_cli_review_pr_diff_mode_hunk_only_end_to_end(self):
        with tempfile.TemporaryDirectory(prefix="pr_review_diff_") as tmpdir:
            repo = Path(tmpdir)
            subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True)

            (repo / ".github" / "workflows").mkdir(parents=True)
            (repo / "tests").mkdir(parents=True)
            (repo / "docs").mkdir(parents=True)
            (repo / "legacy.py").write_text("def legacy(x):\n    return eval(x)\n", encoding="utf-8")
            (repo / "deleted.py").write_text("x = 1\n", encoding="utf-8")
            (repo / ".github" / "workflows" / "deploy.yml").write_text("name: deploy\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

            subprocess.run(["git", "checkout", "-b", "feat/hunk-test"], cwd=repo, check=True, capture_output=True)
            (repo / "legacy.py").write_text(
                "def legacy(x):\n    return eval(x)\n\n# untouched eval above; benign comment added\n",
                encoding="utf-8",
            )
            slack_tok = "xoxb-" + "999999999999-888888888888-" + "ZyXwVuTsRqPoNmLkJiHgFeDc"
            (repo / ".github" / "workflows" / "deploy.yml").write_text(
                f"name: deploy\nenv:\n  SLACK: {slack_tok}\n", encoding="utf-8"
            )
            (repo / "tests" / "test_stub.py").write_text(
                f'STUB = "{slack_tok}"\n', encoding="utf-8"
            )
            (repo / "docs" / "note.md").write_text(f"Note: {slack_tok}\n", encoding="utf-8")
            (repo / "bin.dat").write_bytes(b"\x00\x01\x02binary")
            (repo / "deleted.py").unlink()
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "feat hunk"], cwd=repo, check=True, capture_output=True)

            res = subprocess.run(
                ["python3", "-m", "ai_sdlc.cli", "review-pr", "--base", "main"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                env=_cli_env(self.root_dir),
            )

        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("BLOCKED", res.stdout)
        self.assertIn("SEC-008", res.stdout)
        self.assertIn(".github/workflows/deploy.yml", res.stdout)
        self.assertNotIn("AST-001", res.stdout)
        self.assertNotIn("tests/test_stub.py", res.stdout)
        self.assertNotIn("docs/note.md", res.stdout)


if __name__ == "__main__":
    unittest.main()
