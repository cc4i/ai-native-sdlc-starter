"""Unit tests for Track A modular bootstrap engine and zipapp packer."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from scripts import build_bootstrap
from scripts.bootstrap.engine import (
    constants,
    corpus,
    emit,
    inspect_repo,
    manifest,
    plugins,
    wizard,
)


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


def _legacy_tok(*parts: str) -> str:
    return "".join(parts)


class TestConstants(unittest.TestCase):
    def test_constants_and_resolvers(self) -> None:
        self.assertEqual(constants.SDLC_VERSION, "1.1.0")
        self.assertEqual(
            constants.SUPPORTED_STACKS,
            ("python", "typescript", "go", "rust", "polyglot", "generic"),
        )
        self.assertEqual(len(constants.CATALOG_SKILLS), 11)
        self.assertIn("adopt-sdlc", constants.CATALOG_SKILLS)
        self.assertIn("antigravity", constants.SUPPORTED_TOOLS)
        self.assertIn("claude", constants.SUPPORTED_TOOLS)
        self.assertIn("src/", constants.DEFAULT_CODE_PREFIXES)

        old_ver = os.environ.pop("SDLC_BOOTSTRAP_VERSION", None)
        old_prog = os.environ.pop("SDLC_BOOTSTRAP_PROG", None)
        try:
            self.assertEqual(constants.resolve_bootstrap_version(), constants.SDLC_VERSION)
            self.assertEqual(constants.resolve_bootstrap_prog(), "bootstrap.sh")
            os.environ["SDLC_BOOTSTRAP_VERSION"] = "2.3.4"
            os.environ["SDLC_BOOTSTRAP_PROG"] = "custom-boot.sh"
            self.assertEqual(constants.resolve_bootstrap_version(), "2.3.4")
            self.assertEqual(constants.resolve_bootstrap_prog(), "custom-boot.sh")
        finally:
            if old_ver is None:
                os.environ.pop("SDLC_BOOTSTRAP_VERSION", None)
            else:
                os.environ["SDLC_BOOTSTRAP_VERSION"] = old_ver
            if old_prog is None:
                os.environ.pop("SDLC_BOOTSTRAP_PROG", None)
            else:
                os.environ["SDLC_BOOTSTRAP_PROG"] = old_prog


class TestCorpus(unittest.TestCase):
    def test_load_corpus_from_file_and_pyz_and_known_upstream(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            sample_body = b"print('hello')\n"
            sample_sha = corpus.sha256_bytes(sample_body)
            data = {
                "hashes": {"scripts/tool.py": [sample_sha]},
                "templates": {
                    "README.md": ["# @PROJECT_NAME@ (@STACK@) @DATE_TODAY@"],
                    "README.md#append": ["- **Extra:** `ok`"],
                },
            }
            corpus_file = root / "corpus.json"
            corpus_file.write_text(json.dumps(data), encoding="utf-8")
            loaded = corpus.load_corpus(corpus_file)
            self.assertEqual(loaded["hashes"]["scripts/tool.py"], [sample_sha])
            self.assertTrue(
                corpus.known_upstream(
                    ".sdlc/scripts/tool.py",
                    sample_body,
                    project_name="Demo",
                    stack="python",
                    corpus=loaded,
                )
            )
            readme = b"# Demo (python) 2026-12-07\n- **Extra:** `ok`\n"
            self.assertTrue(
                corpus.known_upstream(
                    "README.md",
                    readme,
                    project_name="Demo",
                    stack="python",
                    corpus=loaded,
                )
            )
            self.assertFalse(
                corpus.known_upstream(
                    "README.md",
                    b"# Modified\n",
                    project_name="Demo",
                    stack="python",
                    corpus=loaded,
                )
            )

            pyz = root / "sdlc.pyz"
            with zipfile.ZipFile(pyz, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("payload/corpus.json", json.dumps(data))
            self.assertEqual(corpus.load_corpus(pyz), loaded)

            # evals/manifest.json normalized SHA matching
            em_v1 = json.dumps({"datasets": [{"path": "d.jsonl", "sha256": "aaa"}]}, sort_keys=True).encode("utf-8")
            em_v2 = json.dumps({"datasets": [{"path": "d.jsonl", "sha256": "bbb"}]}, sort_keys=True).encode("utf-8")
            norm_str = corpus.normalize_eval_manifest(em_v1)
            self.assertIsNotNone(norm_str)
            assert norm_str is not None
            em_corpus = {
                "hashes": {"evals/manifest.json": [corpus.sha256_bytes(norm_str.encode("utf-8"))]},
                "templates": {},
            }
            self.assertTrue(
                corpus.known_upstream(
                    "evals/manifest.json",
                    em_v2,
                    project_name="Demo",
                    stack="python",
                    corpus=em_corpus,
                )
            )


class TestInspectRepo(unittest.TestCase):
    def test_provenance_classification_priority_with_foreign_before_review_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            gf = root / "greenfield"
            gf.mkdir()
            self.assertEqual(inspect_repo.classify_repo(gf), "greenfield")

            bf = root / "brownfield"
            bf.mkdir()
            (bf / "pyproject.toml").write_text('[project]\nname="app"\n', encoding="utf-8")
            self.assertEqual(inspect_repo.classify_repo(bf), "brownfield")

            review_only = root / "review-only"
            review_only.mkdir()
            (review_only / "REVIEW.md").write_text("# Unrelated review\n", encoding="utf-8")
            (review_only / "package.json").write_text('{"name":"app"}\n', encoding="utf-8")
            self.assertEqual(inspect_repo.classify_repo(review_only), "brownfield")

            foreign_with_review = root / "foreign-review"
            foreign_with_review.mkdir()
            (foreign_with_review / "REVIEW.md").write_text("# Review\n", encoding="utf-8")
            (foreign_with_review / "docs" / "templates").mkdir(parents=True)
            (foreign_with_review / "docs" / "templates" / "intent.template.md").write_text(
                "t\n", encoding="utf-8"
            )
            (foreign_with_review / "scripts").mkdir()
            (foreign_with_review / "scripts" / "check_docs_chain.py").write_text(
                "# custom\n", encoding="utf-8"
            )
            self.assertEqual(inspect_repo.classify_repo(foreign_with_review), "foreign-sdlc")

            legacy = root / "legacy"
            legacy.mkdir()
            (legacy / "REVIEW.md").write_text("# Review\n", encoding="utf-8")
            (legacy / "scripts").mkdir()
            (legacy / "scripts" / "check-artifacts.sh").write_text("#!/bin/sh\n", encoding="utf-8")
            self.assertEqual(inspect_repo.classify_repo(legacy), "sdlc-legacy")

            tidy = root / "tidy"
            tidy.mkdir()
            (tidy / ".sdlc").mkdir()
            (tidy / ".sdlc" / "guard.json").write_text("{}\n", encoding="utf-8")
            self.assertEqual(inspect_repo.classify_repo(tidy), "sdlc-tidy")

    def test_detect_stacks_polyglot_order_and_toml_multiline_parser(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            (repo / "Cargo.toml").write_text("[package]\nname='r'\n", encoding="utf-8")
            (repo / "go.mod").write_text("module example.com/app\n", encoding="utf-8")
            (repo / "package.json").write_text(
                json.dumps({"workspaces": ["apps/web", "packages/*", "../escape"]}),
                encoding="utf-8",
            )
            (repo / "pyproject.toml").write_text(
                """
[project]
name = "demo" # inline comment
requires-python = ">=3.9"

[tool.uv.workspace]
members = [
    "services/api", # inline comment inside array
    'libs/core',
    "packages/*",
]
""".lstrip(),
                encoding="utf-8",
            )
            parsed = inspect_repo.parse_toml_fallback((repo / "pyproject.toml").read_text(encoding="utf-8"))
            self.assertEqual(
                parsed["tool"]["uv"]["workspace"]["members"],
                ["services/api", "libs/core", "packages/*"],
            )
            stacks = inspect_repo.detect_stacks(repo)
            self.assertEqual(stacks, ["python", "typescript", "go", "rust"])
            self.assertEqual(inspect_repo.recommend_stack(stacks), "polyglot")

            for sub in ("apps/web", "services/api", "libs/core", "src", "scripts"):
                (repo / sub).mkdir(parents=True)
            (repo / "agents.md").write_text("# lower\n", encoding="utf-8")
            prefixes = inspect_repo.discover_code_prefixes(repo)
            for expected in ("src/", "scripts/", "apps/web/", "services/api/", "libs/core/", "agents.md"):
                self.assertIn(expected, prefixes)
            self.assertNotIn("packages/*/", prefixes)
            self.assertNotIn("../escape/", prefixes)

    def test_inherited_root_stamps_gitignore_case_symlinks_and_unspeced(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _git(repo, "init", "-q", "-b", "main")
            (repo / "docs" / "plans").mkdir(parents=True)
            (repo / "scripts").mkdir()
            (repo / ".claude").mkdir()
            (repo / "agents.md").write_text("# Agents\n", encoding="utf-8")
            (repo / "CLAUDE.md").symlink_to("agents.md")
            gem_name = _legacy_tok("GEMINI", ".md")
            (repo / gem_name).symlink_to("agents.md")
            (repo / ".gitignore").write_text(
                ".agents/\n.claude/*\n!.claude/skills/\n!.claude/agents/\n",
                encoding="utf-8",
            )
            (repo / "docs" / "plans" / "2025-01-01-imported-plan.md").write_text(
                "---\nslug: imp\nkind: plan\nstatus: shipped\nshipped: deadbeef\n---\n",
                encoding="utf-8",
            )
            (repo / "scripts" / "generate_docs_index.py").write_text(
                'UNSPECED = [("Auth Base", "src/auth/"), ("Core CLI", "cmd/core/")]\n',
                encoding="utf-8",
            )
            _git(repo, "add", "--", ".")
            _git(repo, "commit", "-q", "-m", "initial import")

            report = inspect_repo.inspect_repo(repo)
            self.assertEqual(report.classification, "foreign-sdlc")
            self.assertTrue(report.gitignored_agents)
            self.assertIn("agents.md", report.case_mismatches)
            self.assertEqual(
                report.symlinked_directives,
                {"CLAUDE.md": "agents.md", gem_name: "agents.md"},
            )
            self.assertEqual(report.inherited_root_stamps, 1)
            self.assertEqual(
                report.docs_index_unspeced,
                [
                    {"name": "Auth Base", "path": "src/auth/"},
                    {"name": "Core CLI", "path": "cmd/core/"},
                ],
            )
            self.assertFalse(inspect_repo.exact_regular_file(repo, "AGENTS.md"))
            self.assertFalse(inspect_repo.exact_regular_file(repo, "CLAUDE.md"))
            self.assertTrue(inspect_repo.exact_regular_file(repo, "agents.md"))

            # Subsequent commit modifying a root-stamped plan revokes root exemption
            (repo / "docs" / "plans" / "2025-01-01-imported-plan.md").write_text(
                "---\nslug: imp\nkind: plan\nstatus: shipped\nshipped: deadbeef\n---\nEdited.\n",
                encoding="utf-8",
            )
            _git(repo, "add", "--", "docs/plans/2025-01-01-imported-plan.md")
            _git(repo, "commit", "-q", "-m", "edit plan")
            self.assertEqual(inspect_repo.count_inherited_root_stamps(repo), 0)

            # Fallback UNSPECED parsing from docs/INDEX.md when script lacks UNSPECED
            (repo / "scripts" / "generate_docs_index.py").unlink()
            (repo / "docs" / "INDEX.md").write_text(
                "# Index\n\n## Shipped without any artifact\n\n"
                "| Initiative | Entry point |\n|---|---|\n"
                "| Fallback Item | `pkg/fallback/` |\n",
                encoding="utf-8",
            )
            self.assertEqual(
                inspect_repo.extract_unspeced(repo),
                [{"name": "Fallback Item", "path": "pkg/fallback/"}],
            )


class TestEmit(unittest.TestCase):
    def test_ensure_agents_unignored_and_external_ignore_abort(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _git(repo, "init", "-q", "-b", "main")
            (repo / ".gitignore").write_text(
                ".agents/\n.claude/*\n!.claude/settings.json\n!.claude/skills/\n!.claude/agents/\n",
                encoding="utf-8",
            )
            _git(repo, "add", "--", ".gitignore")
            _git(repo, "commit", "-q", "-m", "init")

            dry = emit.ensure_agents_unignored(repo, dry_run=True)
            self.assertTrue(dry.changed)
            self.assertFalse(dry.backed_up)
            self.assertFalse((repo / ".sdlc" / ".backup").exists())

            backup_root = repo / ".sdlc" / ".backup" / "20261207T000000Z"
            res = emit.ensure_agents_unignored(repo, dry_run=False, backup_root=backup_root)
            self.assertTrue(res.changed)
            self.assertTrue(res.backed_up)
            self.assertFalse(res.aborted)
            self.assertTrue((backup_root / ".gitignore").is_file())
            gi_lines = (repo / ".gitignore").read_text(encoding="utf-8").splitlines()
            for expected in (
                ".agents/*",
                "!.agents/skills/",
                "!.agents/agents/",
                "!.agents/hooks.json",
                "!.claude/skills",
                "!.claude/agents",
            ):
                self.assertIn(expected, gi_lines)
            self.assertNotIn("!.claude/skills/", gi_lines)
            self.assertNotIn("!.claude/agents/", gi_lines)
            self.assertFalse(inspect_repo.inspect_gitignore(repo).gitignored_agents)

            # /.agents/** variant also normalizes cleanly
            (repo / ".gitignore").write_text("/.agents/**\n", encoding="utf-8")
            norm_res = emit.ensure_agents_unignored(repo, dry_run=False, backup_root=backup_root)
            self.assertTrue(norm_res.changed)
            self.assertFalse(norm_res.aborted)
            self.assertIn(".agents/*", (repo / ".gitignore").read_text(encoding="utf-8").splitlines())

            # External exclude must still abort moves into .agents/ with [MANUAL MIGRATION]
            exclude = repo / ".git" / "info" / "exclude"
            exclude.write_text(".agents/\n", encoding="utf-8")
            aborted = emit.ensure_agents_unignored(repo, dry_run=False, backup_root=backup_root)
            self.assertTrue(aborted.still_ignored)
            self.assertTrue(aborted.aborted)
            self.assertTrue(aborted.manual_migrations)

    def test_symlink_and_case_collision_guards_and_layout_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            (repo / "agents.md").write_text("lower\n", encoding="utf-8")
            (repo / "CLAUDE.md").symlink_to("agents.md")
            backup_root = repo / ".sdlc" / ".backup" / "20261207T000000Z"

            sym_res = emit.safe_write_bytes(
                repo, "CLAUDE.md", b"@AGENTS.md\n", force=False, backup_root=backup_root
            )
            self.assertFalse(sym_res.safe)
            self.assertEqual(sym_res.reason, "symlink")
            self.assertTrue((repo / "CLAUDE.md").is_symlink())

            case_res = emit.safe_write_bytes(
                repo, "AGENTS.md", b"# Upper\n", force=False, backup_root=backup_root
            )
            self.assertFalse(case_res.safe)
            self.assertEqual(case_res.reason, "case-collision")
            self.assertEqual((repo / "agents.md").read_text(encoding="utf-8"), "lower\n")

            forced_sym = emit.safe_write_bytes(
                repo, "CLAUDE.md", b"@AGENTS.md\n", force=True, backup_root=backup_root
            )
            self.assertTrue(forced_sym.safe)
            self.assertFalse((repo / "CLAUDE.md").is_symlink())
            self.assertEqual((repo / "CLAUDE.md").read_text(encoding="utf-8"), "@AGENTS.md\n")

            reps = emit.build_layout_replacements(
                layout="tidy",
                project_name="Demo",
                stack="polyglot",
                date_today="2026-12-07",
            )
            rendered = emit.render_embed_bytes(
                b"@SDLC_SCRIPTS_REL@/verify.sh @PROJECT_NAME@ @STACK@ @DATE_TODAY@\n",
                replacements=reps,
            )
            self.assertEqual(rendered, b".sdlc/scripts/verify.sh Demo polyglot 2026-12-07\n")

    def test_emit_sdlc_tree_component_filtering_and_polyglot(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pyz = root / "bundle.pyz"
            embeds = [
                {"id": "readme", "mode": "template", "target": "README.md"},
                {"id": "agents-md", "mode": "template", "target": "AGENTS.md"},
                {"id": "makefile-polyglot", "mode": "template", "target": "Makefile"},
                {"id": "makefile-python", "mode": "template", "target": "Makefile"},
                {"id": "verify-polyglot", "mode": "template", "target": '"${SDLC_SCRIPTS_REL}/verify.sh"'},
                {"id": "sdlc-ci-polyglot", "mode": "template", "target": ".github/workflows/sdlc-ci.yml"},
            ]
            with zipfile.ZipFile(pyz, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("payload/embeds.json", json.dumps(embeds))
                zf.writestr("payload/files/readme", "# @PROJECT_NAME@ (@STACK@)\n@COMPANION_PLUGINS@\n")
                zf.writestr("payload/files/agents-md", "# AGENTS\n")
                zf.writestr("payload/files/makefile-polyglot", "all: polyglot\n")
                zf.writestr("payload/files/makefile-python", "all: python\n")
                zf.writestr("payload/files/verify-polyglot", "#!/usr/bin/env bash\necho poly\n")
                zf.writestr("payload/files/sdlc-ci-polyglot", "name: poly\n")

            target_bs = root / "baseline-surfaces"
            emit.emit_sdlc_tree(
                target_bs,
                layout="tidy",
                stack="polyglot",
                detected_stacks=["python", "typescript"],
                project_name="PolyDemo",
                with_ci=False,
                components=["baseline", "surfaces"],
                payload_source=pyz,
                run_post_hooks=False,
            )
            self.assertTrue((target_bs / ".sdlc" / "guard.json").is_file())
            self.assertTrue((target_bs / "AGENTS.md").is_file())
            self.assertIn("Recommended for this stack", (target_bs / "README.md").read_text(encoding="utf-8"))
            self.assertFalse((target_bs / "Makefile").exists())
            self.assertFalse((target_bs / ".sdlc" / "scripts" / "verify.sh").exists())
            self.assertFalse((target_bs / ".github" / "workflows" / "sdlc-ci.yml").exists())

            target_all = root / "poly-all"
            emit.emit_sdlc_tree(
                target_all,
                layout="tidy",
                stack="polyglot",
                detected_stacks=["python", "typescript"],
                project_name="PolyDemo",
                with_ci=True,
                components=["baseline", "surfaces", "gates", "ci"],
                payload_source=pyz,
                run_post_hooks=False,
            )
            self.assertEqual((target_all / "Makefile").read_text(encoding="utf-8"), "all: polyglot\n")
            self.assertIn("echo poly", (target_all / ".sdlc" / "scripts" / "verify.sh").read_text(encoding="utf-8"))
            self.assertEqual(
                (target_all / ".github" / "workflows" / "sdlc-ci.yml").read_text(encoding="utf-8"),
                "name: poly\n",
            )


class TestManifestPluginsWizard(unittest.TestCase):
    def test_manifest_roundtrip_version_resolution_and_literal(self) -> None:
        manifest_src = Path(manifest.__file__).read_text(encoding="utf-8")
        self.assertIn('"bootstrap_version": version', manifest_src)
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            (repo / ".sdlc").mkdir()
            old_ver = os.environ.get("SDLC_BOOTSTRAP_VERSION")
            os.environ["SDLC_BOOTSTRAP_VERSION"] = "9.8.7"
            try:
                data = manifest.write_manifest(
                    repo,
                    layout="tidy",
                    project_name="Demo",
                    stack="polyglot",
                    detected_stacks=["python", "typescript"],
                    components=["baseline", "surfaces"],
                    with_live_gate=False,
                    with_eval_integrity=False,
                    with_ci=False,
                    tools=["antigravity", "claude"],
                )
            finally:
                if old_ver is None:
                    os.environ.pop("SDLC_BOOTSTRAP_VERSION", None)
                else:
                    os.environ["SDLC_BOOTSTRAP_VERSION"] = old_ver
            self.assertEqual(data["bootstrap_version"], "9.8.7")
            self.assertEqual(data["detected_stacks"], ["python", "typescript"])
            self.assertEqual(data["components"], ["baseline", "surfaces"])
            reloaded = manifest.read_manifest(repo)
            self.assertIsNotNone(reloaded)
            assert reloaded is not None
            self.assertEqual(reloaded["bootstrap_version"], "9.8.7")
            self.assertEqual(
                manifest.resolve_manifest_components({"with_ci": False}),
                ["baseline", "surfaces", "gates"],
            )

    def test_plugins_reject_unknown_and_run_only_cli_on_path(self) -> None:
        with self.assertRaises(ValueError):
            plugins.parse_plugins("egm,nope")
        self.assertEqual(plugins.parse_plugins("all"), list(plugins.ALL_PLUGINS))

        with tempfile.TemporaryDirectory() as tmpdir:
            bin_dir = Path(tmpdir) / "bin"
            bin_dir.mkdir()
            log = Path(tmpdir) / "calls.log"
            log.write_text("", encoding="utf-8")
            agy = bin_dir / "agy"
            agy.write_text(f'#!/bin/sh\necho "$*" >> "{log}"\n', encoding="utf-8")
            agy.chmod(0o755)
            buf = io.StringIO()
            rc = plugins.install_companion_plugins(
                ["egm"],
                path_env="",
                plugin_path=str(bin_dir),
                stdout=buf,
            )
            self.assertEqual(rc, 0)
            self.assertIn("plugin install https://github.com/google/elephant-goldfish-model", log.read_text(encoding="utf-8"))
            self.assertIn("skipped: claude not found", buf.getvalue())

    def test_wizard_prompt_input_polyglot_choice_fallback_and_abort(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ans_file = root / "answers.txt"
            ans_file.write_text("2\npolyglot\n\n", encoding="utf-8")
            target = root / "app"
            target.mkdir()
            state = wizard.WizardState(
                target_dir=str(target),
                target_full=target,
                project_name="app",
                stack="python",
            )
            old_input = os.environ.get("SDLC_PROMPT_INPUT")
            old_ver = os.environ.get("SDLC_BOOTSTRAP_VERSION")
            old_prog = os.environ.get("SDLC_BOOTSTRAP_PROG")
            os.environ["SDLC_PROMPT_INPUT"] = str(ans_file)
            os.environ["SDLC_BOOTSTRAP_VERSION"] = "1.9.0"
            os.environ["SDLC_BOOTSTRAP_PROG"] = "my-boot.sh"
            try:
                buf = io.StringIO()
                proceed = wizard.run_setup_wizard(state, ci_env="", stdout=buf)
                self.assertTrue(proceed)
                self.assertEqual(state.stack, "polyglot")
                cmd = wizard.print_equivalent_command(state, stdout=buf)
                self.assertIn("my-boot.sh", cmd)
                self.assertIn("--stack=polyglot", cmd)
                wizard.print_banner(stdout=buf)
                self.assertIn("v1.9.0", buf.getvalue())

                abort_file = root / "abort.txt"
                abort_file.write_text("n\n", encoding="utf-8")
                os.environ["SDLC_PROMPT_INPUT"] = str(abort_file)
                created_dir = root / "aborted-dir"
                created_dir.mkdir()
                abort_state = wizard.WizardState(
                    target_dir=str(created_dir),
                    target_full=created_dir,
                    target_created=True,
                    project_name="aborted-dir",
                    stack="generic",
                )
                buf2 = io.StringIO()
                self.assertFalse(wizard.run_setup_wizard(abort_state, ci_env="", stdout=buf2))
                self.assertIn("Aborted. No files were written.", buf2.getvalue())
                self.assertFalse(created_dir.exists())

                # Non-interactive fallback when CI=1 or /dev/tty unavailable
                os.environ.pop("SDLC_PROMPT_INPUT", None)
                buf3 = io.StringIO()
                self.assertTrue(wizard.run_setup_wizard(state, ci_env="1", stdout=buf3))
                self.assertIn("Non-interactive: using defaults", buf3.getvalue())

                buf4 = io.StringIO()
                with mock.patch("builtins.open", side_effect=OSError("no tty")):
                    self.assertTrue(wizard.run_setup_wizard(state, ci_env="", stdout=buf4))
                self.assertIn("Non-interactive: using defaults", buf4.getvalue())

                with self.assertRaises(ValueError):
                    wizard.parse_tools("codex,unknown-tool")
            finally:
                for k, v in (
                    ("SDLC_PROMPT_INPUT", old_input),
                    ("SDLC_BOOTSTRAP_VERSION", old_ver),
                    ("SDLC_BOOTSTRAP_PROG", old_prog),
                ):
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v


class TestBuildBootstrapZipapp(unittest.TestCase):
    def _make_fixture(self, repo: Path) -> None:
        (repo / "scripts" / "bootstrap" / "engine").mkdir(parents=True)
        (repo / "scripts" / "bootstrap" / "templates").mkdir(parents=True)
        (repo / "scripts" / "bootstrap" / "engine" / "__init__.py").write_text(
            '"""Engine."""\n', encoding="utf-8"
        )
        (repo / "scripts" / "bootstrap" / "engine" / "constants.py").write_text(
            'SDLC_VERSION = "1.1.0"\n', encoding="utf-8"
        )
        (repo / "scripts" / "bootstrap" / "template.sh").write_text(
            "#!/usr/bin/env bash\n"
            'SDLC_VERSION="1.1.0"\n'
            'TMP_DIR="$(mktemp -d)"\n'
            "# @@SDLC_PYZ_B64@@\n"
            'echo "$TMP_DIR"\n',
            encoding="utf-8",
        )
        (repo / "scripts" / "bootstrap" / "corpus.json").write_text(
            json.dumps({"hashes": {}, "templates": {}}, indent=1) + "\n",
            encoding="utf-8",
        )
        (repo / "CLAUDE.md").write_text("@AGENTS.md\nscripts/\n", encoding="utf-8")
        (repo / "DSH.md").write_text("# DSH\n", encoding="utf-8")
        embeds = {
            "schema_version": 1,
            "embeds": [
                {
                    "id": "claude-md",
                    "mode": "tokenized",
                    "source": "CLAUDE.md",
                    "target": "CLAUDE.md",
                    "tokens": [["scripts/", "@SDLC_SCRIPTS_REL@/"]],
                },
                {
                    "id": "dsh-md",
                    "mode": "verbatim",
                    "source": "DSH.md",
                    "target": "DSH.md",
                },
            ],
        }
        (repo / "scripts" / "bootstrap" / "embeds.json").write_text(
            json.dumps(embeds, indent=2) + "\n", encoding="utf-8"
        )

    def test_deterministic_build_semantic_check_and_dual_format_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            repo = root / "repo"
            self._make_fixture(repo)

            self.assertEqual(build_bootstrap.main(["--repo", str(repo), "build"]), 0)
            boot = repo / "bootstrap.sh"
            first_bytes = boot.read_bytes()
            self.assertEqual(build_bootstrap.main(["--repo", str(repo), "build"]), 0)
            self.assertEqual(boot.read_bytes(), first_bytes)

            boot_text = boot.read_text(encoding="utf-8")
            parts = build_bootstrap.split_pyz(boot_text)
            self.assertIsNotNone(parts)
            assert parts is not None
            pyz_bytes = build_bootstrap.decode_pyz(parts[1])
            self.assertIsNotNone(pyz_bytes)
            assert pyz_bytes is not None
            with zipfile.ZipFile(io.BytesIO(pyz_bytes), "r") as zf:
                names = zf.namelist()
                self.assertEqual(names, sorted(names))
                self.assertIn("__main__.py", names)
                self.assertIn("engine/constants.py", names)
                self.assertIn("payload/embeds.json", names)
                self.assertIn("payload/corpus.json", names)
                self.assertIn("payload/files/claude-md", names)
                self.assertEqual(zf.getinfo("__main__.py").date_time, (2026, 1, 1, 0, 0, 0))
                self.assertEqual(
                    zf.read("payload/files/claude-md").decode("utf-8"),
                    "@AGENTS.md\n@SDLC_SCRIPTS_REL@/\n",
                )

            # Re-pack same zip members with compression level 1 & different ZipInfo timestamp -> --check still 0
            alt_buf = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(pyz_bytes), "r") as src_zf, zipfile.ZipFile(
                alt_buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1
            ) as dst_zf:
                for info in src_zf.infolist():
                    alt_info = zipfile.ZipInfo(info.filename, date_time=(2027, 2, 2, 1, 2, 3))
                    dst_zf.writestr(alt_info, src_zf.read(info.filename))
            alt_b64 = base64.b64encode(alt_buf.getvalue()).decode("ascii")
            alt_block = (
                build_bootstrap.PYZ_HEADER_LINE
                + "".join(alt_b64[i : i + 100] + "\n" for i in range(0, len(alt_b64), 100))
                + "SDLC_PYZ_B64\n"
            )
            boot.write_text(parts[0] + alt_block + parts[2], encoding="utf-8")
            self.assertEqual(build_bootstrap.main(["--repo", str(repo), "--check"]), 0)
            self.assertEqual(build_bootstrap.main(["--repo", str(repo), "build"]), 0)
            self.assertIn(alt_block, boot.read_text(encoding="utf-8"))

            # Drift in engine module and embed source reports exact identifier without dumping base64
            (repo / "scripts" / "bootstrap" / "engine" / "constants.py").write_text(
                'SDLC_VERSION = "9.9.9"\n', encoding="utf-8"
            )
            (repo / "DSH.md").write_text("# DSH drifted\n", encoding="utf-8")
            out_buf = io.StringIO()
            old_stdout = sys.stdout
            sys.stdout = out_buf
            try:
                rc = build_bootstrap.main(["--repo", str(repo), "--check"])
            finally:
                sys.stdout = old_stdout
            self.assertEqual(rc, 1)
            msg = out_buf.getvalue()
            self.assertIn("engine/constants.py", msg)
            self.assertIn("dsh-md", msg)
            self.assertNotIn(alt_b64[:40], msg)

            # Dual-format refresh-corpus across legacy heredoc commit and zipapp commit
            git_repo = root / "hist"
            self._make_fixture(git_repo)
            _git(git_repo, "init", "-q", "-b", "main")
            legacy_boot = (
                "#!/usr/bin/env bash\n"
                "cat << 'SDLC_EMBED_EOF' > \"${SDLC_SCRIPTS_REL}/tool.py\"\n"
                "print('v1')\n"
                "SDLC_EMBED_EOF\n"
                '    echo "- **Legacy:** \\`old\\`" >> README.md\n'
            )
            (git_repo / "bootstrap.sh").write_text(legacy_boot, encoding="utf-8")
            _git(git_repo, "add", "--", ".")
            _git(git_repo, "commit", "-q", "-m", "v1 heredoc")

            corpus_v2 = {
                "hashes": {},
                "templates": {"README.md#append": ["- **Zipapp:** `new`"]},
            }
            (git_repo / "scripts" / "bootstrap" / "corpus.json").write_text(
                json.dumps(corpus_v2, indent=1) + "\n", encoding="utf-8"
            )
            self.assertEqual(build_bootstrap.main(["--repo", str(git_repo), "build"]), 0)
            _git(git_repo, "add", "--", ".")
            _git(git_repo, "commit", "-q", "-m", "v2 zipapp")

            self.assertEqual(build_bootstrap.main(["--repo", str(git_repo), "refresh-corpus"]), 0)
            refreshed = json.loads(
                (git_repo / "scripts" / "bootstrap" / "corpus.json").read_text(encoding="utf-8")
            )
            self.assertIn(
                hashlib.sha256(b"print('v1')\n").hexdigest(),
                refreshed["hashes"]["scripts/tool.py"],
            )
            self.assertIn(
                hashlib.sha256(b"# DSH\n").hexdigest(),
                refreshed["hashes"]["DSH.md"],
            )
            self.assertEqual(
                refreshed["templates"]["CLAUDE.md"],
                ["@AGENTS.md\n@SDLC_SCRIPTS_REL@/"],
            )
            self.assertEqual(
                refreshed["templates"]["README.md#append"],
                ["- **Legacy:** `old`", "- **Zipapp:** `new`"],
            )

            shallow = root / "shallow"
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", f"file://{git_repo}", str(shallow)],
                check=True,
                capture_output=True,
            )
            self.assertEqual(build_bootstrap.main(["--repo", str(shallow), "refresh-corpus"]), 2)

            # Path traversal and missing/duplicate marker exit 2 validation checks
            bad_target = root / "bad-target"
            self._make_fixture(bad_target)
            embeds_path = bad_target / "scripts" / "bootstrap" / "embeds.json"
            embeds_data = json.loads(embeds_path.read_text(encoding="utf-8"))
            embeds_data["embeds"][1]["target"] = "../outside.md"
            embeds_path.write_text(json.dumps(embeds_data), encoding="utf-8")
            self.assertEqual(build_bootstrap.main(["--repo", str(bad_target), "build"]), 2)

            no_marker = root / "no-marker"
            self._make_fixture(no_marker)
            tpl_p = no_marker / "scripts" / "bootstrap" / "template.sh"
            tpl_p.write_text("#!/usr/bin/env bash\necho ok\n", encoding="utf-8")
            self.assertEqual(build_bootstrap.main(["--repo", str(no_marker), "build"]), 2)


if __name__ == "__main__":
    unittest.main()
