"""Unit tests for the diff-scoped TODO / FIXME gate (scripts/check_todos.py)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECK_TODOS = REPO_ROOT / "scripts" / "check_todos.py"


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "SDLC Test")
    env.setdefault("GIT_AUTHOR_EMAIL", "sdlc-test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "SDLC Test")
    env.setdefault("GIT_COMMITTER_EMAIL", "sdlc-test@example.com")
    return env


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        env=_git_env(),
        check=True,
        capture_output=True,
        text=True,
    )


class TestCheckTodos(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="check_todos_")
        self.repo = Path(self._tmp.name)
        _git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "src").mkdir()
        (self.repo / "src" / "legacy.py").write_text(
            "# TODO: pre-existing legacy note\nx = 1\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", "src/legacy.py")
        _git(self.repo, "commit", "-q", "-m", "init")
        _git(self.repo, "checkout", "-q", "-b", "feat/work")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run(self, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CHECK_TODOS), "--repo", str(self.repo), *args],
            cwd=cwd or self.repo,
            env=_git_env(),
            capture_output=True,
            text=True,
        )

    def test_new_python_todo_and_fixme_in_code_prefixes_fail_exit_1(self) -> None:
        (self.repo / "app").mkdir()
        (self.repo / "sdlc-guard.json").write_text(
            json.dumps({"code_prefixes": ["src/", "app/"]}),
            encoding="utf-8",
        )
        (self.repo / "app" / "billing.py").write_text(
            "def total():\n    # TODO: finish validation\n    return 0\n",
            encoding="utf-8",
        )
        (self.repo / "src" / "legacy.py").write_text(
            "# TODO: pre-existing legacy note\nx = 1\n# FIXME: handle overflow\n",
            encoding="utf-8",
        )
        res = self._run()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("app/billing.py:2", res.stdout)
        self.assertIn("finish validation", res.stdout)
        self.assertIn("src/legacy.py:3", res.stdout)
        self.assertIn("handle overflow", res.stdout)
        self.assertNotIn("pre-existing legacy note", res.stdout)

    def test_literals_regexes_docs_tests_and_preexisting_lines_exit_0(self) -> None:
        (self.repo / "src" / "scanner.py").write_text(
            'PATTERN = r"(TODO|FIXME):"\n'
            'DOC = """\n# TODO: inside docstring\n"""\n'
            'FSTR = f"# FIXME: {PATTERN}"\n',
            encoding="utf-8",
        )
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "notes.md").write_text("TODO: expand examples\n", encoding="utf-8")
        (self.repo / "tests" / "unit").mkdir(parents=True)
        (self.repo / "tests" / "unit" / "test_todos.py").write_text(
            "# TODO: synthetic fixture\n", encoding="utf-8"
        )
        (self.repo / "src" / "test_helper.py").write_text("# TODO: test helper\n", encoding="utf-8")
        (self.repo / "src" / "helper_test.py").write_text("# TODO: helper test\n", encoding="utf-8")
        (self.repo / "src" / "__tests__").mkdir()
        (self.repo / "src" / "__tests__" / "widget.ts").write_text(
            "// TODO: jest fixture\n", encoding="utf-8"
        )
        (self.repo / "src" / "Card.test.ts").write_text("// TODO: ts test\n", encoding="utf-8")
        (self.repo / "src" / "Card.spec.tsx").write_text("// FIXME: ts spec\n", encoding="utf-8")

        # Edit unrelated line in src/legacy.py; pre-existing TODO on line 1 remains untouched
        (self.repo / "src" / "legacy.py").write_text(
            "# TODO: pre-existing legacy note\nx = 2\n",
            encoding="utf-8",
        )

        res = self._run()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_deleted_files_skipped_cleanly(self) -> None:
        (self.repo / "src" / "temp.py").write_text("# TODO: transient\n", encoding="utf-8")
        _git(self.repo, "add", "src/temp.py")
        _git(self.repo, "commit", "-q", "-m", "add temp")
        (self.repo / "src" / "temp.py").unlink()
        res = self._run()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_js_ts_backtick_templates_comments_shell_sql_rust_and_allow_todo(self) -> None:
        (self.repo / "src" / "ui.ts").write_text(
            'const a = `// TODO: inside single-line backtick`;\n'
            "const b = `\n// TODO: inside multiline backtick\n`;\n"
            'const c = "escaped \\" // FIXME: inside string";\n'
            "// TODO: real ts comment\n"
            "/*\n * FIXME: jsdoc comment\n */\n",
            encoding="utf-8",
        )
        res_ts = self._run()
        self.assertEqual(res_ts.returncode, 1, res_ts.stdout + res_ts.stderr)
        self.assertIn("src/ui.ts:6", res_ts.stdout)
        self.assertIn("src/ui.ts:8", res_ts.stdout)
        self.assertNotIn("inside single-line backtick", res_ts.stdout)
        self.assertNotIn("inside multiline backtick", res_ts.stdout)
        self.assertNotIn("inside string", res_ts.stdout)

        # Suppress TS line and test shell + SQL + Rust lifetimes
        (self.repo / "src" / "ui.ts").write_text(
            'const a = `// TODO: inside single-line backtick`;\n'
            "const b = `\n// TODO: inside multiline backtick\n`;\n"
            "// TODO: tracked upstream (sdlc:allow-todo)\n",
            encoding="utf-8",
        )
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts" / "run.sh").write_text(
            'echo "# TODO: quoted shell string"\n'
            "# TODO: shell violation\n",
            encoding="utf-8",
        )
        (self.repo / "src" / "query.sql").write_text(
            "SELECT '-- TODO: literal sql';\n"
            "SELECT 1 -- FIXME: sql violation\n",
            encoding="utf-8",
        )
        (self.repo / "src" / "lib.rs").write_text(
            "fn borrow<'a>(x: &'a str) -> &'a str { x } // TODO: rust violation\n",
            encoding="utf-8",
        )
        res_multi = self._run()
        self.assertEqual(res_multi.returncode, 1, res_multi.stdout + res_multi.stderr)
        self.assertIn("scripts/run.sh:2", res_multi.stdout)
        self.assertIn("src/query.sql:2", res_multi.stdout)
        self.assertIn("src/lib.rs:1", res_multi.stdout)
        self.assertNotIn("tracked upstream", res_multi.stdout)
        self.assertNotIn("quoted shell string", res_multi.stdout)
        self.assertNotIn("literal sql", res_multi.stdout)

        # Now add sdlc:allow-todo to all three -> exits 0
        (self.repo / "scripts" / "run.sh").write_text(
            'echo "# TODO: quoted shell string"\n# TODO: shell ok (sdlc:allow-todo)\n',
            encoding="utf-8",
        )
        (self.repo / "src" / "query.sql").write_text(
            "SELECT 1 -- FIXME: sql ok (sdlc:allow-todo)\n",
            encoding="utf-8",
        )
        (self.repo / "src" / "lib.rs").write_text(
            "fn borrow<'a>(x: &'a str) -> &'a str { x } // TODO: rust ok (sdlc:allow-todo)\n",
            encoding="utf-8",
        )
        res_ok = self._run()
        self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)

    def test_staged_and_json_modes(self) -> None:
        (self.repo / "src" / "staged.py").write_text("x = 1\n", encoding="utf-8")
        _git(self.repo, "add", "src/staged.py")
        (self.repo / "src" / "unstaged.py").write_text("# TODO: unstaged only\n", encoding="utf-8")
        res_clean = self._run("--staged", "--json")
        self.assertEqual(res_clean.returncode, 0, res_clean.stdout + res_clean.stderr)
        data_clean = json.loads(res_clean.stdout)
        self.assertTrue(data_clean["ok"])
        self.assertEqual(data_clean["violations"], [])

        (self.repo / "src" / "staged.py").write_text("x = 1\n# FIXME: staged bug\n", encoding="utf-8")
        _git(self.repo, "add", "src/staged.py")
        res_fail = self._run("--staged", "--json")
        self.assertEqual(res_fail.returncode, 1, res_fail.stdout + res_fail.stderr)
        data_fail = json.loads(res_fail.stdout)
        self.assertFalse(data_fail["ok"])
        self.assertEqual(len(data_fail["violations"]), 1)
        self.assertEqual(data_fail["violations"][0]["file"], "src/staged.py")
        self.assertEqual(data_fail["violations"][0]["line"], 2)
        self.assertEqual(data_fail["violations"][0]["keyword"], "FIXME")

    def test_shallow_single_commit_and_empty_repo_fallbacks(self) -> None:
        # Empty repo (no HEAD)
        with tempfile.TemporaryDirectory(prefix="todo_empty_") as empty_dir:
            empty = Path(empty_dir)
            _git(empty, "init", "-q")
            (empty / "src").mkdir()
            res_empty_clean = subprocess.run(
                [sys.executable, str(CHECK_TODOS), "--repo", str(empty)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_empty_clean.returncode, 0, res_empty_clean.stdout + res_empty_clean.stderr)
            (empty / "src" / "new.py").write_text("# TODO: in empty repo\n", encoding="utf-8")
            res_empty_fail = subprocess.run(
                [sys.executable, str(CHECK_TODOS), "--repo", str(empty)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_empty_fail.returncode, 1, res_empty_fail.stdout + res_empty_fail.stderr)

        # Shallow single-commit branch (no main/master/origin/*/HEAD~1)
        with tempfile.TemporaryDirectory(prefix="todo_shallow_") as shallow_dir:
            shallow = Path(shallow_dir)
            _git(shallow, "init", "-q", "-b", "trunk")
            (shallow / "src").mkdir()
            (shallow / "src" / "app.py").write_text("# TODO: committed in shallow root\n", encoding="utf-8")
            _git(shallow, "add", "src/app.py")
            _git(shallow, "commit", "-q", "-m", "shallow root")
            res_shallow_clean = subprocess.run(
                [sys.executable, str(CHECK_TODOS), "--repo", str(shallow)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                res_shallow_clean.returncode, 0, res_shallow_clean.stdout + res_shallow_clean.stderr
            )
            self.assertIn("Base ref unavailable", res_shallow_clean.stderr)

            (shallow / "src" / "dirty.py").write_text("# TODO: dirty addition\n", encoding="utf-8")
            res_shallow_dirty = subprocess.run(
                [sys.executable, str(CHECK_TODOS), "--repo", str(shallow)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_shallow_dirty.returncode, 1, res_shallow_dirty.stdout + res_shallow_dirty.stderr)

    def test_explicit_unresolved_base_and_missing_repo_exit_2(self) -> None:
        res_bad_base = self._run("--base", "refs/heads/does-not-exist")
        self.assertEqual(res_bad_base.returncode, 2, res_bad_base.stdout + res_bad_base.stderr)
        self.assertIn("check-todos:", res_bad_base.stderr)

        res_bad_repo = subprocess.run(
            [sys.executable, str(CHECK_TODOS), "--repo", str(self.repo / "nonexistent")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_bad_repo.returncode, 2, res_bad_repo.stdout + res_bad_repo.stderr)
        self.assertIn("check-todos:", res_bad_repo.stderr)


if __name__ == "__main__":
    unittest.main()
