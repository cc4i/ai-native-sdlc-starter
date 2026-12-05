import contextlib
import io
import json
import os
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

from ai_sdlc.agent import base_reviewer
from ai_sdlc.agent.semantic_reviewer import (
    DEFAULT_OLLAMA_MODEL,
    SEMANTIC_REVIEW_SYSTEM_PROMPT,
    BaseSemanticReviewer,
    ClaudeReviewer,
    GeminiReviewer,
    OllamaReviewer,
    OpenAIReviewer,
    SemanticReviewError,
    _extract_json_block,
    _parse_findings_report,
    _redact_error,
    chunk_diff,
    dedupe_findings,
    get_semantic_reviewer,
)
from ai_sdlc.models import parse_severity
from ai_sdlc.models.review import Finding, Severity, Verdict


class TestSemanticReviewer(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_claude_reviewer_defaults(self):
        reviewer = ClaudeReviewer()
        self.assertEqual(reviewer.model, "claude-sonnet-5")
        self.assertFalse(reviewer.is_available())
        self.assertIsNone(reviewer.review_diff("dummy diff"))

    @patch.dict(os.environ, {}, clear=True)
    def test_openai_reviewer_defaults(self):
        reviewer = OpenAIReviewer()
        self.assertEqual(reviewer.model, "gpt-5")
        self.assertFalse(reviewer.is_available())
        self.assertIsNone(reviewer.review_diff("dummy diff"))

    @patch("urllib.request.urlopen")
    def test_claude_reviewer_network_call_and_nit_cap(self, mock_urlopen):
        reviewer = ClaudeReviewer(api_key="mock_claude_key")
        self.assertTrue(reviewer.is_available())

        findings = [
            {
                "severity": "Blocker",
                "title": "XSS Bug",
                "message": "Raw HTML rendered",
                "file_path": "web.py",
                "line_number": 12,
            },
            {
                "severity": "Important",
                "title": "Timeout",
                "message": "Missing timeout",
                "file_path": "req.py",
                "line_number": 40,
            },
        ]
        for i in range(1, 8):
            findings.append(
                {
                    "severity": "Nit",
                    "title": f"Style {i}",
                    "message": f"Naming {i}",
                    "file_path": "a.py",
                    "line_number": i,
                }
            )

        response_payload = {
            "content": [
                {
                    "text": json.dumps(
                        {
                            "summary": "Claude Code Review completed",
                            "verdict": "CHANGES_REQUESTED",
                            "findings": findings,
                        }
                    )
                }
            ]
        }
        mock_cm = MagicMock()
        mock_cm.read.return_value = json.dumps(response_payload).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_cm

        report = reviewer.review_diff("diff --git a/file b/file")
        self.assertIsNotNone(report)
        self.assertEqual(report.verdict, Verdict.CHANGES_REQUESTED)
        # 1 Blocker + 1 Important + 5 Nits (capped from 7) = 7 findings
        self.assertEqual(len(report.findings), 7)
        self.assertEqual(report.findings[0].severity, Severity.BLOCKER)
        self.assertEqual(report.findings[1].severity, Severity.IMPORTANT)
        self.assertEqual(report.findings[0].rule_id, "CLAUDE-3.7")

        # Fallback on network error
        mock_urlopen.side_effect = Exception("API Timeout")
        self.assertIsNone(reviewer.review_diff("diff content"))

    @patch("urllib.request.urlopen")
    def test_openai_reviewer_network_call(self, mock_urlopen):
        reviewer = OpenAIReviewer(api_key="mock_openai_key")
        self.assertTrue(reviewer.is_available())

        response_payload = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "summary": "OpenAI Review completed",
                                "verdict": "PASS",
                                "findings": [],
                            }
                        )
                    }
                }
            ]
        }
        mock_cm = MagicMock()
        mock_cm.read.return_value = json.dumps(response_payload).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_cm

        report = reviewer.review_diff("diff --git a/file b/file")
        self.assertIsNotNone(report)
        self.assertEqual(report.verdict, Verdict.PASS)

        # Fallback on network error
        mock_urlopen.side_effect = Exception("OpenAI Service Unavailable")
        self.assertIsNone(reviewer.review_diff("diff content"))

    def test_factory_explicit_provider_selection(self):
        r_claude = get_semantic_reviewer(provider="claude", api_key="test_key")
        self.assertIsInstance(r_claude, ClaudeReviewer)

        r_openai = get_semantic_reviewer(provider="openai", api_key="test_key")
        self.assertIsInstance(r_openai, OpenAIReviewer)

        r_gemini = get_semantic_reviewer(provider="gemini", api_key="test_key")
        self.assertIsInstance(r_gemini, GeminiReviewer)

    @patch.dict(os.environ, {}, clear=True)
    def test_factory_auto_detection_priority(self):
        # 1. When ANTHROPIC_API_KEY is present
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-test"}):
            r = get_semantic_reviewer(provider="auto")
            self.assertIsInstance(r, ClaudeReviewer)

        # 2. When OPENAI_API_KEY is present
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-openai-test"}):
            r = get_semantic_reviewer(provider="auto")
            self.assertIsInstance(r, OpenAIReviewer)

        # 3. When GEMINI_API_KEY is present
        with patch.dict(os.environ, {"GEMINI_API_KEY": "gemini-test"}):
            r = get_semantic_reviewer(provider="auto")
            self.assertIsInstance(r, GeminiReviewer)

        # 4. When no keys are present
        with patch.dict(os.environ, {}):
            r = get_semantic_reviewer(provider="auto")
            self.assertIsNone(r)

    def test_system_prompt_enforces_claim_minimality(self):
        prompt = SEMANTIC_REVIEW_SYSTEM_PROMPT.lower()
        self.assertIn("claim-minimality", prompt)
        self.assertIn("speculative", prompt)

    def test_parse_severity_mapping(self):
        cases = [
            ("Blocker", Severity.BLOCKER),
            ("important", Severity.IMPORTANT),
            ("CONSIDER", Severity.IMPORTANT),
            ("Nit", Severity.NIT),
            ("", Severity.IMPORTANT),
            ("Critical", Severity.IMPORTANT),
            (None, Severity.IMPORTANT),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(parse_severity(raw), expected)

        report = _parse_findings_report(
            {
                "summary": "Parsed",
                "verdict": "PASS",
                "findings": [
                    {"title": "Missing severity", "message": "No severity key"},
                    {"severity": "Consider", "title": "Legacy label", "message": "Alias"},
                ],
            },
            default_rule_id="SEMANTIC-TEST",
            model_name="test-model",
        )
        self.assertEqual(report.findings[0].severity, Severity.IMPORTANT)
        self.assertEqual(report.findings[1].severity, Severity.IMPORTANT)

    def test_prompt_uses_blocker_important_nit_ladder(self):
        self.assertIn(
            "- Blocker: Breaks behavior, leaks data, or violates a stated policy.",
            SEMANTIC_REVIEW_SYSTEM_PROMPT,
        )
        self.assertIn(
            "- Important: Real but arguable. Missing guard, fragile assumption.",
            SEMANTIC_REVIEW_SYSTEM_PROMPT,
        )
        self.assertIn(
            "- Nit: Style, naming, minor phrasing (MAX 5 Nits total, then stop).",
            SEMANTIC_REVIEW_SYSTEM_PROMPT,
        )
        self.assertIn(
            '"severity": "Blocker" | "Important" | "Nit",',
            SEMANTIC_REVIEW_SYSTEM_PROMPT,
        )
        self.assertNotIn("Consider", SEMANTIC_REVIEW_SYSTEM_PROMPT)

    def test_model_important_is_not_blocker(self):
        report = _parse_findings_report(
            {
                "summary": "Review",
                "verdict": "CHANGES_REQUESTED",
                "findings": [
                    {
                        "severity": "Important",
                        "title": "Missing guard",
                        "message": "Check input bounds",
                    }
                ],
            },
            default_rule_id="SEMANTIC-TEST",
            model_name="test-model",
        )
        self.assertEqual(len(report.findings), 1)
        self.assertEqual(report.findings[0].severity, Severity.IMPORTANT)
        self.assertNotEqual(report.findings[0].severity, Severity.BLOCKER)

    @patch.dict(os.environ, {}, clear=True)
    def test_ollama_reviewer_defaults_and_scheme_validation(self):
        self.assertEqual(DEFAULT_OLLAMA_MODEL, "qwen2.5-coder:7b")
        reviewer = OllamaReviewer()
        self.assertEqual(reviewer.model, "qwen2.5-coder:7b")
        self.assertEqual(reviewer.host, "http://127.0.0.1:11434")
        self.assertTrue(reviewer.is_available())
        self.assertIsInstance(reviewer, BaseSemanticReviewer)

        https_reviewer = OllamaReviewer(host="https://ollama.internal:11434/")
        self.assertEqual(https_reviewer.host, "https://ollama.internal:11434")

        explicit = get_semantic_reviewer(provider="ollama")
        self.assertIsInstance(explicit, OllamaReviewer)

        for bad_host in (
            "file:///etc/passwd",
            "ftp://localhost:11434",
            "localhost:11434",
            "http://",
        ):
            with self.subTest(bad_host=bad_host):
                with self.assertRaises(ValueError):
                    OllamaReviewer(host=bad_host)

    @patch("urllib.request.urlopen")
    def test_ollama_reviewer_network_call_and_error_recording(self, mock_urlopen):
        reviewer = OllamaReviewer(host="http://127.0.0.1:11434")
        response_payload = {
            "message": {
                "role": "assistant",
                "content": json.dumps(
                    {
                        "summary": "Ollama Review completed",
                        "verdict": "PASS",
                        "findings": [],
                    }
                ),
            },
            "done": True,
        }
        mock_cm = MagicMock()
        mock_cm.read.return_value = json.dumps(response_payload).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_cm

        report = reviewer.review_diff("diff --git a/app.py b/app.py\n+x = 1\n")
        self.assertIsNotNone(report)
        self.assertEqual(report.verdict, Verdict.PASS)
        self.assertIsNone(reviewer.last_error)

        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.full_url, "http://127.0.0.1:11434/api/chat")
        sent_body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(sent_body["model"], "qwen2.5-coder:7b")
        self.assertFalse(sent_body["stream"])
        self.assertEqual(sent_body["format"], "json")

        mock_urlopen.side_effect = urllib.error.URLError("Connection refused")
        with patch.object(reviewer, "_sleep") as mock_sleep:
            with contextlib.redirect_stdout(io.StringIO()):
                fallback = reviewer.review_diff("diff --git a/app.py b/app.py\n+x = 1\n")
        self.assertIsNone(fallback)
        mock_sleep.assert_called_once()
        self.assertIsNotNone(reviewer.last_error)

    @patch.dict(os.environ, {}, clear=True)
    def test_factory_auto_detection_ollama_fourth_fallback(self):
        self.assertIsNone(get_semantic_reviewer(provider="auto"))

        with patch.dict(os.environ, {"OLLAMA_HOST": "http://127.0.0.1:11434"}):
            r = get_semantic_reviewer(provider="auto")
            self.assertIsInstance(r, OllamaReviewer)

        with patch.dict(os.environ, {"OLLAMA_MODEL": "qwen2.5-coder:7b"}):
            r = get_semantic_reviewer(provider="auto")
            self.assertIsInstance(r, OllamaReviewer)

        with patch.dict(
            os.environ,
            {
                "GEMINI_API_KEY": "gemini-test",
                "OLLAMA_HOST": "http://127.0.0.1:11434",
            },
        ):
            r = get_semantic_reviewer(provider="auto")
            self.assertIsInstance(r, GeminiReviewer)

    def test_chunk_diff_file_hunk_line_splitting_and_caps(self):
        # 1. File boundary splitting
        file_a = "diff --git a/a.py b/a.py\n@@ -1,2 +1,2 @@\n+" + ("a = 1\n" * 20)
        file_b = "diff --git a/b.py b/b.py\n@@ -1,2 +1,2 @@\n+" + ("b = 2\n" * 20)
        chunks = chunk_diff(file_a + file_b, max_chunk_chars=200)
        self.assertEqual(len(chunks), 2)
        self.assertIn("diff --git a/a.py", chunks[0])
        self.assertNotIn("diff --git a/b.py", chunks[0])
        self.assertIn("diff --git a/b.py", chunks[1])

        # 2. Single oversized file splits on @@ hunk boundaries and repeats file header
        header = "diff --git a/big.py b/big.py\nindex 111..222 100644\n--- a/big.py\n+++ b/big.py\n"
        hunk_1 = "@@ -1,5 +1,5 @@\n+" + ("line_one = 1\n" * 10)
        hunk_2 = "@@ -50,5 +50,5 @@\n+" + ("line_two = 2\n" * 10)
        hunk_chunks = chunk_diff(header + hunk_1 + hunk_2, max_chunk_chars=250)
        self.assertEqual(len(hunk_chunks), 2)
        self.assertTrue(hunk_chunks[0].startswith("diff --git a/big.py b/big.py\n"))
        self.assertTrue(hunk_chunks[1].startswith("diff --git a/big.py b/big.py\n"))
        self.assertIn("@@ -1,5 +1,5 @@", hunk_chunks[0])
        self.assertIn("@@ -50,5 +50,5 @@", hunk_chunks[1])

        # 3. Single oversized hunk truncates on newline boundary with marker
        giant_hunk = header + "@@ -1,100 +1,100 @@\n" + ("+some_long_identifier = 12345\n" * 40)
        line_chunks = chunk_diff(giant_hunk, max_chunk_chars=300)
        self.assertEqual(len(line_chunks), 1)
        self.assertLessEqual(len(line_chunks[0]), 300)
        self.assertIn("[... diff truncated at 300 chars ...]", line_chunks[0])
        # Verify no line was split mid-line before the truncation marker
        before_marker = line_chunks[0].split("\n[... diff truncated")[0]
        for line in before_marker.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                self.assertEqual(line, "+some_long_identifier = 12345")

        # 4. Cumulative max_total_chars cap
        many_files = "".join(
            f"diff --git a/f{i}.py b/f{i}.py\n@@ -1,1 +1,1 @@\n+x = {i}\n" for i in range(20)
        )
        capped = chunk_diff(many_files, max_chunk_chars=120, max_total_chars=300)
        self.assertLessEqual(sum(len(c) for c in capped), 300)
        self.assertGreaterEqual(len(capped), 2)

    def test_dedupe_findings_global_nit_cap_and_verdict_blocked(self):
        findings = [
            Finding(
                severity=Severity.NIT,
                title="Rename var",
                message="m1",
                file_path="./src/app.py",
                line_number=10,
                rule_id="SEM-1",
            ),
            Finding(
                severity=Severity.IMPORTANT,
                title="Rename var",
                message="upgraded",
                file_path="src/app.py",
                line_number=10,
                rule_id="SEM-1",
            ),
            Finding(
                severity=Severity.BLOCKER,
                title="Auth bypass",
                message="Missing check",
                file_path="src/auth.py",
                line_number=22,
                rule_id="SEM-2",
            ),
            Finding(
                severity=Severity.IMPORTANT,
                title="Auth bypass",
                message="Lower severity duplicate",
                file_path="src/auth.py",
                line_number=22,
                rule_id="SEM-2",
            ),
        ]
        for i in range(8):
            findings.append(
                Finding(
                    severity=Severity.NIT,
                    title=f"Nit {i}",
                    message=f"Style {i}",
                    file_path="src/style.py",
                    line_number=100 + i,
                    rule_id=f"NIT-{i}",
                )
            )
        deduped = dedupe_findings(findings)
        # 1 upgraded Important (not Nit anymore) + 1 Blocker + 5 Nits = 7
        self.assertEqual(len(deduped), 7)
        self.assertEqual(deduped[0].severity, Severity.IMPORTANT)
        self.assertEqual(deduped[1].severity, Severity.BLOCKER)
        self.assertEqual(sum(1 for f in deduped if f.severity == Severity.NIT), 5)

    @patch("urllib.request.urlopen")
    def test_chunked_review_dedupes_across_chunks_and_blocks(self, mock_urlopen):
        reviewer = OpenAIReviewer(api_key="mock_openai_key")
        c1_payload = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "summary": "Chunk 1",
                                "verdict": "PASS",
                                "findings": [
                                    {
                                        "severity": "Important",
                                        "title": "Null deref",
                                        "message": "Check None",
                                        "file_path": "a.py",
                                        "line_number": 5,
                                        "rule_id": "SEM-10",
                                    },
                                    *[
                                        {
                                            "severity": "Nit",
                                            "title": f"Nit {i}",
                                            "message": "style",
                                            "file_path": "a.py",
                                            "line_number": 20 + i,
                                            "rule_id": f"N-{i}",
                                        }
                                        for i in range(4)
                                    ],
                                ],
                            }
                        )
                    }
                }
            ]
        }
        c2_payload = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "summary": "Chunk 2",
                                "verdict": "PASS",
                                "findings": [
                                    {
                                        "severity": "Blocker",
                                        "title": "Null deref",
                                        "message": "Crashes request handler",
                                        "file_path": "./a.py",
                                        "line_number": 5,
                                        "rule_id": "SEM-10",
                                    },
                                    *[
                                        {
                                            "severity": "Nit",
                                            "title": f"Nit B{i}",
                                            "message": "style",
                                            "file_path": "b.py",
                                            "line_number": 30 + i,
                                            "rule_id": f"NB-{i}",
                                        }
                                        for i in range(4)
                                    ],
                                ],
                            }
                        )
                    }
                }
            ]
        }
        cm1 = MagicMock()
        cm1.read.return_value = json.dumps(c1_payload).encode("utf-8")
        cm2 = MagicMock()
        cm2.read.return_value = json.dumps(c2_payload).encode("utf-8")
        mock_urlopen.return_value.__enter__.side_effect = [cm1, cm2]

        diff_a = "diff --git a/a.py b/a.py\n@@ -1,2 +1,2 @@\n+" + ("a = 1\n" * 30)
        diff_b = "diff --git a/b.py b/b.py\n@@ -1,2 +1,2 @@\n+" + ("b = 2\n" * 30)
        report = reviewer.review_diff(diff_a + diff_b, max_chunk_chars=250)
        self.assertIsNotNone(report)
        self.assertEqual(report.verdict, Verdict.BLOCKED)
        # SEM-10 deduped & upgraded to Blocker + global 5-Nit cap across 8 total Nits = 6
        self.assertEqual(len(report.findings), 6)
        self.assertEqual(sum(1 for f in report.findings if f.severity == Severity.BLOCKER), 1)
        self.assertEqual(sum(1 for f in report.findings if f.severity == Severity.NIT), 5)

    def test_base_reviewer_reexports_and_single_entrypoint(self):
        self.assertIs(BaseSemanticReviewer, base_reviewer.BaseSemanticReviewer)
        self.assertIs(SemanticReviewError, base_reviewer.SemanticReviewError)
        self.assertIs(_extract_json_block, base_reviewer._extract_json_block)
        self.assertIs(_parse_findings_report, base_reviewer._parse_findings_report)
        self.assertIs(_redact_error, base_reviewer._redact_error)
        self.assertIs(chunk_diff, base_reviewer.chunk_diff)
        self.assertIs(dedupe_findings, base_reviewer.dedupe_findings)
        self.assertFalse(hasattr(BaseSemanticReviewer, "review_diff_chunked"))


if __name__ == "__main__":
    unittest.main()
