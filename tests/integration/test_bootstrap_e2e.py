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
    start_new_session: bool = True,
    detach_stdin: bool = False,
    env_extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    # start_new_session detaches the controlling terminal so the setup wizard never blocks tests
    env = os.environ.copy()
    env.pop("SDLC_PROMPT_INPUT", None)
    env.pop("SDLC_PLUGIN_PATH", None)
    # CI runners export CI=true, which disables the setup wizard; tests opt in to CI explicitly
    env.pop("CI", None)
    if env_extra:
        env.update(env_extra)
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


OLD_AGENTS_MD = "# Universal Agent Directives (AGENTS.md)\n\nOld rules: plan, spec, verify, feat/ branch, no TODO.\n"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_legacy_agent_layout(target: Path, *, customize: bool) -> None:
    """Rewrite a fresh scaffold into the pre-unification Gemini-era agent layout."""
    manifest_path = target / ".sdlc" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest["files"]
    for rel in list(files):
        if rel.startswith((".agents/", ".claude/skills", ".claude/agents")):
            del files[rel]

    shutil.move(str(target / ".agents" / "skills"), str(target / ".gemini" / "skills"))
    (target / ".agents" / "skills").symlink_to("../.gemini/skills")
    shutil.move(str(target / ".agents" / "hooks.json"), str(target / ".gemini" / "hooks.json"))
    shutil.rmtree(target / ".agents" / "agents")
    (target / ".claude" / "skills").unlink()
    (target / ".claude" / "agents").unlink()

    legacy_text = {
        ".gemini/agents/product-owner.md": "# Product Owner Subagent\n",
        ".gemini/agents/architect.md": "# Architect Subagent\n",
        ".gemini/agents/engineer.md": "# Engineer Subagent\n",
        ".gemini/agents/auditor.md": "# Auditor Subagent\n",
        ".claude/agents/verifier.md": "---\nname: verifier\n---\nOld verifier.\n",
        ".claude/commands/grill-me.md": "---\ndescription: grill\n---\nGrill.\n",
        ".claude/commands/verify.md": "---\ndescription: verify\n---\nVerify.\n",
        "GEMINI.md": "# Project Agent Directives (GEMINI.md)\n",
        "CODEX.md": "# OpenAI Codex Directives (CODEX.md)\n",
        ".gemini/skills/team-style/SKILL.md": "---\nname: team-style\ndescription: Team style rules.\n---\nUse tabs.\n",
    }
    for rel, text in legacy_text.items():
        path = target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (target / "AGENTS.md").write_text(OLD_AGENTS_MD, encoding="utf-8")

    for path in sorted((target / ".gemini").rglob("*")):
        if path.is_file():
            rel = path.relative_to(target).as_posix()
            if rel != ".gemini/skills/team-style/SKILL.md":
                files[rel] = {"sha256": _sha(path), "ownership": "managed"}
    for rel in (".claude/agents/verifier.md", ".claude/commands/grill-me.md", ".claude/commands/verify.md"):
        files[rel] = {"sha256": _sha(target / rel), "ownership": "managed"}
    for rel in ("GEMINI.md", "CODEX.md", "AGENTS.md"):
        files[rel] = {"sha256": _sha(target / rel), "ownership": "user-owned"}
    files[".agents/skills"] = {"ownership": "managed", "symlink_target": "../.gemini/skills"}
    manifest["tools"] = ["antigravity", "claude"]
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    if customize:
        (target / "GEMINI.md").write_text("# Team rules\nAlways use tabs.\n", encoding="utf-8")
        (target / ".claude" / "commands" / "deploy.md").write_text("Deploy steps.\n", encoding="utf-8")
        (target / ".gemini" / "agents" / "reviewer-bot.md").write_text("# Reviewer bot\n", encoding="utf-8")


def _shim_bin(root: Path, clis: tuple[str, ...], *, exit_code: int = 0) -> tuple[Path, Path]:
    """Create fake agent CLIs that log their argv; returns (bin_dir, log_file)."""
    bin_dir = root / "fake-bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    log = root / "cli-calls.log"
    log.touch()
    for cli in clis:
        shim = bin_dir / cli
        shim.write_text(f'#!/bin/sh\necho "{cli} $*" >> "{log}"\nexit {exit_code}\n', encoding="utf-8")
        shim.chmod(0o755)
    return bin_dir, log


def _wizard(root: Path, answers: str) -> Path:
    path = root / "wizard-answers.txt"
    path.write_text(answers, encoding="utf-8")
    return path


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
        for token in ("--with-live-gate", "--with-eval-integrity", "--tools=", "--update", "--dry-run", "--interactive", "--install-plugins=", "--yes"):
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
                ["AGENTS.md", "CLAUDE.md", "Makefile", "README.md"],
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
                ".agents/hooks.json",
                ".agents/agents/product-owner.md",
                ".agents/agents/architect.md",
                ".agents/agents/engineer.md",
                ".agents/agents/verifier.md",
                ".agents/skills/tdd/SKILL.md",
                ".agents/skills/tdd/mocking.md",
                ".agents/skills/tdd/tests.md",
                ".agents/skills/drift-report/SKILL.md",
                ".agents/skills/plan-author/SKILL.md",
                ".agents/skills/pr-review/SKILL.md",
                ".sdlc/scripts/agent_surfaces.py",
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
            # Claude Code reaches canonical skills/subagents through committed symlinks
            self.assertEqual(os.readlink(target / ".claude" / "skills"), "../.agents/skills")
            self.assertEqual(os.readlink(target / ".claude" / "agents"), "../.agents/agents")
            tracked_links = _run(["git", "ls-files", "-s", ".claude/skills", ".claude/agents"], target)
            self.assertEqual(tracked_links.stdout.count("120000"), 2, tracked_links.stdout)
            agents_md = (target / "AGENTS.md").read_text(encoding="utf-8")
            for heading in ("## SDLC Trigger Matrix", "## Tool Support Matrix", "## Companion Plugin Overlay"):
                self.assertIn(heading, agents_md)
            self.assertEqual((target / "CLAUDE.md").read_text(encoding="utf-8").splitlines()[0], "@AGENTS.md")
            surfaces = _run(["python3", ".sdlc/scripts/agent_surfaces.py", "check"], target)
            self.assertEqual(surfaces.returncode, 0, surfaces.stdout + surfaces.stderr)

            # Antigravity runs hooks with cwd = .agents/: the generated command must work from there
            hooks_cfg = json.loads((target / ".agents" / "hooks.json").read_text(encoding="utf-8"))
            hook_cmd = hooks_cfg["sdlc-safety-guard"]["PreToolUse"][0]["hooks"][0]["command"]
            agy_payload = json.dumps(
                {"toolCall": {"name": "write_file", "args": {"Path": str(target / "src" / "x.py"), "Content": "x = 1\n"}}}
            )
            agy_res = _run(["sh", "-c", hook_cmd], target / ".agents", stdin_text=agy_payload)
            self.assertEqual(agy_res.returncode, 0, agy_res.stdout + agy_res.stderr)
            self.assertEqual(json.loads(agy_res.stdout).get("decision"), "deny", agy_res.stdout)

            for absent_rel in (
                "DSH.md",
                "GEMINI.md",
                ".gemini",
                "CODEX.md",
                ".cursorrules",
                ".cursor",
                ".github/copilot-instructions.md",
                ".claude/commands",
                ".codex",
                ".github/agents",
                "hooks.json",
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
                target / ".agents" / "skills" / "adversarial-review" / "SKILL.md"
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
            self.assertIn("!.claude/skills\n", gitignore)
            self.assertIn("!.claude/agents\n", gitignore)
            self.assertIn(".superpowers/", gitignore)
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
            for name in ("product-owner", "architect", "engineer", "verifier"):
                self.assertTrue((subset / ".codex" / "agents" / f"{name}.toml").is_file())
            # Cursor reads AGENTS.md, .agents/skills, and .claude/agents natively: no extra files
            for absent in ("CODEX.md", ".cursorrules", ".cursor", "DSH.md", ".github/agents"):
                self.assertFalse((subset / absent).exists(), absent)
            self.assertIn("load natively", res_sub.stdout)
            self.assertEqual(_run(["make", "verify"], subset).returncode, 0)

            all_tools = Path(tmpdir) / "all-tools-app"
            res_all = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(all_tools), "--stack=python", "--tools=all"],
                Path(tmpdir),
            )
            self.assertEqual(res_all.returncode, 0, res_all.stdout + res_all.stderr)
            for rel in ("DSH.md", ".codex/agents/verifier.toml", ".github/agents/verifier.agent.md"):
                self.assertTrue((all_tools / rel).exists(), f"Missing surface for --tools=all: {rel}")
            self.assertIn('sandbox_mode = "read-only"', (all_tools / ".codex/agents/verifier.toml").read_text(encoding="utf-8"))
            for absent in ("CODEX.md", ".cursorrules", ".cursor", ".github/copilot-instructions.md"):
                self.assertFalse((all_tools / absent).exists(), absent)
            self.assertIn("AGENTS.md", (all_tools / "DSH.md").read_text(encoding="utf-8"))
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
            for fname in ("AGENTS.md", "CLAUDE.md", "Makefile", "README.md", ".claude/settings.json", ".agents/hooks.json", "docs/FEATURE-MAP.md"):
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
            upd_default = _run(["bash", str(BOOTSTRAP_ROOT), str(legacy), "--update", "--keep-layout"], Path(tmpdir))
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
            upd_force = _run(["bash", str(BOOTSTRAP_ROOT), str(legacy), "--update", "--force", "--keep-layout"], Path(tmpdir))
            self.assertEqual(upd_force.returncode, 0, upd_force.stdout + upd_force.stderr)
            self.assertFalse((legacy / ".sdlc" / "scripts").exists())
            self.assertNotIn("# old v1 marker", (legacy / "scripts" / "agent_guard.py").read_text(encoding="utf-8"))
            guard_after = json.loads((legacy / "sdlc-guard.json").read_text(encoding="utf-8"))
            self.assertNotIn("require_spec_mermaid", guard_after)
            # The default run may already back up files it recognised from past releases (spec §3.12);
            # the --force run must back up the locally modified v1 guard before replacing it.
            backup_dirs = sorted(p for p in (legacy / ".sdlc" / ".backup").iterdir() if p.is_dir())
            self.assertGreaterEqual(len(backup_dirs), 1)
            self.assertIn(
                "# old v1 marker",
                (backup_dirs[-1] / "scripts" / "agent_guard.py").read_text(encoding="utf-8"),
            )
            ver_after = _run(["make", "verify"], legacy)
            self.assertEqual(ver_after.returncode, 0, ver_after.stdout + ver_after.stderr)
            eval_after = _run(["make", "eval"], legacy)
            self.assertEqual(eval_after.returncode, 0, eval_after.stdout + eval_after.stderr)


    def test_update_migrates_pristine_legacy_agent_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "legacy-agents"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            _make_legacy_agent_layout(target, customize=False)

            dry = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--dry-run"], Path(tmpdir))
            self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
            self.assertIn("Legacy agent-surface migration:", dry.stdout)
            self.assertIn(
                "[MIGRATE] .gemini/skills/team-style/SKILL.md -> .agents/skills/team-style/SKILL.md",
                dry.stdout,
            )
            self.assertIn("[REMOVE] GEMINI.md (retired surface)", dry.stdout)
            self.assertTrue((target / "GEMINI.md").is_file())
            self.assertTrue((target / ".gemini").is_dir())
            self.assertFalse((target / ".sdlc" / ".backup").exists())

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            for gone in ("GEMINI.md", "CODEX.md", ".gemini", ".claude/commands"):
                self.assertFalse((target / gone).exists(), f"{gone} should be migrated away")
            self.assertTrue((target / ".agents" / "skills" / "team-style" / "SKILL.md").is_file())
            self.assertFalse((target / ".agents" / "skills").is_symlink())
            self.assertTrue((target / ".agents" / "hooks.json").is_file())
            self.assertEqual(os.readlink(target / ".claude" / "skills"), "../.agents/skills")
            self.assertEqual(os.readlink(target / ".claude" / "agents"), "../.agents/agents")
            self.assertIn("## SDLC Trigger Matrix", (target / "AGENTS.md").read_text(encoding="utf-8"))

            backup = next((target / ".sdlc" / ".backup").iterdir())
            self.assertTrue((backup / "GEMINI.md").is_file())
            self.assertEqual((backup / "AGENTS.md").read_text(encoding="utf-8"), OLD_AGENTS_MD)
            self.assertTrue((backup / ".gemini" / "skills" / "team-style" / "SKILL.md").is_file())

            # Migrated custom skills must be mapped to an SDLC stage before the check passes
            self.assertIn(
                "[MANUAL MIGRATION] .agents/skills/team-style: map it to a stage in the AGENTS.md SDLC Trigger Matrix",
                upd.stdout,
            )
            self.assertIn("skill `team-style` is not mapped", upd.stdout)
            agents_path = target / "AGENTS.md"
            agents_path.write_text(
                agents_path.read_text(encoding="utf-8").replace(
                    "| `intent-capture` | `product-owner` |", "| `intent-capture`; `team-style` | `product-owner` |", 1
                ),
                encoding="utf-8",
            )
            surfaces = _run(["python3", ".sdlc/scripts/agent_surfaces.py", "check"], target)
            self.assertEqual(surfaces.returncode, 0, surfaces.stdout)
            verify = _run(["make", "verify"], target)
            self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

    def test_update_keeps_customized_legacy_content_until_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "legacy-custom"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            _make_legacy_agent_layout(target, customize=True)

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertIn("[MANUAL MIGRATION] GEMINI.md: merge GEMINI.md into AGENTS.md, then delete it", upd.stdout)
            self.assertIn("[MANUAL MIGRATION] .claude/commands/deploy.md", upd.stdout)
            self.assertIn("[MANUAL MIGRATION] .agents/agents/reviewer-bot.md: add front matter", upd.stdout)
            self.assertEqual((target / "GEMINI.md").read_text(encoding="utf-8"), "# Team rules\nAlways use tabs.\n")
            self.assertTrue((target / ".claude" / "commands" / "deploy.md").is_file())
            self.assertFalse((target / ".claude" / "commands" / "verify.md").exists())
            self.assertTrue((target / ".agents" / "agents" / "reviewer-bot.md").is_file())
            check = _run(["python3", ".sdlc/scripts/agent_surfaces.py", "check"], target)
            self.assertEqual(check.returncode, 1)
            self.assertIn("GEMINI.md", check.stdout)

            frc = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--force"], Path(tmpdir))
            self.assertEqual(frc.returncode, 0, frc.stdout + frc.stderr)
            self.assertFalse((target / "GEMINI.md").exists())
            self.assertFalse((target / ".claude" / "commands").exists())
            backups = sorted((target / ".sdlc" / ".backup").iterdir())
            self.assertTrue(any((b / "GEMINI.md").is_file() for b in backups))
            self.assertTrue(any((b / ".claude" / "commands" / "deploy.md").is_file() for b in backups))

    def test_install_plugins_rejects_unknown_value_before_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "never-created"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--install-plugins=foo"], Path(tmpdir))
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("egm, superpowers, modern-web-guidance, chrome-devtools, all", res.stdout + res.stderr)
            self.assertFalse(target.exists())

    def test_companion_plugins_listed_and_not_installed_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bin_dir, log = _shim_bin(Path(tmpdir), ("agy", "claude", "codex", "copilot"))
            target = Path(tmpdir) / "web-app"
            res = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=typescript"],
                Path(tmpdir),
                env_extra={"SDLC_PLUGIN_PATH": str(bin_dir)},
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(log.read_text(encoding="utf-8"), "", "no plugin command may run without --install-plugins")
            readme = (target / "README.md").read_text(encoding="utf-8")
            for text in (readme, res.stdout):
                for token in (
                    "agy plugin install https://github.com/obra/superpowers",
                    "claude plugin install modern-web-guidance@googlechrome",
                    "codex plugin add chrome-devtools-mcp@chrome-devtools-plugins",
                    "google/elephant-goldfish-model",
                    "SUPERPOWERS_DISABLE_TELEMETRY=1",
                ):
                    self.assertIn(token, text)
                self.assertEqual(text.count("Recommended for this stack"), 2)
            self.assertNotIn("@COMPANION_PLUGINS@", readme)
            registry = (target / "docs" / "references" / "companion-plugins.md").read_text(encoding="utf-8")
            for token in ("v7.0.2", "v1.0.3", "chrome-devtools-mcp-v1.15.0", "CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS"):
                self.assertIn(token, registry)

    def test_install_plugins_runs_only_clis_on_path_and_never_fails_bootstrap(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bin_dir, log = _shim_bin(Path(tmpdir), ("claude",))
            target = Path(tmpdir) / "plug-app"
            res = _run(
                [
                    "bash",
                    str(BOOTSTRAP_ROOT),
                    str(target),
                    "--stack=python",
                    "--install-plugins=superpowers,modern-web-guidance,chrome-devtools",
                ],
                Path(tmpdir),
                env_extra={"SDLC_PLUGIN_PATH": str(bin_dir)},
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            calls = log.read_text(encoding="utf-8").splitlines()
            self.assertEqual(
                calls,
                [
                    "claude plugin marketplace add obra/superpowers-marketplace",
                    "claude plugin install superpowers@superpowers-marketplace",
                    "claude plugin marketplace add GoogleChrome/modern-web-guidance",
                    "claude plugin install modern-web-guidance@googlechrome",
                    "claude plugin marketplace add ChromeDevTools/chrome-devtools-mcp",
                    "claude plugin install chrome-devtools-mcp@chrome-devtools-plugins",
                ],
            )
            for token in (
                "skipped: agy not found",
                "skipped: codex not found",
                "skipped: copilot not found",
                "/add-plugin superpowers",
                "Agent Marketplace: Chrome DevTools",
                "user agent profile",
            ):
                self.assertIn(token, res.stdout)

            failing_bin, _ = _shim_bin(Path(tmpdir) / "fail", ("claude",), exit_code=1)
            target2 = Path(tmpdir) / "plug-fail"
            res2 = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target2), "--stack=python", "--install-plugins=egm"],
                Path(tmpdir),
                env_extra={"SDLC_PLUGIN_PATH": str(failing_bin)},
            )
            self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)
            self.assertIn("failed", res2.stdout)

    def test_wizard_enter_accepts_defaults_and_prints_equivalent_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "wiz-default"
            res = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python"],
                Path(tmpdir),
                env_extra={"SDLC_PROMPT_INPUT": str(_wizard(Path(tmpdir), "\n"))},
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("Proceed? [Y/n] or a number to change it (c = change all)", res.stdout)
            self.assertIn("Equivalent command (no prompts):", res.stdout)
            self.assertIn("--stack=python --yes", res.stdout)
            self.assertTrue((target / "AGENTS.md").is_file())

    def test_wizard_number_changes_one_row_and_rejects_invalid_numbers(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bin_dir, log = _shim_bin(Path(tmpdir), ())
            target = Path(tmpdir) / "wiz-number"
            answers = "9\n4\nn\ny\nn\nn\n\n"
            res = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target)],
                Path(tmpdir),
                env_extra={
                    "SDLC_PROMPT_INPUT": str(_wizard(Path(tmpdir), answers)),
                    "SDLC_PLUGIN_PATH": str(bin_dir),
                },
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("⚠ Choose one of:", res.stdout)
            self.assertIn("changed", res.stdout)
            self.assertIn("--install-plugins=superpowers --yes", res.stdout)
            self.assertNotIn("Stack (python|", res.stdout)
            self.assertIn("skipped: claude not found", res.stdout)

    def test_wizard_change_all_walks_rows_and_reprompts_invalid_answers(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "wiz-all"
            answers = "\n".join(
                [
                    "c",
                    "Billing Service",  # name
                    "",  # stack
                    "y", "", "", "maybe", "n",  # tools: codex, dsh, cursor, copilot (invalid then n)
                    "", "", "", "",  # plugins
                    "", "",  # live, eval
                    "",  # git
                    "",  # accept
                ]
            ) + "\n"
            res = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target)],
                Path(tmpdir),
                env_extra={"SDLC_PROMPT_INPUT": str(_wizard(Path(tmpdir), answers))},
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("⚠ Please answer y or n.", res.stdout)
            self.assertIn("# Billing Service", (target / "README.md").read_text(encoding="utf-8"))
            self.assertTrue((target / ".codex" / "agents" / "verifier.toml").is_file())
            self.assertIn("--name='Billing Service'", res.stdout)
            self.assertIn("--tools=codex", res.stdout)

    def test_wizard_flags_fix_rows_and_noninteractive_paths_skip_prompts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "wiz-flags"
            answers = "c\n\n\n\n\n\n\n\n\n\n"
            res = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python", "--tools=codex"],
                Path(tmpdir),
                env_extra={"SDLC_PROMPT_INPUT": str(_wizard(Path(tmpdir), answers))},
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertNotIn("Stack (python|", res.stdout)
            self.assertNotIn("Extra agent tools (Antigravity", res.stdout)
            self.assertRegex(res.stdout, r"Stack\s+python\s+flag")

            for extra_args, env_extra in ((["--yes"], {}), ([], {"CI": "1"})):
                target_ni = Path(tmpdir) / f"wiz-ni-{len(extra_args)}"
                res_ni = _run(
                    ["bash", str(BOOTSTRAP_ROOT), str(target_ni), "--stack=python", *extra_args],
                    Path(tmpdir),
                    env_extra={"SDLC_PROMPT_INPUT": str(_wizard(Path(tmpdir), "n\n")), **env_extra},
                )
                self.assertEqual(res_ni.returncode, 0, res_ni.stdout + res_ni.stderr)
                self.assertIn("Non-interactive: using defaults", res_ni.stdout)
                self.assertNotIn("Proceed? [Y/n]", res_ni.stdout)
                self.assertTrue((target_ni / "AGENTS.md").is_file())

    def test_wizard_abort_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "wiz-abort"
            res = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python"],
                Path(tmpdir),
                env_extra={"SDLC_PROMPT_INPUT": str(_wizard(Path(tmpdir), "n\n"))},
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("Aborted. No files were written.", res.stdout)
            self.assertFalse(target.exists())

    def test_wizard_update_shows_detected_state_and_migration_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "wiz-update"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            _make_legacy_agent_layout(target, customize=False)
            upd = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--dry-run"],
                Path(tmpdir),
                env_extra={"SDLC_PROMPT_INPUT": str(_wizard(Path(tmpdir), "\n"))},
            )
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertIn("Old Gemini-era files", upd.stdout)
            self.assertRegex(upd.stdout, r"\d+ migrate · \d+ remove · \d+ rewrite · \d+ manual merge")
            self.assertRegex(upd.stdout, r"Modified managed files\s+skip\s+default")
            self.assertRegex(upd.stdout, r"Extra agent tools\s+none\s+detected")
            self.assertRegex(upd.stdout, r"Companion plugins \(install now\)\s+none\s+default")

    def test_update_prunes_surfaces_of_deselected_tools(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "prune-tools"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python", "--tools=all"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            for rel in ("DSH.md", ".codex/agents/verifier.toml", ".github/agents/verifier.agent.md"):
                self.assertTrue((target / rel).is_file(), rel)

            upd = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--tools=antigravity,claude"],
                Path(tmpdir),
            )
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertIn("[REMOVE] DSH.md (dsh no longer selected)", upd.stdout)
            for gone in ("DSH.md", ".codex", ".github/agents"):
                self.assertFalse((target / gone).exists(), f"{gone} should be pruned")
            self.assertTrue((target / ".github" / "workflows").is_dir())
            backup = next((target / ".sdlc" / ".backup").iterdir())
            self.assertTrue((backup / "DSH.md").is_file())
            self.assertTrue((backup / ".codex" / "agents" / "verifier.toml").is_file())
            manifest = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["tools"], ["antigravity", "claude"])
            self.assertIn("agent-surfaces: consistent", upd.stdout)

            # A customized DSH.md is kept (manual) unless --force
            target2 = Path(tmpdir) / "prune-custom"
            _run(["bash", str(BOOTSTRAP_ROOT), str(target2), "--stack=python", "--tools=dsh"], Path(tmpdir))
            (target2 / "DSH.md").write_text("# Team DSH notes\nSee AGENTS.md.\n", encoding="utf-8")
            upd2 = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target2), "--update", "--tools=antigravity,claude"],
                Path(tmpdir),
            )
            self.assertEqual(upd2.returncode, 0, upd2.stdout + upd2.stderr)
            self.assertIn("[MANUAL MIGRATION] DSH.md", upd2.stdout)
            self.assertTrue((target2 / "DSH.md").is_file())
            frc = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target2), "--update", "--tools=antigravity,claude", "--force"],
                Path(tmpdir),
            )
            self.assertEqual(frc.returncode, 0, frc.stdout + frc.stderr)
            self.assertFalse((target2 / "DSH.md").exists())

    def _old_release(self, sha: str, dest: Path) -> Path:
        """Materialize bootstrap.sh from a past release commit (skips on shallow clones)."""
        if _run(["git", "cat-file", "-e", f"{sha}:bootstrap.sh"], REPO_ROOT).returncode != 0:
            self.skipTest(f"release {sha} not in local git history")
        dest.write_text(_run(["git", "show", f"{sha}:bootstrap.sh"], REPO_ROOT).stdout, encoding="utf-8")
        return dest

    def test_update_cleans_repo_from_pre_manifest_root_layout_release(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "old-root"
            res = _run(["bash", str(old), str(target), "--name=OldRoot", "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue((target / "sdlc-guard.json").is_file())

            upd = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--tools=antigravity,claude"],
                Path(tmpdir),
            )
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            for gone in (
                "GEMINI.md", "CODEX.md", "DSH.md", ".cursorrules", ".cursor", ".github/copilot-instructions.md",
                ".gemini", ".claude/commands", "sdlc-guard.json", "sdlc-surface.json", "boundaries.json",
                "bands.yaml", "REVIEW.md", "scripts",
            ):
                self.assertFalse((target / gone).exists(), f"{gone} should be cleaned up\n{upd.stdout}")
            for present in (".sdlc/guard.json", ".sdlc/surface.json", ".sdlc/scripts/agent_guard.py", "docs/REVIEW.md"):
                self.assertTrue((target / present).exists(), present)
            guard = json.loads((target / ".sdlc" / "guard.json").read_text(encoding="utf-8"))
            self.assertIn(".sdlc/scripts/", guard["code_prefixes"])
            manifest = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["layout"], "tidy")
            self.assertNotIn("MANUAL MIGRATION", upd.stdout)
            self.assertIn("agent-surfaces: consistent", upd.stdout)
            verify = _run(["make", "verify"], target)
            self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

    def test_update_keep_layout_and_edited_legacy_file_stays_manual(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "old-keep"
            res = _run(["bash", str(old), str(target), "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            (target / "CODEX.md").write_text("# Team Codex notes\n", encoding="utf-8")

            upd = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--keep-layout", "--tools=antigravity,claude"],
                Path(tmpdir),
            )
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertTrue((target / "sdlc-guard.json").is_file())
            self.assertTrue((target / "scripts" / "agent_guard.py").is_file())
            self.assertFalse((target / ".sdlc" / "scripts").exists())
            self.assertIn("[MANUAL MIGRATION] CODEX.md", upd.stdout)
            self.assertEqual((target / "CODEX.md").read_text(encoding="utf-8"), "# Team Codex notes\n")
            self.assertFalse((target / "GEMINI.md").exists())

    def test_update_from_previous_tidy_release_is_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("9766f28", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "old-tidy"
            res = _run(["bash", str(old), str(target), "--stack=python", "--tools=all"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            upd = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--tools=antigravity,claude"],
                Path(tmpdir),
            )
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            for gone in ("GEMINI.md", "CODEX.md", "DSH.md", ".cursorrules", ".cursor", ".gemini", ".claude/commands"):
                self.assertFalse((target / gone).exists(), gone)
            self.assertIn("agent-surfaces: consistent", upd.stdout)
            self.assertEqual(_run(["make", "verify"], target).returncode, 0)

    def test_update_survives_non_utf8_living_doc_and_no_tty_skips_wizard(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "bad-bytes"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            # No CI, no --yes, no SDLC_PROMPT_INPUT, and no controlling terminal: wizard must not prompt
            self.assertIn("Non-interactive: using defaults", res.stdout)
            self.assertNotIn("Proceed? [Y/n]", res.stdout)
            lessons = target / "docs" / "references" / "lessons.md"
            lessons.write_bytes(lessons.read_bytes() + b"\xff\xfe not utf-8\n")
            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--dry-run"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertIn("Update Summary:", upd.stdout)

if __name__ == "__main__":
    unittest.main()
