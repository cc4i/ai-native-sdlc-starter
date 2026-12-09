"""End-to-end integration tests for standalone bootstrap.sh (tidy .sdlc/ layout, --tools, and --update)."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP_ROOT = REPO_ROOT / "bootstrap.sh"
BOOTSTRAP_SCRIPTS = REPO_ROOT / "scripts" / "bootstrap.sh"
BOOTSTRAP_WRAPPER = (
    "#!/usr/bin/env bash\n"
    "set -euo pipefail\n"
    'SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\n'
    'exec bash "${SCRIPT_DIR}/../bootstrap.sh" "$@"\n'
)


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
    def test_bootstrap_is_packed_and_wrapper_forwards(self) -> None:
        check = _run(["python3", str(REPO_ROOT / "scripts" / "build_bootstrap.py"), "--check"], REPO_ROOT)
        self.assertEqual(check.returncode, 0, check.stdout[-2000:] + check.stderr)
        self.assertEqual(BOOTSTRAP_SCRIPTS.read_text(encoding="utf-8"), BOOTSTRAP_WRAPPER)
        self.assertTrue(os.access(BOOTSTRAP_SCRIPTS, os.X_OK))
        for script in (BOOTSTRAP_ROOT, BOOTSTRAP_SCRIPTS):
            syntax = _run(["bash", "-n", str(script)], REPO_ROOT)
            self.assertEqual(syntax.returncode, 0, syntax.stderr)

        help_res = _run(["bash", str(BOOTSTRAP_ROOT), "--help"], REPO_ROOT)
        wrapped_help = _run(["bash", str(BOOTSTRAP_SCRIPTS), "--help"], REPO_ROOT)
        self.assertEqual(help_res.returncode, 0)
        self.assertEqual(wrapped_help.returncode, 0)
        self.assertEqual(wrapped_help.stdout, help_res.stdout)
        for token in ("--with-live-gate", "--with-eval-integrity", "--tools=", "--update", "--dry-run", "--interactive", "--install-plugins=", "--yes", "--no-ci", "--with-ci"):
            self.assertIn(token, help_res.stdout)

        guard = _run(["bash", "scripts/bootstrap.sh", "."], REPO_ROOT)
        self.assertEqual(guard.returncode, 1, guard.stdout + guard.stderr)
        self.assertIn("Safety Guard", guard.stdout + guard.stderr)
        self.assertIn("starter repository itself", guard.stdout + guard.stderr)

    def test_phase1_hardening_is_packed(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            target = root / "phase1-demo"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python", "--yes"], root)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            for generated, source in (
                (".sdlc/scripts/agent_guard.py", "scripts/agent_guard.py"),
                (".sdlc/scripts/check_docs_chain.py", "scripts/check_docs_chain.py"),
                (".githooks/pre-push", ".githooks/pre-push"),
                (".sdlc/scripts/install-hooks.sh", "scripts/install-hooks.sh"),
            ):
                with self.subTest(generated=generated):
                    self.assertEqual((target / generated).read_bytes(), (REPO_ROOT / source).read_bytes())

            fake_bin = root / "fake-make-bin"
            fake_bin.mkdir()
            make_log = root / "make-calls.log"
            (fake_bin / "make").write_text(f'#!/bin/sh\necho "make $*" >> "{make_log}"\nexit 0\n', encoding="utf-8")
            (fake_bin / "make").chmod(0o755)
            push = _run(
                ["bash", ".githooks/pre-push", "origin", "https://example.test/repo.git"],
                target,
                stdin_text="refs/heads/feat/x 1111111 refs/heads/main 2222222\n",
                env_extra={"PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}"},
            )
            self.assertEqual(push.returncode, 1, push.stdout + push.stderr)
            self.assertIn("refs/heads/main", push.stderr)
            self.assertFalse(make_log.exists() and make_log.read_text(encoding="utf-8").strip(), "make eval ran")

    def test_default_scaffold_emits_only_sdlc_ci(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "ci-demo"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python", "--yes"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            workflows = target / ".github" / "workflows"
            self.assertEqual(sorted(p.name for p in workflows.iterdir()), ["sdlc-ci.yml"])
            ci_text = (workflows / "sdlc-ci.yml").read_text(encoding="utf-8")
            self.assertIn("python3 .sdlc/scripts/check_docs_chain.py", ci_text)
            self.assertNotIn("@SDLC_SCRIPTS_REL@", ci_text)
            self.assertEqual(
                re.findall(r"(?m)^    name: (.+)$", ci_text),
                ["Docs & SDLC Gates (zero-dependency)", "Verify Review Policies & Harness"],
            )
            manifest = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertIs(manifest.get("with_ci"), True)
            for cmd in (["make", "verify"], ["make", "eval"]):
                r = _run(cmd, target)
                self.assertEqual(r.returncode, 0, f"{cmd} failed:\n{r.stdout}\n{r.stderr}")

    def test_no_ci_persists_across_update_and_with_ci_restores(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "no-ci-demo"
            sdlc_ci = target / ".github" / "workflows" / "sdlc-ci.yml"
            manifest_path = target / ".sdlc" / "manifest.json"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python", "--no-ci", "--yes"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertFalse(sdlc_ci.exists())
            self.assertIs(json.loads(manifest_path.read_text(encoding="utf-8")).get("with_ci"), False)
            lines = res.stdout.splitlines()
            equivalent = lines[lines.index("Equivalent command (no prompts):") + 1]
            self.assertIn("--no-ci", equivalent)

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertFalse(sdlc_ci.exists())
            self.assertIs(json.loads(manifest_path.read_text(encoding="utf-8")).get("with_ci"), False)

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--with-ci", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertTrue(sdlc_ci.is_file())
            self.assertIs(json.loads(manifest_path.read_text(encoding="utf-8")).get("with_ci"), True)

    def test_update_retires_pristine_legacy_workflows(self) -> None:
        expected = {
            "ai-pr-review.yml": "[REMOVE] .github/workflows/ai-pr-review.yml (replaced by .github/workflows/sdlc-ci.yml)",
            "artifact-integrity.yml": "[REMOVE] .github/workflows/artifact-integrity.yml (replaced by .github/workflows/sdlc-ci.yml)",
            "ai-evals.yml": (
                "[REMOVE] .github/workflows/ai-evals.yml (replaced by .github/workflows/sdlc-ci.yml; required check "
                "'Run AI Instruction Evals' is retired, evals now run in 'Verify Review Policies & Harness')"
            ),
        }
        for sha in ("9766f28", "10e955f"):
            with self.subTest(release=sha), tempfile.TemporaryDirectory() as tmpdir:
                old = self._old_release(sha, Path(tmpdir) / "old.sh")
                target = Path(tmpdir) / f"legacy-ci-{sha}"
                res = _run(["bash", str(old), str(target), "--stack=python"], Path(tmpdir))
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                workflows = target / ".github" / "workflows"
                for name in expected:
                    self.assertTrue((workflows / name).is_file(), name)

                upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
                self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
                for name, line in expected.items():
                    self.assertIn(line, upd.stdout)
                    self.assertFalse((workflows / name).exists(), name)
                    backups = list((target / ".sdlc" / ".backup").glob(f"*/.github/workflows/{name}"))
                    self.assertEqual(len(backups), 1, name)
                self.assertTrue((workflows / "sdlc-ci.yml").is_file())
                manual = [ln for ln in upd.stdout.splitlines() if "MANUAL MIGRATION" in ln and ".github/workflows/" in ln]
                self.assertEqual(manual, [])

    def test_update_keeps_customized_legacy_workflow_until_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "custom-legacy-ci"
            res = _run(["bash", str(old), str(target), "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            wf = target / ".github" / "workflows" / "artifact-integrity.yml"
            wf.write_text(wf.read_text(encoding="utf-8") + "\n# team-step\n", encoding="utf-8")

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertTrue(wf.is_file())
            kept = wf.read_text(encoding="utf-8")
            self.assertIn("# team-step", kept)
            self.assertIn(".sdlc/scripts/check_docs_chain.py", kept)
            self.assertNotIn(" .gemini ", kept)
            self.assertIn(
                "[MANUAL MIGRATION] .github/workflows/artifact-integrity.yml: customized; merge team-specific steps "
                "into .github/workflows/sdlc-ci.yml, then delete it",
                upd.stdout,
            )
            self.assertTrue((target / ".github" / "workflows" / "sdlc-ci.yml").is_file())

            forced = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--force", "--yes"], Path(tmpdir))
            self.assertEqual(forced.returncode, 0, forced.stdout + forced.stderr)
            self.assertFalse(wf.exists())
            self.assertIn(
                "[REMOVE] .github/workflows/artifact-integrity.yml (replaced by .github/workflows/sdlc-ci.yml)",
                forced.stdout,
            )
            backups = list((target / ".sdlc" / ".backup").glob("*/.github/workflows/artifact-integrity.yml"))
            self.assertTrue(any("# team-step" in b.read_text(encoding="utf-8") for b in backups), backups)

    def test_update_no_ci_prunes_only_pristine_sdlc_ci(self) -> None:
        for customized in (False, True):
            with self.subTest(customized=customized), tempfile.TemporaryDirectory() as tmpdir:
                target = Path(tmpdir) / "prune-ci"
                res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python", "--yes"], Path(tmpdir))
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                sdlc_ci = target / ".github" / "workflows" / "sdlc-ci.yml"
                if customized:
                    sdlc_ci.write_text(sdlc_ci.read_text(encoding="utf-8") + "# mine\n", encoding="utf-8")

                upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--no-ci", "--yes"], Path(tmpdir))
                self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
                manifest = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
                self.assertIs(manifest.get("with_ci"), False)
                if customized:
                    self.assertTrue(sdlc_ci.is_file())
                    self.assertIn("# mine", sdlc_ci.read_text(encoding="utf-8"))
                    self.assertIn(
                        "[MANUAL MIGRATION] .github/workflows/sdlc-ci.yml: CI is disabled (--no-ci); "
                        "delete it or keep it as your own workflow",
                        upd.stdout,
                    )
                else:
                    self.assertFalse(sdlc_ci.exists())
                    self.assertIn("[REMOVE] .github/workflows/sdlc-ci.yml (CI disabled by --no-ci)", upd.stdout)
                    backups = list((target / ".sdlc" / ".backup").glob("*/.github/workflows/sdlc-ci.yml"))
                    self.assertEqual(len(backups), 1)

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
                ".sdlc/scripts/check_todos.py",
                ".sdlc/scripts/sdlc_doctor.py",
                ".sdlc/scripts/update-sdlc.sh",
                ".sdlc/scripts/verify.sh",
                ".sdlc/scripts/check-artifacts.sh",
                ".sdlc/scripts/install-hooks.sh",
                ".sdlc/scripts/new-intent.sh",
                ".sdlc/scripts/check-control-bands.py",
                ".editorconfig",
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
            expected_version = tomllib.loads(
                (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
            )["project"]["version"]
            self.assertEqual(manifest.get("bootstrap_version"), expected_version)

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
            self.assertIn("evals/last-results.json", gitignore)

            bands_text = (target / ".sdlc" / "bands.yaml").read_text(encoding="utf-8")
            self.assertIn('version: "2.0.0"', bands_text)
            self.assertIn("defaults:", bands_text)
            self.assertIn("sigma:", bands_text)

            self.assertEqual(
                json.loads((target / ".sdlc" / "boundaries.json").read_text(encoding="utf-8")),
                {"rules": [], "allowlist": {}},
            )

            verify = _run(["make", "verify"], target)
            self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

            eval_res = _run(["make", "eval"], target)
            self.assertEqual(eval_res.returncode, 0, eval_res.stdout + eval_res.stderr)
            self.assertTrue((target / "evals" / "last-results.json").is_file())
            git_porcelain = _run(["git", "status", "--porcelain"], target)
            self.assertNotIn("evals/last-results.json", git_porcelain.stdout)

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
                    "| `intent-capture`; `bug-fix` for a reproducible defect | `product-owner` |",
                    "| `intent-capture`; `bug-fix` for a reproducible defect; `team-style` | `product-owner` |",
                    1,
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

    def test_update_pre_manifest_prunes_unused_tools_without_tools_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "pre-manifest-prune"
            res = _run(["bash", str(old), str(target), "--name=PruneTools", "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue((target / "DSH.md").is_file())
            self.assertTrue((target / "CODEX.md").is_file())

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            for gone in ("DSH.md", "CODEX.md", ".cursorrules", ".cursor", ".github/copilot-instructions.md", ".codex", ".github/agents"):
                self.assertFalse((target / gone).exists(), f"{gone} should not exist\n{upd.stdout}")
            manifest = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["tools"], ["antigravity", "claude"])
            self.assertEqual(_run(["make", "verify"], target).returncode, 0)

    def test_update_preserves_custom_pre_manifest_and_manifest_dsh(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            # (a) Pre-manifest customized DSH.md auto-detects dsh and preserves custom body
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            t_custom = Path(tmpdir) / "custom-dsh"
            res = _run(["bash", str(old), str(t_custom), "--name=CustomDsh", "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            custom_dsh = "# Team DSH Directives\nRead AGENTS.md first.\nCustom workflow notes.\n"
            (t_custom / "DSH.md").write_text(custom_dsh, encoding="utf-8")

            upd_a = _run(["bash", str(BOOTSTRAP_ROOT), str(t_custom), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd_a.returncode, 0, upd_a.stdout + upd_a.stderr)
            self.assertTrue((t_custom / "DSH.md").is_file())
            self.assertEqual((t_custom / "DSH.md").read_text(encoding="utf-8"), custom_dsh)
            manifest_a = json.loads((t_custom / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertIn("dsh", manifest_a["tools"])
            self.assertFalse((t_custom / ".codex").exists())
            self.assertFalse((t_custom / ".github" / "agents").exists())

            # (b) Manifest-backed repo with untouched DSH.md keeps dsh enabled without --tools
            t_manifest = Path(tmpdir) / "manifest-dsh"
            res_b = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(t_manifest), "--name=ManifestDsh", "--stack=python", "--tools=dsh", "--yes"],
                Path(tmpdir),
            )
            self.assertEqual(res_b.returncode, 0, res_b.stdout + res_b.stderr)
            self.assertTrue((t_manifest / "DSH.md").is_file())
            upd_b = _run(["bash", str(BOOTSTRAP_ROOT), str(t_manifest), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd_b.returncode, 0, upd_b.stdout + upd_b.stderr)
            self.assertTrue((t_manifest / "DSH.md").is_file())
            manifest_b = json.loads((t_manifest / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest_b["tools"], ["antigravity", "claude", "dsh"])

    def test_update_92c63bc_reads_gemini_headers_and_removes_pristine_gemini_md(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("92c63bc", Path(tmpdir) / "old92.sh")
            target = Path(tmpdir) / "old-92"
            res = _run(["bash", str(old), str(target), "--name=CustomLegacy", "--stack=go"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertFalse((target / "README.md").exists())
            self.assertTrue((target / "GEMINI.md").is_file())

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertFalse((target / "GEMINI.md").exists(), f"pristine 92c63bc GEMINI.md should be removed\n{upd.stdout}")
            self.assertNotIn("[MANUAL MIGRATION] GEMINI.md", upd.stdout)

    def test_wizard_tools_refreshes_migration_summary_before_proceeding(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "wiz-tools-refresh"
            res = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python", "--tools=dsh", "--yes"],
                Path(tmpdir),
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            # Row 3 = Extra agent tools -> codex(n), dsh(n), cursor(n), copilot(n), then Enter to proceed
            answers = "3\nn\nn\nn\nn\n\n"
            upd = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--dry-run"],
                Path(tmpdir),
                env_extra={"SDLC_PROMPT_INPUT": str(_wizard(Path(tmpdir), answers))},
            )
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            # First render had "none detected"; after deselecting dsh, re-rendered table shows 1 remove
            self.assertIn("Old Gemini-era files", upd.stdout)
            self.assertIn("0 migrate · 1 remove · 0 rewrite · 0 manual merge", upd.stdout)

    def test_update_migrates_customized_scripts_with_depth_and_real_test_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "custom-scripts"
            res = _run(["bash", str(old), str(target), "--name=CustomScripts", "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            # Real unit test that proves verify.sh actually runs tests/ from repo root (not silently from .sdlc/)
            (target / "tests").mkdir(exist_ok=True)
            (target / "tests" / "test_smoke.py").write_text(
                "import unittest\n"
                "class SmokeTest(unittest.TestCase):\n"
                "    def test_smoke_marker_executed(self):\n"
                "        print('SMOKE_TEST_RAN_FROM_ROOT')\n"
                "        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            # Customize 7 legacy scripts with single-parent root resolution and local comments
            for name in (
                "check-artifacts.sh",
                "verify.sh",
                "generate_docs_index.py",
                "check_feature_map.py",
                "check-control-bands.py",
                "install-hooks.sh",
                "check_agents_md.py",
            ):
                p = target / "scripts" / name
                p.write_text(p.read_text(encoding="utf-8") + f"\n# custom-{name}\n", encoding="utf-8")
            _run(["git", "add", "--", "."], target)
            _run(["git", "commit", "-q", "-m", "customize scripts and add smoke test"], target)

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertFalse((target / "scripts").exists(), "legacy scripts/ should be emptied and removed")

            backup = next((target / ".sdlc" / ".backup").iterdir())
            for name in (
                "check-artifacts.sh",
                "verify.sh",
                "generate_docs_index.py",
                "check_feature_map.py",
                "check-control-bands.py",
                "install-hooks.sh",
                "check_agents_md.py",
            ):
                moved = target / ".sdlc" / "scripts" / name
                self.assertTrue(moved.is_file(), name)
                self.assertIn(f"# custom-{name}", moved.read_text(encoding="utf-8"))
                self.assertTrue((backup / "upstream" / ".sdlc" / "scripts" / name).is_file(), name)

            # verify.sh must reference ./.sdlc/boundaries.json and ./.sdlc/surface.json (fixed ./ regex)
            vtext = (target / ".sdlc" / "scripts" / "verify.sh").read_text(encoding="utf-8")
            self.assertIn("./.sdlc/boundaries.json", vtext)
            self.assertIn("./.sdlc/surface.json", vtext)
            self.assertNotIn('".gemini/', (target / ".sdlc" / "scripts" / "check-artifacts.sh").read_text(encoding="utf-8"))
            self.assertIn(".sdlc/scripts/generate_docs_index.py", (target / "docs" / "INDEX.md").read_text(encoding="utf-8"))

            ver = _run(["make", "verify"], target)
            self.assertEqual(ver.returncode, 0, ver.stdout + ver.stderr)
            self.assertIn("SMOKE_TEST_RAN_FROM_ROOT", ver.stdout + ver.stderr)
            self.assertEqual(_run(["make", "audit"], target).returncode, 0)
            self.assertEqual(_run(["make", "check-bands"], target).returncode, 0)

    def test_update_self_heals_already_migrated_broken_tidy_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "broken-tidy"
            res = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--name=BrokenTidy", "--stack=python", "--with-eval-integrity", "--yes"],
                Path(tmpdir),
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            # Simulate a repo already broken by an earlier v2.0.0 migration
            # Include a .sdlc/ comment in verify.sh AND single-quoted 'bands.yaml' in check-control-bands.py
            (target / ".sdlc" / "scripts" / "verify.sh").write_text(
                '#!/usr/bin/env bash\nset -euo pipefail\n# migrated into .sdlc/ partially\n'
                'ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"\n'
                'cd "${ROOT_DIR}"\nbash ./scripts/check-artifacts.sh\n'
                'if [ -f "./boundaries.json" ]; then python3 ./scripts/check_boundaries.py --check; fi\n'
                '# custom-keep\n',
                encoding="utf-8",
            )
            (target / ".sdlc" / "scripts" / "check-control-bands.py").write_text(
                '#!/usr/bin/env python3\nimport sys\nfrom pathlib import Path\n'
                'root_dir = Path(__file__).resolve().parent.parent\n'
                "bands_file = root_dir / 'bands.yaml'\n"
                'assert bands_file.exists()\nprint("custom-bands-ok")\n',
                encoding="utf-8",
            )
            em = json.loads((target / "evals" / "manifest.json").read_text(encoding="utf-8"))
            em["anti_contamination"]["scan_dirs"] = [".gemini/skills", ".gemini/agents"]
            em["anti_contamination"]["forbidden_tokens"] = ["SECRET_BENCH_TOKEN"]
            (target / "evals" / "manifest.json").write_text(json.dumps(em, indent=2) + "\n", encoding="utf-8")

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            vtext = (target / ".sdlc" / "scripts" / "verify.sh").read_text(encoding="utf-8")
            self.assertIn("# custom-keep", vtext)
            self.assertIn("./.sdlc/scripts/check-artifacts.sh", vtext)
            self.assertIn("./.sdlc/boundaries.json", vtext)
            self.assertEqual(_run(["make", "verify"], target).returncode, 0)
            self.assertEqual(_run(["make", "check-bands"], target).returncode, 0)
            self.assertEqual(_run(["make", "eval"], target).returncode, 0)
            em_after = json.loads((target / "evals" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(em_after["anti_contamination"]["scan_dirs"], [".agents/skills", ".agents/agents"])
            self.assertEqual(em_after["anti_contamination"]["forbidden_tokens"], ["SECRET_BENCH_TOKEN"])

            # Run 2 must be strictly idempotent on single-quoted '.sdlc' / 'bands.yaml'
            bands_r1 = (target / ".sdlc" / "scripts" / "check-control-bands.py").read_text(encoding="utf-8")
            self.assertIn("root_dir / '.sdlc' / 'bands.yaml'", bands_r1)
            upd2 = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd2.returncode, 0, upd2.stdout + upd2.stderr)
            bands_r2 = (target / ".sdlc" / "scripts" / "check-control-bands.py").read_text(encoding="utf-8")
            self.assertEqual(bands_r2, bands_r1)
            self.assertNotIn("'.sdlc' / '.sdlc'", bands_r2)

    def test_update_fails_safe_on_syntax_broken_custom_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "bad-syntax"
            res = _run(["bash", str(old), str(target), "--name=BadSyntax", "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            bad_sh = '#!/usr/bin/env bash\nROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"\nif [ -d "src" ; then\n  echo "unclosed\n'
            bad_py = '#!/usr/bin/env python3\nfrom pathlib import Path\nroot_dir = Path(__file__).resolve().parent.parent\ndef broken(:\n'
            (target / "scripts" / "verify.sh").write_text(bad_sh, encoding="utf-8")
            (target / "scripts" / "check-control-bands.py").write_text(bad_py, encoding="utf-8")

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertEqual((target / ".sdlc" / "scripts" / "verify.sh").read_text(encoding="utf-8"), bad_sh)
            self.assertEqual((target / ".sdlc" / "scripts" / "check-control-bands.py").read_text(encoding="utf-8"), bad_py)
            backup = next((target / ".sdlc" / ".backup").iterdir())
            up_v = backup / "upstream" / ".sdlc" / "scripts" / "verify.sh"
            up_b = backup / "upstream" / ".sdlc" / "scripts" / "check-control-bands.py"
            self.assertTrue(up_v.is_file())
            self.assertTrue(up_b.is_file())
            self.assertIn("[MANUAL MIGRATION] .sdlc/scripts/verify.sh", upd.stdout)
            self.assertIn(up_v.relative_to(target).as_posix(), upd.stdout)
            self.assertIn("[MANUAL MIGRATION] .sdlc/scripts/check-control-bands.py", upd.stdout)
            self.assertIn(up_b.relative_to(target).as_posix(), upd.stdout)

    def test_update_clean_10e955f_with_tier3_addons_passes_all_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "clean-tier3"
            res = _run(
                ["bash", str(old), str(target), "--name=CleanTier3", "--stack=python", "--with-eval-integrity", "--with-live-gate"],
                Path(tmpdir),
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            for cmd in (
                ["make", "verify"],
                ["make", "eval"],
                ["make", "audit"],
                ["python3", ".sdlc/scripts/verify_live_receipt.py", "--mint"],
            ):
                r = _run(cmd, target)
                self.assertEqual(r.returncode, 0, f"{cmd} failed:\n{r.stdout}\n{r.stderr}")
            surf = json.loads((target / ".sdlc" / "surface.json").read_text(encoding="utf-8"))
            self.assertEqual([t["path"] for t in surf["surface_dir_triggers"]], [".sdlc/scripts/"])

    def test_update_eval_manifest_custom_config_and_run2_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            # (a) Customized eval-config.json + untouched evals/manifest.json
            ta = Path(tmpdir) / "eval-a"
            _run(["bash", str(old), str(ta), "--name=EvalA", "--stack=python", "--with-eval-integrity"], Path(tmpdir))
            cfg_a = json.loads((ta / "evals" / "eval-config.json").read_text(encoding="utf-8"))
            cfg_a["description"] = "Custom team evals"
            (ta / "evals" / "eval-config.json").write_text(json.dumps(cfg_a, indent=2) + "\n", encoding="utf-8")
            _run(["python3", "scripts/audit_eval_integrity.py", "--update-manifest"], ta)

            ua1 = _run(["bash", str(BOOTSTRAP_ROOT), str(ta), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(ua1.returncode, 0, ua1.stdout + ua1.stderr)
            self.assertEqual(_run(["make", "verify"], ta).returncode, 0)
            self.assertEqual(_run(["make", "eval"], ta).returncode, 0)
            backups_before = sorted((ta / ".sdlc" / ".backup").iterdir())
            ua2 = _run(["bash", str(BOOTSTRAP_ROOT), str(ta), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(ua2.returncode, 0, ua2.stdout + ua2.stderr)
            self.assertNotIn("[WARN+SKIP (modified)] evals/manifest.json", ua2.stdout)
            self.assertNotIn("[UPDATE] evals/manifest.json", ua2.stdout)
            self.assertEqual(sorted((ta / ".sdlc" / ".backup").iterdir()), backups_before)

            # (b) Customized eval-config.json + customized evals/manifest.json
            tb = Path(tmpdir) / "eval-b"
            _run(["bash", str(old), str(tb), "--name=EvalB", "--stack=python", "--with-eval-integrity"], Path(tmpdir))
            cfg_b = json.loads((tb / "evals" / "eval-config.json").read_text(encoding="utf-8"))
            cfg_b["description"] = "Custom B evals"
            (tb / "evals" / "eval-config.json").write_text(json.dumps(cfg_b, indent=2) + "\n", encoding="utf-8")
            man_b = json.loads((tb / "evals" / "manifest.json").read_text(encoding="utf-8"))
            man_b["anti_contamination"]["scan_dirs"] = [".gemini/skills", ".gemini/agents", "src"]
            man_b["anti_contamination"]["forbidden_tokens"] = ["HELD_OUT_TOKEN_42"]
            (tb / "evals" / "manifest.json").write_text(json.dumps(man_b, indent=2) + "\n", encoding="utf-8")
            _run(["python3", "scripts/audit_eval_integrity.py", "--update-manifest"], tb)

            ub1 = _run(["bash", str(BOOTSTRAP_ROOT), str(tb), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(ub1.returncode, 0, ub1.stdout + ub1.stderr)
            b1 = next((tb / ".sdlc" / ".backup").iterdir())
            self.assertTrue((b1 / "evals" / "manifest.json").is_file(), "evals/manifest.json must be backed up before mutation")
            man_b_after = json.loads((tb / "evals" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(man_b_after["anti_contamination"]["scan_dirs"], [".agents/skills", ".agents/agents", "src"])
            self.assertEqual(man_b_after["anti_contamination"]["forbidden_tokens"], ["HELD_OUT_TOKEN_42"])
            self.assertEqual(_run(["make", "verify"], tb).returncode, 0)
            self.assertEqual(_run(["make", "eval"], tb).returncode, 0)

            backups_b = sorted((tb / ".sdlc" / ".backup").iterdir())
            manifest_bytes_b = (tb / ".sdlc" / "manifest.json").read_bytes()
            ub2 = _run(["bash", str(BOOTSTRAP_ROOT), str(tb), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(ub2.returncode, 0, ub2.stdout + ub2.stderr)
            self.assertIn("[WARN+SKIP (modified)] evals/manifest.json", ub2.stdout)
            self.assertEqual(sorted((tb / ".sdlc" / ".backup").iterdir()), backups_b)
            self.assertEqual((tb / ".sdlc" / "manifest.json").read_bytes(), manifest_bytes_b)
            # Customizations must NOT be wiped on Run 2
            man_b_r2 = json.loads((tb / "evals" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(man_b_r2["anti_contamination"]["forbidden_tokens"], ["HELD_OUT_TOKEN_42"])

    def test_update_creates_missing_docs_reviews_and_auto_sets_legacy_max_number(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old92 = self._old_release("92c63bc", Path(tmpdir) / "old92.sh")
            t92 = Path(tmpdir) / "legacy-92-docs"
            _run(["bash", str(old92), str(t92), "--name=Legacy92", "--stack=python"], Path(tmpdir))
            # Create pre-YAML numbered docs under docs/specs and docs/reports (no guard.json yet)
            (t92 / "docs" / "specs").mkdir(parents=True, exist_ok=True)
            (t92 / "docs" / "reports").mkdir(parents=True, exist_ok=True)
            (t92 / "docs" / "specs" / "004-old-spec.md").write_text("# Old spec\n", encoding="utf-8")
            (t92 / "docs" / "reports" / "005-old-report.md").write_text("# Old report\n", encoding="utf-8")

            # Dry-run previews [MKDIR] docs/reviews/ without creating it
            dry92 = _run(["bash", str(BOOTSTRAP_ROOT), str(t92), "--update", "--dry-run", "--yes"], Path(tmpdir))
            self.assertEqual(dry92.returncode, 0, dry92.stdout + dry92.stderr)
            self.assertIn("[MKDIR] docs/reviews/", dry92.stdout)
            self.assertFalse((t92 / "docs" / "reviews").exists())

            u92 = _run(["bash", str(BOOTSTRAP_ROOT), str(t92), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(u92.returncode, 0, u92.stdout + u92.stderr)
            self.assertTrue((t92 / "docs" / "reviews").is_dir())
            guard = json.loads((t92 / ".sdlc" / "guard.json").read_text(encoding="utf-8"))
            self.assertEqual(guard["legacy_max_number"], 5)
            chk = _run(["bash", ".sdlc/scripts/check-artifacts.sh"], t92)
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

            # Also verify --keep-layout creates sdlc-guard.json with auto-detected legacy_max_number
            tk = Path(tmpdir) / "legacy-92-keep"
            _run(["bash", str(old92), str(tk), "--name=LegacyKeep", "--stack=python"], Path(tmpdir))
            (tk / "docs" / "specs").mkdir(parents=True, exist_ok=True)
            (tk / "docs" / "specs" / "003-keep-spec.md").write_text("# Keep spec\n", encoding="utf-8")
            uk = _run(["bash", str(BOOTSTRAP_ROOT), str(tk), "--update", "--keep-layout", "--yes"], Path(tmpdir))
            self.assertEqual(uk.returncode, 0, uk.stdout + uk.stderr)
            guard_k = json.loads((tk / "sdlc-guard.json").read_text(encoding="utf-8"))
            self.assertEqual(guard_k["legacy_max_number"], 3)

    def test_update_normalizes_customized_gitignore_idempotently(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "custom-gi"
            _run(["bash", str(old), str(target), "--name=CustomGI", "--stack=python"], Path(tmpdir))
            gi = target / ".gitignore"
            gi.write_text(
                gi.read_text(encoding="utf-8") + "\n!.claude/skills/\n# my team rule\ncustom-secrets/*.key\n",
                encoding="utf-8",
            )
            _run(["git", "add", "--", ".gitignore"], target)
            _run(["git", "commit", "-q", "-m", "customize gitignore"], target)

            u1 = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(u1.returncode, 0, u1.stdout + u1.stderr)
            gi_text = gi.read_text(encoding="utf-8")
            self.assertIn("custom-secrets/*.key", gi_text)
            self.assertIn("!.claude/skills\n!.claude/agents\n", gi_text)
            self.assertNotIn(".claude/commands", gi_text)
            self.assertNotIn("!.claude/skills/", gi_text)
            self.assertIn(".sdlc/.backup/", gi_text)
            self.assertIn("evals/last-results.json", gi_text)
            self.assertEqual(_run(["make", "verify"], target).returncode, 0)

            backups_before = sorted((target / ".sdlc" / ".backup").iterdir())
            u2 = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(u2.returncode, 0, u2.stdout + u2.stderr)
            self.assertNotIn("[REWRITE] .gitignore", u2.stdout)
            self.assertEqual(sorted((target / ".sdlc" / ".backup").iterdir()), backups_before)

    def test_update_migrates_customized_hooks_ci_evals_makefile_directives_and_respects_keep_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "custom-all"
            _run(
                ["bash", str(old), str(target), "--name=CustomAll", "--stack=python", "--with-eval-integrity", "--with-live-gate"],
                Path(tmpdir),
            )
            # Non-SDLC nested script & custom CI workflow must remain intact and keep scripts/ triggers
            (target / "scripts" / "nested").mkdir(parents=True, exist_ok=True)
            (target / "scripts" / "nested" / "job.py").write_text("print('app job')\n", encoding="utf-8")
            (target / ".github" / "workflows" / "ci.yml").write_text("name: AppCI\non: push\n", encoding="utf-8")

            # Customize hooks, CI workflows (including block-list ai-evals), evals, Makefile, settings, lessons, CLAUDE, AGENTS
            (target / ".githooks" / "pre-commit").write_text(
                (target / ".githooks" / "pre-commit").read_text(encoding="utf-8") + "\n# custom-pc\n", encoding="utf-8"
            )
            (target / ".githooks" / "pre-push").write_text(
                (target / ".githooks" / "pre-push").read_text(encoding="utf-8") + "\n# custom-pp\n", encoding="utf-8"
            )
            (target / ".github" / "workflows" / "artifact-integrity.yml").write_text(
                (target / ".github" / "workflows" / "artifact-integrity.yml").read_text(encoding="utf-8") + "\n# custom-ai\n",
                encoding="utf-8",
            )
            (target / ".github" / "workflows" / "ai-evals.yml").write_text(
                "name: Custom Evals\non:\n  pull_request:\n    paths:\n"
                "    - 'GEMINI.md'\n    - 'AGENTS.md'\n    - 'REVIEW.md'\n    - '.gemini/**'\n    - '.agents/**'\n    - 'evals/**'\n"
                "  push:\n    paths: ['GEMINI.md', 'AGENTS.md', 'REVIEW.md', 'docs/REVIEW.md', '.gemini/**', '.agents/**', 'evals/**']\n",
                encoding="utf-8",
            )
            (target / ".github" / "workflows" / "ai-pr-review.yml").write_text(
                "name: Custom PR\non: pull_request\njobs:\n  r:\n    runs-on: ubuntu-latest\n    steps:\n      - run: bash scripts/check-artifacts.sh\n",
                encoding="utf-8",
            )
            (target / "evals" / "run_evals.py").write_text(
                (target / "evals" / "run_evals.py").read_text(encoding="utf-8")
                .replace("AGENTS.md", "GEMINI.md")
                + "\n# custom-run-evals\n",
                encoding="utf-8",
            )
            (target / "evals" / "eval-config.json").write_text(
                (target / "evals" / "eval-config.json").read_text(encoding="utf-8").replace(
                    "Continuous AI Evals configuration", "Custom evals for REVIEW.md"
                ),
                encoding="utf-8",
            )
            (target / "evals" / "README.md").write_text(
                "# Custom Evals\nRun `python3 scripts/audit_eval_integrity.py` for `.gemini/skills`.\n",
                encoding="utf-8",
            )
            (target / "Makefile").write_text(
                "SDLC_SCRIPTS ?= scripts\nBOUNDARIES_CFG ?= boundaries.json\nSURFACE_CFG ?= sdlc-surface.json\n"
                + (target / "Makefile").read_text(encoding="utf-8")
                + "\n# custom-mk\n",
                encoding="utf-8",
            )
            cs = json.loads((target / ".claude" / "settings.json").read_text(encoding="utf-8"))
            cs["customHookNote"] = True
            (target / ".claude" / "settings.json").write_text(json.dumps(cs, indent=2) + "\n", encoding="utf-8")
            (target / "docs" / "references" / "lessons.md").write_text(
                (target / "docs" / "references" / "lessons.md").read_text(encoding="utf-8") + "\n- Custom lesson\n",
                encoding="utf-8",
            )
            (target / "CLAUDE.md").write_text("# Custom Claude\nSee .claude/agents/verifier.md and .gemini/skills/tdd/SKILL.md\n", encoding="utf-8")
            (target / "AGENTS.md").write_text("# Custom Agents\nRead REVIEW.md and .gemini/hooks.json\n", encoding="utf-8")
            # Also add sdlc-guard.json into sdlc-surface.json registry_triggers
            sf = json.loads((target / "sdlc-surface.json").read_text(encoding="utf-8"))
            sf["registry_triggers"].append({"path": "sdlc-guard.json", "section": "2. Automation & SDLC Gates"})
            (target / "sdlc-surface.json").write_text(json.dumps(sf, indent=2) + "\n", encoding="utf-8")

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)

            # Non-SDLC files untouched
            self.assertTrue((target / "scripts" / "nested" / "job.py").is_file())
            self.assertTrue((target / ".github" / "workflows" / "ci.yml").is_file())

            # Recursive non-SDLC script detection keeps scripts/ and appends .sdlc/scripts/
            surf_after = json.loads((target / ".sdlc" / "surface.json").read_text(encoding="utf-8"))
            self.assertIn(".sdlc/guard.json", [t["path"] for t in surf_after["registry_triggers"]])
            self.assertEqual([t["path"] for t in surf_after["surface_dir_triggers"]], ["scripts/", ".sdlc/scripts/"])
            live_after = json.loads((target / ".sdlc" / "live-suites.json").read_text(encoding="utf-8"))
            suite = live_after["suites"]["live-smoke"]
            self.assertEqual(suite["command"], ["python3", ".sdlc/scripts/check_docs_chain.py"])
            self.assertEqual(suite["dependency_globs"], ["scripts/*.py", ".sdlc/scripts/*.py"])

            # Hooks, workflows, evals, Makefile, settings, lessons migrated
            self.assertIn(".sdlc/scripts/check_docs_chain.py", (target / ".githooks" / "pre-commit").read_text(encoding="utf-8"))
            self.assertIn(".sdlc/scripts/check_docs_chain.py", (target / ".github" / "workflows" / "artifact-integrity.yml").read_text(encoding="utf-8"))
            self.assertNotIn(" .gemini ", (target / ".github" / "workflows" / "artifact-integrity.yml").read_text(encoding="utf-8"))
            ae = (target / ".github" / "workflows" / "ai-evals.yml").read_text(encoding="utf-8")
            self.assertIn("'AGENTS.md'", ae)
            self.assertIn("'.agents/**'", ae)
            self.assertIn("'docs/REVIEW.md'", ae)
            self.assertNotIn("GEMINI.md", ae)
            # Both flush block list and flow list must deduplicate mapped entries
            self.assertEqual(ae.count("'AGENTS.md'"), 2, ae)
            self.assertEqual(ae.count("'.agents/**'"), 2, ae)
            self.assertEqual(ae.count("'docs/REVIEW.md'"), 2, ae)
            self.assertIn(".sdlc/scripts/check-artifacts.sh", (target / ".github" / "workflows" / "ai-pr-review.yml").read_text(encoding="utf-8"))
            re_text = (target / "evals" / "run_evals.py").read_text(encoding="utf-8")
            self.assertIn(".sdlc", re_text)
            self.assertNotIn('"GEMINI.md"', re_text)
            self.assertIn("docs/REVIEW.md", (target / "evals" / "eval-config.json").read_text(encoding="utf-8"))
            self.assertIn(".sdlc/scripts/audit_eval_integrity.py", (target / "evals" / "README.md").read_text(encoding="utf-8"))
            mk = (target / "Makefile").read_text(encoding="utf-8")
            self.assertIn("SDLC_SCRIPTS ?= .sdlc/scripts", mk)
            self.assertIn("./.sdlc/boundaries.json", mk)
            self.assertIn("./.sdlc/surface.json", mk)
            self.assertIn(".sdlc/scripts/agent_guard.py", (target / ".claude" / "settings.json").read_text(encoding="utf-8"))
            lessons = (target / "docs" / "references" / "lessons.md").read_text(encoding="utf-8")
            self.assertNotIn("GEMINI.md", lessons)
            self.assertNotIn("`.agents/skills/` + `.agents/skills/`", lessons)
            self.assertIn(".agents/agents/verifier.md", (target / "CLAUDE.md").read_text(encoding="utf-8"))
            self.assertIn(".agents/hooks.json", (target / "AGENTS.md").read_text(encoding="utf-8"))
            self.assertIn("[MANUAL MIGRATION] CLAUDE.md", upd.stdout)
            self.assertIn("[MANUAL MIGRATION] AGENTS.md", upd.stdout)
            self.assertEqual(_run(["make", "eval"], target).returncode, 0)

            # Pristine manifest-baselined .claude/settings.json and .agents/hooks.json auto-upgrade via PRISTINE_UPGRADE
            tp = Path(tmpdir) / "pristine-hooks-upgrade"
            _run(["bash", str(BOOTSTRAP_ROOT), str(tp), "--name=PristineHooks", "--stack=python", "--yes"], Path(tmpdir))
            old_settings = b'{"hooks":{"PreToolUse":[{"matcher":"Bash","hooks":[{"type":"command","command":"python3 .sdlc/scripts/agent_guard.py"}]}]}}\n'
            old_hooks = b'{"sdlc-safety-guard":{"enabled":true,"PreToolUse":[{"matcher":"run_command","hooks":[{"type":"command","command":"python3 ../.sdlc/scripts/agent_guard.py"}]}]}}\n'
            (tp / ".claude" / "settings.json").write_bytes(old_settings)
            (tp / ".agents" / "hooks.json").write_bytes(old_hooks)
            mp = tp / ".sdlc" / "manifest.json"
            mdata = json.loads(mp.read_text(encoding="utf-8"))
            mdata["files"][".claude/settings.json"]["sha256"] = hashlib.sha256(old_settings).hexdigest()
            mdata["files"][".agents/hooks.json"]["sha256"] = hashlib.sha256(old_hooks).hexdigest()
            mp.write_text(json.dumps(mdata, indent=2) + "\n", encoding="utf-8")
            up_h = _run(["bash", str(BOOTSTRAP_ROOT), str(tp), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(up_h.returncode, 0, up_h.stdout + up_h.stderr)
            self.assertIn("NotebookEdit", (tp / ".claude" / "settings.json").read_text(encoding="utf-8"))
            self.assertIn("notebook_edit", (tp / ".agents" / "hooks.json").read_text(encoding="utf-8"))

            # --keep-layout must NOT leak .sdlc/scripts/ into customized hooks/README,
            # while STILL migrating retired .gemini/ and GEMINI.md/CODEX.md in customized scripts
            tk = Path(tmpdir) / "keep-no-leak"
            _run(["bash", str(old), str(tk), "--name=KeepNoLeak", "--stack=python", "--with-eval-integrity"], Path(tmpdir))
            (tk / "scripts" / "check-artifacts.sh").write_text(
                (tk / "scripts" / "check-artifacts.sh").read_text(encoding="utf-8") + "\n# keep-ca\n", encoding="utf-8"
            )
            (tk / "scripts" / "check_agents_md.py").write_text(
                (tk / "scripts" / "check_agents_md.py").read_text(encoding="utf-8") + "\n# keep-cam\n", encoding="utf-8"
            )
            (tk / ".githooks" / "pre-commit").write_text(
                (tk / ".githooks" / "pre-commit").read_text(encoding="utf-8") + "\n# keep-pc\n", encoding="utf-8"
            )
            (tk / ".githooks" / "pre-push").write_text(
                "#!/usr/bin/env bash\npython3 ./scripts/audit_eval_integrity.py\n# keep-pp\n", encoding="utf-8"
            )
            (tk / "evals" / "README.md").write_text(
                "# Keep Evals\nRun `python3 scripts/audit_eval_integrity.py` on `.gemini/skills`.\n", encoding="utf-8"
            )
            uk = _run(["bash", str(BOOTSTRAP_ROOT), str(tk), "--update", "--keep-layout", "--yes"], Path(tmpdir))
            self.assertEqual(uk.returncode, 0, uk.stdout + uk.stderr)
            self.assertNotIn(".sdlc/scripts/", (tk / ".githooks" / "pre-commit").read_text(encoding="utf-8"))
            self.assertNotIn(".sdlc/scripts/", (tk / ".githooks" / "pre-push").read_text(encoding="utf-8"))
            self.assertNotIn(".sdlc/scripts/", (tk / "evals" / "README.md").read_text(encoding="utf-8"))
            self.assertIn(".agents/skills", (tk / "evals" / "README.md").read_text(encoding="utf-8"))
            ca_k = (tk / "scripts" / "check-artifacts.sh").read_text(encoding="utf-8")
            self.assertIn("# keep-ca", ca_k)
            self.assertNotIn(".gemini/", ca_k)
            self.assertNotIn(".sdlc/scripts/", ca_k)
            cam_k = (tk / "scripts" / "check_agents_md.py").read_text(encoding="utf-8")
            self.assertIn("# keep-cam", cam_k)
            self.assertNotIn('"GEMINI.md"', cam_k)
            self.assertNotIn('"CODEX.md"', cam_k)
            self.assertEqual(_run(["make", "verify"], tk).returncode, 0)
            self.assertEqual(_run(["python3", "scripts/agent_surfaces.py", "check"], tk).returncode, 0)

    def test_update_dry_run_parity_hooks_path_preservation_staging_free_summary_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "dry-parity"
            _run(["bash", str(old), str(target), "--name=DryParity", "--stack=python", "--with-eval-integrity"], Path(tmpdir))
            (target / "scripts" / "verify.sh").write_text(
                (target / "scripts" / "verify.sh").read_text(encoding="utf-8") + "\n# custom-dry-verify\n",
                encoding="utf-8",
            )
            (target / "CLAUDE.md").write_text("# Custom Claude without import\n", encoding="utf-8")
            _run(["git", "config", "core.hooksPath", ".husky"], target)

            def snap(root: Path) -> list[tuple[str, bytes | str]]:
                out: list[tuple[str, bytes | str]] = []
                for p in sorted(root.rglob("*")):
                    if ".git" in p.parts:
                        continue
                    rel = p.relative_to(root).as_posix()
                    if p.is_symlink():
                        out.append((rel, "LINK:" + os.readlink(p)))
                    elif p.is_file():
                        out.append((rel, p.read_bytes()))
                    else:
                        out.append((rel, "DIR"))
                return out

            before = snap(target)
            dry = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--dry-run", "--yes"], Path(tmpdir))
            self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
            self.assertEqual(snap(target), before, "--dry-run must make zero disk mutations")
            self.assertEqual(_run(["git", "config", "--get", "core.hooksPath"], target).stdout.strip(), ".husky")
            # Moved files must be classified accurately, never falsely as CREATE
            self.assertIn("[WARN+SKIP (modified)] .sdlc/scripts/verify.sh", dry.stdout)
            self.assertNotIn("[CREATE] .sdlc/scripts/verify.sh", dry.stdout)
            self.assertIn("[UPDATE] .sdlc/scripts/agent_guard.py", dry.stdout)
            self.assertIn("[SKIP (user-owned)] .sdlc/guard.json", dry.stdout)
            self.assertIn("[REWRITE] .sdlc/scripts/verify.sh", dry.stdout)
            self.assertIn("[REWRITE] .sdlc/surface.json", dry.stdout)

            # Staging-free wizard summary must count non-zero Phase C REWRITE and MANUAL items
            wiz = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--dry-run"],
                Path(tmpdir),
                env_extra={"SDLC_PROMPT_INPUT": str(_wizard(Path(tmpdir), "n\n"))},
            )
            self.assertEqual(wiz.returncode, 0, wiz.stdout + wiz.stderr)
            m_sum = re.search(r"Old Gemini-era files\s+(\d+) migrate · (\d+) remove · (\d+) rewrite · (\d+) manual merge", wiz.stdout)
            self.assertIsNotNone(m_sum, wiz.stdout)
            assert m_sum is not None
            self.assertGreater(int(m_sum.group(3)), 0, "staging-free summary must report Phase C rewrites")
            self.assertGreater(int(m_sum.group(4)), 0, "staging-free summary must report Phase C manual items")

            # Real Run 1: preserves .husky with advisory
            r1 = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            self.assertEqual(_run(["git", "config", "--get", "core.hooksPath"], target).stdout.strip(), ".husky")
            self.assertIn("core.hooksPath", r1.stdout)
            self.assertIn(".husky", r1.stdout)

            # Real Run 2: strict idempotency (zero file writes incl. manifest.json, zero new backup dirs)
            snap_r1 = snap(target)
            r2 = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertEqual(snap(target), snap_r1, "second consecutive --update must be a strict no-op")

            # --force switches custom core.hooksPath to .githooks
            rf = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--force", "--yes"], Path(tmpdir))
            self.assertEqual(rf.returncode, 0, rf.stdout + rf.stderr)
            self.assertEqual(_run(["git", "config", "--get", "core.hooksPath"], target).stdout.strip(), ".githooks")

    def test_layout_tokens_in_shipped_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tidy = Path(tmpdir) / "tidy-skills"
            res_tidy = _run(["bash", str(BOOTSTRAP_ROOT), str(tidy), "--stack=python", "--yes"], Path(tmpdir))
            self.assertEqual(res_tidy.returncode, 0, res_tidy.stdout + res_tidy.stderr)
            self.assertIn("`.sdlc/bands.yaml`", (tidy / ".agents" / "skills" / "intent-capture" / "SKILL.md").read_text(encoding="utf-8"))
            self.assertIn("`.sdlc/bands.yaml`", (tidy / ".agents" / "skills" / "bug-fix" / "SKILL.md").read_text(encoding="utf-8"))
            self.assertIn(".sdlc/scripts/generate_docs_index.py", (tidy / ".agents" / "skills" / "bug-fix" / "SKILL.md").read_text(encoding="utf-8"))
            self.assertIn("`.sdlc/guard.json`", (tidy / ".agents" / "skills" / "drift-report" / "SKILL.md").read_text(encoding="utf-8"))
            for path in sorted((tidy / ".agents").rglob("*")):
                if path.is_file() and not path.is_symlink():
                    text = path.read_text(encoding="utf-8")
                    for tok in ("@BANDS_CFG_REL@", "@GUARD_CFG_REL@", "@SDLC_SCRIPTS_REL@", "@REVIEW_REL@"):
                        self.assertNotIn(tok, text, f"Unexpanded token {tok} in {path}")

            flat = Path(tmpdir) / "flat-skills"
            flat.mkdir()
            (flat / "sdlc-guard.json").write_text('{"code_prefixes": ["src/"]}\n', encoding="utf-8")
            res_flat = _run(
                ["bash", str(BOOTSTRAP_ROOT), str(flat), "--stack=python", "--update", "--keep-layout", "--yes"],
                Path(tmpdir),
            )
            self.assertEqual(res_flat.returncode, 0, res_flat.stdout + res_flat.stderr)
            intent_flat = (flat / ".agents" / "skills" / "intent-capture" / "SKILL.md").read_text(encoding="utf-8")
            bug_flat = (flat / ".agents" / "skills" / "bug-fix" / "SKILL.md").read_text(encoding="utf-8")
            drift_flat = (flat / ".agents" / "skills" / "drift-report" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("`bands.yaml`", intent_flat)
            self.assertNotIn(".sdlc/bands.yaml", intent_flat)
            self.assertIn("`bands.yaml`", bug_flat)
            self.assertIn("scripts/generate_docs_index.py", bug_flat)
            self.assertIn("`sdlc-guard.json`", drift_flat)
            self.assertNotIn(".sdlc/guard.json", drift_flat)
            for path in sorted((flat / ".agents").rglob("*")):
                if path.is_file() and not path.is_symlink():
                    text = path.read_text(encoding="utf-8")
                    for tok in ("@BANDS_CFG_REL@", "@GUARD_CFG_REL@", "@SDLC_SCRIPTS_REL@", "@REVIEW_REL@"):
                        self.assertNotIn(tok, text, f"Unexpanded token {tok} in {path}")

    def test_secure_api_checklist_and_bug_fix_ship(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "checklist-and-bugfix"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python", "--yes"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            shipped_checklist = target / ".agents" / "skills" / "secure-api-design" / "checklist.md"
            starter_checklist = REPO_ROOT / ".agents" / "skills" / "secure-api-design" / "checklist.md"
            self.assertTrue(shipped_checklist.is_file())
            self.assertEqual(shipped_checklist.read_bytes(), starter_checklist.read_bytes())

            bug_fix_skill = target / ".agents" / "skills" / "bug-fix" / "SKILL.md"
            self.assertTrue(bug_fix_skill.is_file())
            self.assertIn("name: bug-fix\n", bug_fix_skill.read_text(encoding="utf-8"))

            agents_lines = (target / "AGENTS.md").read_text(encoding="utf-8").splitlines()
            stage1_lines = [line for line in agents_lines if line.startswith("| **1. Intent**")]
            self.assertEqual(len(stage1_lines), 1, agents_lines)
            self.assertIn("`bug-fix`", stage1_lines[0])

            surfaces = _run(["python3", ".sdlc/scripts/agent_surfaces.py", "check"], target)
            self.assertEqual(surfaces.returncode, 0, surfaces.stdout + surfaces.stderr)
            self.assertIn("agent-surfaces: consistent", surfaces.stdout)

    def test_bootstrapped_guard_config_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "guard-keys"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python", "--yes"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            guard_cfg = json.loads((target / ".sdlc" / "guard.json").read_text(encoding="utf-8"))
            self.assertIs(guard_cfg.get("block_self_promotion"), False)
            self.assertIs(guard_cfg.get("require_approval_stamp"), False)
            self.assertEqual(guard_cfg.get("approval_stamp_since"), "")
            self.assertIs(guard_cfg.get("enable_stop_gate"), True)

    def test_update_created_guard_config_sets_approval_stamp_since(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "stamp-since-update"
            res = _run(["bash", str(old), str(target), "--name=StampSince", "--stack=python"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            (target / "sdlc-guard.json").unlink()

            today = datetime.date.today()
            today_str = today.isoformat()
            tomorrow_str = (today + datetime.timedelta(days=1)).isoformat()
            spec_path = target / "docs" / "specs" / f"{today_str}-existing-design.md"
            spec_path.parent.mkdir(parents=True, exist_ok=True)
            spec_path.write_text(
                "---\n"
                "slug: existing\n"
                "kind: spec\n"
                "status: approved\n"
                "---\n\n"
                "# Existing Approved Spec\n\n"
                "## 3.1 System Architecture Diagram\n\n"
                "```mermaid\nflowchart LR\n    Client --> Service\n```\n\n"
                "## 3.2 Sequence Diagram\n\n"
                "N/A: single-hop service.\n\n"
                "## 4. Alternatives Considered\n\n"
                "- Rejected polling in favor of direct call.\n",
                encoding="utf-8",
            )

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            guard_cfg = json.loads((target / ".sdlc" / "guard.json").read_text(encoding="utf-8"))
            self.assertIs(guard_cfg.get("block_self_promotion"), False)
            self.assertIs(guard_cfg.get("require_approval_stamp"), False)
            self.assertEqual(guard_cfg.get("approval_stamp_since"), tomorrow_str)

            chk = _run(["python3", ".sdlc/scripts/check_docs_chain.py"], target)
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
            ver = _run(["make", "verify"], target)
            self.assertEqual(ver.returncode, 0, ver.stdout + ver.stderr)

    def test_stack_native_scaffolds_empty_verify_clean_doctor_and_ci(self) -> None:
        stack_expectations = {
            "python": ("setup-uv@v7", "Python", ".pytest_cache"),
            "typescript": ("setup-node@v7", "TypeScript", "*.tsbuildinfo"),
            "go": ("setup-go@v7", "Go", "go clean -cache -testcache"),
            "rust": ("dtolnay/rust-toolchain@stable", "Rust", "cargo clean"),
            "generic": ("setup-python@v7", "Generic", ".cache"),
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            for stack, (ci_action, banner_title, clean_marker) in stack_expectations.items():
                with self.subTest(stack=stack):
                    target = Path(tmpdir) / f"demo-{stack}"
                    res = _run(
                        ["bash", str(BOOTSTRAP_ROOT), str(target), f"--name=Demo{stack.title()}", f"--stack={stack}", "--yes"],
                        Path(tmpdir),
                    )
                    self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

                    visible_root_files = sorted(
                        p.name for p in target.iterdir() if p.is_file() and not p.name.startswith(".")
                    )
                    self.assertEqual(visible_root_files, ["AGENTS.md", "CLAUDE.md", "Makefile", "README.md"])
                    self.assertTrue((target / ".editorconfig").is_file())

                    manifest = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
                    self.assertEqual(manifest.get("stack"), stack)
                    self.assertEqual(manifest["files"][".editorconfig"]["ownership"], "user-owned")

                    makefile_text = (target / "Makefile").read_text(encoding="utf-8")
                    self.assertIn("clean:", makefile_text)
                    self.assertIn("doctor:", makefile_text)
                    self.assertIn(clean_marker, makefile_text)

                    verify_text = (target / ".sdlc" / "scripts" / "verify.sh").read_text(encoding="utf-8")
                    self.assertIn(f"[SDLC Verify - {banner_title}]", verify_text)
                    self.assertIsNone(re.search(r"@[A-Z0-9_]+@", verify_text), f"Unexpanded token in {stack} verify.sh")

                    ci_text = (target / ".github" / "workflows" / "sdlc-ci.yml").read_text(encoding="utf-8")
                    self.assertNotIn("@SDLC_SCRIPTS_REL@", ci_text)
                    self.assertIn(ci_action, ci_text)
                    self.assertEqual(
                        re.findall(r"(?m)^    name: (.+)$", ci_text),
                        ["Docs & SDLC Gates (zero-dependency)", "Verify Review Policies & Harness"],
                    )

                    for cmd in (["make", "verify"], ["make", "doctor"], ["make", "clean"], ["make", "verify"]):
                        r = _run(cmd, target)
                        self.assertEqual(r.returncode, 0, f"{stack} {cmd} failed:\n{r.stdout}\n{r.stderr}")

            # Verify populated Python scaffold runs diff TODO gate cleanly
            py_target = Path(tmpdir) / "demo-python"
            (py_target / "src").mkdir(exist_ok=True)
            (py_target / "src" / "app.py").write_text("# TODO: unfinished\n", encoding="utf-8")
            fail_todo = _run(["make", "verify"], py_target)
            self.assertNotEqual(fail_todo.returncode, 0, fail_todo.stdout + fail_todo.stderr)
            self.assertIn("TODO", fail_todo.stdout + fail_todo.stderr)

            (py_target / "src" / "app.py").write_text("# TODO: tracked (sdlc:allow-todo)\n", encoding="utf-8")
            pass_todo = _run(["make", "verify"], py_target)
            self.assertEqual(pass_todo.returncode, 0, pass_todo.stdout + pass_todo.stderr)

            # Verify populated Go module runs real go test when go is available
            if shutil.which("go"):
                go_target = Path(tmpdir) / "demo-go"
                (go_target / "go.mod").write_text("module example.com/demogo\n\ngo 1.21\n", encoding="utf-8")
                (go_target / "main.go").write_text("package main\n\nfunc Add(a, b int) int { return a + b }\n", encoding="utf-8")
                (go_target / "main_test.go").write_text(
                    'package main\n\nimport "testing"\n\nfunc TestAdd(t *testing.T) {\n\tif Add(1, 2) != 3 {\n\t\tt.Fatal("bad")\n\t}\n}\n',
                    encoding="utf-8",
                )
                go_ver = _run(["make", "verify"], go_target)
                self.assertEqual(go_ver.returncode, 0, go_ver.stdout + go_ver.stderr)

    def test_editorconfig_user_owned_preserved_on_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "editorconfig-update"
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--stack=python", "--yes"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            ec = target / ".editorconfig"
            custom = ec.read_text(encoding="utf-8") + "\n[*.sql]\nindent_size = 2\n"
            ec.write_text(custom, encoding="utf-8")

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            self.assertIn("[SKIP (user-owned)] .editorconfig (user-owned)", upd.stdout)
            self.assertEqual(ec.read_text(encoding="utf-8"), custom)

    def test_update_from_legacy_release_migrates_stack_templates(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old = self._old_release("10e955f", Path(tmpdir) / "old.sh")
            target = Path(tmpdir) / "legacy-go-upgrade"
            res = _run(["bash", str(old), str(target), "--name=LegacyGo", "--stack=go"], Path(tmpdir))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            (target / "go.mod").write_text("module example.com/legacygo\n\ngo 1.21\n", encoding="utf-8")

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            manifest = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest.get("stack"), "go")
            self.assertIn("go clean -cache -testcache", (target / "Makefile").read_text(encoding="utf-8"))
            self.assertIn("[SDLC Verify - Go]", (target / ".sdlc" / "scripts" / "verify.sh").read_text(encoding="utf-8"))
            self.assertIn("setup-go@v7", (target / ".github" / "workflows" / "sdlc-ci.yml").read_text(encoding="utf-8"))

    def _git_commit_fixture(self, repo: Path, message: str, *, allow_hook: bool = False) -> str:
        cmd = ["git", "-C", str(repo)]
        if not allow_hook:
            cmd.extend(["-c", "core.hooksPath=/dev/null"])
        cmd.extend(["commit", "-m", message])
        res = _run(cmd, repo)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        sha = _run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"], repo)
        self.assertEqual(sha.returncode, 0, sha.stdout + sha.stderr)
        return sha.stdout.strip()

    def _git_init_and_commit(self, repo: Path, message: str = "initial commit") -> str:
        _run(["git", "init", "-b", "main", str(repo)], repo)
        _run(["git", "-C", str(repo), "config", "user.name", "Test User"], repo)
        _run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], repo)
        _run(["git", "-C", str(repo), "add", "--", "."], repo)
        return self._git_commit_fixture(repo, message)

    def test_adopt_codahive_shaped_polyglot_foreign_sdlc_audit_and_apply(self) -> None:
        gemini_doc = "GEM" + "INI.md"
        home_sample = "/" + "Users" + "/olddev/workspace"
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "codahive-app"
            target.mkdir()
            (target / "pyproject.toml").write_text(
                '[project]\nname = "codahive"\nversion = "0.1.0"\nrequires-python = ">=3.11"\n'
                'dependencies = [\n  "fastapi>=0.115",\n  "pydantic>=2.0",\n]\n\n'
                '[tool.uv.workspace]\nmembers = [\n  "services/api",\n  "apps/worker",\n]\n',
                encoding="utf-8",
            )
            (target / "package.json").write_text(
                json.dumps(
                    {
                        "name": "codahive-web",
                        "private": True,
                        "workspaces": ["frontend/*"],
                        "scripts": {"typecheck": "tsc --noEmit"},
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            for rel, body in {
                "services/api/main.py": "def health() -> str:\n    return 'ok'\n",
                "services/api/auth.py": "def token() -> str:\n    return 'tok'\n",
                "apps/worker/job.py": "def run() -> None:\n    pass\n",
                "frontend/web/src/app.tsx": "export const App = () => 'ok';\n",
                ".gitignore": ".agents/\n.claude/*\n!.claude/skills/\n!.claude/agents/\n__pycache__/\n",
                ".github/workflows/ci.yml": "name: Existing CI\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ok\n",
                "Makefile": "check:\n\techo existing custom make\n",
                ".claude/hooks/guard.py": (
                    "#!/usr/bin/env python3\n"
                    "import os, pathlib, sys\n"
                    "if os.environ.get('GUARD_MARKER'):\n"
                    "    pathlib.Path(os.environ['GUARD_MARKER']).write_text('ok', encoding='utf-8')\n"
                    "sys.exit(0)\n"
                ),
                ".claude/skills/custom-skill/SKILL.md": "---\nname: custom-skill\ndescription: Custom repo skill.\n---\nBody\n",
                ".claude/agents/verifier.md": "# Team Custom Verifier\n",
                ".claude/agents/domain-auditor.md": (
                    "---\nname: domain-auditor\ndescription: Domain telemetry auditor.\ntools: [Read]\nreadonly: true\n---\n"
                    "Domain telemetry audit body.\n"
                ),
                "scripts/check_docs_chain.py": "# custom docs chain checker\nprint('custom docs chain')\n",
                "scripts/check_agents_md.py": "# custom agents checker\nprint('custom agents')\n",
                "scripts/generate_docs_index.py": (
                    "# custom index generator\n"
                    'UNSPECED = [\n    {"name": "Legacy Auth", "path": "services/api/auth.py"},\n]\n'
                ),
                "docs/intent/2025-11-01-legacy-intent.md": (
                    "---\n"
                    "id: INT-2025-11-01-legacy\n"
                    "slug: 2025-11-01-legacy\n"
                    "kind: intent\n"
                    "title: Legacy intent\n"
                    "status: accepted\n"
                    "---\n\n# Legacy Intent\n"
                ),
                "docs/plans/2025-11-01-legacy-plan.md": (
                    "---\n"
                    "id: PLAN-2025-11-01-legacy\n"
                    "slug: 2025-11-01-legacy\n"
                    "kind: plan\n"
                    "title: Legacy shipped plan\n"
                    "parent: none\n"
                    "intent: 2025-11-01-legacy\n"
                    "status: shipped\n"
                    "shipped: deadbeef\n"
                    "approved_by: Alice\n"
                    "approved_on: 2025-11-01\n"
                    "---\n\n# Legacy Plan\n\n## Build\n- [x] Done\n"
                ),
                "docs/notes/legacy-note.md": f"# Notes\nRun from `{home_sample}` historically.\n",
                "docs/FEATURE-MAP.md": (
                    "# Feature Map\n\n"
                    "Verified against `abc1234` (2025-11-01).\n\n"
                    "- Gate script reference: `scripts/check_docs_chain.py`\n"
                ),
            }.items():
                p = target / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body, encoding="utf-8")
            (target / ".claude" / "hooks" / "guard.py").chmod(0o755)
            # 4,482-word lowercase agents.md + symlinks
            (target / "agents.md").write_text("# Agents " + " ".join(["rule"] * 4480) + "\n", encoding="utf-8")
            (target / "CLAUDE.md").symlink_to("agents.md")
            (target / gemini_doc).symlink_to("agents.md")

            root_sha = self._git_init_and_commit(target, "brownfield root import")
            custom_script_sha = _sha(target / "scripts" / "check_docs_chain.py")
            custom_ci_sha = _sha(target / ".github" / "workflows" / "ci.yml")
            custom_make_sha = _sha(target / "Makefile")

            # Verify check_agents_md.py exact-case diagnostic directly
            case_res = _run([os.fspath(Path(os.sys.executable)), str(REPO_ROOT / "scripts" / "check_agents_md.py"), "--repo", str(target)], REPO_ROOT)
            self.assertEqual(case_res.returncode, 1, case_res.stdout + case_res.stderr)
            self.assertIn("AGENTS.md missing with exact case (found 'agents.md')", case_res.stdout + case_res.stderr)

            # --update and --update --force must exit 2 cleanly on foreign-sdlc
            for upd_args in (["--update", "--yes"], ["--update", "--force", "--yes"]):
                upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), *upd_args], Path(tmpdir))
                self.assertEqual(upd.returncode, 2, upd.stdout + upd.stderr)
                self.assertIn("foreign-sdlc", upd.stdout + upd.stderr)
                self.assertIn("--adopt --audit", upd.stdout + upd.stderr)
                self.assertFalse((target / ".sdlc").exists())

            # --adopt --audit --json outputs 19-key sdlc-adopt-audit/v1 cleanly without modifying files
            audit = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--adopt", "--audit", "--json"], Path(tmpdir))
            self.assertEqual(audit.returncode, 0, audit.stdout + audit.stderr)
            self.assertFalse((target / ".sdlc").exists())
            report = json.loads(audit.stdout)
            self.assertEqual(report["schema_version"], "sdlc-adopt-audit/v1")
            self.assertEqual(len(report), 19)
            self.assertEqual(report["classification"], "foreign-sdlc")
            self.assertEqual(report["detected_stacks"], ["python", "typescript"])
            self.assertEqual(report["recommended_stack"], "polyglot")
            self.assertEqual(report["recommended_components"], ["baseline", "surfaces"])
            self.assertFalse(report["recommended_with_ci"])
            self.assertTrue(report["gitignored_agents"])
            self.assertIn("agents.md", report["case_mismatches"])
            self.assertEqual(report["symlinked_directives"].get("CLAUDE.md"), "agents.md")
            self.assertEqual(report["symlinked_directives"].get(gemini_doc), "agents.md")
            stats = report["historical_stats"]
            self.assertEqual(stats["inherited_root_stamps"], 1)
            self.assertGreaterEqual(stats["unbaselined_docs_chain_errors"], 1)
            self.assertEqual(stats["post_baseline_docs_chain_errors"], 0)
            self.assertGreaterEqual(stats["agents_md_words"], 4482)
            self.assertGreaterEqual(stats["home_path_hits_in_docs"], 1)
            auto_guard = report["auto_baseline_guard"]
            self.assertTrue(auto_guard["allow_inherited_root_stamps"])
            self.assertEqual(auto_guard["agents_md_word_ceiling"], 5000)
            self.assertEqual(auto_guard["docs_index_unspeced"], [{"name": "Legacy Auth", "path": "services/api/auth.py"}])
            for prefix in ("agents.md", "services/", "services/api/", "apps/worker/", "frontend/"):
                self.assertIn(prefix, auto_guard["code_prefixes"])
            self.assertTrue(report["conflicts"])
            for conflict in report["conflicts"]:
                self.assertEqual(
                    set(conflict.keys()),
                    {"code", "severity", "path", "message", "resolution"},
                    conflict,
                )
                self.assertIn(conflict["severity"], ("blocker", "warning", "info"))
            conflict_pairs = {(c["code"], c["path"]) for c in report["conflicts"]}
            self.assertIn(("roadmap-incompatible-docs-chain", "docs/plans/00-ROADMAP.md"), conflict_pairs)
            self.assertIn(("dormant-guard-config-deferred", ".sdlc/guard.json"), conflict_pairs)
            self.assertIn(("catalog-agent-replace", ".claude/agents/verifier.md"), conflict_pairs)
            self.assertIn(("custom-agent", ".claude/agents/domain-auditor.md"), conflict_pairs)
            self.assertNotIn(("custom-agent", ".claude/agents/verifier.md"), conflict_pairs)

            # --adopt --dry-run writes nothing
            dry = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--adopt", "--dry-run", "--yes"], Path(tmpdir))
            self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
            self.assertFalse((target / ".sdlc").exists())

            # --adopt --yes installs only baseline + surfaces, preserves custom files/case/symlinks
            adopt = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--adopt", "--yes"], Path(tmpdir))
            self.assertEqual(adopt.returncode, 0, adopt.stdout + adopt.stderr)
            manifest = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["stack"], "polyglot")
            self.assertEqual(manifest["detected_stacks"], ["python", "typescript"])
            self.assertEqual(manifest["components"], ["baseline", "surfaces"])
            self.assertFalse(manifest["with_ci"])

            root_entries = os.listdir(target)
            self.assertIn("agents.md", root_entries)
            self.assertNotIn("AGENTS.md", root_entries)
            self.assertTrue((target / "CLAUDE.md").is_symlink())
            self.assertEqual(os.readlink(target / "CLAUDE.md"), "agents.md")
            self.assertTrue((target / gemini_doc).is_symlink())
            self.assertEqual(os.readlink(target / gemini_doc), "agents.md")
            self.assertEqual(_sha(target / "scripts" / "check_docs_chain.py"), custom_script_sha)
            self.assertEqual(_sha(target / ".github" / "workflows" / "ci.yml"), custom_ci_sha)
            self.assertEqual(_sha(target / "Makefile"), custom_make_sha)
            self.assertFalse((target / ".github" / "workflows" / "sdlc-ci.yml").exists())
            self.assertFalse((target / "docs" / "INDEX.md").exists())
            hooks_path = subprocess.run(["git", "-C", str(target), "config", "--get", "core.hooksPath"], capture_output=True, text=True, check=False)
            self.assertNotEqual(hooks_path.returncode, 0)

            # .gitignore rewritten: .agents/hooks.json un-ignored and trailing-slash .claude/* negations normalized
            gi_text = (target / ".gitignore").read_text(encoding="utf-8")
            self.assertIn("!.agents/hooks.json", gi_text)
            self.assertIn(".claude/*", gi_text)
            self.assertIn("!.claude/skills\n", gi_text)
            self.assertNotIn("!.claude/skills/\n", gi_text)
            self.assertIn("!.claude/agents\n", gi_text)
            self.assertNotIn("!.claude/agents/\n", gi_text)
            self.assertIn(".sdlc/.backup/", gi_text)
            chk_ign = subprocess.run(["git", "-C", str(target), "check-ignore", "-q", ".agents/hooks.json"], check=False)
            self.assertNotEqual(chk_ign.returncode, 0)

            # .agents/hooks.json wired to cwd-safe PreToolUse-only .claude/hooks/guard.py + upstream snapshot saved
            hooks_text = (target / ".agents" / "hooks.json").read_text(encoding="utf-8")
            self.assertIn("../.claude/hooks/guard.py", hooks_text)
            hooks_obj = json.loads(hooks_text)
            self.assertIn("PreToolUse", hooks_obj["sdlc-safety-guard"])
            self.assertNotIn("Stop", hooks_obj["sdlc-safety-guard"])
            hook_cmd = hooks_obj["sdlc-safety-guard"]["PreToolUse"][0]["hooks"][0]["command"]
            for idx, run_cwd in enumerate((target, target / ".agents")):
                marker = Path(tmpdir) / f"guard-marker-{idx}.txt"
                chk_hook = _run(["sh", "-c", hook_cmd], run_cwd, env_extra={"GUARD_MARKER": str(marker)})
                self.assertEqual(chk_hook.returncode, 0, chk_hook.stderr)
                self.assertTrue(marker.is_file(), f"guard.py did not run from {run_cwd}")
            self.assertTrue(list((target / ".sdlc" / ".backup").glob("*/upstream/.agents/hooks.json")))

            # Catalog verifier.md replaced after backup; bespoke domain-auditor.md & custom-skill moved intact; symlinks recorded
            self.assertTrue((target / ".claude" / "skills").is_symlink())
            self.assertEqual(os.readlink(target / ".claude" / "skills"), "../.agents/skills")
            self.assertTrue((target / ".claude" / "agents").is_symlink())
            self.assertEqual(os.readlink(target / ".claude" / "agents"), "../.agents/agents")
            self.assertEqual(
                manifest["files"].get(".claude/skills"),
                {"ownership": "managed", "symlink_target": "../.agents/skills"},
            )
            self.assertEqual(
                manifest["files"].get(".claude/agents"),
                {"ownership": "managed", "symlink_target": "../.agents/agents"},
            )
            self.assertTrue(list((target / ".sdlc" / ".backup").glob("*/.claude/agents/verifier.md")))
            self.assertNotIn(
                "# Team Custom Verifier",
                (target / ".agents" / "agents" / "verifier.md").read_text(encoding="utf-8"),
            )
            self.assertIn(
                "Domain telemetry audit body.",
                (target / ".agents" / "agents" / "domain-auditor.md").read_text(encoding="utf-8"),
            )
            self.assertTrue((target / ".agents" / "skills" / "custom-skill" / "SKILL.md").is_file())

            # Un-exempted 00-ROADMAP.md skipped & dormant .sdlc/guard.json deferred; emitted surfaces carry zero _CITATION hits
            self.assertFalse((target / "docs" / "plans" / "00-ROADMAP.md").exists())
            self.assertNotIn("docs/plans/00-ROADMAP.md", manifest["files"])
            self.assertTrue(list((target / ".sdlc" / ".backup").glob("*/upstream/docs/plans/00-ROADMAP.md")))
            self.assertFalse((target / ".sdlc" / "guard.json").exists())
            self.assertNotIn(".sdlc/guard.json", manifest["files"])
            self.assertTrue(list((target / ".sdlc" / ".backup").glob("*/upstream/.sdlc/guard.json")))
            citation_re = re.compile(r"docs/(?:specs|plans|intent)/[0-9][0-9A-Za-z._-]*\.md")
            for emitted_rel in ("README.md", ".agents/agents/product-owner.md"):
                emitted_txt = (target / emitted_rel).read_text(encoding="utf-8")
                self.assertEqual(citation_re.findall(emitted_txt), [], emitted_rel)

            # Repeat --adopt --yes keeps symlinks in manifest["files"], keeps hooks uncorrupted, and keeps skipped files absent
            repeat_adopt = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--adopt", "--yes"], Path(tmpdir))
            self.assertEqual(repeat_adopt.returncode, 0, repeat_adopt.stdout + repeat_adopt.stderr)
            self.assertEqual((target / ".agents" / "hooks.json").read_text(encoding="utf-8"), hooks_text)
            repeat_man = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(
                repeat_man["files"].get(".claude/skills"),
                {"ownership": "managed", "symlink_target": "../.agents/skills"},
            )
            self.assertEqual(
                repeat_man["files"].get(".claude/agents"),
                {"ownership": "managed", "symlink_target": "../.agents/agents"},
            )

            # Subsequent --update --yes skips absent gates/ci cleanly and keeps moved_sdlc_scripts empty (does not rewrite docs/FEATURE-MAP.md)
            _run(["git", "-C", str(target), "add", "--", "."], Path(tmpdir))
            self._git_commit_fixture(target, "commit adopted surfaces")
            upd_after = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd_after.returncode, 0, upd_after.stdout + upd_after.stderr)
            self.assertFalse((target / ".github" / "workflows" / "sdlc-ci.yml").exists())
            self.assertFalse((target / "docs" / "INDEX.md").exists())
            self.assertFalse((target / "docs" / "plans" / "00-ROADMAP.md").exists())
            self.assertFalse((target / ".sdlc" / "guard.json").exists())
            self.assertEqual((target / ".agents" / "hooks.json").read_text(encoding="utf-8"), hooks_text)
            self.assertEqual(_sha(target / "Makefile"), custom_make_sha)
            self.assertIn("`scripts/check_docs_chain.py`", (target / "docs" / "FEATURE-MAP.md").read_text(encoding="utf-8"))
            self.assertNotIn("`.sdlc/scripts/check_docs_chain.py`", (target / "docs" / "FEATURE-MAP.md").read_text(encoding="utf-8"))
            _ = root_sha

    def test_adopt_polyglot_brownfield_and_doctor_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "poly-service"
            target.mkdir()
            (target / "pyproject.toml").write_text(
                '[project]\nname = "poly-service"\nversion = "0.1.0"\nrequires-python = ">=3.11"\ndependencies = [\n  "httpx>=0.27",\n]\n',
                encoding="utf-8",
            )
            (target / "package.json").write_text(
                '{\n  "name": "poly-ui",\n  "private": true,\n  "scripts": {\n    "typecheck": "tsc --noEmit"\n  }\n}\n',
                encoding="utf-8",
            )
            (target / "src").mkdir()
            (target / "src" / "main.py").write_text("print('hi')\n", encoding="utf-8")
            self._git_init_and_commit(target)

            adopt = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--adopt", "--yes", "--activate-hooks"], Path(tmpdir))
            self.assertEqual(adopt.returncode, 0, adopt.stdout + adopt.stderr)
            manifest = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["stack"], "polyglot")
            self.assertEqual(manifest["detected_stacks"], ["python", "typescript"])
            self.assertEqual(manifest["components"], ["baseline", "surfaces", "gates", "ci"])
            self.assertIn("[SDLC Verify - Polyglot]", (target / ".sdlc" / "scripts" / "verify.sh").read_text(encoding="utf-8"))
            self.assertIn("pytest", (target / "Makefile").read_text(encoding="utf-8"))
            self.assertIn("tsc", (target / "Makefile").read_text(encoding="utf-8"))
            self.assertTrue((target / ".github" / "workflows" / "sdlc-ci.yml").is_file())

            fake_bin = Path(tmpdir) / "fake_bin"
            fake_bin.mkdir()
            for tool in ("uv", "pytest", "ruff", "mypy", "node", "npm", "tsc"):
                tool_path = fake_bin / tool
                tool_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                tool_path.chmod(0o755)

            doc = _run(
                [os.fspath(Path(os.sys.executable)), str(target / ".sdlc" / "scripts" / "sdlc_doctor.py"), "--json"],
                target,
                env_extra={"PATH": f"{fake_bin}:{os.environ.get('PATH', '')}"},
            )
            self.assertEqual(doc.returncode, 0, doc.stdout + doc.stderr)
            report = json.loads(doc.stdout)
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["stack"], "polyglot")
            self.assertEqual(report["layout"], "tidy")
            toolchain = next(c for c in report["checks"] if c["id"] == "toolchain")
            self.assertEqual(toolchain["status"], "pass", toolchain)

    def test_update_external_gitignore_aborts_moves_with_manual_migration(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "ext-ignore"
            init = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--name=ExtIgnore", "--stack=python", "--yes"], Path(tmpdir))
            self.assertEqual(init.returncode, 0, init.stdout + init.stderr)
            _make_legacy_agent_layout(target, customize=True)
            (target / ".claude" / "agents" / "verifier.md").write_text("# Custom External Verifier\n", encoding="utf-8")
            (target / ".gitignore").write_text(".agents/\n.claude/*\n!.claude/skills/\n!.claude/agents/\n", encoding="utf-8")
            ext_ignore = Path(tmpdir) / "global-gitignore"
            ext_ignore.write_text(".agents/\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(target), "config", "core.excludesFile", str(ext_ignore)], check=True, capture_output=True)
            _run(["git", "-C", str(target), "add", "-f", "--", "."], target)
            self._git_commit_fixture(target, "legacy layout with external gitignore")

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            out = upd.stdout + upd.stderr
            self.assertIn("[MANUAL MIGRATION]", out)
            self.assertTrue((target / ".gemini" / "skills" / "team-style" / "SKILL.md").is_file())
            self.assertTrue((target / ".claude" / "agents" / "verifier.md").is_file())
            self.assertTrue((target / ".agents" / "skills").is_symlink())
            self.assertFalse((target / ".agents" / "agents" / "verifier.md").exists())
            gi_text = (target / ".gitignore").read_text(encoding="utf-8")
            self.assertIn("!.agents/skills/", gi_text)
            self.assertIn("!.claude/skills\n", gi_text)
            self.assertNotIn("!.claude/skills/\n", gi_text)

    def test_update_preserves_customized_legacy_verifier_with_upstream_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "custom-verifier"
            init = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--name=CustomVerifier", "--stack=python", "--yes"], Path(tmpdir))
            self.assertEqual(init.returncode, 0, init.stdout + init.stderr)
            _make_legacy_agent_layout(target, customize=True)
            custom_verifier_text = "---\nname: verifier\n---\n# Team Custom Verifier\nStrict SQL invariance.\n"
            (target / ".claude" / "agents" / "verifier.md").write_text(custom_verifier_text, encoding="utf-8")
            _run(["git", "-C", str(target), "add", "--", "."], target)
            self._git_commit_fixture(target, "customized legacy verifier")

            upd = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--update", "--yes"], Path(tmpdir))
            self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
            migrated = target / ".agents" / "agents" / "verifier.md"
            self.assertTrue(migrated.is_file())
            self.assertEqual(migrated.read_text(encoding="utf-8"), custom_verifier_text)
            upstream_snaps = list((target / ".sdlc" / ".backup").glob("*/upstream/.agents/agents/verifier.md"))
            self.assertEqual(len(upstream_snaps), 1, upd.stdout + upd.stderr)
            self.assertNotEqual(upstream_snaps[0].read_text(encoding="utf-8"), custom_verifier_text)
            self.assertIn("[ADVISORY]", upd.stdout + upd.stderr)
            self.assertIn(".agents/agents/verifier.md", upd.stdout + upd.stderr)

    def test_ratcheted_docs_chain_root_stamps_feature_map_rule_and_docs_index_unspeced(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "ratchet-repo"
            init = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--name=Ratchet", "--stack=python", "--yes"], Path(tmpdir))
            self.assertEqual(init.returncode, 0, init.stdout + init.stderr)
            # Clear bootstrap git history to construct a single imported root commit
            shutil.rmtree(target / ".git")
            (target / "src").mkdir(exist_ok=True)
            (target / "src" / "billing.py").write_text("def bill() -> int:\n    return 1\n", encoding="utf-8")
            (target / "docs" / "intent" / "2025-10-01-legacy-intent.md").write_text(
                "---\nid: INT-2025-10-01-legacy\nslug: 2025-10-01-legacy\nkind: intent\ntitle: Legacy\nstatus: accepted\n---\n\n# Legacy\n",
                encoding="utf-8",
            )
            legacy_plan = target / "docs" / "plans" / "2025-10-01-legacy-plan.md"
            legacy_plan.write_text(
                "---\n"
                "id: PLAN-2025-10-01-legacy\n"
                "slug: 2025-10-01-legacy\n"
                "kind: plan\n"
                "title: Legacy plan\n"
                "parent: none\n"
                "intent: 2025-10-01-legacy\n"
                "status: shipped\n"
                "shipped: 1234567\n"
                "approved_by: Alice\n"
                "approved_on: 2025-10-01\n"
                "---\n\n# Legacy Plan\n\n## Build\n- [x] Done\n",
                encoding="utf-8",
            )
            guard_path = target / ".sdlc" / "guard.json"
            guard_cfg = json.loads(guard_path.read_text(encoding="utf-8"))
            tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
            guard_cfg["allow_inherited_root_stamps"] = True
            guard_cfg["feature_map_rule_from"] = tomorrow
            guard_cfg["docs_index_unspeced"] = [{"name": "Legacy Billing", "path": "src/billing.py"}]
            guard_path.write_text(json.dumps(guard_cfg, indent=2) + "\n", encoding="utf-8")

            idx_cmd = [os.fspath(Path(os.sys.executable)), str(target / ".sdlc" / "scripts" / "generate_docs_index.py"), "--repo", str(target)]
            self.assertEqual(_run(idx_cmd, target).returncode, 0)
            index_text = (target / "docs" / "INDEX.md").read_text(encoding="utf-8")
            self.assertIn("## Shipped without any artifact", index_text)
            self.assertIn("| Legacy Billing | `src/billing.py` |", index_text)

            self._git_init_and_commit(target, "imported root commit")
            chain_cmd = [os.fspath(Path(os.sys.executable)), str(target / ".sdlc" / "scripts" / "check_docs_chain.py"), "--repo", str(target)]
            chain_ok = _run(chain_cmd, target)
            self.assertEqual(chain_ok.returncode, 0, chain_ok.stdout + chain_ok.stderr)
            self.assertIn("exempted 1 inherited root-commit shipped stamp", chain_ok.stdout + chain_ok.stderr)

            # Touching the inherited plan in a 2nd commit invalidates its root-commit exemption
            legacy_plan.write_text(legacy_plan.read_text(encoding="utf-8") + "\n<!-- touched -->\n", encoding="utf-8")
            _run(["git", "-C", str(target), "add", "--", str(legacy_plan.relative_to(target))], target)
            self._git_commit_fixture(target, "touch inherited plan")
            chain_fail_stamp = _run(chain_cmd, target)
            self.assertEqual(chain_fail_stamp.returncode, 1, chain_fail_stamp.stdout + chain_fail_stamp.stderr)
            self.assertIn("is not a commit in this repository", chain_fail_stamp.stdout + chain_fail_stamp.stderr)

            # Fix the legacy stamp with real HEAD sha; verify pre-cutoff vs post-cutoff feature_map_rule_from
            real_sha = subprocess.run(
                ["git", "-C", str(target), "rev-parse", "--short", "HEAD"], check=True, capture_output=True, text=True
            ).stdout.strip()
            legacy_plan.write_text(legacy_plan.read_text(encoding="utf-8").replace("shipped: 1234567", f"shipped: {real_sha}"), encoding="utf-8")
            (target / "docs" / "intent" / "2099-01-01-future-intent.md").write_text(
                "---\nid: INT-2099-01-01-future\nslug: 2099-01-01-future\nkind: intent\ntitle: Future\nstatus: accepted\n---\n\n# Future\n",
                encoding="utf-8",
            )
            future_plan = target / "docs" / "plans" / "2099-01-01-future-plan.md"
            future_plan.write_text(
                f"---\nid: PLAN-2099-01-01-future\nslug: 2099-01-01-future\nkind: plan\ntitle: Future\nparent: none\nintent: 2099-01-01-future\nstatus: shipped\nshipped: {real_sha}\napproved_by: Alice\napproved_on: 2099-01-01\n---\n\n# Future\n\n## Build\n- [x] Done\n",
                encoding="utf-8",
            )
            _run(["git", "-C", str(target), "add", "--", "."], target)
            self._git_commit_fixture(target, "post-cutoff plan missing feature map")
            chain_fail_fm = _run(chain_cmd, target)
            self.assertEqual(chain_fail_fm.returncode, 1, chain_fail_fm.stdout + chain_fail_fm.stderr)
            self.assertIn("shipped without accounting for `docs/FEATURE-MAP.md`", chain_fail_fm.stdout + chain_fail_fm.stderr)

    def test_curl_pipe_bash_stdin_streaming(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            boot_tmp = Path(tmpdir) / "boot_tmp"
            boot_tmp.mkdir()
            target = Path(tmpdir) / "pipe-demo"
            res = _run(
                ["bash", "-s", "--", str(target), "--name=PipeDemo", "--stack=python", "--yes"],
                Path(tmpdir),
                stdin_text=BOOTSTRAP_ROOT.read_text(encoding="utf-8"),
                env_extra={"TMPDIR": str(boot_tmp)},
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            manifest = json.loads((target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["project_name"], "PipeDemo")
            self.assertEqual(manifest["stack"], "python")
            self.assertEqual(list(boot_tmp.iterdir()), [])
            verify = _run(["make", "verify"], target)
            self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

    def test_sdlc_ci_pr_diff_nul_safe_docs_home_path_gate(self) -> None:
        old_home = "/" + "Users" + "/olddev/repo"
        new_home = "/" + "Users" + "/newdev/secret"
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "ci-diff-repo"
            init = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--name=CIDiff", "--stack=python", "--yes"], Path(tmpdir))
            self.assertEqual(init.returncode, 0, init.stdout + init.stderr)

            ci_lines = (target / ".github" / "workflows" / "sdlc-ci.yml").read_text(encoding="utf-8").splitlines()
            start_idx = next(i for i, ln in enumerate(ci_lines) if "run: |" in ln and i > 20) + 1
            block: list[str] = []
            for ln in ci_lines[start_idx:]:
                if ln.startswith("  verify:"):
                    break
                block.append(ln[10:] if ln.startswith("          ") else ln.lstrip())
            raw_script = "\n".join(block) + "\n"
            self.assertIn("mapfile -d '' docs_files", raw_script)
            self.assertIn("git diff -z --name-only --diff-filter=ACMRT", raw_script)

            # Fallback shim only when running on macOS stock Bash 3.2 (which lacks mapfile builtin)
            prelude = (
                "if ! command -v mapfile >/dev/null 2>&1; then\n"
                "  mapfile() {\n"
                "    docs_files=()\n"
                "    while IFS= read -r -d '' _f; do\n"
                '      docs_files+=("$_f")\n'
                "    done\n"
                "  }\n"
                "fi\n"
            )
            test_script = prelude + raw_script

            # Seed older historical doc with space in filename and historical home path on origin/main
            hist_doc = target / "docs" / "plans" / "2025-01-01 old plan.md"
            hist_doc.write_text(
                f"---\nid: PLAN-2025-01-01-old\nslug: 2025-01-01-old\nkind: plan\ntitle: Old\nparent: none\nintent: none\nstatus: shipped\nshipped: deadbeef\n---\n\nRun from {old_home}.\n",
                encoding="utf-8",
            )
            _run(["git", "-C", str(target), "add", "--", "."], target)
            self._git_commit_fixture(target, "historical doc on main")
            self.assertEqual(_run(["git", "-C", str(target), "branch", "-M", "main"], target).returncode, 0)

            origin_bare = Path(tmpdir) / "origin.git"
            self.assertEqual(_run(["git", "init", "--bare", str(origin_bare)], target).returncode, 0)
            self.assertEqual(_run(["git", "-C", str(target), "remote", "add", "origin", str(origin_bare)], target).returncode, 0)
            push_res = _run(["git", "-C", str(target), "-c", "core.hooksPath=/dev/null", "push", "-u", "origin", "main"], target)
            self.assertEqual(push_res.returncode, 0, push_res.stdout + push_res.stderr)
            fetch_res = _run(["git", "-C", str(target), "fetch", "origin"], target)
            self.assertEqual(fetch_res.returncode, 0, fetch_res.stdout + fetch_res.stderr)

            # Case A: PR modifying only code passes despite historical home path in old doc
            self.assertEqual(_run(["git", "-C", str(target), "checkout", "-b", "feat/code-change"], target).returncode, 0)
            (target / "src").mkdir(exist_ok=True)
            (target / "src" / "app.py").write_text("VALUE = 42\n", encoding="utf-8")
            _run(["git", "-C", str(target), "add", "--", "src/app.py"], target)
            head_sha = self._git_commit_fixture(target, "code change only")
            ci_env = {
                "GITHUB_EVENT_NAME": "pull_request",
                "GITHUB_BASE_REF": "main",
                "GITHUB_SHA": head_sha,
            }
            pass_run = _run(["bash", "-c", test_script], target, env_extra=ci_env)
            self.assertEqual(pass_run.returncode, 0, pass_run.stdout + pass_run.stderr)

            # Case B: PR introducing a home path in a changed docs file (with spaces in name) fails
            bad_doc = target / "docs" / "specs" / "new spec with spaces.md"
            bad_doc.write_text(f"# New Spec\nLeaked path: {new_home}\n", encoding="utf-8")
            _run(["git", "-C", str(target), "add", "--", str(bad_doc.relative_to(target))], target)
            ci_env["GITHUB_SHA"] = self._git_commit_fixture(target, "add doc with home path")
            fail_run = _run(["bash", "-c", test_script], target, env_extra=ci_env)
            self.assertEqual(fail_run.returncode, 1, fail_run.stdout + fail_run.stderr)
            self.assertIn("docs/specs/new spec with spaces.md", fail_run.stdout + fail_run.stderr)

    def test_adopt_cwd_eval_integrity_and_external_ignore_without_gitignore_e2e(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            target = root / "cwd-eval-app"
            target.mkdir()
            (target / "pyproject.toml").write_text('[project]\nname = "cwdeval"\n', encoding="utf-8")
            (target / "evals").mkdir()
            (target / "evals" / "eval-config.json").write_text(
                json.dumps(
                    {
                        "cases": [
                            {
                                "id": "custom-readme",
                                "type": "static",
                                "target": "README.md",
                                "must_contain": ["cwdeval"],
                            }
                        ]
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            self._git_init_and_commit(target, "init brownfield")

            # Omitted <target-directory> defaults to '.' for both --adopt --audit --json and --adopt --yes
            audit = _run(["bash", str(BOOTSTRAP_ROOT), "--adopt", "--audit", "--json"], target)
            self.assertEqual(audit.returncode, 0, audit.stdout + audit.stderr)
            report = json.loads(audit.stdout)
            self.assertEqual(report["target"], str(target.resolve()))
            self.assertFalse((target / ".sdlc").exists())

            adopt_res = _run(["bash", str(BOOTSTRAP_ROOT), "--adopt", "--yes", "--with-eval-integrity"], target)
            self.assertEqual(adopt_res.returncode, 0, adopt_res.stdout + adopt_res.stderr)
            eval_chk = _run(
                [os.fspath(Path(os.sys.executable)), str(target / ".sdlc" / "scripts" / "audit_eval_integrity.py"), "--repo", str(target)],
                target,
            )
            self.assertEqual(eval_chk.returncode, 0, eval_chk.stdout + eval_chk.stderr)

            # External global ignore without repo .gitignore aborts .agents/ writes & .claude symlinks cleanly
            ext_target = root / "ext-no-gi"
            ext_target.mkdir()
            (ext_target / "pyproject.toml").write_text('[project]\nname = "extnogi"\n', encoding="utf-8")
            ext_ignore = root / "global-ignore"
            ext_ignore.write_text(".agents/\n", encoding="utf-8")
            self._git_init_and_commit(ext_target, "init without gitignore")
            _run(["git", "-C", str(ext_target), "config", "core.excludesFile", str(ext_ignore)], ext_target)

            ext_adopt = _run(["bash", str(BOOTSTRAP_ROOT), str(ext_target), "--adopt", "--yes"], root)
            self.assertEqual(ext_adopt.returncode, 0, ext_adopt.stdout + ext_adopt.stderr)
            self.assertIn("[MANUAL MIGRATION]", ext_adopt.stdout + ext_adopt.stderr)
            self.assertFalse((ext_target / ".agents").exists())
            self.assertFalse((ext_target / ".claude" / "skills").exists())
            self.assertFalse((ext_target / ".claude" / "skills").is_symlink())
            self.assertFalse((ext_target / ".claude" / "agents").exists())
            self.assertFalse((ext_target / ".claude" / "agents").is_symlink())

    def test_adopt_foreign_sdlc_polish_consolidation_hooks_dedup_and_ast_guard_e2e(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            target = root / "polish-foreign"
            target.mkdir()
            (target / "pyproject.toml").write_text('[project]\nname = "polish-foreign"\n', encoding="utf-8")
            for rel, body in {
                "_agents/hooks.json": '{"custom-hook": {"PreToolUse": []}}\n',
                "_agents/rules/custom-rule.md": "# Keep rule 100% untouched\n",
                "_agents/skills.json": json.dumps(
                    {"entries": [{"path": "./.claude/skills/"}, {"path": ".agents/skills"}]}
                )
                + "\n",
                "_agents/agents.json": json.dumps(
                    {"entries": [{"path": ".claude/agents"}, {"path": "team/custom-agents"}]}
                )
                + "\n",
                ".claude/hooks/guard.py": (
                    "import re\n"
                    'PROTECTED = ("docs/contracts/", "migrations/")\n'
                    'EM_DASH = "\\u2014"\n'
                    '_COAUTHOR = re.compile(r"co-authored-by\\s*:", re.IGNORECASE)\n'
                    'LIVE_RECEIPT_REL = ".tmp/receipt.json"\n'
                ),
                ".claude/skills/tdd/SKILL.md": "# Custom old TDD\n",
                ".claude/skills/voice-pipeline/SKILL.md": "# Voice pipeline\n",
                ".claude/agents/code-reviewer.md": "# Retired reviewer\n",
                ".claude/agents/spec-architect.md": "# Retired spec-architect\n",
                ".claude/agents/delivery-audit.md": "---\nname: delivery-audit\n---\nCheck pr review rules.\n",
                "scripts/check_docs_chain.py": "# strict docs chain without roadmap\n",
            }.items():
                p = target / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body, encoding="utf-8")
            (target / ".claude" / "skills" / ".DS_Store").write_bytes(b"ds")
            (target / ".claude" / "agents" / ".DS_Store").write_bytes(b"ds")
            self._git_init_and_commit(target, "init foreign polish fixture")

            # 1. Audit JSON: AST-inherited 26-key guard + deduplication + retired/hint/pointer conflicts
            audit = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--adopt", "--audit", "--json"], root)
            self.assertEqual(audit.returncode, 0, audit.stdout + audit.stderr)
            report = json.loads(audit.stdout)
            guard = report["auto_baseline_guard"]
            self.assertEqual(len(guard), 26)
            self.assertEqual(guard["protected_paths"], ["docs/contracts/", "migrations/"])
            self.assertTrue(guard["forbid_em_dash"])
            self.assertTrue(guard["forbid_coauthored_by"])
            self.assertTrue(guard["enable_live_receipt_gate"])
            self.assertEqual(guard["live_receipt_path"], ".tmp/receipt.json")
            codes = {(c["code"], c["severity"], c["path"]) for c in report["conflicts"]}
            self.assertIn(("existing-antigravity-hooks", "info", "_agents/hooks.json"), codes)
            self.assertIn(("roadmap-incompatible-docs-chain", "warning", "docs/plans/00-ROADMAP.md"), codes)
            self.assertIn(("dormant-guard-config-deferred", "info", ".sdlc/guard.json"), codes)
            self.assertIn(("catalog-skill-replace", "info", ".claude/skills/tdd"), codes)
            self.assertIn(("retired-sdlc-agent", "warning", ".claude/agents/code-reviewer.md"), codes)
            self.assertIn(("custom-agent-sdlc-check", "warning", ".claude/agents/delivery-audit.md"), codes)
            self.assertIn(("redundant-agents-pointer", "info", "_agents/skills.json"), codes)
            self.assertIn(("redundant-agents-pointer", "info", "_agents/agents.json"), codes)

            # 2. Apply --adopt --yes: _agents/hooks.json deduplication, .claude consolidation, pointer prune, deferred guard
            res = _run(["bash", str(BOOTSTRAP_ROOT), str(target), "--adopt", "--yes"], root)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertFalse((target / ".agents" / "hooks.json").exists())
            self.assertTrue(list((target / ".sdlc" / ".backup").glob("*/upstream/.agents/hooks.json")))
            self.assertFalse((target / "docs" / "plans" / "00-ROADMAP.md").exists())
            self.assertFalse((target / ".sdlc" / "guard.json").exists())
            guard_snaps = list((target / ".sdlc" / ".backup").glob("*/upstream/.sdlc/guard.json"))
            self.assertEqual(len(guard_snaps), 1)
            self.assertEqual(
                json.loads(guard_snaps[0].read_text(encoding="utf-8"))["protected_paths"],
                ["docs/contracts/", "migrations/"],
            )
            self.assertTrue((target / ".claude" / "skills").is_symlink())
            self.assertTrue((target / ".claude" / "agents").is_symlink())
            self.assertFalse((target / ".agents" / "skills" / ".DS_Store").exists())
            self.assertFalse((target / ".agents" / "agents" / ".DS_Store").exists())
            self.assertFalse((target / ".agents" / "agents" / "code-reviewer.md").exists())
            self.assertFalse((target / ".agents" / "agents" / "spec-architect.md").exists())
            self.assertTrue((target / ".agents" / "skills" / "voice-pipeline" / "SKILL.md").is_file())
            self.assertTrue((target / ".agents" / "agents" / "delivery-audit.md").is_file())
            self.assertEqual(
                (target / "_agents" / "rules" / "custom-rule.md").read_text(encoding="utf-8"),
                "# Keep rule 100% untouched\n",
            )
            self.assertFalse((target / "_agents" / "skills.json").exists())
            self.assertEqual(
                json.loads((target / "_agents" / "agents.json").read_text(encoding="utf-8")),
                {"entries": [{"path": "team/custom-agents"}]},
            )
            citation_re = re.compile(r"docs/(?:specs|plans|intent)/[0-9][0-9A-Za-z._-]*\.md")
            self.assertEqual(citation_re.findall((target / "AGENTS.md").read_text(encoding="utf-8")), [])
            self.assertEqual(citation_re.findall((target / "README.md").read_text(encoding="utf-8")), [])

            # 3. abort_agents=True protection: physical .claude/{skills,agents}/ and _agents/skills.json stay untouched
            abort_repo = root / "abort-polish"
            abort_repo.mkdir()
            (abort_repo / "pyproject.toml").write_text('[project]\nname = "ab"\n', encoding="utf-8")
            (abort_repo / ".claude" / "skills" / "voice-pipeline").mkdir(parents=True)
            (abort_repo / ".claude" / "skills" / "voice-pipeline" / "SKILL.md").write_text("# v\n", encoding="utf-8")
            (abort_repo / ".claude" / "agents").mkdir(parents=True)
            (abort_repo / ".claude" / "agents" / "code-reviewer.md").write_text("# r\n", encoding="utf-8")
            (abort_repo / "_agents").mkdir()
            (abort_repo / "_agents" / "skills.json").write_text(
                json.dumps({"entries": [{"path": ".claude/skills"}]}), encoding="utf-8"
            )
            ext_ig = root / "abort-excludes"
            ext_ig.write_text(".agents/\n", encoding="utf-8")
            self._git_init_and_commit(abort_repo, "init abort polish")
            _run(["git", "-C", str(abort_repo), "config", "core.excludesFile", str(ext_ig)], abort_repo)
            abort_res = _run(["bash", str(BOOTSTRAP_ROOT), str(abort_repo), "--adopt", "--yes"], root)
            self.assertEqual(abort_res.returncode, 0, abort_res.stdout + abort_res.stderr)
            self.assertTrue((abort_repo / ".claude" / "skills" / "voice-pipeline" / "SKILL.md").is_file())
            self.assertTrue((abort_repo / ".claude" / "agents" / "code-reviewer.md").is_file())
            self.assertFalse((abort_repo / ".claude" / "skills").is_symlink())
            self.assertFalse((abort_repo / ".claude" / "agents").is_symlink())
            self.assertTrue((abort_repo / "_agents" / "skills.json").is_file())


if __name__ == "__main__":
    unittest.main()
