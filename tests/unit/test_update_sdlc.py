"""Tests for the verified updater wrapper scripts/update-sdlc.sh (spec Scenarios 5.2-5.8).

A fake ``curl`` placed first on PATH logs its argv and serves fixture files by URL
suffix (``*/SHA256SUMS`` or ``*/bootstrap.sh``), honoring ``-o``. TMPDIR points at a
test-owned directory so leftover ``sdlc-update.*`` state is observable.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
WRAPPER = REPO_ROOT / "scripts" / "update-sdlc.sh"
RELEASE_BASE = "https://github.com/cc4i/ai-native-sdlc-starter/releases"
REMOTE = "https://example.test/rel/bootstrap.sh"
VERIFY_HINT = "--sha256=<hex> or --allow-unverified"

FAKE_CURL = r"""#!/usr/bin/env bash
{ for a in "$@"; do printf '%s\n' "$a"; done; echo "--END--"; } >> "$FAKE_CURL_LOG"
out=""
url=""
while [ $# -gt 0 ]; do
    case "$1" in
        -o) out="$2"; shift ;;
        *://*) url="$1" ;;
    esac
    shift
done
case "$url" in
    */SHA256SUMS) src="$FAKE_CURL_FIXTURES/SHA256SUMS" ;;
    */bootstrap.sh) src="$FAKE_CURL_FIXTURES/bootstrap.sh" ;;
    *) exit 22 ;;
esac
[ -f "$src" ] || exit 22
cat "$src" > "$out"
"""

STUB_BOOTSTRAP = """#!/usr/bin/env bash
printf '%s\\n' "$0" > "$STUB_MARKER"
printf '%s\\n' "$@"
exit "${STUB_EXIT:-0}"
"""

SIGTERM_BOOTSTRAP = """#!/usr/bin/env bash
printf '%s\\n' "$0" > "$STUB_MARKER"
kill -TERM "$PPID"
sleep 1
"""


def _sha(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


class UpdaterSandbox:
    """A temporary repository with the wrapper under .sdlc/scripts/ and a fake curl."""

    def __init__(self, root: Path):
        self.root = root
        self.repo = root / "repo"
        self.wrapper = self.repo / ".sdlc" / "scripts" / "update-sdlc.sh"
        self.wrapper.parent.mkdir(parents=True)
        shutil.copy2(WRAPPER, self.wrapper)
        self.fixtures = root / "fixtures"
        self.fixtures.mkdir()
        self.tmpdir = root / "tmp"
        self.tmpdir.mkdir()
        self.bin = root / "bin"
        self.bin.mkdir()
        curl = self.bin / "curl"
        curl.write_text(FAKE_CURL, encoding="utf-8")
        curl.chmod(0o755)
        self.curl_log = root / "curl.log"
        self.marker = root / "stub_ran"

    def serve_bootstrap(self, body: str = STUB_BOOTSTRAP) -> str:
        (self.fixtures / "bootstrap.sh").write_text(body, encoding="utf-8")
        return _sha(body)

    def serve_sums(self, text: str) -> None:
        (self.fixtures / "SHA256SUMS").write_text(text, encoding="utf-8")

    def run(
        self, *args: str, env_extra: dict[str, str] | None = None, shielded: bool = False
    ) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        for key in ("SDLC_BOOTSTRAP_PATH", "SDLC_BOOTSTRAP_URL", "SDLC_BOOTSTRAP_SHA256", "STUB_EXIT"):
            env.pop(key, None)
        env.update(
            {
                "PATH": f"{self.bin}:{env.get('PATH', '')}",
                "TMPDIR": str(self.tmpdir),
                "FAKE_CURL_LOG": str(self.curl_log),
                "FAKE_CURL_FIXTURES": str(self.fixtures),
                "STUB_MARKER": str(self.marker),
            }
        )
        env.update(env_extra or {})
        cmd = ["bash", str(self.wrapper), *args]
        if shielded:
            # An intermediate shell keeps a signal aimed at the wrapper's parent from ever
            # reaching the test runner (e.g. if the wrapper exec'd the bootstrap).
            cmd = ["bash", "-c", 'bash "$0" "$@"; exit $?', str(self.wrapper), *args]
        return subprocess.run(
            cmd,
            cwd=str(self.repo),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def curl_calls(self) -> list[list[str]]:
        if not self.curl_log.exists():
            return []
        calls: list[list[str]] = []
        current: list[str] = []
        for line in self.curl_log.read_text(encoding="utf-8").splitlines():
            if line == "--END--":
                calls.append(current)
                current = []
            else:
                current.append(line)
        return calls

    def fetched_urls(self) -> list[str]:
        return [arg for call in self.curl_calls() for arg in call if "://" in arg]

    def leftover_temp(self) -> list[str]:
        return sorted(p.name for p in self.tmpdir.iterdir())


class TestUpdateSdlcWrapper(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="update_sdlc_")
        self.sb = UpdaterSandbox(Path(self._td.name).resolve())

    def tearDown(self):
        self._td.cleanup()

    def _fresh(self) -> UpdaterSandbox:
        td = tempfile.TemporaryDirectory(prefix="update_sdlc_")
        self.addCleanup(td.cleanup)
        return UpdaterSandbox(Path(td.name).resolve())

    def _assert_fail_closed(self, sb: UpdaterSandbox, res: subprocess.CompletedProcess[str]) -> None:
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertFalse(sb.marker.exists(), "downloaded bootstrap.sh must never execute")
        self.assertEqual(sb.leftover_temp(), [])

    def test_rejects_non_https_sources(self):
        for url, scheme in (
            ("http://x/bootstrap.sh", "http://"),
            ("file:///tmp/b.sh", "file://"),
            ("ftp://x/b.sh", "ftp://"),
        ):
            for mode in ("--from", "env"):
                with self.subTest(url=url, mode=mode):
                    sb = self._fresh()
                    if mode == "--from":
                        res = sb.run(f"--from={url}", "--yes")
                    else:
                        res = sb.run("--yes", env_extra={"SDLC_BOOTSTRAP_URL": url})
                    self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                    self.assertIn(
                        f"Error: only https:// URLs are allowed for bootstrap sources (got '{scheme}')",
                        res.stderr,
                    )
                    self.assertEqual(sb.curl_calls(), [], "curl must never be invoked")
                    self.assertEqual(sb.leftover_temp(), [])

    def test_verified_download_runs_bootstrap(self):
        sb = self.sb
        digest = sb.serve_bootstrap()
        sb.serve_sums(f"{digest}  bootstrap.sh\n")
        res = sb.run(f"--from={REMOTE}", "--dry-run")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(res.stdout.splitlines(), [str(sb.repo), "--update", "--dry-run"])
        calls = sb.curl_calls()
        self.assertTrue(calls)
        for call in calls:
            joined = " ".join(call)
            self.assertIn("--proto =https --proto-redir =https --tlsv1.2 -fsSL", joined)
        self.assertEqual(sb.fetched_urls(), [REMOTE, "https://example.test/rel/SHA256SUMS"])
        executed_from = sb.marker.read_text(encoding="utf-8").strip()
        self.assertTrue(executed_from.startswith(f"{sb.tmpdir}/sdlc-update."), executed_from)
        self.assertEqual(sb.leftover_temp(), [])

        with self.subTest("bootstrap exit code is propagated"):
            sb2 = self._fresh()
            digest = sb2.serve_bootstrap()
            sb2.serve_sums(f"{digest}  bootstrap.sh\n")
            res = sb2.run(f"--from={REMOTE}", env_extra={"STUB_EXIT": "5"})
            self.assertEqual(res.returncode, 5, res.stdout + res.stderr)

        with self.subTest("default source is the latest release with sibling SHA256SUMS"):
            sb3 = self._fresh()
            digest = sb3.serve_bootstrap()
            sb3.serve_sums(f"{digest.upper()} *bootstrap.sh\n")
            res = sb3.run("--yes")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(
                sb3.fetched_urls(),
                [f"{RELEASE_BASE}/latest/download/bootstrap.sh", f"{RELEASE_BASE}/latest/download/SHA256SUMS"],
            )

    def test_mismatch_missing_entry_duplicate_entry_or_missing_file_fail_closed(self):
        other = "0" * 64
        cases = {
            "mismatch": f"{other}  bootstrap.sh\n",
            "missing entry": f"{other}  other.sh\n",
            "duplicate entry": None,  # filled per sandbox (needs the real digest)
            "missing file": "",
        }
        for label, sums in cases.items():
            with self.subTest(case=label):
                sb = self._fresh()
                digest = sb.serve_bootstrap()
                if label == "duplicate entry":
                    sb.serve_sums(f"{digest}  bootstrap.sh\n{digest}  bootstrap.sh\n")
                elif label != "missing file":
                    sb.serve_sums(sums)
                res = sb.run(f"--from={REMOTE}", "--yes")
                self._assert_fail_closed(sb, res)
                self.assertIn("SHA-256", res.stderr)
                self.assertIn(VERIFY_HINT, res.stderr)

        with self.subTest(case="bootstrap.sh download fails"):
            sb = self._fresh()
            res = sb.run(f"--from={REMOTE}", "--yes")
            self._assert_fail_closed(sb, res)
            self.assertIn(f"Error: failed to download {REMOTE}", res.stderr)

    def test_sha256_pin_and_malformed_pin(self):
        with self.subTest("--sha256 pin skips SHA256SUMS"):
            sb = self._fresh()
            digest = sb.serve_bootstrap()
            res = sb.run(f"--from={REMOTE}", f"--sha256={digest.upper()}", "--yes")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(sb.fetched_urls(), [REMOTE])
            self.assertTrue(sb.marker.exists())

        with self.subTest("SDLC_BOOTSTRAP_SHA256 pin"):
            sb = self._fresh()
            digest = sb.serve_bootstrap()
            res = sb.run(f"--from={REMOTE}", "--yes", env_extra={"SDLC_BOOTSTRAP_SHA256": digest})
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(sb.fetched_urls(), [REMOTE])

        with self.subTest("pin mismatch fails closed"):
            sb = self._fresh()
            digest = sb.serve_bootstrap()
            res = sb.run(f"--from={REMOTE}", f"--sha256={'a' * 64}", "--yes")
            self._assert_fail_closed(sb, res)
            self.assertIn(f"Error: SHA-256 mismatch for {REMOTE} (expected {'a' * 64}, got {digest})", res.stderr)
            self.assertIn(VERIFY_HINT, res.stderr)

        for bad in ("xyz", "a" * 63, "g" * 64):
            with self.subTest(malformed=bad):
                sb = self._fresh()
                sb.serve_bootstrap()
                res = sb.run(f"--from={REMOTE}", f"--sha256={bad}")
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                self.assertIn("Error: --sha256 must be 64 hexadecimal characters", res.stderr)
                self.assertEqual(sb.curl_calls(), [])

        with self.subTest("pin checks a local source"):
            sb = self._fresh()
            stub = sb.repo / "stub_bootstrap.sh"
            stub.write_text(STUB_BOOTSTRAP, encoding="utf-8")
            ok = sb.run("--from=./stub_bootstrap.sh", f"--sha256={_sha(STUB_BOOTSTRAP)}", "--yes")
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            bad = sb.run("--from=./stub_bootstrap.sh", f"--sha256={'b' * 64}", "--yes")
            self.assertEqual(bad.returncode, 1, bad.stdout + bad.stderr)
            self.assertIn("SHA-256 mismatch", bad.stderr)
            self.assertEqual(sb.curl_calls(), [])

    def test_allow_unverified_warns(self):
        sb = self.sb
        sb.serve_bootstrap()
        res = sb.run(f"--from={REMOTE}", "--allow-unverified", "--yes")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(f"WARNING: running unverified bootstrap.sh from {REMOTE}", res.stderr)
        self.assertEqual(sb.fetched_urls(), [REMOTE])
        self.assertTrue(sb.marker.exists())
        self.assertEqual(sb.leftover_temp(), [])

    def test_tag_resolution_and_validation(self):
        sb = self.sb
        digest = sb.serve_bootstrap()
        sb.serve_sums(f"{digest}  bootstrap.sh\n")
        res = sb.run("--tag=v1.2.0", "--yes")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(
            sb.fetched_urls(),
            [f"{RELEASE_BASE}/download/v1.2.0/bootstrap.sh", f"{RELEASE_BASE}/download/v1.2.0/SHA256SUMS"],
        )

        for bad in ("latest-ish", "1.2.0", "v1.2", "v1.2.0;rm"):
            with self.subTest(tag=bad):
                sb2 = self._fresh()
                res = sb2.run(f"--tag={bad}")
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                self.assertIn("Error: --tag must match vX.Y.Z", res.stderr)
                self.assertEqual(sb2.curl_calls(), [])

        for argv in (("--tag=v1.2.0", f"--from={REMOTE}"), ("--from", "./stub.sh", "--tag=v1.2.0")):
            with self.subTest(argv=argv):
                sb3 = self._fresh()
                res = sb3.run(*argv)
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                self.assertIn("Error: --tag and --from cannot be combined", res.stderr)
                self.assertEqual(sb3.curl_calls(), [])

    def test_checksum_url_validation(self):
        with self.subTest("non-https checksum URL"):
            sb = self._fresh()
            sb.serve_bootstrap()
            res = sb.run(f"--from={REMOTE}", "--checksum-url=http://mirror.test/x/SHA256SUMS")
            self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
            self.assertIn("Error: only https:// URLs are allowed for checksum sources", res.stderr)
            self.assertEqual(sb.curl_calls(), [])

        with self.subTest("checksum URL with a local source"):
            sb = self._fresh()
            (sb.repo / "stub_bootstrap.sh").write_text(STUB_BOOTSTRAP, encoding="utf-8")
            res = sb.run("--from=./stub_bootstrap.sh", "--checksum-url=https://mirror.test/x/SHA256SUMS")
            self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
            self.assertIn("Error: --checksum-url requires a remote https:// source", res.stderr)
            self.assertFalse(sb.marker.exists())

        with self.subTest("custom checksum URL is used"):
            sb = self._fresh()
            digest = sb.serve_bootstrap()
            sb.serve_sums(f"{digest}  bootstrap.sh\n")
            res = sb.run(f"--from={REMOTE}", "--checksum-url=https://mirror.test/x/SHA256SUMS", "--yes")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(sb.fetched_urls(), [REMOTE, "https://mirror.test/x/SHA256SUMS"])

    def test_temp_dir_removed_on_success_failure_and_sigterm(self):
        for label, body, env_extra, expected_rc in (
            ("success", STUB_BOOTSTRAP, {}, 0),
            ("failure", STUB_BOOTSTRAP, {"STUB_EXIT": "3"}, 3),
            ("sigterm", SIGTERM_BOOTSTRAP, {}, 143),
        ):
            with self.subTest(case=label):
                sb = self._fresh()
                digest = sb.serve_bootstrap(body)
                sb.serve_sums(f"{digest}  bootstrap.sh\n")
                res = sb.run(f"--from={REMOTE}", "--yes", env_extra=env_extra, shielded=True)
                self.assertEqual(res.returncode, expected_rc, res.stdout + res.stderr)
                self.assertTrue(sb.marker.exists(), "bootstrap must have run")
                self.assertEqual(sb.leftover_temp(), [])

    def test_local_source_forwards_no_ci_and_with_eval_integrity(self):
        sb = self.sb
        (sb.repo / "stub_bootstrap.sh").write_text(STUB_BOOTSTRAP, encoding="utf-8")
        res = sb.run("--from=./stub_bootstrap.sh", "--no-ci", "--with-eval-integrity", "--yes")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(
            res.stdout.splitlines(),
            [str(sb.repo), "--update", "--no-ci", "--with-eval-integrity", "--yes"],
        )
        self.assertEqual(sb.curl_calls(), [])
        self.assertEqual(sb.leftover_temp(), [])

        res = sb.run("--from", "./stub_bootstrap.sh", "--with-ci")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(res.stdout.splitlines(), [str(sb.repo), "--update", "--with-ci"])

        help_res = sb.run("--help")
        self.assertEqual(help_res.returncode, 0)
        for flag in ("--no-ci", "--with-ci", "--tag=", "--sha256=", "--checksum-url=", "--allow-unverified"):
            self.assertIn(flag, help_res.stdout)

    def test_help_and_forwarding_for_adopt_and_polyglot_flags(self):
        help_res = self.sb.run("--help")
        self.assertEqual(help_res.returncode, 0)
        for token in (
            "--adopt",
            "--audit",
            "--json",
            "--components=",
            "--activate-hooks",
            "--no-hooks",
            "polyglot",
        ):
            self.assertIn(token, help_res.stdout)

        (self.sb.repo / "stub_bootstrap.sh").write_text(STUB_BOOTSTRAP, encoding="utf-8")

        res_adopt = self.sb.run(
            "--from=./stub_bootstrap.sh",
            "--adopt",
            "--audit",
            "--json",
            "--components=baseline,surfaces",
            "--activate-hooks",
            "--stack=polyglot",
            "--yes",
        )
        self.assertEqual(res_adopt.returncode, 0, res_adopt.stdout + res_adopt.stderr)
        self.assertEqual(
            res_adopt.stdout.splitlines(),
            [
                str(self.sb.repo),
                "--adopt",
                "--audit",
                "--json",
                "--components=baseline,surfaces",
                "--activate-hooks",
                "--stack=polyglot",
                "--yes",
            ],
        )

        res_adopt_only = self.sb.run("--from=./stub_bootstrap.sh", "--adopt")
        self.assertEqual(res_adopt_only.returncode, 0, res_adopt_only.stdout + res_adopt_only.stderr)
        self.assertEqual(res_adopt_only.stdout.splitlines(), [str(self.sb.repo), "--adopt"])

        res_no_hooks = self.sb.run(
            "--from=./stub_bootstrap.sh",
            "--no-hooks",
            "--stack=polyglot",
        )
        self.assertEqual(res_no_hooks.returncode, 0, res_no_hooks.stdout + res_no_hooks.stderr)
        self.assertEqual(
            res_no_hooks.stdout.splitlines(),
            [str(self.sb.repo), "--update", "--no-hooks", "--stack=polyglot"],
        )


if __name__ == "__main__":
    unittest.main()
