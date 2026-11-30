"""
Bidirectional unit tests for dual-harness PreToolUse guard (scripts/agent_guard.py).
Tests both MUST-BLOCK violations and neighboring MUST-ALLOW inputs across
Antigravity/Jetski (toolCall JSON) and Claude Code (tool_name/tool_input exit 2).
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.agent_guard import evaluate_payload, evaluate_pre_tool_use, evaluate_stop

GUARD_SCRIPT = Path(__file__).resolve().parent.parent.parent / "scripts" / "agent_guard.py"


def _init_git_repo(root: Path, branch: str = "feat/test-branch") -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
    (root / "README.md").write_text("# Demo\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=root, check=True, capture_output=True)
    if branch != "main":
        subprocess.run(["git", "checkout", "-b", branch], cwd=root, check=True, capture_output=True)


def _run_guard_cli(payload_str: str, repo_root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(repo_root)],
        input=payload_str,
        text=True,
        capture_output=True,
    )


class TestAgentGuard(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="agent_guard_test_")
        self.repo = Path(self._tmp.name)
        _init_git_repo(self.repo, branch="feat/test-branch")

    def tearDown(self):
        self._tmp.cleanup()

    def test_allow_safe_command(self):
        payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": "make verify"}}}
        res = evaluate_pre_tool_use(payload, repo_root=self.repo)
        self.assertEqual(res["decision"], "allow")

    def test_deny_git_add_all_and_variants(self):
        for cmd in (
            "git add -A",
            "git add .",
            "git add -u",
            "git add --all",
            "git add --update",
            "git add -A&&echo ok",
            "git add .;",
        ):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            res = evaluate_pre_tool_use(payload, repo_root=self.repo)
            self.assertEqual(res["decision"], "deny", f"Expected deny for: {cmd}")

    def test_allow_explicit_staging_and_double_dash(self):
        for cmd in (
            "git add src/cli.py tests/unit/test_cli.py",
            "git add -- src/cli.py",
            'git commit -m "document why git add -A is forbidden"',
        ):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            res = evaluate_pre_tool_use(payload, repo_root=self.repo)
            self.assertEqual(res["decision"], "allow", f"Expected allow for: {cmd}")

    def test_deny_git_commit_all_including_bundled_flags(self):
        for cmd in (
            "git commit -am 'quick fix'",
            'git commit -am"quick fix"',
            "git commit -a -m 'fix'",
            "git commit --all -m 'fix'",
            "git commit -va -m 'fix'",
        ):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            res = evaluate_pre_tool_use(payload, repo_root=self.repo)
            self.assertEqual(res["decision"], "deny", f"Expected deny for: {cmd}")

    def test_allow_commit_amend_author_and_heredoc_mentioning_flags(self):
        for cmd in (
            "git commit --amend --no-edit",
            'git commit --author="Dev <dev@example.com>" -m "msg"',
            "git commit -m 'title'\n# note discussing -am and git add -A",
        ):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            res = evaluate_pre_tool_use(payload, repo_root=self.repo)
            self.assertEqual(res["decision"], "allow", f"Expected allow for: {cmd}")

    def test_block_direct_commit_and_push_on_main(self):
        main_repo = self.repo / "main_checkout"
        main_repo.mkdir()
        _init_git_repo(main_repo, branch="main")

        for cmd in ("git commit -m 'direct'", "git push origin main", "git push"):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            res = evaluate_pre_tool_use(payload, repo_root=main_repo)
            self.assertEqual(res["decision"], "deny", f"Expected deny on main for: {cmd}")

        # Pushing a refspec targeting main from a feature branch is also blocked
        refspec_payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git push origin feat/test-branch:main"},
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(refspec_payload, repo_root=self.repo)["decision"], "deny"
        )

        # Pushing feature branch from feature branch is allowed
        ok_push = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git push -u origin feat/test-branch"},
            }
        }
        self.assertEqual(evaluate_pre_tool_use(ok_push, repo_root=self.repo)["decision"], "allow")

    def test_block_pr_merge_squash_and_rebase_allow_merge_commit(self):
        for cmd in ("gh pr merge --squash", "gh pr merge 42 --rebase", "gh pr merge --auto --squash"):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            res = evaluate_pre_tool_use(payload, repo_root=self.repo)
            self.assertEqual(res["decision"], "deny", f"Expected deny for: {cmd}")

        for cmd in (
            "gh pr merge --merge",
            "gh pr merge 42 --merge",
            'git commit -m "ban gh pr merge --squash in docs"',
        ):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            res = evaluate_pre_tool_use(payload, repo_root=self.repo)
            self.assertEqual(res["decision"], "allow", f"Expected allow for: {cmd}")

    def test_hard_pause_plan_creation_and_code_edit_gates(self):
        plans_dir = self.repo / "docs" / "plans"
        plans_dir.mkdir(parents=True)
        new_plan = plans_dir / "2026-11-30-demo-phase-1.md"

        # 1. Creating a brand-new plan with non-draft status is blocked
        bad_new_plan = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": str(new_plan),
                    "Content": "---\nslug: demo\nkind: plan\nstatus: in-progress\n---\n",
                },
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(bad_new_plan, repo_root=self.repo)["decision"], "deny"
        )

        # Creating a brand-new plan with status: draft is allowed
        good_new_plan = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": str(new_plan),
                    "Content": "---\nslug: demo\nkind: plan\nstatus: draft\n---\n",
                },
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(good_new_plan, repo_root=self.repo)["decision"], "allow"
        )
        new_plan.write_text("---\nslug: demo\nkind: plan\nstatus: draft\n---\n", encoding="utf-8")

        # 2. Editing src/ while a draft plan sits in docs/plans/ is blocked
        src_edit = {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(self.repo / "src" / "app.py"), "Content": "x = 1\n"},
            }
        }
        self.assertEqual(evaluate_pre_tool_use(src_edit, repo_root=self.repo)["decision"], "deny")

        # Editing docs/specs/ while a draft plan exists is still allowed
        spec_edit = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": str(self.repo / "docs" / "specs" / "2026-11-30-demo-design.md"),
                    "Content": "---\nslug: demo\nkind: spec\nstatus: draft\n---\n",
                },
            }
        }
        self.assertEqual(evaluate_pre_tool_use(spec_edit, repo_root=self.repo)["decision"], "allow")

        # 3. Flipping plan to shipped (no active approved/in-progress plan) blocks src/ edits
        new_plan.write_text("---\nslug: demo\nkind: plan\nstatus: shipped\n---\n", encoding="utf-8")
        self.assertEqual(evaluate_pre_tool_use(src_edit, repo_root=self.repo)["decision"], "deny")

        # 4. Flipping plan to in-progress unlocks src/ edits
        new_plan.write_text(
            "---\nslug: demo\nkind: plan\nstatus: in-progress\n---\n", encoding="utf-8"
        )
        self.assertEqual(evaluate_pre_tool_use(src_edit, repo_root=self.repo)["decision"], "allow")

    def test_protected_paths_and_screenshot_containment(self):
        (self.repo / "sdlc-guard.json").write_text(
            json.dumps(
                {
                    "protected_paths": ["tests/conftest.py"],
                    "screenshot_dir": ".playwright-mcp/",
                }
            ),
            encoding="utf-8",
        )
        protected_edit = {
            "toolCall": {
                "name": "edit_file",
                "args": {
                    "Path": str(self.repo / "tests" / "conftest.py"),
                    "Target": "a",
                    "Replacement": "b",
                },
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(protected_edit, repo_root=self.repo)["decision"], "deny"
        )

        stray_img = {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(self.repo / "screenshot.png"), "Content": "png"},
            }
        }
        self.assertEqual(evaluate_pre_tool_use(stray_img, repo_root=self.repo)["decision"], "deny")

        ok_img = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": str(self.repo / ".playwright-mcp" / "screenshot.png"),
                    "Content": "png",
                },
            }
        }
        self.assertEqual(evaluate_pre_tool_use(ok_img, repo_root=self.repo)["decision"], "allow")

    def test_opt_in_style_rules_disabled_by_default_and_enforced_when_enabled(self):
        em_edit = {
            "toolCall": {
                "name": "edit_file",
                "args": {
                    "Path": str(self.repo / "docs" / "notes.md"),
                    "Target": "hello",
                    "Replacement": "hello — world",
                },
            }
        }
        self.assertEqual(evaluate_pre_tool_use(em_edit, repo_root=self.repo)["decision"], "allow")

        (self.repo / "sdlc-guard.json").write_text(
            json.dumps({"forbid_em_dash": True, "forbid_coauthored_by": True}), encoding="utf-8"
        )
        self.assertEqual(evaluate_pre_tool_use(em_edit, repo_root=self.repo)["decision"], "deny")

        # Editing text that already had an em dash without adding a new one is allowed
        preserve_em = {
            "toolCall": {
                "name": "edit_file",
                "args": {
                    "Path": str(self.repo / "docs" / "notes.md"),
                    "Target": "old — text",
                    "Replacement": "new — text",
                },
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(preserve_em, repo_root=self.repo)["decision"], "allow"
        )

        coauthor_cmd = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git commit -m 'msg\n\nCo-Authored-By: Bot <b@x.com>'"},
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(coauthor_cmd, repo_root=self.repo)["decision"], "deny"
        )

    def test_claude_code_cli_contract_exit_2_on_deny_exit_0_on_allow(self):
        deny_payload = json.dumps(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": "git add -A"},
            }
        )
        res_deny = _run_guard_cli(deny_payload, self.repo)
        self.assertEqual(res_deny.returncode, 2)
        self.assertIn("git add", res_deny.stderr)

        allow_payload = json.dumps(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": "git add -- README.md"},
            }
        )
        res_allow = _run_guard_cli(allow_payload, self.repo)
        self.assertEqual(res_allow.returncode, 0)

    def test_antigravity_cli_contract_and_fail_open_on_garbage_json(self):
        agy_deny = json.dumps(
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "git add ."}}}
        )
        res = _run_guard_cli(agy_deny, self.repo)
        self.assertEqual(res.returncode, 0)
        self.assertEqual(json.loads(res.stdout)["decision"], "deny")

        bad = _run_guard_cli("{not-json", self.repo)
        self.assertEqual(bad.returncode, 0)

    def test_claude_write_and_edit_payloads_evaluated(self):
        plans_dir = self.repo / "docs" / "plans"
        plans_dir.mkdir(parents=True)
        (plans_dir / "2026-11-30-a-phase-1.md").write_text(
            "---\nslug: a\nkind: plan\nstatus: draft\n---\n", encoding="utf-8"
        )
        claude_write = {
            "tool_name": "Write",
            "tool_input": {"file_path": str(self.repo / "src" / "x.py"), "content": "x = 1\n"},
        }
        self.assertEqual(evaluate_payload(claude_write, repo_root=self.repo)["decision"], "deny")

    def test_stop_hook_clean_exit(self):
        payload = {"executionNum": 1, "terminationReason": "model_stop", "fullyIdle": True}
        res = evaluate_stop(payload)
        self.assertEqual(res["decision"], "allow")


if __name__ == "__main__":
    unittest.main()
