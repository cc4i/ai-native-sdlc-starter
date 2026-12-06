"""
Unit tests for ReviewAgent orchestrator.
"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_sdlc.agent.review_agent import ReviewAgent
from ai_sdlc.models.review import Finding, ReviewReport, Severity, Verdict
from ai_sdlc.tools.diff_parser import DiffParser


class TestReviewAgent(unittest.TestCase):
    def setUp(self):
        self.agent = ReviewAgent()

    def test_verdict_blocked_on_secret(self):
        code = "AWS_KEY = " + '"AKIAIOSFODNN7EXAMPLE"'
        report = self.agent.review_code(code, "config.py")
        self.assertEqual(report.verdict, Verdict.BLOCKED)
        self.assertTrue(any(f.severity == Severity.BLOCKER for f in report.findings))

    def test_verdict_blocked_on_eval(self):
        code = "def run(s):\n    return eval(s)"
        report = self.agent.review_code(code, "executor.py")
        self.assertEqual(report.verdict, Verdict.BLOCKED)

    def test_verdict_changes_requested_on_silent_exception(self):
        code = "try:\n    pass\nexcept Exception:\n    pass"
        report = self.agent.review_code(code, "task.py")
        self.assertEqual(report.verdict, Verdict.CHANGES_REQUESTED)
        self.assertTrue(any(f.severity == Severity.IMPORTANT for f in report.findings))

    def test_verdict_pass_on_clean_code(self):
        code = """
def calculate_tax(amount: float, rate: float) -> float:
    if amount < 0 or rate < 0:
        raise ValueError("Amount and rate must be non-negative")
    return amount * rate
"""
        report = self.agent.review_code(code, "tax.py")
        self.assertEqual(report.verdict, Verdict.PASS)
        self.assertEqual(len(report.findings), 0)

    def test_markdown_report_formatting(self):
        code = 'eval("1+1")'
        report = self.agent.review_code(code, "test.py")
        md = self.agent.render_markdown(report)
        self.assertIn("# PR Review Audit Report", md)
        self.assertIn("BLOCKED", md)
        self.assertIn("Tier 1: Blocker", md)

    def test_render_markdown_tally_uses_blocker_labels(self):
        findings = [
            Finding(severity=Severity.BLOCKER, title="B1", message="m1", rule_id="R-1"),
            Finding(severity=Severity.IMPORTANT, title="I1", message="m2", rule_id="R-2"),
            Finding(severity=Severity.IMPORTANT, title="I2", message="m3", rule_id="R-3"),
            *[
                Finding(severity=Severity.NIT, title=f"N{idx}", message="m", rule_id="R-4")
                for idx in range(7)
            ],
        ]
        report = ReviewReport(
            target_name="PR #10",
            verdict=Verdict.BLOCKED,
            findings=findings,
            summary="Blocked",
        )
        md = self.agent.render_markdown(report)
        self.assertIn("**Severity Tally**: `Blocker: 1, Important: 2, Nit: 5`", md)
        self.assertIn("*Blocker: 1, Important: 2, Nit: 5*", md)
        self.assertNotIn("Consider", md)

    def test_review_diff_honors_added_lines_and_scans_ast_only_on_python(self):
        aws_val = "AKIA" + "IOSFODNN7EXAMPLE"
        slack_val = "xoxb-" + "1234567890-1234567890-AbCdEfGhIjKl"

        legacy_py = "\n".join(
            [
                "def untouched(expr):",
                "    return eval(expr)",
                f'    OLD_KEY = "{aws_val}"',
                "def added():",
                "    return 1",
            ]
        )
        deploy_yml = "\n".join(
            [
                "name: deploy",
                "env:",
                "  MODE: prod",
                f'  SLACK_TOKEN: "{slack_val}"',
            ]
        )
        client_py = "\n".join(
            [
                "import requests",
                "requests.post(",
                "    'https://api.example.com',",
                "    verify=False,",
                ")",
            ]
        )
        diff_text = "\n".join(
            [
                "diff --git a/src/legacy.py b/src/legacy.py",
                "--- a/src/legacy.py",
                "+++ b/src/legacy.py",
                "@@ -3,2 +3,3 @@",
                f'     OLD_KEY = "{aws_val}"',
                " def added():",
                "+    return 1",
                "diff --git a/.github/workflows/deploy.yml b/.github/workflows/deploy.yml",
                "--- a/.github/workflows/deploy.yml",
                "+++ b/.github/workflows/deploy.yml",
                "@@ -3,1 +3,2 @@",
                "   MODE: prod",
                f'+  SLACK_TOKEN: "{slack_val}"',
                "diff --git a/src/client.py b/src/client.py",
                "--- a/src/client.py",
                "+++ b/src/client.py",
                "@@ -3,2 +3,3 @@",
                "     'https://api.example.com',",
                "+    verify=False,",
                " )",
            ]
        )
        parser = DiffParser(diff_text)
        files_content = {
            "src/legacy.py": legacy_py,
            ".github/workflows/deploy.yml": deploy_yml,
            "src/client.py": client_py,
        }

        with patch.object(
            self.agent.ast_checker, "scan", wraps=self.agent.ast_checker.scan
        ) as ast_spy:
            report = self.agent.review_diff(parser, files_content)

        self.assertEqual(report.verdict, Verdict.BLOCKED)
        rule_locs = {(f.rule_id, f.file_path, f.line_number) for f in report.findings}
        self.assertEqual(
            rule_locs,
            {
                ("SEC-008", ".github/workflows/deploy.yml", 4),
                ("AST-008", "src/client.py", 4),
            },
        )
        ast_paths = [call.kwargs.get("file_path") or call.args[1] for call in ast_spy.call_args_list]
        self.assertNotIn(".github/workflows/deploy.yml", ast_paths)

    def test_review_diff_calls_spec_matcher_scan_diff_once_across_split_files(self):
        spec_text = """
## 2. User Stories & Acceptance Criteria
```gherkin
Given an authenticated user with Bearer JWT
When requesting a missing claim
Then return 404 Not Found
```
"""
        diff_text = "\n".join(
            [
                "diff --git a/src/auth.py b/src/auth.py",
                "--- a/src/auth.py",
                "+++ b/src/auth.py",
                "@@ -1,0 +1,2 @@",
                "+def authorize(token: str) -> bool:",
                "+    return bool(token)",
                "diff --git a/src/errors.py b/src/errors.py",
                "--- a/src/errors.py",
                "+++ b/src/errors.py",
                "@@ -1,0 +1,2 @@",
                "+def not_found_status() -> int:",
                "+    return 404",
            ]
        )
        parser = DiffParser(diff_text)
        files_content = {
            "src/auth.py": "def authorize(token: str) -> bool:\n    return bool(token)\n",
            "src/errors.py": "def not_found_status() -> int:\n    return 404\n",
        }
        with patch.object(
            self.agent.spec_matcher, "scan_diff", wraps=self.agent.spec_matcher.scan_diff
        ) as spy_scan_diff:
            report = self.agent.review_diff(parser, files_content, spec_content=spec_text)

        self.assertEqual(spy_scan_diff.call_count, 1)
        self.assertEqual(report.verdict, Verdict.PASS)
        self.assertEqual(report.findings, [])

    def test_review_files_calls_spec_matcher_scan_diff_once(self):
        spec_text = """
## 2. User Stories & Acceptance Criteria
```gherkin
Given an authenticated user with Bearer JWT
When requesting a missing claim
Then return 404 Not Found
```
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "auth.py").write_text("def authorize(token):\n    return bool(token)\n")
            (root / "errors.py").write_text("def not_found_status():\n    return 404\n")
            with patch.object(
                self.agent.spec_matcher, "scan_diff", wraps=self.agent.spec_matcher.scan_diff
            ) as spy_scan_diff:
                report = self.agent.review_files(
                    ["auth.py", "errors.py"], base_dir=str(root), spec_content=spec_text
                )
        self.assertEqual(spy_scan_diff.call_count, 1)
        self.assertEqual(report.verdict, Verdict.PASS)
        self.assertEqual(report.findings, [])

    def test_review_diff_skips_deleted_binary_and_null_byte_files(self):
        diff_text = "\n".join(
            [
                "diff --git a/src/deleted.py b/src/deleted.py",
                "deleted file mode 100644",
                "--- a/src/deleted.py",
                "+++ /dev/null",
                "@@ -1,1 +0,0 @@",
                "-eval(x)",
                "diff --git a/assets/blob.bin b/assets/blob.bin",
                "Binary files a/assets/blob.bin and b/assets/blob.bin differ",
                "diff --git a/src/ok.py b/src/ok.py",
                "--- a/src/ok.py",
                "+++ b/src/ok.py",
                "@@ -1,0 +1,1 @@",
                "+x = 1",
            ]
        )
        parser = DiffParser(diff_text)
        report = self.agent.review_diff(
            parser,
            {
                "src/deleted.py": "eval(x)\n",
                "assets/blob.bin": "\x00\x01eval(x)",
                "src/ok.py": "x = 1\n",
                "src/null_sneak.py": "eval(x)\x00",
            },
        )
        self.assertEqual(report.verdict, Verdict.PASS)
        self.assertEqual(report.findings, [])


if __name__ == "__main__":
    unittest.main()
