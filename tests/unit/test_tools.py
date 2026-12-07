"""
Unit tests for Code Review Agent Inspection Tools.
"""

import pathlib
import tempfile
import unittest

from ai_sdlc.models.review import Severity
from ai_sdlc.tools.ast_checker import AstSecurityCheckerTool
from ai_sdlc.tools.secret_scanner import SecretScannerTool
from ai_sdlc.tools.spec_matcher import SpecComplianceTool, discover_branch_spec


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

    def test_scan_respects_added_lines_filter(self):
        aws_val = "AKIA" + "IOSFODNN7EXAMPLE"
        openai_val = "sk-proj-" + "1234567890abcdef1234567890abcdef1234"
        code = "\n".join(
            [
                f'OLD_AWS = "{aws_val}"',
                "safe_var = 1",
                f'NEW_OPENAI = "{openai_val}"',
            ]
        )
        findings = self.scanner.scan(code, "app.py", added_lines={3})
        self.assertEqual([f.line_number for f in findings], [3])
        self.assertEqual(findings[0].rule_id, "SEC-001")
        self.assertEqual(self.scanner.scan(code, "app.py", added_lines=set()), [])

    def test_detect_sec_005_to_009_and_enforce_exact_prefix_case(self):
        anthropic_val = "sk-ant-api03-" + "AbCdEfGhIjKlMnOpQrStUvWxYz012345"
        gcp_val = "AIza" + "SyA1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q"
        ghp_val = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
        gh_pat_val = "github_pat_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3"
        slack_val = "xoxb-" + "1234567890-1234567890-AbCdEfGhIjKl"
        stripe_val = "sk_live_" + "51AbCdEfGhIjKlMnOpQrStUvWx"

        code = "\n".join(
            [
                f'ANTHROPIC_CFG = "{anthropic_val}"',
                f'GCP_CFG = "{gcp_val}"',
                f'GH_CFG = "{ghp_val}"',
                f'GH_PAT_CFG = "{gh_pat_val}"',
                f'SLACK_CFG = "{slack_val}"',
                f'STRIPE_CFG = "{stripe_val}"',
            ]
        )
        findings = self.scanner.scan(code, ".github/workflows/deploy.yml")
        rule_ids = {f.rule_id for f in findings}
        for expected in ("SEC-005", "SEC-006", "SEC-007", "SEC-008", "SEC-009"):
            self.assertIn(expected, rule_ids)
        for finding in findings:
            self.assertEqual(finding.severity, Severity.BLOCKER)
            self.assertIn("[REDACTED]", finding.message)
            for raw in (anthropic_val, gcp_val, ghp_val, gh_pat_val, slack_val, stripe_val):
                self.assertNotIn(raw, finding.message)

        lower_gcp = "aiza" + "SyA1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q"
        upper_ghp = "GHP_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
        upper_slack = "XOXB-" + "1234567890-1234567890-AbCdEfGhIjKl"
        upper_stripe = "SK_LIVE_" + "51AbCdEfGhIjKlMnOpQrStUvWx"
        upper_anthropic = "SK-ANT-API03-" + "AbCdEfGhIjKlMnOpQrStUvWxYz012345"

        neg_code = "\n".join(
            [
                f'val_gcp = "{lower_gcp}"',
                f'val_ghp = "{upper_ghp}"',
                f'val_slack = "{upper_slack}"',
                f'val_stripe = "{upper_stripe}"',
            ]
        )
        self.assertEqual(self.scanner.scan(neg_code, "safe.py"), [])

        ant_neg = self.scanner.scan(f'val_ant = "{upper_anthropic}"', "safe.py")
        self.assertFalse(any(f.rule_id == "SEC-005" for f in ant_neg))

    def test_sec_010_dsn_and_placeholder_exemptions_and_password_only_masking(self):
        real_pw = "Sup3rS3cr3tPw9"
        dsn_line = 'DATABASE_URL = "postgres://appuser:' + real_pw + '@db.internal:5432/prod"'
        findings = self.scanner.scan(dsn_line, "config.py")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule_id, "SEC-010")
        self.assertEqual(findings[0].severity, Severity.BLOCKER)
        self.assertIn("postgres://appuser:[REDACTED]@db.internal:5432/prod", findings[0].message)
        self.assertNotIn(real_pw, findings[0].message)

        placeholders = [
            "<password>",
            "${DB_PASS}",
            "{{password}}",
            "password",
            "SECRETPASS",
            "changeme",
            "Placeholder",
            "example",
            "dummy",
            "test",
            "sample",
            "xxx",
            "***",
        ]
        safe_dsns = "\n".join(
            f'DSN_{i} = "' + "postgresql://user:" + ph + '@localhost:5432/db"'
            for i, ph in enumerate(placeholders)
        )
        self.assertEqual(self.scanner.scan(safe_dsns, "README.md"), [])

    def test_sec_011_high_entropy_gated_context_masking_and_exemptions(self):
        high_tok = "x9Km#2pL$" + "7vQ@4zR!8wT5" + "yB3cF6hJ1dG0sA&"
        code = "\n".join(
            [
                f'api_secret = "{high_tok}"',
                f'signing_key: "{high_tok}"',
                f'description = "{high_tok}"',
                'api_secret' + ' = "short_123"',
                'api_secret' + ' = "aaaaaaaaaaaaaaaaaaaaaaaaaaaa"',
                f'suppressed_secret = "{high_tok}"  # nosec',
                f'quoted_secret = "{high_tok}  # nosec"',
            ]
        )
        findings = self.scanner.scan(code, "service.py")
        sec11 = [f for f in findings if f.rule_id == "SEC-011"]
        self.assertEqual([f.line_number for f in sec11], [1, 2, 7])
        for f in sec11:
            self.assertEqual(f.severity, Severity.IMPORTANT)
            self.assertIn("[REDACTED_SECRET]", f.message)
            self.assertNotIn(high_tok, f.message)
            if f.suggestion:
                self.assertNotIn(high_tok, f.suggestion)

        exempt_paths = [
            "uv.lock",
            "package-lock.json",
            "pnpm-lock.yaml",
            "yarn.lock",
            "Cargo.lock",
            "poetry.lock",
            "bootstrap.sh",
            "scripts/bootstrap/corpus.json",
            "scripts/bootstrap/embeds.json",
            "evals/manifest.json",
            "static/app.min.js",
            "static/app.min.css",
            "assets/logo.svg",
            "assets/hero.png",
            "assets/photo.jpg",
            "assets/font.woff2",
        ]
        for path in exempt_paths:
            with self.subTest(path=path):
                res = self.scanner.scan(f'api_secret = "{high_tok}"', path)
                self.assertFalse(any(f.rule_id == "SEC-011" for f in res))

        sha_hex = "a3f5c8e1d9b20476" * 4
        uuid_val = "550e8400-e29b-41d4-a716-446655440000"
        sri_val = "sha256-47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU="
        url_val = "https://auth.example.com/oauth2/v1/token?client=abc123xyz987"
        path_val = "configs/prod/auth/token_signing_key.json"
        excluded_lines = "\n".join(
            [
                f'token = "{sha_hex}"',
                f'token = "{uuid_val}"',
                f'signing_key = "{sri_val}"',
                f'auth_key = "{url_val}"',
                f'private_key = "{path_val}"',
                'api_secret' + ' = "${MY_PROD_API_SECRET_KEY_VALUE}"',
                'api_secret' + ' = "{{PROD_SECRET_TOKEN_HERE}}"',
                'api_secret' + ' = "<INSERT_PROD_SECRET_TOKEN>"',
                'api_secret' + ' = "$MY_PROD_API_SECRET_VAR"',
                'api_secret' + ' = "EXAMPLE_k9mP2vL8nQ4zR7wT5yB3"',
                'api_secret' + ' = "DUMMY_x9Km2pL7vQ4zR8wT5y"',
                'api_secret' + ' = "SAMPLE_x9Km2pL7vQ4zR8wT5y"',
                'api_secret' + ' = "TEST_ONLY_x9Km2pL7vQ4zR8"',
                'api_secret' + ' = "changeme_x9Km2pL7vQ4zR8wT"',
                'api_secret' + ' = "placeholder_x9Km2pL7vQ4z"',
            ]
        )
        excluded_findings = self.scanner.scan(excluded_lines, "config.py")
        self.assertFalse(any(f.rule_id == "SEC-011" for f in excluded_findings))

    def test_sec_002_case_sensitive_boundaries_and_bootstrap_corpus_clean(self):
        b64_line = (
            '"nXUC8CnQdxBZsvu45sQ2byZDacT60Jc6hbrRJVdA3kANvAgOIrRtVMnIjRIJoRa9UGZUQAlHRK+VRCwJu1Vg1Np0UdaQhrRuVdIE"'
        )
        self.assertEqual(self.scanner.scan(b64_line, "bootstrap.sh"), [])

        corpus_block = "\n".join(
            [
                "RELEASE_CORPUS_B64 = (",
                f"    {b64_line}",
                '    "eNrsvduSHMmVrvcqIcxYE8BUVsX5AJC9GwTQ3ZjpRkMASM5sog3pEeFRlYOszJrMLKCLBM10pRuZSWZb+04X2ne61K2eZ7+A9Aj6"',
                ")",
            ]
        )
        self.assertEqual(self.scanner.scan(corpus_block, "bootstrap.sh"), [])

        repo_bootstrap = pathlib.Path(__file__).resolve().parents[2] / "bootstrap.sh"
        self.assertEqual(
            self.scanner.scan(repo_bootstrap.read_text(encoding="utf-8"), "bootstrap.sh"),
            [],
        )

        lower_aws = "akia" + "iosfodnn7example"
        embedded_left = "prefixAKIA" + "IOSFODNN7EXAMPLE"
        embedded_right = "AKIA" + "IOSFODNN7EXAMPLEsuffix"
        task_prefix = "task-" + "1234567890abcdef123456"
        neg_lines = "\n".join(
            [
                f'k1 = "{lower_aws}"',
                f'k2 = "{embedded_left}"',
                f'k3 = "{embedded_right}"',
                f'k4 = "{task_prefix}"',
            ]
        )
        self.assertEqual(self.scanner.scan(neg_lines, "safe.py"), [])

        real_akia = "AKIA" + "IOSFODNN7EXAMPLE"
        real_asia = "ASIA" + "IOSFODNN7EXAMPLE"
        pos_findings = self.scanner.scan(
            f'A = "{real_akia}"\nB = "{real_asia}"',
            "leaked.py",
        )
        self.assertEqual([f.rule_id for f in pos_findings], ["SEC-002", "SEC-002"])

    def test_skips_sdlc_pyz_b64_heredoc_in_bootstrap_but_flags_secrets_outside_blob_and_other_files(
        self,
    ):
        aws_b64 = "AKIA" + "IOSFODNN7EXAMPLE"
        gcp_b64 = "AIza" + "SyA1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q"
        openai_val = "sk-proj-" + "1234567890abcdef1234567890abcdef1234"
        decode_cmd = (
            "python3 -c 'import base64,pathlib,sys; "
            "pathlib.Path(sys.argv[1]).write_bytes(base64.b64decode(sys.stdin.read()))' "
            '"${TMP_DIR}/sdlc.pyz" << \'SDLC_PYZ_B64\''
        )
        clean_pyz_bootstrap = "\n".join(
            [
                "#!/usr/bin/env bash",
                'TMP_DIR="$(mktemp -d)"',
                decode_cmd,
                f"AAAA+{aws_b64}+BBBB",
                f"CCCC/{gcp_b64}/DDDD==",
                "SDLC_PYZ_B64",
                'python3 "${TMP_DIR}/sdlc.pyz" "$@"',
            ]
        )
        self.assertEqual(self.scanner.scan(clean_pyz_bootstrap, "bootstrap.sh"), [])
        self.assertEqual(
            self.scanner.scan(clean_pyz_bootstrap, "bootstrap.sh", added_lines={4, 5}),
            [],
        )

        # Same heredoc in a non-bootstrap file must not bypass scanning
        other_findings = self.scanner.scan(clean_pyz_bootstrap, "scripts/other.sh")
        self.assertEqual({f.rule_id for f in other_findings}, {"SEC-002", "SEC-006"})

        # Secret injected outside SDLC_PYZ_B64 / RELEASE_CORPUS_B64 in bootstrap.sh is still flagged
        leaked_bootstrap = "\n".join(
            [
                "#!/usr/bin/env bash",
                f'LEAK_BEFORE = "{openai_val}"',
                "RELEASE_CORPUS_B64 = (",
                f'    "AAAA+{aws_b64}+BBBB"',
                ")",
                decode_cmd,
                f"AAAA+{aws_b64}+BBBB",
                "SDLC_PYZ_B64",
                f'LEAK_AFTER = "{aws_b64}"',
            ]
        )
        leaked_findings = self.scanner.scan(leaked_bootstrap, "bootstrap.sh")
        self.assertEqual([(f.line_number, f.rule_id) for f in leaked_findings], [(2, "SEC-001"), (9, "SEC-002")])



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

    def test_ast_005_os_system_and_aliases(self):
        code = "\n".join(
            [
                "import os",
                "import os as os_mod",
                "from os import system",
                "from os import system as sys_run",
                'os.system("id")',
                'os_mod.system("whoami")',
                'system("uname")',
                'sys_run("ls")',
            ]
        )
        findings = self.checker.scan(code, "runner.py")
        ast005 = [f for f in findings if f.rule_id == "AST-005"]
        self.assertEqual([f.line_number for f in ast005], [5, 6, 7, 8])
        self.assertTrue(all(f.severity == Severity.BLOCKER for f in ast005))

    def test_ast_006_pickle_load_and_loads(self):
        code = "\n".join(
            [
                "import pickle",
                "import _pickle as cp",
                "from pickle import loads as p_loads",
                "pickle.load(fh)",
                "pickle.loads(data)",
                "cp.loads(data)",
                "p_loads(data)",
            ]
        )
        findings = self.checker.scan(code, "loader.py")
        ast006 = [f for f in findings if f.rule_id == "AST-006"]
        self.assertEqual([f.line_number for f in ast006], [4, 5, 6, 7])
        self.assertTrue(all(f.severity == Severity.BLOCKER for f in ast006))

    def test_ast_007_unsafe_yaml_vs_safe_load(self):
        unsafe = "\n".join(
            [
                "import yaml",
                "from yaml import load",
                "yaml.load(raw)",
                "yaml.load_all(raw)",
                "yaml.load(raw, Loader=yaml.FullLoader)",
                "load(raw)",
            ]
        )
        findings = self.checker.scan(unsafe, "cfg.py")
        ast007 = [f for f in findings if f.rule_id == "AST-007"]
        self.assertEqual([f.line_number for f in ast007], [3, 4, 5, 6])
        self.assertTrue(all(f.severity == Severity.BLOCKER for f in ast007))

        safe = "\n".join(
            [
                "import json",
                "import yaml",
                "from yaml import SafeLoader, load",
                "yaml.safe_load(raw)",
                "yaml.safe_load_all(raw)",
                "yaml.load(raw, Loader=yaml.SafeLoader)",
                "yaml.load(raw, Loader=yaml.CSafeLoader)",
                "load(raw, Loader=SafeLoader)",
                "json.load(fh)",
            ]
        )
        self.assertEqual(self.checker.scan(safe, "safe_cfg.py"), [])

    def test_ast_008_tls_verify_false(self):
        code = "\n".join(
            [
                "import requests",
                "requests.get('https://a.test', verify=False)",
                "requests.get('https://a.test', verify=True)",
                "requests.get('https://a.test')",
                "requests.post(",
                "    'https://b.test',",
                "    verify=False,",
                ")",
            ]
        )
        findings = self.checker.scan(code, "http_client.py")
        ast008 = [f for f in findings if f.rule_id == "AST-008"]
        self.assertEqual([f.line_number for f in ast008], [2, 5])
        self.assertTrue(all(f.severity == Severity.BLOCKER for f in ast008))

    def test_ast_added_lines_multiline_intersection_and_syntax_error(self):
        code = "\n".join(
            [
                "import requests",
                "x = 1",
                "requests.post(",
                "    'https://b.test',",
                "    verify=False,",
                ")",
                "y = 2",
            ]
        )
        hit = self.checker.scan(code, "client.py", added_lines={5})
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0].rule_id, "AST-008")
        self.assertEqual(hit[0].line_number, 5)

        self.assertEqual(self.checker.scan(code, "client.py", added_lines={2, 7}), [])
        self.assertEqual(self.checker.scan(code, "client.py", added_lines=set()), [])

        broken = "x = 1\ndef bad(:\n    pass\n"
        self.assertEqual(self.checker.scan(broken, "broken.py", added_lines={1}), [])
        syn_hit = self.checker.scan(broken, "broken.py", added_lines={2})
        self.assertEqual(len(syn_hit), 1)
        self.assertEqual(syn_hit[0].rule_id, "AST-000")

    def test_ast_multiline_quote_aware_nosec_suppression(self):
        suppressed = "\n".join(
            [
                "import requests",
                "eval(",
                "    expr,  # nosec",
                ")",
                "requests.post(",
                "    'https://b.test',",
                "    verify=False,  # nosec",
                ")",
                "requests.get(",
                "    'https://c.test',",
                "    verify=False,",
                ")  # nosec",
            ]
        )
        self.assertEqual(self.checker.scan(suppressed, "sup.py"), [])

        not_suppressed = "\n".join(
            [
                'doc = """',
                "# nosec",
                '"""',
                'eval("1 # nosec")',
            ]
        )
        findings = self.checker.scan(not_suppressed, "sneaky.py")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule_id, "AST-001")
        self.assertEqual(findings[0].line_number, 4)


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

    def test_scan_diff_aggregates_multi_file_requirements_once(self):
        spec_text = """
## 2. User Stories & Acceptance Criteria
```gherkin
Given an authenticated user with Bearer JWT
When requesting a missing claim
Then return 404 Not Found
```
"""
        files_content = {
            "src/auth.py": "def authorize_request(token: str) -> bool:\n    return bool(token)\n",
            "src/errors.py": "def handle_missing() -> int:\n    return 404\n",
        }
        self.assertEqual(self.matcher.scan_diff(files_content, spec_text), [])

        diff_supplied = self.matcher.scan_diff(
            {"src/auth.py": files_content["src/auth.py"]},
            spec_text,
            diff_text="+def handle_missing():\n+    return 404\n",
        )
        self.assertEqual(diff_supplied, [])

        missing = self.matcher.scan_diff(
            {
                "src/auth.py": files_content["src/auth.py"],
                "src/other.py": "def noop():\n    return 200\n",
            },
            spec_text,
        )
        self.assertEqual([f.rule_id for f in missing], ["SPEC-001"])

    def test_discover_branch_spec_precedence_and_exclusions(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = pathlib.Path(tmpdir)
            plans_dir = root / "docs" / "plans"
            specs_dir = root / "docs" / "specs"
            plans_dir.mkdir(parents=True)
            specs_dir.mkdir(parents=True)

            alpha_spec = specs_dir / "2026-12-03-alpha-design.md"
            beta_spec = specs_dir / "2026-12-04-beta-design.md"
            gamma_spec = specs_dir / "2026-12-05-gamma-design.md"
            for spec in (alpha_spec, beta_spec, gamma_spec):
                spec.write_text("---\nkind: spec\nstatus: approved\n---\n", encoding="utf-8")

            (plans_dir / "00-ROADMAP.md").write_text("# Roadmap\n", encoding="utf-8")
            (plans_dir / "2026-12-01-bugfix-plan.md").write_text(
                "---\nslug: bugfix\nkind: plan\nstatus: in-progress\nparent: none\n---\n",
                encoding="utf-8",
            )
            (plans_dir / "2026-12-03-alpha-plan.md").write_text(
                "---\nslug: alpha\nkind: plan\nstatus: approved\n"
                "parent: docs/specs/2026-12-03-alpha-design.md\n---\n",
                encoding="utf-8",
            )
            (plans_dir / "2026-12-04-beta-plan.md").write_text(
                "---\nslug: beta\nkind: plan\nstatus: in-progress\n"
                "parent: docs/specs/2026-12-04-beta-design.md\n---\n",
                encoding="utf-8",
            )

            # (i) changed plan takes precedence over changed spec
            self.assertEqual(
                discover_branch_spec(
                    root,
                    changed_files=[
                        "docs/plans/2026-12-03-alpha-plan.md",
                        "docs/specs/2026-12-05-gamma-design.md",
                    ],
                ),
                alpha_spec,
            )

            # (ii) changed spec wins when changed plans are 00-ROADMAP or parent: none
            self.assertEqual(
                discover_branch_spec(
                    root,
                    changed_files=[
                        "docs/plans/00-ROADMAP.md",
                        "docs/plans/2026-12-01-bugfix-plan.md",
                        "docs/specs/2026-12-05-gamma-design.md",
                    ],
                ),
                gamma_spec,
            )

            # (iii) branch slug normalization (feat/, fix/, bugfix/, chore/)
            for branch in ("feat/alpha", "fix/alpha", "bugfix/alpha", "chore/alpha"):
                with self.subTest(branch=branch):
                    self.assertEqual(
                        discover_branch_spec(root, changed_files=["src/app.py"], branch_name=branch),
                        alpha_spec,
                    )

            # (iv) latest dated active plan when branch doesn't match
            self.assertEqual(
                discover_branch_spec(
                    root,
                    changed_files=["src/app.py"],
                    branch_name="feat/unrelated",
                ),
                beta_spec,
            )

            # Path traversal rejection in parent: and changed_files
            (root / "README.md").write_text("# Secret outside specs\n", encoding="utf-8")
            (plans_dir / "2026-12-06-evil-plan.md").write_text(
                "---\nslug: evil\nkind: plan\nstatus: in-progress\n"
                "parent: docs/specs/../../README.md\n---\n",
                encoding="utf-8",
            )
            self.assertEqual(
                discover_branch_spec(
                    root,
                    changed_files=[
                        "docs/plans/2026-12-06-evil-plan.md",
                        "docs/specs/../../README.md",
                    ],
                    branch_name="feat/evil",
                ),
                beta_spec,
            )
            # Clear valid active plans and test traversal + empty state strictly
            (plans_dir / "2026-12-03-alpha-plan.md").unlink()
            (plans_dir / "2026-12-04-beta-plan.md").unlink()
            self.assertIsNone(
                discover_branch_spec(
                    root,
                    changed_files=[
                        "docs/plans/2026-12-06-evil-plan.md",
                        "docs/specs/../../README.md",
                    ],
                    branch_name="feat/evil",
                )
            )
            (plans_dir / "2026-12-06-evil-plan.md").unlink()
            self.assertIsNone(discover_branch_spec(root, changed_files=["src/app.py"]))

    def test_discover_branch_spec_stacked_branch_prefers_active_over_shipped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = pathlib.Path(tmpdir)
            plans_dir = root / "docs" / "plans"
            specs_dir = root / "docs" / "specs"
            plans_dir.mkdir(parents=True)
            specs_dir.mkdir(parents=True)

            early_spec = specs_dir / "2026-12-03-early-design.md"
            mid_spec = specs_dir / "2026-12-04-mid-design.md"
            feat_spec = specs_dir / "2026-12-05-feature-design.md"
            for spec in (early_spec, mid_spec, feat_spec):
                spec.write_text("---\nkind: spec\nstatus: approved\n---\n", encoding="utf-8")

            (plans_dir / "2026-12-03-early-plan.md").write_text(
                "---\nslug: early\nkind: plan\nstatus: shipped\n"
                "parent: docs/specs/2026-12-03-early-design.md\n---\n",
                encoding="utf-8",
            )
            (plans_dir / "2026-12-04-mid-plan.md").write_text(
                "---\nslug: mid\nkind: plan\nstatus: approved\n"
                "parent: docs/specs/2026-12-04-mid-design.md\n---\n",
                encoding="utf-8",
            )
            (plans_dir / "2026-12-05-feature-plan.md").write_text(
                "---\nslug: feature\nkind: plan\nstatus: in-progress\n"
                "parent: docs/specs/2026-12-05-feature-design.md\n---\n",
                encoding="utf-8",
            )

            changed = [
                "docs/plans/2026-12-03-early-plan.md",
                "docs/specs/2026-12-03-early-design.md",
                "docs/plans/2026-12-04-mid-plan.md",
                "docs/plans/2026-12-05-feature-plan.md",
                "docs/specs/2026-12-05-feature-design.md",
            ]
            # (1) active + branch-slug match wins over earlier shipped and other active plans
            self.assertEqual(
                discover_branch_spec(root, changed_files=changed, branch_name="feat/feature"),
                feat_spec,
            )
            self.assertEqual(
                discover_branch_spec(root, changed_files=changed, branch_name="feat/mid"),
                mid_spec,
            )
            # (2) active newest-first when branch slug does not match
            self.assertEqual(
                discover_branch_spec(root, changed_files=changed, branch_name="feat/other"),
                feat_spec,
            )

            # (3) shipped + branch-slug match beats other shipped plans when no active plans changed
            (plans_dir / "2026-12-05-feature-plan.md").write_text(
                "---\nslug: feature\nkind: plan\nstatus: shipped\n"
                "parent: docs/specs/2026-12-05-feature-design.md\n---\n",
                encoding="utf-8",
            )
            shipped_changed = [
                "docs/plans/2026-12-03-early-plan.md",
                "docs/plans/2026-12-05-feature-plan.md",
            ]
            self.assertEqual(
                discover_branch_spec(
                    root, changed_files=shipped_changed, branch_name="feat/feature"
                ),
                feat_spec,
            )
            # (4) newest shipped wins when no active or branch match
            self.assertEqual(
                discover_branch_spec(
                    root, changed_files=shipped_changed, branch_name="feat/other"
                ),
                feat_spec,
            )


if __name__ == "__main__":
    unittest.main()
