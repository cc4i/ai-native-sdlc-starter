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


def _run_check(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK_SCRIPT), "--repo", str(repo)],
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


if __name__ == "__main__":
    unittest.main()
