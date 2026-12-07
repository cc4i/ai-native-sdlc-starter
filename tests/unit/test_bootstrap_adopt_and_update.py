"""Unit tests for Track D CLI, --adopt, and --update engine modules."""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from scripts.bootstrap.engine import adopt, cli, constants, emit, manifest, update

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _tok(*parts: str) -> str:
    return "".join(parts)


def _git(repo: Path, *args: str) -> str:
    env = dict(
        os.environ,
        GIT_AUTHOR_NAME="SDLC Test",
        GIT_AUTHOR_EMAIL="sdlc-test@example.com",
        GIT_COMMITTER_NAME="SDLC Test",
        GIT_COMMITTER_EMAIL="sdlc-test@example.com",
    )
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return res.stdout


def _snap(root: Path) -> list[tuple[str, bytes | str]]:
    out: list[tuple[str, bytes | str]] = []
    for p in sorted(root.rglob("*")):
        if ".git" in p.parts:
            continue
        rel = p.relative_to(root).as_posix()
        if p.is_symlink():
            out.append((rel, "LINK:" + os.readlink(p)))
        elif p.is_file():
            out.append((rel, p.read_bytes()))
        else:
            out.append((rel, "DIR"))
    return out


def _build_test_payload(root: Path) -> Path:
    """Copy real repo scripts/bootstrap/embeds.json sources into a packed zipapp fixture."""
    pyz = root / "test_sdlc.pyz"
    embeds_obj = json.loads((REPO_ROOT / "scripts" / "bootstrap" / "embeds.json").read_text(encoding="utf-8"))
    corpus_text = (REPO_ROOT / "scripts" / "bootstrap" / "corpus.json").read_text(encoding="utf-8")
    embeds = embeds_obj["embeds"]
    payload_embeds = [{k: e[k] for k in ("id", "mode", "target", "tokens") if k in e} for e in embeds]
    with zipfile.ZipFile(pyz, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("payload/embeds.json", json.dumps(payload_embeds, indent=2) + "\n")
        zf.writestr("payload/corpus.json", corpus_text)
        for entry in embeds:
            src_text = (REPO_ROOT / entry["source"]).read_text(encoding="utf-8")
            if entry["mode"] == "tokenized":
                for src, dst in entry["tokens"]:
                    src_text = src_text.replace(src, dst)
            zf.writestr(f"payload/files/{entry['id']}", src_text.encode("utf-8"))
    return pyz


def _run_cli(argv: list[str], cwd: Path | None = None) -> tuple[int, str, str]:
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    old_cwd = Path.cwd()
    try:
        if cwd is not None:
            os.chdir(cwd)
        with redirect_stdout(out_buf), redirect_stderr(err_buf):
            rc = cli.main(argv)
    finally:
        os.chdir(old_cwd)
    return rc, out_buf.getvalue(), err_buf.getvalue()


class TestCliExitContract(unittest.TestCase):
    def test_help_and_zero_args_exit_zero_with_env_resolvers(self) -> None:
        old_ver = os.environ.get("SDLC_BOOTSTRAP_VERSION")
        old_prog = os.environ.get("SDLC_BOOTSTRAP_PROG")
        os.environ["SDLC_BOOTSTRAP_VERSION"] = "2.9.0"
        os.environ["SDLC_BOOTSTRAP_PROG"] = "custom-boot.sh"
        try:
            for argv in ([], ["-h"], ["--help"]):
                rc, out, err = _run_cli(argv)
                self.assertEqual(rc, 0, err)
                self.assertIn("Usage: custom-boot.sh <target-directory>", out)
                self.assertIn("v2.9.0", out)
                self.assertIn("--adopt", out)
                self.assertIn("--audit", out)
                self.assertIn("--components=", out)
                self.assertIn("--activate-hooks", out)
                self.assertIn("--no-hooks", out)
                self.assertIn("polyglot", out)
        finally:
            for k, v in (("SDLC_BOOTSTRAP_VERSION", old_ver), ("SDLC_BOOTSTRAP_PROG", old_prog)):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_exit_2_flag_validation_before_target_writes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            existing = root / "repo"
            existing.mkdir()
            (existing / "pyproject.toml").write_text('[project]\nname="x"\n', encoding="utf-8")
            before = _snap(existing)

            cases = [
                [str(existing), "--adopt", "--update"],
                [str(existing), "--audit"],
                [str(existing), "--adopt", "--audit", "--interactive"],
                [str(existing), "--adopt", "--audit", "--force"],
                [str(existing), "--json"],
                [str(existing), "--adopt", "--json"],
                [str(existing), "--components=baseline"],
                [str(existing), "--adopt", "--components="],
                [str(existing), "--adopt", "--components=unknown"],
                [str(existing), "--adopt", "--components=baseline,ci", "--no-ci"],
                [str(existing), "--adopt", "--components=baseline,surfaces", "--with-ci"],
                [str(existing), "--adopt", "--activate-hooks", "--no-hooks"],
                [str(existing), "--update", "--activate-hooks", "--no-hooks"],
            ]
            for argv in cases:
                with self.subTest(argv=argv):
                    rc, out, err = _run_cli(argv)
                    self.assertEqual(rc, 2, f"argv={argv}\nout={out}\nerr={err}")
                    self.assertTrue(err.strip(), f"expected stderr error for {argv}")
                    self.assertEqual(_snap(existing), before)

    def test_exit_1_legacy_validation_and_starter_repo_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            missing = root / "missing"
            existing = root / "existing"
            existing.mkdir()

            exit1_cases = [
                [str(missing), "--stack=ruby"],
                [str(missing), "--stack", "--yes"],
                [str(missing), "--stack="],
                [str(missing), "--tools=bogus"],
                [str(missing), "--install-plugins=bogus"],
                [str(missing), "--no-ci", "--with-ci"],
                [str(existing), "--update", "--interactive", "--force"],
                [str(existing), "--dry-run"],
                [str(existing), "--interactive"],
                [str(missing), "--update"],
                [str(missing), "--adopt"],
            ]
            for argv in exit1_cases:
                with self.subTest(argv=argv):
                    rc, out, err = _run_cli(argv)
                    self.assertEqual(rc, 1, f"argv={argv}\nout={out}\nerr={err}")
                    self.assertFalse(missing.exists())

            # Starter repo self-overwrite guard blocks --adopt and --update even with --force
            for argv in (
                [str(REPO_ROOT), "--adopt", "--yes"],
                [str(REPO_ROOT), "--adopt", "--force", "--yes"],
                [str(REPO_ROOT), "--adopt", "--audit", "--json"],
                [str(REPO_ROOT), "--update", "--force", "--yes"],
            ):
                with self.subTest(starter_guard=argv):
                    rc, out, err = _run_cli(argv)
                    self.assertEqual(rc, 1, f"argv={argv}\nout={out}\nerr={err}")
                    self.assertIn("Safety Guard", out + err)

    def test_update_refuses_unmanaged_repos_even_with_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            gf = root / "greenfield"
            gf.mkdir()

            bf = root / "brownfield"
            bf.mkdir()
            (bf / "REVIEW.md").write_text("# Unrelated review doc\n", encoding="utf-8")
            (bf / "package.json").write_text('{"name":"app"}\n', encoding="utf-8")

            foreign = root / "foreign"
            foreign.mkdir()
            (foreign / "REVIEW.md").write_text("# Foreign review\n", encoding="utf-8")
            (foreign / "docs" / "templates").mkdir(parents=True)
            (foreign / "docs" / "templates" / "intent.template.md").write_text("t\n", encoding="utf-8")
            (foreign / "scripts").mkdir()
            (foreign / "scripts" / "check_docs_chain.py").write_text("# custom\n", encoding="utf-8")

            for repo, expected_cls in (
                (gf, "greenfield"),
                (bf, "brownfield"),
                (foreign, "foreign-sdlc"),
            ):
                for extra in ([], ["--force"]):
                    with self.subTest(repo=expected_cls, extra=extra):
                        before = _snap(repo)
                        rc, out, err = _run_cli([str(repo), "--update", "--yes", *extra])
                        self.assertEqual(rc, 2, f"out={out}\nerr={err}")
                        self.assertIn(expected_cls, err)
                        self.assertIn("--adopt --audit", err)
                        self.assertEqual(_snap(repo), before)
                        self.assertFalse((repo / ".sdlc").exists())


class TestAdoptEngine(unittest.TestCase):
    def _make_codahive_fixture(self, repo: Path) -> None:
        repo.mkdir(parents=True, exist_ok=True)
        _git(repo, "init", "-q", "-b", "main")
        (repo / "pyproject.toml").write_text(
            '[project]\nname = "codahive"\n\n[tool.uv.workspace]\nmembers = [\n  "services/api",\n]\n',
            encoding="utf-8",
        )
        (repo / "package.json").write_text('{"name": "web", "workspaces": ["frontend"]}\n', encoding="utf-8")
        for sub in ("services/api", "frontend", "scripts", ".claude/hooks", ".claude/skills/custom-skill", ".claude/agents", "docs/plans"):
            (repo / sub).mkdir(parents=True, exist_ok=True)
        # 4482-word lowercase agents.md with symlinked CLAUDE.md and legacy-named symlink
        words = " ".join(["rule"] * 4480)
        (repo / "agents.md").write_text(f"# Agents\n{words}\n", encoding="utf-8")
        (repo / "CLAUDE.md").symlink_to("agents.md")
        (repo / _tok("GEM", "INI.md")).symlink_to("agents.md")
        (repo / ".gitignore").write_text(
            ".agents/\n.claude/*\n!.claude/settings.json\n!.claude/skills/\n!.claude/agents/\n",
            encoding="utf-8",
        )
        (repo / ".claude" / "hooks" / "guard.py").write_text("# custom guard\n", encoding="utf-8")
        (repo / ".claude" / "skills" / "custom-skill" / "SKILL.md").write_text("---\nname: custom-skill\n---\n", encoding="utf-8")
        (repo / ".claude" / "agents" / "verifier.md").write_text("# custom verifier\n", encoding="utf-8")
        (repo / "scripts" / "check_docs_chain.py").write_text("# custom docs chain\n", encoding="utf-8")
        (repo / "scripts" / "check_agents_md.py").write_text("# custom agents check\n", encoding="utf-8")
        (repo / "scripts" / "generate_docs_index.py").write_text(
            'UNSPECED = [("Auth Core", "services/api/")]\n', encoding="utf-8"
        )
        (repo / "docs" / "plans" / "2025-01-01-legacy-import.md").write_text(
            "---\nslug: legacy-import\nkind: plan\nparent: none\nstatus: shipped\nshipped: deadbeef\n---\n\n- [x] Done\n",
            encoding="utf-8",
        )
        (repo / ".github" / "workflows").mkdir(parents=True)
        (repo / ".github" / "workflows" / "ci.yml").write_text("name: CI\non: push\n", encoding="utf-8")
        _git(repo, "add", "--", ".")
        _git(repo, "commit", "-q", "-m", "initial brownfield import")

    def test_audit_json_is_zero_write_and_matches_schema_with_docs_chain_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = _build_test_payload(root)
            repo = root / "codahive"
            self._make_codahive_fixture(repo)
            before = _snap(repo)

            with mock.patch.object(constants, "SDLC_VERSION", constants.SDLC_VERSION):
                out_buf = io.StringIO()
                err_buf = io.StringIO()
                with redirect_stdout(out_buf), redirect_stderr(err_buf):
                    rc = adopt.run_adopt(
                        repo,
                        audit=True,
                        json_output=True,
                        payload_source=pyz,
                    )
            self.assertEqual(rc, 0, err_buf.getvalue())
            self.assertEqual(_snap(repo), before, "--audit --json must write zero files")
            self.assertFalse((repo / ".sdlc").exists())

            report = json.loads(out_buf.getvalue())
            expected_keys = {
                "schema_version",
                "target",
                "classification",
                "detected_stacks",
                "recommended_stack",
                "recommended_components",
                "recommended_with_ci",
                "gitignored_agents",
                "case_mismatches",
                "symlinked_directives",
                "custom_scripts",
                "custom_skills",
                "custom_agents",
                "existing_ci_workflows",
                "existing_makefile",
                "existing_hooks_path",
                "historical_stats",
                "auto_baseline_guard",
                "conflicts",
            }
            self.assertEqual(set(report.keys()), expected_keys)
            self.assertEqual(report["schema_version"], "sdlc-adopt-audit/v1")
            self.assertEqual(report["target"], str(repo.resolve()))
            self.assertEqual(report["classification"], "foreign-sdlc")
            self.assertEqual(report["detected_stacks"], ["python", "typescript"])
            self.assertEqual(report["recommended_stack"], "polyglot")
            self.assertEqual(report["recommended_components"], ["baseline", "surfaces"])
            self.assertFalse(report["recommended_with_ci"])
            self.assertTrue(report["gitignored_agents"])
            self.assertIn("agents.md", report["case_mismatches"])
            self.assertIn("CLAUDE.md", report["symlinked_directives"])

            stats = report["historical_stats"]
            self.assertEqual(
                set(stats.keys()),
                {
                    "legacy_max_number",
                    "inherited_root_stamps",
                    "unbaselined_docs_chain_errors",
                    "post_baseline_docs_chain_errors",
                    "agents_md_words",
                    "home_path_hits_in_docs",
                },
            )
            self.assertEqual(stats["inherited_root_stamps"], 1)
            self.assertGreater(stats["unbaselined_docs_chain_errors"], 0)
            self.assertEqual(stats["post_baseline_docs_chain_errors"], 0)

            guard = report["auto_baseline_guard"]
            tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
            self.assertEqual(len(guard), 26)
            self.assertEqual(guard["approval_stamp_since"], tomorrow)
            self.assertEqual(guard["spec_mermaid_since"], tomorrow)
            self.assertEqual(guard["spec_alternatives_since"], tomorrow)
            self.assertEqual(guard["feature_map_rule_from"], tomorrow)
            self.assertTrue(guard["allow_inherited_root_stamps"])
            self.assertEqual(guard["agents_md_word_ceiling"], 5000)
            self.assertIn("agents.md", guard["code_prefixes"])
            self.assertIn("services/api/", guard["code_prefixes"])
            self.assertEqual(guard["docs_index_unspeced"], [{"name": "Auth Core", "path": "services/api/"}])

            conflict_keys = {"code", "severity", "path", "message", "resolution"}
            for conflict in report["conflicts"]:
                self.assertEqual(set(conflict.keys()), conflict_keys, conflict)
                self.assertIn(conflict["severity"], ("blocker", "warning", "info"))
                for field in conflict_keys:
                    self.assertIsInstance(conflict[field], str)
                    self.assertTrue(conflict[field].strip(), f"empty {field} in {conflict}")

            conflict_codes = {c["code"] for c in report["conflicts"]}
            self.assertIn("case-mismatch", conflict_codes)
            self.assertIn("symlinked-directive", conflict_codes)
            self.assertIn("custom-script", conflict_codes)

            # Human-readable --adopt --audit also succeeds and prints conflict messages
            human_buf = io.StringIO()
            with redirect_stdout(human_buf):
                rc_human = adopt.run_adopt(repo, audit=True, json_output=False, payload_source=pyz)
            self.assertEqual(rc_human, 0)
            self.assertIn("Conflicts (", human_buf.getvalue())

    def test_adopt_foreign_sdlc_non_overlapping_components_and_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = _build_test_payload(root)
            repo = root / "codahive"
            self._make_codahive_fixture(repo)

            # Dry-run writes zero files
            before = _snap(repo)
            dry_buf = io.StringIO()
            with redirect_stdout(dry_buf):
                rc_dry = adopt.run_adopt(repo, dry_run=True, payload_source=pyz)
            self.assertEqual(rc_dry, 0)
            self.assertEqual(_snap(repo), before)

            # Live --adopt applies baseline,surfaces only
            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                rc = adopt.run_adopt(repo, dry_run=False, payload_source=pyz)
            self.assertEqual(rc, 0)

            # Preserved files & symlinks
            self.assertTrue((repo / "agents.md").is_file())
            self.assertTrue((repo / "CLAUDE.md").is_symlink())
            self.assertEqual(os.readlink(repo / "CLAUDE.md"), "agents.md")
            self.assertIn("custom docs chain", (repo / "scripts" / "check_docs_chain.py").read_text(encoding="utf-8"))
            self.assertFalse((repo / ".sdlc" / "scripts").exists())
            self.assertFalse((repo / "docs" / "INDEX.md").exists())
            self.assertFalse((repo / "Makefile").exists())
            self.assertFalse((repo / ".github" / "workflows" / "sdlc-ci.yml").exists())

            # .agents/hooks.json points to ../.claude/hooks/guard.py + upstream snapshot saved
            hooks_text = (repo / ".agents" / "hooks.json").read_text(encoding="utf-8")
            self.assertIn("../.claude/hooks/guard.py", hooks_text)
            backup_dirs = list((repo / ".sdlc" / ".backup").iterdir())
            self.assertTrue(any((b / "upstream" / ".agents" / "hooks.json").is_file() for b in backup_dirs))

            # .gitignore un-ignored .agents/* and normalized .claude/*
            gi = (repo / ".gitignore").read_text(encoding="utf-8").splitlines()
            self.assertIn(".agents/*", gi)
            self.assertIn("!.agents/skills/", gi)
            self.assertIn("!.claude/skills", gi)
            self.assertNotIn("!.claude/skills/", gi)

            # Manifest persists components = ["baseline", "surfaces"]
            man = manifest.read_manifest(repo)
            self.assertIsNotNone(man)
            assert man is not None
            self.assertEqual(man["components"], ["baseline", "surfaces"])
            self.assertEqual(man["detected_stacks"], ["python", "typescript"])

    def test_adopt_surfaces_without_gates_no_guard_defers_hooks_and_advises(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = _build_test_payload(root)
            repo = root / "plain-brownfield"
            repo.mkdir()
            (repo / "pyproject.toml").write_text('[project]\nname="x"\n', encoding="utf-8")

            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                rc = adopt.run_adopt(
                    repo,
                    components=["baseline", "surfaces"],
                    payload_source=pyz,
                )
            self.assertEqual(rc, 0)
            self.assertFalse((repo / ".agents" / "hooks.json").exists())
            self.assertFalse((repo / ".claude" / "settings.json").exists())
            self.assertIn("[ADVISORY]", out_buf.getvalue())

    def test_adopt_polyglot_brownfield_existing_ci_and_conditional_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = _build_test_payload(root)
            repo = root / "poly-app"
            repo.mkdir()
            _git(repo, "init", "-q", "-b", "main")
            (repo / "pyproject.toml").write_text('[project]\nname="app"\n', encoding="utf-8")
            (repo / "package.json").write_text('{"name":"app"}\n', encoding="utf-8")
            (repo / ".github" / "workflows").mkdir(parents=True)
            (repo / ".github" / "workflows" / "ci.yml").write_text("name: Existing\non: push\n", encoding="utf-8")
            # Introduce a docs-chain violation so conditional hooks stay unset
            (repo / "docs" / "specs").mkdir(parents=True)
            (repo / "docs" / "specs" / "2026-12-06-broken-design.md").write_text("# missing fm\n", encoding="utf-8")
            _git(repo, "add", "--", ".")
            _git(repo, "commit", "-q", "-m", "init")

            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                rc = adopt.run_adopt(repo, payload_source=pyz)
            self.assertEqual(rc, 0)
            self.assertTrue((repo / "Makefile").is_file())
            self.assertIn("Polyglot", (repo / ".sdlc" / "scripts" / "verify.sh").read_text(encoding="utf-8"))
            self.assertFalse((repo / ".github" / "workflows" / "sdlc-ci.yml").exists())
            self.assertTrue((repo / ".github" / "workflows" / "ci.yml").is_file())
            # core.hooksPath remains unset due to failing docs-chain check
            hp = subprocess.run(
                ["git", "-C", str(repo), "config", "--get", "core.hooksPath"],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.strip()
            self.assertEqual(hp, "")
            self.assertIn("[ADVISORY]", out_buf.getvalue())

    def test_audit_conflict_items_exact_keys_with_makefile_and_hooks_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = _build_test_payload(root)
            repo = root / "conflicts-repo"
            repo.mkdir()
            _git(repo, "init", "-q", "-b", "main")
            (repo / "pyproject.toml").write_text('[project]\nname="x"\n', encoding="utf-8")
            (repo / "Makefile").write_text("all:\n\techo ok\n", encoding="utf-8")
            _git(repo, "config", "core.hooksPath", ".husky")
            (repo / ".gitignore").write_text(".agents/\n", encoding="utf-8")
            (repo / "docs" / "notes").mkdir(parents=True)
            home_sample = "/" + "Users" + "/dev/project"
            (repo / "docs" / "notes" / "old.md").write_text(f"{home_sample}\n", encoding="utf-8")
            _git(repo, "add", "--", ".")
            _git(repo, "commit", "-q", "-m", "init")

            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                rc = adopt.run_adopt(repo, audit=True, json_output=True, payload_source=pyz)
            self.assertEqual(rc, 0)
            report = json.loads(out_buf.getvalue())
            codes = {c["code"] for c in report["conflicts"]}
            self.assertIn("existing-makefile", codes)
            self.assertIn("existing-hooks-path", codes)
            self.assertIn("gitignored-agents", codes)
            self.assertIn("home-path-hits-in-docs", codes)
            for item in report["conflicts"]:
                self.assertEqual(
                    set(item.keys()),
                    {"code", "severity", "path", "message", "resolution"},
                    item,
                )

    def test_agents_md_word_ceiling_headroom_formula(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = _build_test_payload(root)
            cases = [
                (0, 2500),
                (1200, 2500),
                (2500, 2500),
                (2501, 3000),
                (2850, 3500),
                (3900, 4500),
                (4482, 5000),
            ]
            for word_count, expected_ceiling in cases:
                with self.subTest(words=word_count, expected=expected_ceiling):
                    repo = root / f"words-{word_count}"
                    repo.mkdir()
                    (repo / "pyproject.toml").write_text('[project]\nname="w"\n', encoding="utf-8")
                    if word_count > 0:
                        (repo / "AGENTS.md").write_text(
                            " ".join(["word"] * word_count) + "\n", encoding="utf-8"
                        )
                    report = adopt.build_audit_report(repo, payload_source=pyz)
                    self.assertEqual(
                        report["auto_baseline_guard"]["agents_md_word_ceiling"],
                        expected_ceiling,
                    )

    def test_adopt_defaults_omitted_target_directory_to_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "cwd-adopt"
            repo.mkdir()
            (repo / "pyproject.toml").write_text('[project]\nname="cwd"\n', encoding="utf-8")

            rc_audit, out_audit, err_audit = _run_cli(["--adopt", "--audit", "--json"], cwd=repo)
            self.assertEqual(rc_audit, 0, out_audit + err_audit)
            report = json.loads(out_audit)
            self.assertEqual(report["target"], str(repo.resolve()))
            self.assertEqual(report["classification"], "brownfield")
            self.assertFalse((repo / ".sdlc").exists())

            rc_apply, out_apply, err_apply = _run_cli(["--adopt", "--yes"], cwd=repo)
            self.assertEqual(rc_apply, 0, out_apply + err_apply)
            self.assertTrue((repo / ".sdlc" / "manifest.json").is_file())

            # --update without <target-directory> still exits 1
            rc_upd, _, err_upd = _run_cli(["--update", "--yes"], cwd=repo)
            self.assertEqual(rc_upd, 1)
            self.assertIn("Missing required <target-directory>", err_upd)

            # _load_check_docs_chain_bytes falls back cleanly on OSError without silent swallow
            with mock.patch.object(adopt, "load_embeds_payload", side_effect=OSError("boom")):
                loaded = adopt._load_check_docs_chain_bytes(None)
                self.assertIsNotNone(loaded)
                self.assertIn(b"check_docs_chain", loaded or b"")

    def test_adopt_with_eval_integrity_updates_manifest_with_correct_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = _build_test_payload(root)
            repo = root / "eval-adopt"
            repo.mkdir()
            (repo / "pyproject.toml").write_text('[project]\nname="evalapp"\n', encoding="utf-8")
            (repo / "evals").mkdir()
            # Pre-existing custom eval-config.json so --adopt preserves it and manifest must hash the preserved file
            (repo / "evals" / "eval-config.json").write_text(
                json.dumps({"cases": [{"id": "custom", "type": "static", "target": "README.md", "must_contain": ["evalapp"]}]})
                + "\n",
                encoding="utf-8",
            )

            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                rc = adopt.run_adopt(
                    repo,
                    with_eval_integrity=True,
                    payload_source=pyz,
                )
            self.assertEqual(rc, 0, out_buf.getvalue())
            audit_script = repo / ".sdlc" / "scripts" / "audit_eval_integrity.py"
            self.assertTrue(audit_script.is_file())
            chk = subprocess.run(
                [sys.executable, "-B", str(audit_script), "--repo", str(repo)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
            man = manifest.read_manifest(repo)
            assert man is not None
            em_bytes = (repo / "evals" / "manifest.json").read_bytes()
            self.assertEqual(man["files"]["evals/manifest.json"]["sha256"], adopt.sha256_bytes(em_bytes))

            # If audit_eval_integrity.py exits non-zero (e.g., broken dataset ref), emit explicit advisory
            repo_bad = root / "eval-adopt-bad"
            repo_bad.mkdir()
            (repo_bad / "pyproject.toml").write_text('[project]\nname="bad"\n', encoding="utf-8")
            (repo_bad / "evals").mkdir()
            (repo_bad / "evals" / "manifest.json").write_text(
                json.dumps({"schema_version": 1, "datasets": [{"path": "evals/missing.json", "sha256": "0" * 64}]})
                + "\n",
                encoding="utf-8",
            )
            bad_buf = io.StringIO()
            with redirect_stdout(bad_buf):
                rc_bad = adopt.run_adopt(repo_bad, with_eval_integrity=True, payload_source=pyz)
            self.assertEqual(rc_bad, 0)
            self.assertIn("[ADVISORY]", bad_buf.getvalue())
            self.assertIn("audit_eval_integrity.py", bad_buf.getvalue())

    def test_adopt_runs_ensure_agents_unignored_before_writes_and_aborts_on_external_ignore_without_gitignore(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = _build_test_payload(root)

            # Case 1: repo has NO .gitignore, external excludesFile ignores .agents/
            repo_no_gi = root / "no-gi-ext"
            repo_no_gi.mkdir()
            _git(repo_no_gi, "init", "-q", "-b", "main")
            (repo_no_gi / "pyproject.toml").write_text('[project]\nname="ext"\n', encoding="utf-8")
            (repo_no_gi / ".claude" / "hooks").mkdir(parents=True)
            (repo_no_gi / ".claude" / "hooks" / "guard.py").write_text("# custom guard\n", encoding="utf-8")
            ext_ignore = root / "global-excludes"
            ext_ignore.write_text(".agents/\n", encoding="utf-8")
            _git(repo_no_gi, "config", "core.excludesFile", str(ext_ignore))
            _git(repo_no_gi, "add", "--", ".")
            _git(repo_no_gi, "commit", "-q", "-m", "init")

            events: list[str] = []
            orig_ensure = adopt.ensure_agents_unignored
            orig_write = adopt.safe_write_bytes
            orig_symlink = os.symlink

            def spy_ensure(*args, **kwargs):
                events.append("ensure_agents_unignored")
                return orig_ensure(*args, **kwargs)

            def spy_write(target_root, rel, *args, **kwargs):
                events.append(f"write:{rel}")
                return orig_write(target_root, rel, *args, **kwargs)

            def spy_symlink(src, dst, *args, **kwargs):
                events.append(f"symlink:{Path(dst).name}")
                return orig_symlink(src, dst, *args, **kwargs)

            out_buf = io.StringIO()
            with (
                mock.patch.object(adopt, "ensure_agents_unignored", side_effect=spy_ensure),
                mock.patch.object(adopt, "safe_write_bytes", side_effect=spy_write),
                mock.patch.object(adopt.os, "symlink", side_effect=spy_symlink),
                redirect_stdout(out_buf),
            ):
                rc = adopt.run_adopt(repo_no_gi, payload_source=pyz)
            self.assertEqual(rc, 0)
            self.assertTrue(events)
            self.assertEqual(events[0], "ensure_agents_unignored")
            self.assertFalse((repo_no_gi / ".agents").exists())
            self.assertFalse((repo_no_gi / ".claude" / "skills").exists())
            self.assertFalse((repo_no_gi / ".claude" / "skills").is_symlink())
            self.assertFalse((repo_no_gi / ".claude" / "agents").exists())
            self.assertFalse((repo_no_gi / ".claude" / "agents").is_symlink())
            self.assertIn("[MANUAL MIGRATION]", out_buf.getvalue())
            self.assertNotIn("[ADVISORY] .agents/hooks.json points to", out_buf.getvalue())

            # Case 2: repo has .gitignore ignoring .agents/ (no external ignore) -> ensure runs BEFORE .agents/ writes & symlinks
            repo_gi = root / "gi-order"
            repo_gi.mkdir()
            _git(repo_gi, "init", "-q", "-b", "main")
            (repo_gi / "pyproject.toml").write_text('[project]\nname="gi"\n', encoding="utf-8")
            (repo_gi / ".gitignore").write_text(".agents/\n", encoding="utf-8")
            _git(repo_gi, "add", "--", ".")
            _git(repo_gi, "commit", "-q", "-m", "init")

            events_gi: list[str] = []

            def spy_ensure_gi(*args, **kwargs):
                events_gi.append("ensure_agents_unignored")
                return orig_ensure(*args, **kwargs)

            def spy_write_gi(target_root, rel, *args, **kwargs):
                events_gi.append(f"write:{rel}")
                return orig_write(target_root, rel, *args, **kwargs)

            def spy_symlink_gi(src, dst, *args, **kwargs):
                events_gi.append(f"symlink:{Path(dst).name}")
                return orig_symlink(src, dst, *args, **kwargs)

            out_gi = io.StringIO()
            with (
                mock.patch.object(adopt, "ensure_agents_unignored", side_effect=spy_ensure_gi),
                mock.patch.object(adopt, "safe_write_bytes", side_effect=spy_write_gi),
                mock.patch.object(adopt.os, "symlink", side_effect=spy_symlink_gi),
                redirect_stdout(out_gi),
            ):
                rc_gi = adopt.run_adopt(repo_gi, payload_source=pyz)
            self.assertEqual(rc_gi, 0)
            self.assertEqual(events_gi[0], "ensure_agents_unignored")
            self.assertTrue(any(e.startswith("write:.agents/") for e in events_gi))
            self.assertTrue((repo_gi / ".claude" / "skills").is_symlink())
            self.assertIn(".sdlc/.backup/", (repo_gi / ".gitignore").read_text(encoding="utf-8"))
            self.assertIn("evals/last-results.json", (repo_gi / ".gitignore").read_text(encoding="utf-8"))


class TestUpdateEngineSafety(unittest.TestCase):
    def test_update_respects_manifest_components_preserves_custom_verifier_and_guards_apfs_and_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = _build_test_payload(root)

            # 1. Partial components ["baseline", "surfaces"] never creates gates/ci files on --update
            repo_partial = root / "partial"
            repo_partial.mkdir()
            (repo_partial / ".sdlc").mkdir()
            (repo_partial / "scripts").mkdir()
            (repo_partial / "scripts" / "check_docs_chain.py").write_text("# custom unmoved\n", encoding="utf-8")
            (repo_partial / "docs").mkdir()
            (repo_partial / "docs" / "FEATURE-MAP.md").write_text("Check via `scripts/check_docs_chain.py`.\n", encoding="utf-8")
            (repo_partial / "agents.md").write_text("# Lower\n", encoding="utf-8")
            (repo_partial / "CLAUDE.md").symlink_to("agents.md")
            gem_name = _tok("GEM", "INI.md")
            (repo_partial / gem_name).symlink_to("agents.md")
            manifest.write_manifest(
                repo_partial,
                layout="tidy",
                project_name="Partial",
                stack="python",
                components=["baseline", "surfaces"],
                with_live_gate=False,
                with_eval_integrity=False,
                with_ci=False,
                tools=["antigravity", "claude"],
            )
            (repo_partial / ".sdlc" / "guard.json").write_text('{"code_prefixes": ["src/"]}\n', encoding="utf-8")

            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                rc = update.run_update(repo_partial, dry_run=False, payload_source=pyz)
            self.assertEqual(rc, 0)
            self.assertFalse((repo_partial / ".sdlc" / "scripts").exists())
            self.assertFalse((repo_partial / "Makefile").exists())
            self.assertFalse((repo_partial / ".github" / "workflows" / "sdlc-ci.yml").exists())
            # moved_sdlc_scripts is empty -> docs/FEATURE-MAP.md did NOT rewrite scripts/check_docs_chain.py
            self.assertIn("scripts/check_docs_chain.py", (repo_partial / "docs" / "FEATURE-MAP.md").read_text(encoding="utf-8"))
            # APFS/symlink guards preserved lowercase agents.md, CLAUDE.md symlink, and GEM* symlink
            self.assertEqual((repo_partial / "agents.md").read_text(encoding="utf-8"), "# Lower\n")
            self.assertTrue((repo_partial / "CLAUDE.md").is_symlink())
            self.assertTrue((repo_partial / gem_name).is_symlink())
            self.assertIn("WARN+SKIP", out_buf.getvalue())
            self.assertIn("[MANUAL MIGRATION]", out_buf.getvalue())

            # 2. Customized legacy verifier preserved into .agents/agents/verifier.md with upstream snapshot
            repo_ver = root / "custom-verifier"
            emit.emit_sdlc_tree(
                repo_ver,
                layout="tidy",
                stack="python",
                project_name="CustomVer",
                payload_source=pyz,
                run_post_hooks=False,
            )
            shutil.rmtree(repo_ver / ".agents" / "agents")
            (repo_ver / ".claude" / "agents").mkdir(parents=True)
            (repo_ver / ".claude" / "agents" / "verifier.md").write_text(
                "---\nname: verifier\ndescription: Custom verifier\ntools: [Read]\nreadonly: true\n---\nCustom body.\n",
                encoding="utf-8",
            )
            manifest.write_manifest(
                repo_ver,
                layout="tidy",
                project_name="CustomVer",
                stack="python",
                with_live_gate=False,
                with_eval_integrity=False,
                with_ci=True,
                tools=["antigravity", "claude"],
            )
            ver_out = io.StringIO()
            with redirect_stdout(ver_out):
                rc_ver = update.run_update(repo_ver, dry_run=False, payload_source=pyz)
            self.assertEqual(rc_ver, 0)
            self.assertTrue((repo_ver / ".agents" / "agents" / "verifier.md").is_file())
            self.assertIn(
                "Custom body.",
                (repo_ver / ".agents" / "agents" / "verifier.md").read_text(encoding="utf-8"),
            )
            backups = list((repo_ver / ".sdlc" / ".backup").iterdir())
            self.assertTrue(
                any((b / "upstream" / ".agents" / "agents" / "verifier.md").is_file() for b in backups)
            )
            self.assertIn("[ADVISORY]", ver_out.getvalue())

    def test_update_executes_from_packed_sdlc_pyz(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = root / "sdlc.pyz"
            embeds_obj = json.loads((REPO_ROOT / "scripts" / "bootstrap" / "embeds.json").read_text(encoding="utf-8"))
            corpus_text = (REPO_ROOT / "scripts" / "bootstrap" / "corpus.json").read_text(encoding="utf-8")
            embeds = embeds_obj["embeds"]
            payload_embeds = [{k: e[k] for k in ("id", "mode", "target", "tokens") if k in e} for e in embeds]
            engine_dir = REPO_ROOT / "scripts" / "bootstrap" / "engine"
            with zipfile.ZipFile(pyz, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr(
                    "__main__.py",
                    "import sys\nfrom engine.cli import main\nsys.exit(main(sys.argv[1:]))\n",
                )
                for p in sorted(engine_dir.glob("*.py")):
                    zf.writestr(f"engine/{p.name}", p.read_text(encoding="utf-8"))
                zf.writestr("payload/embeds.json", json.dumps(payload_embeds, indent=2) + "\n")
                zf.writestr("payload/corpus.json", corpus_text)
                for entry in embeds:
                    src_text = (REPO_ROOT / entry["source"]).read_text(encoding="utf-8")
                    if entry["mode"] == "tokenized":
                        for src, dst in entry["tokens"]:
                            src_text = src_text.replace(src, dst)
                    zf.writestr(f"payload/files/{entry['id']}", src_text.encode("utf-8"))

            target = root / "app"
            target.mkdir()
            (target / "pyproject.toml").write_text('[project]\nname="app"\n', encoding="utf-8")
            res_audit = subprocess.run(
                [sys.executable, str(pyz), str(target), "--adopt", "--audit", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_audit.returncode, 0, res_audit.stdout + res_audit.stderr)
            report = json.loads(res_audit.stdout)
            self.assertEqual(report["schema_version"], "sdlc-adopt-audit/v1")
            self.assertEqual(report["classification"], "brownfield")

            res_adopt = subprocess.run(
                [sys.executable, str(pyz), str(target), "--adopt", "--yes"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_adopt.returncode, 0, res_adopt.stdout + res_adopt.stderr)
            res_upd = subprocess.run(
                [sys.executable, str(pyz), str(target), "--update", "--dry-run", "--yes"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_upd.returncode, 0, res_upd.stdout + res_upd.stderr)
            self.assertIn("Update Summary:", res_upd.stdout)

    def test_update_conditional_hooks_and_syntax_broken_script_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = _build_test_payload(root)

            repo = root / "cond-hooks"
            emit.emit_sdlc_tree(
                repo,
                layout="tidy",
                stack="python",
                project_name="CondHooks",
                payload_source=pyz,
                run_post_hooks=False,
            )
            _git(repo, "init", "-q", "-b", "main")
            _git(repo, "add", "--", ".")
            _git(repo, "commit", "-q", "-m", "init")
            manifest.write_manifest(
                repo,
                layout="tidy",
                project_name="CondHooks",
                stack="python",
                with_live_gate=False,
                with_eval_integrity=False,
                with_ci=True,
                tools=["antigravity", "claude"],
            )
            # Break docs chain and add syntax-broken custom verify.sh
            (repo / "docs" / "specs" / "2026-12-06-broken-design.md").write_text(
                "# missing yaml\n", encoding="utf-8"
            )
            bad_verify = '#!/usr/bin/env bash\nROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"\nif [ -d src ; then\n'
            (repo / ".sdlc" / "scripts" / "verify.sh").write_text(bad_verify, encoding="utf-8")

            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                rc = update.run_update(repo, dry_run=False, payload_source=pyz)
            self.assertEqual(rc, 0)
            self.assertEqual(
                (repo / ".sdlc" / "scripts" / "verify.sh").read_text(encoding="utf-8"),
                bad_verify,
            )
            self.assertIn("[MANUAL MIGRATION] .sdlc/scripts/verify.sh", out_buf.getvalue())
            hp = subprocess.run(
                ["git", "-C", str(repo), "config", "--get", "core.hooksPath"],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.strip()
            self.assertEqual(hp, "")
            self.assertIn("[ADVISORY]", out_buf.getvalue())

            # --no-hooks suppresses even when --activate-hooks is absent and docs pass
            (repo / "docs" / "specs" / "2026-12-06-broken-design.md").unlink()
            out_no = io.StringIO()
            with redirect_stdout(out_no):
                rc_no = update.run_update(repo, dry_run=False, no_hooks=True, payload_source=pyz)
            self.assertEqual(rc_no, 0)
            hp_no = subprocess.run(
                ["git", "-C", str(repo), "config", "--get", "core.hooksPath"],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.strip()
            self.assertEqual(hp_no, "")

            # --activate-hooks activates core.hooksPath cleanly
            out_act = io.StringIO()
            with redirect_stdout(out_act):
                rc_act = update.run_update(repo, dry_run=False, activate_hooks=True, payload_source=pyz)
            self.assertEqual(rc_act, 0)
            hp_act = subprocess.run(
                ["git", "-C", str(repo), "config", "--get", "core.hooksPath"],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.strip()
            self.assertEqual(hp_act, ".githooks")


if __name__ == "__main__":
    unittest.main()
