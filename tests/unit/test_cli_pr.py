"""
Unit tests for CLI review-pr command.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.agent.review_agent import ReviewAgent
from src.cli import main, merge_semantic_report
from src.models.review import Finding, ReviewReport, Severity, Verdict


class TestCliPrUnit(unittest.TestCase):
    def setUp(self):
        self.agent = ReviewAgent()

    def test_review_files_clean(self):
        report = self.agent.review_files(["src/cli.py", "src/models/review.py"])
        self.assertEqual(report.verdict, Verdict.PASS)
        self.assertEqual(len(report.findings), 0)

    def test_review_files_with_findings(self):
        # tests/unit/test_agent.py contains intentional eval snippet for testing
        report = self.agent.review_files(["tests/unit/test_agent.py"])
        self.assertEqual(report.verdict, Verdict.BLOCKED)

    def test_merge_semantic_important_is_non_blocking_by_default_and_strict_opt_in(self):
        base_pass = ReviewReport(
            target_name="PR Changes",
            verdict=Verdict.PASS,
            findings=[],
            summary="Pass 1 clean",
        )
        advisory = Finding(
            severity=Severity.IMPORTANT,
            title="Add extra timeout check",
            message="Optional guard suggestion",
            file_path="src/cli.py",
            line_number=10,
            rule_id="GEMINI-3.7",
        )
        sem_important = ReviewReport(
            target_name="PR Diff (gemini)",
            verdict=Verdict.CHANGES_REQUESTED,
            findings=[advisory],
            summary="1 important",
        )

        merged = merge_semantic_report(
            ReviewReport(
                target_name=base_pass.target_name,
                verdict=base_pass.verdict,
                findings=list(base_pass.findings),
                summary=base_pass.summary,
            ),
            sem_important,
            strict_semantic_important=False,
        )
        self.assertEqual(merged.verdict, Verdict.PASS)
        self.assertEqual(len(merged.findings), 1)
        self.assertTrue(
            merged.summary.endswith("(1 non-blocking advisory suggestion(s) from Pass 2).")
        )

        merged_strict = merge_semantic_report(
            ReviewReport(
                target_name=base_pass.target_name,
                verdict=base_pass.verdict,
                findings=list(base_pass.findings),
                summary=base_pass.summary,
            ),
            sem_important,
            strict_semantic_important=True,
        )
        self.assertEqual(merged_strict.verdict, Verdict.CHANGES_REQUESTED)
        self.assertEqual(
            merged_strict.summary,
            "Changes Requested: Strict semantic Important gate flagged 1 advisory finding(s).",
        )

        pass1_failed = ReviewReport(
            target_name="PR Changes",
            verdict=Verdict.CHANGES_REQUESTED,
            findings=[
                Finding(
                    severity=Severity.IMPORTANT,
                    title="Silent exception",
                    message="AST-004",
                    file_path="src/cli.py",
                    rule_id="AST-004",
                )
            ],
            summary="Pass 1 failed",
        )
        merged_pass1 = merge_semantic_report(
            pass1_failed, sem_important, strict_semantic_important=False
        )
        self.assertEqual(merged_pass1.verdict, Verdict.CHANGES_REQUESTED)

    def test_semantic_blocker_blocks_without_strict(self):
        base_pass = ReviewReport(
            target_name="PR Changes",
            verdict=Verdict.PASS,
            findings=[],
            summary="Review PASSED: Zero blockers or security issues detected.",
        )
        blocker = Finding(
            severity=Severity.BLOCKER,
            title="Real SQL injection",
            message="Unparameterized query",
            file_path="src/cli.py",
            line_number=20,
            rule_id="GEMINI-3.7",
        )
        sem_blocker = ReviewReport(
            target_name="PR Diff (gemini)",
            verdict=Verdict.BLOCKED,
            findings=[blocker],
            summary="1 blocker",
        )
        merged = merge_semantic_report(
            base_pass,
            sem_blocker,
            strict_semantic_important=False,
        )
        self.assertEqual(merged.verdict, Verdict.BLOCKED)

    def test_strict_semantic_important_flag_and_hidden_deprecated_alias(self):
        repo_root = Path(__file__).resolve().parents[2]
        help_res = subprocess.run(
            [sys.executable, "-m", "src.cli", "review-pr", "--help"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
        )
        self.assertEqual(help_res.returncode, 0, help_res.stderr)
        self.assertIn("--strict-semantic-important", help_res.stdout)
        self.assertNotIn("--strict-semantic-consider", help_res.stdout)

        alias_res = subprocess.run(
            [
                sys.executable,
                "-m",
                "src.cli",
                "review-pr",
                "--files",
                "src/models/review.py",
                "--strict-semantic-consider",
            ],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
        )
        self.assertEqual(alias_res.returncode, 0, alias_res.stderr)
        self.assertIn(
            "warning: --strict-semantic-consider is deprecated; use --strict-semantic-important",
            alias_res.stderr,
        )

        important_res = subprocess.run(
            [
                sys.executable,
                "-m",
                "src.cli",
                "review-pr",
                "--files",
                "src/models/review.py",
                "--strict-semantic-important",
            ],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
        )
        self.assertEqual(important_res.returncode, 0, important_res.stderr)
        self.assertEqual(important_res.stderr, "")
        self.assertIn("Blocker: 0, Important: 0, Nit: 0", important_res.stdout)
        self.assertIn("Blocker: 0, Important: 0, Nit: 0", alias_res.stdout)

    @patch("urllib.request.urlopen")
    @patch("src.cli.get_git_diff_text")
    def test_cli_strict_semantic_consider_matches_important_end_to_end(
        self, mock_diff_text, mock_urlopen
    ):
        mock_diff_text.return_value = "diff --git a/src/models/review.py b/src/models/review.py\n+x = 1\n"
        gemini_payload = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "summary": "1 important",
                                        "verdict": "CHANGES_REQUESTED",
                                        "findings": [
                                            {
                                                "severity": "Important",
                                                "title": "Guard missing",
                                                "message": "Check input",
                                                "file_path": "src/models/review.py",
                                                "line_number": 10,
                                            }
                                        ],
                                    }
                                )
                            }
                        ]
                    }
                }
            ]
        }
        mock_cm = MagicMock()
        mock_cm.read.return_value = json.dumps(gemini_payload).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_cm

        def run_cli(extra_args):
            out = io.StringIO()
            err = io.StringIO()
            argv = [
                "ai-sdlc",
                "review-pr",
                "--files",
                "src/models/review.py",
                "--provider",
                "gemini",
                "--semantic",
                *extra_args,
            ]
            with (
                patch.dict(os.environ, {"GEMINI_API_KEY": "fake-key"}),
                patch.object(sys, "argv", argv),
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(err),
            ):
                with self.assertRaises(SystemExit) as exc_info:
                    main()
            return exc_info.exception.code, out.getvalue(), err.getvalue()

        default_code, default_out, default_err = run_cli([])
        self.assertEqual(default_code, 0)
        self.assertEqual(default_err, "")
        self.assertIn("(1 non-blocking advisory suggestion(s) from Pass 2).", default_out)

        imp_code, imp_out, imp_err = run_cli(["--strict-semantic-important"])
        self.assertEqual(imp_code, 1)
        self.assertEqual(imp_err, "")
        self.assertIn(
            "Changes Requested: Strict semantic Important gate flagged 1 advisory finding(s).",
            imp_out,
        )

        con_code, con_out, con_err = run_cli(["--strict-semantic-consider"])
        self.assertEqual(con_code, imp_code)
        self.assertIn(
            "warning: --strict-semantic-consider is deprecated; use --strict-semantic-important",
            con_err,
        )
        self.assertIn(
            "Changes Requested: Strict semantic Important gate flagged 1 advisory finding(s).",
            con_out,
        )
        self.assertIn("Blocker: 0, Important: 1, Nit: 0", con_out)


if __name__ == "__main__":
    unittest.main()
