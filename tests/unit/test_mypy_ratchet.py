"""
Bidirectional unit tests for monotonic mypy ratchet (scripts/mypy_ratchet.py).
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RATCHET = Path(__file__).resolve().parent.parent.parent / "scripts" / "mypy_ratchet.py"


class TestMypyRatchet(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="mypy_ratchet_test_")
        self.baseline = Path(self._tmp.name) / "mypy-baseline.json"

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, stdin_text: str, *extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(RATCHET), "--baseline", str(self.baseline), *extra],
            input=stdin_text,
            capture_output=True,
            text=True,
        )

    def test_update_check_phrasing_invariance_and_new_error_rejection(self):
        initial = (
            "tests/test_a.py:10: error: Incompatible types (cold wording)  [arg-type]\n"
            "tests/test_a.py:25:12: error: Another arg type  [arg-type]\n"
            "Found 2 errors in 1 file\n"
        )
        upd = self._run(initial, "--update")
        self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
        saved = json.loads(self.baseline.read_text(encoding="utf-8"))
        self.assertEqual(saved, {"tests/test_a.py\targ-type": 2})

        # Same file + error code on different lines & phrasing still passes (cache-churn safe)
        rephrased = (
            "tests/test_a.py:99: error: Warm cache wording  [arg-type]\n"
            "tests/test_a.py:104: error: Warm cache wording 2  [arg-type]\n"
        )
        self.assertEqual(self._run(rephrased).returncode, 0)

        # Adding a 3rd error in same file or 1 error in clean src/ fails exit 1
        regressed = rephrased + "src/cli.py:5: error: Missing return  [return]\n"
        fail = self._run(regressed)
        self.assertEqual(fail.returncode, 1)
        self.assertIn("src/cli.py", fail.stdout)
        self.assertIn("[return]", fail.stdout)

        # Fixing 1 error passes and nudges to tighten baseline
        shrunk = "tests/test_a.py:99: error: Warm cache wording  [arg-type]\n"
        ok_shrunk = self._run(shrunk)
        self.assertEqual(ok_shrunk.returncode, 0)
        self.assertIn("--update", ok_shrunk.stdout)

    def test_empty_stdin_baseline_and_check(self):
        upd = self._run("", "--update")
        self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
        self.assertEqual(json.loads(self.baseline.read_text(encoding="utf-8")), {})
        ok = self._run("")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        fail = self._run("src/cli.py:3: error: Incompatible return  [return-value]\n")
        self.assertEqual(fail.returncode, 1)

    def test_windows_backslash_path_normalization(self):
        win_err = "scripts\\mypy_ratchet.py:10: error: Missing return  [return]\n"
        upd = self._run(win_err, "--update")
        self.assertEqual(upd.returncode, 0, upd.stdout + upd.stderr)
        saved = json.loads(self.baseline.read_text(encoding="utf-8"))
        self.assertEqual(saved, {"scripts/mypy_ratchet.py\treturn": 1})

        posix_err = "scripts/mypy_ratchet.py:42: error: Missing return  [return]\n"
        self.assertEqual(self._run(posix_err).returncode, 0)
        self.assertEqual(self._run(win_err).returncode, 0)


if __name__ == "__main__":
    unittest.main()
