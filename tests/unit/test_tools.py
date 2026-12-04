"""
Unit tests for Code Review Agent Inspection Tools.
"""

import pathlib
import unittest

from src.models.review import Severity
from src.tools.ast_checker import AstSecurityCheckerTool
from src.tools.secret_scanner import SecretScannerTool
from src.tools.spec_matcher import SpecComplianceTool


class TestSecretScannerTool(unittest.TestCase):
    def setUp(self):
        self.scanner = SecretScannerTool()

    def test_detect_openai_api_key(self):
        code = "OPENAI_KEY = " + '"sk-proj-1234567890abcdef1234567890abcdef1234"'
        findings = self.scanner.scan(code, "test_secrets.py")
        self.assertTrue(len(findings) >= 1)
        self.assertEqual(findings[0].severity, Severity.BLOCKER)
        self.assertIn("Secret", findings[0].title)

    def test_detect_private_key_header(self):
        code = "KEY = " + '"-----BEGIN RSA PRIVATE KEY-----\\nMIIEowIBAAKCAQEA0..."'
        findings = self.scanner.scan(code, "config.py")
        self.assertTrue(len(findings) >= 1)
        self.assertEqual(findings[0].severity, Severity.BLOCKER)

    def test_clean_code_no_secrets(self):
        code = 'import os\napi_key = os.environ.get("OPENAI_API_KEY")'
        findings = self.scanner.scan(code, "safe.py")
        self.assertEqual(len(findings), 0)

    def test_suppress_secrets_with_pragma(self):
        code = 'OPENAI_KEY = "sk-proj-1234567890abcdef1234567890abcdef1234567890abcdef"  # pragma: allowlist secret\nAWS_KEY = "AKIAIOSFODNN7EXAMPLE"  # nosec'
        findings = self.scanner.scan(code, "mock_fixture.py")
        self.assertEqual(len(findings), 0)

    def test_redacts_secrets_across_all_patterns_and_multi_secret_lines(self):
        openai_val = "sk-proj-" + "1234567890abcdef1234567890abcdef1234"
        aws_val = "AKIA" + "IOSFODNN7EXAMPLE"
        pem_tail = "MIIEowIBAAKCAQEA0SECRET"
        pw_val = "my_secret_pw_1234"
        lines = [
            f'OPENAI_KEY = "{openai_val}"',
            f'KEY = "-----BEGIN RSA PRIVATE KEY-----\\n{pem_tail}"',
            f'password = "{pw_val}"',
            f'BOTH = "{openai_val}" + "{aws_val}"',
        ]
        findings = self.scanner.scan("\n".join(lines), "sample.py")
        self.assertGreaterEqual(len(findings), 5)

        for finding in findings:
            self.assertIn("[REDACTED]", finding.message)
            for raw in (openai_val, aws_val, pem_tail, pw_val):
                self.assertNotIn(raw, finding.message)

        pw_finding = next(f for f in findings if f.rule_id == "SEC-004")
        self.assertIn("password", pw_finding.message)

    def test_long_prefix_line_preserves_redacted_marker(self):
        aws_val = "AKIA" + "IOSFODNN7EXAMPLE"
        line = (
            "very_long_descriptive_variable_name_for_production_configuration_object_here = "
            f'"{aws_val}"'
        )
        findings = self.scanner.scan(line, "long_line.py")
        self.assertEqual(len(findings), 1)
        self.assertNotIn(aws_val, findings[0].message)
        self.assertIn("[REDACTED]", findings[0].message)

    def test_suppression_requires_explicit_comment_token_outside_strings(self):
        openai_val = "sk-proj-" + "1234567890abcdef1234567890abcdef1234"
        aws_val = "AKIA" + "IOSFODNN7EXAMPLE"
        pem_tail = "MIIEowIBAAKCAQEA0SECRET"
        pw_val = "my_nosec_password_1234"

        code = "\n".join(
            [
                f'OPENAI_KEY = "{openai_val}"',
                f'KEY = "-----BEGIN RSA PRIVATE KEY-----\\n{pem_tail}"',
                f'nosec_token = "{aws_val}"',
                f'password = "{pw_val}"',
                f'NOTE = "{aws_val}  # nosec"',
                f'AWS_KEY = "{aws_val}"  # nosecurity',
                f'AWS_KEY2 = "{aws_val}"  # not nosec',
                f'MOCK_KEY = "{openai_val}"  # pragma: allowlist secret',
                f'MOCK_AWS = "{aws_val}"  # nosec',
                f'MOCK_AWS2 = "{aws_val}"  # nosec: test fixture',
                f'MOCK_AWS3 = "{aws_val}"  # nosec[SEC-002]',
            ]
        )
        findings = self.scanner.scan(code, "sample.py")
        detected_lines = {f.line_number for f in findings}
        self.assertEqual(detected_lines, {1, 2, 3, 4, 5, 6, 7})

        for finding in findings:
            self.assertIn("[REDACTED]", finding.message)
            for raw in (openai_val, aws_val, pem_tail, pw_val):
                self.assertNotIn(raw, finding.message)


class TestAstSecurityCheckerTool(unittest.TestCase):
    def setUp(self):
        self.checker = AstSecurityCheckerTool()

    def test_detect_eval_usage(self):
        code = "def calculate(expr):\n    return eval(expr)"
        findings = self.checker.scan(code, "calc.py")
        self.assertTrue(
            any(f.severity == Severity.BLOCKER and "eval" in f.message for f in findings)
        )

    def test_detect_exec_usage(self):
        code = "exec(\"import os; os.system('ls')\")"
        findings = self.checker.scan(code, "dynamic.py")
        self.assertTrue(
            any(f.severity == Severity.BLOCKER and "exec" in f.message for f in findings)
        )

    def test_detect_silent_exception_swallow(self):
        code = "try:\n    do_something()\nexcept Exception:\n    pass"
        findings = self.checker.scan(code, "handler.py")
        self.assertTrue(
            any(
                f.severity == Severity.IMPORTANT and "silent" in f.message.lower() for f in findings
            )
        )

    def test_clean_python_code(self):
        code = """
def add(a: int, b: int) -> int:
    try:
        return a + b
    except TypeError as e:
        logger.error(f"Invalid input: {e}")
        raise
"""
        findings = self.checker.scan(code, "math_utils.py")
        self.assertEqual(len(findings), 0)

    def test_repo_scripts_have_zero_ast_findings(self):
        scripts_dir = pathlib.Path(__file__).resolve().parents[2] / "scripts"
        violations: list[str] = []
        for path in sorted(scripts_dir.glob("*.py")):
            findings = self.checker.scan(path.read_text(encoding="utf-8"), f"scripts/{path.name}")
            for finding in findings:
                violations.append(
                    f"{finding.file_path}:{finding.line_number} [{finding.rule_id}] {finding.title}"
                )
        self.assertEqual(violations, [], f"AST findings in scripts/: {violations}")

    def test_skips_non_python_extensions(self):
        cases = [
            ("web/App.tsx", 'import { useState } from "react";\nexport const x: number = 1;'),
            ("web/app.ts", 'import { x } from "y";\nexport const z = eval("1");'),
            ("web/index.js", 'import fs from "fs";\nexport default 1;'),
            ("cmd/main.go", 'package main\nimport "fmt"\nfunc main() { fmt.Println("ok") }'),
        ]
        for file_path, code in cases:
            with self.subTest(file_path=file_path):
                self.assertEqual(self.checker.scan(code, file_path), [])

        upper_py_findings = self.checker.scan("def f(x):\n    return eval(x)\n", "src/Upper.PY")
        self.assertTrue(any(f.rule_id == "AST-001" for f in upper_py_findings))

    def test_empty_file_path_parses_explicit_python_snippets_only(self):
        py_eval = self.checker.scan("def run(x):\n    return eval(x)", "")
        self.assertTrue(
            any(f.rule_id == "AST-001" and f.severity == Severity.BLOCKER for f in py_eval)
        )

        py_multi_import = self.checker.scan(
            'import os, subprocess\nsubprocess.run("ls", shell=True)', ""
        )
        self.assertTrue(
            any(f.rule_id == "AST-003" and f.severity == Severity.BLOCKER for f in py_multi_import)
        )

        self.assertEqual(self.checker.scan('import { x } from "y";', ""), [])
        self.assertEqual(self.checker.scan('import fs from "fs";\nexport default 1;', ""), [])
        self.assertEqual(self.checker.scan('package main\nimport "fmt"\nfunc main() {}', ""), [])

    def test_python_file_syntax_error_emits_ast_000(self):
        findings = self.checker.scan("def bad(:", "src/broken.py")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule_id, "AST-000")
        self.assertEqual(findings[0].severity, Severity.BLOCKER)
        self.assertIn("Syntax Error", findings[0].title)


class TestSpecComplianceTool(unittest.TestCase):
    def setUp(self):
        self.matcher = SpecComplianceTool()

    def test_spec_gherkin_coverage_check(self):
        spec_text = """
### Story 1: User Login
#### Scenario 1.1: Success
Given valid credentials
When user clicks login
Then redirect to dashboard
"""
        # Code missing login redirect
        code_text = "def login(): return True"
        findings = self.matcher.scan(code_text, spec_text)
        # Should flag missing or unverified scenario aspects
        self.assertIsInstance(findings, list)

    def test_spec_matcher_ignores_out_of_scope_and_alternatives(self):
        spec_text = """
## 1. Overview & Scope
- **Summary**: Pure tax calculator
- **Out of Scope**: Returning HTTP 404 responses or JWT Bearer auth handling.

## 2. User Stories & Acceptance Criteria
### Story 1: Tax Calculation
```gherkin
Given subtotal 100 and rate 0.1
When calculate_tax runs
Then return 10.0
```

## 4. Alternatives Considered & Trade-Offs
1. Reject Bearer auth endpoint and 404 handler in CLI-only phase.
"""
        findings = self.matcher.scan(
            "def calculate_tax(amount: float, rate: float) -> float:\n    return amount * rate\n",
            spec_text,
            "src/tax.py",
        )
        self.assertEqual(findings, [])

    def test_spec_matcher_flags_missing_gherkin_scenarios(self):
        spec_text = """
## 2. User Stories & Acceptance Criteria
```gherkin
Given an authenticated user with Bearer JWT
When requesting a missing claim
Then return 404 Not Found
```
"""
        findings = self.matcher.scan(
            "def get_claim(claim_id: str) -> dict:\n    return {'id': claim_id}\n",
            spec_text,
            "src/claims.py",
        )
        rule_ids = {f.rule_id for f in findings}
        self.assertIn("SPEC-001", rule_ids)
        self.assertIn("SPEC-002", rule_ids)


if __name__ == "__main__":
    unittest.main()
