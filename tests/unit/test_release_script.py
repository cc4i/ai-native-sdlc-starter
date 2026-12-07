import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path

from scripts import build_bootstrap

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BUILD_BOOTSTRAP = REPO_ROOT / "scripts" / "build_bootstrap.py"


def _git_env(tmp_dir: Path | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "SDLC Test")
    env.setdefault("GIT_AUTHOR_EMAIL", "sdlc-test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "SDLC Test")
    env.setdefault("GIT_COMMITTER_EMAIL", "sdlc-test@example.com")
    env.setdefault("UV_CACHE_DIR", str(REPO_ROOT / ".uv_cache"))
    if tmp_dir is not None:
        env["TMPDIR"] = str(tmp_dir)
    return env


def _sha256_check_cmd(sums_file: Path) -> list[str]:
    if shutil.which("sha256sum"):
        return ["sha256sum", "-c", str(sums_file)]
    return ["shasum", "-a", "256", "-c", str(sums_file)]


def _create_isolated_release_repo(
    repo: Path,
    *,
    version: str = "1.1.0",
    verify_script: str = "#!/usr/bin/env bash\nexit 0\n",
) -> None:
    """Create a minimal committed git repo with synced SSOT targets and valid bootstrap.sh."""
    repo.mkdir(parents=True, exist_ok=True)
    shutil.copytree(REPO_ROOT / "scripts" / "bootstrap", repo / "scripts" / "bootstrap")
    embeds = json.loads(
        (REPO_ROOT / "scripts" / "bootstrap" / "embeds.json").read_text(encoding="utf-8")
    )
    for entry in embeds["embeds"]:
        dst = repo / entry["source"]
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO_ROOT / entry["source"], dst)

    shutil.copy2(BUILD_BOOTSTRAP, repo / "scripts" / "build_bootstrap.py")
    shutil.copy2(REPO_ROOT / "scripts" / "release.sh", repo / "scripts" / "release.sh")
    (repo / "scripts" / "release.sh").chmod(0o755)
    shutil.copy2(REPO_ROOT / "bootstrap.sh", repo / "bootstrap.sh")
    shutil.copy2(REPO_ROOT / "scripts" / "bootstrap.sh", repo / "scripts" / "bootstrap.sh")

    verify_path = repo / "scripts" / "verify.sh"
    verify_path.write_text(verify_script, encoding="utf-8")
    verify_path.chmod(0o755)

    (repo / "README.md").write_text("# Test Package\n", encoding="utf-8")
    (repo / ".gitignore").write_text("dist/\n.uv_cache/\n", encoding="utf-8")
    pyproject_text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    pyproject_text = re.sub(
        r'(?m)^version\s*=\s*"[^"]*"',
        f'version = "{version}"',
        pyproject_text,
        count=1,
    )
    (repo / "pyproject.toml").write_text(pyproject_text, encoding="utf-8")
    pkg_dir = repo / "src" / "ai_sdlc"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "__init__.py").write_text(
        f'"""Package."""\n\n__version__ = "{version}"\n',
        encoding="utf-8",
    )
    (pkg_dir / "cli.py").write_text("def main() -> None:\n    pass\n", encoding="utf-8")

    template_path = repo / "scripts" / "bootstrap" / "template.sh"
    template_text = template_path.read_text(encoding="utf-8")
    template_text = re.sub(
        r'^(?:SDLC_VERSION|BOOTSTRAP_VERSION)="[^"]*"',
        f'SDLC_VERSION="{version}"',
        template_text,
        count=1,
        flags=re.M,
    )
    template_path.write_text(template_text, encoding="utf-8")

    subprocess.run(
        [sys.executable, str(repo / "scripts" / "build_bootstrap.py"), "build"],
        cwd=str(repo),
        check=True,
        capture_output=True,
        text=True,
    )

    env = _git_env()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=str(repo), env=env, check=True)
    subprocess.run(["git", "add", "--", "."], cwd=str(repo), env=env, check=True)
    subprocess.run(
        ["git", "commit", "-q", "-m", "chore: initial fixture"],
        cwd=str(repo),
        env=env,
        check=True,
    )


class TestReleaseScript(unittest.TestCase):
    def setUp(self):
        self.root_dir = REPO_ROOT
        self.release_script = self.root_dir / "scripts" / "release.sh"

    def test_release_script_exists_and_executable(self):
        """scripts/release.sh must exist and be executable."""
        self.assertTrue(self.release_script.exists(), "scripts/release.sh does not exist")
        self.assertTrue(
            os.access(self.release_script, os.X_OK), "scripts/release.sh is not executable"
        )

    def test_release_script_rejects_invalid_version(self):
        """scripts/release.sh must reject versions that do not follow semantic versioning (vX.Y.Z)."""
        res = subprocess.run(
            ["bash", str(self.release_script), "invalid-version", "--dry-run"],
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Invalid version", res.stdout + res.stderr)

    def test_release_script_validates_version_regex(self):
        """scripts/release.sh --dry-run must succeed with the pyproject.toml semantic version."""
        expected_version = tomllib.loads(
            (self.root_dir / "pyproject.toml").read_text(encoding="utf-8")
        )["project"]["version"]
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            repo = tmp_path / "repo"
            probe_tmp = tmp_path / "probe_tmp"
            probe_tmp.mkdir()
            _create_isolated_release_repo(repo, version=expected_version)

            res = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), f"v{expected_version}", "--dry-run"],
                cwd=str(repo),
                env=_git_env(probe_tmp),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("Dry run", res.stdout + res.stderr)
            self.assertRegex(res.stdout + res.stderr, r"[0-9A-Fa-f]{64}\s+\*?bootstrap\.sh")
            self.assertFalse((repo / "dist").exists(), "--dry-run must not create dist/")
            self.assertEqual(list(probe_tmp.iterdir()), [], "temp staging dir must be cleaned")

    def test_release_script_contains_no_git_commit(self):
        """scripts/release.sh must never run git commit to prevent branch protection violations on main."""
        content = self.release_script.read_text(encoding="utf-8")
        # Ensure no active git commit command exists in release.sh
        lines = [line.strip() for line in content.splitlines() if not line.strip().startswith("#")]
        self.assertFalse(
            any("git commit" in line for line in lines),
            "scripts/release.sh must not execute 'git commit' on protected branches",
        )

    def test_release_script_supports_push_flag_in_help(self):
        """scripts/release.sh usage string must include --push."""
        res = subprocess.run(
            ["bash", str(self.release_script)],
            cwd=str(self.root_dir),
            capture_output=True,
            text=True,
        )
        self.assertIn("--push", res.stdout + res.stderr)

    def test_sync_version_updates_all_four_targets_without_commit(self):
        """--sync-version must update all 4 SSOT targets cleanly and perform zero git commits."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "repo"
            _create_isolated_release_repo(repo, version="1.1.0")
            env = _git_env()

            before_count = subprocess.run(
                ["git", "rev-list", "--count", "HEAD"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()

            bad_sync = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "--sync-version", "1.2"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(bad_sync.returncode, 0)
            self.assertIn("Invalid version", bad_sync.stdout + bad_sync.stderr)

            dry = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "--dry-run", "--sync-version", "1.2.0"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
            self.assertIn("Dry run", dry.stdout + dry.stderr)
            self.assertEqual(
                tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"],
                "1.1.0",
            )

            res = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "--sync-version", "1.2.0"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            after_count = subprocess.run(
                ["git", "rev-list", "--count", "HEAD"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            self.assertEqual(after_count, before_count)

            self.assertEqual(
                tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"],
                "1.2.0",
            )
            init_text = (repo / "src" / "ai_sdlc" / "__init__.py").read_text(encoding="utf-8")
            self.assertRegex(init_text, r'(?m)^__version__\s*=\s*"1\.2\.0"$')
            tpl_text = (repo / "scripts" / "bootstrap" / "template.sh").read_text(encoding="utf-8")
            self.assertRegex(tpl_text, r'(?m)^SDLC_VERSION="1\.2\.0"$')
            boot_text = (repo / "bootstrap.sh").read_text(encoding="utf-8")
            self.assertRegex(boot_text, r'(?m)^SDLC_VERSION="1\.2\.0"$')
            parts = build_bootstrap.split_pyz(boot_text)
            self.assertIsNotNone(parts, "bootstrap.sh is missing SDLC_PYZ_B64 archive")
            assert parts is not None
            pyz_bytes = build_bootstrap.decode_pyz(parts[1])
            self.assertIsNotNone(pyz_bytes, "bootstrap.sh contains corrupt SDLC_PYZ_B64 archive")
            assert pyz_bytes is not None
            with zipfile.ZipFile(io.BytesIO(pyz_bytes), "r") as zf:
                manifest_src = zf.read("engine/manifest.py").decode("utf-8")
                constants_src = zf.read("engine/constants.py").decode("utf-8")
            self.assertIn('"bootstrap_version": version', manifest_src)
            self.assertIn("resolve_bootstrap_version", manifest_src)
            self.assertIn("SDLC_BOOTSTRAP_VERSION", constants_src)

            synced_target = Path(tmpdir) / "synced_app"
            boot_run = subprocess.run(
                ["bash", str(repo / "bootstrap.sh"), str(synced_target), "--stack=python", "--no-git", "--yes"],
                cwd=str(tmpdir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(boot_run.returncode, 0, boot_run.stdout + boot_run.stderr)
            synced_manifest = json.loads((synced_target / ".sdlc" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(synced_manifest.get("bootstrap_version"), "1.2.0")

            chk = subprocess.run(
                [sys.executable, str(repo / "scripts" / "build_bootstrap.py"), "--check"],
                cwd=str(repo),
                capture_output=True,
                text=True,
            )
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

    def test_live_release_rejects_untracked_files(self):
        """Live release mode must fail before tagging when untracked files exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "repo"
            _create_isolated_release_repo(repo, version="1.1.0")
            (repo / "untracked.txt").write_text("leftover\n", encoding="utf-8")

            res = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "v1.1.0", "--skip-verify"],
                cwd=str(repo),
                env=_git_env(),
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertFalse((repo / "dist").exists())
            tags = subprocess.run(
                ["git", "tag", "-l", "v1.1.0"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            self.assertEqual(tags, "")

    def test_release_fails_on_ssot_drift_or_missing_v_prefix(self):
        """Release must fail cleanly on SSOT mismatch, bootstrap drift, or missing leading 'v'."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "repo"
            _create_isolated_release_repo(repo, version="1.1.0")
            env = _git_env()

            missing_v = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "1.1.0", "--skip-verify"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(missing_v.returncode, 0)
            self.assertIn("Invalid version", missing_v.stdout + missing_v.stderr)

            # Introduce SSOT drift in __init__.py and commit so tree is clean
            (repo / "src" / "ai_sdlc" / "__init__.py").write_text(
                '__version__ = "1.0.0"\n', encoding="utf-8"
            )
            subprocess.run(["git", "add", "--", "src/ai_sdlc/__init__.py"], cwd=str(repo), env=env, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "drift"], cwd=str(repo), env=env, check=True)

            drift_live = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "v1.1.0", "--skip-verify"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(drift_live.returncode, 0)
            self.assertFalse((repo / "dist").exists())

            drift_dry = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "--dry-run", "v1.1.0"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(drift_dry.returncode, 0)

            # Introduce bootstrap drift (template.sh modified without rebuilding bootstrap.sh)
            (repo / "src" / "ai_sdlc" / "__init__.py").write_text(
                '"""Package."""\n\n__version__ = "1.1.0"\n', encoding="utf-8"
            )
            tpl_path = repo / "scripts" / "bootstrap" / "template.sh"
            tpl_path.write_text(tpl_path.read_text(encoding="utf-8") + "# drift\n", encoding="utf-8")
            subprocess.run(
                ["git", "add", "--", "src/ai_sdlc/__init__.py", "scripts/bootstrap/template.sh"],
                cwd=str(repo),
                env=env,
                check=True,
            )
            subprocess.run(["git", "commit", "-q", "-m", "bootstrap drift"], cwd=str(repo), env=env, check=True)

            boot_drift = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "v1.1.0", "--skip-verify"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(boot_drift.returncode, 0)
            self.assertFalse((repo / "dist").exists())

    def test_dry_run_flag_order_warns_dirty_tree_and_never_writes_dist(self):
        """--dry-run v1.1.0 accepts flag-before-version, warns on local edits, previews checksums, and writes nothing to dist/."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            repo = tmp_path / "repo"
            probe_tmp = tmp_path / "probe_tmp"
            probe_tmp.mkdir()
            _create_isolated_release_repo(repo, version="1.1.0")
            (repo / "local_edit.txt").write_text("wip\n", encoding="utf-8")

            res = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "--dry-run", "v1.1.0"],
                cwd=str(repo),
                env=_git_env(probe_tmp),
                capture_output=True,
                text=True,
            )
            combined = res.stdout + res.stderr
            self.assertEqual(res.returncode, 0, combined)
            self.assertIn("Dry run", combined)
            self.assertIn("v1.1.0", combined)
            self.assertRegex(combined, r"[0-9A-Fa-f]{64}\s+\*?bootstrap\.sh")
            self.assertIn("Warning", combined)
            self.assertFalse((repo / "dist").exists())
            self.assertEqual(list(probe_tmp.iterdir()), [], "mktemp staging dir must be cleaned by trap")
            tags = subprocess.run(
                ["git", "tag", "-l", "v1.1.0"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            self.assertEqual(tags, "")

    def test_skip_verify_controls_verify_sh_execution(self):
        """Live release runs verify.sh by default and skips it only with --skip-verify."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "repo"
            failing_verify = (
                "#!/usr/bin/env bash\n"
                'echo "verify-ran" > verify.marker\n'
                "exit 1\n"
            )
            _create_isolated_release_repo(repo, version="1.1.0", verify_script=failing_verify)
            env = _git_env()

            res_default = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "v1.1.0"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res_default.returncode, 0)
            self.assertTrue((repo / "verify.marker").exists())
            (repo / "verify.marker").unlink()

            res_skip = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "--skip-verify", "v1.1.0"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_skip.returncode, 0, res_skip.stdout + res_skip.stderr)
            self.assertFalse((repo / "verify.marker").exists())

    def test_live_release_generates_basename_sha256sums_and_annotated_tag(self):
        """Live release builds wheel/sdist, writes flat-basename dist/SHA256SUMS, and creates annotated tag."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            repo = tmp_path / "repo"
            _create_isolated_release_repo(repo, version="1.1.0")
            env = _git_env()

            res = subprocess.run(
                ["bash", str(repo / "scripts" / "release.sh"), "v1.1.0", "--skip-verify"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            dist_dir = repo / "dist"
            wheels = list(dist_dir.glob("*.whl"))
            sdists = list(dist_dir.glob("*.tar.gz"))
            sums_file = dist_dir / "SHA256SUMS"
            self.assertEqual(len(wheels), 1)
            self.assertEqual(len(sdists), 1)
            self.assertTrue(sums_file.is_file())

            sums_lines = [line for line in sums_file.read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertEqual(len(sums_lines), 3)
            self.assertTrue(
                any(re.match(r"^[0-9A-Fa-f]{64}\s+\*?bootstrap\.sh$", ln) for ln in sums_lines),
                sums_lines,
            )
            for line in sums_lines:
                filename = line.split()[-1].lstrip("*")
                self.assertNotIn("/", filename, f"SHA256SUMS must use flat basenames: {line}")

            # Verify SHA256SUMS passes in a flat release-download staging directory
            stage = tmp_path / "flat_stage"
            stage.mkdir()
            shutil.copy2(repo / "bootstrap.sh", stage / "bootstrap.sh")
            shutil.copy2(wheels[0], stage / wheels[0].name)
            shutil.copy2(sdists[0], stage / sdists[0].name)
            shutil.copy2(sums_file, stage / "SHA256SUMS")
            verify_sums = subprocess.run(
                _sha256_check_cmd(stage / "SHA256SUMS"),
                cwd=str(stage),
                capture_output=True,
                text=True,
            )
            self.assertEqual(verify_sums.returncode, 0, verify_sums.stdout + verify_sums.stderr)

            tag_type = subprocess.run(
                ["git", "cat-file", "-t", "refs/tags/v1.1.0"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            self.assertEqual(tag_type, "tag")


if __name__ == "__main__":
    unittest.main()
