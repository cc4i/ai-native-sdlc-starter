"""Unit tests for opt-in cryptographic live verification receipt gate (Tier 3)."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "verify_live_receipt.py"
COVERAGE_SCRIPT = REPO_ROOT / "scripts" / "audit_live_coverage_template.py"
GUARD_SCRIPT = REPO_ROOT / "scripts" / "agent_guard.py"


def _run(
    cmd: list[str],
    cwd: Path,
    *,
    env: dict[str, str] | None = None,
    stdin_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=merged_env,
        input=stdin_text,
        capture_output=True,
        text=True,
    )


def _init_repo(tmp: Path) -> Path:
    repo = tmp / "repo"
    repo.mkdir()
    _run(["git", "init", "-b", "main"], repo)
    _run(["git", "config", "user.email", "test@example.com"], repo)
    _run(["git", "config", "user.name", "Test User"], repo)

    (repo / "src").mkdir()
    (repo / "src" / "app.py").write_text("def greet() -> str:\n    return 'hi'\n", encoding="utf-8")
    (repo / "docs" / "plans").mkdir(parents=True)
    (repo / "docs" / "plans" / "2026-11-30-demo-phase-1.md").write_text(
        "---\nslug: demo\nkind: plan\nstatus: in-progress\nparent: docs/specs/demo.md\n---\n# Plan\n",
        encoding="utf-8",
    )
    (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    (repo / "live-suites.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "receipt_path": ".playwright-mcp/live-verification-receipt.json",
                "secret_file": ".git/sdlc-live-receipt.key",
                "suites": {
                    "api": {
                        "description": "Live API smoke suite",
                        "command": [sys.executable, "-c", "print('live api ok')"],
                        "dependency_globs": ["src/**/*.py"],
                        "required_for_ship": True,
                    }
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    _run(["git", "add", "--", "."], repo)
    _run(["git", "commit", "-m", "initial"], repo)
    _run(["git", "checkout", "-b", "feat/demo"], repo)
    return repo


class TestVerifyLiveReceipt(unittest.TestCase):
    def test_mint_verify_non_runtime_stability_and_runtime_invalidation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = _init_repo(Path(tmpdir))

            # Before minting, verify fails with exit 1
            before = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify", "--for-ship"],
                repo,
            )
            self.assertEqual(before.returncode, 1)

            # Mint receipt
            mint = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint"],
                repo,
            )
            self.assertEqual(mint.returncode, 0, mint.stdout + mint.stderr)

            receipt_file = repo / ".playwright-mcp" / "live-verification-receipt.json"
            self.assertTrue(receipt_file.is_file())
            receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
            self.assertEqual(receipt["schema_version"], 2)
            self.assertIn("nonce", receipt)
            self.assertIn("hmac_sha256", receipt)
            self.assertIn("api", receipt["suites"])

            # Verify immediately passes
            ok = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify", "--for-ship"],
                repo,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

            # Editing an unrelated doc file preserves per-suite input_sha256
            (repo / "README.md").write_text("# Demo Updated\n", encoding="utf-8")
            still_ok = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify", "--for-ship"],
                repo,
            )
            self.assertEqual(still_ok.returncode, 0, still_ok.stdout + still_ok.stderr)

            # Editing a runtime dependency invalidates the suite immediately
            (repo / "src" / "app.py").write_text(
                "def greet() -> str:\n    return 'changed'\n", encoding="utf-8"
            )
            stale = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify", "--for-ship"],
                repo,
            )
            self.assertEqual(stale.returncode, 1)
            self.assertIn("input_sha256", stale.stdout + stale.stderr)

    def test_forged_receipt_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = _init_repo(Path(tmpdir))
            mint = _run([sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint"], repo)
            self.assertEqual(mint.returncode, 0, mint.stdout + mint.stderr)

            receipt_file = repo / ".playwright-mcp" / "live-verification-receipt.json"
            receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
            receipt["nonce"] = "forged-nonce-value"
            receipt_file.write_text(json.dumps(receipt, indent=2), encoding="utf-8")

            bad = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify"],
                repo,
            )
            self.assertEqual(bad.returncode, 1)
            self.assertIn("HMAC", bad.stdout + bad.stderr)

    def test_simulated_fallback_rejected_with_exit_code_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = _init_repo(Path(tmpdir))
            cli_flag = _run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--repo-root",
                    str(repo),
                    "--mint",
                    "--allow-simulated-fallback",
                ],
                repo,
            )
            self.assertEqual(cli_flag.returncode, 2)
            self.assertIn("simulated", (cli_flag.stdout + cli_flag.stderr).lower())

            env_flag = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify"],
                repo,
                env={"LIVE_ALLOW_SIMULATED_FALLBACK": "1"},
            )
            self.assertEqual(env_flag.returncode, 2)
            self.assertIn("simulated", (env_flag.stdout + env_flag.stderr).lower())

    def test_agent_guard_blocks_receipt_tampering_and_unverified_ship(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = _init_repo(Path(tmpdir))
            (repo / "scripts").mkdir()
            (repo / "scripts" / "verify_live_receipt.py").write_text(
                SCRIPT.read_text(encoding="utf-8"), encoding="utf-8"
            )
            (repo / "sdlc-guard.json").write_text(
                json.dumps(
                    {
                        "enable_live_receipt_gate": True,
                        "live_receipt_path": ".playwright-mcp/live-verification-receipt.json",
                    }
                ),
                encoding="utf-8",
            )

            # Direct write to receipt must be denied
            write_payload = json.dumps(
                {
                    "tool_name": "Write",
                    "tool_input": {
                        "file_path": str(repo / ".playwright-mcp" / "live-verification-receipt.json"),
                        "content": '{"schema_version": 2}',
                    },
                }
            )
            res_write = _run(
                [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(repo)],
                repo,
                stdin_text=write_payload,
            )
            self.assertEqual(res_write.returncode, 2)

            # Marking plan status: shipped without valid receipt must be denied
            plan_path = repo / "docs" / "plans" / "2026-11-30-demo-phase-1.md"
            ship_payload = json.dumps(
                {
                    "tool_name": "Edit",
                    "tool_input": {
                        "file_path": str(plan_path),
                        "old_string": "status: in-progress",
                        "new_string": "status: shipped",
                    },
                }
            )
            res_ship_blocked = _run(
                [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(repo)],
                repo,
                stdin_text=ship_payload,
            )
            self.assertEqual(res_ship_blocked.returncode, 2)

            # After minting a valid receipt, marking plan status: shipped is allowed
            mint = _run([sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint"], repo)
            self.assertEqual(mint.returncode, 0, mint.stdout + mint.stderr)
            res_ship_ok = _run(
                [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(repo)],
                repo,
                stdin_text=ship_payload,
            )
            self.assertEqual(res_ship_ok.returncode, 0, res_ship_ok.stderr)

    def test_live_coverage_audit_template_detects_missing_routes_and_passes_when_covered(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "web"
            (repo / "src" / "routes").mkdir(parents=True)
            (repo / "tests" / "live").mkdir(parents=True)
            (repo / "src" / "routes" / "health.py").write_text(
                '@app.get("/api/health")\ndef health(): pass\n'
                '@app.post("/api/items")\ndef create_item(): pass\n',
                encoding="utf-8",
            )
            (repo / "tests" / "live" / "test_live_api.py").write_text(
                'def test_health():\n    assert "/api/health"\n',
                encoding="utf-8",
            )

            fail = _run(
                [
                    sys.executable,
                    str(COVERAGE_SCRIPT),
                    "--routes-dir",
                    str(repo / "src" / "routes"),
                    "--live-tests-dir",
                    str(repo / "tests" / "live"),
                ],
                repo,
            )
            self.assertEqual(fail.returncode, 1)
            self.assertIn("/api/items", fail.stdout + fail.stderr)

            (repo / "tests" / "live" / "test_live_api.py").write_text(
                'def test_all():\n    assert "/api/health" and "/api/items"\n',
                encoding="utf-8",
            )
            ok = _run(
                [
                    sys.executable,
                    str(COVERAGE_SCRIPT),
                    "--routes-dir",
                    str(repo / "src" / "routes"),
                    "--live-tests-dir",
                    str(repo / "tests" / "live"),
                ],
                repo,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)


def _load_receipt_module():
    spec = importlib.util.spec_from_file_location("verify_live_receipt_mod", str(SCRIPT))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_key_file(path: Path, data: bytes, mode: int = 0o600) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.chmod(path, mode)
    return path


def _sign_receipt_payload(receipt: dict, secret: bytes) -> dict:
    unsigned = {k: v for k, v in receipt.items() if k != "hmac_sha256"}
    canonical = json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("utf-8")
    signed = dict(unsigned)
    signed["hmac_sha256"] = hmac.new(secret, canonical, hashlib.sha256).hexdigest()
    return signed


class TestVerifyLiveReceiptHardening(unittest.TestCase):
    def test_key_precedence_and_inline_min_length(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            repo = _init_repo(tmp)
            ext = tmp / "ext"
            ext.mkdir()

            cfg_key = b"test_only_cfg_key_material_0001"
            env_inline_key = "test_only_env_inline_key_0002"
            env_file_key = b"test_only_env_file_key_000003"
            cli_file_key = b"test_only_cli_file_key_000004"

            _write_key_file(repo / ".git" / "sdlc-live-receipt.key", cfg_key + b"\n", 0o600)
            env_key_path = _write_key_file(ext / "env.key", env_file_key + b"\n", 0o600)
            cli_key_path = _write_key_file(ext / "cli.key", cli_file_key + b"\n", 0o600)

            full_env = {
                "SDLC_LIVE_RECEIPT_KEY_FILE": str(env_key_path),
                "SDLC_LIVE_RECEIPT_KEY": env_inline_key,
            }

            # 1. --key-file wins over SDLC_LIVE_RECEIPT_KEY_FILE, SDLC_LIVE_RECEIPT_KEY, and cfg["secret_file"]
            mint_cli = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(cli_key_path)],
                repo,
                env=full_env,
            )
            self.assertEqual(mint_cli.returncode, 0, mint_cli.stdout + mint_cli.stderr)
            self.assertEqual(
                _run(
                    [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify", "--key-file", str(cli_key_path)],
                    repo,
                    env=full_env,
                ).returncode,
                0,
            )
            # Without --key-file, SDLC_LIVE_RECEIPT_KEY_FILE is used and rejects cli_file_key receipt
            self.assertEqual(
                _run(
                    [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify"],
                    repo,
                    env=full_env,
                ).returncode,
                1,
            )

            # 2. SDLC_LIVE_RECEIPT_KEY_FILE wins over SDLC_LIVE_RECEIPT_KEY and cfg["secret_file"]
            self.assertEqual(
                _run([sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint"], repo, env=full_env).returncode,
                0,
            )
            self.assertEqual(
                _run([sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify"], repo, env=full_env).returncode,
                0,
            )
            self.assertEqual(
                _run(
                    [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify"],
                    repo,
                    env={"SDLC_LIVE_RECEIPT_KEY": env_inline_key},
                ).returncode,
                1,
            )

            # 3. SDLC_LIVE_RECEIPT_KEY wins over cfg["secret_file"]
            self.assertEqual(
                _run(
                    [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint"],
                    repo,
                    env={"SDLC_LIVE_RECEIPT_KEY": env_inline_key},
                ).returncode,
                0,
            )
            self.assertEqual(
                _run(
                    [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify"],
                    repo,
                    env={"SDLC_LIVE_RECEIPT_KEY": env_inline_key},
                ).returncode,
                0,
            )
            self.assertEqual(
                _run([sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify"], repo).returncode,
                1,
            )

            # 4. Short SDLC_LIVE_RECEIPT_KEY (< 16 bytes after strip) fails closed without falling back
            short_res = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify"],
                repo,
                env={"SDLC_LIVE_RECEIPT_KEY": "   too-short   "},
            )
            self.assertEqual(short_res.returncode, 1)
            self.assertIn("BLOCKED", short_res.stderr)

    def test_key_read_bytes_raw_and_ascii_hex_and_atomic_0600_creation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            repo = _init_repo(tmp)
            new_key = tmp / "new_keys" / "sub" / "minted.key"

            mint = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(new_key)],
                repo,
            )
            self.assertEqual(mint.returncode, 0, mint.stdout + mint.stderr)
            self.assertTrue(new_key.is_file())
            mode = stat.S_IMODE(os.stat(new_key, follow_symlinks=False).st_mode)
            self.assertEqual(mode, 0o600)
            key_text = new_key.read_text(encoding="ascii").strip()
            self.assertEqual(len(key_text), 64)
            int(key_text, 16)
            self.assertNotIn(key_text, mint.stdout + mint.stderr)

            # Raw non-UTF-8 32-byte key file works cleanly via read_bytes().strip()
            raw_bytes_key = bytes(range(0x80, 0xA0))
            raw_path = _write_key_file(tmp / "ext" / "raw.key", raw_bytes_key, 0o600)
            mint_raw = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(raw_path)],
                repo,
            )
            self.assertEqual(mint_raw.returncode, 0, mint_raw.stdout + mint_raw.stderr)
            verify_raw = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify", "--key-file", str(raw_path)],
                repo,
            )
            self.assertEqual(verify_raw.returncode, 0, verify_raw.stdout + verify_raw.stderr)

    def test_key_guards_reject_symlinks_tracked_worktree_and_permissive_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            repo = _init_repo(tmp)
            ext = tmp / "ext"
            ext.mkdir()

            real_ext_key = _write_key_file(ext / "real.key", b"test_only_key_material_000001\n", 0o600)
            ok_mint = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(real_ext_key)],
                repo,
            )
            self.assertEqual(ok_mint.returncode, 0, ok_mint.stdout + ok_mint.stderr)

            sym_key = ext / "sym.key"
            os.symlink(real_ext_key, sym_key)

            # 1. Symlink key file rejected on mint and verify (even when pointing to valid key)
            for flag in ("--mint", "--verify"):
                res = _run(
                    [sys.executable, str(SCRIPT), "--repo-root", str(repo), flag, "--key-file", str(sym_key)],
                    repo,
                )
                self.assertEqual(res.returncode, 1)
                self.assertIn("BLOCKED", res.stderr)
                self.assertIn("symlink", res.stderr.lower())

            # 2. Intermediate symlink inside repo rejected
            os.symlink(ext, repo / ".git" / "link_dir")
            nested_sym = repo / ".git" / "link_dir" / "real.key"
            res_nested = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(nested_sym)],
                repo,
            )
            self.assertEqual(res_nested.returncode, 1)
            self.assertIn("BLOCKED", res_nested.stderr)
            self.assertIn("symlink", res_nested.stderr.lower())

            # 3. Git-tracked key file rejected
            tracked_key = _write_key_file(repo / "tracked.key", b"test_only_key_material_000001\n", 0o600)
            _run(["git", "add", "tracked.key"], repo)
            res_tracked = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(tracked_key)],
                repo,
            )
            self.assertEqual(res_tracked.returncode, 1)
            self.assertIn("BLOCKED", res_tracked.stderr)
            self.assertIn("tracked", res_tracked.stderr.lower())

            # 4. Untracked key file inside repo worktree outside .git/ rejected
            worktree_key = _write_key_file(repo / "secrets" / "local.key", b"test_only_key_material_000001\n", 0o600)
            res_wt = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(worktree_key)],
                repo,
            )
            self.assertEqual(res_wt.returncode, 1)
            self.assertIn("BLOCKED", res_wt.stderr)
            self.assertIn("worktree", res_wt.stderr.lower())

            # 5. Permissive 0644 key rejected on mint and verify (even with matching key material)
            open_key = _write_key_file(ext / "open.key", b"test_only_key_material_000001\n", 0o644)
            for flag in ("--mint", "--verify"):
                res_perm = _run(
                    [sys.executable, str(SCRIPT), "--repo-root", str(repo), flag, "--key-file", str(open_key)],
                    repo,
                )
                self.assertEqual(res_perm.returncode, 1)
                self.assertIn("BLOCKED", res_perm.stderr)
                self.assertIn("0600", res_perm.stderr)

            # 6. Short (<16 bytes) existing key rejected
            short_key = _write_key_file(ext / "short.key", b"tiny\n", 0o600)
            res_short = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify", "--key-file", str(short_key)],
                repo,
            )
            self.assertEqual(res_short.returncode, 1)
            self.assertIn("BLOCKED", res_short.stderr)

    def test_external_key_under_macos_var_tmpdir_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            repo = _init_repo(tmp_path)
            ext_key = tmp_path / "external_var.key"
            # On macOS /var -> /private/var; keep candidate path unresolved so /var stays in prefix
            _write_key_file(ext_key, b"test_only_var_tmpdir_key_00005\n", 0o600)
            self.assertFalse(os.path.islink(ext_key))

            mint = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(ext_key)],
                repo,
            )
            self.assertEqual(mint.returncode, 0, mint.stdout + mint.stderr)
            verify = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--verify", "--key-file", str(ext_key)],
                repo,
            )
            self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

    def test_receipt_ttl_expiration_generated_at_fallback_and_clock_skew(self) -> None:
        mod = _load_receipt_module()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            repo = _init_repo(tmp)
            key_path = _write_key_file(tmp / "ext" / "ttl.key", b"test_only_ttl_key_material_006\n", 0o600)
            secret = key_path.read_bytes().strip()

            mint = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(key_path)],
                repo,
            )
            self.assertEqual(mint.returncode, 0, mint.stdout + mint.stderr)

            cfg = json.loads((repo / "live-suites.json").read_text(encoding="utf-8"))
            receipt_file = repo / ".playwright-mcp" / "live-verification-receipt.json"
            receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
            minted_dt = dt.datetime.strptime(receipt["minted_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
                tzinfo=dt.timezone.utc
            )

            def call_verify(now_dt: dt.datetime, max_age: object = 24) -> tuple[int, str]:
                buf = io.StringIO()
                with redirect_stdout(buf), redirect_stderr(buf):
                    rc = mod.verify_receipt(
                        repo,
                        cfg,
                        key_file=str(key_path),
                        max_age_hours=max_age,
                        now=now_dt,
                    )
                return rc, buf.getvalue()

            # 1. Fresh (+1h) passes
            rc, out = call_verify(minted_dt + dt.timedelta(hours=1), 24)
            self.assertEqual(rc, 0, out)

            # 2. Expired (+25h) fails
            rc, out = call_verify(minted_dt + dt.timedelta(hours=25), 24)
            self.assertEqual(rc, 1)
            self.assertIn("expired", out.lower())

            # 3. CLI --max-age-hours enforces TTL against backdated signed receipt
            backdated = dict(receipt)
            backdated["minted_at"] = (minted_dt - dt.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
            receipt_file.write_text(json.dumps(_sign_receipt_payload(backdated, secret), indent=2), encoding="utf-8")

            cli_ok = _run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--repo-root",
                    str(repo),
                    "--verify",
                    "--key-file",
                    str(key_path),
                    "--max-age-hours",
                    "4",
                ],
                repo,
            )
            self.assertEqual(cli_ok.returncode, 0, cli_ok.stdout + cli_ok.stderr)

            cli_exp = _run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--repo-root",
                    str(repo),
                    "--verify",
                    "--key-file",
                    str(key_path),
                    "--max-age-hours",
                    "2",
                ],
                repo,
            )
            self.assertEqual(cli_exp.returncode, 1)
            self.assertIn("expired", cli_exp.stderr.lower())

            # 4. Backwards fallback `generated_at` when `minted_at` absent
            gen_only = {k: v for k, v in receipt.items() if k != "minted_at"}
            gen_only["generated_at"] = minted_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            receipt_file.write_text(json.dumps(_sign_receipt_payload(gen_only, secret), indent=2), encoding="utf-8")
            rc_gen_ok, out_gen_ok = call_verify(minted_dt + dt.timedelta(hours=2), 24)
            self.assertEqual(rc_gen_ok, 0, out_gen_ok)
            rc_gen_exp, out_gen_exp = call_verify(minted_dt + dt.timedelta(hours=25), 24)
            self.assertEqual(rc_gen_exp, 1, out_gen_exp)

            # 5. Future clock skew: +120s allowed, +301s rejected
            receipt_file.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
            rc_skew_ok, out_skew_ok = call_verify(minted_dt - dt.timedelta(seconds=120), 24)
            self.assertEqual(rc_skew_ok, 0, out_skew_ok)
            rc_skew_bad, out_skew_bad = call_verify(minted_dt - dt.timedelta(seconds=301), 24)
            self.assertEqual(rc_skew_bad, 1)
            self.assertIn("300s", out_skew_bad)

            # 6. Timezone-naive and missing timestamps rejected
            naive = dict(receipt)
            naive["minted_at"] = "2026-12-06T00:00:00"
            receipt_file.write_text(json.dumps(_sign_receipt_payload(naive, secret), indent=2), encoding="utf-8")
            rc_naive, _ = call_verify(minted_dt, 24)
            self.assertEqual(rc_naive, 1)

            missing_ts = {k: v for k, v in receipt.items() if k != "minted_at"}
            receipt_file.write_text(json.dumps(_sign_receipt_payload(missing_ts, secret), indent=2), encoding="utf-8")
            rc_missing, _ = call_verify(minted_dt, 24)
            self.assertEqual(rc_missing, 1)

            # 7. Invalid max_age_hours fails closed
            receipt_file.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
            for bad_age in (0, -1, True, False, "24", float("nan"), float("inf")):
                rc_bad, _ = call_verify(minted_dt, bad_age)
                self.assertEqual(rc_bad, 1, f"Expected failure for max_age_hours={bad_age!r}")

    def test_per_suite_timeout_aborts_mint_without_writing_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            repo = _init_repo(tmp)
            key_path = _write_key_file(tmp / "ext" / "timeout.key", b"test_only_timeout_key_000007\n", 0o600)

            # First mint a clean baseline receipt to confirm a failed timed-out re-mint never overwrites it
            ok_mint = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(key_path)],
                repo,
            )
            self.assertEqual(ok_mint.returncode, 0, ok_mint.stdout + ok_mint.stderr)
            receipt_file = repo / ".playwright-mcp" / "live-verification-receipt.json"
            original_receipt = receipt_file.read_text(encoding="utf-8")

            # Configure hung suite with per-suite timeout_seconds
            cfg = json.loads((repo / "live-suites.json").read_text(encoding="utf-8"))
            cfg["suites"]["slow"] = {
                "description": "Hung suite",
                "command": [sys.executable, "-c", "import sys, time; print('partial out'); sys.stdout.flush(); time.sleep(5)"],
                "dependency_globs": ["src/**/*.py"],
                "required_for_ship": True,
                "timeout_seconds": 0.2,
            }
            (repo / "live-suites.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")

            t0 = time.monotonic()
            timed_out = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(key_path)],
                repo,
            )
            elapsed = time.monotonic() - t0
            self.assertEqual(timed_out.returncode, 1)
            self.assertLess(elapsed, 3.0)
            self.assertIn("slow", timed_out.stderr)
            self.assertIn("timed out", timed_out.stderr.lower())
            self.assertEqual(receipt_file.read_text(encoding="utf-8"), original_receipt)

            # CLI --suite-timeout overrides suite/default timeout and works on fresh repo with no receipt
            receipt_file.unlink()
            cfg["suites"]["slow"]["timeout_seconds"] = 30
            (repo / "live-suites.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
            cli_to = _run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--repo-root",
                    str(repo),
                    "--mint",
                    "--key-file",
                    str(key_path),
                    "--suite-timeout",
                    "0.2",
                ],
                repo,
            )
            self.assertEqual(cli_to.returncode, 1)
            self.assertIn("slow", cli_to.stderr)
            self.assertFalse(receipt_file.exists())

            # Invalid timeout_seconds fails closed
            cfg["suites"]["slow"]["timeout_seconds"] = 0
            (repo / "live-suites.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
            bad_to = _run(
                [sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint", "--key-file", str(key_path)],
                repo,
            )
            self.assertEqual(bad_to.returncode, 1)

    def test_agent_guard_fail_closed_ttl_and_safe_read_cmd(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = _init_repo(Path(tmpdir))
            (repo / "scripts").mkdir()
            (repo / "scripts" / "verify_live_receipt.py").write_text(
                SCRIPT.read_text(encoding="utf-8"), encoding="utf-8"
            )
            plan_path = repo / "docs" / "plans" / "2026-11-30-demo-phase-1.md"

            # 1. Invalid live_receipt_max_age_hours blocks commit, push, pr create, and ship
            for bad_val in (True, False, "24", 0, -5, None):
                (repo / "sdlc-guard.json").write_text(
                    json.dumps(
                        {
                            "enable_live_receipt_gate": True,
                            "live_receipt_path": ".playwright-mcp/live-verification-receipt.json",
                            "live_receipt_max_age_hours": bad_val,
                        }
                    ),
                    encoding="utf-8",
                )
                for cmd in ("git commit -m 'x'", "git push origin feat/demo", "gh pr create --title x"):
                    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})
                    res = _run(
                        [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(repo)],
                        repo,
                        stdin_text=payload,
                    )
                    self.assertEqual(res.returncode, 2, f"Expected block for {bad_val!r} on {cmd}")
                    self.assertIn("invalid live_receipt_max_age_hours", res.stderr)

                ship_payload = json.dumps(
                    {
                        "tool_name": "Edit",
                        "tool_input": {
                            "file_path": str(plan_path),
                            "old_string": "status: in-progress",
                            "new_string": "status: shipped",
                        },
                    }
                )
                res_ship = _run(
                    [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(repo)],
                    repo,
                    stdin_text=ship_payload,
                )
                self.assertEqual(res_ship.returncode, 2, f"Expected block for {bad_val!r} on ship")
                self.assertIn("invalid live_receipt_max_age_hours", res_ship.stderr)

            # 2. Valid live_receipt_max_age_hours is forwarded to verify_live_receipt.py --verify
            mint = _run([sys.executable, str(SCRIPT), "--repo-root", str(repo), "--mint"], repo)
            self.assertEqual(mint.returncode, 0, mint.stdout + mint.stderr)
            receipt_file = repo / ".playwright-mcp" / "live-verification-receipt.json"
            receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
            secret = (repo / ".git" / "sdlc-live-receipt.key").read_bytes().strip()
            two_hours_ago = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            receipt["minted_at"] = two_hours_ago
            receipt_file.write_text(json.dumps(_sign_receipt_payload(receipt, secret), indent=2), encoding="utf-8")

            # With 24h TTL -> allowed
            (repo / "sdlc-guard.json").write_text(
                json.dumps(
                    {
                        "enable_live_receipt_gate": True,
                        "live_receipt_path": ".playwright-mcp/live-verification-receipt.json",
                        "live_receipt_max_age_hours": 24,
                    }
                ),
                encoding="utf-8",
            )
            ship_payload = json.dumps(
                {
                    "tool_name": "Edit",
                    "tool_input": {
                        "file_path": str(plan_path),
                        "old_string": "status: in-progress",
                        "new_string": "status: shipped",
                    },
                }
            )
            ok_ship = _run(
                [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(repo)],
                repo,
                stdin_text=ship_payload,
            )
            self.assertEqual(ok_ship.returncode, 0, ok_ship.stderr)

            # With 1h TTL -> denied because 2h receipt expired
            (repo / "sdlc-guard.json").write_text(
                json.dumps(
                    {
                        "enable_live_receipt_gate": True,
                        "live_receipt_path": ".playwright-mcp/live-verification-receipt.json",
                        "live_receipt_max_age_hours": 1,
                    }
                ),
                encoding="utf-8",
            )
            exp_ship = _run(
                [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(repo)],
                repo,
                stdin_text=ship_payload,
            )
            self.assertEqual(exp_ship.returncode, 2)
            self.assertIn("expired", exp_ship.stderr.lower())

            # 3. _SAFE_RECEIPT_READ_CMD permits hardened diagnostic flags cleanly
            for safe_cmd in (
                "python3 scripts/verify_live_receipt.py --verify --max-age-hours 24 --key-file /tmp/ext.key",
                "/usr/bin/python3 scripts/verify_live_receipt.py --verify --max-age-hours 24 --plan docs/plans/x.md # live-verification-receipt.json",
            ):
                res_safe = _run(
                    [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(repo)],
                    repo,
                    stdin_text=json.dumps({"tool_name": "Bash", "tool_input": {"command": safe_cmd}}),
                )
                self.assertEqual(res_safe.returncode, 0, res_safe.stderr)

            # Shell injection / redirect tampering still denied
            tamper_cmd = "python3 scripts/verify_live_receipt.py --verify; echo '{}' > .playwright-mcp/live-verification-receipt.json"
            res_tamper = _run(
                [sys.executable, str(GUARD_SCRIPT), "--repo-root", str(repo)],
                repo,
                stdin_text=json.dumps({"tool_name": "Bash", "tool_input": {"command": tamper_cmd}}),
            )
            self.assertEqual(res_tamper.returncode, 2)


if __name__ == "__main__":
    unittest.main()
