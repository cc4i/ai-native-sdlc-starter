"""
Unit tests for AST-resolved affected test discovery (scripts/check_affected_tests.py).
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AFFECTED = Path(__file__).resolve().parent.parent.parent / "scripts" / "check_affected_tests.py"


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


if __name__ == "__main__":
    unittest.main()
