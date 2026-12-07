"""Static assertions for the repository GitHub Actions workflows (spec Scenarios 3.1-3.4, 5.1)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"

ALLOWED_USES = {
    "actions/checkout@v7",
    "actions/setup-python@v7",
    "astral-sh/setup-uv@v7",
    "actions/github-script@v9",
}

EXPECTED_JOBS = {
    "docs": ("Docs & SDLC Gates (zero-dependency)", "github.event_name != 'schedule'"),
    "verify": ("Verify Unbroken Artifact Chain & Quality Gates", "github.event_name != 'schedule'"),
    "compat-py39": ("Python 3.9 Bootstrap Compatibility", "github.event_name != 'schedule'"),
    "ai-review": ("Autonomous AI Code Review & Policy Gate", "github.event_name == 'pull_request'"),
    "nightly-evals": ("Run AI Instruction Evals", "github.event_name == 'schedule'"),
}

COMPAT_COMMANDS = [
    "set -euo pipefail",
    "python3 --version",
    "python3 scripts/check_agents_md.py",
    'target="$RUNNER_TEMP/py39-demo"',
    'bash bootstrap.sh "$target" --name=Py39Demo --stack=python --with-live-gate --with-eval-integrity --yes',
    'make -C "$target" verify',
    'make -C "$target" eval',
    'make -C "$target" check-bands',
    '(cd "$target" && python3 .sdlc/scripts/verify_live_receipt.py --mint)',
    'bash bootstrap.sh "$target" --update --dry-run --yes',
]


def _load(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def _triggers(data: dict) -> dict:
    # YAML 1.1 parses the bare key `on` as boolean True.
    return data.get("on", data.get(True))


def _run_lines(step: dict) -> list[str]:
    return [line.strip() for line in str(step.get("run", "")).splitlines() if line.strip()]


class TestRepositoryWorkflows(unittest.TestCase):
    def test_exactly_two_workflows_remain(self):
        names = {p.name for p in WORKFLOWS.glob("*.yml")} | {p.name for p in WORKFLOWS.glob("*.yaml")}
        self.assertEqual(names, {"ci.yml", "release.yml"})

    def test_ci_triggers_and_concurrency(self):
        ci = _load("ci.yml")
        on = _triggers(ci)
        self.assertEqual(on["pull_request"]["types"], ["opened", "synchronize", "reopened"])
        self.assertEqual(on["push"]["branches"], ["main"])
        self.assertEqual(on["schedule"], [{"cron": "0 2 * * *"}])
        group = ci["concurrency"]["group"]
        self.assertIn("github.event_name", group)
        self.assertIn("github.ref", group)
        self.assertTrue(ci["concurrency"]["cancel-in-progress"])

    def test_ci_job_names_and_conditions(self):
        jobs = _load("ci.yml")["jobs"]
        self.assertEqual(set(jobs), set(EXPECTED_JOBS))
        for job_id, (name, condition) in EXPECTED_JOBS.items():
            with self.subTest(job=job_id):
                self.assertEqual(jobs[job_id]["name"], name)
                self.assertEqual(jobs[job_id]["if"], condition)

    def test_ci_permissions_are_least_privilege(self):
        ci = _load("ci.yml")
        self.assertEqual(ci["permissions"], {"contents": "read"})
        for job_id, job in ci["jobs"].items():
            with self.subTest(job=job_id):
                perms = job.get("permissions") or {}
                if job_id == "ai-review":
                    self.assertEqual(perms, {"contents": "read", "pull-requests": "write"})
                else:
                    self.assertNotIn("pull-requests", perms)

    def test_ci_uses_only_pinned_allowlisted_actions(self):
        for wf in ("ci.yml", "release.yml"):
            for job_id, job in _load(wf)["jobs"].items():
                for step in job["steps"]:
                    if "uses" in step:
                        with self.subTest(workflow=wf, job=job_id, uses=step["uses"]):
                            self.assertIn(step["uses"], ALLOWED_USES)

    def test_make_verify_and_make_eval_run_exactly_once_in_verify_job(self):
        jobs = _load("ci.yml")["jobs"]
        for command in ("make verify", "make eval"):
            hits = [
                job_id
                for job_id, job in jobs.items()
                for step in job["steps"]
                if command in _run_lines(step)
            ]
            self.assertEqual(hits, ["verify"], command)

    def test_docs_job_runs_zero_dependency_gates(self):
        steps = _load("ci.yml")["jobs"]["docs"]["steps"]
        runs = [line for step in steps for line in _run_lines(step)]
        for expected in (
            "python3 scripts/check_docs_chain.py",
            "python3 scripts/generate_docs_index.py --check",
            "python3 scripts/check_agents_md.py",
            "python3 scripts/check_feature_map.py",
            "python3 scripts/check_boundaries.py --check",
            "python3 scripts/build_bootstrap.py --check",
        ):
            self.assertIn(expected, runs)
        trace = [s for s in steps if s.get("name") == "Verify Source Traceability on PR"]
        self.assertEqual(len(trace), 1)
        self.assertEqual(trace[0]["if"], "github.event_name == 'pull_request'")

    def test_compat_py39_job(self):
        job = _load("ci.yml")["jobs"]["compat-py39"]
        self.assertEqual(job["runs-on"], "ubuntu-24.04")
        setup = [s for s in job["steps"] if s.get("uses") == "actions/setup-python@v7"]
        self.assertEqual(len(setup), 1)
        self.assertEqual(str(setup[0]["with"]["python-version"]), "3.9")
        run_steps = [s for s in job["steps"] if "run" in s]
        self.assertEqual(len(run_steps), 1)
        self.assertEqual(_run_lines(run_steps[0]), COMPAT_COMMANDS)

    def test_ai_review_keeps_review_publish_and_verdict_steps(self):
        job = _load("ci.yml")["jobs"]["ai-review"]
        names = [s.get("name") for s in job["steps"]]
        self.assertEqual(
            names[-2:],
            [
                "Execute Autonomous ReviewAgent on PR Diff",
                "Enforce PR Review Verdict",
            ],
        )
        self.assertNotIn("Publish Inline PR Review Comments & Audit Report", names)
        for step in job["steps"]:
            self.assertNotEqual(step.get("uses"), "actions/github-script@v9")

        review = job["steps"][-2]
        self.assertEqual(review["id"], "run_review")
        self.assertEqual(
            set(review["env"]),
            {
                "GEMINI_API_KEY",
                "ANTHROPIC_API_KEY",
                "OPENAI_API_KEY",
                "OLLAMA_HOST",
                "OLLAMA_MODEL",
                "GITHUB_TOKEN",
                "GITHUB_REPOSITORY",
                "PR_NUMBER",
            },
        )
        run_cmd = review["run"]
        self.assertIn("ai_sdlc.cli review-pr", run_cmd)
        self.assertNotIn("--use-gemini", run_cmd)
        for expected_flag in (
            '--base "origin/${{ github.event.pull_request.base.ref }}"',
            "--provider auto",
            "--spec auto",
            '--commit-id "${{ github.event.pull_request.head.sha }}"',
            "--publish",
        ):
            self.assertIn(expected_flag, run_cmd)

    def test_nightly_evals_runs_continuous_evals(self):
        job = _load("ci.yml")["jobs"]["nightly-evals"]
        runs = [line for step in job["steps"] for line in _run_lines(step)]
        self.assertEqual(runs, ["python3 evals/run_evals.py"])

    def test_release_publishes_checksums(self):
        release = _load("release.yml")
        steps = release["jobs"]["release"]["steps"]
        names = [s.get("name") for s in steps]
        self.assertIn("Verify Release Health", names)
        self.assertIn("Generate SHA256SUMS", names)
        self.assertIn("Publish GitHub Release", names)

        all_runs = "\n".join(str(s.get("run", "")) for s in steps)
        self.assertIn("pyproject.toml", all_runs)
        self.assertIn("src/ai_sdlc/__init__.py", all_runs)
        self.assertIn("scripts/bootstrap/template.sh", all_runs)
        self.assertIn("bootstrap.sh", all_runs)
        self.assertIn("python3 scripts/build_bootstrap.py --check", all_runs)
        self.assertIn("uv build", all_runs)

        self.assertLess(names.index("Verify Release Health"), names.index("Generate SHA256SUMS"))
        self.assertLess(names.index("Generate SHA256SUMS"), names.index("Publish GitHub Release"))
        gen = steps[names.index("Generate SHA256SUMS")]["run"]
        self.assertIn("dist/SHA256SUMS", gen)
        self.assertIn("bootstrap.sh", gen)
        self.assertIn("*.whl", gen)
        self.assertIn("*.tar.gz", gen)
        publish = steps[names.index("Publish GitHub Release")]["run"]
        self.assertEqual(len(re.findall(r"gh release create ", publish)), 2)
        self.assertEqual(
            len(
                re.findall(
                    r'gh release create "\$\{TAG_NAME\}" bootstrap\.sh dist/\*\.whl dist/\*\.tar\.gz dist/SHA256SUMS',
                    publish,
                )
            ),
            2,
        )
        self.assertEqual(release["permissions"], {"contents": "write"})

    def test_sdlc_ci_templates_use_pr_diff_nul_safe_docs_home_path_check(self):
        templates_dir = REPO_ROOT / "scripts" / "bootstrap" / "templates"
        for stack in ("python", "typescript", "go", "rust", "generic", "polyglot"):
            tpl_path = templates_dir / f"sdlc-ci.{stack}.yml"
            with self.subTest(template=tpl_path.name):
                self.assertTrue(tpl_path.is_file())
                wf = yaml.safe_load(tpl_path.read_text(encoding="utf-8"))
                docs_steps = wf["jobs"]["docs"]["steps"]
                checkout = docs_steps[0]
                self.assertEqual(checkout["uses"], "actions/checkout@v7")
                self.assertEqual(checkout["with"]["fetch-depth"], 0)
                leak_step = next(
                    s for s in docs_steps if s.get("name") == "Check Personal Agent Config & Home-Path Leaks"
                )
                self.assertIn("GITHUB_BASE_REF", leak_step["env"])
                self.assertIn("GITHUB_EVENT_BEFORE", leak_step["env"])
                run_body = leak_step["run"]
                self.assertIn("docs_files=()", run_body)
                self.assertIn("mapfile -d '' docs_files", run_body)
                self.assertIn('[[ ! "${GITHUB_EVENT_BEFORE}" =~ ^0+$ ]]', run_body)
                self.assertIn('if [ "${#docs_files[@]}" -gt 0 ]; then', run_body)
                self.assertIn("-- .claude .agents .codex .github/agents;", run_body)


if __name__ == "__main__":
    unittest.main()
