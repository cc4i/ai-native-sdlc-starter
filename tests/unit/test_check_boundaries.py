"""
Bidirectional unit tests for AST architectural boundary ratchet (scripts/check_boundaries.py).
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BOUNDARIES = Path(__file__).resolve().parent.parent.parent / "scripts" / "check_boundaries.py"


class TestCheckBoundaries(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="boundaries_test_")
        self.repo = Path(self._tmp.name)
        (self.repo / "src" / "tools").mkdir(parents=True)
        (self.repo / "src" / "cli.py").write_text("VALUE = 1\n", encoding="utf-8")
        (self.repo / "src" / "tools" / "clean.py").write_text("import json\n", encoding="utf-8")
        (self.repo / "boundaries.json").write_text(
            json.dumps(
                {
                    "rules": [
                        {
                            "name": "tools-no-cli",
                            "source_roots": ["src/tools"],
                            "forbidden_prefixes": ["src.cli"],
                        }
                    ],
                    "allowlist": {},
                }
            ),
            encoding="utf-8",
        )

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(BOUNDARIES), "--repo", str(self.repo), "--check"],
            capture_output=True,
            text=True,
        )

    def test_clean_imports_pass(self):
        res = self._run()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_forbidden_absolute_and_relative_imports_fail(self):
        (self.repo / "src" / "tools" / "bad_abs.py").write_text(
            "from src.cli import VALUE\n", encoding="utf-8"
        )
        res_abs = self._run()
        self.assertEqual(res_abs.returncode, 1)
        self.assertIn("bad_abs.py", res_abs.stdout)

        (self.repo / "src" / "tools" / "bad_abs.py").unlink()
        (self.repo / "src" / "tools" / "bad_rel.py").write_text(
            "from .. import cli\n", encoding="utf-8"
        )
        res_rel = self._run()
        self.assertEqual(res_rel.returncode, 1)
        self.assertIn("bad_rel.py", res_rel.stdout)

    def test_monotonic_allowlist_tolerates_recorded_debt_but_rejects_growth(self):
        (self.repo / "src" / "tools" / "legacy.py").write_text(
            "import src.cli\n", encoding="utf-8"
        )
        (self.repo / "boundaries.json").write_text(
            json.dumps(
                {
                    "rules": [
                        {
                            "name": "tools-no-cli",
                            "source_roots": ["src/tools"],
                            "forbidden_prefixes": ["src.cli"],
                        }
                    ],
                    "allowlist": {"src/tools/legacy.py": {"src.cli": 1}},
                }
            ),
            encoding="utf-8",
        )
        self.assertEqual(self._run().returncode, 0)

        # Adding a second import exceeds allowlist count -> fails
        (self.repo / "src" / "tools" / "legacy.py").write_text(
            "import src.cli\nfrom src.cli import VALUE\n", encoding="utf-8"
        )
        self.assertEqual(self._run().returncode, 1)


if __name__ == "__main__":
    unittest.main()
