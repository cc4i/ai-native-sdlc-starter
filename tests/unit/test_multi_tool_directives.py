"""
Unit tests verifying multi-tool AI SDLC compliance across all supported coding tools:
Anthropic Claude Code, Google Antigravity, OpenAI Codex, Cursor, and GitHub Copilot.
"""

import unittest
from pathlib import Path


class TestMultiToolDirectives(unittest.TestCase):
    def setUp(self):
        self.root_dir = Path(__file__).resolve().parent.parent.parent

    def test_all_tool_directive_files_exist(self):
        """Verifies that directive files exist for all major coding tools."""
        expected_files = [
            "DSH.md",  # DeepSeek Harness
            "CLAUDE.md",  # Claude Code
            "GEMINI.md",  # Google Antigravity
            "AGENTS.md",  # Universal open agent standard
            "CODEX.md",  # OpenAI Codex
            ".cursorrules",  # Cursor root rules
            ".cursor/rules/sdlc.mdc",  # Cursor modern MDC rule
            ".github/copilot-instructions.md",  # GitHub Copilot
        ]
        for rel_path in expected_files:
            file_path = self.root_dir / rel_path
            self.assertTrue(
                file_path.exists(), f"Missing required agent directive file: {rel_path}"
            )
            content = file_path.read_text(encoding="utf-8").strip()
            self.assertGreater(
                len(content), 50, f"Directive file {rel_path} is empty or too brief."
            )

    def test_core_sdlc_rules_mirrored_across_directives(self):
        """
        Verifies that non-negotiable SDLC rules are mirrored in all primary directive files:
        1. Artifact chain (intent, spec, plan)
        2. TDD
        3. Verification (make verify)
        4. Branch-first development (feat/ or branch)
        5. Zero anti-shortcuts (TODO stubs)
        """
        primary_directives = ["DSH.md", "CLAUDE.md", "GEMINI.md", "AGENTS.md", "CODEX.md"]
        for rel_path in primary_directives:
            content = (self.root_dir / rel_path).read_text(encoding="utf-8").lower()
            self.assertIn("plan", content, f"{rel_path} missing plan requirement")
            self.assertIn("spec", content, f"{rel_path} missing spec requirement")
            self.assertIn("verify", content, f"{rel_path} missing verify command requirement")
            self.assertTrue(
                "tdd" in content or "test" in content, f"{rel_path} missing TDD requirement"
            )
            self.assertTrue(
                "branch" in content or "feat/" in content,
                f"{rel_path} missing branch-first development requirement",
            )
            self.assertTrue(
                "todo" in content or "shortcut" in content or "placeholder" in content,
                f"{rel_path} missing anti-shortcut prohibition",
            )

    def test_claude_code_slash_commands_present(self):
        """Verifies that all native Claude Code slash commands exist and contain required descriptions."""
        commands_dir = self.root_dir / ".claude" / "commands"
        self.assertTrue(commands_dir.exists(), ".claude/commands directory must exist")

        expected_commands = [
            "grill-me.md",
            "spec-architect.md",
            "verify.md",
            "review-pr.md",
            "new-intent.md",
        ]
        for cmd_name in expected_commands:
            cmd_file = commands_dir / cmd_name
            self.assertTrue(cmd_file.exists(), f"Missing Claude Code command: {cmd_name}")
            content = cmd_file.read_text(encoding="utf-8")
            self.assertTrue(
                content.startswith("---"), f"Command {cmd_name} must have YAML frontmatter"
            )
            self.assertIn("description:", content, f"Command {cmd_name} must have a description")

    def test_cursor_mdc_rule_format(self):
        """Verifies that .cursor/rules/sdlc.mdc has proper MDC frontmatter and globs."""
        mdc_file = self.root_dir / ".cursor" / "rules" / "sdlc.mdc"
        self.assertTrue(mdc_file.exists(), ".cursor/rules/sdlc.mdc must exist")
        content = mdc_file.read_text(encoding="utf-8")
        self.assertIn("globs:", content)
        self.assertIn("alwaysApply: true", content)
        self.assertIn("make verify", content)

    def test_dsh_directives_and_skills_exist(self):
        """Verifies that DSH.md exists and .agents/skills contains all 5 open agent skills."""
        dsh_file = self.root_dir / "DSH.md"
        self.assertTrue(dsh_file.exists(), "DSH.md directives file must exist")
        content = dsh_file.read_text(encoding="utf-8")
        self.assertIn("DeepSeek Harness", content)
        self.assertIn("subagent", content)
        self.assertIn("workflow", content)

        skills_dir = self.root_dir / ".agents" / "skills"
        self.assertTrue(skills_dir.exists(), ".agents/skills directory must exist")
        expected_skills = [
            "intent-capture",
            "spec-architect",
            "secure-api-design",
            "adversarial-review",
            "verifier-loop",
        ]
        for skill_name in expected_skills:
            skill_file = skills_dir / skill_name / "SKILL.md"
            self.assertTrue(skill_file.exists(), f"Missing skill file: {skill_file}")
            text = skill_file.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---"), f"Skill {skill_name} must have YAML frontmatter")
            self.assertIn("name:", text)
            self.assertIn("description:", text)

    def test_uv_cache_isolation_in_scripts_and_makefile(self):
        """Verifies that UV_CACHE_DIR is scoped project-locally and ignored in .gitignore."""
        verify_script = (self.root_dir / "scripts" / "verify.sh").read_text(encoding="utf-8")
        self.assertIn("UV_CACHE_DIR=", verify_script, "scripts/verify.sh must set UV_CACHE_DIR")
        self.assertIn(".uv_cache", verify_script, "scripts/verify.sh must use .uv_cache")

        makefile = (self.root_dir / "Makefile").read_text(encoding="utf-8")
        self.assertIn("UV_CACHE_DIR", makefile, "Makefile must configure UV_CACHE_DIR")

        gitignore = (self.root_dir / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".uv_cache", gitignore, ".gitignore must ignore .uv_cache")

    def test_tier1_verifier_tdd_skill_lessons_and_claude_settings_exist(self):
        """Verifies Tier 1 graduated assets: verifier, TDD skill, lessons ledger, and Claude hooks."""
        self.assertTrue((self.root_dir / ".claude" / "settings.json").is_file())
        verifier = (self.root_dir / ".claude" / "agents" / "verifier.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("VERDICT:", verifier)
        self.assertIn("Never edit, write, or commit", verifier)

        auditor = (self.root_dir / ".gemini" / "agents" / "auditor.md").read_text(encoding="utf-8")
        self.assertIn("beyond green", auditor.lower())

        lessons = (self.root_dir / "docs" / "references" / "lessons.md").read_text(encoding="utf-8")
        self.assertIn("# Lessons", lessons)

        for skill_root in (".gemini/skills/tdd", ".agents/skills/tdd"):
            for fname in ("SKILL.md", "mocking.md", "tests.md"):
                self.assertTrue(
                    (self.root_dir / skill_root / fname).is_file(),
                    f"Missing behavioral TDD asset: {skill_root}/{fname}",
                )

        gitignore = (self.root_dir / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".claude/*", gitignore)
        self.assertIn("!.claude/settings.json", gitignore)

    def test_spec_template_and_authoring_guides_require_mermaid_diagrams(self):
        """Verifies spec template and all spec-authoring instructions include Mermaid diagram rules."""
        template = (self.root_dir / "docs" / "templates" / "spec.template.md").read_text(
            encoding="utf-8"
        )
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
            ".gemini/skills/spec-architect/SKILL.md",
            ".agents/skills/spec-architect/SKILL.md",
            ".claude/commands/spec-architect.md",
            ".gemini/agents/architect.md",
        ):
            text = (self.root_dir / guide_rel).read_text(encoding="utf-8").lower()
            self.assertIn("mermaid", text, f"{guide_rel} missing mermaid requirement")
            self.assertIn("sequence", text, f"{guide_rel} missing sequence diagram guidance")

    def test_egm_layer1_and_layer2_native_primitives_and_repo_enablement(self):
        """Verifies drift-report, enhanced Goldfish/Zero-Decision skills/templates, and active EGM guidance."""
        for rel in (
            ".gemini/skills/drift-report/SKILL.md",
            ".agents/skills/drift-report/SKILL.md",
            ".claude/commands/drift-report.md",
        ):
            p = self.root_dir / rel
            self.assertTrue(p.is_file(), f"Missing drift-report asset: {rel}")
            txt = p.read_text(encoding="utf-8")
            self.assertTrue(txt.startswith("---"), f"{rel} missing YAML frontmatter")
            for cat in ("Missing Features", "Incomplete Models", "Logic Shortcuts", "Architectural Divergence"):
                self.assertIn(cat, txt)

        adv = (self.root_dir / ".gemini" / "skills" / "adversarial-review" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        for token in ("Paraphrase-First", "Zero-Decision", "not run", "PROPOSE FIX", "CONTEST", "ESCALATE", "DECLINE"):
            self.assertIn(token, adv)

        spec_arch = (self.root_dir / ".gemini" / "skills" / "spec-architect" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("Intent Reconciliation", spec_arch)
        self.assertIn("Alternatives Considered", spec_arch)

        spec_tpl = (self.root_dir / "docs" / "templates" / "spec.template.md").read_text(encoding="utf-8")
        self.assertIn("Alternatives Considered", spec_tpl)
        self.assertIn("Risks, Failure Modes & Mitigations", spec_tpl)
        self.assertNotIn("\u2014", spec_tpl)

        plan_tpl = (self.root_dir / "docs" / "templates" / "plan.template.md").read_text(encoding="utf-8")
        self.assertIn("Create | Modify | Delete", plan_tpl)
        self.assertIn("Zero-Decision", plan_tpl)

        recipes = (self.root_dir / "docs" / "references" / "operational-recipes.md").read_text(
            encoding="utf-8"
        )
        for cmd in ("Recipe 4", "/egm:egm-brainstorm", "/egm:egm-review", "/egm:egm-resolve", "/egm:egm-drift-report"):
            self.assertIn(cmd, recipes)

        for doc_rel in ("README.md", "CLAUDE.md", "GEMINI.md"):
            content = (self.root_dir / doc_rel).read_text(encoding="utf-8")
            self.assertIn("drift-report", content, f"{doc_rel} should surface drift-report")
            self.assertIn("/egm:egm-review", content, f"{doc_rel} should surface active EGM testing workflow")

    def test_v2_bounded_convergence_and_clean_native_reviewer_references(self):
        """Verifies V2 max-2-pass convergence controls, caller EGM bounds, and zero stale validator names."""
        for rel in (
            ".gemini/skills/adversarial-review/SKILL.md",
            ".agents/skills/adversarial-review/SKILL.md",
            ".gemini/agents/auditor.md",
            ".claude/agents/verifier.md",
        ):
            txt = (self.root_dir / rel).read_text(encoding="utf-8")
            self.assertIn("max 2", txt.lower(), f"{rel} missing max 2 passes cap")
            self.assertIn("settled", txt.lower(), f"{rel} missing settled-findings lock")
            self.assertIn("claim-minimality", txt.lower(), f"{rel} missing claim-minimality rule")
            self.assertIn("churn halt", txt.lower(), f"{rel} missing Churn Halt rule")

        recipes = (self.root_dir / "docs" / "references" / "operational-recipes.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("max 1 re-audit", recipes.lower())
        self.assertIn("advisory", recipes.lower())

        stale = ("spec-validator", "plan-validator", "implementation-validator")
        for doc_rel in (
            "docs/specs/README.md",
            "docs/plans/README.md",
            "docs/templates/spec.template.md",
            "REVIEW.md",
        ):
            txt = (self.root_dir / doc_rel).read_text(encoding="utf-8")
            for name in stale:
                self.assertNotIn(name, txt, f"{doc_rel} still references removed global {name}")


if __name__ == "__main__":
    unittest.main()
