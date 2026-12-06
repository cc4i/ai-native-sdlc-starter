"""Tests for the verification harness entry points: scripts/verify.sh and .githooks/pre-commit."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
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

    def test_verify_step4_fails_on_untracked_todo_and_passes_with_allow_marker(self):
        check_todos_src = REPO_ROOT / "scripts" / "check_todos.py"
        with tempfile.TemporaryDirectory(prefix="verify_todos_") as tmpdir:
            tmp = Path(tmpdir)
            script = self._isolated_verify(tmp)
            shutil.copy2(check_todos_src, tmp / "scripts" / "check_todos.py")
            (tmp / "src").mkdir()
            (tmp / "src" / "feature.py").write_text("# TODO: finish implementation\n", encoding="utf-8")

            res_fail = subprocess.run(
                [BASH, str(script)],
                cwd=tmp,
                env=_git_env(),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_fail.returncode, 1, res_fail.stdout + res_fail.stderr)
            self.assertIn("src/feature.py", res_fail.stdout)

            (tmp / "src" / "feature.py").write_text(
                "# TODO: finish implementation (sdlc:allow-todo)\n", encoding="utf-8"
            )
            res_ok = subprocess.run(
                [BASH, str(script)],
                cwd=tmp,
                env=_git_env(),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)

    def test_verify_full_mode_mypy_ratchet_rc1_vs_rc2_abort(self):
        ratchet_src = REPO_ROOT / "scripts" / "mypy_ratchet.py"
        with tempfile.TemporaryDirectory(prefix="verify_mypy_") as tmpdir:
            tmp = Path(tmpdir)
            script = self._isolated_verify(tmp)
            shutil.copy2(ratchet_src, tmp / "scripts" / "mypy_ratchet.py")
            (tmp / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
            (tmp / "mypy-baseline.json").write_text(
                json.dumps({"src/cli.py\targ-type": 1}) + "\n", encoding="utf-8"
            )

            bin_dir = tmp / "bin"
            bin_dir.mkdir()
            for tool in ("bash", "git"):
                resolved = shutil.which(tool)
                assert resolved
                (bin_dir / tool).symlink_to(resolved)
            (bin_dir / "python3").symlink_to(sys.executable)

            stub_mypy = bin_dir / "mypy"
            stub_mypy.write_text(
                "#!/usr/bin/env bash\n"
                'printf "%b" "${STUB_MYPY_OUT:-}"\n'
                'exit "${STUB_MYPY_RC:-0}"\n',
                encoding="utf-8",
            )
            stub_mypy.chmod(0o755)

            base_env = _git_env()
            base_env["PATH"] = f"{bin_dir}:/usr/bin:/bin"

            # 1. mypy exits 1 with baselined error -> ratchet passes exit 0
            env1 = dict(base_env)
            env1["STUB_MYPY_RC"] = "1"
            env1["STUB_MYPY_OUT"] = "src/cli.py:10: error: Bad arg  [arg-type]\\n"
            res_ok = subprocess.run(
                [BASH, str(script)], cwd=tmp, env=env1, capture_output=True, text=True
            )
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)
            self.assertIn("mypy-ratchet: no new errors", res_ok.stdout)

            # 2. mypy exits 1 with regression -> ratchet fails exit 1
            env_reg = dict(base_env)
            env_reg["STUB_MYPY_RC"] = "1"
            env_reg["STUB_MYPY_OUT"] = (
                "src/cli.py:10: error: Bad arg  [arg-type]\\n"
                "src/cli.py:20: error: Extra error  [return]\\n"
            )
            res_reg = subprocess.run(
                [BASH, str(script)], cwd=tmp, env=env_reg, capture_output=True, text=True
            )
            self.assertEqual(res_reg.returncode, 1, res_reg.stdout + res_reg.stderr)
            self.assertIn("mypy-ratchet: 1 new error(s)", res_reg.stdout)

            # 3. mypy crashes with exit 2 -> abort immediately with exit 2 (no ratchet run)
            env2 = dict(base_env)
            env2["STUB_MYPY_RC"] = "2"
            env2["STUB_MYPY_OUT"] = "mypy: invalid configuration\\n"
            res_abort = subprocess.run(
                [BASH, str(script)], cwd=tmp, env=env2, capture_output=True, text=True
            )
            self.assertEqual(res_abort.returncode, 2, res_abort.stdout + res_abort.stderr)
            self.assertIn("mypy: invalid configuration", res_abort.stdout)
            self.assertNotIn("mypy-ratchet:", res_abort.stdout)


if __name__ == "__main__":
    unittest.main()
