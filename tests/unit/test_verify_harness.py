"""Tests for the verification harness entry points: scripts/verify.sh and .githooks/pre-commit."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VERIFY_SH = REPO_ROOT / "scripts" / "verify.sh"
PRE_COMMIT = REPO_ROOT / ".githooks" / "pre-commit"
BASH = shutil.which("bash") or "/bin/bash"

FAKE_MAKE = """#!/usr/bin/env bash
echo "$*" >> "{log}"
if [ "$1" = "-n" ]; then
    grep -qE "^$2:" Makefile
    exit $?
fi
exit 0
"""


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "SDLC Test")
    env.setdefault("GIT_AUTHOR_EMAIL", "sdlc-test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "SDLC Test")
    env.setdefault("GIT_COMMITTER_EMAIL", "sdlc-test@example.com")
    return env


class TestVerifyHarness(unittest.TestCase):
    def _isolated_verify(self, tmp: Path) -> Path:
        scripts = tmp / "scripts"
        scripts.mkdir()
        target = scripts / "verify.sh"
        shutil.copy2(VERIFY_SH, target)
        subprocess.run(["git", "init", "-q"], cwd=tmp, check=True, capture_output=True)
        subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=tmp, check=True, capture_output=True)
        return target

    def test_verify_rejects_unknown_arguments(self):
        bad_argvs = [["--bogus"], ["--fast", "--fast"], ["--fast", "extra"], ["full"]]
        for argv in bad_argvs:
            with self.subTest(argv=argv), tempfile.TemporaryDirectory(prefix="verify_args_") as tmpdir:
                script = self._isolated_verify(Path(tmpdir))
                res = subprocess.run(
                    [BASH, str(script), *argv],
                    cwd=tmpdir,
                    env=_git_env(),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 2, f"{argv}: {res.stdout}{res.stderr}")
                self.assertIn("Usage: verify.sh [--fast]", res.stderr)
                self.assertNotIn("(1/", res.stdout, "no check may run before argument validation")

        for argv, banner in (([], "Mode: full"), (["--fast"], "Mode: fast")):
            with self.subTest(argv=argv), tempfile.TemporaryDirectory(prefix="verify_args_") as tmpdir:
                script = self._isolated_verify(Path(tmpdir))
                res = subprocess.run(
                    [BASH, str(script), *argv],
                    cwd=tmpdir,
                    env=_git_env(),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 0, f"{argv}: {res.stdout}{res.stderr}")
                self.assertIn(banner, res.stdout)

    def _run_pre_commit(self, makefile: str | None, with_make: bool) -> tuple[subprocess.CompletedProcess[str], list[str], bool]:
        with tempfile.TemporaryDirectory(prefix="pre_commit_test_") as tmpdir:
            tmp = Path(tmpdir)
            env = _git_env()
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp, check=True, capture_output=True, env=env)
            subprocess.run(["git", "checkout", "-q", "-b", "feat/x"], cwd=tmp, check=True, capture_output=True, env=env)
            hook = tmp / ".githooks" / "pre-commit"
            hook.parent.mkdir()
            shutil.copy2(PRE_COMMIT, hook)
            if makefile is not None:
                (tmp / "Makefile").write_text(makefile, encoding="utf-8")
            marker = tmp / "verify_sh_ran"
            scripts = tmp / "scripts"
            scripts.mkdir()
            (scripts / "verify.sh").write_text(f"#!/usr/bin/env bash\n: > '{marker}'\nexit 0\n", encoding="utf-8")

            bin_dir = tmp / "bin"
            bin_dir.mkdir()
            log = tmp / "make.log"
            if with_make:
                fake = bin_dir / "make"
                fake.write_text(FAKE_MAKE.format(log=log), encoding="utf-8")
                fake.chmod(0o755)
                env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
            else:
                (bin_dir / "bash").symlink_to(BASH)
                env["PATH"] = str(bin_dir)
            res = subprocess.run([BASH, str(hook)], cwd=tmp, env=env, capture_output=True, text=True)
            calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
            executed = [c for c in calls if not c.startswith("-n")]
            return res, executed, marker.exists()

    def test_pre_commit_prefers_verify_fast_when_defined(self):
        with self.subTest("Makefile defines verify-fast"):
            res, executed, verify_sh_ran = self._run_pre_commit(
                "verify:\n\t@true\n\nverify-fast:\n\t@true\n", with_make=True
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(executed, ["verify-fast"])
            self.assertFalse(verify_sh_ran)
            self.assertIn("make verify-fast", res.stdout)

        with self.subTest("Makefile without verify-fast"):
            res, executed, verify_sh_ran = self._run_pre_commit("verify:\n\t@true\n", with_make=True)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(executed, ["verify"])
            self.assertFalse(verify_sh_ran)

        with self.subTest("make not on PATH"):
            res, executed, verify_sh_ran = self._run_pre_commit("verify:\n\t@true\n", with_make=False)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(executed, [])
            self.assertTrue(verify_sh_ran)


if __name__ == "__main__":
    unittest.main()
