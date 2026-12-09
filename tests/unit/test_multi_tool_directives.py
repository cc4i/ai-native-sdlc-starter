"""
Unit tests verifying the unified multi-tool agent surface layout (spec 2026-12-03-unify-agent-surfaces):
one rulebook (AGENTS.md), canonical skills/subagents under .agents/, thin adapters for Claude Code
and DSH, generated Codex/Copilot adapters, and zero retired Gemini CLI / per-tool rule surfaces.
"""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from scripts.agent_surfaces import (
    CATALOG_SKILLS,
    LEGACY_TOKENS,
    check,
    parse_front_matter,
    parse_matrix,
)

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
    "bug-fix",
    "adopt-sdlc",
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
        """Exactly the 11 catalog skills exist, each with matching front matter."""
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

    def test_rule2_human_instructed_approval_text(self):
        """AGENTS.md rule 2 allows affirmative chat approval and status-only flips."""
        agents_md = self._read("AGENTS.md")
        self.assertIn('such as "yes", "y", "ok", "looks good"', agents_md)
        self.assertIn("Flip only the `status` field", agents_md)
        self.assertIn("unless `require_approval_stamp: true`", agents_md)
        self.assertIn("With `block_self_promotion: true`", agents_md)
        self.assertNotIn('"ok", "looks good", "continue", and silence are not approval', agents_md)

    def test_engineer_never_stamps_shipped(self):
        """Engineer leaves Ship unticked and hands off to pr-review; never stamps shipped."""
        engineer = self._read(".agents/agents/engineer.md")
        self.assertNotIn("set the plan to `status: shipped`", engineer)
        self.assertIn("never set `status: shipped`", engineer)
        self.assertIn("Leave the plan's Ship (Stage 5) box unticked", engineer)
        self.assertIn("hand off to `pr-review`", engineer)

    def test_plan_template_has_ship_group_and_no_default_stamp_comments(self):
        """plan.template.md ends Section 3 with a single-box Ship group and omits stamp comments."""
        tpl = self._read("docs/templates/plan.template.md")
        self.assertNotIn("# approved_by:", tpl)
        self.assertNotIn("# approved_on:", tpl)
        heading = "### Execution Group 4: Ship (Stage 5, `pr-review` only)"
        self.assertIn(heading, tpl)
        sec3_tail = tpl.split(heading, 1)[1].split("\n## 4.", 1)[0]
        boxes = [line for line in sec3_tail.splitlines() if line.strip().startswith("- [")]
        self.assertEqual(len(boxes), 1, f"Expected 1 box under Ship group, got {boxes!r}")
        self.assertTrue(boxes[0].startswith("- [ ] "))

    def test_spec_and_intent_templates_use_status_only_approval(self):
        """spec.template.md and intent.template.md use YAML status without stamp wording."""
        spec_tpl = self._read("docs/templates/spec.template.md")
        self.assertNotIn("# approved_by:", spec_tpl)
        self.assertNotIn("# approved_on:", spec_tpl)
        self.assertIn(
            "- **Approval**: Controlled by YAML front matter `status: approved` (AGENTS.md rule 2)",
            spec_tpl,
        )
        intent_tpl = self._read("docs/templates/intent.template.md")
        self.assertIn(
            "- **Acceptance**: Controlled by YAML front matter `status: accepted` (AGENTS.md rule 2)",
            intent_tpl,
        )

    def test_pr_review_stamps_shipped_with_ship_box(self):
        """pr-review step 5 ticks the Ship box and stamps shipped in the same edit."""
        pr = self._read(".agents/skills/pr-review/SKILL.md")
        self.assertIn("tick the plan's Ship box", pr)
        self.assertIn("in the same edit", pr)
        self.assertIn("status: shipped", pr)

    def test_every_skill_has_guardrail_sections(self):
        """Every catalog skill has Do NOT use when + Output checklist and fits budgets."""
        for name in SKILLS:
            text = self._read(f".agents/skills/{name}/SKILL.md")
            words = len(text.split())
            self.assertLessEqual(words, 600, f"{name}/SKILL.md has {words} words (cap 600)")
            fields, _ = parse_front_matter(text)
            self.assertIsNotNone(fields, f"{name}/SKILL.md missing front matter")
            assert fields is not None
            desc = fields.get("description", "")
            self.assertTrue(desc, f"{name}/SKILL.md missing description")
            self.assertLessEqual(
                len(desc), 1024, f"{name}/SKILL.md description is {len(desc)} chars (cap 1024)"
            )
            for heading in ("## Do NOT use when", "## Output checklist"):
                self.assertIn(heading, text, f"{name}/SKILL.md missing {heading!r}")
                section = text.split(heading, 1)[1].split("\n## ", 1)[0]
                bullets = [ln for ln in section.splitlines() if ln.startswith("- ")]
                self.assertTrue(
                    bullets, f"{name}/SKILL.md {heading!r} must contain at least one '- ' item"
                )
        for name in AGENTS:
            text = self._read(f".agents/agents/{name}.md")
            words = len(text.split())
            self.assertLessEqual(words, 600, f"{name}.md has {words} words (cap 600)")
            fields, _ = parse_front_matter(text)
            self.assertIsNotNone(fields)
            assert fields is not None
            self.assertLessEqual(len(fields.get("description", "")), 1024)

    def test_secure_api_checklist_ids_and_owasp_coverage(self):
        """secure-api-design links checklist.md with SEC-01..SEC-24 and OWASP API1..API10."""
        skill_text = self._read(".agents/skills/secure-api-design/SKILL.md")
        self.assertIn("[checklist.md](checklist.md)", skill_text)
        self.assertLessEqual(len(skill_text.split()), 600)

        checklist_path = self.root_dir / ".agents/skills/secure-api-design/checklist.md"
        self.assertTrue(checklist_path.is_file(), "Missing secure-api-design/checklist.md")
        checklist = checklist_path.read_text(encoding="utf-8")
        self.assertLessEqual(len(checklist.split()), 1200)

        pattern = re.compile(r"^- \[ \] \*\*SEC-(\d{2})\*\* \(([^)]+)\) .+$")
        matches = [pattern.match(line) for line in checklist.splitlines()]
        items = [m for m in matches if m is not None]
        self.assertEqual(
            [m.group(1) for m in items],
            [f"{i:02d}" for i in range(1, 25)],
            "checklist.md must list SEC-01 through SEC-24 in order",
        )
        owasp_tags = {m.group(2).strip() for m in items}
        for num in range(1, 11):
            self.assertIn(f"API{num}", owasp_tags, f"checklist.md missing OWASP API{num}")

    def test_bug_fix_skill_contract(self):
        """bug-fix skill exists with 7 process steps, restorative parent: none, and tokens."""
        path = self.root_dir / ".agents/skills/bug-fix/SKILL.md"
        self.assertTrue(path.is_file(), "Missing .agents/skills/bug-fix/SKILL.md")
        text = path.read_text(encoding="utf-8")
        self.assertLessEqual(len(text.split()), 600)
        fields, _ = parse_front_matter(text)
        self.assertIsNotNone(fields)
        assert fields is not None
        self.assertEqual(fields.get("name"), "bug-fix")
        self.assertTrue(fields.get("description"))
        self.assertIn("## Process", text)
        for idx, label in enumerate(
            ("Reproduce", "Intent", "Classify", "Plan", "Build", "Verify", "Lessons"), 1
        ):
            self.assertIn(f"{idx}. **{label}**", text)
        for token in (
            "parent: none",
            "`bands.yaml`",
            "python3 scripts/generate_docs_index.py",
            "## Do NOT use when",
            "## Output checklist",
            "## Boundaries",
        ):
            self.assertIn(token, text)

    def test_tdd_description_no_longer_claims_bug_entry(self):
        """tdd front matter drops 'fixing bugs' and Do NOT use when points to bug-fix."""
        text = self._read(".agents/skills/tdd/SKILL.md")
        fields, _ = parse_front_matter(text)
        self.assertIsNotNone(fields)
        assert fields is not None
        self.assertNotIn("fixing bugs", fields.get("description", "").lower())
        do_not = text.split("## Do NOT use when", 1)[1].split("\n## ", 1)[0]
        self.assertIn("`bug-fix`", do_not)

    def test_layout_token_sources_present(self):
        """Tokenized skills carry exact source tokens; verbatim embeds avoid layout paths."""
        self.assertIn("`bands.yaml`", self._read(".agents/skills/intent-capture/SKILL.md"))
        self.assertIn("`bands.yaml`", self._read(".agents/skills/bug-fix/SKILL.md"))
        drift = self._read(".agents/skills/drift-report/SKILL.md")
        self.assertIn("`sdlc-guard.json`", drift)
        self.assertNotIn("src/", drift)
        self.assertNotIn("scripts/", drift)

        verbatim_paths = (
            ".agents/skills/adversarial-review/SKILL.md",
            ".agents/skills/secure-api-design/SKILL.md",
            ".agents/skills/secure-api-design/checklist.md",
            ".agents/skills/tdd/SKILL.md",
            ".agents/agents/engineer.md",
            ".agents/agents/product-owner.md",
        )
        forbidden = ("`REVIEW.md`", "`sdlc-guard.json`", "`bands.yaml`", "scripts/")
        for rel in verbatim_paths:
            content = self._read(rel)
            for token in forbidden:
                self.assertNotIn(token, content, f"Verbatim embed {rel} must not contain {token!r}")

    def test_adopt_sdlc_skill_contract(self):
        """adopt-sdlc is cataloged, passes budgets/sections/tokens, and wires into 6. Maintain."""
        self.assertIn("adopt-sdlc", CATALOG_SKILLS)
        skill_path = self.root_dir / ".agents" / "skills" / "adopt-sdlc" / "SKILL.md"
        self.assertTrue(skill_path.is_file(), "Missing .agents/skills/adopt-sdlc/SKILL.md")
        text = skill_path.read_text(encoding="utf-8")
        words = len(text.split())
        self.assertLessEqual(words, 600, f"adopt-sdlc/SKILL.md has {words} words (cap 600)")
        fields, _ = parse_front_matter(text)
        self.assertIsNotNone(fields)
        assert fields is not None
        self.assertEqual(fields.get("name"), "adopt-sdlc")
        desc = fields.get("description", "")
        self.assertTrue(desc)
        self.assertLessEqual(len(desc), 1024)
        for heading in ("## Do NOT use when", "## Output checklist"):
            self.assertIn(heading, text)
            section = text.split(heading, 1)[1].split("\n## ", 1)[0]
            self.assertTrue(
                [ln for ln in section.splitlines() if ln.startswith("- ")],
                f"adopt-sdlc/SKILL.md {heading!r} needs at least one '- ' item",
            )
        for token in LEGACY_TOKENS:
            self.assertNotIn(token, text, f"adopt-sdlc/SKILL.md contains legacy token {token!r}")
        self.assertIn("scripts/", text)
        self.assertIn("`sdlc-guard.json`", text)
        for forbidden in (".sdlc/scripts/", ".sdlc/guard.json", "@SDLC_SCRIPTS_REL@", "@GUARD_CFG_REL@"):
            self.assertNotIn(forbidden, text)

        for rel in ("AGENTS.md", "scripts/bootstrap/templates/AGENTS.md"):
            doc = self._read(rel)
            self.assertLess(len(doc.split()), 2500, f"{rel} exceeds 2500 words")
            row_match = re.search(r"^\|\s*\*\*6\. Maintain\*\*[^\n]*$", doc, re.MULTILINE)
            self.assertIsNotNone(row_match, f"{rel} missing 6. Maintain row")
            assert row_match is not None
            self.assertIn("`adopt-sdlc`", row_match.group(0), f"{rel} 6. Maintain missing adopt-sdlc")

        # Spec §3.4.3 / §3.4.5: updated consolidation, triage, pruning, skip, dedup & deferred guard guidance
        for required_token in (
            ".claude/skills",
            ".claude/agents",
            ".agents/",
            "_agents/rules/*",
            "custom-agent-sdlc-check",
            "_agents/skills.json",
            "_agents/agents.json",
            "00-ROADMAP.md",
            "roadmap-incompatible-docs-chain",
            "existing-antigravity-hooks",
            "_agents/hooks.json",
            "PreToolUse",
            "dormant-guard-config-deferred",
            "auto_baseline_guard",
        ):
            self.assertIn(
                required_token,
                text,
                f"adopt-sdlc/SKILL.md missing required Spec §3.4.3 token {required_token!r}",
            )
        self.assertIn("retired", text.lower())
        self.assertNotRegex(
            text,
            r"docs/(?:specs|plans|intent)/[0-9][0-9A-Za-z._-]*\.md",
            "adopt-sdlc/SKILL.md must not emit _CITATION paths",
        )
        rule10_hits = [
            v for v in check(self.root_dir) if "rule 10:" in v and "adopt-sdlc/SKILL.md" in v
        ]
        self.assertEqual(rule10_hits, [], f"Rule 10 cross-reference violations: {rule10_hits!r}")

    def test_bare_roadmap_citations_in_surfaces_and_templates(self):
        """product-owner surfaces and templates use bare 00-ROADMAP.md (no docs/plans/00-ROADMAP.md)."""
        citation_re = re.compile(r"docs/(?:specs|plans|intent)/[0-9][0-9A-Za-z._-]*\.md")
        po_paths = (
            ".agents/agents/product-owner.md",
            ".codex/agents/product-owner.toml",
            ".github/agents/product-owner.agent.md",
        )
        for rel in (*po_paths, "scripts/bootstrap/templates/AGENTS.md", "scripts/bootstrap/templates/README.md"):
            content = self._read(rel)
            self.assertNotIn("docs/plans/00-ROADMAP.md", content, f"{rel} still cites full path")
            self.assertIsNone(
                citation_re.search(content),
                f"{rel} must not contain _CITATION-matching path",
            )
            self.assertIn("00-ROADMAP.md", content, f"{rel} missing bare 00-ROADMAP.md reference")

        for rel in po_paths:
            content = self._read(rel)
            self.assertIn("00-ROADMAP.md (when present)", content, f"{rel} missing description suffix")
            self.assertIn("`00-ROADMAP.md` (when present)", content, f"{rel} missing body suffix")

        agents_tpl = self._read("scripts/bootstrap/templates/AGENTS.md")
        self.assertIn("; milestones in `00-ROADMAP.md` (when present).", agents_tpl)

        readme_tpl = self._read("scripts/bootstrap/templates/README.md")
        self.assertIn("](docs/plans/README.md)", readme_tpl.splitlines()[2])
        self.assertIn("(`00-ROADMAP.md` when present).", readme_tpl)

    def test_polyglot_scaffold_templates(self):
        """Polyglot Makefile, verify.sh, and CI templates exist and honor polyglot contracts."""
        tpl_dir = self.root_dir / "scripts" / "bootstrap" / "templates"
        mk_path = tpl_dir / "Makefile.polyglot"
        vf_path = tpl_dir / "verify.polyglot.sh"
        ci_path = tpl_dir / "sdlc-ci.polyglot.yml"
        for p in (mk_path, vf_path, ci_path):
            self.assertTrue(p.is_file(), f"Missing template {p}")

        mk = mk_path.read_text(encoding="utf-8")
        self.assertIn("export UV_CACHE_DIR ?= $(CURDIR)/.uv_cache", mk)
        for target in (
            "all",
            "help",
            "init",
            "install-hooks",
            "verify",
            "verify-fast",
            "test",
            "lint",
            "format",
            "eval",
            "new-intent",
            "audit",
            "check-bands",
            "doctor",
            "update-sdlc",
            "clean",
        ):
            self.assertRegex(mk, rf"\.PHONY:.*\b{re.escape(target)}\b")
        self.assertIn('[ -d "tests" ]', mk)
        self.assertIn("MYPY_RC", mk)
        self.assertIn("node_modules", mk)
        self.assertIn(".venv", mk)

        vf = vf_path.read_text(encoding="utf-8")
        sh_check = subprocess.run(["bash", "-n", str(vf_path)], capture_output=True, text=True)
        self.assertEqual(sh_check.returncode, 0, sh_check.stderr)
        for token in (
            "UV_CACHE_DIR",
            '[ -d "tests" ]',
            "SDLC_VERIFY_CMD",
            "MYPY_RC",
            "gofmt",
            "go vet",
            "cargo fmt",
            "cargo check",
        ):
            self.assertIn(token, vf)

        with tempfile.TemporaryDirectory(prefix="polyglot_verify_") as td:
            repo = Path(td)
            (repo / ".sdlc" / "scripts").mkdir(parents=True)
            vcopy = repo / ".sdlc" / "scripts" / "verify.sh"
            vcopy.write_text(vf, encoding="utf-8")
            (repo / "Makefile").write_text(
                mk.replace("@SDLC_SCRIPTS_REL@", ".sdlc/scripts")
                .replace("@BOUNDARIES_CFG_REL@", ".sdlc/boundaries.json")
                .replace("@SURFACE_CFG_REL@", ".sdlc/surface.json")
                .replace("@STACK@", "polyglot"),
                encoding="utf-8",
            )
            (repo / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
            (repo / "package.json").write_text('{"scripts": {"test": "vitest"}}\n', encoding="utf-8")
            (repo / ".venv").mkdir()
            (repo / ".venv" / "keep.pyc").write_text("keep", encoding="utf-8")
            (repo / "node_modules").mkdir()
            (repo / "node_modules" / "keep.js").write_text("keep", encoding="utf-8")
            (repo / "src" / "__pycache__").mkdir(parents=True)
            (repo / "src" / "__pycache__" / "drop.pyc").write_text("drop", encoding="utf-8")
            (repo / "src" / "drop.pyc").write_text("drop", encoding="utf-8")
            (repo / ".pytest_cache").mkdir()
            (repo / "dist").mkdir()

            # Even with pyproject.toml present and no tests/ dir, SDLC_VERIFY_CMD runs without pytest collision.
            res = subprocess.run(
                ["bash", str(vcopy)],
                cwd=str(repo),
                env={**os.environ, "SDLC_VERIFY_CMD": "echo custom-polyglot-ok"},
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("custom-polyglot-ok", res.stdout)

            # Without SDLC_VERIFY_CMD, verify.sh skips root pytest (no tests/) and interactive vitest watch mode.
            clean_env = {k: v for k, v in os.environ.items() if k != "CI"}
            res_default = subprocess.run(
                ["bash", str(vcopy)],
                cwd=str(repo),
                env=clean_env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_default.returncode, 0, res_default.stdout + res_default.stderr)
            self.assertIn("No root tests/ directory", res_default.stdout)
            self.assertIn("No non-watch TypeScript test script", res_default.stdout)

            # make test skips root pytest without tests/ and skips interactive vitest watch mode.
            mk_test = subprocess.run(
                ["make", "test"], cwd=str(repo), env=clean_env, capture_output=True, text=True
            )
            self.assertEqual(mk_test.returncode, 0, mk_test.stdout + mk_test.stderr)
            self.assertIn("No root tests/ directory", mk_test.stdout)
            self.assertIn("No non-watch TypeScript test script", mk_test.stdout)

            # make clean preserves .venv, node_modules, and .git while clearing caches.
            (repo / ".git").mkdir()
            (repo / ".git" / "keep.pyc").write_text("keep", encoding="utf-8")
            mk_clean = subprocess.run(["make", "clean"], cwd=str(repo), capture_output=True, text=True)
            self.assertEqual(mk_clean.returncode, 0, mk_clean.stdout + mk_clean.stderr)
            self.assertTrue((repo / ".venv" / "keep.pyc").exists())
            self.assertTrue((repo / "node_modules" / "keep.js").exists())
            self.assertTrue((repo / ".git" / "keep.pyc").exists())
            self.assertFalse((repo / "src" / "__pycache__").exists())
            self.assertFalse((repo / "src" / "drop.pyc").exists())
            self.assertFalse((repo / ".pytest_cache").exists())
            self.assertFalse((repo / "dist").exists())

        ci_text = ci_path.read_text(encoding="utf-8")
        ci = yaml.safe_load(ci_text)
        self.assertIn("docs", ci["jobs"])
        self.assertIn("verify", ci["jobs"])
        self.assertEqual(ci["jobs"]["docs"]["steps"][0]["with"]["fetch-depth"], 0)
        self.assertEqual(ci["jobs"]["verify"]["steps"][0]["with"]["fetch-depth"], 0)
        self.assertIn("docs_files=()", ci_text)
        self.assertIn("GITHUB_BASE_REF", ci_text)
        self.assertIn("GITHUB_EVENT_BEFORE", ci_text)
        self.assertIn("mapfile -d '' docs_files", ci_text)
        uses_list = [s.get("uses") for s in ci["jobs"]["verify"]["steps"] if "uses" in s]
        for action in (
            "actions/checkout@v7",
            "actions/setup-python@v7",
            "astral-sh/setup-uv@v7",
            "actions/setup-node@v7",
            "pnpm/action-setup@v6",
            "actions/setup-go@v7",
            "dtolnay/rust-toolchain@stable",
        ):
            self.assertIn(action, uses_list)
        runs_list = [s.get("run", "") for s in ci["jobs"]["verify"]["steps"] if "run" in s]
        self.assertTrue(any("make verify" in r for r in runs_list))
        self.assertTrue(any("make eval" in r for r in runs_list))


if __name__ == "__main__":
    unittest.main()
