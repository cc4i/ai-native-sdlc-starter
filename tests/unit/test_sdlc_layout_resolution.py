"""TDD tests for dual-layout (.sdlc/ vs root) repo root, config, and helper resolution."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"


def _run(cmd: list[str], cwd: Path, stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "SDLC Test")
    env.setdefault("GIT_AUTHOR_EMAIL", "sdlc-test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "SDLC Test")
    env.setdefault("GIT_COMMITTER_EMAIL", "sdlc-test@example.com")
    return subprocess.run(cmd, cwd=cwd, env=env, input=stdin_text, capture_output=True, text=True)


def _git_init(repo: Path) -> None:
    _run(["git", "init", "-q", "-b", "main"], repo)
    _run(["git", "add", "--", "."], repo)
    _run(["git", "commit", "-q", "-m", "init"], repo)
    sha = _run(["git", "rev-parse", "--short", "HEAD"], repo).stdout.strip()
    fmap = repo / "docs" / "FEATURE-MAP.md"
    if fmap.is_file() and sha:
        fmap.write_text(fmap.read_text(encoding="utf-8").replace("`0000000`", f"`{sha}`"), encoding="utf-8")
        _run(["git", "add", "--", "docs/FEATURE-MAP.md"], repo)
        _run(["git", "commit", "-q", "-m", "stamp feature map"], repo)


def _copy_script(name: str, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / name
    shutil.copy2(SCRIPTS_DIR / name, target)
    return target


def _write_minimal_eval_fixture(repo: Path, script_dir: Path) -> None:
    templates = repo / "docs" / "templates"
    templates.mkdir(parents=True, exist_ok=True)
    (templates / "intent.template.md").write_text("# Intent\nProblem Statement\nProposed Outcome\n", encoding="utf-8")
    (templates / "spec.template.md").write_text("# Spec\nUser Stories\n```mermaid\nflowchart LR\nA-->B\n```\n", encoding="utf-8")
    (templates / "plan.template.md").write_text("# Plan\nFile Change Map\n", encoding="utf-8")

    evals_dir = repo / "evals"
    evals_dir.mkdir(parents=True, exist_ok=True)
    cfg = {
        "version": "1.0.0",
        "evals": [
            {
                "id": "eval-intent",
                "name": "Intent Check",
                "required_sections": ["Problem Statement", "Proposed Outcome"],
            }
        ],
    }
    cfg_path = evals_dir / "eval-config.json"
    cfg_bytes = (json.dumps(cfg, indent=2) + "\n").encode("utf-8")
    cfg_path.write_bytes(cfg_bytes)
    sha = hashlib.sha256(cfg_bytes).hexdigest()

    manifest = {
        "schema_version": 1,
        "datasets": [{"path": "evals/eval-config.json", "sha256": sha, "split": "core"}],
        "anti_contamination": {"scan_dirs": [".agents/skills"], "forbidden_tokens": []},
        "saturation": {"results_file": "evals/last-results.json", "threshold_pass_rate": 1.0, "min_consecutive_runs": 3, "fail_on_saturated": False},
        "grader_validation": {
            "module": "evals/run_evals.py",
            "reference_cases": [{"id": "eval-intent-ref", "required_sections": ["Problem Statement"]}],
            "planted_fault_mutants": [{"id": "mutant-1", "case_id": "eval-intent-mutant", "required_sections": ["Missing Section 404"]}],
        },
    }
    (evals_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    shutil.copy2(REPO_ROOT / "evals" / "run_evals.py", evals_dir / "run_evals.py")
    (repo / "src" / "agent").mkdir(parents=True, exist_ok=True)
    (repo / "src" / "agent" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "src" / "agent" / "review_agent.py").write_text("class ReviewAgent:\n    pass\n", encoding="utf-8")
    _copy_script("audit_eval_integrity.py", script_dir)
    _copy_script("validate_eval_graders.py", script_dir)


class TestDualLayoutResolution(unittest.TestCase):
    def test_python_gate_scripts_resolve_root_and_configs_under_sdlc_and_legacy(self) -> None:
        for layout in ("tidy", "legacy"):
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as tmpdir:
                repo = Path(tmpdir)
                script_dir = repo / ".sdlc" / "scripts" if layout == "tidy" else repo / "scripts"
                cfg_dir = repo / ".sdlc" if layout == "tidy" else repo
                cfg_dir.mkdir(parents=True, exist_ok=True)

                for rel in ("docs/intent", "docs/specs", "docs/plans", "docs/reviews", "docs/templates", ".agents/skills", ".agents/agents", "src"):
                    (repo / rel).mkdir(parents=True, exist_ok=True)
                (repo / "AGENTS.md").write_text("# Agents\nKeep backups under `.sdlc/.backup/`.\n", encoding="utf-8")
                (repo / "README.md").write_text("# Demo\nSee `docs/FEATURE-MAP.md`.\n", encoding="utf-8")
                (repo / "docs" / "FEATURE-MAP.md").write_text("# Feature Map\nVerified against `0000000` (2026-12-03).\n", encoding="utf-8")

                guard_name = "guard.json" if layout == "tidy" else "sdlc-guard.json"
                surface_name = "surface.json" if layout == "tidy" else "sdlc-surface.json"
                boundaries_name = "boundaries.json"
                bands_name = "bands.yaml"
                live_name = "live-suites.json"

                (cfg_dir / guard_name).write_text(
                    json.dumps(
                        {
                            "code_prefixes": ["src/"],
                            "require_plan_before_code": True,
                            "require_design_confirm": True,
                            "protected_paths": ["custom-protected.txt"],
                        }
                    ),
                    encoding="utf-8",
                )
                (cfg_dir / surface_name).write_text(
                    json.dumps({"map_path": "docs/FEATURE-MAP.md", "registry_triggers": [], "surface_dir_triggers": []}),
                    encoding="utf-8",
                )
                (cfg_dir / boundaries_name).write_text(
                    json.dumps(
                        {
                            "rules": [{"name": "no-ui-in-src", "source_roots": ["src"], "forbidden_prefixes": ["forbidden_pkg"]}],
                            "allowlist": {},
                        }
                    ),
                    encoding="utf-8",
                )
                (cfg_dir / bands_name).write_text("version: 1.0.0\nmetrics:\n  test_failure_count:\n    target: 0\n", encoding="utf-8")
                (cfg_dir / live_name).write_text(json.dumps({"schema_version": 2, "suites": {}}), encoding="utf-8")
                (repo / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
                (repo / "src" / "band_detector_stub.py").write_text("", encoding="utf-8")
                (repo / "src" / "__init__.py").write_text("", encoding="utf-8")
                (repo / "src" / "tools").mkdir(exist_ok=True)
                (repo / "src" / "tools" / "__init__.py").write_text("", encoding="utf-8")
                shutil.copy2(
                    REPO_ROOT / "src" / "ai_sdlc" / "tools" / "band_detector.py",
                    repo / "src" / "tools" / "band_detector.py",
                )

                _write_minimal_eval_fixture(repo, script_dir)
                for py_name in (
                    "agent_guard.py",
                    "check_docs_chain.py",
                    "generate_docs_index.py",
                    "check_agents_md.py",
                    "check_feature_map.py",
                    "check_boundaries.py",
                    "verify_live_receipt.py",
                    "check-control-bands.py",
                    "check_affected_tests.py",
                    "check_todos.py",
                    "sdlc_doctor.py",
                ):
                    _copy_script(py_name, script_dir)

                _git_init(repo)

                # Run scripts from unrelated CWD without passing --repo / --repo-root
                other_cwd = repo / "docs"
                guard_payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(repo / "custom-protected.txt"), "content": "x"}})
                res_guard = _run([sys.executable, str(script_dir / "agent_guard.py")], other_cwd, stdin_text=guard_payload)
                self.assertEqual(res_guard.returncode, 2, res_guard.stdout + res_guard.stderr)
                self.assertIn("protected_paths", res_guard.stdout + res_guard.stderr)

                for script_name in (
                    "generate_docs_index.py",
                    "check_docs_chain.py",
                    "check_agents_md.py",
                    "check_feature_map.py",
                    "check_boundaries.py",
                    "verify_live_receipt.py",
                    "check-control-bands.py",
                    "audit_eval_integrity.py",
                    "validate_eval_graders.py",
                    "check_todos.py",
                ):
                    res = _run([sys.executable, str(script_dir / script_name)], other_cwd)
                    self.assertEqual(res.returncode, 0, f"{layout}/{script_name} failed:\n{res.stdout}\n{res.stderr}")

                res_doc = _run([sys.executable, str(script_dir / "sdlc_doctor.py"), "--json"], other_cwd)
                self.assertIn(res_doc.returncode, (0, 1), f"{layout}/sdlc_doctor.py crashed:\n{res_doc.stdout}\n{res_doc.stderr}")
                doc_payload = json.loads(res_doc.stdout)
                self.assertEqual(Path(doc_payload["repo_root"]).resolve(), repo.resolve())
                self.assertEqual(doc_payload["layout"], "tidy" if layout == "tidy" else "legacy")
                checks_by_id = {c["id"]: c for c in doc_payload["checks"]}
                expected_guard = "guard.json" if layout == "tidy" else "sdlc-guard.json"
                self.assertEqual(checks_by_id["guard_config"]["status"], "pass")
                self.assertIn(expected_guard, checks_by_id["guard_config"]["detail"])
                for check_id in ("docs_chain", "docs_index", "boundaries"):
                    self.assertEqual(checks_by_id[check_id]["status"], "pass", checks_by_id[check_id])
                failing_ids = [cid for cid, chk in checks_by_id.items() if chk["status"] == "fail"]
                self.assertEqual(failing_ids, ["agent_surfaces"], failing_ids)

                res_aff = _run([sys.executable, str(script_dir / "check_affected_tests.py"), "--dry-run", "--working-tree"], other_cwd)
                self.assertEqual(res_aff.returncode, 0, res_aff.stdout + res_aff.stderr)

                # Boundary failure must actually detect forbidden import from .sdlc/boundaries.json or boundaries.json
                (repo / "src" / "bad.py").write_text("import forbidden_pkg\n", encoding="utf-8")
                res_bad_bnd = _run([sys.executable, str(script_dir / "check_boundaries.py"), "--check"], other_cwd)
                self.assertEqual(res_bad_bnd.returncode, 1, f"{layout}: expected boundary violation from config")

                # evals/run_evals.py must invoke audit_eval_integrity + validate_eval_graders in script_dir
                res_eval = _run([sys.executable, str(repo / "evals" / "run_evals.py")], other_cwd)
                self.assertEqual(res_eval.returncode, 0, res_eval.stdout + res_eval.stderr)
                self.assertIn("eval-integrity", res_eval.stdout)
                self.assertIn("eval-graders", res_eval.stdout)

    def test_agent_guard_run_gate_script_prefers_sdlc_scripts_and_falls_back_to_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            sdlc_script = repo / ".sdlc" / "scripts" / "check_docs_chain.py"
            legacy_script = repo / "scripts" / "check_docs_chain.py"
            sdlc_script.parent.mkdir(parents=True, exist_ok=True)
            legacy_script.parent.mkdir(parents=True, exist_ok=True)
            sdlc_script.write_text("import sys; print('from-sdlc'); sys.exit(1)\n", encoding="utf-8")
            legacy_script.write_text("import sys; print('from-legacy'); sys.exit(0)\n", encoding="utf-8")

            sys.path.insert(0, str(SCRIPTS_DIR))
            try:
                import agent_guard  # noqa: E402

                code, out = agent_guard._run_gate_script(repo, "scripts/check_docs_chain.py")
                self.assertEqual(code, 1)
                self.assertIn("from-sdlc", out)

                sdlc_script.unlink()
                code2, out2 = agent_guard._run_gate_script(repo, "scripts/check_docs_chain.py")
                self.assertEqual(code2, 0)
                self.assertIn("from-legacy", out2)
            finally:
                if str(SCRIPTS_DIR) in sys.path:
                    sys.path.remove(str(SCRIPTS_DIR))

    def test_check_docs_chain_prefers_sdlc_guard_json_over_root_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            (repo / ".sdlc" / "scripts").mkdir(parents=True, exist_ok=True)
            (repo / "docs" / "specs").mkdir(parents=True, exist_ok=True)
            (repo / "docs" / "intent").mkdir(parents=True, exist_ok=True)
            (repo / "docs" / "plans").mkdir(parents=True, exist_ok=True)
            _copy_script("check_docs_chain.py", repo / ".sdlc" / "scripts")
            # Put spec missing mermaid dated 2026-12-03; root disables mermaid, .sdlc enables it
            (repo / "sdlc-guard.json").write_text(json.dumps({"require_spec_mermaid": False}), encoding="utf-8")
            (repo / ".sdlc" / "guard.json").write_text(
                json.dumps({"require_spec_mermaid": True, "spec_mermaid_since": ""}), encoding="utf-8"
            )
            (repo / "docs" / "specs" / "2026-12-03-test-design.md").write_text(
                "---\nslug: test\nkind: spec\nstatus: draft\n---\n# Bad Spec\n", encoding="utf-8"
            )
            res = _run([sys.executable, str(repo / ".sdlc" / "scripts" / "check_docs_chain.py")], repo)
            self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
            self.assertIn("Mermaid", res.stdout + res.stderr)

    def test_bash_scripts_resolve_root_under_sdlc_and_legacy(self) -> None:
        for layout in ("tidy", "legacy"):
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as tmpdir:
                repo = Path(tmpdir)
                script_dir = repo / ".sdlc" / "scripts" if layout == "tidy" else repo / "scripts"
                cfg_dir = repo / ".sdlc" if layout == "tidy" else repo
                cfg_dir.mkdir(parents=True, exist_ok=True)
                for rel in ("docs/intent", "docs/specs", "docs/plans", "docs/reviews", "docs/templates", "evals", ".agents/skills", ".agents/agents", ".githooks"):
                    (repo / rel).mkdir(parents=True, exist_ok=True)
                (repo / "docs" / "templates" / "intent.template.md").write_text(
                    "---\nslug: [feature-slug]\nkind: intent\nstatus: proposed\n---\n# Intent: [Short Feature / Improvement Title]\nDate: [YYYY-MM-DD]\n",
                    encoding="utf-8",
                )
                (repo / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
                (repo / "docs" / "FEATURE-MAP.md").write_text("# Feature Map\nVerified against `0000000` (2026-12-03).\n", encoding="utf-8")
                (cfg_dir / ("guard.json" if layout == "tidy" else "sdlc-guard.json")).write_text("{}", encoding="utf-8")
                (cfg_dir / ("surface.json" if layout == "tidy" else "sdlc-surface.json")).write_text(
                    json.dumps({"map_path": "docs/FEATURE-MAP.md", "registry_triggers": [], "surface_dir_triggers": []}), encoding="utf-8"
                )
                (cfg_dir / "boundaries.json").write_text(json.dumps({"rules": [], "allowlist": {}}), encoding="utf-8")

                for sh_name in ("verify.sh", "check-artifacts.sh", "install-hooks.sh", "new-intent.sh"):
                    p = _copy_script(sh_name, script_dir)
                    p.chmod(0o755)
                for py_name in ("check_docs_chain.py", "generate_docs_index.py", "check_agents_md.py", "check_boundaries.py", "check_feature_map.py"):
                    _copy_script(py_name, script_dir)

                _git_init(repo)

                for cmd in (
                    ["bash", str(script_dir / "install-hooks.sh")],
                    ["bash", str(script_dir / "check-artifacts.sh")],
                    ["bash", str(script_dir / "verify.sh")],
                    ["bash", str(script_dir / "new-intent.sh"), "Dual Layout Test"],
                ):
                    res = _run(cmd, repo / "docs")
                    self.assertEqual(res.returncode, 0, f"{layout}/{cmd} failed:\n{res.stdout}\n{res.stderr}")
                self.assertEqual(len(list((repo / "docs" / "intent").glob("*-dual-layout-test-intent.md"))), 1)


if __name__ == "__main__":
    unittest.main()
