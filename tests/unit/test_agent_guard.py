"""
Bidirectional unit tests for dual-harness PreToolUse guard (scripts/agent_guard.py).
Tests both MUST-BLOCK violations and neighboring MUST-ALLOW inputs across
Antigravity/Jetski (toolCall JSON) and Claude Code (tool_name/tool_input exit 2).
"""

import json
import shlex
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
        for cmd in (
            "gh pr merge --squash",
            "gh pr merge 42 --rebase",
            "gh pr merge --auto --squash",
            "gh pr merge 42 -s",
            "gh pr merge 42 -r",
            "gh pr merge 42 -sd",
            "gh pr merge 42 -ds",
        ):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            res = evaluate_pre_tool_use(payload, repo_root=self.repo)
            self.assertEqual(res["decision"], "deny", f"Expected deny for: {cmd}")

        for cmd in (
            "gh pr merge --merge",
            "gh pr merge 42 --merge",
            "gh pr merge 42 -m",
            "gh pr merge 42 --auto --merge",
            "gh pr merge 42 --merge --delete-branch",
            'git commit -m "ban gh pr merge --squash in docs"',
        ):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            res = evaluate_pre_tool_use(payload, repo_root=self.repo)
            self.assertEqual(res["decision"], "allow", f"Expected allow for: {cmd}")

    def test_claude_notebook_edit_uses_notebook_path(self):
        payload = {
            "tool_name": "NotebookEdit",
            "tool_input": {
                "notebook_path": str(self.repo / "src" / "analysis.ipynb"),
                "new_source": "x = 1",
            },
        }
        res = evaluate_pre_tool_use(payload, repo_root=self.repo)
        self.assertEqual(res["decision"], "deny", res)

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

    def test_cold_start_zero_yaml_plans_and_non_yaml_plan_creation_blocked(self):
        # Even when docs/plans/ directory does not exist yet, editing code_prefixes is denied
        missing_dir_edit = {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(self.repo / "src" / "early.py"), "Content": "x = 1\n"},
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(missing_dir_edit, repo_root=self.repo)["decision"], "deny"
        )

        plans_dir = self.repo / "docs" / "plans"
        plans_dir.mkdir(parents=True)

        # Zero YAML plans (fresh bootstrap or clone with sample plans removed) MUST block src/ and app/
        for target in (self.repo / "src" / "app.py", self.repo / "app" / "main.py"):
            edit = {
                "toolCall": {
                    "name": "write_file",
                    "args": {"Path": str(target), "Content": "x = 1\n"},
                }
            }
            self.assertEqual(
                evaluate_pre_tool_use(edit, repo_root=self.repo)["decision"],
                "deny",
                f"Expected cold-start deny for {target}",
            )

        # Creating a brand-new plan without YAML front matter MUST be denied
        no_yaml_plan = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": str(plans_dir / "099-bypass.md"),
                    "Content": "# Plan without YAML\n",
                },
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(no_yaml_plan, repo_root=self.repo)["decision"], "deny"
        )

    def test_deny_git_no_verify_flags_and_allow_commit_message_mentions(self):
        for cmd in (
            "git commit --no-verify -m 'skip hooks'",
            "git commit -n -m 'skip hooks'",
            "git commit -nm 'skip hooks'",
            "git push --no-verify origin feat/test-branch",
        ):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            self.assertEqual(
                evaluate_pre_tool_use(payload, repo_root=self.repo)["decision"],
                "deny",
                f"Expected deny for: {cmd}",
            )

        for cmd in (
            'git commit -m "document why --no-verify and -n are blocked"',
            "git push -u origin feat/test-branch",
        ):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            self.assertEqual(
                evaluate_pre_tool_use(payload, repo_root=self.repo)["decision"],
                "allow",
                f"Expected allow for: {cmd}",
            )

    def test_shell_writes_to_code_prefixes_blocked_without_active_plan_and_allowed_with_one(self):
        plans_dir = self.repo / "docs" / "plans"
        plans_dir.mkdir(parents=True)

        for cmd in (
            "echo 'x = 1' > src/app.py",
            "cat << 'EOF' > app/main.py\nprint(1)\nEOF",
            "printf 'x=1' | tee /tmp/out.txt src/app.py",
            "sed -i '' 's/a/b/' src/app.py",
            "sed -i.bak 's/a/b/' src/app.py",
        ):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            self.assertEqual(
                evaluate_pre_tool_use(payload, repo_root=self.repo)["decision"],
                "deny",
                f"Expected shell-write deny without active plan for: {cmd}",
            )

        # Read-only commands mentioning src/ remain allowed without an active plan
        for cmd in ("git diff src/app.py", "cat src/app.py", "pytest tests/"):
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
            self.assertEqual(
                evaluate_pre_tool_use(payload, repo_root=self.repo)["decision"],
                "allow",
                f"Expected read-only allow for: {cmd}",
            )

        # Once an active in-progress plan exists, shell write is allowed
        (plans_dir / "2026-12-01-demo-phase-1.md").write_text(
            "---\nslug: demo\nkind: plan\nstatus: in-progress\nparent: none\n---\n- [ ] Step\n",
            encoding="utf-8",
        )
        ok_write = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "echo 'x = 1' > src/app.py"},
            }
        }
        self.assertEqual(evaluate_pre_tool_use(ok_write, repo_root=self.repo)["decision"], "allow")

    def test_hard_confirm_for_design_blocks_plan_and_code_until_spec_approved(self):
        specs_dir = self.repo / "docs" / "specs"
        plans_dir = self.repo / "docs" / "plans"
        specs_dir.mkdir(parents=True)
        plans_dir.mkdir(parents=True)
        spec_path = specs_dir / "2026-12-01-auth-design.md"
        plan_path = plans_dir / "2026-12-01-auth-phase-1.md"

        # 1. Creating a brand-new design spec with status: approved or missing YAML is denied
        for bad_content in (
            "---\nslug: auth\nkind: spec\nstatus: approved\n---\n# Auth\n",
            "# Auth spec without YAML front matter\n",
        ):
            bad_spec = {
                "toolCall": {
                    "name": "write_file",
                    "args": {"Path": str(spec_path), "Content": bad_content},
                }
            }
            self.assertEqual(
                evaluate_pre_tool_use(bad_spec, repo_root=self.repo)["decision"], "deny"
            )

        # 2. Creating a brand-new design spec at status: draft is allowed
        good_spec = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": str(spec_path),
                    "Content": "---\nslug: auth\nkind: spec\nstatus: draft\n---\n# Auth\n",
                },
            }
        }
        self.assertEqual(evaluate_pre_tool_use(good_spec, repo_root=self.repo)["decision"], "allow")
        spec_path.write_text(
            "---\nslug: auth\nkind: spec\nstatus: draft\n---\n# Auth\n", encoding="utf-8"
        )

        # 3. While the design spec sits at status: draft, creating ANY plan is denied
        spec_rel = "docs/specs/" + "2026-12-01-auth-design.md"
        draft_plan = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": str(plan_path),
                    "Content": f"---\nslug: auth\nkind: plan\nstatus: draft\nparent: {spec_rel}\n---\n",
                },
            }
        }
        self.assertEqual(evaluate_pre_tool_use(draft_plan, repo_root=self.repo)["decision"], "deny")

        # 4. While a design spec sits at status: draft, editing code is denied even if another plan is in-progress
        (plans_dir / "2026-12-01-other-phase-1.md").write_text(
            "---\nslug: other\nkind: plan\nstatus: in-progress\nparent: none\n---\n- [ ] Step\n",
            encoding="utf-8",
        )
        src_edit = {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(self.repo / "src" / "auth.py"), "Content": "x = 1\n"},
            }
        }
        self.assertEqual(evaluate_pre_tool_use(src_edit, repo_root=self.repo)["decision"], "deny")

        # 5. Active plan pointing to a superseded or missing parent spec still blocks code edits
        spec_path.write_text(
            "---\nslug: auth\nkind: spec\nstatus: superseded\n---\n# Auth\n", encoding="utf-8"
        )
        (plans_dir / "2026-12-01-other-phase-1.md").unlink()
        (plans_dir / "2026-12-01-auth-phase-1.md").write_text(
            f"---\nslug: auth\nkind: plan\nstatus: in-progress\nparent: {spec_rel}\n---\n- [ ] Step\n",
            encoding="utf-8",
        )
        self.assertEqual(evaluate_pre_tool_use(src_edit, repo_root=self.repo)["decision"], "deny")
        (plans_dir / "2026-12-01-auth-phase-1.md").unlink()

        # 6. Once the human confirms the design (status: approved), creating the draft plan is allowed
        spec_path.write_text(
            "---\nslug: auth\nkind: spec\nstatus: approved\n---\n# Auth\n", encoding="utf-8"
        )
        self.assertEqual(
            evaluate_pre_tool_use(draft_plan, repo_root=self.repo)["decision"], "allow"
        )

    def test_opt_in_enforce_plan_file_boundary_allows_listed_paths_and_blocks_weeds(self):
        (self.repo / "docs" / "specs").mkdir(parents=True, exist_ok=True)
        (self.repo / "docs" / "plans").mkdir(parents=True, exist_ok=True)
        spec_rel = "docs/specs/" + "2026-12-03-billing-design.md"
        (self.repo / spec_rel).write_text(
            "---\nslug: billing\nkind: spec\nstatus: approved\n---\n# Billing\n",
            encoding="utf-8",
        )
        plan_path = self.repo / "docs" / "plans" / "2026-12-03-billing-plan.md"
        plan_path.write_text(
            f"---\nslug: billing\nkind: plan\nstatus: in-progress\nparent: {spec_rel}\n---\n"
            "# Plan\n\n"
            "## 2. File Change Map\n\n"
            "| Path | Change Type | Purpose |\n"
            "| :--- | :--- | :--- |\n"
            "| `src/billing/invoice.py` | Create | Core invoice module |\n"
            "| `src/api/*.py` | Modify | API route updates |\n"
            "| `./app/routes/` | Modify | Router wiring |\n",
            encoding="utf-8",
        )

        outside_write = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": str(self.repo / "src" / "auth" / "tokens.py"),
                    "Content": "x = 1\n",
                },
            }
        }
        # Default (enforce_plan_file_boundary: false) keeps unlisted code_prefixes writes allowed
        self.assertEqual(
            evaluate_pre_tool_use(outside_write, repo_root=self.repo)["decision"], "allow"
        )

        # Opt-in boundary enabled: exact, glob, and prefix targets allowed; unlisted target blocked
        (self.repo / "sdlc-guard.json").write_text(
            json.dumps(
                {
                    "code_prefixes": ["src/", "app/"],
                    "require_design_confirm": True,
                    "require_plan_before_code": True,
                    "enforce_plan_file_boundary": True,
                }
            ),
            encoding="utf-8",
        )
        for allowed_rel in ("src/billing/invoice.py", "src/api/v1.py", "app/routes/health.py"):
            allowed_write = {
                "toolCall": {
                    "name": "write_file",
                    "args": {"Path": str(self.repo / allowed_rel), "Content": "x = 1\n"},
                }
            }
            self.assertEqual(
                evaluate_pre_tool_use(allowed_write, repo_root=self.repo)["decision"],
                "allow",
                f"Expected File Change Map boundary allow for {allowed_rel}",
            )

        res_outside = evaluate_pre_tool_use(outside_write, repo_root=self.repo)
        self.assertEqual(res_outside["decision"], "deny")
        self.assertIn("File Change Map", res_outside["reason"])

        shell_outside = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "echo 'x = 1' > src/auth/tokens.py"},
            }
        }
        res_shell = evaluate_pre_tool_use(shell_outside, repo_root=self.repo)
        self.assertEqual(res_shell["decision"], "deny")
        self.assertIn("File Change Map", res_shell["reason"])

        # Active plan with empty File Change Map denies writes cleanly with remediation guidance
        plan_path.write_text(
            f"---\nslug: billing\nkind: plan\nstatus: in-progress\nparent: {spec_rel}\n---\n"
            "# Plan\n\n## 2. File Change Map\n\n| Path | Change Type |\n| :--- | :--- |\n",
            encoding="utf-8",
        )
        empty_res = evaluate_pre_tool_use(
            {
                "toolCall": {
                    "name": "write_file",
                    "args": {
                        "Path": str(self.repo / "src" / "billing" / "invoice.py"),
                        "Content": "x = 1\n",
                    },
                }
            },
            repo_root=self.repo,
        )
        self.assertEqual(empty_res["decision"], "deny")
        self.assertIn("File Change Map", empty_res["reason"])

    def test_v5_branch_shipped_plan_allows_followup_fixes_and_denies_historical(self):
        # 1. Seed main with a historical shipped plan -> new branch off main must stay DENIED
        (self.repo / "docs" / "intent").mkdir(parents=True, exist_ok=True)
        (self.repo / "docs" / "specs").mkdir(parents=True, exist_ok=True)
        (self.repo / "docs" / "plans").mkdir(parents=True, exist_ok=True)
        (self.repo / "src" / "billing").mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "checkout", "main"], cwd=self.repo, check=True, capture_output=True)
        main_sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=self.repo,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        hist_spec = "docs/specs/" + "2026-11-30-hist-design.md"
        (self.repo / hist_spec).write_text(
            "---\nslug: hist\nkind: spec\nstatus: approved\n---\n# Hist\n", encoding="utf-8"
        )
        hist_plan = self.repo / "docs" / "plans" / "2026-11-30-hist-plan.md"
        hist_plan.write_text(
            f"---\nslug: hist\nkind: plan\nstatus: shipped\nparent: {hist_spec}\n"
            f"shipped: {main_sha}\n---\n- [x] Done\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "add", "--", "docs"], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "commit", "-m", "historical shipped on main"],
            cwd=self.repo,
            check=True,
            capture_output=True,
        )

        subprocess.run(
            ["git", "checkout", "-b", "feat/followup"],
            cwd=self.repo,
            check=True,
            capture_output=True,
        )
        src_write = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": str(self.repo / "src" / "billing" / "invoice.py"),
                    "Content": "x = 1\n",
                },
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(src_write, repo_root=self.repo)["decision"],
            "deny",
            "Historical shipped plan inherited from main must not allow code edits",
        )

        # 2. Ship a new plan ON feat/followup -> follow-up PR fix edits to code_prefixes must be ALLOWED
        branch_spec = "docs/specs/" + "2026-12-03-followup-design.md"
        (self.repo / branch_spec).write_text(
            "---\nslug: followup\nkind: spec\nstatus: approved\n---\n# Followup\n", encoding="utf-8"
        )
        (self.repo / "src" / "billing" / "invoice.py").write_text("x = 1\n", encoding="utf-8")
        subprocess.run(
            ["git", "add", "--", branch_spec, "src/billing/invoice.py"], cwd=self.repo, check=True
        )
        subprocess.run(
            ["git", "commit", "-m", "implement followup"],
            cwd=self.repo,
            check=True,
            capture_output=True,
        )
        impl_sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=self.repo,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        branch_plan = self.repo / "docs" / "plans" / "2026-12-03-followup-plan.md"
        branch_plan.write_text(
            f"---\nslug: followup\nkind: plan\nstatus: shipped\nparent: {branch_spec}\n"
            f"shipped: {impl_sha}\n---\n"
            "# Plan\n\n## 2. File Change Map\n\n"
            "| Path | Change Type | Purpose |\n"
            "| :--- | :--- | :--- |\n"
            "| `src/billing/invoice.py` | Modify | Fix bug |\n\n"
            "- [x] Implemented\n",
            encoding="utf-8",
        )
        subprocess.run(
            ["git", "add", "--", str(branch_plan.relative_to(self.repo))], cwd=self.repo, check=True
        )
        subprocess.run(
            ["git", "commit", "-m", "stamp branch plan shipped"],
            cwd=self.repo,
            check=True,
            capture_output=True,
        )

        self.assertEqual(
            evaluate_pre_tool_use(src_write, repo_root=self.repo)["decision"],
            "allow",
            "Branch-shipped plan must allow follow-up PR fix edits",
        )

        # 3. With enforce_plan_file_boundary: true, listed file allows & unlisted file denies
        (self.repo / "sdlc-guard.json").write_text(
            json.dumps({"enforce_plan_file_boundary": True}), encoding="utf-8"
        )
        self.assertEqual(evaluate_pre_tool_use(src_write, repo_root=self.repo)["decision"], "allow")
        outside_write = {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(self.repo / "src" / "other.py"), "Content": "y = 2\n"},
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(outside_write, repo_root=self.repo)["decision"], "deny"
        )

    def test_relative_paths_from_agents_cwd_and_dotfiles_and_outside_repo(self):
        agents_dir = self.repo / ".agents"
        agents_dir.mkdir(exist_ok=True)
        (self.repo / "sdlc-guard.json").write_text(
            json.dumps({"protected_paths": [".env", "tests/conftest.py"]}),
            encoding="utf-8",
        )

        # Relative paths evaluated when process cwd is <repo>/.agents/ must resolve against repo_root
        for rel_path in ("src/app.py", "./src/app.py", "docs/../src/app.py"):
            payload = json.dumps(
                {
                    "toolCall": {
                        "name": "write_file",
                        "args": {"Path": rel_path, "Content": "x = 1\n"},
                    }
                }
            )
            proc = subprocess.run(
                [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(self.repo)],
                cwd=agents_dir,
                input=payload,
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            res = json.loads(proc.stdout)
            self.assertEqual(
                res["decision"], "deny", f"Expected deny from .agents/ cwd for {rel_path}"
            )

        # Dotfile relative path ".env" preserves leading dot and matches protected_paths
        dot_payload = json.dumps(
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {"Path": ".env", "Target": "A=1", "Replacement": "A=2"},
                }
            }
        )
        proc_dot = subprocess.run(
            [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(self.repo)],
            cwd=agents_dir,
            input=dot_payload,
            text=True,
            capture_output=True,
        )
        self.assertEqual(proc_dot.returncode, 0, proc_dot.stderr)
        res_dot = json.loads(proc_dot.stdout)
        self.assertEqual(res_dot["decision"], "deny", res_dot)
        self.assertIn("protected_paths", res_dot["reason"])

        # Outside-repo absolute paths must never spoof repo-relative code_prefixes
        outside_write = {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": "/tmp/src/scratch.py", "Content": "x = 1\n"},
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(outside_write, repo_root=self.repo)["decision"],
            "allow",
        )
        outside_shell = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "echo ok > /tmp/out.txt"},
            }
        }
        self.assertEqual(
            evaluate_pre_tool_use(outside_shell, repo_root=self.repo)["decision"],
            "allow",
        )

    def test_block_self_promotion_of_draft_specs_and_plans_across_all_tools(self):
        specs_dir = self.repo / "docs" / "specs"
        plans_dir = self.repo / "docs" / "plans"
        specs_dir.mkdir(parents=True, exist_ok=True)
        plans_dir.mkdir(parents=True, exist_ok=True)
        spec_path = specs_dir / "2026-12-04-demo-design.md"
        draft_spec_text = (
            "---\nslug: demo\nkind: spec\nstatus: draft\n---\n"
            "# Demo\n\nThis draft prose can be revised.\n"
        )
        spec_path.write_text(draft_spec_text, encoding="utf-8")

        # 1. Full-file writes (write_file / Write) promoting or stripping front matter -> DENY
        for new_text in (
            "---\nslug: demo\nkind: spec\nstatus: approved\n---\n# Demo\n",
            "---\nslug: demo\nkind: spec\nstatus: superseded\n---\n# Demo\n",
            "# Demo without front matter\n",
        ):
            res_agy = evaluate_pre_tool_use(
                {
                    "toolCall": {
                        "name": "write_file",
                        "args": {"Path": str(spec_path), "Content": new_text},
                    }
                },
                repo_root=self.repo,
            )
            self.assertEqual(
                res_agy["decision"], "deny", f"Expected deny for write_file: {new_text!r}"
            )
            self.assertIn("human", res_agy["reason"].lower())

            res_claude = evaluate_pre_tool_use(
                {
                    "tool_name": "Write",
                    "tool_input": {"file_path": str(spec_path), "content": new_text},
                },
                repo_root=self.repo,
            )
            self.assertEqual(
                res_claude["decision"], "deny", f"Expected deny for Write: {new_text!r}"
            )

        # 2. Partial edits (edit_file Target/Replacement, edit_file Edits, replace_file_content,
        # multi_replace_file_content, Claude Edit) mutating front-matter status -> DENY
        partial_promote_payloads = [
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": str(spec_path),
                        "Target": "status: draft",
                        "Replacement": "status: approved",
                    },
                }
            },
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": str(spec_path),
                        "Target": "draft",
                        "Replacement": "approved",
                    },
                }
            },
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": str(spec_path),
                        "Edits": [
                            {"Target": "status: dr", "Replacement": "status: ap"},
                            {"Target": "aft\n---", "Replacement": "proved\n---"},
                        ],
                    },
                }
            },
            {
                "toolCall": {
                    "name": "replace_file_content",
                    "args": {
                        "TargetFile": str(spec_path),
                        "TargetContent": "status: draft",
                        "ReplacementContent": "status: approved",
                    },
                }
            },
            {
                "toolCall": {
                    "name": "multi_replace_file_content",
                    "args": {
                        "TargetFile": str(spec_path),
                        "ReplacementChunks": [
                            {"TargetContent": "status: dr", "ReplacementContent": "status: ap"},
                            {"TargetContent": "aft\n---", "ReplacementContent": "proved\n---"},
                        ],
                    },
                }
            },
            {
                "tool_name": "Edit",
                "tool_input": {
                    "file_path": str(spec_path),
                    "old_string": "status: draft",
                    "new_string": "status: approved",
                },
            },
        ]
        for idx, payload in enumerate(partial_promote_payloads):
            res = evaluate_pre_tool_use(payload, repo_root=self.repo)
            self.assertEqual(
                res["decision"], "deny", f"Expected deny for partial payload #{idx}: {res}"
            )

        # 3. Shell writes/deletes targeting draft spec -> DENY
        for cmd in (
            "sed -i 's/draft/approved/' docs/specs/2026-12-04-demo-design.md",
            "echo 'status: approved' > docs/specs/2026-12-04-demo-design.md",
            "rm -rf docs/specs",
        ):
            res = evaluate_pre_tool_use(
                {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                repo_root=self.repo,
            )
            self.assertEqual(res["decision"], "deny", f"Expected deny for shell cmd: {cmd}")

        # 4. Revising body prose while preserving YAML status: draft -> ALLOW
        prose_payloads = [
            {
                "toolCall": {
                    "name": "write_file",
                    "args": {
                        "Path": str(spec_path),
                        "Content": "---\nslug: demo\nkind: spec\nstatus: draft\n---\n# Demo\n\nUpdated body.\n",
                    },
                }
            },
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": str(spec_path),
                        "Target": "This draft prose can be revised.",
                        "Replacement": "This revised prose stays in draft status.",
                    },
                }
            },
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": str(spec_path),
                        "Edits": [
                            {
                                "Target": "This draft prose",
                                "Replacement": "This updated prose",
                            }
                        ],
                    },
                }
            },
        ]
        for idx, payload in enumerate(prose_payloads):
            res = evaluate_pre_tool_use(payload, repo_root=self.repo)
            self.assertEqual(
                res["decision"], "allow", f"Expected allow for prose edit #{idx}: {res}"
            )

        # 5. Human promotes spec -> now test draft plan self-promotion block & post-approval transitions
        spec_path.write_text(
            "---\nslug: demo\nkind: spec\nstatus: approved\n---\n# Demo\n",
            encoding="utf-8",
        )
        plan_path = plans_dir / "2026-12-04-demo-plan.md"
        plan_path.write_text(
            "---\nslug: demo\nkind: plan\nstatus: draft\n"
            "parent: docs/specs/2026-12-04-demo-design.md\n---\n- [ ] Step 1\n",
            encoding="utf-8",
        )

        for target_status in ("approved", "in-progress", "shipped"):
            res = evaluate_pre_tool_use(
                {
                    "toolCall": {
                        "name": "edit_file",
                        "args": {
                            "Path": str(plan_path),
                            "Target": "status: draft",
                            "Replacement": f"status: {target_status}",
                        },
                    }
                },
                repo_root=self.repo,
            )
            self.assertEqual(res["decision"], "deny", f"Expected deny for draft -> {target_status}")

        # Plan body edit keeping status: draft -> ALLOW
        res_plan_body = evaluate_pre_tool_use(
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": str(plan_path),
                        "Target": "- [ ] Step 1",
                        "Replacement": "- [ ] Step 1 (clarified)",
                    },
                }
            },
            repo_root=self.repo,
        )
        self.assertEqual(res_plan_body["decision"], "allow", res_plan_body)

        # Shell write into draft plan -> DENY
        res_plan_shell = evaluate_pre_tool_use(
            {
                "toolCall": {
                    "name": "run_command",
                    "args": {
                        "CommandLine": "sed -i 's/draft/approved/' docs/plans/2026-12-04-demo-plan.md"
                    },
                }
            },
            repo_root=self.repo,
        )
        self.assertEqual(res_plan_shell["decision"], "deny", res_plan_shell)

        # Opt-out block_self_promotion: false allows draft -> approved
        (self.repo / "sdlc-guard.json").write_text(
            json.dumps({"block_self_promotion": False}),
            encoding="utf-8",
        )
        res_optout = evaluate_pre_tool_use(
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": str(plan_path),
                        "Target": "status: draft",
                        "Replacement": "status: approved",
                    },
                }
            },
            repo_root=self.repo,
        )
        self.assertEqual(res_optout["decision"], "allow", res_optout)
        (self.repo / "sdlc-guard.json").unlink()

        # After human approves plan, agent transitions approved -> in-progress -> shipped -> ALLOW
        plan_path.write_text(
            "---\nslug: demo\nkind: plan\nstatus: approved\n"
            "parent: docs/specs/2026-12-04-demo-design.md\n---\n- [ ] Step 1\n",
            encoding="utf-8",
        )
        res_start = evaluate_pre_tool_use(
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": str(plan_path),
                        "Target": "status: approved",
                        "Replacement": "status: in-progress",
                    },
                }
            },
            repo_root=self.repo,
        )
        self.assertEqual(res_start["decision"], "allow", res_start)

        plan_path.write_text(
            "---\nslug: demo\nkind: plan\nstatus: in-progress\n"
            "parent: docs/specs/2026-12-04-demo-design.md\n---\n- [x] Step 1\n",
            encoding="utf-8",
        )
        res_ship = evaluate_pre_tool_use(
            {
                "tool_name": "Edit",
                "tool_input": {
                    "file_path": str(plan_path),
                    "old_string": "status: in-progress",
                    "new_string": "status: shipped",
                },
            },
            repo_root=self.repo,
        )
        self.assertEqual(res_ship["decision"], "allow", res_ship)

        # edit_file Edits array also enforces forbid_em_dash across chunks
        (self.repo / "sdlc-guard.json").write_text(
            json.dumps({"forbid_em_dash": True}),
            encoding="utf-8",
        )
        em_edits_res = evaluate_pre_tool_use(
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": str(self.repo / "docs" / "notes.md"),
                        "Edits": [
                            {"Target": "a", "Replacement": "b"},
                            {"Target": "hello", "Replacement": "hello — world"},
                        ],
                    },
                }
            },
            repo_root=self.repo,
        )
        self.assertEqual(em_edits_res["decision"], "deny", em_edits_res)

    def test_tokenized_bash_allows_quoted_prose_and_read_only_heredocs_on_main(self):
        main_repo = self.repo / "main_readonly"
        main_repo.mkdir()
        _init_git_repo(main_repo, branch="main")

        allowed_cmds = (
            'echo "foo; git commit -m bar"',
            'echo "a > src/app.py"',
            'echo "say \\"hello; git push origin main\\""',
            "python3 - << 'EOF'\n# note: never run git commit or git push origin main\nprint(\"git add -A\")\nEOF",
            "python3 -c \"print(open('src/cli.py').read())\"",
            "cp src/cli.py /tmp/cli_backup.py",
        )
        for cmd in allowed_cmds:
            res = evaluate_pre_tool_use(
                {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                repo_root=main_repo,
            )
            self.assertEqual(
                res["decision"], "allow", f"Expected allow on main for: {cmd} -> {res}"
            )

        # Tricky unquoted / multiline / mid-word-# / command-substitution bypasses MUST still block
        blocked_cmds = (
            "echo ok\ngit push origin main",
            "echo foo#bar > src/app.py",
            "echo x >& src/app.py",
            "echo $(rm src/app.py)",
        )
        for cmd in blocked_cmds:
            res = evaluate_pre_tool_use(
                {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                repo_root=self.repo,
            )
            self.assertEqual(res["decision"], "deny", f"Expected deny for: {cmd} -> {res}")

        # fd duplication (2>&1) is NOT a file write
        res_fd = evaluate_pre_tool_use(
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "echo ok 2>&1"}}},
            repo_root=self.repo,
        )
        self.assertEqual(res_fd["decision"], "allow", res_fd)

    def test_shell_writes_deletes_interpreters_patches_and_protected_paths(self):
        (self.repo / "docs" / "plans").mkdir(parents=True, exist_ok=True)
        (self.repo / "docs" / "plans" / "2026-12-04-active-plan.md").write_text(
            "---\nslug: active\nkind: plan\nstatus: in-progress\nparent: none\n---\n- [ ] Task\n",
            encoding="utf-8",
        )
        (self.repo / "sdlc-guard.json").write_text(
            json.dumps({"protected_paths": ["tests/conftest.py", ".github/workflows/"]}),
            encoding="utf-8",
        )

        prot_patch = self.repo / "touch_conftest.patch"
        prot_patch.write_text(
            "--- a/tests/conftest.py\n+++ b/tests/conftest.py\n@@ -1 +1 @@\n-a\n+b\n",
            encoding="utf-8",
        )
        src_patch = self.repo / "touch_src.patch"
        src_patch.write_text(
            "--- a/src/app.py\n+++ b/src/app.py\n@@ -1 +1 @@\n-a\n+b\n",
            encoding="utf-8",
        )

        # Even WITH an active plan, shell mutations targeting protected_paths MUST DENY
        protected_cmds = (
            "cp /tmp/evil.py tests/conftest.py",
            "cp --backup /tmp/evil.py tests/conftest.py",
            "mv tests/conftest.py /tmp/gone.py",
            "rm tests/conftest.py",
            "rm -rf tests",
            "install -m 644 /tmp/ci.yml .github/workflows/ci.yml",
            "install --backup /tmp/ci.yml .github/workflows/ci.yml",
            "python3 -c \"from pathlib import Path; Path('tests/conftest.py').write_text('x')\"",
            "python3 -c \"import shutil; shutil.rmtree('tests')\"",
            "perl -pi -e 's/a/b/' tests/conftest.py",
            'ruby -i -pe \'gsub!("a","b")\' tests/conftest.py',
            "node -e \"require('fs').writeFileSync('tests/conftest.py', 'x')\"",
            "node -e \"require('fs').rmSync('tests', {recursive: true})\"",
            f"git apply {prot_patch}",
            "cat << 'EOF' | git apply\n--- a/tests/conftest.py\n+++ b/tests/conftest.py\n@@ -1 +1 @@\n-a\n+b\nEOF",
            "cat p.diff | git apply",
        )
        for cmd in protected_cmds:
            res = evaluate_pre_tool_use(
                {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                repo_root=self.repo,
            )
            self.assertEqual(res["decision"], "deny", f"Expected protected_paths deny for: {cmd}")
            self.assertIn(
                "protected_paths", res["reason"], f"Expected protected_paths reason for: {cmd}"
            )

        # Read-only patch/apply checks and read-only cp/python remain ALLOWED
        for cmd in (
            f"git apply --check {prot_patch}",
            f"patch --dry-run -p1 < {prot_patch}",
            "cp tests/conftest.py /tmp/backup.py",
            "python3 -c \"print(open('tests/conftest.py').read())\"",
        ):
            res = evaluate_pre_tool_use(
                {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                repo_root=self.repo,
            )
            self.assertEqual(
                res["decision"], "allow", f"Expected allow for read-only cmd: {cmd} -> {res}"
            )

        # Remove active plan and protected_paths -> code_prefixes mutations MUST DENY
        (self.repo / "docs" / "plans" / "2026-12-04-active-plan.md").unlink()
        (self.repo / "sdlc-guard.json").unlink()

        code_mutation_cmds = (
            "cp /tmp/evil.py src/app.py",
            "mv src/app.py /tmp/gone.py",
            "rm src/app.py",
            "rm -rf src",
            "install -m 644 /tmp/app.py src/app.py",
            f"patch -p1 < {src_patch}",
            f"git apply {src_patch}",
            "cat << 'EOF' | git apply\n--- a/src/app.py\n+++ b/src/app.py\n@@ -1 +1 @@\n-a\n+b\nEOF",
            "cat p.diff | git apply",
            "python3 - << 'EOF'\nwith open('src/app.py', 'w') as f:\n    f.write('x')\nEOF",
            "cat << 'EOF' | python3\nfrom pathlib import Path\nPath('src/app.py').write_text('x')\nEOF",
            "python3 -c \"import os; os.remove('src/app.py')\"",
            "node -e \"require('fs').writeFileSync('src/app.py', 'x')\"",
            "perl -pi -e 's/a/b/' src/app.py",
            'ruby -i -pe \'gsub!("a","b")\' src/app.py',
        )
        for cmd in code_mutation_cmds:
            res = evaluate_pre_tool_use(
                {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                repo_root=self.repo,
            )
            self.assertEqual(res["decision"], "deny", f"Expected no-plan deny for: {cmd}")

        # Read-only patch/apply on src without active plan -> ALLOW
        for cmd in (
            f"git apply --check {src_patch}",
            f"patch --dry-run -p1 < {src_patch}",
        ):
            res = evaluate_pre_tool_use(
                {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                repo_root=self.repo,
            )
            self.assertEqual(
                res["decision"], "allow", f"Expected read-only allow for: {cmd} -> {res}"
            )

    def test_nested_shell_c_and_eval_are_reparsed_for_all_guards(self):
        specs_dir = self.repo / "docs" / "specs"
        specs_dir.mkdir(parents=True, exist_ok=True)
        (specs_dir / "2026-12-04-nested-design.md").write_text(
            "---\nslug: nested\nkind: spec\nstatus: draft\n---\n# Nested\n",
            encoding="utf-8",
        )
        main_repo = self.repo / "main_nested"
        main_repo.mkdir()
        _init_git_repo(main_repo, branch="main")

        def decide(cmd: str, root: Path) -> dict[str, str]:
            return evaluate_pre_tool_use(
                {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                repo_root=root,
            )

        # Self-promotion of a draft spec through a wrapped shell -> DENY
        for cmd in (
            "bash -c \"sed -i '' 's/status: draft/status: approved/' "
            'docs/specs/2026-12-04-nested-design.md"',
            "/bin/sh -c 'echo \"status: approved\" > docs/specs/2026-12-04-nested-design.md'",
            "eval \"sed -i 's/draft/approved/' docs/specs/2026-12-04-nested-design.md\"",
        ):
            res = decide(cmd, self.repo)
            self.assertEqual(res["decision"], "deny", f"Expected self-promotion deny for: {cmd}")

        # Code writes and deletes without an active plan through wrapped shells -> DENY
        for cmd in (
            "bash -c 'echo x > src/app.py'",
            "eval 'echo x > src/app.py'",
            "eval echo x '>' src/app.py",
            "bash -lc 'rm -f src/app.py'",
            "sh -ec 'cp /tmp/evil.py src/app.py'",
            "bash -euo pipefail -c 'echo x > src/app.py'",
            "env FOO=1 bash -c 'echo x > src/app.py'",
            "zsh -c 'touch /tmp/ok && echo x >> src/app.py'",
            "dash -c 'mv src/app.py /tmp/gone.py'",
            "ksh -c 'tee src/app.py < /dev/null'",
            "bash -c \"bash -c 'echo x > src/app.py'\"",
            "echo $(bash -c 'rm src/app.py')",
        ):
            res = decide(cmd, self.repo)
            self.assertEqual(res["decision"], "deny", f"Expected nested code-write deny for: {cmd}")

        # Git/branch guards through wrapped shells on main and protected refspecs -> DENY
        for cmd, root in (
            ("sh -c 'git commit -m x'", main_repo),
            ("bash -c 'git push origin main'", self.repo),
            ("eval 'git push origin HEAD:refs/heads/master'", self.repo),
            ("bash -c 'git add -A'", self.repo),
            ("bash -c 'git checkout main && git commit -m bypass'", self.repo),
            ("bash -c 'git checkout main' && git commit -m bypass", self.repo),
        ):
            res = decide(cmd, root)
            self.assertEqual(res["decision"], "deny", f"Expected nested git deny for: {cmd}")

        # Benign read-only wrapped commands -> ALLOW (including on main)
        for cmd, root in (
            ("bash -c 'git status'", main_repo),
            ("bash -c 'echo hello'", main_repo),
            ("eval 'echo hi'", main_repo),
            ("sh -c 'cat src/app.py | grep x'", self.repo),
            ("bash -c 'echo \"git push origin main\"'", main_repo),
            ("bash scripts/run_checks.sh", self.repo),
            ("bash -c \"bash -c 'echo nested ok'\"", main_repo),
        ):
            res = decide(cmd, root)
            self.assertEqual(res["decision"], "allow", f"Expected nested allow for: {cmd} -> {res}")

        # Recursion depth cap: pathologically deep nesting stays bounded and fails closed
        deep = "echo deep"
        for _ in range(12):
            deep = f"bash -c {shlex.quote(deep)}"
        res_deep = decide(deep, self.repo)
        self.assertEqual(res_deep["decision"], "deny", res_deep)
        self.assertIn("nest", res_deep["reason"].lower())

        deep_sub = "echo deep"
        for _ in range(12):
            deep_sub = f"echo $({deep_sub})"
        res_deep_sub = decide(deep_sub, self.repo)
        self.assertEqual(res_deep_sub["decision"], "deny", res_deep_sub)

    def test_protected_branch_push_refspecs_and_chained_checkout_switch(self):
        blocked_cmds = (
            "git push origin main",
            "git push origin master",
            "git push origin refs/heads/main",
            "git push origin refs/heads/master",
            "git push origin feat/test-branch:main",
            "git push origin +HEAD:refs/heads/master",
            "git push --force-with-lease origin main",
            "git push --signed origin main",
            "git push --delete origin main",
            'git checkout main && git commit -m "bypass"',
            "git switch master; git push origin HEAD",
            "git checkout -q main && git merge feat/test-branch && git push",
            'git switch -c main && git commit -m "bypass"',
        )
        for cmd in blocked_cmds:
            res = evaluate_pre_tool_use(
                {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                repo_root=self.repo,
            )
            self.assertEqual(res["decision"], "deny", f"Expected deny for branch bypass: {cmd}")

        allowed_cmds = (
            "git push -u origin feat/test-branch",
            "git push origin main:feat/backup",
            "git checkout main",
            'git checkout -b feat/new-branch main && git commit -m "on feature branch"',
            'git checkout main -- README.md && git commit -m "restore file on feat"',
        )
        for cmd in allowed_cmds:
            res = evaluate_pre_tool_use(
                {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                repo_root=self.repo,
            )
            self.assertEqual(
                res["decision"], "allow", f"Expected allow for safe branch cmd: {cmd} -> {res}"
            )


if __name__ == "__main__":
    unittest.main()
