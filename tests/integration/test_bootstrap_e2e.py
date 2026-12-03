"""End-to-end integration tests for standalone bootstrap.sh (tidy .sdlc/ layout, --tools, and --update)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP_ROOT = REPO_ROOT / "bootstrap.sh"
BOOTSTRAP_SCRIPTS = REPO_ROOT / "scripts" / "bootstrap.sh"


def _run(
    cmd: list[str],
    cwd: Path,
    *,
    stdin_text: str | None = None,
    start_new_session: bool = False,
    detach_stdin: bool = False,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    # Ensure git commits inside temp dirs succeed on CI runners without global git user config
    env.setdefault("GIT_AUTHOR_NAME", "SDLC Test")
    env.setdefault("GIT_AUTHOR_EMAIL", "sdlc-test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "SDLC Test")
    env.setdefault("GIT_COMMITTER_EMAIL", "sdlc-test@example.com")
    kwargs: dict[str, object] = {
        "cwd": cwd,
        "env": env,
        "capture_output": True,
        "text": True,
        "start_new_session": start_new_session,
    }
    if detach_stdin:
        kwargs["stdin"] = subprocess.DEVNULL
    elif stdin_text is not None:
        kwargs["input"] = stdin_text
    return subprocess.run(cmd, **kwargs)  # type: ignore[arg-type]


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
        for token in ("--with-live-gate", "--with-eval-integrity", "--tools=", "--update", "--dry-run", "--interactive"):
            self.assertIn(token, help_res.stdout)

    def test_default_python_scaffold_installs_tidy_layout_and_passes_verify_and_eval(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "demo-py"
            res = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--name=DemoPy", "--stack=python"],
                Path(tmpdir),
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            # Tidy root must contain only 5 visible governance files + zero root SDLC scripts
            visible_root_files = sorted(
                p.name for p in target.iterdir() if p.is_file() and not p.name.startswith(".")
            )
            self.assertEqual(
                visible_root_files,
                ["AGENTS.md", "CLAUDE.md", "GEMINI.md", "Makefile", "README.md"],
            )
            self.assertFalse(
                (target / "scripts").exists(),
                "Tidy bootstrap must keep root scripts/ clean and place SDLC scripts in .sdlc/scripts/",
            )

            expected_files = [
                ".sdlc/guard.json",
                ".sdlc/surface.json",
                ".sdlc/boundaries.json",
                ".sdlc/bands.yaml",
                ".sdlc/manifest.json",
                ".claude/settings.json",
                ".claude/agents/verifier.md",
                ".claude/commands/drift-report.md",
                ".gemini/hooks.json",
                ".gemini/agents/auditor.md",
                ".gemini/skills/tdd/SKILL.md",
                ".gemini/skills/tdd/mocking.md",
                ".gemini/skills/tdd/tests.md",
                ".gemini/skills/drift-report/SKILL.md",
                ".agents/skills/tdd/SKILL.md",
                ".agents/skills/drift-report/SKILL.md",
                ".sdlc/scripts/agent_guard.py",
                ".sdlc/scripts/check_docs_chain.py",
                ".sdlc/scripts/generate_docs_index.py",
                ".sdlc/scripts/check_agents_md.py",
                ".sdlc/scripts/check_feature_map.py",
                ".sdlc/scripts/mypy_ratchet.py",
                ".sdlc/scripts/check_affected_tests.py",
                ".sdlc/scripts/check_boundaries.py",
                ".sdlc/scripts/update-sdlc.sh",
                ".sdlc/scripts/verify.sh",
                ".sdlc/scripts/check-artifacts.sh",
                ".sdlc/scripts/install-hooks.sh",
                ".sdlc/scripts/new-intent.sh",
                ".sdlc/scripts/check-control-bands.py",
                "docs/REVIEW.md",
                "docs/FEATURE-MAP.md",
                "docs/INDEX.md",
                "docs/references/lessons.md",
                "docs/references/operational-recipes.md",
                "docs/references/companion-plugins.md",
                ".github/dependabot.yml",
            ]
            for rel in expected_files:
                self.assertTrue((target / rel).is_file(), f"Missing default tidy file: {rel}")

            # Optional harnesses (DSH, Codex, Cursor, Copilot) & Tier 3 must NOT exist by default
            for absent_rel in (
                "DSH.md",
                "CODEX.md",
                ".cursorrules",
                ".cursor",
                ".github/copilot-instructions.md",
                "REVIEW.md",
                "sdlc-guard.json",
                ".sdlc/scripts/verify_live_receipt.py",
                ".sdlc/scripts/audit_eval_integrity.py",
                ".sdlc/live-suites.json",
                "evals/manifest.json",
            ):
                self.assertFalse(
                    (target / absent_rel).exists(),
                    f"Optional/legacy/Tier-3 file should not exist by default: {absent_rel}",
                )

            # Optional Companion Plugins reminder present in both stdout banner and README.md
            self.assertIn("google/elephant-goldfish-model", res.stdout)
            readme_text = (target / "README.md").read_text(encoding="utf-8")
            self.assertIn("Optional Companion Plugins", readme_text)
            self.assertIn("google/elephant-goldfish-model", readme_text)

            manifest = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest.get("layout"), "tidy")
            self.assertEqual(manifest.get("tools"), ["antigravity", "claude"])
            self.assertEqual(manifest.get("bootstrap_version"), "2.0.0")

            guard_cfg = json.loads((target / ".sdlc" / "guard.json").read_text(encoding="utf-8"))
            self.assertFalse(guard_cfg.get("enable_live_receipt_gate"))
            self.assertEqual(guard_cfg.get("legacy_max_number"), -1)
            self.assertTrue(guard_cfg.get("require_plan_before_code"))
            self.assertFalse(guard_cfg.get("enforce_plan_file_boundary"))
            self.assertTrue(guard_cfg.get("require_spec_mermaid"))
            self.assertEqual(guard_cfg.get("spec_mermaid_since"), "")
            self.assertTrue(guard_cfg.get("require_spec_alternatives"))
            self.assertEqual(guard_cfg.get("spec_alternatives_since"), "")
            self.assertIn("app/", guard_cfg.get("code_prefixes", []))
            self.assertIn(".sdlc/scripts/", guard_cfg.get("code_prefixes", []))

            spec_tpl = (target / "docs" / "templates" / "spec.template.md").read_text(
                encoding="utf-8"
            )
            for token in (
                "System Architecture Diagram",
                "flowchart",
                "Sequence Diagram",
                "sequenceDiagram",
                "Alternatives Considered",
                "Risks, Failure Modes & Mitigations",
            ):
                self.assertIn(token, spec_tpl)
            self.assertNotIn("\u2014", spec_tpl)

            plan_tpl = (target / "docs" / "templates" / "plan.template.md").read_text(
                encoding="utf-8"
            )
            for token in ("Create | Modify | Delete", "Zero-Decision"):
                self.assertIn(token, plan_tpl)
            self.assertNotIn("\u2014", plan_tpl)

            adv_skill = (
                target / ".gemini" / "skills" / "adversarial-review" / "SKILL.md"
            ).read_text(encoding="utf-8")
            for token in ("max 2", "Claim-Minimality", "Churn Halt"):
                self.assertIn(token, adv_skill)

            for doc_check in (
                spec_tpl,
                (target / "docs" / "specs" / "README.md").read_text(encoding="utf-8"),
                (target / "docs" / "plans" / "README.md").read_text(encoding="utf-8"),
                (target / "docs" / "REVIEW.md").read_text(encoding="utf-8"),
            ):
                for stale in ("spec-validator", "plan-validator", "implementation-validator"):
                    self.assertNotIn(stale, doc_check)

            # Git hooks must be auto-activated & working tree clean after bootstrap git init
            hooks_path = _run(["git", "config", "--get", "core.hooksPath"], target)
            self.assertEqual(hooks_path.returncode, 0)
            self.assertEqual(hooks_path.stdout.strip(), ".githooks")
            git_dirty = _run(["git", "status", "--porcelain"], target)
            self.assertEqual(git_dirty.stdout.strip(), "")

            # Cold-start guard must block unplanned writes to src/ and app/ immediately
            for rel_code in ("src/app.py", "app/main.py"):
                guard_payload = json.dumps(
                    {
                        "tool_name": "Write",
                        "tool_input": {"file_path": str(target / rel_code), "content": "x = 1\n"},
                    }
                )
                guard_res = _run(
                    ["python3", str(target / ".sdlc" / "scripts" / "agent_guard.py"), "--repo-root", str(target)],
                    target,
                    stdin_text=guard_payload,
                )
                self.assertEqual(
                    guard_res.returncode, 2, f"Expected cold-start guard deny for {rel_code}"
                )

            gitignore = (target / ".gitignore").read_text(encoding="utf-8")
            self.assertIn(".claude/*", gitignore)
            self.assertIn("!.claude/settings.json", gitignore)
            self.assertIn(".playwright-mcp/", gitignore)
            self.assertIn(".sdlc/.backup/", gitignore)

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
                chk_mermaid = _run(["python3", ".sdlc/scripts/check_docs_chain.py"], target)
                self.assertEqual(
                    chk_mermaid.returncode,
                    1,
                    "Expected check_docs_chain.py to reject spec without Mermaid diagrams",
                )
            finally:
                if bad_spec.exists():
                    bad_spec.unlink()

            # check_docs_chain.py must also fail day-1 on a spec missing Alternatives Considered
            bad_alts_spec = target / "docs" / "specs" / "2026-12-03-missing-alts-design.md"
            try:
                bad_alts_spec.write_text(
                    "---\nslug: missing-alts\nkind: spec\nstatus: draft\n---\n"
                    "# Spec Without Alternatives\n\n"
                    "## 3.1 System Architecture Diagram\n\n"
                    "```mermaid\nflowchart LR\n    Client --> Gateway\n```\n\n"
                    "## 3.2 Sequence Diagram\n\n"
                    "```mermaid\nsequenceDiagram\n    Client->>Gateway: GET\n```\n",
                    encoding="utf-8",
                )
                chk_alts = _run(["python3", ".sdlc/scripts/check_docs_chain.py"], target)
                self.assertEqual(
                    chk_alts.returncode,
                    1,
                    "Expected check_docs_chain.py to reject spec missing Alternatives Considered",
                )
                self.assertIn("Alternatives Considered", chk_alts.stdout + chk_alts.stderr)
            finally:
                if bad_alts_spec.exists():
                    bad_alts_spec.unlink()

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

    def test_selective_tools_flag_emits_requested_directives(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            subset = Path(tmpdir) / "subset-app"
            res_sub = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(subset), "--stack=python", "--tools=codex,cursor"],
                Path(tmpdir),
            )
            self.assertEqual(res_sub.returncode, 0, res_sub.stdout + res_sub.stderr)
            self.assertTrue((subset / "CODEX.md").is_file())
            self.assertTrue((subset / ".cursorrules").is_file())
            self.assertTrue((subset / ".cursor" / "rules" / "sdlc.mdc").is_file())
            self.assertFalse((subset / "DSH.md").exists())
            self.assertFalse((subset / ".github" / "copilot-instructions.md").exists())
            self.assertEqual(_run(["make", "verify"], subset).returncode, 0)

            all_tools = Path(tmpdir) / "all-tools-app"
            res_all = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(all_tools), "--stack=python", "--tools=all"],
                Path(tmpdir),
            )
            self.assertEqual(res_all.returncode, 0, res_all.stdout + res_all.stderr)
            for rel in ("DSH.md", "CODEX.md", ".cursorrules", ".cursor/rules/sdlc.mdc", ".github/copilot-instructions.md"):
                self.assertTrue((all_tools / rel).exists(), f"Missing directive for --tools=all: {rel}")
            self.assertEqual(_run(["make", "verify"], all_tools).returncode, 0)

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
            self.assertTrue((target / ".sdlc" / "guard.json").is_file())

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
                ".sdlc/scripts/verify_live_receipt.py",
                ".sdlc/scripts/audit_live_coverage_template.py",
                "docs/templates/live-suites.template.json",
                ".sdlc/live-suites.json",
                ".sdlc/scripts/audit_eval_integrity.py",
                ".sdlc/scripts/validate_eval_graders.py",
                "evals/manifest.json",
            ):
                self.assertTrue((target / rel).is_file(), f"Missing Tier 3 file: {rel}")

            guard_cfg = json.loads((target / ".sdlc" / "guard.json").read_text(encoding="utf-8"))
            self.assertTrue(guard_cfg.get("enable_live_receipt_gate"))

            verify = _run(["make", "verify"], target)
            self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

            eval_res = _run(["make", "eval"], target)
            self.assertEqual(eval_res.returncode, 0, eval_res.stdout + eval_res.stderr)

            mint = _run(["python3", ".sdlc/scripts/verify_live_receipt.py", "--mint"], target)
            self.assertEqual(mint.returncode, 0, mint.stdout + mint.stderr)

            chk = _run(
                ["python3", ".sdlc/scripts/verify_live_receipt.py", "--verify", "--for-ship"], target
            )
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

    def test_safe_update_dry_run_default_force_interactive_and_make_wrapper(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "demo-update"
            res = _run(
                [
                    "bash",
                    str(BOOTSTRAP_ROOT),
                    str(target),
                    "--name=DemoUp",
                    "--stack=python",
                    "--with-eval-integrity",
                ],
                Path(tmpdir),
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            # 1. Customize user-owned files (README.md and .sdlc/guard.json missing one key)
            readme_path = target / "README.md"
            readme_custom = readme_path.read_text(encoding="utf-8") + "\n<!-- custom user note -->\n"
            readme_path.write_text(readme_custom, encoding="utf-8")

            guard_path = target / ".sdlc" / "guard.json"
            guard_obj = json.loads(guard_path.read_text(encoding="utf-8"))
            guard_obj.pop("require_spec_mermaid", None)
            guard_custom = json.dumps(guard_obj, indent=2) + "\n"
            guard_path.write_text(guard_custom, encoding="utf-8")

            # 2. Simulate one unmodified managed file from older version (matching manifest baseline)
            bnd_path = target / ".sdlc" / "scripts" / "check_boundaries.py"
            old_stub = b"#!/usr/bin/env python3\n# older upstream release stub\n"
            bnd_path.write_bytes(old_stub)
            manifest_path = target / ".sdlc" / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["files"][".sdlc/scripts/check_boundaries.py"]["sha256"] = hashlib.sha256(old_stub).hexdigest()
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

            # 3. Customize one managed file locally (differs from manifest baseline)
            ratchet_path = target / ".sdlc" / "scripts" / "mypy_ratchet.py"
            local_ratchet = ratchet_path.read_text(encoding="utf-8") + "\n# local team customization\n"
            ratchet_path.write_text(local_ratchet, encoding="utf-8")

            # 4. Delete one managed doc to verify CREATE
            companion_path = target / "docs" / "references" / "companion-plugins.md"
            companion_path.unlink()

            # Dry-run: zero writes, accurate classifications & missing-key advisory
            dry = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--dry-run"],
                Path(tmpdir),
            )
            self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
            self.assertFalse((target / ".sdlc" / ".backup").exists())
            self.assertFalse(companion_path.exists())
            self.assertEqual(bnd_path.read_bytes(), old_stub)
            self.assertIn("[CREATE] docs/references/companion-plugins.md", dry.stdout)
            self.assertIn("[UPDATE] .sdlc/scripts/check_boundaries.py", dry.stdout)
            self.assertIn("[WARN+SKIP (modified)] .sdlc/scripts/mypy_ratchet.py", dry.stdout)
            self.assertIn("[SKIP (user-owned)] .sdlc/guard.json", dry.stdout)
            self.assertIn("require_spec_mermaid", dry.stdout)

            # Default update via make update-sdlc wrapper: CREATE + backup & UPDATE unmodified + warn/skip modified + protect user-owned
            upd = _run(["make", "update-sdlc", f"ARGS=--from={BOOTSTRAP_ROOT}"], target)
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertTrue(companion_path.is_file())
            self.assertNotEqual(bnd_path.read_bytes(), old_stub)
            self.assertEqual(ratchet_path.read_text(encoding="utf-8"), local_ratchet)
            self.assertEqual(readme_path.read_text(encoding="utf-8"), readme_custom)
            self.assertEqual(guard_path.read_text(encoding="utf-8"), guard_custom)

            backup_dirs = list((target / ".sdlc" / ".backup").iterdir())
            self.assertEqual(len(backup_dirs), 1)
            self.assertEqual(
                (backup_dirs[0] / ".sdlc" / "scripts" / "check_boundaries.py").read_bytes(),
                old_stub,
            )
            json.loads(manifest_path.read_text(encoding="utf-8"))

            # Interactive in non-TTY environment must exit 1 with clear error
            inter = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--interactive"],
                Path(tmpdir),
                start_new_session=True,
                detach_stdin=True,
            )
            self.assertEqual(inter.returncode, 1)
            self.assertIn("/dev/tty", inter.stdout + inter.stderr)

            # Force update: backs up and overwrites modified managed file, still protects user-owned files
            frc = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--force"], Path(tmpdir))
            self.assertEqual(frc.returncode, 0, frc.stdout + frc.stderr)
            self.assertNotEqual(ratchet_path.read_text(encoding="utf-8"), local_ratchet)
            self.assertEqual(readme_path.read_text(encoding="utf-8"), readme_custom)
            self.assertEqual(guard_path.read_text(encoding="utf-8"), guard_custom)
            self.assertEqual(_run(["make", "eval"], target).returncode, 0)

    def test_safe_update_preserves_pre_manifest_legacy_root_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            legacy = Path(tmpdir) / "legacy-app"
            res = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(legacy), "--name=LegacyApp", "--stack=python"],
                Path(tmpdir),
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            # Convert the fresh tidy scaffold into a realistic pre-manifest legacy root layout
            shutil.move(str(legacy / ".sdlc" / "scripts"), str(legacy / "scripts"))
            shutil.move(str(legacy / ".sdlc" / "guard.json"), str(legacy / "sdlc-guard.json"))
            shutil.move(str(legacy / ".sdlc" / "surface.json"), str(legacy / "sdlc-surface.json"))
            shutil.move(str(legacy / ".sdlc" / "boundaries.json"), str(legacy / "boundaries.json"))
            shutil.move(str(legacy / ".sdlc" / "bands.yaml"), str(legacy / "bands.yaml"))
            shutil.move(str(legacy / "docs" / "REVIEW.md"), str(legacy / "REVIEW.md"))
            shutil.rmtree(legacy / ".sdlc")
            (legacy / "docs" / "references" / "companion-plugins.md").unlink()
            (legacy / "scripts" / "update-sdlc.sh").unlink()
            # Mutate scripts/agent_guard.py to simulate an older v1.x script
            old_guard = (legacy / "scripts" / "agent_guard.py").read_text(encoding="utf-8") + "\n# old v1 marker\n"
            (legacy / "scripts" / "agent_guard.py").write_text(old_guard, encoding="utf-8")
            (legacy / "sdlc-guard.json").write_text(
                json.dumps({"code_prefixes": ["src/"], "require_plan_before_code": True, "require_design_confirm": True}, indent=2) + "\n",
                encoding="utf-8",
            )
            for fname in ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "Makefile", "README.md", ".claude/settings.json", ".gemini/hooks.json", "docs/FEATURE-MAP.md"):
                p = legacy / fname
                p.write_text(
                    p.read_text(encoding="utf-8")
                    .replace(".sdlc/scripts", "scripts")
                    .replace(".sdlc/guard.json", "sdlc-guard.json")
                    .replace(".sdlc/surface.json", "sdlc-surface.json")
                    .replace(".sdlc/boundaries.json", "boundaries.json")
                    .replace(".sdlc/bands.yaml", "bands.yaml")
                    .replace("docs/REVIEW.md", "REVIEW.md"),
                    encoding="utf-8",
                )
            _run(["git", "add", "--", "."], legacy)
            _run(["git", "commit", "-q", "-m", "legacy layout snapshot"], legacy)
            sha = _run(["git", "rev-parse", "--short", "HEAD"], legacy).stdout.strip()
            fmap = legacy / "docs" / "FEATURE-MAP.md"
            fmap.write_text(
                "\n".join(
                    f"**Verified against `{sha}` (2026-12-03).**" if line.startswith("**Verified against") else line
                    for line in fmap.read_text(encoding="utf-8").splitlines()
                )
                + "\n",
                encoding="utf-8",
            )
            _run(["git", "add", "--", "docs/FEATURE-MAP.md"], legacy)
            _run(["git", "commit", "-q", "-m", "stamp legacy feature map"], legacy)

            # Default --update creates missing scripts/update-sdlc.sh & companion-plugins.md, warns on pre-manifest diff, preserves root configs
            upd_default = _run(["bash", str(BOOTSTRAP_ROOT), str(legacy), "--update"], Path(tmpdir))
            self.assertEqual(upd_default.returncode, 0, upd_default.stdout + upd_default.stderr)
            self.assertIn("Layout        : legacy", upd_default.stdout)
            self.assertFalse((legacy / ".sdlc" / "scripts").exists())
            self.assertTrue((legacy / "scripts" / "update-sdlc.sh").is_file())
            self.assertTrue((legacy / "docs" / "references" / "companion-plugins.md").is_file())
            self.assertIn("# old v1 marker", (legacy / "scripts" / "agent_guard.py").read_text(encoding="utf-8"))
            self.assertTrue((legacy / "sdlc-guard.json").is_file())
            self.assertTrue((legacy / "REVIEW.md").is_file())
            manifest = json.loads((legacy / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest.get("layout"), "legacy")

            # --update --force backs up and upgrades legacy scripts inside scripts/ without clobbering sdlc-guard.json
            upd_force = _run(["bash", str(BOOTSTRAP_ROOT), str(legacy), "--update", "--force"], Path(tmpdir))
            self.assertEqual(upd_force.returncode, 0, upd_force.stdout + upd_force.stderr)
            self.assertFalse((legacy / ".sdlc" / "scripts").exists())
            self.assertNotIn("# old v1 marker", (legacy / "scripts" / "agent_guard.py").read_text(encoding="utf-8"))
            guard_after = json.loads((legacy / "sdlc-guard.json").read_text(encoding="utf-8"))
            self.assertNotIn("require_spec_mermaid", guard_after)
            backup_dirs = [p for p in (legacy / ".sdlc" / ".backup").iterdir() if p.is_dir()]
            self.assertEqual(len(backup_dirs), 1)
            self.assertTrue((backup_dirs[0] / "scripts" / "agent_guard.py").is_file())
            ver_after = _run(["make", "verify"], legacy)
            self.assertEqual(ver_after.returncode, 0, ver_after.stdout + ver_after.stderr)
            eval_after = _run(["make", "eval"], legacy)
            self.assertEqual(eval_after.returncode, 0, eval_after.stdout + eval_after.stderr)


if __name__ == "__main__":
    unittest.main()
