"""TDD tests for read-only workspace diagnostic script `scripts/sdlc_doctor.py`."""

from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ai_sdlc.tools.ast_checker import AstSecurityCheckerTool
from ai_sdlc.tools.secret_scanner import SecretScannerTool

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCTOR_SCRIPT = REPO_ROOT / "scripts" / "sdlc_doctor.py"
SCRIPTS_DIR = REPO_ROOT / "scripts"

EXPECTED_CHECK_IDS = [
    "python_version",
    "git_hooks",
    "guard_config",
    "toolchain",
    "docs_chain",
    "docs_index",
    "agent_surfaces",
    "boundaries",
    "bootstrap_parity",
    "companion_plugins",
]


def _run(
    cmd: list[str],
    cwd: Path,
    env_override: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "SDLC Test")
    env.setdefault("GIT_AUTHOR_EMAIL", "sdlc-test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "SDLC Test")
    env.setdefault("GIT_COMMITTER_EMAIL", "sdlc-test@example.com")
    if env_override is not None:
        env.update(env_override)
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)


def _create_healthy_repo(
    repo: Path,
    *,
    layout: str = "tidy",
    stack: str = "generic",
    with_boundaries: bool = True,
    copy_scripts: bool = True,
) -> Path:
    """Create a minimal healthy SDLC repo passing all 10 checks."""
    script_dir = repo / ".sdlc" / "scripts" if layout == "tidy" else repo / "scripts"
    cfg_dir = repo / ".sdlc" if layout == "tidy" else repo
    script_dir.mkdir(parents=True, exist_ok=True)
    cfg_dir.mkdir(parents=True, exist_ok=True)

    for rel in (
        "docs/intent",
        "docs/specs",
        "docs/plans",
        "docs/reviews",
        "docs/templates",
        ".agents/skills",
        ".agents/agents",
        ".claude",
        ".githooks",
        "src",
    ):
        (repo / rel).mkdir(parents=True, exist_ok=True)

    (repo / "src" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "src" / "main.py").write_text("VALUE = 1\n", encoding="utf-8")

    (repo / "AGENTS.md").write_text(
        "# Agents\n\n## SDLC Trigger Matrix\n\n"
        "| Stage | Skills | Subagent |\n"
        "| :--- | :--- | :--- |\n"
        "| 1. Intent | — | — |\n",
        encoding="utf-8",
    )
    (repo / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")

    os.symlink("../.agents/skills", repo / ".claude" / "skills")
    os.symlink("../.agents/agents", repo / ".claude" / "agents")

    guard_rel = ".sdlc/scripts/agent_guard.py" if layout == "tidy" else "scripts/agent_guard.py"
    hook_cmd_agents = f"python3 ../{guard_rel}"
    hook_cmd_claude = f'python3 "$CLAUDE_PROJECT_DIR/{guard_rel}"'
    (repo / ".agents" / "hooks.json").write_text(
        json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": hook_cmd_agents}]}]}}),
        encoding="utf-8",
    )
    (repo / ".claude" / "settings.json").write_text(
        json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": hook_cmd_claude}]}]}}),
        encoding="utf-8",
    )

    guard_name = "guard.json" if layout == "tidy" else "sdlc-guard.json"
    (cfg_dir / guard_name).write_text(
        json.dumps(
            {
                "code_prefixes": ["src/"],
                "require_plan_before_code": True,
                "require_design_confirm": True,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    if with_boundaries:
        (cfg_dir / "boundaries.json").write_text(
            json.dumps(
                {
                    "rules": [
                        {
                            "name": "no-forbidden-pkg",
                            "source_roots": ["src"],
                            "forbidden_prefixes": ["forbidden_pkg"],
                        }
                    ],
                    "allowlist": {},
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    if layout == "tidy":
        (repo / ".sdlc" / "manifest.json").write_text(
            json.dumps({"schema_version": 1, "layout": "tidy", "stack": stack}, indent=2) + "\n",
            encoding="utf-8",
        )

    for hook_name in ("pre-commit", "pre-push"):
        hp = repo / ".githooks" / hook_name
        hp.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        hp.chmod(0o755)

    if copy_scripts:
        for name in (
            "agent_guard.py",
            "check_docs_chain.py",
            "generate_docs_index.py",
            "agent_surfaces.py",
            "check_boundaries.py",
        ):
            shutil.copy2(SCRIPTS_DIR / name, script_dir / name)
        shutil.copy2(DOCTOR_SCRIPT, script_dir / "sdlc_doctor.py")
    else:
        (script_dir / "agent_guard.py").write_text("#!/usr/bin/env python3\n", encoding="utf-8")

    idx_script = (script_dir / "generate_docs_index.py") if copy_scripts else (SCRIPTS_DIR / "generate_docs_index.py")
    res_idx = _run(
        [sys.executable, "-B", str(idx_script), "--repo", str(repo)],
        repo,
    )
    if res_idx.returncode != 0:
        raise RuntimeError(res_idx.stdout + res_idx.stderr)

    _run(["git", "init", "-q", "-b", "main"], repo)
    _run(["git", "config", "core.hooksPath", ".githooks"], repo)
    _run(["git", "add", "--", "."], repo)
    _run(["git", "commit", "-q", "-m", "init"], repo)
    return script_dir


def _snapshot_tree(root: Path) -> dict[str, int]:
    snap: dict[str, int] = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if rel == ".git" or rel.startswith(".git/"):
            continue
        st = p.lstat()
        snap[rel] = st.st_mtime_ns
    return snap


class TestSdlcDoctor(unittest.TestCase):
    def test_healthy_repo_json_text_and_read_only_guarantee(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir, tempfile.TemporaryDirectory() as ext_cwd:
            repo = Path(tmpdir)
            _create_healthy_repo(repo, layout="tidy", stack="generic", copy_scripts=True)

            before_snap = _snapshot_tree(repo)
            before_git = _run(["git", "status", "--porcelain"], repo).stdout

            res_json = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"],
                Path(ext_cwd),
            )
            self.assertEqual(res_json.returncode, 0, res_json.stdout + res_json.stderr)
            payload = json.loads(res_json.stdout)
            self.assertEqual(payload["repo_root"], str(repo.resolve()))
            self.assertEqual(payload["layout"], "tidy")
            self.assertEqual(payload["stack"], "generic")
            self.assertIs(payload["ok"], True)

            checks = payload["checks"]
            self.assertEqual([c["id"] for c in checks], EXPECTED_CHECK_IDS)
            for c in checks:
                self.assertEqual(set(c.keys()), {"id", "name", "status", "detail", "remediation"})
                self.assertIn(c["status"], {"pass", "warn", "info", "fail"})

            summary = payload["summary"]
            self.assertEqual(set(summary.keys()), {"pass", "warn", "info", "fail"})
            self.assertEqual(summary["fail"], 0)
            self.assertEqual(summary["warn"], 0)
            self.assertEqual(sum(summary.values()), 10)
            for status in ("pass", "warn", "info", "fail"):
                self.assertEqual(summary[status], sum(1 for c in checks if c["status"] == status))

            by_id = {c["id"]: c for c in checks}
            self.assertEqual(by_id["bootstrap_parity"]["status"], "info")
            self.assertIn("downstream", by_id["bootstrap_parity"]["detail"].lower())
            self.assertEqual(by_id["companion_plugins"]["status"], "info")

            res_text = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo)],
                Path(ext_cwd),
            )
            self.assertEqual(res_text.returncode, 0, res_text.stdout + res_text.stderr)
            self.assertIn("Git Hooks", res_text.stdout)
            self.assertIn("Companion Plugins", res_text.stdout)

            after_snap = _snapshot_tree(repo)
            after_git = _run(["git", "status", "--porcelain"], repo).stdout
            self.assertEqual(before_snap, after_snap)
            self.assertEqual(before_git, after_git)

    def test_discovers_repo_root_from_docs_subdirectory_without_repo_flag(self) -> None:
        for layout in ("tidy", "legacy"):
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as tmpdir:
                repo = Path(tmpdir)
                script_dir = _create_healthy_repo(repo, layout=layout, stack="generic", copy_scripts=True)
                res = _run(
                    [sys.executable, str(script_dir / "sdlc_doctor.py"), "--json"],
                    repo / "docs",
                )
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                payload = json.loads(res.stdout)
                self.assertEqual(payload["repo_root"], str(repo.resolve()))
                self.assertEqual(payload["layout"], layout)
                self.assertTrue(payload["ok"])

    def test_git_hooks_warn_when_hooks_path_unset_and_strict_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _create_healthy_repo(repo, layout="tidy", stack="generic", copy_scripts=True)
            _run(["git", "config", "--unset", "core.hooksPath"], repo)

            res = _run([sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"], repo)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["ok"])
            by_id = {c["id"]: c for c in payload["checks"]}
            self.assertEqual(by_id["git_hooks"]["status"], "warn")
            self.assertIn("install-hooks", by_id["git_hooks"]["remediation"])

            res_strict = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--strict", "--json"],
                repo,
            )
            self.assertEqual(res_strict.returncode, 1, res_strict.stdout + res_strict.stderr)
            payload_strict = json.loads(res_strict.stdout)
            self.assertFalse(payload_strict["ok"])
            self.assertGreaterEqual(payload_strict["summary"]["warn"], 1)

    def test_guard_config_fails_on_corrupt_or_invalid_schema(self) -> None:
        cases = (
            ("corrupt_json", "{invalid json"),
            ("empty_code_prefixes", json.dumps({"code_prefixes": []})),
            (
                "invalid_boolean_flag",
                json.dumps({"code_prefixes": ["src/"], "require_plan_before_code": "yes"}),
            ),
        )
        for label, body in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmpdir:
                repo = Path(tmpdir)
                _create_healthy_repo(repo, layout="tidy", stack="generic", copy_scripts=True)
                (repo / ".sdlc" / "guard.json").write_text(body, encoding="utf-8")

                res = _run([sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"], repo)
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                payload = json.loads(res.stdout)
                self.assertFalse(payload["ok"])
                by_id = {c["id"]: c for c in payload["checks"]}
                self.assertEqual(by_id["guard_config"]["status"], "fail")

    def test_boundaries_detects_sdlc_and_root_configs_and_violations(self) -> None:
        for layout in ("tidy", "legacy"):
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as tmpdir:
                repo = Path(tmpdir)
                _create_healthy_repo(repo, layout=layout, stack="generic", with_boundaries=True)
                (repo / "src" / "bad.py").write_text("import forbidden_pkg\n", encoding="utf-8")

                res = _run([sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"], repo)
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                payload = json.loads(res.stdout)
                by_id = {c["id"]: c for c in payload["checks"]}
                self.assertEqual(by_id["boundaries"]["status"], "fail")

    def test_explicit_repo_and_root_propagation_for_checks_6_to_9(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir, tempfile.TemporaryDirectory() as ext_cwd:
            repo = Path(tmpdir)
            script_dir = _create_healthy_repo(repo, layout="tidy", stack="generic", with_boundaries=True)
            (repo / "scripts" / "bootstrap").mkdir(parents=True, exist_ok=True)
            (repo / "scripts" / "bootstrap" / "embeds.json").write_text(
                json.dumps({"schema_version": 1, "embeds": []}),
                encoding="utf-8",
            )

            log_path = Path(ext_cwd) / "invocations.log"
            stub_specs = {
                "check_docs_chain.py": "docs_chain",
                "generate_docs_index.py": "docs_index",
                "agent_surfaces.py": "agent_surfaces",
                "check_boundaries.py": "boundaries",
                "build_bootstrap.py": "bootstrap_parity",
            }
            for fname, tag in stub_specs.items():
                dest = (repo / "scripts" / fname) if fname == "build_bootstrap.py" else (script_dir / fname)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(
                    "import json, os, sys\n"
                    f"with open({str(log_path)!r}, 'a', encoding='utf-8') as fh:\n"
                    f"    fh.write(json.dumps({{'tag': {tag!r}, 'argv': sys.argv[1:], 'cwd': os.getcwd()}}) + '\\n')\n"
                    "print('ok')\n",
                    encoding="utf-8",
                )

            res = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"],
                Path(ext_cwd),
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            by_id = {c["id"]: c for c in payload["checks"]}
            for check_id in stub_specs.values():
                self.assertEqual(by_id[check_id]["status"], "pass")

            records = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
            by_tag = {rec["tag"]: rec["argv"] for rec in records}
            expected_repo = str(repo.resolve())
            self.assertEqual(by_tag["docs_index"], ["--repo", expected_repo, "--check"])
            self.assertEqual(by_tag["agent_surfaces"], ["check", "--root", expected_repo])
            self.assertEqual(by_tag["boundaries"], ["--repo", expected_repo, "--check"])
            self.assertEqual(by_tag["bootstrap_parity"], ["--repo", expected_repo, "--check"])

    def test_starter_doctor_propagates_failures_from_target_repo_outside_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir, tempfile.TemporaryDirectory() as ext_cwd:
            repo = Path(tmpdir)
            _create_healthy_repo(repo, layout="tidy", stack="generic", with_boundaries=True, copy_scripts=False)
            # Stale docs/INDEX.md, broken CLAUDE.md surface, boundary violation in target repo
            (repo / "docs" / "INDEX.md").write_text("# Stale\n", encoding="utf-8")
            (repo / "CLAUDE.md").write_text("# Missing import\n", encoding="utf-8")
            (repo / "src" / "bad.py").write_text("import forbidden_pkg\n", encoding="utf-8")

            res = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"],
                Path(ext_cwd),
            )
            self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            by_id = {c["id"]: c for c in payload["checks"]}
            self.assertEqual(by_id["docs_index"]["status"], "fail")
            self.assertEqual(by_id["agent_surfaces"]["status"], "fail")
            self.assertEqual(by_id["boundaries"]["status"], "fail")
            self.assertEqual(by_id["bootstrap_parity"]["status"], "info")

    def test_companion_plugins_always_info_only_even_under_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _create_healthy_repo(repo, layout="tidy", stack="generic", copy_scripts=True)
            (repo / ".codex").mkdir()
            (repo / ".github" / "agents").mkdir(parents=True)
            (repo / ".codegraph").mkdir()

            res = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--strict", "--json"],
                repo,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            by_id = {c["id"]: c for c in payload["checks"]}
            self.assertEqual(by_id["companion_plugins"]["status"], "info")
            self.assertIn(".codex/", by_id["companion_plugins"]["detail"])
            self.assertIn(".codegraph/", by_id["companion_plugins"]["detail"])

    def test_python_version_warns_when_requires_python_exceeds_interpreter(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _create_healthy_repo(repo, layout="tidy", stack="generic", copy_scripts=True)
            (repo / "pyproject.toml").write_text(
                '[project]\nname = "demo"\nrequires-python = ">=99.0"\n',
                encoding="utf-8",
            )

            res = _run([sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"], repo)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            by_id = {c["id"]: c for c in payload["checks"]}
            self.assertEqual(by_id["python_version"]["status"], "warn")

    def test_toolchain_warns_only_when_language_manifest_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir, tempfile.TemporaryDirectory() as bin_dir:
            # Build minimal PATH containing only git and python3 so stack tools are absent
            git_path = shutil.which("git")
            self.assertIsNotNone(git_path)
            Path(bin_dir, "git").symlink_to(git_path)
            Path(bin_dir, "python3").symlink_to(sys.executable)
            env_min = {"PATH": bin_dir}

            # Case 1: stack=typescript without package.json/tsconfig.json -> info
            repo_empty = Path(tmpdir) / "empty-ts"
            _create_healthy_repo(repo_empty, layout="tidy", stack="typescript", copy_scripts=True)
            res_empty = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo_empty), "--json"],
                repo_empty,
                env_override=env_min,
            )
            self.assertEqual(res_empty.returncode, 0, res_empty.stdout + res_empty.stderr)
            by_id_empty = {c["id"]: c for c in json.loads(res_empty.stdout)["checks"]}
            self.assertEqual(by_id_empty["toolchain"]["status"], "info")

            # Case 2: stack=typescript WITH package.json -> warn with install hint
            repo_pop = Path(tmpdir) / "pop-ts"
            _create_healthy_repo(repo_pop, layout="tidy", stack="typescript", copy_scripts=True)
            (repo_pop / "package.json").write_text('{"name": "demo"}\n', encoding="utf-8")
            res_pop = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo_pop), "--json"],
                repo_pop,
                env_override=env_min,
            )
            self.assertEqual(res_pop.returncode, 0, res_pop.stdout + res_pop.stderr)
            by_id_pop = {c["id"]: c for c in json.loads(res_pop.stdout)["checks"]}
            self.assertEqual(by_id_pop["toolchain"]["status"], "warn")
            self.assertTrue(by_id_pop["toolchain"]["remediation"])

    def test_invalid_repo_or_cli_flag_exits_two(self) -> None:
        res_missing = _run(
            [sys.executable, str(DOCTOR_SCRIPT), "--repo", "/tmp/definitely-missing-sdlc-repo-xyz"],
            REPO_ROOT,
        )
        self.assertEqual(res_missing.returncode, 2)
        self.assertIn("sdlc-doctor", res_missing.stderr)

        res_bad_flag = _run([sys.executable, str(DOCTOR_SCRIPT), "--unknown-flag"], REPO_ROOT)
        self.assertEqual(res_bad_flag.returncode, 2)
        self.assertIn("usage:", res_bad_flag.stderr)

    def test_bootstrap_parity_fails_when_embeds_present_and_drifted(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _create_healthy_repo(repo, layout="legacy", stack="generic", copy_scripts=True)
            shutil.copy2(SCRIPTS_DIR / "build_bootstrap.py", repo / "scripts" / "build_bootstrap.py")
            (repo / "scripts" / "bootstrap").mkdir(parents=True, exist_ok=True)
            (repo / "scripts" / "bootstrap" / "embeds.json").write_text(
                json.dumps({"schema_version": 1, "embeds": []}),
                encoding="utf-8",
            )
            (repo / "scripts" / "bootstrap" / "template.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            (repo / "scripts" / "bootstrap" / "corpus.json").write_text(
                json.dumps({"hashes": {}, "templates": {}}),
                encoding="utf-8",
            )
            (repo / "bootstrap.sh").write_text("#!/usr/bin/env bash\necho drifted\n", encoding="utf-8")

            res = _run([sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"], repo)
            self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            by_id = {c["id"]: c for c in payload["checks"]}
            self.assertEqual(by_id["bootstrap_parity"]["status"], "fail")

    def test_doctor_runs_cleanly_under_python39_runtime(self) -> None:
        py39 = Path("/usr/bin/python3")
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _create_healthy_repo(repo, layout="tidy", stack="generic", copy_scripts=True)
            exe = str(py39) if py39.is_file() else sys.executable
            res = _run([exe, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"], repo)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["ok"])

    def test_sdlc_doctor_py39_compat_and_security_clean(self) -> None:
        source = DOCTOR_SCRIPT.read_text(encoding="utf-8")
        ast.parse(source, filename=str(DOCTOR_SCRIPT), feature_version=(3, 9))
        ast_findings = AstSecurityCheckerTool().scan(source, str(DOCTOR_SCRIPT))
        self.assertEqual(ast_findings, [])
        sec_findings = SecretScannerTool().scan(source, str(DOCTOR_SCRIPT))
        self.assertEqual(sec_findings, [])

    def test_polyglot_stack_detection_and_supported_stacks(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir, tempfile.TemporaryDirectory() as bin_dir:
            repo = Path(tmpdir)
            _create_healthy_repo(repo, layout="legacy", stack="generic", copy_scripts=True)
            (repo / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
            (repo / "package.json").write_text('{"name": "demo"}\n', encoding="utf-8")

            # Provide git, python3, and all polyglot python+typescript tools on PATH
            git_path = shutil.which("git")
            self.assertIsNotNone(git_path)
            Path(bin_dir, "git").symlink_to(git_path)
            Path(bin_dir, "python3").symlink_to(sys.executable)
            for tool in ("uv", "pytest", "ruff", "mypy", "node", "npm", "tsc"):
                stub = Path(bin_dir) / tool
                stub.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                stub.chmod(0o755)

            res = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"],
                repo,
                env_override={"PATH": bin_dir},
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            self.assertEqual(payload["stack"], "polyglot")
            self.assertTrue(payload["ok"])
            by_id = {c["id"]: c for c in payload["checks"]}
            self.assertEqual(by_id["toolchain"]["status"], "pass")

            # Tidy manifest with explicit stack=polyglot and detected_stacks
            repo_tidy = Path(tmpdir) / "tidy-poly"
            _create_healthy_repo(repo_tidy, layout="tidy", stack="polyglot", copy_scripts=True)
            (repo_tidy / ".sdlc" / "manifest.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "layout": "tidy",
                        "stack": "polyglot",
                        "detected_stacks": ["python", "typescript"],
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            (repo_tidy / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
            (repo_tidy / "package.json").write_text('{"name": "demo"}\n', encoding="utf-8")
            res_tidy = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo_tidy), "--json"],
                repo_tidy,
                env_override={"PATH": bin_dir},
            )
            self.assertEqual(res_tidy.returncode, 0, res_tidy.stdout + res_tidy.stderr)
            payload_tidy = json.loads(res_tidy.stdout)
            self.assertEqual(payload_tidy["stack"], "polyglot")
            self.assertTrue(payload_tidy["ok"])
            self.assertEqual(
                {c["id"]: c for c in payload_tidy["checks"]}["toolchain"]["status"],
                "pass",
            )

    def test_polyglot_toolchain_warns_when_any_active_manifest_tool_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir, tempfile.TemporaryDirectory() as bin_dir:
            git_path = shutil.which("git")
            self.assertIsNotNone(git_path)
            Path(bin_dir, "git").symlink_to(git_path)
            Path(bin_dir, "python3").symlink_to(sys.executable)
            env_min = {"PATH": bin_dir}

            # Polyglot with manifests -> warn
            repo_pop = Path(tmpdir) / "poly-pop"
            _create_healthy_repo(repo_pop, layout="tidy", stack="polyglot", copy_scripts=True)
            (repo_pop / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
            (repo_pop / "package.json").write_text('{"name": "demo"}\n', encoding="utf-8")
            res_pop = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo_pop), "--json"],
                repo_pop,
                env_override=env_min,
            )
            self.assertEqual(res_pop.returncode, 0, res_pop.stdout + res_pop.stderr)
            by_id_pop = {c["id"]: c for c in json.loads(res_pop.stdout)["checks"]}
            self.assertEqual(by_id_pop["toolchain"]["status"], "warn")

            # Polyglot without manifests -> info
            repo_empty = Path(tmpdir) / "poly-empty"
            _create_healthy_repo(repo_empty, layout="tidy", stack="polyglot", copy_scripts=True)
            res_empty = _run(
                [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo_empty), "--json"],
                repo_empty,
                env_override=env_min,
            )
            self.assertEqual(res_empty.returncode, 0, res_empty.stdout + res_empty.stderr)
            by_id_empty = {c["id"]: c for c in json.loads(res_empty.stdout)["checks"]}
            self.assertEqual(by_id_empty["toolchain"]["status"], "info")

    def test_guard_config_accepts_allow_inherited_root_stamps_and_validates_docs_index_unspeced(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            script_dir = _create_healthy_repo(repo, layout="tidy", stack="generic", copy_scripts=True)
            (repo / ".sdlc" / "guard.json").write_text(
                json.dumps(
                    {
                        "code_prefixes": ["src/"],
                        "allow_inherited_root_stamps": True,
                        "docs_index_unspeced": [{"name": "Legacy Auth", "path": "src/auth/"}],
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            res_gen = _run(
                [sys.executable, "-B", str(script_dir / "generate_docs_index.py"), "--repo", str(repo)],
                repo,
            )
            self.assertEqual(res_gen.returncode, 0, res_gen.stdout + res_gen.stderr)
            res_ok = _run([sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"], repo)
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)
            by_id_ok = {c["id"]: c for c in json.loads(res_ok.stdout)["checks"]}
            self.assertEqual(by_id_ok["guard_config"]["status"], "pass")

            for label, bad_cfg in (
                (
                    "bad_allow_inherited",
                    {"code_prefixes": ["src/"], "allow_inherited_root_stamps": "yes"},
                ),
                ("unspeced_not_list", {"code_prefixes": ["src/"], "docs_index_unspeced": "bad"}),
                (
                    "unspeced_empty_name",
                    {"code_prefixes": ["src/"], "docs_index_unspeced": [{"name": "", "path": "src/"}]},
                ),
                (
                    "unspeced_missing_path",
                    {"code_prefixes": ["src/"], "docs_index_unspeced": [{"name": "Auth"}]},
                ),
            ):
                with self.subTest(case=label):
                    (repo / ".sdlc" / "guard.json").write_text(
                        json.dumps(bad_cfg) + "\n", encoding="utf-8"
                    )
                    res_bad = _run(
                        [sys.executable, str(DOCTOR_SCRIPT), "--repo", str(repo), "--json"], repo
                    )
                    self.assertEqual(res_bad.returncode, 1, res_bad.stdout + res_bad.stderr)
                    by_id_bad = {c["id"]: c for c in json.loads(res_bad.stdout)["checks"]}
                    self.assertEqual(by_id_bad["guard_config"]["status"], "fail")


if __name__ == "__main__":
    unittest.main()
