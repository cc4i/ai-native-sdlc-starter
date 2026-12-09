"""Packed asset extraction, layout token substitution, backup, and safe file emission."""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile
from typing import Any, Sequence

from .constants import (
    CATALOG_SKILLS,
    DEFAULT_CODE_PREFIXES,
    EMBED_COMPONENT,
    LAYOUT_PATHS,
    LAYOUT_TOKEN_VALUES,
    VALID_COMPONENTS,
)
from .plugins import companion_markdown

_AGENTS_IGNORE_RE = re.compile(r"^\s*/?\.agents(?:/(?:\*{1,2})?)?\s*(?:#.*)?$")
_AGENTS_NEGATIONS = (
    "!.agents/skills/",
    "!.agents/agents/",
    "!.agents/hooks.json",
)
_CLAUDE_NEGATION_SLASH_RE = re.compile(r"^(\s*!\.claude/(?:skills|agents))/+(\s*(?:#.*)?)$")


@dataclasses.dataclass
class EnsureAgentsResult:
    changed: bool
    backed_up: bool
    still_ignored: bool
    aborted: bool
    messages: list[str]
    manual_migrations: list[tuple[str, str]]
    advisories: list[str]


@dataclasses.dataclass(frozen=True)
class WriteSafetyResult:
    safe: bool
    reason: str
    detail: str
    collision_path: str | None = None


@dataclasses.dataclass
class EmitReport:
    written: list[str]
    skipped: list[tuple[str, str]]
    manual_migrations: list[tuple[str, str]]
    advisories: list[str]
    created_dirs: list[str]


def _safe_rel(rel: str) -> bool:
    if not rel or rel.startswith("/") or "\\" in rel:
        return False
    return ".." not in rel.split("/")


def _find_payload_archive_or_dir(
    payload_source: pathlib.Path | None = None,
) -> tuple[pathlib.Path | None, pathlib.Path | None]:
    """Return ``(zip_path, dir_path)`` for packed payload lookup."""
    if payload_source is not None:
        if payload_source.is_file() and zipfile.is_zipfile(payload_source):
            return payload_source, None
        if payload_source.is_dir():
            return None, payload_source
        return None, None
    here = pathlib.Path(__file__).resolve()
    for parent in here.parents:
        if parent.is_file() and zipfile.is_zipfile(parent):
            return parent, None
        if (parent / "payload" / "embeds.json").is_file():
            return None, parent
        if (parent / "embeds.json").is_file() and (parent.parent.parent / "scripts").is_dir():
            return None, parent.parent.parent
    return None, None


def load_embeds_payload(payload_source: pathlib.Path | None = None) -> list[dict[str, Any]]:
    """Load the embed descriptor list from the packed zipapp or repository source tree."""
    zip_path, dir_path = _find_payload_archive_or_dir(payload_source)
    if zip_path is not None:
        with zipfile.ZipFile(zip_path, "r") as zf:
            data = json.loads(zf.read("payload/embeds.json").decode("utf-8"))
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("embeds"), list):
            return list(data["embeds"])
        return []
    if dir_path is not None:
        for cand in (dir_path / "payload" / "embeds.json", dir_path / "scripts" / "bootstrap" / "embeds.json"):
            if cand.is_file():
                data = json.loads(cand.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data
                if isinstance(data, dict) and isinstance(data.get("embeds"), list):
                    return list(data["embeds"])
    return []


def read_packed_file(
    entry: dict[str, Any], payload_source: pathlib.Path | None = None
) -> bytes:
    """Read pre-tokenized bytes for ``entry`` from packed zipapp or source tree."""
    zip_path, dir_path = _find_payload_archive_or_dir(payload_source)
    entry_id = str(entry["id"])
    if zip_path is not None:
        with zipfile.ZipFile(zip_path, "r") as zf:
            return zf.read(f"payload/files/{entry_id}")
    if dir_path is not None:
        packed_file = dir_path / "payload" / "files" / entry_id
        if packed_file.is_file():
            return packed_file.read_bytes()
        source_rel = entry.get("source")
        if isinstance(source_rel, str):
            text = (dir_path / source_rel).read_text(encoding="utf-8")
            if entry.get("mode") == "tokenized":
                for src, dst in entry.get("tokens", ()):
                    text = text.replace(src, dst)
            return text.encode("utf-8")
    raise FileNotFoundError(f"Packed payload file not found for embed '{entry_id}'")


def resolve_target_path(target_expr: str, layout: str) -> str:
    """Resolve ``${...}`` layout variables in an embed target expression and validate safety."""
    paths = LAYOUT_PATHS[layout]
    rel = target_expr.strip()
    if len(rel) >= 2 and rel[0] == rel[-1] and rel[0] in ("'", '"'):
        rel = rel[1:-1]
    var_map = {
        "${SDLC_SCRIPTS_REL}": paths["scripts_dir"],
        "${GUARD_CFG_REL}": paths["guard"],
        "${SURFACE_CFG_REL}": paths["surface"],
        "${BOUNDARIES_CFG_REL}": paths["boundaries"],
        "${BANDS_CFG_REL}": paths["bands"],
        "${LIVE_SUITES_CFG_REL}": paths["live_suites"],
        "${REVIEW_REL}": paths["review"],
    }
    for var, val in var_map.items():
        rel = rel.replace(var, val)
    if not _safe_rel(rel):
        raise ValueError(f"Unsafe resolved target path: {rel!r}")
    return rel


def build_layout_replacements(
    *,
    layout: str,
    project_name: str,
    stack: str,
    date_today: str | None = None,
) -> dict[str, str]:
    """Return layout token replacement mapping for tokenized/template assets."""
    today = date_today or dt.date.today().isoformat()
    reps = dict(LAYOUT_TOKEN_VALUES[layout])
    reps["@PROJECT_NAME@"] = project_name
    reps["@STACK@"] = stack
    reps["@DATE_TODAY@"] = today
    return reps


def render_embed_bytes(
    raw_bytes: bytes,
    *,
    replacements: dict[str, str],
    companion_block: str = "",
) -> bytes:
    """Substitute layout/project tokens in ``raw_bytes`` if valid UTF-8 text."""
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return raw_bytes
    updated = text
    for token, value in replacements.items():
        if token in updated:
            updated = updated.replace(token, value)
    if "@COMPANION_PLUGINS@" in updated:
        updated = updated.replace("@COMPANION_PLUGINS@", companion_block.rstrip("\n"))
    if updated == text:
        return raw_bytes
    return updated.encode("utf-8")


def _default_backup_root(target_root: pathlib.Path) -> pathlib.Path:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return target_root / ".sdlc" / ".backup" / stamp


def backup_file(
    target_root: pathlib.Path,
    rel: str,
    backup_root: pathlib.Path,
    backed_up: set[str] | None = None,
) -> pathlib.Path | None:
    """Back up an existing file, directory, or symlink under ``backup_root`` before mutation."""
    if not _safe_rel(rel):
        return None
    if backed_up is not None and rel in backed_up:
        return backup_root / rel
    src = target_root / rel
    if not (src.exists() or src.is_symlink()):
        return None
    dst = backup_root / rel
    if dst.exists() or dst.is_symlink():
        if backed_up is not None:
            backed_up.add(rel)
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink():
        sym_dst = dst.with_name(dst.name + ".symlink")
        sym_dst.write_text(os.readlink(src) + "\n", encoding="utf-8")
        if backed_up is not None:
            backed_up.add(rel)
        return sym_dst
    if src.is_dir():
        shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
    elif src.is_file():
        shutil.copy2(src, dst)
    if backed_up is not None:
        backed_up.add(rel)
    return dst


def check_write_safety(
    target_root: pathlib.Path,
    rel: str,
    *,
    force: bool = False,
    virtual_removed: set[str] | frozenset[str] = frozenset(),
) -> WriteSafetyResult:
    """Verify ``rel`` under ``target_root`` does not traverse symlinks or collide on case-insensitive FS."""
    if not _safe_rel(rel):
        return WriteSafetyResult(
            safe=False,
            reason="invalid-path",
            detail=f"unsafe target path '{rel}'",
        )
    parts = rel.split("/")
    cur = target_root
    for idx, part in enumerate(parts):
        is_leaf = idx == len(parts) - 1
        cur_rel = "/".join(parts[: idx + 1])
        if cur.exists() or cur.is_symlink():
            if not cur.is_dir() or cur.is_symlink():
                return WriteSafetyResult(
                    safe=False,
                    reason="symlink",
                    detail=f"parent component '{cur.relative_to(target_root).as_posix()}' is not a physical directory",
                )
            try:
                entries = os.listdir(cur)
            except OSError:
                entries = []
            for existing in entries:
                if existing.lower() == part.lower() and existing != part:
                    collision_rel = (
                        cur.relative_to(target_root).as_posix() + "/" + existing
                        if cur != target_root
                        else existing
                    )
                    if not (is_leaf and force):
                        return WriteSafetyResult(
                            safe=False,
                            reason="case-collision",
                            detail=(
                                f"case-collision with existing '{collision_rel}' "
                                f"when targeting '{rel}'"
                            ),
                            collision_path=collision_rel,
                        )
        cur = cur / part
        if cur_rel in virtual_removed:
            return WriteSafetyResult(safe=True, reason="ok", detail="")
        if cur.is_symlink():
            if is_leaf and force:
                continue
            return WriteSafetyResult(
                safe=False,
                reason="symlink",
                detail=f"target path '{rel}' is a symlink (-> {os.readlink(cur)})",
                collision_path=rel,
            )
        if not is_leaf and cur.exists() and not cur.is_dir():
            return WriteSafetyResult(
                safe=False,
                reason="non-directory",
                detail=f"parent '{cur.relative_to(target_root).as_posix()}' is a regular file",
            )
    return WriteSafetyResult(safe=True, reason="ok", detail="")


def safe_write_bytes(
    target_root: pathlib.Path,
    rel: str,
    data: bytes,
    *,
    force: bool = False,
    backup_root: pathlib.Path | None = None,
    backed_up: set[str] | None = None,
    executable: bool = False,
) -> WriteSafetyResult:
    """Safely write ``data`` to ``target_root / rel`` with symlink, case-collision, and backup guards."""
    safety = check_write_safety(target_root, rel, force=force)
    if not safety.safe:
        return safety
    dst = target_root / rel
    effective_backup = backup_root or _default_backup_root(target_root)

    if dst.is_symlink():
        if not force:
            return WriteSafetyResult(
                safe=False,
                reason="symlink",
                detail=f"refusing to overwrite symlink '{rel}' without --force",
                collision_path=rel,
            )
        backup_file(target_root, rel, effective_backup, backed_up)
        dst.unlink()
    elif safety.collision_path and force:
        backup_file(target_root, safety.collision_path, effective_backup, backed_up)
        coll_path = target_root / safety.collision_path
        if coll_path.is_symlink() or coll_path.is_file():
            coll_path.unlink()
    elif dst.is_file():
        backup_file(target_root, rel, effective_backup, backed_up)

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    if executable:
        dst.chmod(0o755)
    return safety


def _rewrite_gitignore_for_agents(text: str) -> tuple[str, bool]:
    lines = text.splitlines()
    trailing_nl = text.endswith("\n")
    in_claude = any(ln.strip() == ".claude/*" for ln in lines)

    new_lines: list[str] = []
    inserted_agents_block = False
    changed = False
    skip_negations = set(_AGENTS_NEGATIONS)
    has_agents_rule = any(_AGENTS_IGNORE_RE.match(ln) for ln in lines)

    for line in lines:
        stripped = line.strip()
        if _AGENTS_IGNORE_RE.match(line):
            if not inserted_agents_block:
                new_lines.extend([".agents/*", *_AGENTS_NEGATIONS])
                inserted_agents_block = True
            if stripped != ".agents/*":
                changed = True
            continue
        if has_agents_rule and stripped in skip_negations:
            continue
        if in_claude:
            m_claude = _CLAUDE_NEGATION_SLASH_RE.match(line)
            if m_claude:
                normalized = f"{m_claude.group(1)}{m_claude.group(2)}".rstrip()
                if normalized != line:
                    changed = True
                new_lines.append(normalized)
                continue
        new_lines.append(line)

    out_text = "\n".join(new_lines) + ("\n" if (trailing_nl or new_lines) else "")
    if out_text != text:
        changed = True
    return out_text, changed


def ensure_agents_unignored(
    repo: pathlib.Path,
    *,
    dry_run: bool = False,
    backup_root: pathlib.Path | None = None,
    backed_up: set[str] | None = None,
) -> EnsureAgentsResult:
    """Protect ``.agents/{skills,agents,hooks.json}`` and ``.claude/*`` negations in ``.gitignore``."""
    messages: list[str] = []
    manual_migrations: list[tuple[str, str]] = []
    advisories: list[str] = []
    gi_path = repo / ".gitignore"
    changed = False
    backed_up_flag = False

    if gi_path.is_file() and not gi_path.is_symlink():
        original = gi_path.read_text(encoding="utf-8", errors="ignore")
        updated, changed = _rewrite_gitignore_for_agents(original)
        if changed:
            if dry_run:
                messages.append("  [REWRITE] .gitignore (un-ignore .agents/skills/, .agents/agents/, .agents/hooks.json)")
            else:
                effective_backup = backup_root or _default_backup_root(repo)
                if backup_file(repo, ".gitignore", effective_backup, backed_up) is not None:
                    backed_up_flag = True
                gi_path.write_text(updated, encoding="utf-8")
                messages.append("  [REWRITE] .gitignore (un-ignored .agents/skills/, .agents/agents/, .agents/hooks.json)")

    still_ignored = False
    aborted = False
    if (repo / ".git").exists() and shutil.which("git") is not None:
        probes = (".agents/skills/", ".agents/agents/")
        if dry_run:
            for probe in probes:
                chk = subprocess.run(
                    ["git", "-C", str(repo), "check-ignore", "-q", "--no-index", probe],
                    capture_output=True,
                    check=False,
                )
                if chk.returncode != 0:
                    continue
                ext = subprocess.run(
                    ["git", "-C", str(repo), "check-ignore", "--verbose", "--no-index", probe],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                for line in ext.stdout.splitlines():
                    meta = line.split("\t", 1)[0]
                    parts = meta.split(":", 2)
                    src = parts[0].strip() if parts else ""
                    pat = parts[2].strip() if len(parts) >= 3 else ""
                    if src and src != ".gitignore" and not pat.startswith("!"):
                        still_ignored = True
                        advisories.append(
                            f"[ADVISORY] External gitignore rule ({src}) ignores .agents/; "
                            "live run will skip moves into .agents/ until updated."
                        )
        else:
            for probe in probes:
                chk = subprocess.run(
                    ["git", "-C", str(repo), "check-ignore", "-q", "--no-index", probe],
                    capture_output=True,
                    check=False,
                )
                if chk.returncode == 0:
                    still_ignored = True
                    aborted = True
                    manual_migrations.append(
                        (
                            probe.rstrip("/"),
                            f"{probe.rstrip('/')} is still ignored by an external/global gitignore rule; "
                            "un-ignore .agents/ externally before moving tracked skills or agents",
                        )
                    )

    return EnsureAgentsResult(
        changed=changed,
        backed_up=backed_up_flag,
        still_ignored=still_ignored,
        aborted=aborted,
        messages=messages,
        manual_migrations=manual_migrations,
        advisories=advisories,
    )


def _select_embed_for_entry(
    entry: dict[str, Any],
    *,
    stack: str,
    tools: Sequence[str],
    with_live_gate: bool,
    with_eval_integrity: bool,
    with_ci: bool,
    components: set[str],
) -> bool:
    entry_id = str(entry["id"])
    comp = EMBED_COMPONENT.get(entry_id)
    if comp is None or comp not in components:
        return False
    if entry_id == "dsh-md" and "dsh" not in tools:
        return False
    if entry_id in (
        "verify-live-receipt",
        "audit-live-coverage",
        "live-suites-template",
        "live-suites-json",
    ):
        return with_live_gate
    if entry_id in ("audit-eval-integrity", "validate-eval-graders", "eval-manifest"):
        return with_eval_integrity
    if entry_id.startswith("verify-"):
        return entry_id == f"verify-{stack}"
    if entry_id.startswith("makefile-"):
        return entry_id == f"makefile-{stack}"
    if entry_id.startswith("sdlc-ci-"):
        return with_ci and entry_id == f"sdlc-ci-{stack}"
    return True


def _required_dirs(layout: str, components: set[str]) -> list[str]:
    scripts_dir = LAYOUT_PATHS[layout]["scripts_dir"]
    dirs: list[str] = []
    if "baseline" in components:
        dirs.extend(
            [
                "docs/intent",
                "docs/specs",
                "docs/plans",
                "docs/reviews",
                "docs/templates",
                "docs/references",
                ".sdlc",
            ]
        )
    if "surfaces" in components:
        dirs.extend([".claude", ".agents/skills", ".agents/agents"])
        for skill in sorted(CATALOG_SKILLS):
            dirs.append(f".agents/skills/{skill}")
    if "gates" in components:
        dirs.extend(["evals", scripts_dir, ".githooks"])
    if "ci" in components:
        dirs.append(".github/workflows")
    return dirs


def _default_guard_dict(*, with_live_gate: bool) -> dict[str, Any]:
    return {
        "code_prefixes": list(DEFAULT_CODE_PREFIXES),
        "require_plan_before_code": True,
        "require_design_confirm": True,
        "block_self_promotion": False,
        "require_approval_stamp": False,
        "approval_stamp_since": "",
        "enable_stop_gate": True,
        "enforce_plan_file_boundary": False,
        "require_spec_mermaid": True,
        "spec_mermaid_since": "",
        "require_spec_alternatives": True,
        "spec_alternatives_since": "",
        "legacy_max_number": -1,
        "protected_paths": [],
        "screenshot_dir": ".playwright-mcp/",
        "forbid_em_dash": False,
        "forbid_coauthored_by": False,
        "enable_feature_map_gate": True,
        "enable_affected_tests_gate": False,
        "enable_live_receipt_gate": with_live_gate,
        "live_receipt_path": ".playwright-mcp/live-verification-receipt.json",
        "live_receipt_max_age_hours": 24,
    }


def _render_readme_extra_lines(extra_tools: Sequence[str]) -> str:
    lines: list[str] = []
    if "dsh" in extra_tools:
        lines.append(
            "- **DeepSeek Harness**: `DSH.md` points to `AGENTS.md`; skills load from `.agents/skills/`."
        )
    if "codex" in extra_tools:
        lines.append(
            "- **OpenAI Codex**: `AGENTS.md` and `.agents/skills/`; subagents generated in `.codex/agents/`."
        )
    if "cursor" in extra_tools:
        lines.append(
            "- **Cursor**: `AGENTS.md`, `.agents/skills/`, and `.claude/agents` load natively."
        )
    if "copilot" in extra_tools:
        lines.append(
            "- **GitHub Copilot**: `AGENTS.md` and `.agents/skills/`; custom agents generated in `.github/agents/`."
        )
    return ("\n".join(lines) + "\n") if lines else ""


def emit_sdlc_tree(
    dest: pathlib.Path,
    *,
    layout: str = "tidy",
    stack: str = "generic",
    detected_stacks: Sequence[str] = (),
    project_name: str = "",
    tools: Sequence[str] = ("antigravity", "claude"),
    with_live_gate: bool = False,
    with_eval_integrity: bool = False,
    with_ci: bool = True,
    force: bool = False,
    preserve_existing: bool = False,
    components: Sequence[str] | None = None,
    payload_source: pathlib.Path | None = None,
    guard_override: dict[str, Any] | None = None,
    backup_root: pathlib.Path | None = None,
    backed_up: set[str] | None = None,
    run_post_hooks: bool = True,
) -> EmitReport:
    """Emit selected SDLC components into ``dest`` with APFS/symlink guards and token expansion."""
    dest.mkdir(parents=True, exist_ok=True)
    eff_name = project_name or dest.resolve().name
    active_components = set(components if components is not None else VALID_COMPONENTS)
    if not with_ci:
        active_components.discard("ci")

    written: list[str] = []
    skipped: list[tuple[str, str]] = []
    manual_migrations: list[tuple[str, str]] = []
    advisories: list[str] = []
    created_dirs: list[str] = []

    for d in _required_dirs(layout, active_components):
        p = dest / d
        if not p.exists():
            p.mkdir(parents=True, exist_ok=True)
            created_dirs.append(d)

    replacements = build_layout_replacements(
        layout=layout, project_name=eff_name, stack=stack
    )
    comp_md = companion_markdown(stack=stack, detected_stacks=detected_stacks)
    extra_tools = [t for t in tools if t in ("codex", "dsh", "cursor", "copilot")]
    embeds = load_embeds_payload(payload_source)
    scripts_dir_rel = LAYOUT_PATHS[layout]["scripts_dir"]

    for entry in embeds:
        if not _select_embed_for_entry(
            entry,
            stack=stack,
            tools=tools,
            with_live_gate=with_live_gate,
            with_eval_integrity=with_eval_integrity,
            with_ci=with_ci,
            components=active_components,
        ):
            continue
        entry_id = str(entry["id"])
        target_rel = resolve_target_path(str(entry["target"]), layout)
        if preserve_existing and not force:
            if (dest / target_rel).exists() or (dest / target_rel).is_symlink():
                skipped.append((target_rel, "existing"))
                continue
        elif entry_id in ("gitignore", "editorconfig", "bands-yaml", "readme") and not force:
            if (dest / target_rel).exists() or (dest / target_rel).is_symlink():
                skipped.append((target_rel, "existing"))
                continue

        raw_bytes = read_packed_file(entry, payload_source)
        rendered = render_embed_bytes(
            raw_bytes,
            replacements=replacements,
            companion_block=comp_md,
        )
        if entry_id == "readme":
            extra_txt = _render_readme_extra_lines(extra_tools)
            if extra_txt:
                rendered = rendered + extra_txt.encode("utf-8")

        is_exec = (
            target_rel.startswith(f"{scripts_dir_rel}/")
            or target_rel.startswith(".githooks/")
            or target_rel == "evals/run_evals.py"
        )
        res = safe_write_bytes(
            dest,
            target_rel,
            rendered,
            force=force,
            backup_root=backup_root,
            backed_up=backed_up,
            executable=is_exec,
        )
        if res.safe:
            written.append(target_rel)
        else:
            skipped.append((target_rel, res.reason))
            manual_migrations.append((target_rel, res.detail))

    if "baseline" in active_components:
        guard_rel = LAYOUT_PATHS[layout]["guard"]
        if (preserve_existing and not force) and (
            (dest / guard_rel).exists() or (dest / guard_rel).is_symlink()
        ):
            skipped.append((guard_rel, "existing"))
        else:
            guard_obj = guard_override if guard_override is not None else _default_guard_dict(
                with_live_gate=with_live_gate
            )
            guard_bytes = (json.dumps(guard_obj, indent=2) + "\n").encode("utf-8")
            gres = safe_write_bytes(
                dest,
                guard_rel,
                guard_bytes,
                force=force,
                backup_root=backup_root,
                backed_up=backed_up,
            )
            if gres.safe:
                written.append(guard_rel)
            else:
                skipped.append((guard_rel, gres.reason))
                manual_migrations.append((guard_rel, gres.detail))

    if run_post_hooks:
        if with_eval_integrity and (dest / "evals" / "manifest.json").is_file():
            audit_script = dest / scripts_dir_rel / "audit_eval_integrity.py"
            if audit_script.is_file():
                subprocess.run(
                    [
                        sys.executable,
                        str(audit_script),
                        "--repo",
                        str(dest),
                        "--update-manifest",
                    ],
                    capture_output=True,
                    check=False,
                )
        surfaces_script = dest / scripts_dir_rel / "agent_surfaces.py"
        if "surfaces" in active_components and surfaces_script.is_file():
            sync_tools = ",".join(t for t in tools if t in ("codex", "copilot"))
            subprocess.run(
                [
                    sys.executable,
                    str(surfaces_script),
                    "sync",
                    "--root",
                    str(dest),
                    "--tools",
                    sync_tools,
                ],
                capture_output=True,
                check=False,
            )

    return EmitReport(
        written=written,
        skipped=skipped,
        manual_migrations=manual_migrations,
        advisories=advisories,
        created_dirs=created_dirs,
    )
