"""
Unit tests for scripts/agent_surfaces.py (v2: spec 2026-12-04-skills-agents-and-taxonomy-v2-design §3.3.H-I).

Covers `sync` (symlinks, copy fallback, placeholder recovery, Codex/Copilot adapters),
the read-only `check` rules 1-11 with passing and failing fixtures, and the canonical
front-matter parser.
"""

import contextlib
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.agent_surfaces import check, main, parse_front_matter, sync

SCRIPT = Path(__file__).resolve().parent.parent.parent / "scripts" / "agent_surfaces.py"

MATRIX = """# Rules

Core rules live here.

## SDLC Trigger Matrix

| Stage | Enters when | Skills fired | Subagent | Deterministic gates |
| :--- | :--- | :--- | :--- | :--- |
| **1. Intent** | New idea | `alpha` | `writer` | `make verify` |
| **2. Review** | Draft ready | `beta`; `alpha` (second pass) | `reader` | Guard blocks `main` |

## Other
"""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _skill(root: Path, name: str, description: str = "Does a thing.") -> None:
    _write(
        root / ".agents" / "skills" / name / "SKILL.md",
        f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n\nBody.\n",
    )


def _agent(root: Path, name: str, tools: str, readonly: str, body: str = "You do work.") -> None:
    _write(
        root / ".agents" / "agents" / f"{name}.md",
        f'---\nname: {name}\ndescription: "Role {name}: does things."\n'
        f"tools: {tools}\nreadonly: {readonly}\n---\n\n{body}\n",
    )


def _valid_repo(root: Path) -> None:
    _write(root / "AGENTS.md", MATRIX)
    _write(root / "CLAUDE.md", "@AGENTS.md\n\n# Claude notes\n")
    _write(
        root / ".claude" / "settings.json",
        '{"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", '
        '"command": "python3 scripts/agent_guard.py"}]}]}}\n',
    )
    _write(
        root / ".agents" / "hooks.json",
        '{"sdlc-safety-guard": {"PreToolUse": [{"matcher": "run_command", "hooks": '
        '[{"type": "command", "command": "python3 ../scripts/agent_guard.py"}]}]}}\n',
    )
    _write(root / "scripts" / "agent_guard.py", "print('{}')\n")
    _skill(root, "alpha")
    _skill(root, "beta")
    _agent(root, "reader", "Read, Grep, Glob, Bash", "true", body="Never edit.\nRun `make verify`.")
    _agent(root, "writer", "Read, Write, Edit", "false")
    sync(root, tools=())


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True)


def _git_init(root: Path) -> None:
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")


def _snapshot(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        if ".git" in dirnames:
            dirnames.remove(".git")
        for name in dirnames + filenames:
            p = Path(dirpath) / name
            rel = p.relative_to(root).as_posix()
            if p.is_symlink():
                out[rel] = "link:" + os.readlink(p)
            elif p.is_file():
                out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


class AgentSurfacesTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="agent_surfaces_test_")
        self.root = Path(self._tmp.name)
        _valid_repo(self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def assertViolation(self, needle: str) -> list[str]:
        violations = check(self.root)
        self.assertTrue(
            any(needle in v for v in violations),
            f"expected a violation containing {needle!r}, got {violations}",
        )
        return violations


class TestValidFixture(AgentSurfacesTestCase):
    def test_valid_repo_has_no_violations(self) -> None:
        self.assertEqual(check(self.root), [])

    def test_sync_creates_relative_symlinks(self) -> None:
        self.assertEqual(os.readlink(self.root / ".claude" / "skills"), "../.agents/skills")
        self.assertEqual(os.readlink(self.root / ".claude" / "agents"), "../.agents/agents")
        self.assertTrue((self.root / ".claude" / "skills" / "alpha" / "SKILL.md").is_file())


class TestRule1LegacySurfaces(AgentSurfacesTestCase):
    def test_each_legacy_surface_is_forbidden(self) -> None:
        legacy = {
            ".gemini/skills/tdd/SKILL.md": ".gemini",
            "GEMINI.md": "GEMINI.md",
            "CODEX.md": "CODEX.md",
            ".cursorrules": ".cursorrules",
            ".cursor/rules/sdlc.mdc": ".cursor/rules/sdlc.mdc",
            ".github/copilot-instructions.md": ".github/copilot-instructions.md",
            "hooks.json": "hooks.json",
            ".claude/commands/verify.md": ".claude/commands",
        }
        for rel, needle in legacy.items():
            with self.subTest(rel=rel):
                _write(self.root / rel, "legacy\n")
                self.assertViolation(needle)
                (self.root / rel).unlink()
                for leftover in (".gemini", ".claude/commands", ".cursor/rules"):
                    if (self.root / leftover).is_dir():
                        import shutil

                        shutil.rmtree(self.root / leftover)
        self.assertEqual(check(self.root), [])

    def test_other_cursor_files_are_allowed(self) -> None:
        _write(self.root / ".cursor" / "mcp.json", "{}\n")
        self.assertEqual(check(self.root), [])


class TestRule2Symlinks(AgentSurfacesTestCase):
    def test_missing_symlink(self) -> None:
        (self.root / ".claude" / "skills").unlink()
        self.assertViolation(".claude/skills")

    def test_wrong_target(self) -> None:
        link = self.root / ".claude" / "agents"
        link.unlink()
        link.symlink_to("../elsewhere")
        self.assertViolation(".claude/agents")

    def test_physical_directory_instead_of_symlink(self) -> None:
        link = self.root / ".claude" / "skills"
        link.unlink()
        link.mkdir()
        self.assertViolation(".claude/skills")

    def test_sync_refuses_to_replace_physical_directory(self) -> None:
        link = self.root / ".claude" / "skills"
        link.unlink()
        _write(link / "custom" / "SKILL.md", "user content\n")
        errors = sync(self.root, tools=())
        self.assertTrue(any(".claude/skills" in e and "ERROR" in e for e in errors), errors)
        self.assertTrue((link / "custom" / "SKILL.md").is_file())

    def test_gitignored_symlink_is_a_violation(self) -> None:
        _git_init(self.root)
        _write(self.root / ".gitignore", ".claude/*\n!.claude/settings.json\n!.claude/skills/\n")
        self.assertViolation("ignored")

    def test_whitelisted_symlink_passes(self) -> None:
        _git_init(self.root)
        _write(
            self.root / ".gitignore",
            ".claude/*\n!.claude/settings.json\n!.claude/skills\n!.claude/agents\n",
        )
        self.assertEqual(check(self.root), [])


class TestRule3Skills(AgentSurfacesTestCase):
    def test_name_mismatch(self) -> None:
        _write(
            self.root / ".agents" / "skills" / "alpha" / "SKILL.md",
            "---\nname: alfa\ndescription: x\n---\n",
        )
        self.assertViolation("alpha")

    def test_empty_description(self) -> None:
        _write(
            self.root / ".agents" / "skills" / "beta" / "SKILL.md",
            "---\nname: beta\ndescription:\n---\n",
        )
        self.assertViolation("description")

    def test_missing_skill_md(self) -> None:
        (self.root / ".agents" / "skills" / "gamma").mkdir()
        self.assertViolation("gamma")


class TestRule4Agents(AgentSurfacesTestCase):
    def test_missing_tools(self) -> None:
        _write(
            self.root / ".agents" / "agents" / "writer.md",
            "---\nname: writer\ndescription: d\nreadonly: false\n---\nBody\n",
        )
        self.assertViolation("tools")

    def test_invalid_readonly(self) -> None:
        _agent(self.root, "writer", "Read", "maybe")
        self.assertViolation("readonly")

    def test_name_must_match_stem(self) -> None:
        _write(
            self.root / ".agents" / "agents" / "writer.md",
            "---\nname: author\ndescription: d\ntools: Read\nreadonly: false\n---\nBody\n",
        )
        self.assertViolation("writer")

    def test_no_front_matter(self) -> None:
        _write(self.root / ".agents" / "agents" / "writer.md", "# Writer\nNo header.\n")
        self.assertViolation("writer")


class TestRule5Adapters(AgentSurfacesTestCase):
    def setUp(self) -> None:
        super().setUp()
        sync(self.root, tools=("codex", "copilot"))

    def test_adapters_generated_and_consistent(self) -> None:
        reader_toml = (self.root / ".codex" / "agents" / "reader.toml").read_text(encoding="utf-8")
        writer_toml = (self.root / ".codex" / "agents" / "writer.toml").read_text(encoding="utf-8")
        self.assertTrue(reader_toml.startswith("# GENERATED by agent_surfaces.py - do not edit\n"))
        self.assertIn('name = "reader"', reader_toml)
        self.assertIn('sandbox_mode = "read-only"', reader_toml)
        self.assertNotIn("sandbox_mode", writer_toml)
        self.assertIn("Run `make verify`.", reader_toml)
        import tomllib

        parsed = tomllib.loads(reader_toml)
        self.assertEqual(parsed["description"], "Role reader: does things.")
        self.assertIn("Never edit.", parsed["developer_instructions"])

        copilot = (self.root / ".github" / "agents" / "reader.agent.md").read_text(encoding="utf-8")
        self.assertTrue(copilot.startswith("---\nname: reader\n"))
        self.assertIn('tools: ["read", "search", "shell"]', copilot)
        self.assertIn("<!-- GENERATED by agent_surfaces.py - do not edit -->", copilot)
        writer = (self.root / ".github" / "agents" / "writer.agent.md").read_text(encoding="utf-8")
        self.assertIn('tools: ["read", "edit"]', writer)
        self.assertEqual(check(self.root), [])

    def test_hand_edited_adapter_drifts(self) -> None:
        path = self.root / ".github" / "agents" / "reader.agent.md"
        path.write_text(path.read_text(encoding="utf-8") + "extra\n", encoding="utf-8")
        violations = self.assertViolation(".github/agents/reader.agent.md")
        self.assertTrue(any("sync" in v for v in violations))

    def test_missing_adapter_file(self) -> None:
        (self.root / ".codex" / "agents" / "writer.toml").unlink()
        self.assertViolation(".codex/agents/writer.toml")

    def test_unmanaged_extra_adapter_file(self) -> None:
        _write(self.root / ".github" / "agents" / "custom.agent.md", "---\nname: custom\n---\n")
        self.assertViolation("custom.agent.md")

    def test_sync_removes_orphaned_generated_adapters(self) -> None:
        (self.root / ".agents" / "agents" / "writer.md").unlink()
        sync(self.root, tools=())
        self.assertFalse((self.root / ".codex" / "agents" / "writer.toml").exists())
        self.assertFalse((self.root / ".github" / "agents" / "writer.agent.md").exists())

    def test_sync_is_idempotent(self) -> None:
        before = _snapshot(self.root)
        actions = sync(self.root, tools=())
        self.assertEqual(_snapshot(self.root), before)
        self.assertEqual([a for a in actions if not a.startswith("ok")], [])

    def test_adapters_only_checked_when_directory_exists(self) -> None:
        import shutil

        shutil.rmtree(self.root / ".codex")
        shutil.rmtree(self.root / ".github")
        self.assertEqual(check(self.root), [])


class TestRule6Wiring(AgentSurfacesTestCase):
    def test_claude_md_must_import_agents_md(self) -> None:
        _write(self.root / "CLAUDE.md", "# Claude\nSee AGENTS.md\n")
        self.assertViolation("@AGENTS.md")

    def test_claude_settings_must_reference_guard(self) -> None:
        _write(self.root / ".claude" / "settings.json", '{"hooks": {}}\n')
        self.assertViolation(".claude/settings.json")

    def test_antigravity_hooks_must_reference_guard(self) -> None:
        (self.root / ".agents" / "hooks.json").unlink()
        self.assertViolation(".agents/hooks.json")

    def test_invalid_json_hooks(self) -> None:
        _write(self.root / ".agents" / "hooks.json", "{not json agent_guard.py\n")
        self.assertViolation(".agents/hooks.json")

    def test_hook_script_paths_must_resolve_from_hook_working_directory(self) -> None:
        """Antigravity runs hooks with cwd = .agents/; Claude Code expands $CLAUDE_PROJECT_DIR."""
        _write(self.root / "scripts" / "agent_guard.py", "print('{}')\n")
        _write(
            self.root / ".agents" / "hooks.json",
            '{"g": {"PreToolUse": [{"matcher": "run_command", "hooks": '
            '[{"command": "python3 ./scripts/agent_guard.py"}]}]}}\n',
        )
        self.assertViolation("../scripts/agent_guard.py")
        _write(
            self.root / ".agents" / "hooks.json",
            '{"g": {"PreToolUse": [{"matcher": "run_command", "hooks": '
            '[{"command": "python3 ../scripts/agent_guard.py"}]}]}}\n',
        )
        _write(
            self.root / ".claude" / "settings.json",
            '{"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", '
            '"command": "python3 \\"$CLAUDE_PROJECT_DIR/scripts/agent_guard.py\\""}]}]}}\n',
        )
        self.assertEqual(check(self.root), [])
        _write(
            self.root / ".claude" / "settings.json",
            '{"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", '
            '"command": "python3 \\"$CLAUDE_PROJECT_DIR/missing/agent_guard.py\\""}]}]}}\n',
        )
        self.assertViolation(".claude/settings.json")


class TestRule7Matrix(AgentSurfacesTestCase):
    def test_missing_matrix_section(self) -> None:
        _write(self.root / "AGENTS.md", "# Rules\n")
        self.assertViolation("SDLC Trigger Matrix")

    def test_orphan_skill_not_in_matrix(self) -> None:
        _skill(self.root, "gamma")
        self.assertViolation("gamma")

    def test_orphan_agent_not_in_matrix(self) -> None:
        _agent(self.root, "auditor", "Read", "true")
        self.assertViolation("auditor")

    def test_unknown_skill_in_matrix(self) -> None:
        _write(self.root / "AGENTS.md", MATRIX.replace("`beta`;", "`beta`; `ghost`;"))
        self.assertViolation("ghost")

    def test_backticks_outside_skill_and_subagent_columns_are_ignored(self) -> None:
        text = MATRIX.replace("`make verify`", "`make verify` `tdd` `verifier`")
        _write(self.root / "AGENTS.md", text)
        self.assertEqual(check(self.root), [])


class TestRule8LegacyTokens(AgentSurfacesTestCase):
    def setUp(self) -> None:
        super().setUp()
        _git_init(self.root)
        _write(
            self.root / ".gitignore",
            ".claude/*\n!.claude/settings.json\n!.claude/skills\n!.claude/agents\n",
        )

    def _track(self, rel: str, text: str) -> None:
        _write(self.root / rel, text)
        _git(self.root, "add", "--", rel)

    def test_token_in_tracked_live_doc(self) -> None:
        self._track("README.md", "# Demo\n\nSkills live in `.gemini/skills/`.\n")
        self.assertViolation("README.md:3")

    def test_each_token_detected(self) -> None:
        tokens = [
            ".gemini/",
            "GEMINI.md",
            "CODEX.md",
            ".cursorrules",
            "copilot-instructions",
            ".claude/commands",
            "Gemini CLI",
        ]
        for token in tokens:
            with self.subTest(token=token):
                self._track("NOTES.md", f"mentions {token}\n")
                self.assertViolation("NOTES.md:1")

    def test_historical_records_are_allowlisted(self) -> None:
        for rel in (
            "docs/specs/2026-01-01-old-design.md",
            "docs/plans/2026-01-01-old-plan.md",
            "docs/intent/2026-01-01-old-intent.md",
            "docs/INDEX.md",
            "bootstrap.sh",
            "scripts/bootstrap.sh",
            "scripts/build_bootstrap.py",
            "scripts/bootstrap/template.sh",
            "scripts/agent_surfaces.py",
            ".sdlc/scripts/agent_surfaces.py",
            "tests/unit/test_agent_surfaces.py",
            "tests/unit/test_multi_tool_directives.py",
            "tests/integration/test_bootstrap_e2e.py",
        ):
            self._track(rel, "old GEMINI.md reference\n")
        self.assertEqual(check(self.root), [])

    def test_directory_readmes_are_not_allowlisted(self) -> None:
        self._track("docs/specs/README.md", "Run `.gemini/skills/adversarial-review`\n")
        self.assertViolation("docs/specs/README.md:1")

    def test_untracked_files_are_not_scanned(self) -> None:
        _write(self.root / "scratch.md", "GEMINI.md\n")
        self.assertEqual(check(self.root), [])

    def test_not_run_outside_git(self) -> None:
        import shutil

        shutil.rmtree(self.root / ".git")
        _write(self.root / "README.md", "GEMINI.md\n")
        self.assertEqual(check(self.root), [])


class TestRule9Links(AgentSurfacesTestCase):
    def test_rule9_broken_relative_link(self) -> None:
        _write(self.root / "AGENTS.md", MATRIX.replace("`beta`;", "`beta`; `tdd`;"))
        _write(
            self.root / ".agents" / "skills" / "tdd" / "SKILL.md",
            "---\nname: tdd\ndescription: Test skill.\n---\n\n"
            "See [tests.md](test.md).\n\n"
            "## Do NOT use when\n- Not needed.\n\n"
            "## Output checklist\n- [ ] Checked.\n",
        )
        violations = self.assertViolation("rule 9: .agents/skills/tdd/SKILL.md:6: broken link `test.md`")
        self.assertEqual(len(violations), 1, violations)

        # Fragment-stripped target must also resolve when target file exists, and fail when absent.
        _write(self.root / ".agents" / "skills" / "tdd" / "tests.md", "# Tests\n")
        _write(
            self.root / ".agents" / "skills" / "tdd" / "SKILL.md",
            "---\nname: tdd\ndescription: Test skill.\n---\n\n"
            "See [tests.md](tests.md#good).\n\n"
            "## Do NOT use when\n- Not needed.\n\n"
            "## Output checklist\n- [ ] Checked.\n",
        )
        self.assertEqual(check(self.root), [])

        _write(self.root / "DSH.md", "# DSH\n\nBroken [doc](missing.md#top).\n")
        self.assertViolation("rule 9: DSH.md:3: broken link `missing.md#top`")

    def test_rule9_ignores_urls_anchors_fences_and_inline_code(self) -> None:
        _write(self.root / ".agents" / "skills" / "alpha" / "existing.md", "# Existing\n")
        _write(
            self.root / ".agents" / "skills" / "alpha" / "SKILL.md",
            "---\nname: alpha\ndescription: Does a thing.\n---\n\n"
            "[web](https://example.com) [http](http://example.com) "
            "[mail](mailto:a@example.com) [sec](#local)\n"
            "Inline `[tests.md](test.md)` and double `` `[bad](nope.md)` ``.\n"
            'Valid [ok](existing.md#anchor "Title").\n\n'
            "```markdown\n"
            "[fenced](missing-inside-fence.md)\n"
            "Use the `ghost` skill and `phantom` subagent.\n"
            "```\n",
        )
        self.assertEqual(check(self.root), [])


class TestRule10CrossReferences(AgentSurfacesTestCase):
    def test_rule10_unknown_skill_and_subagent_refs(self) -> None:
        _write(self.root / "AGENTS.md", MATRIX + "\nRun the `bugfix` skill.\n")
        self.assertViolation("rule 10: AGENTS.md:14: unknown skill `bugfix`")

        _write(self.root / "AGENTS.md", MATRIX)
        _agent(
            self.root,
            "reader",
            "Read, Grep, Glob, Bash",
            "true",
            body="Ask the `reviewer` subagent.\n",
        )
        self.assertViolation("rule 10: .agents/agents/reader.md:8: unknown subagent `reviewer`")

        _agent(self.root, "reader", "Read, Grep, Glob, Bash", "true", body="Never edit.\n")
        _write(self.root / "AGENTS.md", MATRIX + "\nRun `/drift-reprt`.\n")
        self.assertViolation("rule 10: AGENTS.md:14: unknown skill `drift-reprt`")

        # Slash command rule applies to AGENTS.md only.
        _write(self.root / "AGENTS.md", MATRIX)
        _write(
            self.root / ".agents" / "skills" / "alpha" / "SKILL.md",
            "---\nname: alpha\ndescription: Does a thing.\n---\n\nSee `/drift-reprt`.\n",
        )
        self.assertEqual(check(self.root), [])

    def test_rule10_companion_skills_and_plugin_slash_commands_pass(self) -> None:
        _write(
            self.root / "AGENTS.md",
            MATRIX
            + "\nUse `brainstorming` skill, `writing-plans` skill, "
            "`test-driven-development` skill, `alpha` skill, `reader` subagent.\n"
            "Run `/alpha` or `/egm:egm-review` or `/egm:egm-brainstorm`.\n"
            "Plural `not-a-skill` skills should not trigger.\n",
        )
        _write(
            self.root / ".agents" / "skills" / "alpha" / "SKILL.md",
            "---\nname: alpha\ndescription: Does a thing.\n---\n\n"
            "Delegates to `finishing-a-development-branch` skill and `writer` subagent.\n",
        )
        self.assertEqual(check(self.root), [])


class TestRule11BudgetsAndSections(AgentSurfacesTestCase):
    def _add_tdd(self, body: str, description: str = "Test skill.") -> None:
        _write(self.root / "AGENTS.md", MATRIX.replace("`beta`;", "`beta`; `tdd`;"))
        _write(
            self.root / ".agents" / "skills" / "tdd" / "SKILL.md",
            f"---\nname: tdd\ndescription: {description}\n---\n\n{body}\n",
        )

    def test_rule11_catalog_skill_missing_sections(self) -> None:
        self._add_tdd("## Output checklist\n- [ ] Green.\n")
        self.assertViolation("rule 11: skill `tdd` is missing the `## Do NOT use when` section")

        self._add_tdd("## Do NOT use when\n- Not needed.\n")
        self.assertViolation("rule 11: skill `tdd` is missing the `## Output checklist` section")

        self._add_tdd("## Do NOT use when\n\nNo bullets here.\n\n## Output checklist\n- [ ] Ok.\n")
        violations = self.assertViolation("rule 11:")
        self.assertTrue(
            any("tdd" in v and "## Do NOT use when" in v for v in violations),
            violations,
        )

        self._add_tdd("## Do NOT use when\n- Not needed.\n\n## Output checklist\n- [ ] Green.\n")
        self.assertEqual(check(self.root), [])

    def test_rule11_budgets(self) -> None:
        valid_sections = "## Do NOT use when\n- Skip.\n\n## Output checklist\n- [ ] Done.\n"

        def _pad_to_words(prefix: str, target_words: int) -> str:
            need = target_words - len(prefix.split())
            self.assertGreaterEqual(need, 0)
            return prefix + ("word " * need).strip() + "\n"

        import shutil

        def _reset_catalog_fixtures() -> None:
            shutil.rmtree(self.root / ".agents" / "skills" / "tdd", ignore_errors=True)
            v = self.root / ".agents" / "agents" / "verifier.md"
            if v.exists():
                v.unlink()
            _write(self.root / "AGENTS.md", MATRIX)

        with self.subTest(case="skill_601_words"):
            _reset_catalog_fixtures()
            header = "---\nname: tdd\ndescription: Short.\n---\n\n"
            body_base = valid_sections
            ok_text = _pad_to_words(header + body_base, 600)
            _write(self.root / "AGENTS.md", MATRIX.replace("`beta`;", "`beta`; `tdd`;"))
            _write(self.root / ".agents" / "skills" / "tdd" / "SKILL.md", ok_text)
            self.assertEqual(check(self.root), [])

            over_text = _pad_to_words(header + body_base, 601)
            _write(self.root / ".agents" / "skills" / "tdd" / "SKILL.md", over_text)
            self.assertViolation("rule 11: skill `tdd` has 601 words (cap 600)")

        with self.subTest(case="skill_description_1025_chars"):
            _reset_catalog_fixtures()
            # Quotes add 2 raw characters, so decoded value length of 1024 must pass.
            self._add_tdd(valid_sections, description='"' + ("a" * 1024) + '"')
            self.assertEqual(check(self.root), [])

            self._add_tdd(valid_sections, description='"' + ("a" * 1025) + '"')
            self.assertViolation("rule 11: skill `tdd` description has 1025 characters (cap 1024)")

        with self.subTest(case="agent_601_words"):
            _reset_catalog_fixtures()
            _write(
                self.root / "AGENTS.md",
                MATRIX.replace("`reader`", "`reader`; `verifier`"),
            )
            prefix = (
                '---\nname: verifier\ndescription: "Checks."\n'
                "tools: Read\nreadonly: true\n---\n\n"
            )
            _write(self.root / ".agents" / "agents" / "verifier.md", _pad_to_words(prefix, 600))
            self.assertEqual(check(self.root), [])

            _write(self.root / ".agents" / "agents" / "verifier.md", _pad_to_words(prefix, 601))
            self.assertViolation("rule 11: subagent `verifier` has 601 words (cap 600)")

        with self.subTest(case="agent_description_1025_chars"):
            _reset_catalog_fixtures()
            _write(
                self.root / "AGENTS.md",
                MATRIX.replace("`reader`", "`reader`; `verifier`"),
            )
            _write(
                self.root / ".agents" / "agents" / "verifier.md",
                f'---\nname: verifier\ndescription: "{"b" * 1024}"\n'
                "tools: Read\nreadonly: true\n---\n\nShort.\n",
            )
            self.assertEqual(check(self.root), [])

            _write(
                self.root / ".agents" / "agents" / "verifier.md",
                f'---\nname: verifier\ndescription: "{"b" * 1025}"\n'
                "tools: Read\nreadonly: true\n---\n\nShort.\n",
            )
            self.assertViolation(
                "rule 11: subagent `verifier` description has 1025 characters (cap 1024)"
            )

        with self.subTest(case="support_file_1201_words"):
            _reset_catalog_fixtures()
            self._add_tdd(valid_sections)
            _write(
                self.root / ".agents" / "skills" / "tdd" / "tests.md",
                _pad_to_words("# Tests\n\n", 1200),
            )
            self.assertEqual(check(self.root), [])

            _write(
                self.root / ".agents" / "skills" / "tdd" / "tests.md",
                _pad_to_words("# Tests\n\n", 1201),
            )
            self.assertViolation("rule 11: .agents/skills/tdd/tests.md has 1201 words (cap 1200)")

    def test_rule11_custom_skill_reports_notes_only(self) -> None:
        _write(self.root / "AGENTS.md", MATRIX.replace("`beta`;", "`beta`; `team-style`;"))
        header = "---\nname: team-style\ndescription: Custom style.\n---\n\n"
        need = 700 - len(header.split())
        _write(
            self.root / ".agents" / "skills" / "team-style" / "SKILL.md",
            header + ("word " * need).strip() + "\n",
        )
        self.assertEqual(check(self.root), [])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["check", "--root", str(self.root)])
        out = buf.getvalue()
        self.assertEqual(rc, 0, out)
        self.assertIn(
            "note: rule 11: skill `team-style` is missing the `## Do NOT use when` section",
            out,
        )
        self.assertIn(
            "note: rule 11: skill `team-style` is missing the `## Output checklist` section",
            out,
        )
        self.assertIn("note: rule 11: skill `team-style` has 700 words (cap 600)", out)
        self.assertIn("agent-surfaces: consistent", out)


class TestCopyFallbackAndParser(AgentSurfacesTestCase):
    def test_sync_falls_back_to_copy_when_symlink_fails(self) -> None:
        (self.root / ".claude" / "skills").unlink()
        (self.root / ".claude" / "agents").unlink()

        with mock.patch.object(Path, "symlink_to", side_effect=OSError("symlinks disabled")):
            actions = sync(self.root, tools=())

        self.assertIn("copied  .claude/skills <- .agents/skills (symlinks unavailable)", actions)
        self.assertIn("copied  .claude/agents <- .agents/agents (symlinks unavailable)", actions)
        skills_dir = self.root / ".claude" / "skills"
        self.assertTrue(skills_dir.is_dir())
        self.assertFalse(skills_dir.is_symlink())
        self.assertEqual(
            (skills_dir / ".agent-surfaces-copy").read_text(encoding="utf-8"),
            "GENERATED by agent_surfaces.py sync --copy; do not edit or commit. Source: ../.agents/skills\n",
        )
        self.assertTrue((skills_dir / "alpha" / "SKILL.md").is_file())

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["check", "--root", str(self.root)])
        out = buf.getvalue()
        self.assertEqual(rc, 0, out)
        self.assertIn("note: rule 2: `.claude/skills` is a local copy; never commit it", out)
        self.assertIn("note: rule 2: `.claude/agents` is a local copy; never commit it", out)
        self.assertIn("agent-surfaces: consistent", out)

    def test_sync_copy_flag_forces_copy_and_rebuilds_drift(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["sync", "--copy", "--root", str(self.root)])
        out = buf.getvalue()
        self.assertEqual(rc, 0, out)
        self.assertIn("copied  .claude/skills <- .agents/skills (forced)", out)
        self.assertIn("copied  .claude/agents <- .agents/agents (forced)", out)

        skills_dir = self.root / ".claude" / "skills"
        self.assertTrue(skills_dir.is_dir())
        self.assertFalse(skills_dir.is_symlink())
        self.assertTrue((skills_dir / ".agent-surfaces-copy").is_file())

        # Introduce drift and extra file; --copy rebuilds cleanly.
        _write(skills_dir / "alpha" / "SKILL.md", "drifted\n")
        _write(skills_dir / "extra.md", "orphan\n")
        rc = main(["sync", "--copy", "--root", str(self.root)])
        self.assertEqual(rc, 0)
        self.assertEqual(
            (skills_dir / "alpha" / "SKILL.md").read_text(encoding="utf-8"),
            (self.root / ".agents" / "skills" / "alpha" / "SKILL.md").read_text(encoding="utf-8"),
        )
        self.assertFalse((skills_dir / "extra.md").exists())

        # Unmarked physical dir is still refused even under --copy.
        import shutil

        shutil.rmtree(self.root / ".claude" / "agents")
        _write(self.root / ".claude" / "agents" / "custom.md", "keep me\n")
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc2 = main(["sync", "--copy", "--root", str(self.root)])
        self.assertEqual(rc2, 1)
        self.assertIn("ERROR", buf2.getvalue())
        self.assertEqual(
            (self.root / ".claude" / "agents" / "custom.md").read_text(encoding="utf-8"),
            "keep me\n",
        )

    def test_check_copy_mode_parity_and_drift(self) -> None:
        _git_init(self.root)
        _write(self.root / ".gitignore", ".claude/*\n!.claude/settings.json\n")
        self.assertEqual(main(["sync", "--copy", "--root", str(self.root)]), 0)
        # .gitignore check is skipped in copy mode.
        self.assertEqual(check(self.root), [])

        drifted = self.root / ".claude" / "skills" / "alpha" / "SKILL.md"
        drifted.write_text("drifted\n", encoding="utf-8")
        self.assertViolation(
            "rule 2: `.claude/skills` copy drifted from .agents/skills; run agent_surfaces.py sync --copy"
        )

        # Missing file in copy also counts as drift.
        self.assertEqual(main(["sync", "--copy", "--root", str(self.root)]), 0)
        (self.root / ".claude" / "skills" / "beta" / "SKILL.md").unlink()
        self.assertViolation(
            "rule 2: `.claude/skills` copy drifted from .agents/skills; run agent_surfaces.py sync --copy"
        )

    def test_sync_never_deletes_unmarked_physical_dir(self) -> None:
        link = self.root / ".claude" / "skills"
        link.unlink()
        _write(link / "custom" / "SKILL.md", "user content\n")
        actions = sync(self.root, tools=())
        self.assertTrue(any(".claude/skills" in a and a.startswith("ERROR") for a in actions), actions)
        self.assertEqual((link / "custom" / "SKILL.md").read_text(encoding="utf-8"), "user content\n")

    def test_placeholder_file_detected_and_replaced(self) -> None:
        (self.root / ".claude" / "skills").unlink()
        (self.root / ".claude" / "agents").unlink()
        _write(self.root / ".claude" / "skills", "../.agents/skills")
        _write(self.root / ".claude" / "agents", "../.agents/agents\n")

        violations = check(self.root)
        self.assertIn(
            "rule 2: `.claude/skills` is a symlink placeholder file (core.symlinks=false); "
            "run agent_surfaces.py sync",
            violations,
        )
        self.assertIn(
            "rule 2: `.claude/agents` is a symlink placeholder file (core.symlinks=false); "
            "run agent_surfaces.py sync",
            violations,
        )

        sync(self.root, tools=())
        self.assertEqual(os.readlink(self.root / ".claude" / "skills"), "../.agents/skills")
        self.assertEqual(os.readlink(self.root / ".claude" / "agents"), "../.agents/agents")
        self.assertEqual(check(self.root), [])

        # Also replaces placeholder with copy when symlinks fail.
        (self.root / ".claude" / "skills").unlink()
        _write(self.root / ".claude" / "skills", "../.agents/skills")
        with mock.patch.object(Path, "symlink_to", side_effect=OSError("no symlinks")):
            actions = sync(self.root, tools=())
        self.assertIn("copied  .claude/skills <- .agents/skills (symlinks unavailable)", actions)
        self.assertTrue((self.root / ".claude" / "skills" / ".agent-surfaces-copy").is_file())
        self.assertEqual(check(self.root), [])

    def test_copy_mode_sets_skip_worktree_and_exclude(self) -> None:
        _git_init(self.root)
        _write(
            self.root / ".gitignore",
            ".claude/*\n!.claude/settings.json\n!.claude/skills\n!.claude/agents\n",
        )
        _git(self.root, "add", ".")
        _git(self.root, "commit", "-m", "init")

        self.assertEqual(main(["sync", "--copy", "--root", str(self.root)]), 0)
        ls_out = _git(self.root, "ls-files", "-v", "--", ".claude/skills", ".claude/agents").stdout
        lines = sorted(ls_out.splitlines())
        self.assertEqual(lines, ["S .claude/agents", "S .claude/skills"])

        exclude_text = (self.root / ".git" / "info" / "exclude").read_text(encoding="utf-8")
        self.assertIn("/.claude/skills/", exclude_text.splitlines())
        self.assertIn("/.claude/agents/", exclude_text.splitlines())
        self.assertEqual(_git(self.root, "status", "--porcelain").stdout, "")

        # Running twice does not duplicate exclude entries.
        self.assertEqual(main(["sync", "--copy", "--root", str(self.root)]), 0)
        exclude_lines = (
            (self.root / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines()
        )
        self.assertEqual(exclude_lines.count("/.claude/skills/"), 1)
        self.assertEqual(exclude_lines.count("/.claude/agents/"), 1)

    def test_parse_front_matter_crlf_and_quotes(self) -> None:
        crlf_doc = "---\r\nstatus: \"draft\"\r\nnote: 'draft' # comment\r\n---\r\n\r\nBody\r\n"
        fields, body = parse_front_matter(crlf_doc)
        self.assertEqual(fields, {"status": "draft", "note": "draft"})
        self.assertEqual(body, "Body")

        bom_cr = "\ufeff---\rname: C#\rdesc: 'it''s \"fine\"'\resc: \"a \\\"b\\\"\"\r---\r\rHi"
        fields2, body2 = parse_front_matter(bom_cr)
        self.assertEqual(
            fields2,
            {"name": "C#", "desc": "it's \"fine\"", "esc": 'a "b"'},
        )
        self.assertEqual(body2, "Hi")

    def test_help_and_docstring_cover_copy_and_rules_9_to_11(self) -> None:
        doc = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("--copy", doc)
        self.assertIn("rules 1-11", doc)
        res_sync = subprocess.run(
            [sys.executable, str(SCRIPT), "sync", "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_sync.returncode, 0)
        self.assertIn("--copy", res_sync.stdout)
        res_top = subprocess.run(
            [sys.executable, str(SCRIPT), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_top.returncode, 0)
        self.assertIn("9-11", res_top.stdout + res_top.stderr)


class TestCheckIsReadOnly(AgentSurfacesTestCase):
    def test_check_never_writes(self) -> None:
        (self.root / ".claude" / "skills").unlink()
        _write(self.root / "GEMINI.md", "legacy\n")
        before = _snapshot(self.root)
        self.assertNotEqual(check(self.root), [])
        self.assertEqual(_snapshot(self.root), before)


class TestCli(AgentSurfacesTestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args, "--root", str(self.root)],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_check_clean_exits_zero(self) -> None:
        res = self._run("check")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_check_violation_exits_one(self) -> None:
        _write(self.root / "CODEX.md", "legacy\n")
        res = self._run("check")
        self.assertEqual(res.returncode, 1)
        self.assertIn("CODEX.md", res.stdout)

    def test_sync_cli_with_tools(self) -> None:
        res = self._run("sync", "--tools", "codex,copilot")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertTrue((self.root / ".codex" / "agents" / "reader.toml").is_file())
        self.assertTrue((self.root / ".github" / "agents" / "writer.agent.md").is_file())


if __name__ == "__main__":
    unittest.main()
