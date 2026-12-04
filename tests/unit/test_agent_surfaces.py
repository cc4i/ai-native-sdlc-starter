"""
Unit tests for scripts/agent_surfaces.py (spec 2026-12-03-unify-agent-surfaces §3.8).

Covers `sync` (symlinks + generated Codex/Copilot subagent adapters) and the read-only
`check` rules 1-8 with passing and failing fixtures.
"""

import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.agent_surfaces import check, sync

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
