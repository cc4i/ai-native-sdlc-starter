"""Atomic ``.sdlc/manifest.json`` reader, component resolver, and writer."""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import tempfile
from typing import Any, Sequence

from .constants import USER_OWNED_SET, VALID_COMPONENTS, resolve_bootstrap_version
from .corpus import sha256_bytes


def read_manifest(root: pathlib.Path) -> dict[str, Any] | None:
    """Read and validate ``.sdlc/manifest.json`` if present, else return ``None``."""
    manifest_path = root / ".sdlc" / "manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        return None
    try:
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(loaded, dict):
        return None
    return loaded


def resolve_manifest_components(
    manifest: dict[str, Any] | None, *, with_ci: bool | None = None
) -> list[str]:
    """Resolve active component names from ``manifest``, honoring ``with_ci`` override."""
    valid_set = set(VALID_COMPONENTS)
    resolved: list[str]
    raw_comps = manifest.get("components") if manifest is not None else None
    if isinstance(raw_comps, list) and raw_comps:
        ordered = [c for c in VALID_COMPONENTS if c in raw_comps and c in valid_set]
        resolved = ordered or ["baseline", "surfaces", "gates"]
    else:
        eff_ci = (
            with_ci
            if with_ci is not None
            else (manifest.get("with_ci") is not False if manifest is not None else True)
        )
        resolved = ["baseline", "surfaces", "gates"]
        if eff_ci:
            resolved.append("ci")

    if with_ci is True and "ci" not in resolved:
        resolved.append("ci")
    elif with_ci is False and "ci" in resolved:
        resolved = [c for c in resolved if c != "ci"]
    return resolved


def is_tracked_sdlc_path(rel: str, *, layout: str) -> bool:
    """Return True if ``rel`` is a managed or user-owned SDLC path tracked in ``manifest.json``."""
    if rel in USER_OWNED_SET:
        return True
    scripts_prefix = ".sdlc/scripts/" if layout == "tidy" else "scripts/"
    if rel.startswith(scripts_prefix):
        return True
    for prefix in (
        ".githooks/",
        "docs/templates/",
        ".agents/skills/",
        ".agents/agents/",
        ".codex/agents/",
        ".github/agents/",
        ".github/workflows/",
    ):
        if rel.startswith(prefix):
            return True
    return rel in (
        "docs/intent/README.md",
        "docs/specs/README.md",
        "docs/plans/README.md",
        "docs/references/companion-plugins.md",
        "evals/README.md",
        "evals/run_evals.py",
        "evals/eval-config.json",
        "evals/manifest.json",
    )


def collect_tracked_files(
    root: pathlib.Path, *, layout: str
) -> dict[str, dict[str, str]]:
    """Collect sorted SHA-256 digests and symlink metadata for tracked SDLC files under ``root``."""
    resolved = root.resolve()
    files_map: dict[str, dict[str, str]] = {}
    for dirpath, dirnames, filenames in os.walk(resolved, followlinks=False):
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in {".git", ".backup", "__pycache__", ".venv", ".uv_cache"}
        )
        dp = pathlib.Path(dirpath)
        for d in list(dirnames):
            cand = dp / d
            if cand.is_symlink():
                rel = cand.relative_to(resolved).as_posix()
                if rel in (".claude/skills", ".claude/agents"):
                    files_map[rel] = {
                        "ownership": "managed",
                        "symlink_target": os.readlink(cand),
                    }
                dirnames.remove(d)
        for fname in sorted(filenames):
            fpath = dp / fname
            rel = fpath.relative_to(resolved).as_posix()
            if rel in {".sdlc/manifest.json", "docs/INDEX.md"}:
                continue
            if not is_tracked_sdlc_path(rel, layout=layout):
                continue
            ownership = "user-owned" if rel in USER_OWNED_SET else "managed"
            if fpath.is_symlink():
                files_map[rel] = {
                    "ownership": ownership,
                    "symlink_target": os.readlink(fpath),
                }
            else:
                files_map[rel] = {
                    "sha256": sha256_bytes(fpath.read_bytes()),
                    "ownership": ownership,
                }
    return dict(sorted(files_map.items()))


def build_manifest_dict(
    *,
    root: pathlib.Path,
    layout: str,
    version: str | None = None,
    project_name: str,
    stack: str,
    detected_stacks: Sequence[str] | None = None,
    components: Sequence[str] | None = None,
    with_live_gate: bool,
    with_eval_integrity: bool,
    with_ci: bool,
    tools: Sequence[str],
    files_map: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Construct a schema v1 ``.sdlc/manifest.json`` payload."""
    version = version or resolve_bootstrap_version()
    resolved_files = (
        dict(sorted(files_map.items()))
        if files_map is not None
        else collect_tracked_files(root, layout=layout)
    )
    if detected_stacks is not None:
        eff_detected = list(detected_stacks)
    elif stack in ("python", "typescript", "go", "rust"):
        eff_detected = [stack]
    else:
        eff_detected = []

    if components is not None:
        eff_components = [c for c in VALID_COMPONENTS if c in components]
    else:
        eff_components = ["baseline", "surfaces", "gates"]
        if with_ci:
            eff_components.append("ci")

    manifest: dict[str, Any] = {
        "schema_version": 1,
        "layout": layout,
        "bootstrap_version": version,
        "project_name": project_name,
        "stack": stack,
        "detected_stacks": eff_detected,
        "components": eff_components,
        "with_live_gate": with_live_gate,
        "with_eval_integrity": with_eval_integrity,
        "with_ci": with_ci,
        "tools": list(tools),
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": resolved_files,
    }
    return manifest


def write_manifest_atomic(manifest_path: pathlib.Path, manifest_obj: dict[str, Any]) -> None:
    """Atomically serialize ``manifest_obj`` to ``manifest_path``."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(manifest_obj, indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(prefix=".manifest.", dir=str(manifest_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, manifest_path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def write_manifest(
    root: pathlib.Path,
    *,
    layout: str,
    version: str | None = None,
    project_name: str,
    stack: str,
    detected_stacks: Sequence[str] | None = None,
    components: Sequence[str] | None = None,
    with_live_gate: bool,
    with_eval_integrity: bool,
    with_ci: bool,
    tools: Sequence[str],
    files_map: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build and atomically write ``.sdlc/manifest.json`` under ``root``."""
    resolved = root.resolve()
    version = version or resolve_bootstrap_version()
    data = build_manifest_dict(
        root=resolved,
        layout=layout,
        version=version,
        project_name=project_name,
        stack=stack,
        detected_stacks=detected_stacks,
        components=components,
        with_live_gate=with_live_gate,
        with_eval_integrity=with_eval_integrity,
        with_ci=with_ci,
        tools=tools,
        files_map=files_map,
    )
    write_manifest_atomic(resolved / ".sdlc" / "manifest.json", data)
    return data
