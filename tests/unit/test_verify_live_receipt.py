"""Unit tests for opt-in cryptographic live verification receipt gate (Tier 3)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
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


if __name__ == "__main__":
    unittest.main()
