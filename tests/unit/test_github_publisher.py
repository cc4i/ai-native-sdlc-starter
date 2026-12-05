import contextlib
import io
import json
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

from ai_sdlc.models.review import Finding, ReviewReport, Severity, Verdict
from ai_sdlc.tools.diff_parser import DiffParser
from ai_sdlc.tools.github_publisher import AI_REVIEW_MARKER, GitHubReviewPublisher

SAMPLE_DIFF = """diff --git a/src/api.py b/src/api.py
index 1111111..2222222 100644
--- a/src/api.py
+++ b/src/api.py
@@ -10,3 +10,4 @@ def handler():
     a = 1
-    b = 2
+    b = 3
+    c = 4
     return a + b
"""


class TestGitHubReviewPublisher(unittest.TestCase):
    def setUp(self):
        self.publisher = GitHubReviewPublisher(nit_cap=5)
        self.diff_parser = DiffParser(SAMPLE_DIFF)

    def test_calculate_tally_and_format(self):
        findings = [
            Finding(severity=Severity.BLOCKER, title="B1", message="m1"),
            Finding(severity=Severity.IMPORTANT, title="I1", message="m2"),
            Finding(severity=Severity.IMPORTANT, title="I2", message="m3"),
        ]
        # Add 6 nits
        for i in range(6):
            findings.append(Finding(severity=Severity.NIT, title=f"N{i}", message="nit"))

        tally = self.publisher.calculate_tally(findings)
        self.assertEqual(tally["blocker"], 1)
        self.assertEqual(tally["important"], 2)
        self.assertEqual(tally["nit"], 5)  # capped at 5

        tally_line = self.publisher.format_tally_line(findings)
        self.assertEqual(tally_line, "Blocker: 1, Important: 2, Nit: 5")

    def test_build_inline_comment_body_with_suggestion(self):
        finding = Finding(
            severity=Severity.BLOCKER,
            title="Dangerous eval",
            message="Use ast.literal_eval instead",
            suggestion="ast.literal_eval(user_input)",
            rule_id="SEC-001",
        )
        body = self.publisher.build_inline_comment_body(finding)
        self.assertIn("🚨 Blocker: Dangerous eval", body)
        self.assertIn("```suggestion", body)
        self.assertIn("ast.literal_eval(user_input)", body)
        self.assertIn("*Rule: `SEC-001`*", body)

    def test_build_review_payload_partitioning(self):
        f_inline = Finding(
            severity=Severity.BLOCKER,
            title="Syntax Error",
            message="Bad line",
            file_path="src/api.py",
            line_number=11,  # in diff
            suggestion="b = 3",
        )
        f_summary = Finding(
            severity=Severity.IMPORTANT,
            title="Module Config",
            message="Missing config at file top",
            file_path="src/api.py",
            line_number=2,  # outside diff hunk
        )

        report = ReviewReport(
            target_name="PR #1",
            verdict=Verdict.BLOCKED,
            findings=[f_inline, f_summary],
            summary="Review failed due to blocker.",
        )

        payload = self.publisher.build_review_payload(
            report=report, diff_parser=self.diff_parser, commit_id="abc1234"
        )

        self.assertEqual(payload["event"], "COMMENT")
        self.assertEqual(payload["commit_id"], "abc1234")
        self.assertEqual(len(payload["comments"]), 1)
        self.assertEqual(payload["comments"][0]["path"], "src/api.py")
        self.assertEqual(payload["comments"][0]["line"], 11)
        self.assertIn("```suggestion", payload["comments"][0]["body"])

        # Summary finding is in the review body
        self.assertIn("Additional Findings (File / Global Scope)", payload["body"])
        self.assertIn("Missing config at file top", payload["body"])
        self.assertIn("Blocker: 1, Important: 1, Nit: 0", payload["body"])

    def test_build_review_payload_enforces_nit_cap_on_inline_and_summary(self):
        publisher = GitHubReviewPublisher(nit_cap=3)
        findings = [
            Finding(
                severity=Severity.BLOCKER,
                title="Blocker 1",
                message="Critical bug",
                file_path="src/api.py",
                line_number=10,
            ),
            Finding(
                severity=Severity.IMPORTANT,
                title="Important 1",
                message="Edge case",
                file_path="src/api.py",
                line_number=11,
            ),
        ]
        # 6 inline Nits
        for i in range(6):
            findings.append(
                Finding(
                    severity=Severity.NIT,
                    title=f"Inline Nit {i}",
                    message=f"Inline nit msg {i}",
                    file_path="src/api.py",
                    line_number=12,
                )
            )
        # 2 summary Nits (outside diff hunk)
        for i in range(2):
            findings.append(
                Finding(
                    severity=Severity.NIT,
                    title=f"Summary Nit {i}",
                    message=f"Summary nit msg {i}",
                    file_path="src/api.py",
                    line_number=2,
                )
            )

        report = ReviewReport(
            target_name="PR #2",
            verdict=Verdict.BLOCKED,
            findings=findings,
            summary="Mixed findings",
        )
        payload = publisher.build_review_payload(report=report, diff_parser=self.diff_parser)

        self.assertEqual(len(payload["comments"]), 5)
        comment_bodies = [c["body"] for c in payload["comments"]]
        self.assertIn("Blocker 1", comment_bodies[0])
        self.assertIn("Important 1", comment_bodies[1])
        self.assertIn("Inline Nit 0", comment_bodies[2])
        self.assertIn("Inline Nit 1", comment_bodies[3])
        self.assertIn("Inline Nit 2", comment_bodies[4])
        for i in range(3, 6):
            self.assertFalse(any(f"Inline Nit {i}" in b for b in comment_bodies))

        self.assertNotIn("Additional Findings (File / Global Scope)", payload["body"])
        self.assertNotIn("Summary Nit 0", payload["body"])
        self.assertNotIn("Summary Nit 1", payload["body"])
        self.assertIn("Blocker: 1, Important: 1, Nit: 3", payload["body"])

    def test_build_review_payload_shares_nit_cap_between_inline_and_summary(self):
        publisher = GitHubReviewPublisher(nit_cap=3)
        findings = [
            Finding(
                severity=Severity.NIT,
                title="Inline Nit 0",
                message="Inline",
                file_path="src/api.py",
                line_number=11,
            ),
            Finding(
                severity=Severity.IMPORTANT,
                title="Summary Important",
                message="Must consider",
                file_path="src/api.py",
                line_number=2,
            ),
            Finding(
                severity=Severity.NIT,
                title="Summary Nit 0",
                message="Summary 0",
                file_path="src/api.py",
                line_number=2,
            ),
            Finding(
                severity=Severity.NIT,
                title="Summary Nit 1",
                message="Summary 1",
                file_path="src/api.py",
                line_number=2,
            ),
            Finding(
                severity=Severity.NIT,
                title="Summary Nit 2",
                message="Summary 2 dropped",
                file_path="src/api.py",
                line_number=2,
            ),
        ]
        report = ReviewReport(
            target_name="PR #2b",
            verdict=Verdict.CHANGES_REQUESTED,
            findings=findings,
        )
        payload = publisher.build_review_payload(report=report, diff_parser=self.diff_parser)

        self.assertEqual(len(payload["comments"]), 1)
        self.assertIn("Summary Important", payload["body"])
        self.assertIn("Summary Nit 0", payload["body"])
        self.assertIn("Summary Nit 1", payload["body"])
        self.assertNotIn("Summary Nit 2", payload["body"])
        self.assertIn("Blocker: 0, Important: 1, Nit: 3", payload["body"])

    def test_build_review_payload_nit_cap_zero_omits_all_nits(self):
        publisher = GitHubReviewPublisher(nit_cap=0)
        findings = [
            Finding(
                severity=Severity.BLOCKER,
                title="Blocker Only",
                message="Must fix",
                file_path="src/api.py",
                line_number=11,
            ),
            Finding(
                severity=Severity.NIT,
                title="Inline Nit",
                message="Minor",
                file_path="src/api.py",
                line_number=12,
            ),
            Finding(
                severity=Severity.NIT,
                title="Summary Nit",
                message="Minor summary",
                file_path="src/api.py",
                line_number=None,
            ),
        ]
        report = ReviewReport(target_name="PR #3", verdict=Verdict.BLOCKED, findings=findings)
        payload = publisher.build_review_payload(report=report, diff_parser=self.diff_parser)

        self.assertEqual(len(payload["comments"]), 1)
        self.assertIn("Blocker Only", payload["comments"][0]["body"])
        self.assertNotIn("Additional Findings", payload["body"])
        self.assertIn("Blocker: 1, Important: 0, Nit: 0", payload["body"])

    def test_build_review_payload_preserves_dotfile_and_diff_resolved_paths(self):
        dot_diff = """diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index 1111111..2222222 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -4,2 +4,3 @@ jobs:
   test:
+    runs-on: ubuntu-latest
     steps: []
diff --git a/src/api.py b/src/api.py
index 1111111..2222222 100644
--- a/src/api.py
+++ b/src/api.py
@@ -10,2 +10,3 @@ def handler():
     a = 1
+    b = 2
     return a
"""
        parser = DiffParser(dot_diff)
        findings = [
            Finding(
                severity=Severity.IMPORTANT,
                title="CI Pinning",
                message="Pin action SHA",
                file_path=".github/workflows/ci.yml",
                line_number=5,
            ),
            Finding(
                severity=Severity.BLOCKER,
                title="Absolute Path Finding",
                message="Anchored via suffix",
                file_path="/workspace/repo/src/api.py",
                line_number=11,
            ),
        ]
        report = ReviewReport(target_name="PR #4", verdict=Verdict.BLOCKED, findings=findings)
        payload = self.publisher.build_review_payload(report=report, diff_parser=parser)

        self.assertEqual(len(payload["comments"]), 2)
        self.assertEqual(payload["comments"][0]["path"], ".github/workflows/ci.yml")
        self.assertEqual(payload["comments"][1]["path"], "src/api.py")

    def test_inline_badges_use_blocker_important_nit(self):
        blocker_body = self.publisher.build_inline_comment_body(
            Finding(
                severity=Severity.BLOCKER,
                title="B",
                message="m1",
                file_path="src/api.py",
                line_number=10,
            )
        )
        important_body = self.publisher.build_inline_comment_body(
            Finding(
                severity=Severity.IMPORTANT,
                title="I",
                message="m2",
                file_path="src/api.py",
                line_number=11,
            )
        )
        nit_body = self.publisher.build_inline_comment_body(
            Finding(
                severity=Severity.NIT,
                title="N",
                message="m3",
                file_path="src/api.py",
                line_number=12,
            )
        )
        self.assertTrue(blocker_body.startswith("### 🚨 Blocker:"))
        self.assertTrue(important_body.startswith("### ⚠️ Important:"))
        self.assertTrue(nit_body.startswith("### 💡 Nit:"))

        findings = [
            Finding(
                severity=Severity.BLOCKER,
                title="B",
                message="m1",
                file_path="src/api.py",
                line_number=10,
            ),
            Finding(
                severity=Severity.IMPORTANT,
                title="I1",
                message="m2",
                file_path="src/api.py",
                line_number=11,
            ),
            Finding(
                severity=Severity.IMPORTANT,
                title="I2",
                message="m3",
                file_path="src/api.py",
                line_number=12,
            ),
            *[
                Finding(
                    severity=Severity.NIT,
                    title=f"N{idx}",
                    message="m",
                    file_path="src/api.py",
                    line_number=12,
                )
                for idx in range(7)
            ],
        ]
        report = ReviewReport(target_name="PR #5", verdict=Verdict.BLOCKED, findings=findings)
        payload = self.publisher.build_review_payload(report=report, diff_parser=self.diff_parser)
        self.assertIn("Blocker: 1, Important: 2, Nit: 5", payload["body"])
        self.assertNotIn("Consider", payload["body"])
        for comment in payload["comments"]:
            self.assertNotIn("Consider", comment["body"])

    def test_payload_includes_bot_marker_and_preserves_headers(self):
        report = ReviewReport(
            target_name="PR #6",
            verdict=Verdict.PASS,
            findings=[],
            summary="Clean PR.",
        )
        payload = self.publisher.build_review_payload(
            report=report, diff_parser=self.diff_parser, commit_id="deadbeef1234"
        )
        self.assertEqual(payload["event"], "COMMENT")
        self.assertEqual(payload["commit_id"], "deadbeef1234")
        self.assertTrue(payload["body"].startswith(f"{AI_REVIEW_MARKER}\n# PR Review Audit Report"))

    def test_dismiss_stale_reviews_pagination_and_ownership_guard(self):
        page1 = [
            {
                "id": idx,
                "node_id": f"PRR_{idx}",
                "commit_id": "oldsha",
                "state": "COMMENTED",
                "body": "Human comment without bot marker",
            }
            for idx in range(1, 101)
        ]
        page2 = [
            {
                "id": 101,
                "node_id": "PRR_101",
                "commit_id": "oldsha",
                "state": "CHANGES_REQUESTED",
                "body": f"{AI_REVIEW_MARKER}\n# PR Review Audit Report",
            },
            {
                "id": 102,
                "node_id": "PRR_102",
                "commit_id": "newsha",
                "state": "CHANGES_REQUESTED",
                "body": f"{AI_REVIEW_MARKER}\nCurrent commit review",
            },
            {
                "id": 103,
                "node_id": "PRR_103",
                "commit_id": "oldsha",
                "state": "APPROVED",
                "body": f"{AI_REVIEW_MARKER}\nOld approval",
            },
            {
                "id": 104,
                "node_id": "PRR_104",
                "commit_id": "oldsha",
                "state": "DISMISSED",
                "body": f"{AI_REVIEW_MARKER}\nAlready dismissed",
            },
        ]
        calls = []

        def _wrap_cm(cm: MagicMock) -> MagicMock:
            resp = MagicMock()
            resp.__enter__.return_value = cm
            resp.__exit__.return_value = False
            return resp

        def fake_urlopen(req, timeout=30):
            calls.append((req.get_method(), req.full_url, req.data))
            cm = MagicMock()
            if "&page=1" in req.full_url or req.full_url.endswith("?page=1"):
                cm.read.return_value = json.dumps(page1).encode("utf-8")
            elif "&page=2" in req.full_url or req.full_url.endswith("?page=2"):
                cm.read.return_value = json.dumps(page2).encode("utf-8")
            else:
                cm.read.return_value = json.dumps({"state": "DISMISSED"}).encode("utf-8")
            return _wrap_cm(cm)

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            count = self.publisher.dismiss_stale_reviews(
                owner="acme",
                repo="proj",
                pr_number=42,
                current_commit_id="newsha",
                token="ghs_test_secret_token",
            )

        self.assertEqual(count, 2)
        dismiss_urls = [url for method, url, _ in calls if method == "PUT"]
        self.assertEqual(
            dismiss_urls,
            [
                "https://api.github.com/repos/acme/proj/pulls/42/reviews/101/dismissals",
                "https://api.github.com/repos/acme/proj/pulls/42/reviews/103/dismissals",
            ],
        )

    def test_dismiss_stale_reviews_commented_graphql_and_put_fallback(self):
        reviews = [
            {
                "id": 201,
                "node_id": "PRR_commented_ok",
                "commit_id": "oldsha",
                "state": "COMMENTED",
                "body": f"{AI_REVIEW_MARKER}\nOld summary",
            },
            {
                "id": 202,
                "node_id": "PRR_commented_err",
                "commit_id": "oldsha",
                "state": "COMMENTED",
                "body": f"{AI_REVIEW_MARKER}\nOld summary 2",
            },
        ]
        calls = []

        def fake_urlopen(req, timeout=30):
            body_txt = req.data.decode("utf-8") if req.data else ""
            calls.append((req.get_method(), req.full_url, body_txt))
            cm = MagicMock()
            if req.get_method() == "GET":
                cm.read.return_value = json.dumps(reviews).encode("utf-8")
            elif req.full_url.endswith("/graphql"):
                vars_id = json.loads(body_txt)["variables"]["id"]
                if vars_id == "PRR_commented_ok":
                    cm.read.return_value = json.dumps(
                        {"data": {"minimizeComment": {"minimizedComment": {"isMinimized": True}}}}
                    ).encode("utf-8")
                else:
                    cm.read.return_value = json.dumps(
                        {"errors": [{"message": "Subject cannot be minimized"}]}
                    ).encode("utf-8")
            else:
                cm.read.return_value = json.dumps({"id": 202}).encode("utf-8")
            resp = MagicMock()
            resp.__enter__.return_value = cm
            resp.__exit__.return_value = False
            return resp

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            count = self.publisher.dismiss_stale_reviews(
                owner="acme",
                repo="proj",
                pr_number=7,
                current_commit_id="newsha1234567890",
                token="tok_secret",
            )

        self.assertEqual(count, 2)
        put_calls = [(url, data) for method, url, data in calls if method == "PUT"]
        self.assertEqual(len(put_calls), 1)
        self.assertEqual(put_calls[0][0], "https://api.github.com/repos/acme/proj/pulls/7/reviews/202")
        self.assertIn("[Outdated — superseded by commit newsha123456]", json.loads(put_calls[0][1])["body"])

    def test_dismiss_stale_reviews_and_publish_tolerate_403_fork_token(self):
        err_403 = urllib.error.HTTPError(
            url="https://api.github.com/repos/acme/proj/pulls/9/reviews",
            code=403,
            msg="Forbidden",
            hdrs=None,  # type: ignore[arg-type]
            fp=None,
        )
        secret_tok = "ghp_" + "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
        err_buf = io.StringIO()
        with (
            patch("urllib.request.urlopen", side_effect=err_403),
            contextlib.redirect_stderr(err_buf),
        ):
            dismissed = self.publisher.dismiss_stale_reviews(
                owner="acme",
                repo="proj",
                pr_number=9,
                current_commit_id="headsha",
                token=secret_tok,
            )
            posted = self.publisher.publish_review(
                owner="acme",
                repo="proj",
                pr_number=9,
                payload={"body": "hi", "event": "COMMENT", "comments": []},
                token=secret_tok,
            )

        self.assertEqual(dismissed, 0)
        self.assertIsNone(posted)
        self.assertIn("403", err_buf.getvalue())
        self.assertNotIn(secret_tok, err_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
