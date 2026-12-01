"""
Bidirectional unit tests for YAML front-matter docs chain verifier (scripts/check_docs_chain.py).
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK_SCRIPT = Path(__file__).resolve().parent.parent.parent / "scripts" / "check_docs_chain.py"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)


def _init_repo(repo: Path) -> str:
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    for sub in ("intent", "specs", "plans", "reports"):
        (repo / "docs" / sub).mkdir(parents=True, exist_ok=True)
    (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "init")
    return _git(repo, "rev-parse", "--short", "HEAD").stdout.strip()


def _run_check(repo: Path, *extra_args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK_SCRIPT), "--repo", str(repo), *extra_args],
        capture_output=True,
        text=True,
    )


class TestCheckDocsChain(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="docs_chain_test_")
        self.repo = Path(self._tmp.name)
        self.sha = _init_repo(self.repo)

    def tearDown(self):
        self._tmp.cleanup()

    def _write_valid_chain(self, plan_status: str = "shipped", boxes: str = "- [x] Done\n") -> None:
        (self.repo / "docs" / "intent" / "2026-11-30-alpha-intent.md").write_text(
            "---\nslug: alpha\nkind: intent\nstatus: accepted\n---\n# Alpha\n",
            encoding="utf-8",
        )
        (self.repo / "docs" / "specs" / "2026-11-30-alpha-design.md").write_text(
            "---\nslug: alpha\nkind: spec\nstatus: approved\n---\n# Alpha Spec\n",
            encoding="utf-8",
        )
        shipped_line = f"shipped: {self.sha}\n" if plan_status == "shipped" else ""
        spec_rel = "docs/specs/" + "2026-11-30-alpha-design.md"
        (self.repo / "docs" / "plans" / "2026-11-30-alpha-phase-1.md").write_text(
            f"---\nslug: alpha\nkind: plan\nstatus: {plan_status}\n"
            f"parent: {spec_rel}\n{shipped_line}---\n"
            f"# Alpha Plan\n\n{boxes}",
            encoding="utf-8",
        )

    def test_valid_chain_passes(self):
        self._write_valid_chain()
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_legacy_numbered_artifacts_are_grandfathered(self):
        (self.repo / "docs" / "intent" / "001-legacy.md").write_text(
            "# Legacy Intent\n**Status**: Approved\n", encoding="utf-8"
        )
        (self.repo / "docs" / "specs" / "001-legacy.md").write_text(
            "# Legacy Spec\n**Status**: Approved\n", encoding="utf-8"
        )
        (self.repo / "docs" / "plans" / "001-legacy.md").write_text(
            "# Legacy Plan\n- [ ] Unticked legacy item\n", encoding="utf-8"
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_new_dated_artifact_missing_front_matter_fails(self):
        (self.repo / "docs" / "intent" / "2026-11-30-no-fm-intent.md").write_text(
            "# No Front Matter\n", encoding="utf-8"
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn("no YAML front matter", res.stdout)

    def test_invalid_status_and_wrong_kind_fail(self):
        (self.repo / "docs" / "specs" / "2026-11-30-bad-design.md").write_text(
            "---\nslug: bad\nkind: plan\nstatus: bogus\n---\n", encoding="utf-8"
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn("sits in docs/specs/", res.stdout)
        self.assertIn("not one of", res.stdout)

    def test_intent_left_proposed_with_spec_fails(self):
        self._write_valid_chain(plan_status="in-progress", boxes="- [ ] Pending\n")
        (self.repo / "docs" / "intent" / "2026-11-30-alpha-intent.md").write_text(
            "---\nslug: alpha\nkind: intent\nstatus: proposed\n---\n", encoding="utf-8"
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn("is still `proposed`", res.stdout)

    def test_started_plan_outrunning_draft_spec_fails(self):
        self._write_valid_chain(plan_status="in-progress", boxes="- [ ] Pending\n")
        (self.repo / "docs" / "specs" / "2026-11-30-alpha-design.md").write_text(
            "---\nslug: alpha\nkind: spec\nstatus: draft\n---\n", encoding="utf-8"
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn("still `draft`", res.stdout)

        # Even a draft plan cannot outrun a draft spec (Hard Confirm for Design)
        self._write_valid_chain(plan_status="draft", boxes="- [ ] Pending\n")
        (self.repo / "docs" / "specs" / "2026-11-30-alpha-design.md").write_text(
            "---\nslug: alpha\nkind: spec\nstatus: draft\n---\n", encoding="utf-8"
        )
        res_draft = _run_check(self.repo)
        self.assertEqual(res_draft.returncode, 1)
        self.assertIn("still `draft`", res_draft.stdout)

    def test_plan_parent_must_be_matching_spec_or_none(self):
        self._write_valid_chain(plan_status="draft", boxes="- [ ] Step\n")
        # Parent pointing at README.md (not an artifact) fails
        (self.repo / "docs" / "plans" / "2026-11-30-alpha-phase-1.md").write_text(
            "---\nslug: alpha\nkind: plan\nstatus: draft\nparent: README.md\n---\n- [ ] Step\n",
            encoding="utf-8",
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn("not an artifact", res.stdout)

        # Explicit parent: none passes
        (self.repo / "docs" / "plans" / "2026-11-30-alpha-phase-1.md").write_text(
            "---\nslug: alpha\nkind: plan\nstatus: draft\nparent: none\n---\n- [ ] Step\n",
            encoding="utf-8",
        )
        self.assertEqual(_run_check(self.repo).returncode, 0)

    def test_shipped_sha_validation_rejects_head_and_unknown_sha(self):
        self._write_valid_chain()
        plan = self.repo / "docs" / "plans" / "2026-11-30-alpha-phase-1.md"

        spec_rel = "docs/specs/" + "2026-11-30-alpha-design.md"
        plan.write_text(
            "---\nslug: alpha\nkind: plan\nstatus: shipped\n"
            f"parent: {spec_rel}\nshipped: HEAD\n---\n- [x] Done\n",
            encoding="utf-8",
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn("not a commit SHA", res.stdout)

        plan.write_text(
            "---\nslug: alpha\nkind: plan\nstatus: shipped\n"
            f"parent: {spec_rel}\nshipped: deadbeef\n---\n- [x] Done\n",
            encoding="utf-8",
        )
        res2 = _run_check(self.repo)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("not a commit in this repository", res2.stdout)

    def test_bidirectional_checkbox_gates(self):
        # Shipped with unticked box fails
        self._write_valid_chain(plan_status="shipped", boxes="- [x] One\n- [ ] Two\n")
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn("unticked task box", res.stdout)

        # Non-shipped with all boxes ticked fails
        self._write_valid_chain(plan_status="in-progress", boxes="- [x] One\n- [x] Two\n")
        res2 = _run_check(self.repo)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("every task is ticked", res2.stdout)

    def test_dead_citation_in_tracked_file_fails(self):
        self._write_valid_chain()
        (self.repo / "notes.py").write_text(
            "# see docs/specs/" + "2026-11-30-nonexistent-design.md\n", encoding="utf-8"
        )
        _git(self.repo, "add", "notes.py")
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn("does not exist", res.stdout)

    def test_legacy_grandfathering_is_bounded_by_legacy_max_number(self):
        # 012 is grandfathered under default legacy_max_number=12
        (self.repo / "docs" / "plans" / "012-grandfathered.md").write_text(
            "# Legacy 012\n", encoding="utf-8"
        )
        self.assertEqual(_run_check(self.repo).returncode, 0)

        # 013 and 099 without YAML front matter must fail
        (self.repo / "docs" / "plans" / "013-bypass.md").write_text(
            "# Unbounded Legacy Bypass\n", encoding="utf-8"
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn("013-bypass.md", res.stdout)

        # With legacy_max_number=-1 (fresh bootstrap), even 001 without YAML fails
        (self.repo / "docs" / "plans" / "013-bypass.md").unlink()
        (self.repo / "sdlc-guard.json").write_text(
            '{"legacy_max_number": -1}\n', encoding="utf-8"
        )
        res_strict = _run_check(self.repo)
        self.assertEqual(res_strict.returncode, 1)
        self.assertIn("012-grandfathered.md", res_strict.stdout)

    def test_require_plan_for_code_blocks_historical_only_plans_and_allows_active_or_branch_shipped(
        self,
    ):
        # Seed main with an already-shipped historical plan (simulates cloning project-start)
        self._write_valid_chain(plan_status="shipped", boxes="- [x] Historical\n")
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "seed historical shipped plan on main")
        _git(self.repo, "checkout", "-b", "feat/unplanned-code")

        # Modifying app/ or src/ with only historical shipped plans MUST fail (--staged and --base)
        (self.repo / "app").mkdir()
        (self.repo / "app" / "service.py").write_text("x = 1\n", encoding="utf-8")
        _git(self.repo, "add", "--", "app/service.py")

        res_staged = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_staged.returncode, 1)
        self.assertIn("app/service.py", res_staged.stdout)

        _git(self.repo, "commit", "-m", "unplanned code change")
        res_branch = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(res_branch.returncode, 1)
        self.assertIn("app/service.py", res_branch.stdout)

        # Adding an active in-progress plan on this branch satisfies --require-plan-for-code
        (self.repo / "docs" / "intent" / "2026-12-01-beta-intent.md").write_text(
            "---\nslug: beta\nkind: intent\nstatus: accepted\n---\n# Beta\n", encoding="utf-8"
        )
        (self.repo / "docs" / "specs" / "2026-12-01-beta-design.md").write_text(
            "---\nslug: beta\nkind: spec\nstatus: approved\n---\n# Beta Spec\n", encoding="utf-8"
        )
        beta_spec = "docs/specs/" + "2026-12-01-beta-design.md"
        beta_plan = self.repo / "docs" / "plans" / "2026-12-01-beta-phase-1.md"
        beta_plan.write_text(
            f"---\nslug: beta\nkind: plan\nstatus: in-progress\nparent: {beta_spec}\n---\n- [ ] Task\n",
            encoding="utf-8",
        )
        res_active = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(res_active.returncode, 0, res_active.stdout + res_active.stderr)

        # Stamping that branch plan as shipped with a commit from this branch still passes --base main
        branch_sha = _git(self.repo, "rev-parse", "--short", "HEAD").stdout.strip()
        beta_plan.write_text(
            f"---\nslug: beta\nkind: plan\nstatus: shipped\nparent: {beta_spec}\n"
            f"shipped: {branch_sha}\n---\n- [x] Task\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", "--", "docs")
        # Staged diff has only docs/ (no code) -> --staged passes too
        res_docs_staged = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_docs_staged.returncode, 0, res_docs_staged.stdout + res_docs_staged.stderr)
        _git(self.repo, "commit", "-m", "stamp beta shipped")
        res_shipped_branch = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(
            res_shipped_branch.returncode, 0, res_shipped_branch.stdout + res_shipped_branch.stderr
        )


if __name__ == "__main__":
    unittest.main()
