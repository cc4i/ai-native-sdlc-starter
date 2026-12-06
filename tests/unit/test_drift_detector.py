"""Unit tests for Stage 6 DriftDetector (`ai_sdlc.tools.drift_detector`)."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from ai_sdlc.tools.drift_detector import DriftDetector, DriftFinding, DriftReport

REPO_ROOT = Path(__file__).resolve().parents[2]


class _TempRepoFixture:
    """Helper building a minimal valid SDLC repository in a TemporaryDirectory."""

    def __init__(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="drift_detector_test_")
        self.root = Path(self._tmp.name)
        (self.root / "docs" / "specs").mkdir(parents=True)
        (self.root / "docs" / "plans").mkdir(parents=True)
        (self.root / "src" / "ai_sdlc" / "tools").mkdir(parents=True)
        (self.root / "src" / "ai_sdlc" / "cli.py").write_text(
            "def main() -> None:\n    pass\n", encoding="utf-8"
        )
        (self.root / "src" / "ai_sdlc" / "tools" / "__init__.py").write_text("", encoding="utf-8")
        (self.root / "src" / "ai_sdlc" / "tools" / "sample.py").write_text(
            "class SampleTool:\n    def run(self) -> int:\n        return 0\n\ndef helper() -> bool:\n    return True\n",
            encoding="utf-8",
        )
        (self.root / "sdlc-guard.json").write_text(
            json.dumps({"code_prefixes": ["src/", "scripts/"]}),
            encoding="utf-8",
        )
        (self.root / "boundaries.json").write_text(
            json.dumps(
                {
                    "rules": [
                        {
                            "name": "tools-below-cli",
                            "source_roots": ["src/ai_sdlc/tools"],
                            "forbidden_prefixes": ["ai_sdlc.cli", "src.ai_sdlc.cli"],
                        }
                    ],
                    "allowlist": {},
                }
            ),
            encoding="utf-8",
        )
        self.write_spec(
            "2026-12-06-sample-design.md",
            "---\nslug: sample\nkind: spec\nstatus: approved\n---\n\n"
            "# Sample Spec\n\n"
            "Implements `src/ai_sdlc/tools/sample.py` (`class SampleTool`, `def helper`) "
            "and `src/ai_sdlc/cli.py`.\n",
        )
        self.write_plan(
            "2026-12-06-sample-plan.md",
            "---\nslug: sample\nkind: plan\nstatus: approved\n"
            "parent: docs/specs/2026-12-06-sample-design.md\n---\n\n"
            "# Sample Plan\n",
        )

    def write_spec(self, name: str, content: str) -> Path:
        path = self.root / "docs" / "specs" / name
        path.write_text(content, encoding="utf-8")
        return path

    def write_plan(self, name: str, content: str) -> Path:
        path = self.root / "docs" / "plans" / name
        path.write_text(content, encoding="utf-8")
        return path

    def cleanup(self) -> None:
        self._tmp.cleanup()


class TestDriftDetector(unittest.TestCase):
    def setUp(self) -> None:
        self.fx = _TempRepoFixture()

    def tearDown(self) -> None:
        self.fx.cleanup()

    def test_clean_repo_passes_with_zero_findings(self) -> None:
        report = DriftDetector(self.fx.root).scan(strict=True, fail_on_warnings=True)
        self.assertIsInstance(report, DriftReport)
        self.assertEqual(report.schema_version, "1.0.0")
        self.assertTrue(report.passed)
        self.assertTrue(report.boundaries_checked)
        self.assertEqual(report.specs_scanned, 1)
        self.assertEqual(report.plans_scanned, 1)
        self.assertEqual(report.code_files_scanned, 2)
        self.assertEqual(report.summary, {"error": 0, "warning": 0, "total": 0})
        self.assertEqual(report.findings, [])

    def test_detects_missing_declared_path_in_approved_and_legacy_specs(self) -> None:
        self.fx.write_spec(
            "2026-12-06-missing-design.md",
            "---\nslug: missing\nkind: spec\nstatus: approved\n---\n\n"
            "Create `src/ai_sdlc/missing.py`.\n",
        )
        self.fx.write_plan(
            "2026-12-06-missing-plan.md",
            "---\nslug: missing\nkind: plan\nstatus: approved\n"
            "parent: docs/specs/2026-12-06-missing-design.md\n---\n",
        )
        # Draft spec must be ignored
        self.fx.write_spec(
            "2026-12-06-draft-design.md",
            "---\nslug: draft\nkind: spec\nstatus: draft\n---\n\n"
            "Future `src/ai_sdlc/future_draft.py`.\n",
        )
        # Legacy Approved header must also be scanned
        self.fx.write_spec(
            "099-legacy-approved.md",
            "# Legacy\n**Status**: Approved  \n\nUses `scripts/missing_legacy.py`.\n",
        )
        self.fx.write_plan(
            "099-legacy-approved.md",
            "# Legacy Plan\n**Status**: Completed  \nLinked `specs/099-legacy-approved.md`.\n",
        )

        report = DriftDetector(self.fx.root).scan(strict=True)
        self.assertFalse(report.passed)
        missing_findings = [f for f in report.findings if f.rule_id == "DRIFT-PATH-MISSING"]
        self.assertEqual(len(missing_findings), 2)
        self.assertTrue(all(isinstance(f, DriftFinding) for f in missing_findings))
        self.assertTrue(all(f.severity == "error" for f in missing_findings))
        self.assertTrue(all(f.category == "missing_declared_path" for f in missing_findings))
        code_refs = {f.code_ref for f in missing_findings}
        self.assertEqual(code_refs, {"src/ai_sdlc/missing.py:1", "scripts/missing_legacy.py:1"})
        self.assertFalse(any("future_draft.py" in f.code_ref for f in report.findings))

    def test_detects_missing_declared_python_symbols(self) -> None:
        self.fx.write_spec(
            "2026-12-06-sample-design.md",
            "---\nslug: sample\nkind: spec\nstatus: approved\n---\n\n"
            "- `src/ai_sdlc/tools/sample.py` defines `class SampleTool`, `def run`, `def helper`.\n"
            "- `src/ai_sdlc/tools/sample.py` must expose `class MissingClass` and `def missing_fn`.\n"
            "- `src/ai_sdlc/cli.py` defines `def main`.\n",
        )

        report = DriftDetector(self.fx.root).scan(strict=True)
        self.assertFalse(report.passed)
        sym_findings = [f for f in report.findings if f.rule_id == "DRIFT-SYMBOL-MISSING"]
        self.assertEqual(len(sym_findings), 2)
        self.assertTrue(all(f.severity == "error" for f in sym_findings))
        msgs = "\n".join(f.message for f in sym_findings)
        self.assertIn("MissingClass", msgs)
        self.assertIn("missing_fn", msgs)
        self.assertNotIn("SampleTool", msgs)
        self.assertNotIn("helper", msgs)

    def test_detects_unimplemented_spec_and_untraced_code(self) -> None:
        self.fx.write_spec(
            "2026-12-06-unimpl-design.md",
            "---\nslug: unimpl\nkind: spec\nstatus: approved\n---\n\n"
            "# Unimplemented Spec\n\nNo plan and no code files yet.\n",
        )
        (self.fx.root / "src" / "ai_sdlc" / "orphan.py").write_text("X = 1\n", encoding="utf-8")
        # Excluded directories / files must never trigger DRIFT-CODE-UNTRACED
        (self.fx.root / "scripts" / "templates").mkdir(parents=True)
        (self.fx.root / "scripts" / "templates" / "tpl.py").write_text("T = 1\n", encoding="utf-8")
        (self.fx.root / "src" / "ai_sdlc" / "tests").mkdir(parents=True)
        (self.fx.root / "src" / "ai_sdlc" / "tests" / "helper.py").write_text(
            "H = 1\n", encoding="utf-8"
        )

        report_default = DriftDetector(self.fx.root).scan(strict=True, fail_on_warnings=False)
        self.assertTrue(report_default.passed)
        self.assertEqual(report_default.summary["error"], 0)
        self.assertEqual(report_default.summary["warning"], 2)

        report_strict_warn = DriftDetector(self.fx.root).scan(strict=True, fail_on_warnings=True)
        self.assertFalse(report_strict_warn.passed)
        by_rule = {f.rule_id: f for f in report_strict_warn.findings}
        self.assertIn("DRIFT-SPEC-UNIMPLEMENTED", by_rule)
        self.assertIn("DRIFT-CODE-UNTRACED", by_rule)
        self.assertEqual(by_rule["DRIFT-SPEC-UNIMPLEMENTED"].severity, "warning")
        self.assertEqual(by_rule["DRIFT-CODE-UNTRACED"].severity, "warning")
        self.assertIn("orphan.py", by_rule["DRIFT-CODE-UNTRACED"].code_ref)

    def test_detects_boundary_violations_and_honors_allowlist(self) -> None:
        bad_file = self.fx.root / "src" / "ai_sdlc" / "tools" / "leaky.py"
        bad_file.write_text("from ai_sdlc.cli import main\n", encoding="utf-8")
        self.fx.write_spec(
            "2026-12-06-sample-design.md",
            "---\nslug: sample\nkind: spec\nstatus: approved\n---\n\n"
            "Uses `src/ai_sdlc/tools/sample.py`, `src/ai_sdlc/tools/leaky.py`, `src/ai_sdlc/cli.py`.\n",
        )

        report = DriftDetector(self.fx.root).scan(strict=True)
        self.assertFalse(report.passed)
        boundary_findings = [f for f in report.findings if f.rule_id == "DRIFT-BOUNDARY"]
        self.assertEqual(len(boundary_findings), 1)
        self.assertEqual(boundary_findings[0].severity, "error")
        self.assertEqual(boundary_findings[0].code_ref, "src/ai_sdlc/tools/leaky.py:1")

        # Allowlist count 1 tolerates 1 legacy import
        (self.fx.root / "boundaries.json").write_text(
            json.dumps(
                {
                    "rules": [
                        {
                            "name": "tools-below-cli",
                            "source_roots": ["src/ai_sdlc/tools"],
                            "forbidden_prefixes": ["ai_sdlc.cli", "src.ai_sdlc.cli"],
                        }
                    ],
                    "allowlist": {"src/ai_sdlc/tools/leaky.py": {"ai_sdlc.cli": 1}},
                }
            ),
            encoding="utf-8",
        )
        ok_report = DriftDetector(self.fx.root).scan(strict=True, fail_on_warnings=True)
        self.assertTrue(ok_report.passed)
        self.assertEqual(ok_report.summary["total"], 0)

        # Relative upward import exceeding allowlist fails (1 new src.ai_sdlc.cli violation)
        bad_file.write_text(
            "from ai_sdlc.cli import main\nfrom .. import cli\n", encoding="utf-8"
        )
        grown_rel = DriftDetector(self.fx.root).scan(strict=True)
        self.assertFalse(grown_rel.passed)
        rel_findings = [f for f in grown_rel.findings if f.rule_id == "DRIFT-BOUNDARY"]
        self.assertEqual(len(rel_findings), 1)
        self.assertEqual(rel_findings[0].code_ref, "src/ai_sdlc/tools/leaky.py:2")

        # Second ai_sdlc.cli import exceeds allowlist count=1 -> flags both imports
        bad_file.write_text(
            "from ai_sdlc.cli import main\nimport ai_sdlc.cli\n", encoding="utf-8"
        )
        grown_abs = DriftDetector(self.fx.root).scan(strict=True)
        self.assertFalse(grown_abs.passed)
        self.assertEqual(
            len([f for f in grown_abs.findings if f.rule_id == "DRIFT-BOUNDARY"]), 2
        )

    def test_exclusions_prevent_false_positives(self) -> None:
        self.fx.write_plan(
            "2026-12-06-refactor-plan.md",
            "---\nslug: refactor\nkind: plan\nstatus: shipped\n"
            "parent: docs/specs/2026-12-06-sample-design.md\n---\n\n"
            "## 2. File Change Map\n\n"
            "| Path | Change Type | Purpose |\n"
            "| :--- | :--- | :--- |\n"
            "| `scripts/deleted_tool.py` | Delete | Remove obsolete script |\n"
            "| `src/ai_sdlc/tools/sample.py` | Move / Modify | `git mv src/tools/sample.py src/ai_sdlc/tools/sample.py` |\n"
            "| `src/ai_sdlc/cli.py` | Move | Replaced `src/old_cli.py` -> `src/ai_sdlc/cli.py` |\n",
        )
        self.fx.write_spec(
            "2026-12-06-sample-design.md",
            "---\nslug: sample\nkind: spec\nstatus: approved\n---\n\n"
            "# Exclusions Spec\n\n"
            "Real files: `src/ai_sdlc/tools/sample.py:12` and `src/ai_sdlc/cli.py:main`.\n"
            "CLI command: `python3 -m ai_sdlc.cli review --spec auto`.\n"
            "Deleted/Moved historical tokens: `scripts/deleted_tool.py`, `src/tools/sample.py`, `src/old_cli.py`, `src/cli.py`.\n"
            "Explicit non-existence: `scripts/nonexistent_optional.json` does not exist.\n"
            "Globs & placeholders: `src/ai_sdlc/*.py`, `scripts/<name>.py`, `scripts/x`, `src/...`, `src/{a,b}.py`.\n"
            "Bare dir prefixes: `src/`, `scripts/`, `src/ai_sdlc/tools`, `scripts/subdir`.\n"
            "Migration prose: moved `src/legacy_mod.py` -> `src/ai_sdlc/cli.py` (Replaced by new CLI).\n\n"
            "```gherkin\n"
            "Given a missing file `src/ai_sdlc/only_in_gherkin.py`\n"
            "```\n\n"
            "```diff\n"
            "- src/ai_sdlc/only_in_diff.py\n"
            "```\n\n"
            "## Alternatives Considered\n\n"
            "- Rejected `src/ai_sdlc/rejected_option.py`.\n",
        )

        report = DriftDetector(self.fx.root).scan(strict=True, fail_on_warnings=True)
        self.assertTrue(report.passed, f"Unexpected findings: {report.findings}")
        self.assertEqual(report.summary["total"], 0)

    def test_supports_sdlc_layout_configs(self) -> None:
        (self.fx.root / "sdlc-guard.json").unlink()
        (self.fx.root / "boundaries.json").unlink()
        (self.fx.root / ".sdlc").mkdir()
        (self.fx.root / ".sdlc" / "guard.json").write_text(
            json.dumps({"code_prefixes": ["src/"]}), encoding="utf-8"
        )
        (self.fx.root / ".sdlc" / "boundaries.json").write_text(
            json.dumps({"rules": [], "allowlist": {}}), encoding="utf-8"
        )
        report = DriftDetector(self.fx.root).scan(strict=True, fail_on_warnings=True)
        self.assertTrue(report.passed)
        self.assertTrue(report.boundaries_checked)
        self.assertEqual(report.summary["total"], 0)

    def test_live_repo_has_zero_drift_findings(self) -> None:
        report = DriftDetector(REPO_ROOT).scan(strict=True, fail_on_warnings=True)
        self.assertTrue(
            report.passed,
            "Live repo drift findings:\n"
            + "\n".join(f"{f.rule_id} [{f.severity}] {f.spec_ref} | {f.code_ref}: {f.message}" for f in report.findings),
        )
        self.assertEqual(report.summary["total"], 0)
        self.assertTrue(report.boundaries_checked)
        self.assertGreaterEqual(report.specs_scanned, 1)
        self.assertGreaterEqual(report.plans_scanned, 1)
        self.assertGreaterEqual(report.code_files_scanned, 1)

    def test_system_python39_spec_from_file_location_compatibility(self) -> None:
        sys_py = Path("/usr/bin/python3")
        if not sys_py.exists():
            self.skipTest("/usr/bin/python3 not available")
        drift_mod = REPO_ROOT / "src" / "ai_sdlc" / "tools" / "drift_detector.py"
        code = (
            "import importlib.util, json\n"
            f"spec = importlib.util.spec_from_file_location('drift_detector', {str(drift_mod)!r})\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            f"rep = mod.DriftDetector({str(self.fx.root)!r}).scan(strict=True, fail_on_warnings=True)\n"
            "assert rep.passed and rep.summary['total'] == 0, rep.to_dict()\n"
            "print(json.dumps(rep.summary))\n"
        )
        res = subprocess.run([str(sys_py), "-c", code], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
