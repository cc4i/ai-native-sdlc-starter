"""
Unit tests for CLI review-pr command.
"""

import unittest

from src.agent.review_agent import ReviewAgent
from src.cli import merge_semantic_report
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

    def test_merge_semantic_consider_is_non_blocking_by_default_and_strict_opt_in(self):
        base_pass = ReviewReport(
            target_name="PR Changes",
            verdict=Verdict.PASS,
            findings=[],
            summary="Pass 1 clean",
        )
        advisory = Finding(
            severity=Severity.IMPORTANT,
            title="Consider extra timeout check",
            message="Optional guard suggestion",
            file_path="src/cli.py",
            line_number=10,
            rule_id="GEMINI-3.7",
        )
        sem_consider = ReviewReport(
            target_name="PR Diff (gemini)",
            verdict=Verdict.CHANGES_REQUESTED,
            findings=[advisory],
            summary="1 consider",
        )

        merged = merge_semantic_report(
            ReviewReport(
                target_name=base_pass.target_name,
                verdict=base_pass.verdict,
                findings=list(base_pass.findings),
                summary=base_pass.summary,
            ),
            sem_consider,
            strict_semantic_consider=False,
        )
        self.assertEqual(merged.verdict, Verdict.PASS)
        self.assertEqual(len(merged.findings), 1)
        self.assertIn("non-blocking advisory", merged.summary.lower())

        merged_strict = merge_semantic_report(
            ReviewReport(
                target_name=base_pass.target_name,
                verdict=base_pass.verdict,
                findings=list(base_pass.findings),
                summary=base_pass.summary,
            ),
            sem_consider,
            strict_semantic_consider=True,
        )
        self.assertEqual(merged_strict.verdict, Verdict.CHANGES_REQUESTED)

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
            findings=[advisory, blocker],
            summary="1 blocker",
        )
        merged_blocked = merge_semantic_report(
            ReviewReport(
                target_name=base_pass.target_name,
                verdict=base_pass.verdict,
                findings=list(base_pass.findings),
                summary=base_pass.summary,
            ),
            sem_blocker,
            strict_semantic_consider=False,
        )
        self.assertEqual(merged_blocked.verdict, Verdict.BLOCKED)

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
            pass1_failed, sem_consider, strict_semantic_consider=False
        )
        self.assertEqual(merged_pass1.verdict, Verdict.CHANGES_REQUESTED)


if __name__ == "__main__":
    unittest.main()
