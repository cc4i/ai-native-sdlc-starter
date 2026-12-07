"""
Bidirectional unit tests for YAML front-matter docs chain verifier (scripts/check_docs_chain.py).
"""

import datetime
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
        for sub in ("intent", "specs", "plans", "reports"):
            (self.repo / "docs" / sub).mkdir(parents=True, exist_ok=True)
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

    def test_review_reports_are_validated(self):
        self._write_valid_chain()
        reviews = self.repo / "docs" / "reviews"
        reviews.mkdir(parents=True, exist_ok=True)
        (reviews / "README.md").write_text("# Reviews\n", encoding="utf-8")
        (reviews / "2026-11-30-alpha-review.md").write_text(
            "---\nslug: alpha\nkind: report\nstatus: bogus\n---\n# Review\n", encoding="utf-8"
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("2026-11-30-alpha-review.md", res.stdout + res.stderr)
        (reviews / "2026-11-30-alpha-review.md").write_text(
            "---\nslug: alpha\nkind: report\nstatus: final\n---\n# Review\n", encoding="utf-8"
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_unfilled_spec_template_fails_alternatives_gate(self):
        template = (
            Path(__file__).resolve().parent.parent.parent / "docs" / "templates" / "spec.template.md"
        ).read_text(encoding="utf-8")
        (self.repo / "docs" / "intent" / "2026-12-05-tpl-intent.md").write_text(
            "---\nslug: tpl\nkind: intent\nstatus: accepted\n---\n# Tpl\n", encoding="utf-8"
        )
        (self.repo / "docs" / "specs" / "2026-12-05-tpl-design.md").write_text(
            template.replace("[feature-slug]", "tpl"), encoding="utf-8"
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("Alternatives Considered", res.stdout + res.stderr)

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

    def test_spec_mermaid_diagram_gate_enforced_from_cutoff_and_configurable(self):
        # Historical 2026-11-30 spec without Mermaid passes under default cutoff (2026-12-02)
        self._write_valid_chain()
        self.assertEqual(_run_check(self.repo).returncode, 0)

        # Fresh repos setting spec_mermaid_since: "" fail even on 2026-11-30 Mermaid-less specs
        (self.repo / "sdlc-guard.json").write_text(
            '{"require_spec_mermaid": true, "spec_mermaid_since": ""}\n',
            encoding="utf-8",
        )
        res_strict = _run_check(self.repo)
        self.assertEqual(res_strict.returncode, 1)
        self.assertIn("architecture", res_strict.stdout.lower())

        # Restore default cutoff for dated 2026-12-02 checks
        (self.repo / "sdlc-guard.json").unlink()
        gamma_intent = self.repo / "docs" / "intent" / "2026-12-02-gamma-intent.md"
        gamma_spec = self.repo / "docs" / "specs" / "2026-12-02-gamma-design.md"
        gamma_intent.write_text(
            "---\nslug: gamma\nkind: intent\nstatus: accepted\n---\n# Gamma\n",
            encoding="utf-8",
        )

        # 1. Missing any Mermaid block -> fail
        gamma_spec.write_text(
            "---\nslug: gamma\nkind: spec\nstatus: approved\n---\n# Gamma Spec\nNo diagrams\n",
            encoding="utf-8",
        )
        res_none = _run_check(self.repo)
        self.assertEqual(res_none.returncode, 1)
        self.assertIn("mermaid", res_none.stdout.lower())

        # 2. Only sequenceDiagram (no architecture flowchart/graph) -> fail on missing architecture
        gamma_spec.write_text(
            "---\nslug: gamma\nkind: spec\nstatus: approved\n---\n# Gamma Spec\n"
            "```mermaid\nsequenceDiagram\n    Alice->>Bob: Hi\n```\n",
            encoding="utf-8",
        )
        res_seq_only = _run_check(self.repo)
        self.assertEqual(res_seq_only.returncode, 1)
        self.assertIn("architecture", res_seq_only.stdout.lower())

        # 3. Only flowchart LR (no sequenceDiagram and no N/A in Sequence Diagram section) -> fail
        gamma_spec.write_text(
            "---\nslug: gamma\nkind: spec\nstatus: approved\n---\n# Gamma Spec\n"
            "```mermaid\nflowchart LR\n    A --> B\n```\n",
            encoding="utf-8",
        )
        res_arch_only = _run_check(self.repo)
        self.assertEqual(res_arch_only.returncode, 1)
        self.assertIn("sequencediagram", res_arch_only.stdout.lower())

        # 4. Flowchart + explicit N/A inside Sequence Diagram section -> pass
        gamma_spec.write_text(
            "---\nslug: gamma\nkind: spec\nstatus: approved\n---\n# Gamma Spec\n"
            "### 3.1 System Architecture Diagram (Mermaid)\n"
            "```mermaid\nflowchart LR\n    A --> B\n```\n"
            "### 3.2 Sequence Diagram for Complex Flows (Mermaid)\n"
            "N/A: single-hop flow covered by Section 3.1\n",
            encoding="utf-8",
        )
        res_na = _run_check(self.repo)
        self.assertEqual(res_na.returncode, 0, res_na.stdout + res_na.stderr)

        # 5. Flowchart + sequenceDiagram -> pass
        gamma_spec.write_text(
            "---\nslug: gamma\nkind: spec\nstatus: approved\n---\n# Gamma Spec\n"
            "```mermaid\nflowchart LR\n    A --> B\n```\n"
            "```mermaid\nsequenceDiagram\n    A->>B: Call\n```\n",
            encoding="utf-8",
        )
        res_both = _run_check(self.repo)
        self.assertEqual(res_both.returncode, 0, res_both.stdout + res_both.stderr)

        # 6. Superseded spec dated 2026-12-02 without Mermaid -> pass
        gamma_spec.write_text(
            "---\nslug: gamma\nkind: spec\nstatus: superseded\n---\n# Old Gamma\n",
            encoding="utf-8",
        )
        res_superseded = _run_check(self.repo)
        self.assertEqual(res_superseded.returncode, 0, res_superseded.stdout + res_superseded.stderr)

        # 7. Opt-out via require_spec_mermaid: false -> pass on Mermaid-less 2026-12-02 spec
        gamma_spec.write_text(
            "---\nslug: gamma\nkind: spec\nstatus: approved\n---\n# Gamma Spec\nNo diagrams\n",
            encoding="utf-8",
        )
        (self.repo / "sdlc-guard.json").write_text(
            '{"require_spec_mermaid": false}\n',
            encoding="utf-8",
        )
        res_opt_out = _run_check(self.repo)
        self.assertEqual(res_opt_out.returncode, 0, res_opt_out.stdout + res_opt_out.stderr)

    def test_spec_alternatives_gate_enforced_with_cutoff_and_placeholder_rejection(self):
        (self.repo / "sdlc-guard.json").write_text(
            '{"require_spec_mermaid": true, "spec_mermaid_since": "2026-12-02", '
            '"require_spec_alternatives": true, "spec_alternatives_since": "2026-12-03"}\n',
            encoding="utf-8",
        )
        # 1. Pre-cutoff 2026-12-02 spec without Alternatives -> pass
        pre_spec = self.repo / "docs" / "specs" / "2026-12-02-pre-alt-design.md"
        pre_spec.write_text(
            "---\nslug: pre-alt\nkind: spec\nstatus: approved\n---\n# Pre\n"
            "```mermaid\nflowchart LR\n    A --> B\n```\n"
            "```mermaid\nsequenceDiagram\n    A->>B: Call\n```\n",
            encoding="utf-8",
        )
        self.assertEqual(_run_check(self.repo).returncode, 0)

        # 2. Spec dated 2026-12-03 missing Alternatives Considered -> fail
        cur_spec = self.repo / "docs" / "specs" / "2026-12-03-alt-design.md"
        cur_spec.write_text(
            "---\nslug: alt\nkind: spec\nstatus: approved\n---\n# Alt Spec\n"
            "```mermaid\nflowchart LR\n    A --> B\n```\n"
            "```mermaid\nsequenceDiagram\n    A->>B: Call\n```\n",
            encoding="utf-8",
        )
        res_missing = _run_check(self.repo)
        self.assertEqual(res_missing.returncode, 1)
        self.assertIn("Alternatives Considered", res_missing.stdout)

        # 3. Spec with empty placeholder Alternatives section -> fail
        cur_spec.write_text(
            "---\nslug: alt\nkind: spec\nstatus: approved\n---\n# Alt Spec\n"
            "```mermaid\nflowchart LR\n    A --> B\n```\n"
            "```mermaid\nsequenceDiagram\n    A->>B: Call\n```\n"
            "## 4. Alternatives Considered & Trade-Offs\n"
            "*Document options.*\n"
            "<!-- comment only -->\n"
            "1. **[Rejected Option Name]**: [Brief summary].\n",
            encoding="utf-8",
        )
        res_placeholder = _run_check(self.repo)
        self.assertEqual(res_placeholder.returncode, 1)

        # 4. Spec with substantive rejected option -> pass
        cur_spec.write_text(
            "---\nslug: alt\nkind: spec\nstatus: approved\n---\n# Alt Spec\n"
            "```mermaid\nflowchart LR\n    A --> B\n```\n"
            "```mermaid\nsequenceDiagram\n    A->>B: Call\n```\n"
            "## 4. Alternatives Considered & Trade-Offs\n"
            "1. Store state in an unindexed JSON blob: rejected due to slow query scans.\n",
            encoding="utf-8",
        )
        res_ok = _run_check(self.repo)
        self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)

        # 5. Superseded spec without Alternatives -> pass
        cur_spec.write_text(
            "---\nslug: alt\nkind: spec\nstatus: superseded\n---\n# Old Alt\n",
            encoding="utf-8",
        )
        self.assertEqual(_run_check(self.repo).returncode, 0)

        # 6. Opt-out via require_spec_alternatives: false -> pass
        cur_spec.write_text(
            "---\nslug: alt\nkind: spec\nstatus: approved\n---\n# Alt Spec\n"
            "```mermaid\nflowchart LR\n    A --> B\n```\n"
            "```mermaid\nsequenceDiagram\n    A->>B: Call\n```\n",
            encoding="utf-8",
        )
        (self.repo / "sdlc-guard.json").write_text(
            '{"require_spec_mermaid": true, "spec_mermaid_since": "2026-12-02", "require_spec_alternatives": false}\n',
            encoding="utf-8",
        )
        self.assertEqual(_run_check(self.repo).returncode, 0)

    def test_v5_staged_followup_allowed_after_branch_shipped_and_historical_blocked(self):
        self._write_valid_chain(plan_status="shipped", boxes="- [x] Historical\n")
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "seed historical shipped plan on main")
        _git(self.repo, "checkout", "-b", "feat/followup-fix")

        # Stage code with only historical shipped plan -> MUST fail --staged
        (self.repo / "app").mkdir()
        (self.repo / "app" / "service.py").write_text("x = 1\n", encoding="utf-8")
        _git(self.repo, "add", "--", "app/service.py")
        self.assertEqual(_run_check(self.repo, "--require-plan-for-code", "--staged").returncode, 1)

        # Land implementation + stamp branch plan shipped cleanly on feat/followup-fix
        (self.repo / "docs" / "intent" / "2026-12-01-beta-intent.md").write_text(
            "---\nslug: beta\nkind: intent\nstatus: accepted\n---\n# Beta\n", encoding="utf-8"
        )
        (self.repo / "docs" / "specs" / "2026-12-01-beta-design.md").write_text(
            "---\nslug: beta\nkind: spec\nstatus: approved\n---\n# Beta Spec\n", encoding="utf-8"
        )
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "impl beta")
        branch_sha = _git(self.repo, "rev-parse", "--short", "HEAD").stdout.strip()
        beta_spec = "docs/specs/" + "2026-12-01-beta-design.md"
        (self.repo / "docs" / "plans" / "2026-12-01-beta-phase-1.md").write_text(
            f"---\nslug: beta\nkind: plan\nstatus: shipped\nparent: {beta_spec}\n"
            f"shipped: {branch_sha}\n---\n- [x] Task\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "stamp beta shipped")

        # Now stage ONLY a follow-up fix to app/service.py (without re-staging docs/plans/)
        (self.repo / "app" / "service.py").write_text("x = 2\n", encoding="utf-8")
        _git(self.repo, "add", "--", "app/service.py")
        res_followup = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_followup.returncode, 0, res_followup.stdout + res_followup.stderr)

    def test_v6_citations_skip_tests_and_reviews_while_enforcing_docs_and_src(self):
        self._write_valid_chain()
        (self.repo / "tests" / "unit").mkdir(parents=True, exist_ok=True)
        (self.repo / "tests" / "unit" / "test_fixture.py").write_text(
            '# fixture docs/specs/' + '2026-12-03-ghost-design.md\n', encoding="utf-8"
        )
        (self.repo / "docs" / "reviews").mkdir(parents=True, exist_ok=True)
        (self.repo / "docs" / "reviews" / "2026-12-03-audit.md").write_text(
            "---\nslug: alpha\nkind: report\nstatus: final\n---\n"
            "Review note docs/plans/" + "2026-12-03-ghost-plan.md\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", "--", "tests/unit/test_fixture.py", "docs/reviews/2026-12-03-audit.md")
        res_skip = _run_check(self.repo)
        self.assertEqual(res_skip.returncode, 0, res_skip.stdout + res_skip.stderr)

        (self.repo / "src").mkdir(exist_ok=True)
        (self.repo / "src" / "broken.py").write_text(
            '# ref docs/specs/' + '2026-12-03-ghost-design.md\n', encoding="utf-8"
        )
        _git(self.repo, "add", "--", "src/broken.py")
        res_fail = _run_check(self.repo)
        self.assertEqual(res_fail.returncode, 1)
        self.assertIn("src/broken.py", res_fail.stdout)

    def test_v5_detached_head_pr_merge_ref_allows_branch_shipped_and_denies_main(self):
        # Seed main with a valid historical shipped plan
        (self.repo / "docs" / "intent" / "2026-12-01-alpha-intent.md").write_text(
            "---\nslug: alpha\nkind: intent\nstatus: accepted\n---\n# Alpha\n", encoding="utf-8"
        )
        (self.repo / "docs" / "specs" / "2026-12-01-alpha-design.md").write_text(
            "---\nslug: alpha\nkind: spec\nstatus: approved\n---\n# Alpha Spec\n", encoding="utf-8"
        )
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "impl alpha on main")
        alpha_sha = _git(self.repo, "rev-parse", "--short", "HEAD").stdout.strip()
        alpha_spec = "docs/specs/" + "2026-12-01-alpha-design.md"
        (self.repo / "docs" / "plans" / "2026-12-01-alpha-phase-1.md").write_text(
            f"---\nslug: alpha\nkind: plan\nstatus: shipped\nparent: {alpha_spec}\n"
            f"shipped: {alpha_sha}\n---\n- [x] Done\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "stamp alpha shipped on main")
        _git(self.repo, "branch", "-M", "main")

        # Branch off main, implement beta, stamp beta shipped, add follow-up fix commit
        _git(self.repo, "checkout", "-b", "feat/pr-ref")
        (self.repo / "docs" / "intent" / "2026-12-03-beta-intent.md").write_text(
            "---\nslug: beta\nkind: intent\nstatus: accepted\n---\n# Beta\n", encoding="utf-8"
        )
        (self.repo / "docs" / "specs" / "2026-12-03-beta-design.md").write_text(
            "---\nslug: beta\nkind: spec\nstatus: approved\n---\n# Beta Spec\n\n"
            "### 3.1 System Architecture Diagram (Mermaid)\n"
            "```mermaid\nflowchart LR\n    A --> B\n```\n\n"
            "### 3.2 Sequence Diagram for Complex Flows (Mermaid)\n"
            "N/A: single-hop detached ref check.\n\n"
            "## Alternatives Considered\n"
            "- Skip detached HEAD checks: rejected because main detaches too.\n",
            encoding="utf-8",
        )
        (self.repo / "src").mkdir(exist_ok=True)
        (self.repo / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
        _git(self.repo, "add", "--", "docs", "src/app.py")
        _git(self.repo, "commit", "-m", "impl beta")
        beta_sha = _git(self.repo, "rev-parse", "--short", "HEAD").stdout.strip()
        beta_spec = "docs/specs/" + "2026-12-03-beta-design.md"
        (self.repo / "docs" / "plans" / "2026-12-03-beta-phase-1.md").write_text(
            f"---\nslug: beta\nkind: plan\nstatus: shipped\nparent: {beta_spec}\n"
            f"shipped: {beta_sha}\n---\n- [x] Task\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "stamp beta shipped")
        (self.repo / "src" / "app.py").write_text("x = 2\n", encoding="utf-8")
        _git(self.repo, "add", "--", "src/app.py")
        _git(self.repo, "commit", "-m", "follow-up fix after shipping plan")

        # CI pull_request checkout puts HEAD in detached state against --base main
        _git(self.repo, "checkout", "--detach", "HEAD")
        res_pr_detached = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(
            res_pr_detached.returncode,
            0,
            res_pr_detached.stdout + res_pr_detached.stderr,
        )

        # Detached HEAD sitting on main with only historical shipped plan must still fail
        _git(self.repo, "checkout", "--detach", "main")
        (self.repo / "src").mkdir(exist_ok=True)
        (self.repo / "src" / "main_edit.py").write_text("y = 1\n", encoding="utf-8")
        _git(self.repo, "add", "--", "src/main_edit.py")
        res_main_detached = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_main_detached.returncode, 1)

    def test_require_plan_for_code_enforces_protected_paths_for_modify_delete_and_rename(self):
        # Seed main with protected files (outside code_prefixes) and guard config
        (self.repo / "tests").mkdir(exist_ok=True)
        (self.repo / "tests" / "conftest.py").write_text("# conftest\n", encoding="utf-8")
        (self.repo / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
        (self.repo / ".github" / "workflows" / "ci.yml").write_text("name: CI\n", encoding="utf-8")
        (self.repo / "sdlc-guard.json").write_text(
            '{"protected_paths": ["tests/conftest.py", ".github/workflows/"]}\n',
            encoding="utf-8",
        )
        _git(self.repo, "add", "--", "tests/conftest.py", ".github/workflows/ci.yml", "sdlc-guard.json")
        _git(self.repo, "commit", "-m", "seed protected files")

        # Branch off with an active in-progress plan
        _git(self.repo, "checkout", "-b", "feat/prot-modify")
        self._write_valid_chain(plan_status="in-progress", boxes="- [ ] Task\n")
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "add active plan")

        # 1. Modifying protected_paths outside code_prefixes MUST fail both --staged and --base main
        (self.repo / "tests" / "conftest.py").write_text("# modified\n", encoding="utf-8")
        _git(self.repo, "add", "--", "tests/conftest.py")
        res_mod_staged = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_mod_staged.returncode, 1)
        self.assertIn("protected_paths", res_mod_staged.stdout)
        self.assertIn("tests/conftest.py", res_mod_staged.stdout)

        _git(self.repo, "commit", "-m", "modify protected")
        res_mod_base = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(res_mod_base.returncode, 1)
        self.assertIn("protected_paths", res_mod_base.stdout)
        self.assertIn("tests/conftest.py", res_mod_base.stdout)

        # 2. Staged deletion (git rm) of protected_paths MUST fail both --staged and --base main
        _git(self.repo, "checkout", "main")
        _git(self.repo, "checkout", "-b", "feat/prot-delete")
        self._write_valid_chain(plan_status="in-progress", boxes="- [ ] Task\n")
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "add active plan")
        _git(self.repo, "rm", "--", "tests/conftest.py")
        res_del_staged = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_del_staged.returncode, 1)
        self.assertIn("protected_paths", res_del_staged.stdout)
        self.assertIn("tests/conftest.py", res_del_staged.stdout)

        _git(self.repo, "commit", "-m", "delete protected")
        res_del_base = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(res_del_base.returncode, 1)
        self.assertIn("protected_paths", res_del_base.stdout)
        self.assertIn("tests/conftest.py", res_del_base.stdout)

        # 3. Rename (git mv) of protected_paths MUST fail both --staged, dirty --base, and committed --base
        _git(self.repo, "checkout", "main")
        _git(self.repo, "checkout", "-b", "feat/prot-rename")
        self._write_valid_chain(plan_status="in-progress", boxes="- [ ] Task\n")
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "add active plan")
        _git(self.repo, "mv", "tests/conftest.py", "tests/moved.py")
        res_mv_staged = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_mv_staged.returncode, 1)
        self.assertIn("protected_paths", res_mv_staged.stdout)
        self.assertIn("tests/conftest.py", res_mv_staged.stdout)

        res_mv_dirty_base = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(res_mv_dirty_base.returncode, 1)
        self.assertIn("protected_paths", res_mv_dirty_base.stdout)
        self.assertIn("tests/conftest.py", res_mv_dirty_base.stdout)

        _git(self.repo, "commit", "-m", "rename protected")
        res_mv_base = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(res_mv_base.returncode, 1)
        self.assertIn("protected_paths", res_mv_base.stdout)
        self.assertIn("tests/conftest.py", res_mv_base.stdout)

        # 4. Directory protected_paths rule (.github/workflows/) also enforced
        _git(self.repo, "checkout", "main")
        _git(self.repo, "checkout", "-b", "feat/prot-dir")
        self._write_valid_chain(plan_status="in-progress", boxes="- [ ] Task\n")
        (self.repo / ".github" / "workflows" / "ci.yml").write_text("name: Evil\n", encoding="utf-8")
        _git(self.repo, "add", "--", ".github/workflows/ci.yml")
        res_dir = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_dir.returncode, 1)
        self.assertIn("protected_paths", res_dir.stdout)
        self.assertIn(".github/workflows/ci.yml", res_dir.stdout)
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "modify protected dir")

        # 5. Modifying non-protected code with active plan while protected files stay untouched -> PASS
        _git(self.repo, "checkout", "main")
        _git(self.repo, "checkout", "-b", "feat/prot-clean")
        self._write_valid_chain(plan_status="in-progress", boxes="- [ ] Task\n")
        (self.repo / "src").mkdir(exist_ok=True)
        (self.repo / "src" / "clean.py").write_text("ok = True\n", encoding="utf-8")
        _git(self.repo, "add", "--", "docs", "src/clean.py")
        res_clean_staged = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(
            res_clean_staged.returncode, 0, res_clean_staged.stdout + res_clean_staged.stderr
        )
        _git(self.repo, "commit", "-m", "clean change")
        res_clean_base = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(res_clean_base.returncode, 0, res_clean_base.stdout + res_clean_base.stderr)

    def test_require_plan_for_code_enforces_plan_file_boundary_active_shipped_and_empty(self):
        (self.repo / "sdlc-guard.json").write_text(
            '{"protected_paths": ["tests/conftest.py"], "enforce_plan_file_boundary": true}\n',
            encoding="utf-8",
        )
        _git(self.repo, "add", "--", "sdlc-guard.json")
        _git(self.repo, "commit", "-m", "enable boundary")

        _git(self.repo, "checkout", "-b", "feat/boundary")
        (self.repo / "docs" / "intent" / "2026-11-30-alpha-intent.md").write_text(
            "---\nslug: alpha\nkind: intent\nstatus: accepted\n---\n# Alpha\n",
            encoding="utf-8",
        )
        (self.repo / "docs" / "specs" / "2026-11-30-alpha-design.md").write_text(
            "---\nslug: alpha\nkind: spec\nstatus: approved\n---\n# Alpha Spec\n",
            encoding="utf-8",
        )
        spec_rel = "docs/specs/" + "2026-11-30-alpha-design.md"
        plan_path = self.repo / "docs" / "plans" / "2026-11-30-alpha-phase-1.md"
        plan_body = (
            "# Alpha Plan\n\n"
            "## 2. File Change Map\n\n"
            "| Path | Change Type | Purpose |\n"
            "| :--- | :--- | :--- |\n"
            "| `src/billing/invoice.py` | Create | Invoice core |\n"
            "| `src/api/*.py` | Modify | API routes |\n"
            "| `app/routes/` | Create | Router |\n\n"
        )
        plan_path.write_text(
            f"---\nslug: alpha\nkind: plan\nstatus: in-progress\nparent: {spec_rel}\n---\n"
            f"{plan_body}- [ ] Task\n",
            encoding="utf-8",
        )

        # 1. Listed exact, glob, and directory targets -> PASS (--staged and --base main)
        (self.repo / "src" / "billing").mkdir(parents=True, exist_ok=True)
        (self.repo / "src" / "api").mkdir(parents=True, exist_ok=True)
        (self.repo / "app" / "routes").mkdir(parents=True, exist_ok=True)
        (self.repo / "src" / "billing" / "invoice.py").write_text("x = 1\n", encoding="utf-8")
        (self.repo / "src" / "api" / "v1.py").write_text("y = 2\n", encoding="utf-8")
        (self.repo / "app" / "routes" / "health.py").write_text("z = 3\n", encoding="utf-8")
        _git(
            self.repo,
            "add",
            "--",
            "docs",
            "src/billing/invoice.py",
            "src/api/v1.py",
            "app/routes/health.py",
        )
        res_ok_staged = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_ok_staged.returncode, 0, res_ok_staged.stdout + res_ok_staged.stderr)
        _git(self.repo, "commit", "-m", "implement allowed files")
        res_ok_base = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(res_ok_base.returncode, 0, res_ok_base.stdout + res_ok_base.stderr)

        # 2. Unlisted code path -> FAIL (--staged and --base main)
        (self.repo / "src" / "other").mkdir(parents=True, exist_ok=True)
        (self.repo / "src" / "other" / "unrelated.py").write_text("bad = 1\n", encoding="utf-8")
        _git(self.repo, "add", "--", "src/other/unrelated.py")
        res_bad_staged = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_bad_staged.returncode, 1)
        self.assertIn("File Change Map", res_bad_staged.stdout)
        self.assertIn("src/other/unrelated.py", res_bad_staged.stdout)
        res_bad_base = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(res_bad_base.returncode, 1)
        self.assertIn("File Change Map", res_bad_base.stdout)
        self.assertIn("src/other/unrelated.py", res_bad_base.stdout)

        # Clean up unlisted file
        _git(self.repo, "reset", "HEAD", "--", "src/other/unrelated.py")
        (self.repo / "src" / "other" / "unrelated.py").unlink()

        # 3. Active plan with empty File Change Map -> FAIL citing missing File Change Map target paths
        plan_path.write_text(
            f"---\nslug: alpha\nkind: plan\nstatus: in-progress\nparent: {spec_rel}\n---\n"
            "# Alpha Plan\n\n## 2. File Change Map\n\n| Path | Change Type |\n| :--- | :--- |\n\n- [ ] Task\n",
            encoding="utf-8",
        )
        res_empty = _run_check(self.repo, "--require-plan-for-code", "--base", "main")
        self.assertEqual(res_empty.returncode, 1)
        self.assertIn("File Change Map", res_empty.stdout)

        # 4. Branch-shipped plan with File Change Map: listed follow-up passes, unlisted fails
        impl_sha = _git(self.repo, "rev-parse", "--short", "HEAD").stdout.strip()
        plan_path.write_text(
            f"---\nslug: alpha\nkind: plan\nstatus: shipped\nparent: {spec_rel}\n"
            f"shipped: {impl_sha}\n---\n{plan_body}- [x] Task\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", "--", "docs")
        _git(self.repo, "commit", "-m", "stamp shipped")

        (self.repo / "src" / "billing" / "invoice.py").write_text("x = 2\n", encoding="utf-8")
        _git(self.repo, "add", "--", "src/billing/invoice.py")
        res_shipped_ok = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_shipped_ok.returncode, 0, res_shipped_ok.stdout + res_shipped_ok.stderr)

        (self.repo / "src" / "other" / "unrelated.py").write_text("bad = 2\n", encoding="utf-8")
        _git(self.repo, "add", "--", "src/other/unrelated.py")
        res_shipped_bad = _run_check(self.repo, "--require-plan-for-code", "--staged")
        self.assertEqual(res_shipped_bad.returncode, 1)
        self.assertIn("File Change Map", res_shipped_bad.stdout)
        self.assertIn("src/other/unrelated.py", res_shipped_bad.stdout)

    def test_crlf_front_matter_is_parsed(self):
        for sub in ("intent", "specs", "plans", "reports"):
            (self.repo / "docs" / sub).mkdir(parents=True, exist_ok=True)
        (self.repo / "docs" / "intent" / "2026-11-30-crlf-intent.md").write_bytes(
            b"---\r\nslug: crlf\r\nkind: intent\r\nstatus: accepted\r\n---\r\n# CRLF Intent\r\n"
        )
        (self.repo / "docs" / "specs" / "2026-11-30-crlf-design.md").write_bytes(
            b'---\r\nslug: "crlf"\r\nkind: spec\r\nstatus: \'approved\' # note\r\n---\r\n# CRLF Spec\r\n'
        )
        spec_rel = "docs/specs/" + "2026-11-30-crlf-design.md"
        (self.repo / "docs" / "plans" / "2026-11-30-crlf-plan.md").write_bytes(
            f"---\r\nslug: crlf\r\nkind: plan\r\nstatus: shipped\r\nparent: {spec_rel}\r\n"
            f"shipped: {self.sha}\r\n---\r\n- [x] Done\r\n".encode("utf-8")
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertNotIn("no YAML front matter block", res.stdout)

    def test_malformed_front_matter_reports(self):
        (self.repo / "docs" / "specs").mkdir(parents=True, exist_ok=True)
        spec_path = self.repo / "docs" / "specs" / "2026-11-30-malformed-design.md"

        spec_path.write_text(
            "---\nslug: malformed\nkind: spec\nstatus: draft\n# unclosed\n",
            encoding="utf-8",
        )
        res_unclosed_block = _run_check(self.repo)
        self.assertEqual(res_unclosed_block.returncode, 1)
        self.assertIn("no YAML front matter block", res_unclosed_block.stdout)

        spec_path.write_text(
            '---\nslug: malformed\nkind: spec\nstatus: "draft\n---\n# Body\n',
            encoding="utf-8",
        )
        res_unclosed_quote = _run_check(self.repo)
        self.assertEqual(res_unclosed_quote.returncode, 1)
        self.assertIn('status `"draft` is not one of: approved, draft, superseded', res_unclosed_quote.stdout)

    def _write_dated_spec_and_plan(
        self,
        *,
        file_date: str,
        slug: str = "stamp",
        spec_status: str = "approved",
        spec_extra: str = "",
        plan_status: str = "approved",
        plan_parent: str | None = None,
        plan_extra: str = "",
        boxes: str = "- [ ] Task\n",
    ) -> tuple[Path, Path]:
        for sub in ("intent", "specs", "plans"):
            (self.repo / "docs" / sub).mkdir(parents=True, exist_ok=True)
        (self.repo / "docs" / "intent" / f"{file_date}-{slug}-intent.md").write_text(
            f"---\nslug: {slug}\nkind: intent\nstatus: accepted\n---\n# {slug}\n",
            encoding="utf-8",
        )
        spec_path = self.repo / "docs" / "specs" / f"{file_date}-{slug}-design.md"
        spec_path.write_text(
            f"---\nslug: {slug}\nkind: spec\nstatus: {spec_status}\n{spec_extra}---\n"
            f"# {slug} Spec\n\n"
            "### 3.1 System Architecture Diagram (Mermaid)\n"
            "```mermaid\nflowchart LR\n    A --> B\n```\n"
            "### 3.2 Sequence Diagram for Complex Flows (Mermaid)\n"
            "N/A: single-hop check.\n"
            "## 4. Alternatives Considered & Trade-Offs\n"
            "1. Option A: declined for simplicity.\n",
            encoding="utf-8",
        )
        parent_val = plan_parent if plan_parent is not None else f"docs/specs/{file_date}-{slug}-design.md"
        shipped_line = f"shipped: {self.sha}\n" if plan_status == "shipped" else ""
        plan_boxes = "- [x] Done\n" if plan_status == "shipped" else boxes
        plan_path = self.repo / "docs" / "plans" / f"{file_date}-{slug}-plan.md"
        plan_path.write_text(
            f"---\nslug: {slug}\nkind: plan\nstatus: {plan_status}\n"
            f"parent: {parent_val}\n{shipped_line}{plan_extra}---\n# {slug} Plan\n\n{plan_boxes}",
            encoding="utf-8",
        )
        return spec_path, plan_path

    def test_approval_stamp_required_when_enabled(self):
        today = datetime.date.today().isoformat()
        (self.repo / "sdlc-guard.json").write_text(
            '{"require_approval_stamp": true, "approval_stamp_since": ""}\n',
            encoding="utf-8",
        )

        # Unstamped approved spec fails R1
        spec_path, plan_path = self._write_dated_spec_and_plan(
            file_date=today,
            spec_status="approved",
            plan_status="draft",
        )
        res_spec = _run_check(self.repo)
        self.assertEqual(res_spec.returncode, 1)
        self.assertIn(
            "status `approved` requires `approved_by:` and `approved_on:` front matter (AGENTS.md rule 2)",
            res_spec.stdout,
        )

        # Stamped spec + unstamped approved/in-progress/shipped plan fails R1
        stamp_lines = f"approved_by: Maintainer\napproved_on: {today}\n"
        for p_status in ("approved", "in-progress", "shipped"):
            with self.subTest(plan_status=p_status):
                self._write_dated_spec_and_plan(
                    file_date=today,
                    spec_status="approved",
                    spec_extra=stamp_lines,
                    plan_status=p_status,
                )
                res_plan = _run_check(self.repo)
                self.assertEqual(res_plan.returncode, 1)
                self.assertIn(
                    f"status `{p_status}` requires `approved_by:` and `approved_on:` front matter (AGENTS.md rule 2)",
                    res_plan.stdout,
                )

        # Both stamped -> passes and prints approval stamps count
        self._write_dated_spec_and_plan(
            file_date=today,
            spec_status="approved",
            spec_extra=stamp_lines,
            plan_status="in-progress",
            plan_extra=stamp_lines,
        )
        res_ok = _run_check(self.repo)
        self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)
        self.assertIn("2 approval stamps", res_ok.stdout)

        # Legacy numbered files are exempt from R1
        (self.repo / "docs" / "plans" / "001-legacy-plan.md").write_text(
            "---\nslug: leg\nkind: plan\nstatus: approved\nparent: none\n---\n- [ ] Task\n",
            encoding="utf-8",
        )
        res_leg = _run_check(self.repo)
        self.assertEqual(res_leg.returncode, 0, res_leg.stdout + res_leg.stderr)

    def test_approval_stamp_validation_rules(self):
        today_dt = datetime.date.today()
        t = today_dt.isoformat()
        t_minus_1 = (today_dt - datetime.timedelta(days=1)).isoformat()
        t_plus_1 = (today_dt + datetime.timedelta(days=1)).isoformat()
        t_plus_2 = (today_dt + datetime.timedelta(days=2)).isoformat()

        (self.repo / "sdlc-guard.json").write_text(
            '{"require_approval_stamp": true, "approval_stamp_since": ""}\n',
            encoding="utf-8",
        )

        # Valid boundary cases: tomorrow (T+1) and 200-char approval_ref pass
        self._write_dated_spec_and_plan(
            file_date=t,
            spec_status="approved",
            spec_extra=f"approved_by: Maintainer\napproved_on: {t_plus_1}\napproval_ref: {'r' * 200}\n",
            plan_status="draft",
        )
        res_boundary_ok = _run_check(self.repo)
        self.assertEqual(res_boundary_ok.returncode, 0, res_boundary_ok.stdout + res_boundary_ok.stderr)

        invalid_cases = [
            ("empty_approved_by", f"approved_by: \"\"\napproved_on: {t}\n", "approved_by and approved_on must both be set"),
            ("agent", f"approved_by: agent\napproved_on: {t}\n", "approved_by `agent` must name the approving human"),
            ("Claude", f"approved_by: Claude\napproved_on: {t}\n", "approved_by `Claude` must name the approving human"),
            ("@verifier", f"approved_by: @verifier\napproved_on: {t}\n", "approved_by `@verifier` must name the approving human"),
            ("TBD", f"approved_by: TBD\napproved_on: {t}\n", "approved_by `TBD` must name the approving human"),
            ("[name]", f"approved_by: \"[name]\"\napproved_on: {t}\n", "approved_by `[name]` must name the approving human"),
            ("too_long_by", f"approved_by: {'A' * 101}\napproved_on: {t}\n", "must name the approving human"),
            ("bad_month", "approved_by: Maintainer\napproved_on: 2026-13-01\n", "approved_on `2026-13-01` must be a real YYYY-MM-DD date"),
            ("us_date", "approved_by: Maintainer\napproved_on: 12/06/2026\n", "approved_on `12/06/2026` must be a real YYYY-MM-DD date"),
            ("before_file_date", f"approved_by: Maintainer\napproved_on: {t_minus_1}\n", f"approved_on {t_minus_1} is earlier than the artifact date {t}"),
            ("future_t_plus_2", f"approved_by: Maintainer\napproved_on: {t_plus_2}\n", f"approved_on {t_plus_2} is in the future"),
            ("ref_201_chars", f"approved_by: Maintainer\napproved_on: {t}\napproval_ref: {'x' * 201}\n", "approval_ref must be a single line of at most 200 characters"),
        ]
        for label, extra, expected_msg in invalid_cases:
            with self.subTest(case=label):
                self._write_dated_spec_and_plan(
                    file_date=t,
                    spec_status="approved",
                    spec_extra=extra,
                    plan_status="draft",
                )
                res = _run_check(self.repo)
                self.assertEqual(res.returncode, 1, f"Expected fail for {label}: {res.stdout}")
                self.assertIn(expected_msg, res.stdout)

    def test_plan_approval_not_before_spec(self):
        today_dt = datetime.date.today()
        t = today_dt.isoformat()
        t_minus_1 = (today_dt - datetime.timedelta(days=1)).isoformat()
        (self.repo / "sdlc-guard.json").write_text(
            '{"require_approval_stamp": true, "approval_stamp_since": ""}\n',
            encoding="utf-8",
        )
        self._write_dated_spec_and_plan(
            file_date=t_minus_1,
            spec_status="approved",
            spec_extra=f"approved_by: Maintainer\napproved_on: {t}\n",
            plan_status="approved",
            plan_extra=f"approved_by: Maintainer\napproved_on: {t_minus_1}\n",
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn(
            f"approved_on {t_minus_1} is earlier than parent spec approval {t}",
            res.stdout,
        )

    def test_draft_with_stamp_fails(self):
        today = datetime.date.today().isoformat()
        self._write_dated_spec_and_plan(
            file_date=today,
            spec_status="draft",
            spec_extra="approved_by: Maintainer\n",
            plan_status="abandoned",
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn(
            "draft artifact carries an approval stamp; remove it or promote the artifact",
            res.stdout,
        )

    def test_approval_stamp_since_grandfathering_and_absent_key(self):
        today_dt = datetime.date.today()
        t = today_dt.isoformat()
        t_plus_1 = (today_dt + datetime.timedelta(days=1)).isoformat()

        # Absent require_approval_stamp key (char): unstamped approved artifacts pass
        self._write_dated_spec_and_plan(
            file_date=t,
            spec_status="approved",
            plan_status="shipped",
        )
        res_absent = _run_check(self.repo)
        self.assertEqual(res_absent.returncode, 0, res_absent.stdout + res_absent.stderr)

        # Grandfathering: pre-cutoff artifacts without stamps pass when approval_stamp_since = T+1
        (self.repo / "sdlc-guard.json").write_text(
            f'{{"require_approval_stamp": true, "approval_stamp_since": "{t_plus_1}"}}\n',
            encoding="utf-8",
        )
        res_pre = _run_check(self.repo)
        self.assertEqual(res_pre.returncode, 0, res_pre.stdout + res_pre.stderr)

        # Even pre-cutoff, a present invalid stamp fails R2
        self._write_dated_spec_and_plan(
            file_date=t,
            spec_status="approved",
            spec_extra=f"approved_by: agent\napproved_on: {t}\n",
            plan_status="shipped",
        )
        res_pre_invalid = _run_check(self.repo)
        self.assertEqual(res_pre_invalid.returncode, 1)
        self.assertIn("approved_by `agent` must name the approving human", res_pre_invalid.stdout)

        # Artifacts dated on/after cutoff require stamps
        self._write_dated_spec_and_plan(
            file_date=t_plus_1,
            slug="post",
            spec_status="approved",
            plan_status="draft",
        )
        # Keep pre-cutoff clean
        self._write_dated_spec_and_plan(
            file_date=t,
            slug="stamp",
            spec_status="approved",
            plan_status="shipped",
        )
        res_post = _run_check(self.repo)
        self.assertEqual(res_post.returncode, 1)
        self.assertIn(f"docs/specs/{t_plus_1}-post-design.md", res_post.stdout)

    def test_invalid_approval_stamp_since_config(self):
        today = datetime.date.today().isoformat()
        (self.repo / "sdlc-guard.json").write_text(
            '{"require_approval_stamp": true, "approval_stamp_since": "2026-02-30"}\n',
            encoding="utf-8",
        )
        self._write_dated_spec_and_plan(
            file_date=today,
            spec_status="approved",
            plan_status="draft",
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 1)
        self.assertIn("sdlc-guard.json: approval_stamp_since must be YYYY-MM-DD or empty", res.stdout)
        # Invalid since treated as "" so today's spec also requires stamp
        self.assertIn("requires `approved_by:` and `approved_on:`", res.stdout)

    def test_restorative_plan_parent_none_passes(self):
        today = datetime.date.today().isoformat()
        for sub in ("intent", "plans"):
            (self.repo / "docs" / sub).mkdir(parents=True, exist_ok=True)
        (self.repo / "docs" / "intent" / f"{today}-fix-tally-off-by-one-intent.md").write_text(
            "---\nslug: fix-tally-off-by-one\nkind: intent\nstatus: accepted\n---\n# Fix\n",
            encoding="utf-8",
        )
        (self.repo / "docs" / "plans" / f"{today}-fix-tally-off-by-one-plan.md").write_text(
            f"---\nslug: fix-tally-off-by-one\nkind: plan\nstatus: approved\nparent: none\n"
            f"approved_by: Maintainer\napproved_on: {today}\n---\n- [ ] Regression test\n",
            encoding="utf-8",
        )
        res = _run_check(self.repo)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_allow_inherited_root_stamps_exempts_clean_root_import_and_rejects_modified_or_bad_sha(
        self,
    ):
        root_repo_tmp = tempfile.TemporaryDirectory(prefix="root_import_test_")
        self.addCleanup(root_repo_tmp.cleanup)
        root_repo = Path(root_repo_tmp.name)
        _git(root_repo, "init", "-b", "main")
        _git(root_repo, "config", "user.email", "test@example.com")
        _git(root_repo, "config", "user.name", "Test")
        for sub in ("intent", "specs", "plans", "reports"):
            (root_repo / "docs" / sub).mkdir(parents=True, exist_ok=True)
        (root_repo / "docs" / "intent" / "2026-10-01-legacy-intent.md").write_text(
            "---\nslug: legacy\nkind: intent\nstatus: accepted\n---\n# Legacy\n",
            encoding="utf-8",
        )
        (root_repo / "docs" / "specs" / "2026-10-01-legacy-design.md").write_text(
            "---\nslug: legacy\nkind: spec\nstatus: approved\n---\n# Legacy Spec\n",
            encoding="utf-8",
        )
        plan_path = root_repo / "docs" / "plans" / "2026-10-01-legacy-phase-1.md"
        spec_rel = "docs/specs/" + "2026-10-01-legacy-design.md"
        plan_path.write_text(
            f"---\nslug: legacy\nkind: plan\nstatus: shipped\nparent: {spec_rel}\n"
            "shipped: abc1234\n---\n- [x] Done\n",
            encoding="utf-8",
        )
        (root_repo / ".sdlc").mkdir(parents=True, exist_ok=True)
        (root_repo / ".sdlc" / "guard.json").write_text(
            '{"allow_inherited_root_stamps": false}\n', encoding="utf-8"
        )
        _git(root_repo, "add", "--", ".")
        _git(root_repo, "commit", "-m", "root import")

        # Without allow_inherited_root_stamps: fails
        res_off = _run_check(root_repo)
        self.assertEqual(res_off.returncode, 1)
        self.assertIn("not a commit in this repository", res_off.stdout)

        # Enable allow_inherited_root_stamps in clean root commit (uncommitted guard edit on guard.json only)
        (root_repo / ".sdlc" / "guard.json").write_text(
            '{"allow_inherited_root_stamps": true}\n', encoding="utf-8"
        )
        res_on = _run_check(root_repo)
        self.assertEqual(res_on.returncode, 0, res_on.stdout + res_on.stderr)
        self.assertIn("1", res_on.stdout)
        self.assertIn("exempted", res_on.stdout.lower())

        # Uncommitted edit to the inherited plan must NOT be exempted
        original_plan = plan_path.read_text(encoding="utf-8")
        plan_path.write_text(original_plan + "\nExtra note\n", encoding="utf-8")
        res_dirty = _run_check(root_repo)
        self.assertEqual(res_dirty.returncode, 1)
        self.assertIn("not a commit in this repository", res_dirty.stdout)

        # Restore clean plan and add a second commit modifying the plan without updating shipped SHA
        plan_path.write_text(original_plan, encoding="utf-8")
        _git(root_repo, "add", "--", ".sdlc/guard.json")
        _git(root_repo, "commit", "-m", "enable inherited root stamps")
        self.assertEqual(_run_check(root_repo).returncode, 0)

        plan_path.write_text(original_plan + "\nPost-import edit\n", encoding="utf-8")
        _git(root_repo, "add", "--", str(plan_path.relative_to(root_repo)))
        _git(root_repo, "commit", "-m", "edit imported plan")
        res_second_commit = _run_check(root_repo)
        self.assertEqual(res_second_commit.returncode, 1)
        self.assertIn("not a commit in this repository", res_second_commit.stdout)

        # Non-hex shipped SHA is still rejected even on a single root commit
        bad_repo_tmp = tempfile.TemporaryDirectory(prefix="root_bad_sha_")
        self.addCleanup(bad_repo_tmp.cleanup)
        bad_repo = Path(bad_repo_tmp.name)
        _git(bad_repo, "init", "-b", "main")
        _git(bad_repo, "config", "user.email", "test@example.com")
        _git(bad_repo, "config", "user.name", "Test")
        (bad_repo / "docs" / "plans").mkdir(parents=True, exist_ok=True)
        (bad_repo / ".sdlc").mkdir(parents=True, exist_ok=True)
        (bad_repo / ".sdlc" / "guard.json").write_text(
            '{"allow_inherited_root_stamps": true}\n', encoding="utf-8"
        )
        (bad_repo / "docs" / "plans" / "2026-10-01-bad-plan.md").write_text(
            "---\nslug: bad\nkind: plan\nstatus: shipped\nparent: none\nshipped: HEAD\n---\n- [x] Done\n",
            encoding="utf-8",
        )
        _git(bad_repo, "add", "--", ".")
        _git(bad_repo, "commit", "-m", "root bad sha")
        res_bad_sha = _run_check(bad_repo)
        self.assertEqual(res_bad_sha.returncode, 1)
        self.assertIn("not a commit SHA", res_bad_sha.stdout)

    def test_allow_inherited_root_stamps_shallow_clone_exits_cleanly(self):
        up_tmp = tempfile.TemporaryDirectory(prefix="shallow_up_")
        clone_tmp = tempfile.TemporaryDirectory(prefix="shallow_clone_")
        self.addCleanup(up_tmp.cleanup)
        self.addCleanup(clone_tmp.cleanup)
        up = Path(up_tmp.name)
        _git(up, "init", "-b", "main")
        _git(up, "config", "user.email", "test@example.com")
        _git(up, "config", "user.name", "Test")
        (up / "docs" / "plans").mkdir(parents=True, exist_ok=True)
        (up / ".sdlc").mkdir(parents=True, exist_ok=True)
        (up / ".sdlc" / "guard.json").write_text(
            '{"allow_inherited_root_stamps": true}\n', encoding="utf-8"
        )
        (up / "docs" / "plans" / "2026-10-01-root-plan.md").write_text(
            "---\nslug: root\nkind: plan\nstatus: shipped\nparent: none\nshipped: deadbeef\n---\n- [x] Done\n",
            encoding="utf-8",
        )
        _git(up, "add", "--", ".")
        _git(up, "commit", "-m", "root import")
        (up / "README.md").write_text("# Updated\n", encoding="utf-8")
        _git(up, "add", "README.md")
        _git(up, "commit", "-m", "second commit")

        shallow_dir = Path(clone_tmp.name) / "clone"
        _git(Path(clone_tmp.name), "clone", "--depth=1", f"file://{up}", str(shallow_dir))
        res = _run_check(shallow_dir)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("shallow clone", res.stdout)

    def test_feature_map_rule_from_cutoff_skips_legacy_and_undated_plans(self):
        (self.repo / "docs" / "FEATURE-MAP.md").write_text("# Feature Map\n", encoding="utf-8")
        (self.repo / ".sdlc").mkdir(parents=True, exist_ok=True)
        (self.repo / ".sdlc" / "guard.json").write_text(
            '{"feature_map_rule_from": "2026-12-07"}\n', encoding="utf-8"
        )
        # Undated YAML plan without FEATURE-MAP mention -> skipped
        (self.repo / "docs" / "plans" / "legacy-imported-plan.md").write_text(
            f"---\nslug: leg-imp\nkind: plan\nstatus: shipped\nparent: none\nshipped: {self.sha}\n---\n- [x] Done\n",
            encoding="utf-8",
        )
        # Pre-cutoff dated YAML plan without FEATURE-MAP mention -> skipped
        (self.repo / "docs" / "plans" / "2026-12-01-pre-cutoff-plan.md").write_text(
            f"---\nslug: pre-cut\nkind: plan\nstatus: shipped\nparent: none\nshipped: {self.sha}\n---\n- [x] Done\n",
            encoding="utf-8",
        )
        # On/after cutoff plan accounting for docs/FEATURE-MAP.md -> passes
        new_plan = self.repo / "docs" / "plans" / "2026-12-07-post-cutoff-plan.md"
        new_plan.write_text(
            f"---\nslug: post-cut\nkind: plan\nstatus: shipped\nparent: none\nshipped: {self.sha}\n---\n"
            "- [x] Update docs/FEATURE-MAP.md\n",
            encoding="utf-8",
        )
        res_ok = _run_check(self.repo)
        self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)

        # On/after cutoff plan missing docs/FEATURE-MAP.md -> fails
        new_plan.write_text(
            f"---\nslug: post-cut\nkind: plan\nstatus: shipped\nparent: none\nshipped: {self.sha}\n---\n"
            "- [x] Done\n",
            encoding="utf-8",
        )
        res_fail = _run_check(self.repo)
        self.assertEqual(res_fail.returncode, 1)
        self.assertIn("2026-12-07-post-cutoff-plan.md", res_fail.stdout)
        self.assertNotIn("2026-12-01-pre-cutoff-plan.md", res_fail.stdout)
        self.assertNotIn("legacy-imported-plan.md", res_fail.stdout)

    def test_spec_mermaid_since_skips_undated_specs_like_alternatives(self):
        (self.repo / ".sdlc").mkdir(parents=True, exist_ok=True)
        (self.repo / ".sdlc" / "guard.json").write_text(
            '{"require_spec_mermaid": true, "spec_mermaid_since": "2026-12-02", '
            '"require_spec_alternatives": true, "spec_alternatives_since": "2026-12-03"}\n',
            encoding="utf-8",
        )
        undated_spec = self.repo / "docs" / "specs" / "legacy-imported-design.md"
        undated_spec.write_text(
            "---\nslug: leg-spec\nkind: spec\nstatus: approved\n---\n# Imported Spec\n",
            encoding="utf-8",
        )
        res_skip = _run_check(self.repo)
        self.assertEqual(res_skip.returncode, 0, res_skip.stdout + res_skip.stderr)

        # When spec_mermaid_since is "", undated specs are checked
        (self.repo / ".sdlc" / "guard.json").write_text(
            '{"require_spec_mermaid": true, "spec_mermaid_since": "", "require_spec_alternatives": false}\n',
            encoding="utf-8",
        )
        res_strict = _run_check(self.repo)
        self.assertEqual(res_strict.returncode, 1)
        self.assertIn("legacy-imported-design.md", res_strict.stdout)

    def test_invalid_cutoff_dates_in_guard_config_fail_exit_1(self):
        (self.repo / ".sdlc").mkdir(parents=True, exist_ok=True)
        for key in ("feature_map_rule_from", "spec_mermaid_since", "spec_alternatives_since"):
            for bad_val in ("2026-02-30", "12/07/2026", "not-a-date", 123):
                with self.subTest(key=key, value=bad_val):
                    (self.repo / ".sdlc" / "guard.json").write_text(
                        f'{{"{key}": {bad_val!r}}}\n'.replace("'", '"'),
                        encoding="utf-8",
                    )
                    res = _run_check(self.repo)
                    self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                    self.assertIn(key, res.stdout)


if __name__ == "__main__":
    unittest.main()
