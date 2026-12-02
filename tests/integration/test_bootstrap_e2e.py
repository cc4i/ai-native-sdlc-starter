"""End-to-end integration tests for standalone bootstrap.sh (Tiers 1-2 default + Tier 3 opt-in)."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP_ROOT = REPO_ROOT / "bootstrap.sh"
BOOTSTRAP_SCRIPTS = REPO_ROOT / "scripts" / "bootstrap.sh"


def _run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    # Ensure git commits inside temp dirs succeed on CI runners without global git user config
    env.setdefault("GIT_AUTHOR_NAME", "SDLC Test")
    env.setdefault("GIT_AUTHOR_EMAIL", "sdlc-test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "SDLC Test")
    env.setdefault("GIT_COMMITTER_EMAIL", "sdlc-test@example.com")
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)


class TestBootstrapE2E(unittest.TestCase):
    def test_bootstrap_copies_are_byte_identical_and_valid_bash(self) -> None:
        self.assertEqual(
            BOOTSTRAP_ROOT.read_bytes(),
            BOOTSTRAP_SCRIPTS.read_bytes(),
            "bootstrap.sh and scripts/bootstrap.sh drifted out of byte-identical sync",
        )
        syntax = _run(["bash", "-n", str(BOOTSTRAP_ROOT)], REPO_ROOT)
        self.assertEqual(syntax.returncode, 0, syntax.stderr)

        help_res = _run(["bash", str(BOOTSTRAP_ROOT), "--help"], REPO_ROOT)
        self.assertEqual(help_res.returncode, 0)
        self.assertIn("--with-live-gate", help_res.stdout)
        self.assertIn("--with-eval-integrity", help_res.stdout)

    def test_default_python_scaffold_installs_tiers_1_and_2_and_passes_verify_and_eval(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "demo-py"
            res = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--name=DemoPy", "--stack=python"],
                Path(tmpdir),
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            expected_files = [
                "sdlc-guard.json",
                ".claude/settings.json",
                ".claude/agents/verifier.md",
                ".gemini/hooks.json",
                ".gemini/agents/auditor.md",
                ".gemini/skills/tdd/SKILL.md",
                ".gemini/skills/tdd/mocking.md",
                ".gemini/skills/tdd/tests.md",
                ".agents/skills/tdd/SKILL.md",
                "scripts/agent_guard.py",
                "scripts/check_docs_chain.py",
                "scripts/generate_docs_index.py",
                "scripts/check_agents_md.py",
                "scripts/check_feature_map.py",
                "scripts/mypy_ratchet.py",
                "scripts/check_affected_tests.py",
                "scripts/check_boundaries.py",
                "sdlc-surface.json",
                "boundaries.json",
                "docs/FEATURE-MAP.md",
                "docs/INDEX.md",
                "docs/references/lessons.md",
                "docs/references/operational-recipes.md",
                ".github/dependabot.yml",
            ]
            for rel in expected_files:
                self.assertTrue((target / rel).is_file(), f"Missing default Tier 1-2 file: {rel}")

            # Opt-in Tier 3 files must NOT be installed by default
            for tier3_rel in (
                "scripts/verify_live_receipt.py",
                "scripts/audit_eval_integrity.py",
                "live-suites.json",
                "evals/manifest.json",
            ):
                self.assertFalse(
                    (target / tier3_rel).exists(),
                    f"Tier 3 opt-in file should not exist by default: {tier3_rel}",
                )

            guard_cfg = json.loads((target / "sdlc-guard.json").read_text(encoding="utf-8"))
            self.assertFalse(guard_cfg.get("enable_live_receipt_gate"))
            self.assertEqual(guard_cfg.get("legacy_max_number"), -1)
            self.assertTrue(guard_cfg.get("require_plan_before_code"))
            self.assertTrue(guard_cfg.get("require_spec_mermaid"))
            self.assertEqual(guard_cfg.get("spec_mermaid_since"), "")
            self.assertIn("app/", guard_cfg.get("code_prefixes", []))

            spec_tpl = (target / "docs" / "templates" / "spec.template.md").read_text(
                encoding="utf-8"
            )
            for token in (
                "System Architecture Diagram",
                "flowchart",
                "Sequence Diagram",
                "sequenceDiagram",
            ):
                self.assertIn(token, spec_tpl)
            self.assertNotIn("\u2014", spec_tpl)

            # Git hooks must be auto-activated after bootstrap git init
            hooks_path = _run(["git", "config", "--get", "core.hooksPath"], target)
            self.assertEqual(hooks_path.returncode, 0)
            self.assertEqual(hooks_path.stdout.strip(), ".githooks")

            # Cold-start guard must block unplanned writes to src/ and app/ immediately
            for rel_code in ("src/app.py", "app/main.py"):
                guard_payload = json.dumps(
                    {
                        "tool_name": "Write",
                        "tool_input": {"file_path": str(target / rel_code), "content": "x = 1\n"},
                    }
                )
                guard_res = subprocess.run(
                    ["python3", str(target / "scripts" / "agent_guard.py"), "--repo-root", str(target)],
                    cwd=target,
                    input=guard_payload,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(
                    guard_res.returncode, 2, f"Expected cold-start guard deny for {rel_code}"
                )

            gitignore = (target / ".gitignore").read_text(encoding="utf-8")
            self.assertIn(".claude/*", gitignore)
            self.assertIn("!.claude/settings.json", gitignore)
            self.assertIn(".playwright-mcp/", gitignore)

            verify = _run(["make", "verify"], target)
            self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

            eval_res = _run(["make", "eval"], target)
            self.assertEqual(eval_res.returncode, 0, eval_res.stdout + eval_res.stderr)

            # Option B check_docs_chain.py must fail on a new spec missing Mermaid diagrams
            bad_spec = target / "docs" / "specs" / "2026-12-02-missing-mermaid-design.md"
            try:
                bad_spec.write_text(
                    "---\nslug: missing-mermaid\nkind: spec\nstatus: draft\n---\n# Bad Spec\n",
                    encoding="utf-8",
                )
                chk_mermaid = _run(["python3", "scripts/check_docs_chain.py"], target)
                self.assertEqual(
                    chk_mermaid.returncode,
                    1,
                    "Expected check_docs_chain.py to reject spec without Mermaid diagrams",
                )
            finally:
                if bad_spec.exists():
                    bad_spec.unlink()

            # Active pre-commit hook must block committing unplanned src/ code on a feature branch
            _run(["git", "checkout", "-b", "feat/unplanned"], target)
            (target / "src").mkdir(exist_ok=True)
            (target / "src" / "sneak.py").write_text("x = 1\n", encoding="utf-8")
            _run(["git", "add", "--", "src/sneak.py"], target)
            blocked_commit = _run(["git", "commit", "-m", "sneak code without plan"], target)
            self.assertNotEqual(
                blocked_commit.returncode,
                0,
                "Expected .githooks/pre-commit to block unplanned src/ commit",
            )

    def test_default_typescript_scaffold_passes_verify_and_eval(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "demo-ts"
            res = _run(
                [
                    "bash",
                    str(BOOTSTRAP_ROOT),
                    str(target),
                    "--name=DemoTS",
                    "--stack=typescript",
                ],
                Path(tmpdir),
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            verify = _run(["make", "verify"], target)
            self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

            eval_res = _run(["make", "eval"], target)
            self.assertEqual(eval_res.returncode, 0, eval_res.stdout + eval_res.stderr)

    def test_opt_in_tier3_flags_install_and_pass_live_receipt_and_eval_integrity(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "demo-t3"
            res = _run(
                [
                    "bash",
                    str(BOOTSTRAP_ROOT),
                    str(target),
                    "--name=DemoT3",
                    "--stack=python",
                    "--with-live-gate",
                    "--with-eval-integrity",
                ],
                Path(tmpdir),
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            for rel in (
                "scripts/verify_live_receipt.py",
                "scripts/audit_live_coverage_template.py",
                "docs/templates/live-suites.template.json",
                "live-suites.json",
                "scripts/audit_eval_integrity.py",
                "scripts/validate_eval_graders.py",
                "evals/manifest.json",
            ):
                self.assertTrue((target / rel).is_file(), f"Missing Tier 3 file: {rel}")

            guard_cfg = json.loads((target / "sdlc-guard.json").read_text(encoding="utf-8"))
            self.assertTrue(guard_cfg.get("enable_live_receipt_gate"))

            verify = _run(["make", "verify"], target)
            self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

            eval_res = _run(["make", "eval"], target)
            self.assertEqual(eval_res.returncode, 0, eval_res.stdout + eval_res.stderr)

            mint = _run(["python3", "scripts/verify_live_receipt.py", "--mint"], target)
            self.assertEqual(mint.returncode, 0, mint.stdout + mint.stderr)

            chk = _run(
                ["python3", "scripts/verify_live_receipt.py", "--verify", "--for-ship"], target
            )
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)


if __name__ == "__main__":
    unittest.main()
