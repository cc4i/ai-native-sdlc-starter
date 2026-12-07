#!/usr/bin/env python3
"""Read-only workspace health diagnostic for AI-Native SDLC repositories.

Runs 10 deterministic checks across Python version, git hooks, guard config,
stack toolchain, docs chain, docs index, agent surfaces, architecture
boundaries, bootstrap parity (starter-only), and optional companion plugins.

Pure Python 3.9+ stdlib; performs zero file writes and zero network calls.

Usage:
    python3 scripts/sdlc_doctor.py [--repo PATH] [--json] [--strict]

Exit codes:
    0  Healthy (fail == 0, and warn == 0 when --strict is set)
    1  One or more failed checks (or warnings when --strict is set)
    2  Invalid CLI usage or nonexistent --repo directory
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
from typing import Any, Sequence

_TOML_MODULE: Any = None
try:
    import tomllib as _tomllib_mod

    _TOML_MODULE = _tomllib_mod
except ImportError:
    _TOML_MODULE = None

SUPPORTED_STACKS = ("python", "typescript", "go", "rust", "polyglot", "generic")
_LANG_STACKS = ("python", "typescript", "go", "rust")

KNOWN_GUARD_BOOL_FLAGS = (
    "require_plan_before_code",
    "require_design_confirm",
    "block_self_promotion",
    "require_approval_stamp",
    "enable_stop_gate",
    "enforce_plan_file_boundary",
    "forbid_em_dash",
    "forbid_coauthored_by",
    "enable_feature_map_gate",
    "enable_affected_tests_gate",
    "enable_live_receipt_gate",
    "require_spec_mermaid",
    "require_spec_alternatives",
    "allow_inherited_root_stamps",
)

COMPANION_DIRS = (
    ".claude/",
    ".codex/",
    ".github/agents/",
    ".codegraph/",
    ".agents/",
)

_TOML_SECTION_RE = re.compile(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$")
_REQUIRES_PYTHON_RE = re.compile(
    r"""^\s*requires-python\s*=\s*(?:"([^"\\]*)"|'([^']*)')\s*(?:#.*)?$"""
)
_PEP440_FLOOR_RE = re.compile(r"\s*(?:>=|~=|==)\s*(\d+)\.(\d+)")


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    """Resolve repo root relative to this script's location."""
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


def discover_repo_root(cwd: pathlib.Path, script_file: str | pathlib.Path) -> pathlib.Path:
    """Walk upward from cwd to locate an SDLC/git repo root, falling back to script root."""
    resolved = cwd.resolve()
    ancestors = [resolved, *resolved.parents]
    for directory in ancestors:
        if (
            (directory / ".sdlc").is_dir()
            or (directory / "sdlc-guard.json").is_file()
            or (directory / ".git").exists()
        ):
            return directory
    for directory in ancestors:
        if (directory / "AGENTS.md").is_file() or (directory / "Makefile").is_file():
            return directory
    return _resolve_repo_root(script_file)


def _make_check(
    check_id: str,
    name: str,
    status: str,
    detail: str,
    remediation: str = "",
) -> dict[str, str]:
    return {
        "id": check_id,
        "name": name,
        "status": status,
        "detail": detail,
        "remediation": remediation,
    }


def _load_manifest(repo: pathlib.Path) -> dict[str, Any]:
    manifest_path = repo / ".sdlc" / "manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def detect_layout(repo: pathlib.Path, manifest: dict[str, Any]) -> str:
    """Return 'tidy' (.sdlc/) or 'legacy' (root scripts/ and sdlc-guard.json)."""
    manifest_layout = str(manifest.get("layout") or "").strip().lower()
    if manifest_layout in ("tidy", "legacy"):
        return manifest_layout
    if (
        (repo / ".sdlc" / "guard.json").is_file()
        or (repo / ".sdlc" / "scripts").is_dir()
        or (repo / ".sdlc").is_dir()
    ):
        return "tidy"
    if (
        (repo / "sdlc-guard.json").is_file()
        or (repo / "scripts").is_dir()
        or (repo / "REVIEW.md").is_file()
    ):
        return "legacy"
    return "tidy"


def _detect_manifest_stacks(repo: pathlib.Path) -> list[str]:
    stacks: list[str] = []
    if (
        (repo / "requirements.txt").is_file()
        or (repo / "pyproject.toml").is_file()
        or (repo / "Pipfile").is_file()
    ):
        stacks.append("python")
    if (repo / "package.json").is_file() or (repo / "tsconfig.json").is_file():
        stacks.append("typescript")
    if (repo / "go.mod").is_file():
        stacks.append("go")
    if (repo / "Cargo.toml").is_file():
        stacks.append("rust")
    return stacks


def detect_stack(repo: pathlib.Path, manifest: dict[str, Any]) -> str:
    """Resolve stack from .sdlc/manifest.json or repository language manifests."""
    manifest_stack = str(manifest.get("stack") or "").strip().lower()
    if manifest_stack in SUPPORTED_STACKS:
        return manifest_stack
    stacks = _detect_manifest_stacks(repo)
    if len(stacks) >= 2:
        return "polyglot"
    if len(stacks) == 1:
        return stacks[0]
    return "generic"


def _find_script(repo: pathlib.Path, self_dir: pathlib.Path, filename: str) -> pathlib.Path | None:
    for candidate in (
        repo / ".sdlc" / "scripts" / filename,
        repo / "scripts" / filename,
        self_dir / filename,
    ):
        if candidate.is_file():
            return candidate
    return None


def _run_readonly(cmd: Sequence[str], cwd: pathlib.Path) -> tuple[int, str]:
    """Execute a read-only subprocess without shell invocation or bytecode writes."""
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        list(cmd),
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    combined = "\n".join(part for part in (proc.stdout.strip(), proc.stderr.strip()) if part)
    return proc.returncode, combined


def _first_line(text: str, fallback: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return fallback


def _extract_requires_python(pyproject_path: pathlib.Path) -> str | None:
    try:
        text = pyproject_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    if _TOML_MODULE is not None:
        try:
            data = _TOML_MODULE.loads(text)
        except Exception:
            return None
        if isinstance(data, dict):
            project = data.get("project")
            if isinstance(project, dict):
                spec = project.get("requires-python")
                return str(spec).strip() if isinstance(spec, str) and spec.strip() else None
        return None

    in_project = False
    for raw in text.splitlines():
        sec = _TOML_SECTION_RE.match(raw)
        if sec:
            in_project = sec.group(1).strip() == "project"
            continue
        if in_project:
            match = _REQUIRES_PYTHON_RE.match(raw)
            if match:
                return (match.group(1) or match.group(2) or "").strip() or None
    return None


def _parse_python_floor(spec: str) -> tuple[int, int] | None:
    for clause in spec.split(","):
        match = _PEP440_FLOOR_RE.match(clause)
        if match:
            return int(match.group(1)), int(match.group(2))
    return None


def _check_python_version(repo: pathlib.Path) -> dict[str, str]:
    ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info < (3, 9):
        return _make_check(
            "python_version",
            "Python Version",
            "fail",
            f"Python {ver} is below minimum 3.9",
            "Install Python 3.9 or newer.",
        )
    pyproject = repo / "pyproject.toml"
    if pyproject.is_file():
        req_spec = _extract_requires_python(pyproject)
        floor = _parse_python_floor(req_spec) if req_spec else None
        if floor is not None and (sys.version_info.major, sys.version_info.minor) < floor:
            return _make_check(
                "python_version",
                "Python Version",
                "warn",
                f"Active Python {ver} is older than pyproject.toml requires-python ({req_spec})",
                f"Run with Python >= {floor[0]}.{floor[1]} (for example via uv run or .venv/bin/python).",
            )
    return _make_check("python_version", "Python Version", "pass", f"Python {ver} (>= 3.9)")


def _check_git_hooks(repo: pathlib.Path) -> dict[str, str]:
    if shutil.which("git") is None:
        return _make_check(
            "git_hooks",
            "Git Hooks",
            "warn",
            "git executable not found on PATH",
            "Install git and run 'make install-hooks'.",
        )
    rc_wt, out_wt = _run_readonly(["git", "rev-parse", "--is-inside-work-tree"], repo)
    if rc_wt != 0 or out_wt.strip() != "true":
        return _make_check(
            "git_hooks",
            "Git Hooks",
            "info",
            "Not inside a git work tree; hook check skipped",
        )
    hooks_dir = repo / ".githooks"
    if not hooks_dir.is_dir():
        return _make_check(
            "git_hooks",
            "Git Hooks",
            "info",
            "No .githooks/ directory present",
        )
    rc_cfg, hooks_path = _run_readonly(["git", "config", "--get", "core.hooksPath"], repo)
    configured = hooks_path.strip() if rc_cfg == 0 else ""
    if configured != ".githooks":
        return _make_check(
            "git_hooks",
            "Git Hooks",
            "warn",
            f"git core.hooksPath is '{configured or 'unset'}', expected '.githooks'",
            "Run 'make install-hooks' (or 'git config core.hooksPath .githooks').",
        )

    missing = [name for name in ("pre-commit", "pre-push") if not (hooks_dir / name).is_file()]
    if missing:
        return _make_check(
            "git_hooks",
            "Git Hooks",
            "warn",
            f"Missing hook script(s) in .githooks/: {', '.join(missing)}",
            "Run 'make init' or restore .githooks/pre-commit and .githooks/pre-push.",
        )
    non_exec = [
        name for name in ("pre-commit", "pre-push") if not os.access(hooks_dir / name, os.X_OK)
    ]
    if non_exec:
        return _make_check(
            "git_hooks",
            "Git Hooks",
            "warn",
            f"Non-executable hook script(s) in .githooks/: {', '.join(non_exec)}",
            "Run 'chmod +x .githooks/*' or 'make install-hooks'.",
        )
    return _make_check(
        "git_hooks",
        "Git Hooks",
        "pass",
        "core.hooksPath=.githooks and pre-commit/pre-push are executable",
    )


def _check_guard_config(repo: pathlib.Path) -> dict[str, str]:
    candidates = (repo / ".sdlc" / "guard.json", repo / "sdlc-guard.json")
    cfg_path = next((p for p in candidates if p.is_file()), None)
    if cfg_path is None:
        return _make_check(
            "guard_config",
            "Guard Config",
            "fail",
            "Missing .sdlc/guard.json and sdlc-guard.json",
            "Run bootstrap.sh or create .sdlc/guard.json / sdlc-guard.json.",
        )
    rel = cfg_path.relative_to(repo).as_posix()
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return _make_check(
            "guard_config",
            "Guard Config",
            "fail",
            f"{rel}: invalid JSON ({exc})",
            f"Fix JSON syntax in {rel}.",
        )
    if not isinstance(data, dict):
        return _make_check(
            "guard_config",
            "Guard Config",
            "fail",
            f"{rel}: top-level value must be a JSON object",
            f"Replace {rel} contents with a JSON object.",
        )
    code_prefixes = data.get("code_prefixes")
    if (
        not isinstance(code_prefixes, list)
        or not code_prefixes
        or not all(isinstance(item, str) and item.strip() for item in code_prefixes)
    ):
        return _make_check(
            "guard_config",
            "Guard Config",
            "fail",
            f"{rel}: 'code_prefixes' must be a non-empty list of strings",
            f"Set 'code_prefixes' in {rel} to a non-empty list of path strings.",
        )
    for flag in KNOWN_GUARD_BOOL_FLAGS:
        if flag in data and not isinstance(data[flag], bool):
            return _make_check(
                "guard_config",
                "Guard Config",
                "fail",
                f"{rel}: '{flag}' must be a boolean",
                f"Set '{flag}' to true or false in {rel}.",
            )
    if "docs_index_unspeced" in data and not _valid_docs_index_unspeced(data["docs_index_unspeced"]):
        return _make_check(
            "guard_config",
            "Guard Config",
            "fail",
            f"{rel}: 'docs_index_unspeced' must be a list of {{\"name\", \"path\"}} objects with non-empty strings",
            f"Fix 'docs_index_unspeced' entries in {rel}.",
        )
    return _make_check(
        "guard_config",
        "Guard Config",
        "pass",
        f"{rel} valid ({len(code_prefixes)} code_prefixes)",
    )


def _valid_docs_index_unspeced(raw: Any) -> bool:
    if not isinstance(raw, list):
        return False
    for item in raw:
        if not isinstance(item, dict):
            return False
        name = item.get("name")
        path = item.get("path")
        if (
            not isinstance(name, str)
            or not name.strip()
            or "\n" in name
            or "\r" in name
            or not isinstance(path, str)
            or not path.strip()
            or "\n" in path
            or "\r" in path
        ):
            return False
    return True


def _has_tool(repo: pathlib.Path, tool: str, *, check_venv: bool = False, check_node: bool = False) -> bool:
    if check_venv and (repo / ".venv" / "bin" / tool).is_file():
        return True
    if check_node and (repo / "node_modules" / ".bin" / tool).is_file():
        return True
    return shutil.which(tool) is not None


def _inspect_single_stack_toolchain(
    repo: pathlib.Path, stack: str
) -> tuple[bool, list[str], str]:
    manifest_exists = False
    missing_stack: list[str] = []
    hint = ""

    if stack == "python":
        manifest_exists = (
            (repo / "pyproject.toml").is_file()
            or (repo / "requirements.txt").is_file()
            or (repo / "Pipfile").is_file()
        )
        for tool in ("uv", "pytest", "ruff", "mypy"):
            if not _has_tool(repo, tool, check_venv=True):
                missing_stack.append(tool)
        hint = "Install uv and run 'uv sync --dev' to provide pytest, ruff, and mypy."
    elif stack == "typescript":
        manifest_exists = (repo / "package.json").is_file() or (repo / "tsconfig.json").is_file()
        if shutil.which("node") is None:
            missing_stack.append("node")
        if (repo / "pnpm-lock.yaml").is_file():
            if shutil.which("pnpm") is None:
                missing_stack.append("pnpm")
        elif shutil.which("pnpm") is None and shutil.which("npm") is None:
            missing_stack.append("npm/pnpm")
        if not _has_tool(repo, "tsc", check_node=True):
            missing_stack.append("tsc")
        hint = "Install Node.js/npm (or pnpm) and run 'npm install' / 'pnpm install'."
    elif stack == "go":
        manifest_exists = (repo / "go.mod").is_file()
        if shutil.which("go") is None:
            missing_stack.append("go")
        hint = "Install the Go toolchain (https://go.dev/dl/)."
    elif stack == "rust":
        manifest_exists = (repo / "Cargo.toml").is_file()
        if shutil.which("cargo") is None:
            missing_stack.append("cargo")
        hint = "Install Rust and Cargo via rustup (https://rustup.rs/)."

    return manifest_exists, missing_stack, hint


def _resolve_polyglot_stacks(
    repo: pathlib.Path, manifest: dict[str, Any] | None
) -> list[str]:
    manifest_stacks: list[str] = []
    raw = (manifest or {}).get("detected_stacks")
    if isinstance(raw, list):
        for item in raw:
            name = str(item or "").strip().lower()
            if name in _LANG_STACKS and name not in manifest_stacks:
                manifest_stacks.append(name)
    disk_stacks = _detect_manifest_stacks(repo)
    if not manifest_stacks:
        return disk_stacks
    combined = list(manifest_stacks)
    for name in disk_stacks:
        if name not in combined:
            combined.append(name)
    return combined


def _check_toolchain(
    repo: pathlib.Path, stack: str, manifest: dict[str, Any] | None = None
) -> dict[str, str]:
    core_missing = [tool for tool in ("git", "python3") if shutil.which(tool) is None]
    if core_missing:
        return _make_check(
            "toolchain",
            "Stack Toolchain",
            "fail",
            f"Missing core executable(s): {', '.join(core_missing)}",
            "Install git and python3 on PATH.",
        )

    if stack == "polyglot":
        active_stacks = _resolve_polyglot_stacks(repo, manifest)
        if not active_stacks:
            return _make_check(
                "toolchain",
                "Stack Toolchain",
                "info",
                "stack=polyglot (no language manifest yet): git and python3 available",
                "Add language manifests (pyproject.toml, package.json, go.mod, Cargo.toml).",
            )
        warn_parts: list[str] = []
        info_parts: list[str] = []
        hints: list[str] = []
        for sub_stack in active_stacks:
            manifest_exists, missing_sub, sub_hint = _inspect_single_stack_toolchain(
                repo, sub_stack
            )
            if missing_sub:
                part = f"{sub_stack} ({', '.join(missing_sub)})"
                if manifest_exists:
                    warn_parts.append(part)
                else:
                    info_parts.append(part)
                if sub_hint and sub_hint not in hints:
                    hints.append(sub_hint)
        if warn_parts:
            return _make_check(
                "toolchain",
                "Stack Toolchain",
                "warn",
                f"stack=polyglot: missing tool(s): {'; '.join(warn_parts)}",
                " ".join(hints),
            )
        if info_parts:
            return _make_check(
                "toolchain",
                "Stack Toolchain",
                "info",
                f"stack=polyglot (no language manifest yet for some stacks): missing optional tool(s): {'; '.join(info_parts)}",
                " ".join(hints),
            )
        return _make_check(
            "toolchain",
            "Stack Toolchain",
            "pass",
            f"stack=polyglot ({', '.join(active_stacks)}): git, python3, and stack tools available",
        )

    manifest_exists, missing_stack, hint = _inspect_single_stack_toolchain(repo, stack)

    if missing_stack:
        if manifest_exists:
            return _make_check(
                "toolchain",
                "Stack Toolchain",
                "warn",
                f"stack={stack}: missing tool(s): {', '.join(missing_stack)}",
                hint,
            )
        return _make_check(
            "toolchain",
            "Stack Toolchain",
            "info",
            f"stack={stack} (no language manifest yet); missing optional tool(s): {', '.join(missing_stack)}",
            hint,
        )
    return _make_check(
        "toolchain",
        "Stack Toolchain",
        "pass",
        f"stack={stack}: git, python3, and stack tools available",
    )


def _check_subprocess_gate(
    *,
    check_id: str,
    name: str,
    repo: pathlib.Path,
    self_dir: pathlib.Path,
    script_name: str,
    args: Sequence[str],
    remediation: str,
) -> dict[str, str]:
    script_path = _find_script(repo, self_dir, script_name)
    if script_path is None:
        return _make_check(
            check_id,
            name,
            "fail",
            f"{script_name} not found in .sdlc/scripts/ or scripts/",
            f"Restore {script_name} via bootstrap.sh --update.",
        )
    rc, output = _run_readonly([sys.executable, "-B", str(script_path), *args], repo)
    if rc == 0:
        return _make_check(check_id, name, "pass", _first_line(output, f"{script_name} passed"))
    return _make_check(
        check_id,
        name,
        "fail",
        _first_line(output, f"{script_name} exited {rc}"),
        remediation,
    )


def _check_boundaries(repo: pathlib.Path, self_dir: pathlib.Path) -> dict[str, str]:
    has_cfg = (repo / ".sdlc" / "boundaries.json").is_file() or (repo / "boundaries.json").is_file()
    if not has_cfg:
        return _make_check(
            "boundaries",
            "Architecture Boundaries",
            "info",
            "No .sdlc/boundaries.json or boundaries.json configured",
        )
    return _check_subprocess_gate(
        check_id="boundaries",
        name="Architecture Boundaries",
        repo=repo,
        self_dir=self_dir,
        script_name="check_boundaries.py",
        args=("--repo", str(repo), "--check"),
        remediation="Resolve forbidden import violations or update boundaries config.",
    )


def _check_bootstrap_parity(repo: pathlib.Path, self_dir: pathlib.Path) -> dict[str, str]:
    if not (repo / "scripts" / "bootstrap" / "embeds.json").is_file():
        return _make_check(
            "bootstrap_parity",
            "Bootstrap Parity",
            "info",
            "skipped in downstream repo",
        )
    return _check_subprocess_gate(
        check_id="bootstrap_parity",
        name="Bootstrap Parity",
        repo=repo,
        self_dir=self_dir,
        script_name="build_bootstrap.py",
        args=("--repo", str(repo), "--check"),
        remediation="Run 'python3 scripts/build_bootstrap.py build' to repack bootstrap.sh.",
    )


def _check_companion_plugins(repo: pathlib.Path) -> dict[str, str]:
    present: list[str] = []
    absent: list[str] = []
    for rel in COMPANION_DIRS:
        path = repo / rel.rstrip("/")
        if path.is_dir() or path.is_symlink():
            present.append(rel)
        else:
            absent.append(rel)
    present_text = ", ".join(present) if present else "none"
    absent_text = ", ".join(absent) if absent else "none"
    return _make_check(
        "companion_plugins",
        "Companion Plugins",
        "info",
        f"detected: {present_text}; optional absent: {absent_text}",
    )


def run_doctor(repo: pathlib.Path, *, strict: bool = False) -> tuple[dict[str, Any], int]:
    """Run all 10 read-only checks and return `(report_dict, exit_code)`."""
    resolved_repo = repo.resolve()
    self_dir = pathlib.Path(__file__).resolve().parent
    manifest = _load_manifest(resolved_repo)
    layout = detect_layout(resolved_repo, manifest)
    stack = detect_stack(resolved_repo, manifest)

    checks = [
        _check_python_version(resolved_repo),
        _check_git_hooks(resolved_repo),
        _check_guard_config(resolved_repo),
        _check_toolchain(resolved_repo, stack, manifest),
        _check_subprocess_gate(
            check_id="docs_chain",
            name="Docs Chain",
            repo=resolved_repo,
            self_dir=self_dir,
            script_name="check_docs_chain.py",
            args=("--repo", str(resolved_repo)),
            remediation="Fix docs chain errors reported by check_docs_chain.py.",
        ),
        _check_subprocess_gate(
            check_id="docs_index",
            name="Docs Index",
            repo=resolved_repo,
            self_dir=self_dir,
            script_name="generate_docs_index.py",
            args=("--repo", str(resolved_repo), "--check"),
            remediation="Run generate_docs_index.py to regenerate docs/INDEX.md.",
        ),
        _check_subprocess_gate(
            check_id="agent_surfaces",
            name="Agent Surfaces",
            repo=resolved_repo,
            self_dir=self_dir,
            script_name="agent_surfaces.py",
            args=("check", "--root", str(resolved_repo)),
            remediation="Run 'python3 scripts/agent_surfaces.py sync' to repair surfaces.",
        ),
        _check_boundaries(resolved_repo, self_dir),
        _check_bootstrap_parity(resolved_repo, self_dir),
        _check_companion_plugins(resolved_repo),
    ]

    summary = {
        "pass": sum(1 for c in checks if c["status"] == "pass"),
        "warn": sum(1 for c in checks if c["status"] == "warn"),
        "info": sum(1 for c in checks if c["status"] == "info"),
        "fail": sum(1 for c in checks if c["status"] == "fail"),
    }
    ok = summary["fail"] == 0 and (not strict or summary["warn"] == 0)
    exit_code = 0 if ok else 1
    report: dict[str, Any] = {
        "repo_root": str(resolved_repo),
        "layout": layout,
        "stack": stack,
        "ok": ok,
        "summary": summary,
        "checks": checks,
    }
    return report, exit_code


def _format_text(report: dict[str, Any]) -> str:
    lines = [
        f"SDLC Doctor: {report['repo_root']} (layout={report['layout']}, stack={report['stack']})",
        "",
    ]
    for chk in report["checks"]:
        tag = chk["status"].upper()
        lines.append(f"  [{tag:4s}] {chk['name']} ({chk['id']}): {chk['detail']}")
        if chk["remediation"]:
            lines.append(f"         -> {chk['remediation']}")
    summary = report["summary"]
    lines.append("")
    lines.append(
        f"Summary: pass={summary['pass']} warn={summary['warn']} "
        f"info={summary['info']} fail={summary['fail']} ok={report['ok']}"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only AI-Native SDLC workspace diagnostic.")
    parser.add_argument(
        "--repo",
        default=None,
        help="Repository root path (default: auto-discover upward from cwd)",
    )
    parser.add_argument("--json", action="store_true", help="Emit structured JSON diagnostics")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit 1 on warnings in addition to failures",
    )
    args = parser.parse_args(argv)

    if args.repo is not None:
        repo = pathlib.Path(args.repo).expanduser().resolve()
        if not repo.exists() or not repo.is_dir():
            print(
                f"sdlc-doctor: error: --repo path does not exist or is not a directory: {args.repo}",
                file=sys.stderr,
            )
            return 2
    else:
        repo = discover_repo_root(pathlib.Path.cwd(), __file__)

    report, exit_code = run_doctor(repo, strict=args.strict)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(_format_text(report))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
