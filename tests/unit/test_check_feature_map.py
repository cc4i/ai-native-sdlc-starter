"""
Bidirectional unit tests for config-driven feature map gate (scripts/check_feature_map.py).
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK_SCRIPT = Path(__file__).resolve().parent.parent.parent / "scripts" / "check_feature_map.py"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)


class TestCheckFeatureMap(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="feature_map_test_")
        self.repo = Path(self._tmp.name)
        _git(self.repo, "init", "-b", "main")
        _git(self.repo, "config", "user.email", "test@example.com")
        _git(self.repo, "config", "user.name", "Test")
        (self.repo / "src" / "routes").mkdir(parents=True)
        (self.repo / "docs").mkdir(parents=True)
        (self.repo / "src" / "cli.py").write_text("def main(): pass\n", encoding="utf-8")
        (self.repo / "src" / "routes" / "health.py").write_text("ok = True\n", encoding="utf-8")
        (self.repo / "sdlc-surface.json").write_text(
            json.dumps(
                {
                    "map_path": "docs/FEATURE-MAP.md",
                    "registry_triggers": [{"path": "src/cli.py", "section": "1. CLI"}],
                    "surface_dir_triggers": [{"path": "src/routes/", "section": "2. Routes"}],
                }
            ),
            encoding="utf-8",
        )
        _git(self.repo, "add", "src/cli.py", "src/routes/health.py", "sdlc-surface.json")
        _git(self.repo, "commit", "-m", "init")
        sha = _git(self.repo, "rev-parse", "--short", "HEAD").stdout.strip()
        (self.repo / "docs" / "FEATURE-MAP.md").write_text(
            f"# Feature Map\n\n**Verified against `{sha}` (2026-11-30).**\n", encoding="utf-8"
        )
        _git(self.repo, "add", "docs/FEATURE-MAP.md")
        _git(self.repo, "commit", "-m", "add feature map")
        _git(self.repo, "checkout", "-b", "feat/demo")

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, *extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CHECK_SCRIPT), "--repo", str(self.repo), *extra],
            capture_output=True,
            text=True,
        )

    def test_clean_branch_passes(self):
        res = self._run()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_registry_change_without_map_update_exits_1_and_names_section(self):
        (self.repo / "src" / "cli.py").write_text("def main(): return 0\n", encoding="utf-8")
        res = self._run()
        self.assertEqual(res.returncode, 1)
        self.assertIn("1. CLI", res.stdout)

    def test_surface_dir_add_fires_even_after_uncommitted_edit_while_test_excluded(self):
        # Test file inside surface directory does NOT fire
        (self.repo / "src" / "routes" / "test_health.py").write_text("pass\n", encoding="utf-8")
        self.assertEqual(self._run().returncode, 0)

        # New route file committed then modified uncommitted still preserves A -> fires exit 1
        new_route = self.repo / "src" / "routes" / "billing.py"
        new_route.write_text("route = '/billing'\n", encoding="utf-8")
        _git(self.repo, "add", "src/routes/billing.py")
        _git(self.repo, "commit", "-m", "add billing route")
        new_route.write_text("route = '/billing/v2'\n", encoding="utf-8")
        res = self._run()
        self.assertEqual(res.returncode, 1)
        self.assertIn("2. Routes", res.stdout)

        # Updating FEATURE-MAP.md clears exit 1
        fmap = self.repo / "docs" / "FEATURE-MAP.md"
        fmap.write_text(fmap.read_text(encoding="utf-8") + "\n- billing\n", encoding="utf-8")
        self.assertEqual(self._run().returncode, 0)

    def test_git_trailer_waiver_requires_reason_and_ignores_body_examples(self):
        (self.repo / "src" / "cli.py").write_text("def main(): return 1\n", encoding="utf-8")
        _git(self.repo, "add", "src/cli.py")
        # Body text mentioning example waiver is NOT a trailer -> still fails
        _git(
            self.repo,
            "commit",
            "-m",
            "refactor cli\n\nExample in docs:\n    Feature-map: none - example\n\nSigned-off-by: Dev",
        )
        self.assertEqual(self._run().returncode, 1)

        # Bare waiver without reason -> still fails
        (self.repo / "src" / "cli.py").write_text("def main(): return 2\n", encoding="utf-8")
        _git(self.repo, "add", "src/cli.py")
        _git(self.repo, "commit", "-m", "refactor cli\n\nFeature-map: none")
        res_bare = self._run()
        self.assertEqual(res_bare.returncode, 1)
        self.assertIn("no reason", res_bare.stdout.lower())

        # Valid trailer with reason passes
        (self.repo / "src" / "cli.py").write_text("def main(): return 3\n", encoding="utf-8")
        _git(self.repo, "add", "src/cli.py")
        _git(
            self.repo,
            "commit",
            "-m",
            "refactor cli\n\nFeature-map: none - internal argument parsing cleanup only",
        )
        res_ok = self._run()
        self.assertEqual(res_ok.returncode, 0, res_ok.stdout)
        self.assertIn("waived", res_ok.stdout)

    def test_bad_stamp_or_missing_map_exits_3_not_1(self):
        (self.repo / "docs" / "FEATURE-MAP.md").write_text(
            "# Feature Map\n\n**Verified against `deadbeef` (2026-11-30).**\n", encoding="utf-8"
        )
        res = self._run()
        self.assertEqual(res.returncode, 3, res.stdout)


if __name__ == "__main__":
    unittest.main()
