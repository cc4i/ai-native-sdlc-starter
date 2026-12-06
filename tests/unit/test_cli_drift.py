"""Unit tests for `ai-sdlc drift` CLI subcommand."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_sdlc.cli import main


class TestCliDriftUnit(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="cli_drift_test_")
        self.repo = Path(self._tmp.name)
        (self.repo / "docs" / "specs").mkdir(parents=True)
        (self.repo / "docs" / "plans").mkdir(parents=True)
        (self.repo / "src" / "ai_sdlc").mkdir(parents=True)
        (self.repo / "src" / "ai_sdlc" / "mod.py").write_text("VAL = 1\n", encoding="utf-8")
        (self.repo / "sdlc-guard.json").write_text(
            json.dumps({"code_prefixes": ["src/"]}), encoding="utf-8"
        )
        (self.repo / "boundaries.json").write_text(
            json.dumps({"rules": [], "allowlist": {}}), encoding="utf-8"
        )
        (self.repo / "docs" / "specs" / "2026-12-06-demo-design.md").write_text(
            "---\nslug: demo\nkind: spec\nstatus: approved\n---\n\n"
            "Uses `src/ai_sdlc/mod.py`.\n",
            encoding="utf-8",
        )
        (self.repo / "docs" / "plans" / "2026-12-06-demo-plan.md").write_text(
            "---\nslug: demo\nkind: plan\nstatus: approved\n"
            "parent: docs/specs/2026-12-06-demo-design.md\n---\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run_cli(self, *argv: str) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        with (
            patch.object(sys, "argv", ["ai-sdlc", "drift", *argv]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            try:
                main()
                code = 0
            except SystemExit as exc:
                code = int(exc.code) if isinstance(exc.code, int) else 0
        return code, out.getvalue(), err.getvalue()

    def test_clean_json_output_and_schema(self) -> None:
        code, stdout, stderr = self._run_cli(
            "--repo-root", str(self.repo), "--json", "--strict", "--fail-on-warnings"
        )
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["schema_version"], "1.0.0")
        self.assertEqual(Path(payload["repo_root"]).resolve(), self.repo.resolve())
        self.assertEqual(payload["specs_scanned"], 1)
        self.assertEqual(payload["plans_scanned"], 1)
        self.assertEqual(payload["code_files_scanned"], 1)
        self.assertTrue(payload["boundaries_checked"])
        self.assertEqual(payload["summary"], {"error": 0, "warning": 0, "total": 0})
        self.assertTrue(payload["passed"])
        self.assertEqual(payload["findings"], [])

    def test_error_findings_strict_vs_non_strict_exit_codes(self) -> None:
        (self.repo / "docs" / "specs" / "2026-12-06-demo-design.md").write_text(
            "---\nslug: demo\nkind: spec\nstatus: approved\n---\n\n"
            "Uses `src/ai_sdlc/mod.py` and missing `src/ai_sdlc/absent.py`.\n",
            encoding="utf-8",
        )

        # Non-strict exits 0 while printing all drift findings
        code_non_strict, out_non_strict, _ = self._run_cli(
            "--repo-root", str(self.repo), "--format", "json"
        )
        self.assertEqual(code_non_strict, 0)
        payload = json.loads(out_non_strict)
        self.assertFalse(payload["passed"])
        self.assertEqual(payload["summary"]["error"], 1)
        self.assertEqual(payload["findings"][0]["rule_id"], "DRIFT-PATH-MISSING")

        # Strict exits 1 on error findings
        code_strict, _, _ = self._run_cli(
            "--repo-root", str(self.repo), "--json", "--strict"
        )
        self.assertEqual(code_strict, 1)

    def test_warning_findings_strict_and_fail_on_warnings(self) -> None:
        (self.repo / "src" / "ai_sdlc" / "unreferenced.py").write_text("U = 1\n", encoding="utf-8")

        # Warning only with --strict (no --fail-on-warnings) -> exits 0
        code_strict, out_strict, _ = self._run_cli(
            "--repo-root", str(self.repo), "--json", "--strict"
        )
        self.assertEqual(code_strict, 0)
        payload = json.loads(out_strict)
        self.assertTrue(payload["passed"])
        self.assertEqual(payload["summary"], {"error": 0, "warning": 1, "total": 1})

        # Warning with --strict --fail-on-warnings -> exits 1
        code_fail_warn, out_fail_warn, _ = self._run_cli(
            "--repo-root", str(self.repo), "--json", "--strict", "--fail-on-warnings"
        )
        self.assertEqual(code_fail_warn, 1)
        payload_warn = json.loads(out_fail_warn)
        self.assertFalse(payload_warn["passed"])

        # Without --strict, --fail-on-warnings still exits 0
        code_no_strict, _, _ = self._run_cli(
            "--repo-root", str(self.repo), "--json", "--fail-on-warnings"
        )
        self.assertEqual(code_no_strict, 0)

    def test_markdown_and_text_formats(self) -> None:
        (self.repo / "src" / "ai_sdlc" / "unreferenced.py").write_text("U = 1\n", encoding="utf-8")

        code_md, out_md, _ = self._run_cli("--repo-root", str(self.repo))
        self.assertEqual(code_md, 0)
        self.assertIn("DRIFT-CODE-UNTRACED", out_md)
        self.assertIn("unreferenced.py", out_md)

        code_txt, out_txt, _ = self._run_cli(
            "--repo-root", str(self.repo), "--format", "text"
        )
        self.assertEqual(code_txt, 0)
        self.assertIn("DRIFT-CODE-UNTRACED", out_txt)
        self.assertIn("unreferenced.py", out_txt)

    def test_guard_config_override_and_error_exit_code_2(self) -> None:
        custom_guard = self.repo / "custom-guard.json"
        custom_guard.write_text(json.dumps({"code_prefixes": ["app/"]}), encoding="utf-8")
        (self.repo / "app").mkdir()
        (self.repo / "app" / "service.py").write_text("S = 1\n", encoding="utf-8")
        (self.repo / "docs" / "specs" / "2026-12-06-demo-design.md").write_text(
            "---\nslug: demo\nkind: spec\nstatus: approved\n---\n\n"
            "Uses `app/service.py`.\n",
            encoding="utf-8",
        )

        code_ok, out_ok, _ = self._run_cli(
            "--repo-root",
            str(self.repo),
            "--guard-config",
            str(custom_guard),
            "--json",
            "--strict",
            "--fail-on-warnings",
        )
        self.assertEqual(code_ok, 0)
        self.assertTrue(json.loads(out_ok)["passed"])

        # Missing repo root -> exit 2
        code_bad_repo, _, err_bad_repo = self._run_cli(
            "--repo-root", str(self.repo / "nonexistent-dir")
        )
        self.assertEqual(code_bad_repo, 2)
        self.assertTrue(err_bad_repo.strip())

        # Missing guard config -> exit 2
        code_bad_cfg, _, err_bad_cfg = self._run_cli(
            "--repo-root", str(self.repo), "--guard-config", str(self.repo / "missing.json")
        )
        self.assertEqual(code_bad_cfg, 2)
        self.assertTrue(err_bad_cfg.strip())

        # Malformed boundaries.json -> exit 2
        (self.repo / "boundaries.json").write_text("{not json", encoding="utf-8")
        code_bad_bnd, _, err_bad_bnd = self._run_cli("--repo-root", str(self.repo))
        self.assertEqual(code_bad_bnd, 2)
        self.assertTrue(err_bad_bnd.strip())


if __name__ == "__main__":
    unittest.main()
