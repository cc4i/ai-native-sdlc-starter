import contextlib
import io
import json
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

from src.agent.gemini_reviewer import GEMINI_REVIEW_SYSTEM_PROMPT, GeminiReviewer
from src.models.review import Severity, Verdict


class TestGeminiReviewer(unittest.TestCase):
    def test_default_model_is_gemini_3_7_flash(self):
        reviewer = GeminiReviewer()
        self.assertEqual(reviewer.model, "gemini-3.7-flash")

    def test_unconfigured_availability(self):
        reviewer = GeminiReviewer(api_key="")
        self.assertFalse(reviewer.is_available())
        self.assertIsNone(reviewer.review_diff("diff content"))

    def test_parse_json_result_and_nit_cap(self):
        mock_auth = "".join(["mock_", "token_val"])
        reviewer = GeminiReviewer(api_key=mock_auth)
        mock_findings = [
            {
                "severity": "Blocker",
                "title": "Critical Bug",
                "message": "SQL Injection",
                "file_path": "src/db.py",
                "line_number": 10,
            },
            {
                "severity": "Important",
                "title": "Edge Case",
                "message": "Unhandled None",
                "file_path": "src/api.py",
                "line_number": 25,
            },
        ]
        # Add 7 Nits to test the 5-nit cap
        for i in range(1, 8):
            mock_findings.append(
                {
                    "severity": "Nit",
                    "title": f"Style {i}",
                    "message": f"Naming style issue {i}",
                    "file_path": "src/api.py",
                    "line_number": 30 + i,
                }
            )

        mock_result = {
            "summary": "Detected defects and suggestions",
            "verdict": "BLOCKED",
            "findings": mock_findings,
        }

        report = reviewer._parse_json_result(mock_result)
        self.assertEqual(report.verdict, Verdict.BLOCKED)

        # Total findings: 1 Blocker + 1 Important + 5 Nits (capped from 7) = 7 findings
        self.assertEqual(len(report.findings), 7)
        severities = [f.severity for f in report.findings]
        self.assertEqual(severities.count(Severity.BLOCKER), 1)
        self.assertEqual(severities.count(Severity.IMPORTANT), 1)
        self.assertEqual(severities.count(Severity.NIT), 5)

    @patch("urllib.request.urlopen")
    def test_review_diff_network_call_and_fallback(self, mock_urlopen):
        # 1. Test clean response
        mock_auth = "".join(["mock_", "token_val"])
        reviewer = GeminiReviewer(api_key=mock_auth)
        mock_response_data = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {"summary": "Clean diff", "verdict": "PASS", "findings": []}
                                )
                            }
                        ]
                    }
                }
            ]
        }
        mock_cm = MagicMock()
        mock_cm.read.return_value = json.dumps(mock_response_data).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_cm

        report = reviewer.review_diff("diff --git a/file b/file")
        self.assertIsNotNone(report)
        self.assertEqual(report.verdict, Verdict.PASS)

        # 2. Test network error fallback returns None gracefully
        mock_urlopen.side_effect = Exception("Connection refused")
        report_fallback = reviewer.review_diff("diff --git a/file b/file")
        self.assertIsNone(report_fallback)

    def test_gemini_prompt_enforces_claim_minimality(self):
        prompt = GEMINI_REVIEW_SYSTEM_PROMPT.lower()
        self.assertIn("claim-minimality", prompt)
        self.assertIn("speculative", prompt)

    def test_gemini_prompt_ladder(self):
        self.assertIn(
            "- Blocker: Breaks behavior, leaks data, or violates a stated policy.",
            GEMINI_REVIEW_SYSTEM_PROMPT,
        )
        self.assertIn(
            "- Important: Real but arguable. Missing guard, fragile assumption.",
            GEMINI_REVIEW_SYSTEM_PROMPT,
        )
        self.assertIn(
            "- Nit: Style, naming, minor phrasing (MAX 5 Nits total, then stop).",
            GEMINI_REVIEW_SYSTEM_PROMPT,
        )
        self.assertIn(
            '"severity": "Blocker" | "Important" | "Nit",',
            GEMINI_REVIEW_SYSTEM_PROMPT,
        )
        self.assertNotIn("Consider", GEMINI_REVIEW_SYSTEM_PROMPT)

    def test_consider_alias_maps_to_important(self):
        mock_auth = "".join(["mock_", "token_val"])
        reviewer = GeminiReviewer(api_key=mock_auth)
        report = reviewer._parse_json_result(
            {
                "summary": "Legacy alias test",
                "verdict": "CHANGES_REQUESTED",
                "findings": [
                    {
                        "severity": "Consider",
                        "title": "Legacy Consider finding",
                        "message": "Should map to IMPORTANT",
                    },
                    {
                        "title": "Missing severity",
                        "message": "Should default to IMPORTANT",
                    },
                ],
            }
        )
        self.assertEqual(len(report.findings), 2)
        self.assertEqual(report.findings[0].severity, Severity.IMPORTANT)
        self.assertEqual(report.findings[1].severity, Severity.IMPORTANT)

    @patch("urllib.request.urlopen")
    def test_review_diff_sends_api_key_in_header_not_url(self, mock_urlopen):
        test_key = "".join(["AIzaSy", "TestSecretKey123456"])
        reviewer = GeminiReviewer(api_key=test_key)
        mock_response_data = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {"summary": "Clean", "verdict": "PASS", "findings": []}
                                )
                            }
                        ]
                    }
                }
            ]
        }
        mock_cm = MagicMock()
        mock_cm.read.return_value = json.dumps(mock_response_data).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_cm

        report = reviewer.review_diff("diff --git a/a.py b/a.py\n+x = 1\n")
        self.assertIsNotNone(report)

        req = mock_urlopen.call_args[0][0]
        self.assertEqual(
            req.full_url,
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.7-flash:generateContent",
        )
        self.assertNotIn("?key=", req.full_url)
        self.assertNotIn(test_key, req.full_url)
        headers_lower = {k.lower(): v for k, v in req.header_items()}
        self.assertEqual(headers_lower.get("x-goog-api-key"), test_key)

    @patch("urllib.request.urlopen")
    def test_invalid_model_name_returns_none_without_network_call(self, mock_urlopen):
        test_key = "".join(["AIzaSy", "TestSecretKey123456"])
        for bad_model in (
            "gemini-3.7-flash?key=injected",
            "gemini-3.7-flash#fragment",
            "gemini-3.7-flash&x=1",
            "gemini 3.7 flash",
            "   ",
        ):
            with self.subTest(bad_model=bad_model):
                reviewer = GeminiReviewer(model=bad_model, api_key=test_key)
                self.assertIsNone(reviewer.review_diff("diff --git a/a.py b/a.py\n+x = 1\n"))
        mock_urlopen.assert_not_called()

    @patch("urllib.request.urlopen")
    def test_error_logging_redacts_api_key_urls_and_tokens(self, mock_urlopen):
        test_key = "".join(["AIzaSy", "TestSecretKey123456"])
        reviewer = GeminiReviewer(api_key=test_key)

        cases = [
            (
                "http_error",
                urllib.error.HTTPError(
                    url=f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.7-flash:generateContent?key={test_key}",
                    code=403,
                    msg=f"Forbidden for {test_key}",
                    hdrs=None,
                    fp=None,
                ),
                [test_key, "generativelanguage.googleapis.com", "?key="],
                ["HTTP 403", "[REDACTED]"],
            ),
            (
                "url_error",
                urllib.error.URLError(
                    reason=f"Proxy failed at https://proxy.internal/v1?token=supersecret999 with x-goog-api-key: {test_key}"
                ),
                [test_key, "supersecret999", "proxy.internal"],
                ["[REDACTED_URL]", "[REDACTED]"],
            ),
            (
                "generic_exception",
                RuntimeError(
                    f"Auth failed Bearer bearer_secret_xyz and x-api-key=other_secret_val on ?api_key={test_key}"
                ),
                [test_key, "bearer_secret_xyz", "other_secret_val"],
                ["[REDACTED]"],
            ),
        ]

        for label, exc, forbidden_substrings, required_substrings in cases:
            with self.subTest(case=label):
                mock_urlopen.side_effect = exc
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    res = reviewer.review_diff("diff --git a/a.py b/a.py\n+x = 1\n")
                self.assertIsNone(res)
                logged = buf.getvalue()
                for forbidden in forbidden_substrings:
                    self.assertNotIn(forbidden, logged)
                for required in required_substrings:
                    self.assertIn(required, logged)


if __name__ == "__main__":
    unittest.main()
