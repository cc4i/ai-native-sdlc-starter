"""
Unit tests verifying the unified multi-tool agent surface layout (spec 2026-12-03-unify-agent-surfaces):
one rulebook (AGENTS.md), canonical skills/subagents under .agents/, thin adapters for Claude Code
and DSH, generated Codex/Copilot adapters, and zero retired Gemini CLI / per-tool rule surfaces.
"""

import os
import unittest
from pathlib import Path

from scripts.agent_surfaces import check, parse_matrix

SKILLS = (
    "intent-capture",
    "spec-architect",
    "plan-author",
    "adversarial-review",
    "secure-api-design",
    "tdd",
    "verifier-loop",
    "pr-review",
    "drift-report",
)
AGENTS = ("product-owner", "architect", "engineer", "verifier")
LEGACY = (
    ".gemini",
    "GEMINI.md",
    "CODEX.md",
    ".cursorrules",
    ".cursor/rules/sdlc.mdc",
    ".github/copilot-instructions.md",
    "hooks.json",
    ".claude/commands",
)


class TestMultiToolDirectives(unittest.TestCase):
    def setUp(self):
        self.root_dir = Path(__file__).resolve().parent.parent.parent

    def _read(self, rel: str) -> str:
        return (self.root_dir / rel).read_text(encoding="utf-8")

    def test_agent_surfaces_check_passes(self):
        """The repository itself satisfies every agent_surfaces.py consistency rule."""
        self.assertEqual(check(self.root_dir), [])

    def test_directive_files_and_retired_surfaces(self):
        """Only AGENTS.md, CLAUDE.md, and DSH.md remain as rule files; legacy surfaces are gone."""
        for rel in ("AGENTS.md", "CLAUDE.md", "DSH.md"):
            self.assertTrue((self.root_dir / rel).is_file(), f"Missing directive file: {rel}")
        for rel in LEGACY:
            path = self.root_dir / rel
            self.assertFalse(
                path.exists() or path.is_symlink(), f"Retired surface still present: {rel}"
            )

    def test_core_sdlc_rules_live_in_agents_md(self):
        """AGENTS.md carries every non-negotiable rule; adapters point to it."""
        content = self._read("AGENTS.md").lower()
        for token in (
            "plan",
            "spec",
            "intent",
            "make verify",
            "tdd",
            "feat/",
            "todo",
            "status: draft",
        ):
            self.assertIn(token, content, f"AGENTS.md missing {token!r}")
        claude = self._read("CLAUDE.md")
        self.assertEqual(claude.splitlines()[0].strip(), "@AGENTS.md")
        self.assertIn("AGENTS.md", self._read("DSH.md"))

    def test_trigger_and_tool_matrices(self):
        """AGENTS.md maps every skill and subagent to SDLC stages and documents tool support."""
        agents_md = self._read("AGENTS.md")
        parsed = parse_matrix(agents_md)
        self.assertIsNotNone(parsed)
        skills, agents = parsed
        self.assertEqual(skills, set(SKILLS))
        self.assertEqual(agents, set(AGENTS))
        for heading in (
            "## SDLC Trigger Matrix",
            "## Tool Support Matrix",
            "## Companion Plugin Overlay",
        ):
            self.assertIn(heading, agents_md)
        for stage in (
            "1. Intent",
            "2a. Spec",
            "2b. Plan",
            "3. Build",
            "4. Test",
            "5. Deploy",
            "6. Maintain",
        ):
            self.assertIn(stage, agents_md)
        for tool in ("Claude Code", "Antigravity", "Codex", "Cursor", "GitHub Copilot", "DSH"):
            self.assertIn(tool, agents_md)

    def test_skill_catalog(self):
        """Exactly the 9 catalog skills exist, each with matching front matter."""
        skills_dir = self.root_dir / ".agents" / "skills"
        self.assertTrue(skills_dir.is_dir() and not skills_dir.is_symlink())
        on_disk = sorted(p.name for p in skills_dir.iterdir() if p.is_dir())
        self.assertEqual(on_disk, sorted(SKILLS))
        for name in SKILLS:
            text = (skills_dir / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"), f"{name} must have YAML front matter")
            self.assertIn(f"name: {name}\n", text)
            self.assertIn("description:", text)

    def test_former_commands_absorbed_into_skills(self):
        """Former slash commands live on as skills with the same instructions."""
        intent = self._read(".agents/skills/intent-capture/SKILL.md")
        self.assertIn("new-intent", intent)
        self.assertIn("at most 3", intent)
        self.assertIn("make verify", self._read(".agents/skills/verifier-loop/SKILL.md"))
        pr = self._read(".agents/skills/pr-review/SKILL.md")
        self.assertIn("make review-pr", pr)
        self.assertIn("--merge", pr)
        plan = self._read(".agents/skills/plan-author/SKILL.md")
        for token in ("Create | Modify | Delete", "Zero-Decision", "status: draft"):
            self.assertIn(token, plan)

    def test_subagent_catalog_and_claude_symlinks(self):
        """4 canonical subagents with front matter; Claude Code reaches them via symlinks."""
        agents_dir = self.root_dir / ".agents" / "agents"
        self.assertEqual(sorted(p.stem for p in agents_dir.glob("*.md")), sorted(AGENTS))
        for name in AGENTS:
            text = (agents_dir / f"{name}.md").read_text(encoding="utf-8")
            for key in (f"name: {name}\n", "description:", "tools:", "readonly:"):
                self.assertIn(key, text, f"{name}.md missing {key!r}")
        self.assertIn("readonly: true", self._read(".agents/agents/verifier.md"))
        self.assertEqual(os.readlink(self.root_dir / ".claude" / "skills"), "../.agents/skills")
        self.assertEqual(os.readlink(self.root_dir / ".claude" / "agents"), "../.agents/agents")

    def test_generated_adapters_present(self):
        """Codex and Copilot adapters exist for every subagent and carry the generated marker."""
        for name in AGENTS:
            toml = self._read(f".codex/agents/{name}.toml")
            self.assertTrue(toml.startswith("# GENERATED by agent_surfaces.py"))
            copilot = self._read(f".github/agents/{name}.agent.md")
            self.assertIn("<!-- GENERATED by agent_surfaces.py", copilot)

    def test_guard_wired_for_hook_capable_harnesses(self):
        """agent_guard.py is wired for Claude Code and Antigravity."""
        self.assertIn("agent_guard.py", self._read(".claude/settings.json"))
        hooks = self._read(".agents/hooks.json")
        self.assertIn("agent_guard.py", hooks)
        self.assertIn("run_command", hooks)

    def test_dsh_directives(self):
        """DSH.md documents DSH-native skill, subagent, and workflow usage."""
        content = self._read("DSH.md")
        for token in ("DeepSeek Harness", "subagent", "workflow", ".agents/skills/"):
            self.assertIn(token, content)

    def test_uv_cache_isolation_in_scripts_and_makefile(self):
        """Verifies that UV_CACHE_DIR is scoped project-locally and ignored in .gitignore."""
        verify_script = self._read("scripts/verify.sh")
        self.assertIn("UV_CACHE_DIR=", verify_script, "scripts/verify.sh must set UV_CACHE_DIR")
        self.assertIn(".uv_cache", verify_script, "scripts/verify.sh must use .uv_cache")
        self.assertIn(
            "UV_CACHE_DIR", self._read("Makefile"), "Makefile must configure UV_CACHE_DIR"
        )
        self.assertIn(".uv_cache", self._read(".gitignore"), ".gitignore must ignore .uv_cache")

    def test_verify_runs_agent_surfaces_check(self):
        """make verify (scripts/verify.sh) runs the agent surface consistency check."""
        self.assertIn("agent_surfaces.py", self._read("scripts/verify.sh"))

    def test_tier1_verifier_tdd_skill_lessons_and_gitignore(self):
        """Verifier, TDD skill assets, lessons ledger, and the .claude symlink whitelist."""
        verifier = self._read(".agents/agents/verifier.md")
        self.assertIn("VERDICT:", verifier)
        self.assertIn("Never edit, write, or commit", verifier)
        self.assertIn("beyond green", verifier.lower())
        self.assertIn("# Lessons", self._read("docs/references/lessons.md"))
        for fname in ("SKILL.md", "mocking.md", "tests.md"):
            self.assertTrue((self.root_dir / ".agents/skills/tdd" / fname).is_file())
        gitignore = self._read(".gitignore").splitlines()
        for line in (
            ".claude/*",
            "!.claude/settings.json",
            "!.claude/skills",
            "!.claude/agents",
            ".superpowers/",
        ):
            self.assertIn(line, gitignore)

    def test_spec_template_and_authoring_guides_require_mermaid_diagrams(self):
        """Spec template and all spec-authoring instructions include Mermaid diagram rules."""
        template = self._read("docs/templates/spec.template.md")
        for required_token in (
            "3.1 System Architecture Diagram (Mermaid)",
            "```mermaid",
            "flowchart",
            "3.2 Sequence Diagram for Complex Flows (Mermaid)",
            "sequenceDiagram",
            "N/A:",
            "3.3 Data Models & Schemas",
            "3.4 API Contracts",
        ):
            self.assertIn(required_token, template)
        self.assertNotIn("\u2014", template, "spec.template.md should avoid em-dash characters")
        for guide_rel in (
            "docs/specs/README.md",
            ".agents/skills/spec-architect/SKILL.md",
            ".agents/agents/architect.md",
        ):
            text = self._read(guide_rel).lower()
            self.assertIn("mermaid", text, f"{guide_rel} missing mermaid requirement")
            self.assertIn("sequence", text, f"{guide_rel} missing sequence diagram guidance")

    def test_egm_native_primitives_and_repo_enablement(self):
        """drift-report, Goldfish/Zero-Decision skills/templates, and EGM guidance."""
        txt = self._read(".agents/skills/drift-report/SKILL.md")
        self.assertTrue(txt.startswith("---"))
        for cat in (
            "Missing Features",
            "Incomplete Models",
            "Logic Shortcuts",
            "Architectural Divergence",
        ):
            self.assertIn(cat, txt)
        adv = self._read(".agents/skills/adversarial-review/SKILL.md")
        for token in (
            "Paraphrase-First",
            "Zero-Decision",
            "not run",
            "PROPOSE FIX",
            "CONTEST",
            "ESCALATE",
            "DECLINE",
        ):
            self.assertIn(token, adv)
        spec_arch = self._read(".agents/skills/spec-architect/SKILL.md")
        self.assertIn("Intent Reconciliation", spec_arch)
        self.assertIn("Alternatives Considered", spec_arch)
        spec_tpl = self._read("docs/templates/spec.template.md")
        self.assertIn("Alternatives Considered", spec_tpl)
        self.assertIn("Risks, Failure Modes & Mitigations", spec_tpl)
        plan_tpl = self._read("docs/templates/plan.template.md")
        self.assertIn("Create | Modify | Delete", plan_tpl)
        self.assertIn("Zero-Decision", plan_tpl)
        recipes = self._read("docs/references/operational-recipes.md")
        for cmd in (
            "Recipe 4",
            "/egm:egm-brainstorm",
            "/egm:egm-review",
            "/egm:egm-resolve",
            "/egm:egm-drift-report",
        ):
            self.assertIn(cmd, recipes)
        for doc_rel in ("README.md", "AGENTS.md"):
            content = self._read(doc_rel)
            self.assertIn("drift-report", content, f"{doc_rel} should surface drift-report")
            self.assertIn("/egm:egm-review", content, f"{doc_rel} should surface EGM workflow")

    def test_v2_bounded_convergence_and_clean_native_reviewer_references(self):
        """Max-2-pass convergence controls, caller EGM bounds, and zero stale validator names."""
        for rel in (".agents/skills/adversarial-review/SKILL.md", ".agents/agents/verifier.md"):
            txt = self._read(rel).lower()
            self.assertIn("max 2", txt, f"{rel} missing max 2 passes cap")
            self.assertIn("settled", txt, f"{rel} missing settled-findings lock")
            self.assertIn("claim-minimality", txt, f"{rel} missing claim-minimality rule")
            self.assertIn("churn halt", txt, f"{rel} missing Churn Halt rule")
        recipes = self._read("docs/references/operational-recipes.md").lower()
        self.assertIn("max 1 re-audit", recipes)
        self.assertIn("advisory", recipes)
        stale = ("spec-validator", "plan-validator", "implementation-validator")
        for doc_rel in (
            "docs/specs/README.md",
            "docs/plans/README.md",
            "docs/templates/spec.template.md",
            "REVIEW.md",
        ):
            txt = self._read(doc_rel)
            for name in stale:
                self.assertNotIn(name, txt, f"{doc_rel} still references removed global {name}")

    def test_companion_plugin_registry(self):
        """superpowers, modern-web-guidance, and chrome-devtools are registered with verified tags."""
        registry = self._read("docs/references/companion-plugins.md")
        for token in (
            "obra/superpowers",
            "v7.0.2",
            "GoogleChrome/modern-web-guidance",
            "v1.0.3",
            "ChromeDevTools/chrome-devtools-mcp",
            "chrome-devtools-mcp-v1.15.0",
            "SUPERPOWERS_DISABLE_TELEMETRY",
            "CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS",
            "--install-plugins",
        ):
            self.assertIn(token, registry)
        overlay = self._read("AGENTS.md")
        for name in ("`superpowers`", "`modern-web-guidance`", "`chrome-devtools`", "`egm`"):
            self.assertIn(name, overlay)


if __name__ == "__main__":
    unittest.main()
