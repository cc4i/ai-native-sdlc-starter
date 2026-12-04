#!/usr/bin/env python3
"""Opt-in cryptographic live verification receipt minter and verifier (schema_version: 2).

Reads suite definitions from `live-suites.json` (pure Python 3.14 stdlib):
- Computes deterministic per-suite `input_sha256` across `dependency_globs` so
  non-runtime edits (docs, plans, README) never invalidate fresh receipts, while
  runtime file edits immediately invalidate affected suites.
- Signs receipts with HMAC-SHA256 + per-mint cryptographic `nonce` using a secret
  stored outside the tracked tree (`.git/sdlc-live-receipt.key` or `SDLC_LIVE_RECEIPT_KEY`).
- Rejects `--allow-simulated-fallback` and `LIVE_ALLOW_SIMULATED_FALLBACK=1` with exit 2.

Exit codes:
  0  verified / minted cleanly (or opt-in config absent)
  1  verification or suite execution failed
  2  forbidden simulated-fallback flag/env or CLI misuse
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import hmac
import json
import os
import pathlib
import secrets
import subprocess
import sys
import time
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO_DEFAULT = _resolve_repo_root(__file__)
SCHEMA_VERSION = 2
SKIP_DIRS = frozenset({".git", ".venv", ".uv_cache", "__pycache__", "node_modules", ".pytest_cache"})
TRUTHY = frozenset({"1", "true", "yes", "on"})


def _reject_simulated_fallback(argv: list[str]) -> bool:
    if any(arg == "--allow-simulated-fallback" or arg.startswith("--allow-simulated-fallback=") for arg in argv):
        print(
            "verify-live-receipt: --allow-simulated-fallback is permanently forbidden (exit 2).",
            file=sys.stderr,
        )
        return True
    env_val = os.environ.get("LIVE_ALLOW_SIMULATED_FALLBACK", "").strip().lower()
    if env_val in TRUTHY:
        print(
            "verify-live-receipt: LIVE_ALLOW_SIMULATED_FALLBACK is permanently forbidden (exit 2).",
            file=sys.stderr,
        )
        return True
    return False


def _iter_repo_files(repo: pathlib.Path) -> list[str]:
    files: list[str] = []
    for root, dirs, names in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        root_path = pathlib.Path(root)
        for name in sorted(names):
            full = root_path / name
            if not full.is_file():
                continue
            rel = full.relative_to(repo).as_posix()
            files.append(rel)
    return files


def _matches_glob(rel_path: str, pattern: str) -> bool:
    if fnmatch.fnmatch(rel_path, pattern):
        return True
    # Handle `prefix/**/*.ext` when file sits directly under `prefix/`
    if "/**/" in pattern:
        collapsed = pattern.replace("/**/", "/")
        if fnmatch.fnmatch(rel_path, collapsed):
            return True
    return False


def compute_suite_input_sha256(repo: pathlib.Path, dependency_globs: list[str]) -> str:
    matched: list[str] = []
    for rel in _iter_repo_files(repo):
        if any(_matches_glob(rel, glob) for glob in dependency_globs):
            matched.append(rel)
    hasher = hashlib.sha256()
    for rel in sorted(set(matched)):
        data = (repo / rel).read_bytes()
        file_hash = hashlib.sha256(data).hexdigest()
        hasher.update(f"{rel}\0{file_hash}\n".encode("utf-8"))
    return hasher.hexdigest()


def _load_or_create_secret(repo: pathlib.Path, secret_rel: str, *, create: bool) -> bytes | None:
    env_secret = os.environ.get("SDLC_LIVE_RECEIPT_KEY", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    secret_path = repo / secret_rel
    if secret_path.is_file():
        raw = secret_path.read_text(encoding="utf-8").strip()
        return raw.encode("utf-8") if raw else None
    if not create:
        return None
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    generated = secrets.token_hex(32)
    secret_path.write_text(generated + "\n", encoding="utf-8")
    try:
        os.chmod(secret_path, 0o600)
    except OSError as exc:
        print(
            f"verify-live-receipt: warning: could not restrict permissions on {secret_path}: {exc}",
            file=sys.stderr,
        )
    return generated.encode("utf-8")


def _canonical_signable_payload(receipt: dict[str, Any]) -> bytes:
    unsigned = {k: v for k, v in receipt.items() if k != "hmac_sha256"}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_receipt(receipt: dict[str, Any], secret: bytes) -> str:
    return hmac.new(secret, _canonical_signable_payload(receipt), hashlib.sha256).hexdigest()


def _changed_files_in_repo(repo: pathlib.Path) -> set[str] | None:
    def run_git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)

    if run_git("rev-parse", "--is-inside-work-tree").returncode != 0:
        return None

    changed: set[str] = set()
    for base in ("origin/main", "main"):
        if run_git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}").returncode == 0:
            mb = run_git("merge-base", base, "HEAD").stdout.strip()
            if mb:
                diff_out = run_git("diff", "--name-only", f"{mb}..HEAD").stdout
                changed.update(line.strip() for line in diff_out.splitlines() if line.strip())
            break

    status_out = run_git("status", "--porcelain").stdout
    for line in status_out.splitlines():
        if len(line) >= 4:
            path = line[3:].strip()
            if " -> " in path:
                path = path.split(" -> ", 1)[1].strip()
            if path:
                changed.add(path)
    return changed


def _load_config(repo: pathlib.Path, config_rel: str) -> dict[str, Any] | None:
    cfg_path = repo / config_rel
    if not cfg_path.is_file():
        return None
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{config_rel} must contain a JSON object.")
    return data


def mint_receipt(
    repo: pathlib.Path,
    cfg: dict[str, Any],
    *,
    suite_filter: str | None = None,
) -> int:
    suites_cfg = cfg.get("suites") or {}
    if not isinstance(suites_cfg, dict) or not suites_cfg:
        print("verify-live-receipt: no suites defined in live-suites.json.", file=sys.stderr)
        return 1

    target_names = [suite_filter] if suite_filter else sorted(suites_cfg.keys())
    for name in target_names:
        if name not in suites_cfg:
            print(f"verify-live-receipt: unknown suite `{name}`.", file=sys.stderr)
            return 1

    receipt_rel = str(cfg.get("receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    secret_rel = str(cfg.get("secret_file") or ".git/sdlc-live-receipt.key")
    secret = _load_or_create_secret(repo, secret_rel, create=True)
    assert secret is not None

    receipt_path = repo / receipt_rel
    existing_suites: dict[str, Any] = {}
    if suite_filter and receipt_path.is_file():
        try:
            old = json.loads(receipt_path.read_text(encoding="utf-8"))
            if (
                isinstance(old, dict)
                and old.get("schema_version") == SCHEMA_VERSION
                and hmac.compare_digest(str(old.get("hmac_sha256") or ""), sign_receipt(old, secret))
                and isinstance(old.get("suites"), dict)
            ):
                existing_suites = dict(old["suites"])
        except (OSError, json.JSONDecodeError):
            existing_suites = {}

    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for name in target_names:
        spec = suites_cfg[name]
        cmd = spec.get("command")
        globs = list(spec.get("dependency_globs") or [])
        if not isinstance(cmd, list) or not cmd:
            print(f"verify-live-receipt: suite `{name}` has no valid command list.", file=sys.stderr)
            return 1
        start = time.monotonic()
        done = subprocess.run([str(c) for c in cmd], cwd=repo, capture_output=True, text=True)
        duration_ms = int((time.monotonic() - start) * 1000)
        if done.returncode != 0:
            print(
                f"verify-live-receipt: suite `{name}` FAILED (exit {done.returncode}).\n"
                f"{(done.stdout + done.stderr)[-1500:]}",
                file=sys.stderr,
            )
            return 1
        existing_suites[name] = {
            "status": "passed",
            "input_sha256": compute_suite_input_sha256(repo, globs),
            "dependency_globs": globs,
            "command": [str(c) for c in cmd],
            "duration_ms": duration_ms,
            "verified_at": now_iso,
        }

    receipt: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "minted_at": now_iso,
        "nonce": secrets.token_hex(16),
        "suites": existing_suites,
    }
    receipt["hmac_sha256"] = sign_receipt(receipt, secret)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        f"verify-live-receipt: minted {receipt_rel} for suite(s): {', '.join(target_names)} "
        f"(schema_version={SCHEMA_VERSION})"
    )
    return 0


def verify_receipt(
    repo: pathlib.Path,
    cfg: dict[str, Any],
    *,
    for_pr: bool = False,
    for_ship: bool = False,
    plan: str | None = None,
) -> int:
    _ = plan
    suites_cfg = cfg.get("suites") or {}
    if not isinstance(suites_cfg, dict) or not suites_cfg:
        return 0

    required_suites: list[str] = []
    if for_pr and not for_ship:
        changed = _changed_files_in_repo(repo)
        if changed is None:
            required_suites = sorted(suites_cfg.keys())
        else:
            for name, spec in sorted(suites_cfg.items()):
                globs = list(spec.get("dependency_globs") or [])
                if any(
                    _matches_glob(rel, glob) for rel in changed for glob in globs
                ):
                    required_suites.append(name)
        if not required_suites:
            print("verify-live-receipt: no live suite dependencies touched in diff; skipped.")
            return 0
    else:
        for name, spec in sorted(suites_cfg.items()):
            if spec.get("required_for_ship", True):
                required_suites.append(name)

    if not required_suites:
        return 0

    receipt_rel = str(cfg.get("receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    secret_rel = str(cfg.get("secret_file") or ".git/sdlc-live-receipt.key")
    receipt_path = repo / receipt_rel

    if not receipt_path.is_file():
        print(
            f"verify-live-receipt: missing `{receipt_rel}` for required suite(s): "
            f"{', '.join(required_suites)}. Run `python3 scripts/verify_live_receipt.py --mint`.",
            file=sys.stderr,
        )
        return 1

    secret = _load_or_create_secret(repo, secret_rel, create=False)
    if secret is None:
        print(
            f"verify-live-receipt: missing HMAC signing key `{secret_rel}`; "
            "re-mint receipt via `python3 scripts/verify_live_receipt.py --mint`.",
            file=sys.stderr,
        )
        return 1

    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"verify-live-receipt: invalid JSON in `{receipt_rel}`: {exc}", file=sys.stderr)
        return 1

    if not isinstance(receipt, dict) or receipt.get("schema_version") != SCHEMA_VERSION:
        print(
            f"verify-live-receipt: expected schema_version={SCHEMA_VERSION} in `{receipt_rel}`.",
            file=sys.stderr,
        )
        return 1

    expected_hmac = sign_receipt(receipt, secret)
    actual_hmac = str(receipt.get("hmac_sha256") or "")
    if not actual_hmac or not hmac.compare_digest(actual_hmac, expected_hmac):
        print(
            f"verify-live-receipt: HMAC signature mismatch in `{receipt_rel}` "
            "(receipt was forged or edited outside verify_live_receipt.py).",
            file=sys.stderr,
        )
        return 1

    suites_data = receipt.get("suites") or {}
    errors: list[str] = []
    for name in required_suites:
        entry = suites_data.get(name)
        if not isinstance(entry, dict) or entry.get("status") != "passed":
            errors.append(f"suite `{name}` has no passing receipt entry")
            continue
        globs = list((suites_cfg[name] or {}).get("dependency_globs") or [])
        current_sha = compute_suite_input_sha256(repo, globs)
        recorded_sha = str(entry.get("input_sha256") or "")
        if recorded_sha != current_sha:
            errors.append(
                f"suite `{name}` stale: input_sha256 changed "
                f"({recorded_sha[:12]} != {current_sha[:12]})"
            )

    if errors:
        print("verify-live-receipt: verification FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"verify-live-receipt: verified {len(required_suites)} suite(s) "
        f"({', '.join(required_suites)}) via HMAC-SHA256 + input_sha256"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if _reject_simulated_fallback(raw_argv):
        return 2

    parser = argparse.ArgumentParser(
        description="Mint or verify cryptographic live verification receipts (schema_version: 2)."
    )
    parser.add_argument("--repo-root", default=str(REPO_DEFAULT), help="Repository root directory")
    parser.add_argument("--config", default=None, help="Suite config relative path")
    parser.add_argument("--mint", action="store_true", help="Run suites and mint signed receipt")
    parser.add_argument("--verify", action="store_true", help="Verify signed receipt freshness")
    parser.add_argument("--suite", default=None, help="Specific suite name for --mint")
    parser.add_argument("--for-pr", action="store_true", help="Verify suites touched by branch diff")
    parser.add_argument("--for-ship", action="store_true", help="Verify all ship-required suites")
    parser.add_argument("--plan", default=None, help="Plan path being marked shipped (informational)")
    args = parser.parse_args(raw_argv)

    repo = pathlib.Path(args.repo_root).resolve()
    if args.config:
        config_rel = args.config
    elif (repo / ".sdlc" / "live-suites.json").is_file():
        config_rel = ".sdlc/live-suites.json"
    else:
        config_rel = "live-suites.json"
    cfg = _load_config(repo, config_rel)
    if cfg is None:
        if args.mint:
            print(
                f"verify-live-receipt: `{config_rel}` not found in {repo}. "
                "Copy docs/templates/live-suites.template.json to .sdlc/live-suites.json (or live-suites.json) first.",
                file=sys.stderr,
            )
            return 1
        print(f"verify-live-receipt: `{config_rel}` not configured (opt-in disabled).")
        return 0

    if args.mint:
        return mint_receipt(repo, cfg, suite_filter=args.suite)
    return verify_receipt(repo, cfg, for_pr=args.for_pr, for_ship=args.for_ship, plan=args.plan)


if __name__ == "__main__":
    sys.exit(main())
