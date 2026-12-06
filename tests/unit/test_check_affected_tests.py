"""
Unit tests for AST-resolved affected test discovery (scripts/check_affected_tests.py).
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AFFECTED = Path(__file__).resolve().parent.parent.parent / "scripts" / "check_affected_tests.py"


def _load_affected_module():
    spec = importlib.util.spec_from_file_location("check_affected_tests", AFFECTED)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


class TestCheckAffectedTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="affected_tests_")
        self.repo = Path(self._tmp.name)
        _git(self.repo, "init", "-b", "main")
        _git(self.repo, "config", "user.email", "test@example.com")
        _git(self.repo, "config", "user.name", "Test")
        (self.repo / "src").mkdir()
        (self.repo / "tests").mkdir()
        (self.repo / "src" / "math_ops.py").write_text(
            "def compute_discount(price: float) -> float:\n    return price * 0.9\n",
            encoding="utf-8",
        )
        (self.repo / "tests" / "test_math_ops.py").write_text(
            "from src.math_ops import compute_discount\n"
            "def test_discount():\n    assert compute_discount(10) == 9\n",
            encoding="utf-8",
        )
        (self.repo / "tests" / "test_unrelated.py").write_text(
            "def test_ok():\n    assert 1 + 1 == 2\n", encoding="utf-8"
        )
        # Minimal TypeScript workspace to verify reverse-import BFS
        (self.repo / "web" / "src" / "lib").mkdir(parents=True)
        (self.repo / "web" / "package.json").write_text(
            '{"name": "web", "scripts": {"test:run": "vitest run"}}\n', encoding="utf-8"
        )
        (self.repo / "web" / "src" / "lib" / "format.ts").write_text(
            "export function formatPrice(n: number) { return String(n); }\n", encoding="utf-8"
        )
        (self.repo / "web" / "src" / "Card.tsx").write_text(
            "import { formatPrice } from './lib/format';\nexport const Card = () => formatPrice(1);\n",
            encoding="utf-8",
        )
        (self.repo / "web" / "src" / "Card.test.tsx").write_text(
            "import { Card } from './Card';\nexport const run = () => Card();\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", "src", "tests", "web")
        _git(self.repo, "commit", "-m", "init")
        _git(self.repo, "checkout", "-b", "feat/modify-math")

    def tearDown(self):
        self._tmp.cleanup()

    def test_python_ast_and_ts_reverse_import_discovery_dry_run(self):
        (self.repo / "src" / "math_ops.py").write_text(
            "def compute_discount(price: float) -> float:\n    return price * 0.85\n",
            encoding="utf-8",
        )
        (self.repo / "web" / "src" / "lib" / "format.ts").write_text(
            "export function formatPrice(n: number) { return '$' + String(n); }\n",
            encoding="utf-8",
        )
        res = subprocess.run(
            [
                sys.executable,
                str(AFFECTED),
                "--repo",
                str(self.repo),
                "--working-tree",
                "--dry-run",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("compute_discount", res.stdout)
        self.assertIn("tests/test_math_ops.py", res.stdout)
        self.assertNotIn("tests/test_unrelated.py", res.stdout)
        self.assertIn("src/Card.test.tsx", res.stdout)

    def test_code_prefixes_beyond_src_and_src_dir_compatibility(self):
        mod = _load_affected_module()
        (self.repo / "sdlc-guard.json").write_text(
            json.dumps({"code_prefixes": ["app/", "scripts/"]}),
            encoding="utf-8",
        )
        (self.repo / "app").mkdir()
        (self.repo / "scripts").mkdir()
        (self.repo / "app" / "billing.py").write_text(
            "def calculate_total(x: int) -> int:\n    return x\n", encoding="utf-8"
        )
        (self.repo / "scripts" / "sync.py").write_text(
            "def sync_items() -> int:\n    return 1\n", encoding="utf-8"
        )
        (self.repo / "tests" / "unit").mkdir(parents=True, exist_ok=True)
        (self.repo / "tests" / "unit" / "test_billing.py").write_text(
            "from app.billing import calculate_total\n", encoding="utf-8"
        )
        (self.repo / "tests" / "unit" / "test_sync.py").write_text(
            "from scripts.sync import sync_items\n", encoding="utf-8"
        )
        _git(self.repo, "add", "sdlc-guard.json", "app", "scripts", "tests")
        _git(self.repo, "commit", "-q", "-m", "add app and scripts")

        self.assertEqual(mod.load_code_prefixes(self.repo), ["app", "scripts"])
        (self.repo / "app" / "billing.py").write_text(
            "def calculate_total(x: int) -> int:\n    return x + 1\n", encoding="utf-8"
        )
        (self.repo / "scripts" / "sync.py").write_text(
            "def sync_items() -> int:\n    return 2\n", encoding="utf-8"
        )
        res = subprocess.run(
            [
                sys.executable,
                str(AFFECTED),
                "--repo",
                str(self.repo),
                "--working-tree",
                "--dry-run",
                "--json",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertIn("tests/unit/test_billing.py", data["python"])
        self.assertIn("tests/unit/test_sync.py", data["python"])

        # Backwards-compatible src_dir= default parameter works for explicit callers
        symbols, matched, broad = mod.discover_python_tests(
            self.repo,
            ["app/billing.py"],
            {"app/billing.py": {1, 2}},
            src_dir="app",
        )
        self.assertFalse(broad)
        self.assertIn("calculate_total", symbols)
        self.assertIn("tests/unit/test_billing.py", matched)

    def test_ts_monorepo_nested_workspace_and_lib_prefix(self):
        (self.repo / "packages" / "ui" / "lib").mkdir(parents=True)
        (self.repo / "packages" / "ui" / "__tests__").mkdir(parents=True)
        (self.repo / "packages" / "ui" / "package.json").write_text(
            '{"name": "@acme/ui"}\n', encoding="utf-8"
        )
        (self.repo / "packages" / "ui" / "lib" / "theme.ts").write_text(
            "export const palette = { bg: '#fff' };\n", encoding="utf-8"
        )
        (self.repo / "packages" / "ui" / "__tests__" / "theme.test.ts").write_text(
            "import { palette } from '../lib/theme';\nexport const ok = () => palette;\n",
            encoding="utf-8",
        )
        (self.repo / "apps" / "portal" / "app").mkdir(parents=True)
        (self.repo / "apps" / "portal" / "package.json").write_text(
            '{"name": "portal"}\n', encoding="utf-8"
        )
        (self.repo / "apps" / "portal" / "app" / "page.tsx").write_text(
            "export const Page = () => 'hi';\n", encoding="utf-8"
        )
        (self.repo / "apps" / "portal" / "app" / "page.spec.tsx").write_text(
            "import { Page } from './page';\nexport const testPage = () => Page();\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", "packages", "apps")
        _git(self.repo, "commit", "-q", "-m", "add monorepo workspaces")

        (self.repo / "packages" / "ui" / "lib" / "theme.ts").write_text(
            "export const palette = { bg: '#000' };\n", encoding="utf-8"
        )
        (self.repo / "apps" / "portal" / "app" / "page.tsx").write_text(
            "export const Page = () => 'bye';\n", encoding="utf-8"
        )
        res = subprocess.run(
            [
                sys.executable,
                str(AFFECTED),
                "--repo",
                str(self.repo),
                "--working-tree",
                "--dry-run",
                "--json",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertIn("packages/ui/__tests__/theme.test.ts", data["typescript"])
        self.assertIn("apps/portal/app/page.spec.tsx", data["typescript"])

    def test_go_and_rust_target_discovery(self):
        mod = _load_affected_module()
        (self.repo / "internal" / "auth").mkdir(parents=True)
        (self.repo / "internal" / "auth" / "token.go").write_text("package auth\n", encoding="utf-8")
        (self.repo / "internal" / "auth" / "token_test.go").write_text(
            "package auth\n", encoding="utf-8"
        )
        (self.repo / "cmd" / "app").mkdir(parents=True)
        (self.repo / "cmd" / "app" / "main.go").write_text("package main\n", encoding="utf-8")
        (self.repo / "root_helper.go").write_text("package main\n", encoding="utf-8")
        (self.repo / "root_helper_test.go").write_text("package main\n", encoding="utf-8")
        (self.repo / "go.mod").write_text("module example.com/demo\n", encoding="utf-8")

        self.assertEqual(
            mod.discover_go_targets(
                self.repo, ["internal/auth/token.go", "cmd/app/main.go", "root_helper.go"]
            ),
            ["./", "./internal/auth"],
        )
        self.assertEqual(
            mod.discover_go_targets(self.repo, ["go.mod", "internal/auth/token.go"]),
            ["./..."],
        )

        # Rust: [package] name = "core" must ignore [dependencies] and [workspace.metadata] names
        (self.repo / "Cargo.toml").write_text(
            '[workspace]\nmembers = ["crates/core"]\n\n'
            '[workspace.metadata]\nname = "decoy-root-ws"\n',
            encoding="utf-8",
        )
        (self.repo / "crates" / "core" / "src").mkdir(parents=True)
        (self.repo / "crates" / "core" / "Cargo.toml").write_text(
            '[dependencies]\nname = "decoy_dep"\n\n'
            '[package]\nversion = "0.1.0"\nname = "core"\n\n'
            '[workspace.metadata]\nname = "decoy_ws_meta"\n',
            encoding="utf-8",
        )
        (self.repo / "crates" / "core" / "src" / "lib.rs").write_text(
            "pub fn ok() -> bool { true }\n", encoding="utf-8"
        )

        self.assertEqual(
            mod.discover_rust_targets(self.repo, ["crates/core/src/lib.rs"]),
            ["core"],
        )
        self.assertEqual(
            mod.discover_rust_targets(self.repo, ["Cargo.lock"]),
            ["--workspace"],
        )
        self.assertEqual(
            mod.discover_rust_targets(self.repo, ["Cargo.toml"]),
            ["--workspace"],
        )

    def test_staged_and_json_schema_and_unittest_fallback(self):
        # Update test_math_ops.py to stdlib unittest so fallback runner executes it cleanly
        (self.repo / "tests" / "test_math_ops.py").write_text(
            "import unittest\n"
            "from src.math_ops import compute_discount\n"
            "class MathTest(unittest.TestCase):\n"
            "    def test_discount(self):\n"
            "        self.assertAlmostEqual(compute_discount(10), 8.5)\n",
            encoding="utf-8",
        )
        (self.repo / "src" / "extra.py").write_text("def extra_fn():\n    return 1\n", encoding="utf-8")
        (self.repo / "tests" / "test_extra.py").write_text(
            "from src.extra import extra_fn\n", encoding="utf-8"
        )
        _git(self.repo, "add", "tests/test_math_ops.py")
        _git(self.repo, "commit", "-q", "-m", "unittest math test")

        # Modify math_ops (staged) and extra.py (unstaged)
        (self.repo / "src" / "math_ops.py").write_text(
            "def compute_discount(price: float) -> float:\n    return price * 0.85\n",
            encoding="utf-8",
        )
        _git(self.repo, "add", "src/math_ops.py")
        (self.repo / "src" / "extra.py").write_text("def extra_fn():\n    return 2\n", encoding="utf-8")

        res_staged = subprocess.run(
            [
                sys.executable,
                str(AFFECTED),
                "--repo",
                str(self.repo),
                "--staged",
                "--dry-run",
                "--json",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_staged.returncode, 0, res_staged.stdout + res_staged.stderr)
        data = json.loads(res_staged.stdout)
        self.assertEqual(set(data), {"python", "typescript", "go", "rust", "broad"})
        self.assertEqual(data["python"], ["tests/test_math_ops.py"])
        self.assertFalse(data["broad"])

        # Remove uv and pytest from PATH, and verify --run falls back to python3 -m unittest
        (self.repo / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
        with tempfile.TemporaryDirectory(prefix="no_uv_bin_") as bin_dir:
            git_bin = shutil.which("git")
            assert git_bin
            (Path(bin_dir) / "git").symlink_to(git_bin)
            # Fake uv whose `--no-sync pytest --version` fails offline; must NOT run online `uv run pytest`
            uv_log = Path(bin_dir) / "uv.log"
            fake_uv = Path(bin_dir) / "uv"
            fake_uv.write_text(
                f"#!/bin/sh\necho \"$*\" >> '{uv_log}'\nexit 1\n", encoding="utf-8"
            )
            fake_uv.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = bin_dir
            res_run = subprocess.run(
                [
                    sys.executable,
                    str(AFFECTED),
                    "--repo",
                    str(self.repo),
                    "--staged",
                    "--run",
                ],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_run.returncode, 0, res_run.stdout + res_run.stderr)
            self.assertIn("[fallback] pytest unavailable; using python3 -m unittest", res_run.stderr)
            uv_calls = uv_log.read_text(encoding="utf-8").splitlines()
            self.assertEqual(uv_calls, ["run --no-sync pytest --version"])

            # Verify fallback actually fails exit 1 when the underlying unittest fails
            (self.repo / "src" / "math_ops.py").write_text(
                "def compute_discount(price: float) -> float:\n    return price * 0.50 + 1.0\n",
                encoding="utf-8",
            )
            _git(self.repo, "add", "src/math_ops.py")
            res_fail = subprocess.run(
                [
                    sys.executable,
                    str(AFFECTED),
                    "--repo",
                    str(self.repo),
                    "--staged",
                    "--run",
                ],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_fail.returncode, 1, res_fail.stdout + res_fail.stderr)


if __name__ == "__main__":
    unittest.main()
