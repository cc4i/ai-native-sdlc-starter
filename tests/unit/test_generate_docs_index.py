"""
Unit tests for conflict-free artifact index generator (scripts/generate_docs_index.py).
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GEN_SCRIPT = Path(__file__).resolve().parent.parent.parent / "scripts" / "generate_docs_index.py"


class TestGenerateDocsIndex(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="docs_index_test_")
        self.repo = Path(self._tmp.name)
        for sub in ("intent", "specs", "plans", "reports"):
            (self.repo / "docs" / sub).mkdir(parents=True, exist_ok=True)
        (self.repo / "docs" / "intent" / "2026-11-30-beta-intent.md").write_text(
            "---\nslug: beta\nkind: intent\nstatus: accepted\n---\n", encoding="utf-8"
        )
        (self.repo / "docs" / "specs" / "2026-11-30-beta-design.md").write_text(
            "---\nslug: beta\nkind: spec\nstatus: approved\n---\n", encoding="utf-8"
        )
        spec_rel = "docs/specs/" + "2026-11-30-beta-design.md"
        (self.repo / "docs" / "plans" / "2026-11-30-beta-phase-1.md").write_text(
            f"---\nslug: beta\nkind: plan\nstatus: shipped\n"
            f"parent: {spec_rel}\nshipped: abcdef1\n---\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_generate_and_check_roundtrip_without_global_totals_line(self):
        # Before generating, --check fails
        stale = subprocess.run(
            [sys.executable, str(GEN_SCRIPT), "--repo", str(self.repo), "--check"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(stale.returncode, 1)

        # Generate writes docs/INDEX.md
        gen = subprocess.run(
            [sys.executable, str(GEN_SCRIPT), "--repo", str(self.repo)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(gen.returncode, 0, gen.stdout + gen.stderr)
        index_text = (self.repo / "docs" / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("## beta", index_text)
        self.assertIn("abcdef1", index_text)
        # Deliberately omit global counts inside markdown to avoid PR merge conflicts
        self.assertNotIn("Total initiatives", index_text)
        self.assertNotIn("Total plans", index_text)

        # Now --check passes
        ok = subprocess.run(
            [sys.executable, str(GEN_SCRIPT), "--repo", str(self.repo), "--check"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

        # Manual drift causes --check to fail
        (self.repo / "docs" / "INDEX.md").write_text(index_text + "\nstale\n", encoding="utf-8")
        drift = subprocess.run(
            [sys.executable, str(GEN_SCRIPT), "--repo", str(self.repo), "--check"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(drift.returncode, 1)


if __name__ == "__main__":
    unittest.main()
