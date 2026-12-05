"""
Unit tests for CLI review-pr command.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from ai_sdlc.agent.review_agent import ReviewAgent
from ai_sdlc.cli import main, merge_semantic_report
from ai_sdlc.models.review import Finding, ReviewReport, Severity, Verdict


class TestCliPrUnit(unittest.TestCase):
    def setUp(self):
        self.agent = ReviewAgent()

    def test_review_files_clean(self):
        report = self.agent.review_files(["src/ai_sdlc/cli.py", "src/ai_sdlc/models/review.py"])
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
            file_path="src/ai_sdlc/cli.py",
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
                    file_path="src/ai_sdlc/cli.py",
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
            file_path="src/ai_sdlc/cli.py",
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
        cli_env = os.environ.copy()
        src_path = str(repo_root / "src")
        cli_env["PYTHONPATH"] = f"{src_path}{os.pathsep}{cli_env['PYTHONPATH']}" if cli_env.get("PYTHONPATH") else src_path
        help_res = subprocess.run(
            [sys.executable, "-m", "ai_sdlc.cli", "review-pr", "--help"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            env=cli_env,
        )
        self.assertEqual(help_res.returncode, 0, help_res.stderr)
        self.assertIn("--strict-semantic-important", help_res.stdout)
        self.assertNotIn("--strict-semantic-consider", help_res.stdout)

        alias_res = subprocess.run(
            [
                sys.executable,
                "-m",
                "ai_sdlc.cli",
                "review-pr",
                "--files",
                "src/ai_sdlc/models/review.py",
                "--strict-semantic-consider",
            ],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            env=cli_env,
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
                "ai_sdlc.cli",
                "review-pr",
                "--files",
                "src/ai_sdlc/models/review.py",
                "--strict-semantic-important",
            ],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            env=cli_env,
        )
        self.assertEqual(important_res.returncode, 0, important_res.stderr)
        self.assertEqual(important_res.stderr, "")
        self.assertIn("Blocker: 0, Important: 0, Nit: 0", important_res.stdout)
        self.assertIn("Blocker: 0, Important: 0, Nit: 0", alias_res.stdout)

    @patch("urllib.request.urlopen")
    @patch("ai_sdlc.cli.get_git_diff_text")
    def test_cli_strict_semantic_consider_matches_important_end_to_end(
        self, mock_diff_text, mock_urlopen
    ):
        mock_diff_text.return_value = "diff --git a/src/ai_sdlc/models/review.py b/src/ai_sdlc/models/review.py\n+x = 1\n"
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
                                                "file_path": "src/ai_sdlc/models/review.py",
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
                "src/ai_sdlc/models/review.py",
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

    @patch("ai_sdlc.cli.get_git_diff_text")
    @patch("ai_sdlc.cli.get_git_diff_files")
    def test_diff_mode_scans_non_python_hunks_and_excludes_tests_and_docs(
        self, mock_diff_files, mock_diff_text
    ):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".github" / "workflows").mkdir(parents=True)
            (root / "scripts").mkdir(parents=True)
            (root / "tests" / "unit").mkdir(parents=True)
            (root / "docs").mkdir(parents=True)

            wf = root / ".github" / "workflows" / "deploy.yml"
            slack_tok = "xoxb-" + "123456789012-123456789012-" + "AbCdEfGhIjKlMnOpQrStUvWx"
            wf.write_text(f"jobs:\n  build:\n    env:\n      TOKEN: {slack_tok}\n", encoding="utf-8")

            sh = root / "scripts" / "legacy.py"
            sh.write_text("eval(x)\n# benign edit\n", encoding="utf-8")

            tst = root / "tests" / "unit" / "test_fixture.py"
            tst.write_text(f'TOK = "{slack_tok}"\n', encoding="utf-8")

            doc = root / "docs" / "guide.md"
            doc.write_text(f"Example: {slack_tok}\n", encoding="utf-8")

            bin_file = root / "logo.png"
            bin_file.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00IHDR")

            diff_txt = (
                "diff --git a/.github/workflows/deploy.yml b/.github/workflows/deploy.yml\n"
                "--- a/.github/workflows/deploy.yml\n"
                "+++ b/.github/workflows/deploy.yml\n"
                "@@ -3,0 +4,1 @@\n"
                f"+      TOKEN: {slack_tok}\n"
                "diff --git a/scripts/legacy.py b/scripts/legacy.py\n"
                "--- a/scripts/legacy.py\n"
                "+++ b/scripts/legacy.py\n"
                "@@ -1,1 +1,2 @@\n"
                " eval(x)\n"
                "+# benign edit\n"
                "diff --git a/tests/unit/test_fixture.py b/tests/unit/test_fixture.py\n"
                "--- a/tests/unit/test_fixture.py\n"
                "+++ b/tests/unit/test_fixture.py\n"
                "@@ -0,0 +1,1 @@\n"
                f'+TOK = "{slack_tok}"\n'
                "diff --git a/docs/guide.md b/docs/guide.md\n"
                "--- a/docs/guide.md\n"
                "+++ b/docs/guide.md\n"
                "@@ -0,0 +1,1 @@\n"
                f"+Example: {slack_tok}\n"
                "diff --git a/logo.png b/logo.png\n"
                "Binary files a/logo.png and b/logo.png differ\n"
                "diff --git a/removed.py b/removed.py\n"
                "deleted file mode 100644\n"
                "--- a/removed.py\n"
                "+++ /dev/null\n"
            )
            mock_diff_text.return_value = diff_txt
            mock_diff_files.return_value = [
                ".github/workflows/deploy.yml",
                "scripts/legacy.py",
                "tests/unit/test_fixture.py",
                "docs/guide.md",
                "logo.png",
            ]

            out = io.StringIO()
            err = io.StringIO()
            old_cwd = os.getcwd()
            try:
                os.chdir(root)
                with (
                    patch.object(sys, "argv", ["ai-sdlc", "review-pr", "--base", "origin/main"]),
                    contextlib.redirect_stdout(out),
                    contextlib.redirect_stderr(err),
                    self.assertRaises(SystemExit) as exc,
                ):
                    main()
            finally:
                os.chdir(old_cwd)

        self.assertEqual(exc.exception.code, 1)
        stdout = out.getvalue()
        self.assertIn("SEC-008", stdout)
        self.assertIn(".github/workflows/deploy.yml", stdout)
        self.assertNotIn("AST-001", stdout)
        self.assertNotIn("tests/unit/test_fixture.py", stdout)
        self.assertNotIn("docs/guide.md", stdout)

    @patch("ai_sdlc.cli.get_git_branch", return_value="feat/demo")
    @patch("ai_sdlc.cli.get_git_diff_text")
    @patch("ai_sdlc.cli.get_git_diff_files")
    def test_spec_auto_discovers_spec_before_docs_exclusion(
        self, mock_diff_files, mock_diff_text, _mock_branch
    ):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "docs" / "specs").mkdir(parents=True)
            (root / "docs" / "plans").mkdir(parents=True)
            (root / "src").mkdir(parents=True)
            (root / "docs" / "specs" / "2026-12-05-demo-design.md").write_text(
                "## User Stories\n```gherkin\nScenario: Auth enforcement\n  When request arrives\n  Then enforce jwt bearer auth\n```\n",
                encoding="utf-8",
            )
            (root / "docs" / "plans" / "2026-12-05-demo-plan.md").write_text(
                "---\nstatus: approved\nparent: docs/specs/2026-12-05-demo-design.md\n---\n",
                encoding="utf-8",
            )
            (root / "src" / "app.py").write_text("def noop():\n    return 1\n", encoding="utf-8")

            mock_diff_files.return_value = ["docs/plans/2026-12-05-demo-plan.md", "src/app.py"]
            mock_diff_text.return_value = (
                "diff --git a/src/app.py b/src/app.py\n"
                "--- a/src/app.py\n+++ b/src/app.py\n"
                "@@ -1,0 +1,2 @@\n+def noop():\n+    return 1\n"
            )
            out = io.StringIO()
            err = io.StringIO()
            old_cwd = os.getcwd()
            try:
                os.chdir(root)
                with (
                    patch.object(
                        sys,
                        "argv",
                        ["ai-sdlc", "review-pr", "--base", "origin/main", "--spec", "auto"],
                    ),
                    contextlib.redirect_stdout(out),
                    contextlib.redirect_stderr(err),
                    self.assertRaises(SystemExit) as exc,
                ):
                    main()
            finally:
                os.chdir(old_cwd)

        # SpecComplianceTool flags SPEC-002 (Important -> CHANGES_REQUESTED -> exit 1)
        self.assertEqual(exc.exception.code, 1)
        self.assertIn("SPEC-002", out.getvalue())

    @patch("ai_sdlc.cli.get_git_diff_text")
    @patch("ai_sdlc.cli.get_git_diff_files")
    def test_fail_on_semantic_error_contract(self, mock_diff_files, mock_diff_text):
        mock_diff_files.return_value = ["src/ai_sdlc/models/review.py"]
        mock_diff_text.return_value = (
            "diff --git a/src/ai_sdlc/models/review.py b/src/ai_sdlc/models/review.py\n"
            "--- a/src/ai_sdlc/models/review.py\n"
            "+++ b/src/ai_sdlc/models/review.py\n"
            "@@ -1,0 +1,1 @@\n+# comment\n"
        )

        def run_with_args(argv, env):
            out, err = io.StringIO(), io.StringIO()
            with (
                patch.dict(os.environ, env, clear=True),
                patch.object(sys, "argv", argv),
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(err),
                self.assertRaises(SystemExit) as exc,
            ):
                main()
            return exc.exception.code, out.getvalue(), err.getvalue()

        # 1. --provider auto + --fail-on-semantic-error with no creds -> soft skip exit 0
        c1, _, e1 = run_with_args(
            ["ai-sdlc", "review-pr", "--provider", "auto", "--fail-on-semantic-error"], {}
        )
        self.assertEqual(c1, 0, e1)

        # 2. Explicit --provider gemini missing creds + --fail-on-semantic-error -> exit 2
        c2, _, e2 = run_with_args(
            ["ai-sdlc", "review-pr", "--provider", "gemini", "--fail-on-semantic-error"], {}
        )
        self.assertEqual(c2, 2)
        self.assertIn("GEMINI", e2.upper())

        # 3. Provider HTTP 503 with raw key in message: redacted stderr + exit 2 vs soft-fail exit 0
        secret = "AIza" + "SyDummySecretKeyValue1234567890123456"
        err_503 = urllib.error.HTTPError(
            url=f"https://generativelanguage.googleapis.com/x?key={secret}",
            code=503,
            msg="Service Unavailable",
            hdrs=None,  # type: ignore[arg-type]
            fp=None,
        )
        with patch("urllib.request.urlopen", side_effect=err_503):
            c3, _, e3 = run_with_args(
                ["ai-sdlc", "review-pr", "--provider", "gemini", "--fail-on-semantic-error"],
                {"GEMINI_API_KEY": secret},
            )
            c4, _, e4 = run_with_args(
                ["ai-sdlc", "review-pr", "--provider", "gemini"],
                {"GEMINI_API_KEY": secret},
            )

        self.assertEqual(c3, 2)
        self.assertNotIn(secret, e3)
        self.assertEqual(c4, 0)
        self.assertIn("warning:", e4.lower())
        self.assertNotIn(secret, e4)

    @patch("ai_sdlc.cli.GitHubReviewPublisher.publish_review", return_value=None)
    @patch("ai_sdlc.cli.GitHubReviewPublisher.dismiss_stale_reviews", return_value=1)
    @patch("ai_sdlc.cli.get_git_diff_text")
    @patch("ai_sdlc.cli.get_git_diff_files")
    def test_publish_with_commit_id_calls_dismiss_and_tolerates_403(
        self, mock_diff_files, mock_diff_text, mock_dismiss, mock_publish
    ):
        mock_diff_files.return_value = ["src/ai_sdlc/models/review.py"]
        mock_diff_text.return_value = ""
        out, err = io.StringIO(), io.StringIO()
        argv = [
            "ai-sdlc",
            "review-pr",
            "--files",
            "src/ai_sdlc/models/review.py",
            "--provider",
            "ollama",
            "--commit-id",
            "abc123def456",
            "--publish",
            "--pr-number",
            "99",
            "--repo",
            "acme/proj",
        ]
        with (
            patch.dict(os.environ, {"GITHUB_TOKEN": "tok_test"}, clear=True),
            patch.object(sys, "argv", argv),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as exc,
        ):
            main()

        self.assertEqual(exc.exception.code, 0)
        mock_dismiss.assert_called_once()
        mock_publish.assert_called_once()
        self.assertEqual(mock_publish.call_args.kwargs["payload"]["commit_id"], "abc123def456")


if __name__ == "__main__":
    unittest.main()
