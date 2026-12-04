"""
Unit tests for ReviewAgent orchestrator.
"""

import unittest

from src.agent.review_agent import ReviewAgent
from src.models.review import Finding, ReviewReport, Severity, Verdict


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


if __name__ == "__main__":
    unittest.main()
