"""Safe updater with provenance gates, component filtering, APFS/symlink guards, and conditional hooks."""

from __future__ import annotations

import ast
import datetime as dt
import difflib
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Sequence

from .constants import (
    CATALOG_SKILLS,
    CLAUDE_GUARD_HOOK_CMD,
    DIRECTIVE_AND_LIVING_DOCS,
    JSON_CONFIG_SET,
    LAYOUT_CONFIG_MOVES,
    LAYOUT_PATHS,
    LEGACY_RULE_FILES,
    LEGACY_WORKFLOWS,
    MANAGED_COMMANDS,
    MANAGED_LEGACY_AGENTS,
    PRISTINE_UPGRADE,
    SDLC_SCRIPT_NAMES,
    TEXT_REWRITES,
    USER_OWNED_SET,
    VALID_COMPONENTS,
    resolve_bootstrap_prog,
    resolve_bootstrap_version,
)
from .corpus import known_upstream as _corpus_known_upstream
from .corpus import load_corpus, normalize_eval_manifest, sha256_bytes
from .emit import (
    backup_file,
    build_layout_replacements,
    check_write_safety,
    emit_sdlc_tree,
    ensure_agents_unignored,
    load_embeds_payload,
    read_packed_file,
    render_embed_bytes,
    safe_write_bytes,
)
from .inspect_repo import (
    custom_docs_chain_exempts_roadmap,
    detect_legacy_max_number,
    exact_regular_file,
    git_ls_files,
    inspect_repo,
    is_physical_dir,
)
from .manifest import build_manifest_dict, resolve_manifest_components, write_manifest_atomic

_CFG_PREFIX = r"(?:(?<![\w./-]\./)(?<=\./)|(?<![\w./-]))"
LAYOUT_CONFIG_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(_CFG_PREFIX + r"sdlc-guard\.json"), ".sdlc/guard.json"),
    (re.compile(_CFG_PREFIX + r"sdlc-surface\.json"), ".sdlc/surface.json"),
    (re.compile(_CFG_PREFIX + r"boundaries\.json"), ".sdlc/boundaries.json"),
    (re.compile(_CFG_PREFIX + r"bands\.yaml"), ".sdlc/bands.yaml"),
    (re.compile(_CFG_PREFIX + r"live-suites\.json"), ".sdlc/live-suites.json"),
)
REVIEW_LAYOUT_RULE: tuple[re.Pattern[str], str] = (
    re.compile(_CFG_PREFIX + r"REVIEW\.md"),
    "docs/REVIEW.md",
)


def _missing_json_keys(upstream: object, current: object, prefix: str = "") -> list[str]:
    if not isinstance(upstream, dict) or not isinstance(current, dict):
        return []
    missing: list[str] = []
    for k in sorted(upstream.keys()):
        dotted = f"{prefix}.{k}" if prefix else str(k)
        if k not in current:
            missing.append(dotted)
        elif isinstance(upstream[k], dict) and isinstance(current[k], dict):
            missing.extend(_missing_json_keys(upstream[k], current[k], dotted))
    return missing


def _validate_bash(text: str) -> bool:
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".sh", encoding="utf-8", delete=False) as tf:
            tf.write(text)
            tmp_path = tf.name
        res = subprocess.run(["bash", "-n", tmp_path], capture_output=True, text=True, check=False)
        return res.returncode == 0
    except OSError:
        return False
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def _validate_python(text: str) -> bool:
    try:
        ast.parse(text)
        return True
    except (SyntaxError, ValueError):
        return False


def _validate_json(text: str) -> bool:
    try:
        json.loads(text)
        return True
    except json.JSONDecodeError:
        return False


def _build_script_layout_rule(
    moved_sdlc_scripts: set[str],
) -> tuple[re.Pattern[str], str] | None:
    if not moved_sdlc_scripts:
        return None
    alt = "|".join(re.escape(n) for n in sorted(moved_sdlc_scripts))
    return (
        re.compile(r"(?<!\.sdlc/)(?<!sdlc/)(?<![\w.-])scripts/(?=(?:" + alt + r")\b)"),
        ".sdlc/scripts/",
    )


def _apply_layout_rules(
    text: str,
    *,
    script_rule: tuple[re.Pattern[str], str] | None,
    script_only: bool = False,
    include_review: bool = True,
) -> str:
    rules: list[tuple[re.Pattern[str], str]] = []
    if script_only:
        if script_rule is not None:
            rules.append(script_rule)
    else:
        if script_rule is not None:
            rules.append(script_rule)
        rules.extend(LAYOUT_CONFIG_RULES)
        if include_review:
            rules.append(REVIEW_LAYOUT_RULE)
    out = text
    for pattern, replacement in rules:
        out = pattern.sub(replacement, out)
    return out


def _has_tidy_cfg(src: str, cfg: str) -> bool:
    return (
        f'/ ".sdlc" / "{cfg}"' in src
        or f"/ '.sdlc' / '{cfg}'" in src
        or f".sdlc/{cfg}" in src
    )


def _map_wf_path(val: str, is_tidy: bool) -> str:
    if val == "GEMINI.md":
        return "AGENTS.md"
    if val == ".gemini/**":
        return ".agents/**"
    if is_tidy and val == "REVIEW.md":
        return "docs/REVIEW.md"
    return val


def _patch_ai_evals_workflow(text: str, is_tidy: bool) -> str:
    def _rewrite_flow(m: re.Match[str]) -> str:
        prefix, body = m.group(1), m.group(2)
        items = [part.strip() for part in body.split(",") if part.strip()]
        out_items: list[str] = []
        seen: set[str] = set()
        for item in items:
            quote = item[0] if len(item) >= 2 and item[0] in ("'", '"') and item[-1] == item[0] else ""
            raw = item[1:-1] if quote else item
            mapped = _map_wf_path(raw, is_tidy)
            if mapped not in seen:
                seen.add(mapped)
                out_items.append(f"{quote}{mapped}{quote}" if quote else mapped)
        return f"{prefix}[{', '.join(out_items)}]"

    out = re.sub(r"(?m)^(\s*paths:\s*)\[([^\]]+)\]", _rewrite_flow, text)
    lines = out.splitlines(keepends=True)
    new_lines: list[str] = []
    in_paths_indent: int | None = None
    seen_block: set[str] = set()
    for line in lines:
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)
        if re.match(r"^paths:\s*(#.*)?$", stripped):
            in_paths_indent = indent
            seen_block = set()
            new_lines.append(line)
            continue
        if in_paths_indent is not None:
            if stripped.strip() == "" or stripped.startswith("#"):
                new_lines.append(line)
                continue
            if indent >= in_paths_indent and stripped.startswith("- "):
                m_item = re.match(
                    r"^(\s*-\s+)(['\"]?)([^'\"#\r\n]+?)\2(\s*(?:#.*)?\r?\n?)$",
                    line,
                )
                if m_item:
                    lead, quote, raw, tail = m_item.groups()
                    mapped = _map_wf_path(raw.strip(), is_tidy)
                    if mapped in seen_block:
                        continue
                    seen_block.add(mapped)
                    new_lines.append(f"{lead}{quote}{mapped}{quote}{tail}")
                    continue
            else:
                in_paths_indent = None
        new_lines.append(line)
    return "".join(new_lines)


def _find_existing_upstream_snapshot(
    target: pathlib.Path, rel: str, wanted_sha: str
) -> str | None:
    broot = target / ".sdlc" / ".backup"
    if not broot.is_dir():
        return None
    for bdir in sorted((p for p in broot.iterdir() if p.is_dir()), reverse=True):
        cand = bdir / "upstream" / rel
        if cand.is_file() and sha256_bytes(cand.read_bytes()) == wanted_sha:
            return cand.relative_to(target).as_posix()
    return None


def configure_conditional_hooks_path(
    target: pathlib.Path,
    *,
    scripts_dir_rel: str,
    dry_run: bool,
    force: bool,
    activate_hooks: bool,
    no_hooks: bool,
    mode_flag: str,
    advisories: list[str],
    check_docs_script: pathlib.Path | None = None,
) -> bool:
    """Conditionally configure ``git core.hooksPath`` honoring docs-chain & CLI flags.

    Returns True when git config was modified.
    """
    if not (target / ".git").exists() or not (target / ".githooks").is_dir():
        return False
    if shutil.which("git") is None:
        return False

    hooks_cfg = subprocess.run(
        ["git", "-C", str(target), "config", "--get", "core.hooksPath"],
        capture_output=True,
        text=True,
        check=False,
    )
    current_hooks = hooks_cfg.stdout.strip()

    if no_hooks:
        return False

    if current_hooks and current_hooks != ".githooks" and not force:
        advisories.append(
            f"[ADVISORY] git core.hooksPath is '{current_hooks}' "
            f"(preserved; local 'make verify' expects '.githooks' — run 'make init' or '{mode_flag} --force' to switch)."
        )
        return False

    if current_hooks == ".githooks":
        return False

    docs_chain_script = check_docs_script
    if docs_chain_script is None:
        for cand in (
            target / scripts_dir_rel / "check_docs_chain.py",
            target / ".sdlc" / "scripts" / "check_docs_chain.py",
            target / "scripts" / "check_docs_chain.py",
        ):
            if cand.is_file() and not cand.is_symlink():
                docs_chain_script = cand
                break

    docs_ok = True
    docs_summary = ""
    if docs_chain_script is not None and docs_chain_script.is_file():
        chk = subprocess.run(
            [sys.executable, "-B", str(docs_chain_script), "--repo", str(target)],
            capture_output=True,
            text=True,
            check=False,
        )
        if chk.returncode != 0:
            docs_ok = False
            lines = [ln.strip() for ln in (chk.stdout + "\n" + chk.stderr).splitlines() if ln.strip()]
            docs_summary = lines[0] if lines else f"exit {chk.returncode}"

    if not (docs_ok or activate_hooks or force):
        prog = resolve_bootstrap_prog()
        advisories.append(
            f"[ADVISORY] Left git core.hooksPath unset because docs-chain check failed ({docs_summary}). "
            f"Resolve findings or run '{prog} {shlex.quote(str(target))} {mode_flag} --activate-hooks' "
            f"(or 'bash {scripts_dir_rel}/install-hooks.sh') to activate hooks."
        )
        return False

    if dry_run:
        return False

    res = subprocess.run(
        ["git", "-C", str(target), "config", "core.hooksPath", ".githooks"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
        print("  [CONFIG] git core.hooksPath -> .githooks (activates SDLC git hooks)")
        return True
    return False


def _render_hooks_for_claude_guard(
    *,
    layout: str,
    project_name: str,
    stack: str,
    payload_source: pathlib.Path | None,
) -> tuple[bytes | None, bytes | None]:
    """Return ``(rewritten_hooks_bytes, upstream_hooks_bytes)`` for ``.agents/hooks.json``."""
    embeds = load_embeds_payload(payload_source)
    entry = next((e for e in embeds if e.get("id") == "agents-hooks"), None)
    if entry is None:
        return None, None
    raw = read_packed_file(entry, payload_source)
    reps = build_layout_replacements(layout=layout, project_name=project_name, stack=stack)
    upstream = render_embed_bytes(raw, replacements=reps)
    try:
        data = json.loads(upstream.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, upstream
    if not isinstance(data, dict):
        return None, upstream
    for section_obj in data.values():
        if not isinstance(section_obj, dict):
            continue
        section_obj.pop("Stop", None)
        pre_list = section_obj.get("PreToolUse")
        if not isinstance(pre_list, list):
            continue
        for matcher_block in pre_list:
            if not isinstance(matcher_block, dict):
                continue
            hooks = matcher_block.get("hooks")
            if not isinstance(hooks, list):
                continue
            for hook_entry in hooks:
                if isinstance(hook_entry, dict) and "command" in hook_entry:
                    hook_entry["command"] = CLAUDE_GUARD_HOOK_CMD
    rewritten = (json.dumps(data, indent=2) + "\n").encode("utf-8")
    return rewritten, upstream


def _handle_surfaces_without_gates_hooks(
    *,
    target: pathlib.Path,
    layout: str,
    project_name: str,
    stack: str,
    force: bool,
    dry_run: bool,
    backup_root: pathlib.Path,
    backed_up: set[str],
    payload_source: pathlib.Path | None,
    staged_files: list[tuple[str, pathlib.Path]],
    advisories: list[str],
    upstream_copies: list[tuple[str, pathlib.Path, str]],
) -> tuple[list[tuple[str, pathlib.Path]], pathlib.Path | None]:
    """Adapt staged hook configs when ``gates`` is omitted and ``agent_guard.py`` is absent."""
    has_claude_guard = exact_regular_file(target, ".claude/hooks/guard.py")
    has_antigravity_hooks = exact_regular_file(target, "_agents/hooks.json")
    out: list[tuple[str, pathlib.Path]] = []
    temp_dir_path: pathlib.Path | None = None

    def _defer_advisory(rel: str) -> None:
        advisories.append(
            f"[ADVISORY] Deferred {rel} because 'gates' component is excluded and no "
            + (
                "matching .claude/hooks/guard.py hook was wired for Claude settings."
                if has_claude_guard
                else "agent_guard.py or .claude/hooks/guard.py exists."
            )
        )

    for rel, src_path in staged_files:
        if rel not in (".agents/hooks.json", ".claude/settings.json"):
            out.append((rel, src_path))
            continue

        exists_on_disk = (target / rel).exists() or (target / rel).is_symlink()
        if rel == ".agents/hooks.json":
            if has_antigravity_hooks and not force:
                if temp_dir_path is None:
                    temp_dir_path = pathlib.Path(tempfile.mkdtemp(prefix="sdlc-hooks-"))
                upstream_bytes = src_path.read_bytes()
                upstream_file = temp_dir_path / "upstream_hooks.json"
                upstream_file.write_bytes(upstream_bytes)
                upstream_copies.append((rel, upstream_file, sha256_bytes(upstream_bytes)))
                advisories.append(
                    "[ADVISORY] Skipped .agents/hooks.json because _agents/hooks.json already exists; "
                    f"merge upstream hook rules from __UPSTREAM_REF__:{rel}"
                )
                continue

            if has_claude_guard:
                rewritten, upstream = _render_hooks_for_claude_guard(
                    layout=layout,
                    project_name=project_name,
                    stack=stack,
                    payload_source=payload_source,
                )
                if rewritten is None or upstream is None:
                    _defer_advisory(rel)
                    continue
                if temp_dir_path is None:
                    temp_dir_path = pathlib.Path(tempfile.mkdtemp(prefix="sdlc-hooks-"))
                rewritten_file = temp_dir_path / "hooks.json"
                rewritten_file.write_bytes(rewritten)
                if not exists_on_disk or force:
                    upstream_file = temp_dir_path / "upstream_hooks.json"
                    upstream_file.write_bytes(upstream)
                    out.append((rel, rewritten_file))
                    upstream_copies.append((rel, upstream_file, sha256_bytes(upstream)))
                    advisories.append(
                        "[ADVISORY] .agents/hooks.json points to .claude/hooks/guard.py "
                        "(PreToolUse only, cwd-safe); "
                        f"merge upstream hook rules from __UPSTREAM_REF__:{rel}"
                    )
                else:
                    out.append((rel, rewritten_file))
                continue

            if exists_on_disk and not force:
                out.append((rel, src_path))
                continue
            _defer_advisory(rel)
            continue

        # rel == ".claude/settings.json"
        if exists_on_disk and not force:
            out.append((rel, src_path))
            continue
        _defer_advisory(rel)
    return out, temp_dir_path


def _execute_update(
    target: pathlib.Path,
    *,
    layout: str,
    layout_from: str,
    project_name: str,
    stack: str,
    detected_stacks: Sequence[str],
    tools: Sequence[str],
    with_live_gate: bool,
    with_eval_integrity: bool,
    with_ci: bool,
    components: Sequence[str],
    dry_run: bool,
    interactive: bool,
    force: bool,
    activate_hooks: bool,
    no_hooks: bool,
    summary_only: bool,
    payload_source: pathlib.Path | None,
) -> tuple[int, str]:
    target = target.resolve()
    tracked = git_ls_files(target)
    corpus = load_corpus(payload_source)
    scripts_dir_rel = LAYOUT_PATHS[layout]["scripts_dir"]
    active_components = [c for c in VALID_COMPONENTS if c in components]
    active_set = set(active_components)

    prev_manifest_path = target / ".sdlc" / "manifest.json"
    has_prev_manifest = False
    prev_files: dict[str, dict[str, Any]] = {}
    existing_manifest_obj: dict[str, Any] | None = None
    if exact_regular_file(target, ".sdlc/manifest.json", git_tracked=tracked):
        try:
            loaded = json.loads(prev_manifest_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("files"), dict):
                existing_manifest_obj = loaded
                prev_files = {str(k): dict(v) for k, v in loaded["files"].items() if isinstance(v, dict)}
                has_prev_manifest = True
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            prev_files = {}
            existing_manifest_obj = None
            has_prev_manifest = False

    def known_upstream(rel: str, data: bytes) -> bool:
        return _corpus_known_upstream(
            rel,
            data,
            project_name=project_name,
            stack=stack,
            corpus=corpus,
        )

    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir: pathlib.Path | None = None
    backed_up_rels: set[str] = set()
    moved_src_for_dst: dict[str, str] = {}
    virtual_moved: dict[str, str] = {}
    virtual_removed: set[str] = set()
    virtual_contents: dict[str, bytes] = {}
    mutated = False

    def _ensure_backup_dir() -> pathlib.Path:
        nonlocal backup_dir
        if backup_dir is None:
            backup_dir = target / ".sdlc" / ".backup" / timestamp
        return backup_dir

    def _backup(rel: str) -> None:
        if rel in backed_up_rels:
            return
        orig_src = moved_src_for_dst.get(rel)
        if orig_src and orig_src in backed_up_rels:
            return
        backup_file(target, rel, _ensure_backup_dir(), backed_up_rels)

    def _remove(rel: str) -> None:
        p = target / rel
        if p.is_symlink() or p.is_file():
            p.unlink()
        elif p.is_dir():
            shutil.rmtree(p)

    def _read_effective_bytes(rel: str) -> bytes | None:
        if dry_run:
            if rel in virtual_contents:
                return virtual_contents[rel]
            if rel in virtual_moved:
                src_rel = virtual_moved[rel]
                if not exact_regular_file(target, src_rel, git_tracked=tracked):
                    return None
                return (target / src_rel).read_bytes()
            if rel in virtual_removed:
                return None
        if not exact_regular_file(target, rel, git_tracked=tracked):
            return None
        return (target / rel).read_bytes()

    def _pristine(rel: str) -> bool:
        if not exact_regular_file(target, rel, git_tracked=tracked):
            return False
        data = (target / rel).read_bytes()
        entry = prev_files.get(rel) or {}
        if has_prev_manifest and entry.get("sha256"):
            return entry["sha256"] == sha256_bytes(data)
        return known_upstream(rel, data)

    def _pristine_effective(rel: str) -> bool:
        data = _read_effective_bytes(rel)
        if data is None:
            return False
        entry = prev_files.get(rel) or {}
        if has_prev_manifest and entry.get("sha256"):
            return entry["sha256"] == sha256_bytes(data)
        return known_upstream(rel, data)

    pre_advisories: list[str] = []
    phase_a_ops: list[tuple[str, str, str]] = []
    phase_a_manual: list[tuple[str, str]] = []
    handled: set[str] = set()
    abort_agents = False

    # Pre-Phase A: Ensure .agents/ is unignored whenever surfaces/migration runs
    has_legacy_agents_dirs = any(
        is_physical_dir(target, d)
        for d in (".gemini/skills", ".claude/skills", ".gemini/agents", ".claude/agents")
    )
    if not summary_only and ("surfaces" in active_set or has_legacy_agents_dirs):
        gi_before = (
            (target / ".gitignore").read_text(encoding="utf-8", errors="ignore")
            if exact_regular_file(target, ".gitignore", git_tracked=tracked)
            else None
        )
        gi_res = ensure_agents_unignored(
            target,
            dry_run=dry_run,
            backup_root=_ensure_backup_dir() if not dry_run else None,
            backed_up=backed_up_rels,
        )
        if gi_res.backed_up:
            mutated = True
        elif not gi_res.backed_up and backup_dir is not None and not backup_dir.exists():
            backup_dir = None
        if gi_res.changed and dry_run and gi_before is not None:
            from .emit import _rewrite_gitignore_for_agents

            rewritten_gi, _ = _rewrite_gitignore_for_agents(gi_before)
            virtual_contents[".gitignore"] = rewritten_gi.encode("utf-8")
        if gi_res.changed and not dry_run:
            mutated = True
        for msg in gi_res.messages:
            print(msg)
        pre_advisories.extend(gi_res.advisories)
        phase_a_manual.extend(gi_res.manual_migrations)
        abort_agents = gi_res.aborted

    # --------------------------------------------------------------------------
    # Phase A: Structural Moves & Retired-Surface Removals
    # --------------------------------------------------------------------------
    # 1. Retired rule and hook files
    for rel in LEGACY_RULE_FILES:
        if not exact_regular_file(target, rel, git_tracked=tracked):
            continue
        handled.add(rel)
        if _pristine(rel) or force:
            phase_a_ops.append(("REMOVE", rel, "retired surface"))
        else:
            phase_a_manual.append((rel, f"merge {rel} into AGENTS.md, then delete it"))

    # 2. Claude Code slash commands -> skills
    if is_physical_dir(target, ".claude/commands"):
        for f in sorted(p for p in (target / ".claude" / "commands").rglob("*") if p.is_file() and not p.is_symlink()):
            rel = f.relative_to(target).as_posix()
            if not exact_regular_file(target, rel, git_tracked=tracked):
                continue
            handled.add(rel)
            if f.name in MANAGED_COMMANDS or force:
                phase_a_ops.append(("REMOVE", rel, "converted to a skill"))
            else:
                stem = f.stem
                phase_a_manual.append((rel, f"convert to .agents/skills/{stem}/SKILL.md, then delete it"))

    # 3. Skills -> .agents/skills
    legacy_skills_symlink_removed = False
    if (target / ".agents" / "skills").is_symlink() and not abort_agents:
        phase_a_ops.append(("REMOVE", ".agents/skills", "legacy symlink replaced by canonical directory"))
        legacy_skills_symlink_removed = True
    phase_a_virtual_removed: frozenset[str] = (
        frozenset({".agents/skills"}) if legacy_skills_symlink_removed else frozenset()
    )
    for src_root in (".gemini/skills", ".claude/skills"):
        if not is_physical_dir(target, src_root):
            continue
        if (target / src_root / ".agent-surfaces-copy").is_file():
            continue
        for f in sorted(p for p in (target / src_root).rglob("*") if p.is_file() and not p.is_symlink()):
            rel_src = f.relative_to(target).as_posix()
            if not exact_regular_file(target, rel_src, git_tracked=tracked):
                continue
            handled.add(rel_src)
            if abort_agents:
                continue
            rel_dst = ".agents/skills/" + rel_src[len(src_root) + 1 :]
            safety = check_write_safety(target, rel_dst, force=force, virtual_removed=phase_a_virtual_removed)
            if not safety.safe:
                phase_a_manual.append((rel_dst, safety.detail))
                continue
            if is_physical_dir(target, ".agents/skills") and exact_regular_file(
                target, rel_dst, git_tracked=tracked
            ):
                if (target / rel_dst).read_bytes() == f.read_bytes():
                    phase_a_ops.append(("REMOVE", rel_src, f"duplicate of {rel_dst}"))
                else:
                    phase_a_ops.append(("REMOVE", rel_src, f"kept {rel_dst}; differing copy backed up"))
            else:
                phase_a_ops.append(("MOVE", rel_src, rel_dst))
                if rel_src in prev_files:
                    prev_files[rel_dst] = prev_files[rel_src]
            skill_name = rel_src[len(src_root) + 1 :].split("/", 1)[0]
            hint = (
                f".agents/skills/{skill_name}",
                "map it to a stage in the AGENTS.md SDLC Trigger Matrix (Skills fired column)",
            )
            if skill_name not in CATALOG_SKILLS and hint not in phase_a_manual:
                phase_a_manual.append(hint)

    # 4. Subagents -> .agents/agents (check _pristine() before removing MANAGED_LEGACY_AGENTS)
    for src_root in (".gemini/agents", ".claude/agents"):
        if not is_physical_dir(target, src_root):
            continue
        if (target / src_root / ".agent-surfaces-copy").is_file():
            continue
        for f in sorted(p for p in (target / src_root).rglob("*") if p.is_file() and not p.is_symlink()):
            rel_src = f.relative_to(target).as_posix()
            if not exact_regular_file(target, rel_src, git_tracked=tracked):
                continue
            handled.add(rel_src)
            if rel_src in MANAGED_LEGACY_AGENTS and (_pristine(rel_src) or force):
                phase_a_ops.append(("REMOVE", rel_src, "replaced by .agents/agents catalog"))
                continue
            if abort_agents:
                phase_a_manual.append((rel_src, "cannot move customized agent while .agents/ is externally gitignored"))
                continue
            rel_dst = ".agents/agents/" + f.name
            safety = check_write_safety(target, rel_dst, force=force)
            if not safety.safe:
                phase_a_manual.append((rel_dst, safety.detail))
                continue
            if exact_regular_file(target, rel_dst, git_tracked=tracked):
                phase_a_ops.append(("REMOVE", rel_src, f"kept {rel_dst}; differing copy backed up"))
                continue
            phase_a_ops.append(("MOVE", rel_src, rel_dst))
            if rel_src in prev_files:
                prev_files[rel_dst] = prev_files.pop(rel_src)
            if rel_src in MANAGED_LEGACY_AGENTS:
                pre_advisories.append(
                    f"[ADVISORY] Preserved customized {rel_src} -> {rel_dst}; "
                    f"merge upstream updates manually from __UPSTREAM_REF__:{rel_dst}"
                )
            else:
                if not f.read_text(encoding="utf-8", errors="ignore").startswith("---"):
                    phase_a_manual.append((rel_dst, "add front matter (name, description, tools, readonly)"))
                phase_a_manual.append((rel_dst, "map it to a stage in the AGENTS.md SDLC Trigger Matrix (Subagent column)"))

    # 5. Any other file under the retired .gemini/ tree
    if is_physical_dir(target, ".gemini"):
        for f in sorted(p for p in (target / ".gemini").rglob("*") if p.is_file() or p.is_symlink()):
            rel = f.relative_to(target).as_posix()
            if rel in handled:
                continue
            handled.add(rel)
            if force:
                phase_a_ops.append(("REMOVE", rel, "retired Gemini CLI file"))
            else:
                phase_a_manual.append(
                    (rel, "retired Gemini CLI file; move anything still needed into .agents/, then delete it")
                )

    # 6. Legacy root layout -> tidy .sdlc/ layout moves
    moved_sdlc_scripts: set[str] = set()
    if layout == "tidy":
        for k in prev_files:
            if k.startswith(".sdlc/scripts/"):
                moved_sdlc_scripts.add(k[len(".sdlc/scripts/") :])
        if is_physical_dir(target, ".sdlc/scripts"):
            for p in (target / ".sdlc" / "scripts").iterdir():
                if p.is_file() and not p.is_symlink() and p.name in SDLC_SCRIPT_NAMES:
                    moved_sdlc_scripts.add(p.name)

    if layout_from == "legacy" and layout == "tidy":
        moves = [(f"scripts/{n}", f".sdlc/scripts/{n}") for n in SDLC_SCRIPT_NAMES] + list(LAYOUT_CONFIG_MOVES)
        for src_rel, dst_rel in moves:
            if not exact_regular_file(target, src_rel, git_tracked=tracked):
                continue
            handled.add(src_rel)
            if exact_regular_file(target, dst_rel, git_tracked=tracked):
                phase_a_ops.append(("REMOVE", src_rel, f"tidy copy {dst_rel} already present; legacy copy backed up"))
                if dst_rel.startswith(".sdlc/scripts/"):
                    moved_sdlc_scripts.add(pathlib.PurePosixPath(dst_rel).name)
                continue
            safety = check_write_safety(target, dst_rel, force=force)
            if not safety.safe:
                phase_a_manual.append((dst_rel, safety.detail))
                continue
            phase_a_ops.append(("MOVE", src_rel, dst_rel))
            if dst_rel.startswith(".sdlc/scripts/"):
                moved_sdlc_scripts.add(pathlib.PurePosixPath(dst_rel).name)
            if src_rel in prev_files:
                prev_files[dst_rel] = prev_files.pop(src_rel)

    # 7. Surfaces of tools that are no longer selected
    if "surfaces" in active_set:
        if "dsh" not in tools and exact_regular_file(target, "DSH.md", git_tracked=tracked):
            handled.add("DSH.md")
            if _pristine("DSH.md") or force:
                phase_a_ops.append(("REMOVE", "DSH.md", "dsh no longer selected"))
            else:
                phase_a_manual.append(("DSH.md", "dsh is no longer selected; delete DSH.md or keep dsh with --tools=dsh"))
        for tool_name, adapter_dir in (("codex", ".codex/agents"), ("copilot", ".github/agents")):
            if tool_name in tools or not is_physical_dir(target, adapter_dir):
                continue
            for f in sorted(p for p in (target / adapter_dir).iterdir() if p.is_file() and not p.is_symlink()):
                rel = f.relative_to(target).as_posix()
                if not exact_regular_file(target, rel, git_tracked=tracked):
                    continue
                if "GENERATED by agent_surfaces.py" in f.read_text(encoding="utf-8", errors="ignore") or force:
                    phase_a_ops.append(("REMOVE", rel, f"{tool_name} no longer selected"))
                else:
                    phase_a_manual.append((rel, f"{tool_name} is no longer selected; move it to .agents/agents/ or delete it"))

    # 8. Legacy generated CI workflows -> .github/workflows/sdlc-ci.yml
    for rel in LEGACY_WORKFLOWS:
        if not exact_regular_file(target, rel, git_tracked=tracked):
            continue
        handled.add(rel)
        if _pristine(rel) or force:
            if not with_ci:
                phase_a_ops.append(("REMOVE", rel, "CI disabled by --no-ci"))
            elif rel == ".github/workflows/ai-evals.yml":
                phase_a_ops.append(
                    (
                        "REMOVE",
                        rel,
                        "replaced by .github/workflows/sdlc-ci.yml; required check 'Run AI Instruction Evals' is retired, "
                        "evals now run in 'Verify Review Policies & Harness'",
                    )
                )
            else:
                phase_a_ops.append(("REMOVE", rel, "replaced by .github/workflows/sdlc-ci.yml"))
        elif with_ci:
            phase_a_manual.append((rel, "customized; merge team-specific steps into .github/workflows/sdlc-ci.yml, then delete it"))
        else:
            phase_a_manual.append((rel, "CI is disabled (--no-ci); delete it or keep it as your own workflow"))

    # 9. Generated CI workflow when CI is disabled (--no-ci)
    if not with_ci and exact_regular_file(target, ".github/workflows/sdlc-ci.yml", git_tracked=tracked):
        handled.add(".github/workflows/sdlc-ci.yml")
        if _pristine(".github/workflows/sdlc-ci.yml") or force:
            phase_a_ops.append(("REMOVE", ".github/workflows/sdlc-ci.yml", "CI disabled by --no-ci"))
        else:
            phase_a_manual.append((".github/workflows/sdlc-ci.yml", "CI is disabled (--no-ci); delete it or keep it as your own workflow"))

    virtual_created_dirs: set[str] = set()
    for kind, rel, detail in phase_a_ops:
        if kind == "MOVE":
            virtual_moved[detail] = rel
            virtual_removed.add(rel)
            for parent in pathlib.Path(detail).parents:
                if parent != pathlib.Path("."):
                    virtual_created_dirs.add(parent.as_posix())
        elif kind == "REMOVE":
            virtual_removed.add(rel)

    if not summary_only and (phase_a_ops or phase_a_manual):
        print("Legacy agent-surface migration:")
        for kind, rel, detail in phase_a_ops:
            if kind == "MOVE":
                print(f"  [MIGRATE] {rel} -> {detail}")
            else:
                print(f"  [{kind}] {rel} ({detail})")
        for rel, msg in phase_a_manual:
            print(f"  [MANUAL MIGRATION] {rel}: {msg}")

    if not dry_run:
        for kind, rel, detail in phase_a_ops:
            if kind == "REMOVE":
                _backup(rel)
                _remove(rel)
                mutated = True
            elif kind == "MOVE":
                _backup(rel)
                dst = target / detail
                dst.parent.mkdir(parents=True, exist_ok=True)
                if dst.is_symlink() and force:
                    dst.unlink()
                shutil.move(str(target / rel), str(dst))
                moved_src_for_dst[detail] = rel
                mutated = True
        for leftover in (
            ".gemini/skills",
            ".gemini/agents",
            ".gemini",
            ".claude/commands",
            ".claude/skills",
            ".claude/agents",
            ".cursor/rules",
            ".cursor",
            ".codex/agents",
            ".codex",
            ".github/agents",
            "scripts",
        ):
            p = target / leftover
            if p.is_dir() and not p.is_symlink():
                for sub in sorted((q for q in p.rglob("*") if q.is_dir()), key=lambda q: len(q.parts), reverse=True):
                    if not any(sub.iterdir()):
                        sub.rmdir()
                        mutated = True
                if not any(p.iterdir()):
                    p.rmdir()
                    mutated = True
        tracked = git_ls_files(target)

    # --------------------------------------------------------------------------
    # Phase B: Staged-File Classification, Required Dirs & Safe Apply
    # --------------------------------------------------------------------------
    pristine_upgrade = {rel for rel in PRISTINE_UPGRADE if _pristine_effective(rel)}
    upstream_copies: list[tuple[str, pathlib.Path, str]] = []
    upstream_copy_rels: set[str] = set()
    actions: list[tuple[str, str, str, pathlib.Path, pathlib.Path, str | None]] = []
    advisories = list(pre_advisories)
    phase_b_manual: list[tuple[str, str]] = []
    eval_cfg_changed = False
    eval_manifest_changed = False
    replaced_in_phase_b: set[str] = set()
    unchanged_in_phase_b: set[str] = set()
    counts = {
        "CREATE": 0,
        "UPDATE": 0,
        "UNCHANGED": 0,
        "WARN+SKIP (modified)": 0,
        "SKIP (user-owned)": 0,
    }
    required_dirs = _required_dirs_for(layout, active_set)

    staging_tmp_obj: tempfile.TemporaryDirectory[str] | None = None
    hooks_tmp_dir: pathlib.Path | None = None
    try:
        if not summary_only:
            staging_tmp_obj = tempfile.TemporaryDirectory(prefix="sdlc-stage-")
            staging = pathlib.Path(staging_tmp_obj.name)
            emit_sdlc_tree(
                staging,
                layout=layout,
                stack=stack,
                detected_stacks=detected_stacks,
                project_name=project_name,
                tools=tools,
                with_live_gate=with_live_gate,
                with_eval_integrity=with_eval_integrity,
                with_ci=with_ci,
                force=True,
                components=active_components,
                payload_source=payload_source,
                run_post_hooks=True,
            )

            missing_dirs: list[str] = []
            for d in required_dirs:
                if abort_agents and d.startswith(".agents"):
                    continue
                if dry_run and d in virtual_created_dirs:
                    continue
                p = target / d
                if d in virtual_removed or not (p.is_dir() and not p.is_symlink()):
                    missing_dirs.append(d)
            for d in missing_dirs:
                print(f"  [MKDIR] {d}/")
                if not dry_run:
                    (target / d).mkdir(parents=True, exist_ok=True)
                    mutated = True

            staged_files: list[tuple[str, pathlib.Path]] = []
            for dirpath, dirnames, filenames in os.walk(staging, followlinks=False):
                dirnames[:] = sorted(d for d in dirnames if d not in {".git", "__pycache__"})
                dp = pathlib.Path(dirpath)
                for fname in sorted(filenames):
                    fpath = dp / fname
                    rel = fpath.relative_to(staging).as_posix()
                    if rel in {".sdlc/manifest.json", "docs/INDEX.md"}:
                        continue
                    if abort_agents and (
                        rel.startswith(".agents/") or rel in (".claude/skills", ".claude/agents")
                    ):
                        continue
                    staged_files.append((rel, fpath))

            # Handle surfaces-without-gates hook config safety when agent_guard.py is absent
            has_any_guard = exact_regular_file(
                target, f"{scripts_dir_rel}/agent_guard.py", git_tracked=tracked
            ) or exact_regular_file(target, "scripts/agent_guard.py", git_tracked=tracked)
            if "surfaces" in active_set and "gates" not in active_set and not has_any_guard:
                staged_files, hooks_tmp_dir = _handle_surfaces_without_gates_hooks(
                    target=target,
                    layout=layout,
                    project_name=project_name,
                    stack=stack,
                    force=force,
                    dry_run=dry_run,
                    backup_root=_ensure_backup_dir() if not dry_run else target / ".sdlc" / ".backup" / timestamp,
                    backed_up=backed_up_rels,
                    payload_source=payload_source,
                    staged_files=staged_files,
                    advisories=advisories,
                    upstream_copies=upstream_copies,
                )
                for r, _, _ in upstream_copies:
                    upstream_copy_rels.add(r)

            tty_in = None
            if interactive:
                try:
                    tty_in = open("/dev/tty", "r", encoding="utf-8", errors="ignore")
                except OSError:
                    print(
                        "❌ Error: --interactive requires an interactive terminal (/dev/tty unavailable). "
                        "Use --dry-run, default --update, or --force instead.",
                        file=sys.stderr,
                    )
                    return 1, ""

            if not has_prev_manifest:
                advisories.append(
                    "[ADVISORY] No prior .sdlc/manifest.json baseline found (legacy pre-manifest repo). "
                    "Files matching a past release are upgraded; other changed managed files default to WARN+SKIP "
                    "(pass --interactive or --force to upgrade them after backup)."
                )

            try:
                for rel, src_path in staged_files:
                    ownership = "user-owned" if rel in USER_OWNED_SET else "managed"
                    dst_path = target / rel
                    src_bytes = src_path.read_bytes()
                    src_sha = sha256_bytes(src_bytes)
                    dst_bytes = _read_effective_bytes(rel)

                    if dst_bytes is None and "gates" not in active_set and not force:
                        exists_or_sym = dst_path.exists() or dst_path.is_symlink()
                        if (
                            rel == "docs/plans/00-ROADMAP.md"
                            and not exists_or_sym
                            and not custom_docs_chain_exempts_roadmap(target, git_tracked=tracked)
                        ):
                            upstream_copies.append((rel, src_path, src_sha))
                            upstream_copy_rels.add(rel)
                            advisories.append(
                                f"[ADVISORY] Skipped {rel} because 'gates' is excluded and "
                                f"scripts/check_docs_chain.py does not exempt it; template saved in __UPSTREAM_REF__:{rel}"
                            )
                            continue
                        if (
                            rel in (".sdlc/guard.json", "sdlc-guard.json")
                            and not exists_or_sym
                            and exact_regular_file(target, ".claude/hooks/guard.py", git_tracked=tracked)
                        ):
                            upstream_copies.append((rel, src_path, src_sha))
                            upstream_copy_rels.add(rel)
                            advisories.append(
                                f"[ADVISORY] Omitted dormant {rel} because 'gates' is excluded and "
                                f".claude/hooks/guard.py is active; reference baseline saved in __UPSTREAM_REF__:{rel}"
                            )
                            continue

                    if dst_bytes is None:
                        safety = check_write_safety(
                            target,
                            rel,
                            force=force,
                            virtual_removed=(virtual_removed if dry_run else frozenset()),
                        )
                        if not safety.safe:
                            upstream_copies.append((rel, src_path, src_sha))
                            upstream_copy_rels.add(rel)
                            phase_b_manual.append((rel, safety.detail))
                            actions.append(("WARN+SKIP (modified)", rel, ownership, src_path, dst_path, None))
                            continue
                        actions.append(("CREATE", rel, ownership, src_path, dst_path, src_sha))
                        continue

                    dst_sha = sha256_bytes(dst_bytes)
                    is_unchanged = dst_sha == src_sha
                    if not is_unchanged and rel == "evals/manifest.json":
                        norm_dst = normalize_eval_manifest(dst_bytes)
                        norm_src = normalize_eval_manifest(src_bytes)
                        if norm_dst is not None and norm_dst == norm_src:
                            is_unchanged = True

                    if is_unchanged:
                        actions.append(
                            (
                                "UNCHANGED",
                                rel,
                                ownership,
                                src_path,
                                dst_path,
                                dst_sha if rel == "evals/manifest.json" else src_sha,
                            )
                        )
                        continue

                    if ownership == "user-owned" and rel in pristine_upgrade:
                        actions.append(("UPDATE", rel, ownership, src_path, dst_path, src_sha))
                        continue

                    if ownership == "user-owned":
                        if rel in PRISTINE_UPGRADE:
                            upstream_copies.append((rel, src_path, src_sha))
                            upstream_copy_rels.add(rel)
                            advisories.append(
                                f"[ADVISORY] {rel} was customized, so the new upstream version was not applied; "
                                f"merge it manually from __UPSTREAM_REF__:{rel}"
                            )
                        baseline_user_sha = (prev_files.get(rel) or {}).get("sha256") if has_prev_manifest else None
                        actions.append(("SKIP (user-owned)", rel, ownership, src_path, dst_path, baseline_user_sha))
                        if rel in JSON_CONFIG_SET:
                            try:
                                up_obj = json.loads(src_bytes.decode("utf-8"))
                                cur_obj = json.loads(dst_bytes.decode("utf-8"))
                                miss = _missing_json_keys(up_obj, cur_obj)
                                if miss:
                                    advisories.append(
                                        f"[ADVISORY] {rel} is missing upstream default key(s): {', '.join(miss)}"
                                    )
                            except (UnicodeDecodeError, json.JSONDecodeError):
                                advisories.append(f"[ADVISORY] {rel} could not be parsed as JSON; skipped key diff.")
                        continue

                    # Managed file differs on disk
                    prev_entry = prev_files.get(rel) or {}
                    baseline_sha = prev_entry.get("sha256")
                    unmodified_against_baseline = bool(
                        has_prev_manifest and baseline_sha and baseline_sha == dst_sha
                    ) or (not baseline_sha and known_upstream(rel, dst_bytes))

                    if unmodified_against_baseline or force:
                        actions.append(("UPDATE", rel, ownership, src_path, dst_path, src_sha))
                    elif dry_run or not interactive:
                        upstream_copies.append((rel, src_path, src_sha))
                        upstream_copy_rels.add(rel)
                        actions.append(
                            ("WARN+SKIP (modified)", rel, ownership, src_path, dst_path, baseline_sha or dst_sha)
                        )
                    else:
                        assert tty_in is not None
                        diff_lines = list(
                            difflib.unified_diff(
                                dst_bytes.decode("utf-8", errors="replace").splitlines(keepends=True),
                                src_bytes.decode("utf-8", errors="replace").splitlines(keepends=True),
                                fromfile=f"current/{rel}",
                                tofile=f"upstream/{rel}",
                            )
                        )
                        preview = "".join(diff_lines[:60])
                        print(f"\n--- Modified managed file: {rel} ---")
                        if preview:
                            print(preview.rstrip())
                            if len(diff_lines) > 60:
                                print(f"... ({len(diff_lines) - 60} more diff lines)")
                        while True:
                            sys.stdout.write(
                                f"Apply upstream update to {rel} (old file backed up)? [y/N/d]: "
                            )
                            sys.stdout.flush()
                            ans = tty_in.readline()
                            if not ans:
                                choice = "n"
                                break
                            choice = ans.strip().lower()
                            if choice == "d":
                                print("".join(diff_lines).rstrip())
                                continue
                            break
                        if choice in ("y", "yes"):
                            actions.append(("UPDATE", rel, ownership, src_path, dst_path, src_sha))
                        else:
                            upstream_copies.append((rel, src_path, src_sha))
                            upstream_copy_rels.add(rel)
                            actions.append(
                                ("WARN+SKIP (modified)", rel, ownership, src_path, dst_path, baseline_sha or dst_sha)
                            )
            finally:
                if tty_in is not None:
                    tty_in.close()

            manifest_override_bytes: bytes | None = None
            run_evals_action = next((k for k, r, *_ in actions if r == "evals/run_evals.py"), None)
            if run_evals_action in ("SKIP (user-owned)", "WARN+SKIP (modified)"):
                for idx, (kind, rel, ownership, src_path, dst_path, rec_sha) in enumerate(actions):
                    if rel == "evals/manifest.json" and kind == "UPDATE":
                        old_bytes = _read_effective_bytes(rel)
                        new_bytes = src_path.read_bytes()
                        try:
                            old_obj = json.loads(old_bytes.decode("utf-8")) if old_bytes is not None else None
                            new_obj = json.loads(new_bytes.decode("utf-8"))
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            old_obj = None
                            new_obj = None
                        if isinstance(old_obj, dict) and isinstance(new_obj, dict) and "grader_validation" in old_obj:
                            new_obj["grader_validation"] = old_obj["grader_validation"]
                            merged_bytes = (json.dumps(new_obj, indent=2) + "\n").encode("utf-8")
                            norm_old = normalize_eval_manifest(old_bytes) if old_bytes is not None else None
                            norm_merged = normalize_eval_manifest(merged_bytes)
                            if old_bytes == merged_bytes or (norm_old is not None and norm_old == norm_merged):
                                actions[idx] = (
                                    "UNCHANGED",
                                    rel,
                                    ownership,
                                    src_path,
                                    dst_path,
                                    sha256_bytes(old_bytes or b""),
                                )
                            else:
                                manifest_override_bytes = merged_bytes
                                upstream_copies.append((rel, src_path, rec_sha or sha256_bytes(new_bytes)))
                                upstream_copy_rels.add(rel)
                                advisories.append(
                                    "[ADVISORY] evals/manifest.json preserved existing grader_validation to match customized evals/run_evals.py; "
                                    "merge upstream grader_validation from __UPSTREAM_REF__:evals/manifest.json when upgrading evals/run_evals.py"
                                )
                        break

            for kind, rel, ownership, _src_path, _dst_path, _ in actions:
                counts[kind] += 1
                if kind in ("CREATE", "UPDATE"):
                    replaced_in_phase_b.add(rel)
                    if rel.startswith(".sdlc/scripts/"):
                        moved_sdlc_scripts.add(pathlib.PurePosixPath(rel).name)
                elif kind == "UNCHANGED":
                    unchanged_in_phase_b.add(rel)
                    if rel.startswith(".sdlc/scripts/"):
                        moved_sdlc_scripts.add(pathlib.PurePosixPath(rel).name)
                if kind != "UNCHANGED":
                    print(f"  [{kind}] {rel} ({ownership})")

            if not dry_run:
                for kind, rel, _ownership, src_path, dst_path, _ in actions:
                    if kind not in ("CREATE", "UPDATE"):
                        continue
                    if rel == "evals/manifest.json" and manifest_override_bytes is not None:
                        data_bytes = manifest_override_bytes
                    else:
                        data_bytes = src_path.read_bytes()
                    is_exec = bool(src_path.stat().st_mode & 0o111)
                    if kind == "UPDATE":
                        _backup(rel)
                    wres = safe_write_bytes(
                        target,
                        rel,
                        data_bytes,
                        force=force,
                        backup_root=_ensure_backup_dir(),
                        backed_up=backed_up_rels,
                        executable=is_exec,
                    )
                    if not wres.safe:
                        phase_b_manual.append((rel, wres.detail))
                        continue
                    mutated = True
                    if kind == "CREATE" and rel in (".sdlc/guard.json", "sdlc-guard.json"):
                        legacy_max = detect_legacy_max_number(target)
                        try:
                            guard_obj = json.loads(dst_path.read_text(encoding="utf-8"))
                            if isinstance(guard_obj, dict):
                                guard_changed = False
                                if legacy_max >= 0 and guard_obj.get("legacy_max_number", -1) < legacy_max:
                                    guard_obj["legacy_max_number"] = legacy_max
                                    guard_changed = True
                                if (
                                    guard_obj.get("require_approval_stamp") is True
                                    and guard_obj.get("approval_stamp_since") == ""
                                ):
                                    guard_obj["approval_stamp_since"] = (
                                        dt.date.today() + dt.timedelta(days=1)
                                    ).isoformat()
                                    guard_changed = True
                                if guard_changed:
                                    dst_path.write_text(json.dumps(guard_obj, indent=2) + "\n", encoding="utf-8")
                        except (OSError, json.JSONDecodeError) as exc:
                            advisories.append(
                                f"[ADVISORY] {rel} could not be updated with legacy_max_number / approval_stamp_since ({exc})."
                            )
                    if rel == "evals/eval-config.json":
                        eval_cfg_changed = True
                    elif rel == "evals/manifest.json":
                        eval_manifest_changed = True
                tracked = git_ls_files(target)

        # ----------------------------------------------------------------------
        # Phase C: Post-Classification Invariant Patcher (Preserved Files Only)
        # ----------------------------------------------------------------------
        phase_c_ops: list[tuple[str, str, str]] = []
        phase_c_manual: list[tuple[str, str]] = list(phase_b_manual)
        script_rule = _build_script_layout_rule(moved_sdlc_scripts)

        def _is_preserved(rel: str) -> bool:
            data = _read_effective_bytes(rel)
            if data is None:
                return False
            if not summary_only:
                return rel not in replaced_in_phase_b and rel not in unchanged_in_phase_b
            if rel in USER_OWNED_SET:
                if rel in PRISTINE_UPGRADE and _pristine_effective(rel):
                    return False
                return True
            if force:
                return False
            prev_entry = prev_files.get(rel) or {}
            baseline_sha = prev_entry.get("sha256")
            dst_sha = sha256_bytes(data)
            if has_prev_manifest and baseline_sha and baseline_sha == dst_sha:
                return False
            if not baseline_sha and known_upstream(rel, data):
                return False
            return True

        def _read_preserved_text(rel: str, label: str) -> str | None:
            raw = _read_effective_bytes(rel)
            if raw is None:
                return None
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError:
                advisories.append(f"[ADVISORY] {rel} is not UTF-8; skipped {label}.")
                return None

        def _commit_phase_c(
            rel: str,
            original: str,
            updated: str,
            detail: str,
            *,
            validator: str | None = None,
        ) -> bool:
            nonlocal mutated
            if updated == original:
                return False
            safety = check_write_safety(target, rel, force=force)
            if not safety.safe:
                phase_c_manual.append((rel, safety.detail))
                return False
            if validator == "bash" and not _validate_bash(updated):
                hint = (
                    f"reconcile with __UPSTREAM_REF__:{rel}"
                    if rel in upstream_copy_rels
                    else "fix syntax and migrate paths manually"
                )
                phase_c_manual.append((rel, f"auto-patch failed bash -n validation; kept original untouched ({hint})"))
                return False
            if validator == "python" and not _validate_python(updated):
                hint = (
                    f"reconcile with __UPSTREAM_REF__:{rel}"
                    if rel in upstream_copy_rels
                    else "fix syntax and migrate paths manually"
                )
                phase_c_manual.append((rel, f"auto-patch failed ast.parse validation; kept original untouched ({hint})"))
                return False
            if validator == "json" and not _validate_json(updated):
                hint = (
                    f"reconcile with __UPSTREAM_REF__:{rel}"
                    if rel in upstream_copy_rels
                    else "fix JSON syntax and migrate paths manually"
                )
                phase_c_manual.append((rel, f"auto-patch failed JSON validation; kept original untouched ({hint})"))
                return False
            phase_c_ops.append(("REWRITE", rel, detail))
            if not dry_run:
                wres = safe_write_bytes(
                    target,
                    rel,
                    updated.encode("utf-8"),
                    force=force,
                    backup_root=_ensure_backup_dir(),
                    backed_up=backed_up_rels,
                )
                if not wres.safe:
                    phase_c_ops.pop()
                    phase_c_manual.append((rel, wres.detail))
                    return False
                mutated = True
            return True

        # C.1 Preserved Bash scripts in <scripts_dir_rel>/*.sh
        sh_candidates = {f"{scripts_dir_rel}/{n}" for n in SDLC_SCRIPT_NAMES if n.endswith(".sh")}
        if is_physical_dir(target, scripts_dir_rel):
            sh_candidates |= {
                p.relative_to(target).as_posix()
                for p in (target / scripts_dir_rel).glob("*.sh")
                if p.is_file() and not p.is_symlink()
            }
        _tidy_bash_root_block = (
            'SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\n'
            'if [ "$(basename "$SCRIPT_DIR")" = "scripts" ] && [ "$(basename "$(dirname "$SCRIPT_DIR")")" = ".sdlc" ]; then\n'
            '    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"\n'
            'else\n'
            '    ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"\n'
            'fi'
        )
        for rel in sorted(sh_candidates):
            if not _is_preserved(rel):
                continue
            text = _read_preserved_text(rel, "script migration")
            if text is None:
                continue
            updated = text
            if layout == "tidy":
                if "SCRIPT_DIR}/../.." not in updated and 'SCRIPT_DIR"/../..' not in updated:
                    updated = re.sub(
                        r'''(?m)^ROOT_DIR="\$\(cd "\$\(dirname "\$\{BASH_SOURCE\[0\]\}"\)/\.\." && pwd\)"$''',
                        _tidy_bash_root_block,
                        updated,
                    )
                    if "SCRIPT_DIR}/../.." not in updated:
                        updated = re.sub(
                            r'''(?m)^ROOT_DIR="\$\(cd "\$\{?SCRIPT_DIR\}?/\.\." && pwd\)"$''',
                            _tidy_bash_root_block,
                            updated,
                        )
                if script_rule is not None:
                    updated = script_rule[0].sub(script_rule[1], updated)
                for pat, target_cfg in LAYOUT_CONFIG_RULES:
                    if target_cfg not in text:
                        updated = pat.sub(target_cfg, updated)
                if "docs/REVIEW.md" not in text:
                    updated = REVIEW_LAYOUT_RULE[0].sub(REVIEW_LAYOUT_RULE[1], updated)
                if rel.endswith("/verify.sh") and script_rule is not None:
                    if "for script in .sdlc/scripts/*.sh" not in updated:
                        updated = updated.replace(
                            "for script in scripts/*.sh",
                            "for script in .sdlc/scripts/*.sh scripts/*.sh",
                        )
                    if "for pyfile in .sdlc/scripts/*.py" not in updated:
                        updated = updated.replace(
                            "for pyfile in scripts/*.py",
                            "for pyfile in .sdlc/scripts/*.py scripts/*.py",
                        )
            if rel.endswith("/check-artifacts.sh"):
                def _rewrite_req_dirs(m: re.Match[str]) -> str:
                    tokens = re.findall(r'"[^"]*"|\'[^\']*\'|\S+', m.group(1))
                    out_toks: list[str] = []
                    seen_toks: set[str] = set()
                    for tok in tokens:
                        mapped = tok
                        if tok in ('".gemini/skills"', "'.gemini/skills'", ".gemini/skills"):
                            mapped = tok.replace(".gemini/skills", ".agents/skills")
                        elif tok in ('".gemini/agents"', "'.gemini/agents'", ".gemini/agents"):
                            mapped = tok.replace(".gemini/agents", ".agents/agents")
                        key = mapped.strip("\"'")
                        if key not in seen_toks:
                            seen_toks.add(key)
                            out_toks.append(mapped)
                    return "REQUIRED_DIRS=(" + " ".join(out_toks) + ")"

                updated = re.sub(r"REQUIRED_DIRS=\(([^)]*)\)", _rewrite_req_dirs, updated)
            _commit_phase_c(rel, text, updated, "script root-depth, path, and retired-surface migration", validator="bash")

        # C.2 Preserved Python scripts in <scripts_dir_rel>/*.py
        py_candidates = {f"{scripts_dir_rel}/{n}" for n in SDLC_SCRIPT_NAMES if n.endswith(".py")}
        if is_physical_dir(target, scripts_dir_rel):
            py_candidates |= {
                p.relative_to(target).as_posix()
                for p in (target / scripts_dir_rel).glob("*.py")
                if p.is_file() and not p.is_symlink()
            }
        for rel in sorted(py_candidates):
            if not _is_preserved(rel):
                continue
            text = _read_preserved_text(rel, "python script migration")
            if text is None:
                continue
            updated = text
            if layout == "tidy":
                if (
                    "_resolve_repo_root" not in updated
                    and "_resolve_default_root" not in updated
                    and "_default_repo_root" not in updated
                    and ".parent.parent.parent" not in updated
                    and 'if _p.name == "scripts" and _p.parent.name == ".sdlc"' not in updated
                ):
                    updated = updated.replace(
                        "pathlib.Path(__file__).resolve().parent.parent",
                        '((lambda _p: _p.parent.parent if _p.name == "scripts" and _p.parent.name == ".sdlc" else _p.parent)(pathlib.Path(__file__).resolve().parent))',
                    )
                    updated = re.sub(
                        r"(?<!pathlib\.)Path\(__file__\)\.resolve\(\)\.parent\.parent",
                        '((lambda _p: _p.parent.parent if _p.name == "scripts" and _p.parent.name == ".sdlc" else _p.parent)(Path(__file__).resolve().parent))',
                        updated,
                    )
                if not _has_tidy_cfg(updated, "bands.yaml"):
                    updated = updated.replace('/ "bands.yaml"', '/ ".sdlc" / "bands.yaml"').replace(
                        "/ 'bands.yaml'", "/ '.sdlc' / 'bands.yaml'"
                    )
                if not _has_tidy_cfg(updated, "surface.json"):
                    updated = updated.replace('/ "sdlc-surface.json"', '/ ".sdlc" / "surface.json"').replace(
                        "/ 'sdlc-surface.json'", "/ '.sdlc' / 'surface.json'"
                    )
                if not _has_tidy_cfg(updated, "guard.json"):
                    updated = updated.replace('/ "sdlc-guard.json"', '/ ".sdlc" / "guard.json"').replace(
                        "/ 'sdlc-guard.json'", "/ '.sdlc' / 'guard.json'"
                    )
                if not _has_tidy_cfg(updated, "boundaries.json"):
                    updated = (
                        updated.replace('/ "boundaries.json"', '/ ".sdlc" / "boundaries.json"')
                        .replace("/ 'boundaries.json'", "/ '.sdlc' / 'boundaries.json'")
                        .replace('default="boundaries.json"', 'default=".sdlc/boundaries.json"')
                        .replace("default='boundaries.json'", "default='.sdlc/boundaries.json'")
                    )
                if not _has_tidy_cfg(updated, "live-suites.json"):
                    updated = (
                        updated.replace('/ "live-suites.json"', '/ ".sdlc" / "live-suites.json"')
                        .replace("/ 'live-suites.json'", "/ '.sdlc' / 'live-suites.json'")
                        .replace('default="live-suites.json"', 'default=".sdlc/live-suites.json"')
                        .replace("default='live-suites.json'", "default='.sdlc/live-suites.json'")
                    )
                if ".sdlc" not in text and (layout_from == "legacy" or updated != text):
                    updated = _apply_layout_rules(updated, script_rule=script_rule, script_only=True)
            if rel.endswith("/check_agents_md.py"):
                def _rewrite_primary_directives(m: re.Match[str]) -> str:
                    block = m.group(0)
                    if any(tok in block for tok in ('"GEMINI.md"', "'GEMINI.md'", '"CODEX.md"', "'CODEX.md'")):
                        return 'PRIMARY_DIRECTIVES = ("AGENTS.md", "CLAUDE.md", "DSH.md")'
                    return block

                updated = re.sub(
                    r"(?ms)^PRIMARY_DIRECTIVES\s*=\s*\([^)]*\)",
                    _rewrite_primary_directives,
                    updated,
                )
            _commit_phase_c(
                rel, text, updated, "python script root-depth, path, and retired-surface migration", validator="python"
            )

        # C.3 Preserved Hooks, Settings, Workflows, and Evals
        if layout == "tidy":
            for rel in (".githooks/pre-commit", ".githooks/pre-push"):
                if not _is_preserved(rel):
                    continue
                text = _read_preserved_text(rel, "hook path migration")
                if text is None:
                    continue
                updated = _apply_layout_rules(text, script_rule=script_rule)
                _commit_phase_c(rel, text, updated, "tidy hook path migration", validator="bash")

            for rel in (".claude/settings.json", ".agents/hooks.json"):
                if not _is_preserved(rel):
                    continue
                text = _read_preserved_text(rel, "hook settings path migration")
                if text is None:
                    continue
                updated = _apply_layout_rules(text, script_rule=script_rule)
                _commit_phase_c(rel, text, updated, "tidy hook config path migration", validator="json")

        for rel in (
            ".github/workflows/artifact-integrity.yml",
            ".github/workflows/ai-evals.yml",
            ".github/workflows/ai-pr-review.yml",
            ".github/workflows/sdlc-ci.yml",
        ):
            if not _is_preserved(rel):
                continue
            text = _read_preserved_text(rel, "workflow migration")
            if text is None:
                continue
            updated = text
            if layout == "tidy":
                updated = _apply_layout_rules(
                    updated,
                    script_rule=script_rule,
                    include_review=(rel != ".github/workflows/ai-evals.yml"),
                )
            updated = re.sub(r"(--[^\n]*?)\s+\.gemini(?=\s|$)", r"\1", updated)
            if rel == ".github/workflows/ai-evals.yml":
                updated = _patch_ai_evals_workflow(updated, layout == "tidy")
            _commit_phase_c(rel, text, updated, "workflow path and retired-surface migration")

        if _is_preserved("evals/run_evals.py"):
            text = _read_preserved_text("evals/run_evals.py", "eval runner migration")
            if text is not None:
                updated = text
                if layout == "tidy":
                    updated = _apply_layout_rules(updated, script_rule=script_rule, script_only=True)
                    if (
                        script_rule is not None
                        and '/ ".sdlc" / "scripts" / script_name' not in updated
                        and "/ '.sdlc' / 'scripts' / script_name" not in updated
                        and 'root_dir / "scripts" / script_name' in updated
                    ):
                        updated = updated.replace(
                            'root_dir / "scripts" / script_name',
                            '(root_dir / ".sdlc" / "scripts" / script_name if (root_dir / ".sdlc" / "scripts" / script_name).is_file() else root_dir / "scripts" / script_name)',
                        )
                updated = updated.replace('"GEMINI.md"', '"AGENTS.md"').replace("'GEMINI.md'", "'AGENTS.md'")
                _commit_phase_c("evals/run_evals.py", text, updated, "eval runner path migration", validator="python")

        if _is_preserved("evals/eval-config.json"):
            text = _read_preserved_text("evals/eval-config.json", "eval config migration")
            if text is not None:
                updated = _apply_layout_rules(text, script_rule=script_rule) if layout == "tidy" else text
                updated = updated.replace(".gemini/skills", ".agents/skills").replace(".gemini/agents", ".agents/agents")
                if _commit_phase_c("evals/eval-config.json", text, updated, "eval config path migration", validator="json"):
                    eval_cfg_changed = True

        if _is_preserved("evals/manifest.json"):
            text = _read_preserved_text("evals/manifest.json", "eval manifest scan_dirs migration")
            if text is not None:
                try:
                    em_obj = json.loads(text)
                except json.JSONDecodeError:
                    hint_msg = (
                        "reconcile with __UPSTREAM_REF__:evals/manifest.json"
                        if "evals/manifest.json" in upstream_copy_rels
                        else "fix JSON syntax manually"
                    )
                    phase_c_manual.append(("evals/manifest.json", f"could not parse JSON for scan_dirs migration ({hint_msg})"))
                    em_obj = None
                if isinstance(em_obj, dict):
                    ac = em_obj.get("anti_contamination")
                    if isinstance(ac, dict) and isinstance(ac.get("scan_dirs"), list):
                        new_dirs: list[object] = []
                        seen_dirs: set[str] = set()
                        changed_dirs = False
                        for item in ac["scan_dirs"]:
                            mapped = item
                            if item == ".gemini/skills":
                                mapped = ".agents/skills"
                                changed_dirs = True
                            elif item == ".gemini/agents":
                                mapped = ".agents/agents"
                                changed_dirs = True
                            if isinstance(mapped, str):
                                if mapped in seen_dirs:
                                    changed_dirs = True
                                    continue
                                seen_dirs.add(mapped)
                            new_dirs.append(mapped)
                        if changed_dirs:
                            ac["scan_dirs"] = new_dirs
                            updated = json.dumps(em_obj, indent=2) + "\n"
                            if _commit_phase_c(
                                "evals/manifest.json", text, updated, "eval manifest scan_dirs migration", validator="json"
                            ):
                                eval_manifest_changed = True

        if _is_preserved("evals/README.md"):
            text = _read_preserved_text("evals/README.md", "eval README migration")
            if text is not None:
                updated = _apply_layout_rules(text, script_rule=script_rule) if layout == "tidy" else text
                updated = updated.replace(".gemini/skills", ".agents/skills").replace(".gemini/agents", ".agents/agents")
                _commit_phase_c("evals/README.md", text, updated, "eval README path migration")

        # C.4 User-Owned JSON Configs
        if layout == "tidy":
            has_non_sdlc_scripts, has_non_sdlc_py_scripts = _detect_remaining_non_sdlc_scripts(
                target,
                layout=layout,
                dry_run=dry_run,
                virtual_removed=virtual_removed,
            )

            if _is_preserved(".sdlc/guard.json"):
                text = _read_preserved_text(".sdlc/guard.json", "guard config migration")
                if text is not None:
                    try:
                        guard_obj = json.loads(text)
                    except json.JSONDecodeError:
                        guard_obj = None
                    if isinstance(guard_obj, dict):
                        changed_g = False
                        prefixes = guard_obj.get("code_prefixes")
                        if (
                            moved_sdlc_scripts
                            and isinstance(prefixes, list)
                            and "scripts/" in prefixes
                            and ".sdlc/scripts/" not in prefixes
                        ):
                            prefixes.append(".sdlc/scripts/")
                            changed_g = True
                        protected = guard_obj.get("protected_paths")
                        if isinstance(protected, list):
                            new_prot: list[object] = []
                            seen_p: set[str] = set()
                            for item in protected:
                                if isinstance(item, str):
                                    mapped = _apply_layout_rules(item, script_rule=script_rule)
                                    if mapped != item:
                                        changed_g = True
                                    if mapped in seen_p:
                                        changed_g = True
                                        continue
                                    seen_p.add(mapped)
                                    new_prot.append(mapped)
                                else:
                                    new_prot.append(item)
                            if changed_g:
                                guard_obj["protected_paths"] = new_prot
                        if changed_g:
                            _commit_phase_c(
                                ".sdlc/guard.json",
                                text,
                                json.dumps(guard_obj, indent=2) + "\n",
                                "add .sdlc/scripts/ and update moved paths",
                                validator="json",
                            )

            if _is_preserved(".sdlc/surface.json"):
                text = _read_preserved_text(".sdlc/surface.json", "surface config migration")
                if text is not None:
                    try:
                        surf_obj = json.loads(text)
                    except json.JSONDecodeError:
                        surf_obj = None
                    if isinstance(surf_obj, dict):
                        changed_s = False
                        reg_triggers = surf_obj.get("registry_triggers")
                        if isinstance(reg_triggers, list):
                            for entry in reg_triggers:
                                if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                                    mapped = _apply_layout_rules(entry["path"], script_rule=script_rule)
                                    if mapped != entry["path"]:
                                        entry["path"] = mapped
                                        changed_s = True
                        dir_triggers = surf_obj.get("surface_dir_triggers")
                        if moved_sdlc_scripts and isinstance(dir_triggers, list):
                            existing_paths = {e.get("path") for e in dir_triggers if isinstance(e, dict)}
                            if ".sdlc/scripts/" not in existing_paths:
                                to_append: list[dict[str, Any]] = []
                                for entry in dir_triggers:
                                    if isinstance(entry, dict) and entry.get("path") == "scripts/":
                                        if not has_non_sdlc_scripts:
                                            entry["path"] = ".sdlc/scripts/"
                                        else:
                                            to_append.append(
                                                {"path": ".sdlc/scripts/", "section": entry.get("section", "")}
                                            )
                                        existing_paths.add(".sdlc/scripts/")
                                        changed_s = True
                                        break
                                dir_triggers.extend(to_append)
                        if changed_s:
                            _commit_phase_c(
                                ".sdlc/surface.json",
                                text,
                                json.dumps(surf_obj, indent=2) + "\n",
                                "migrate surface triggers to .sdlc/",
                                validator="json",
                            )

            if _is_preserved(".sdlc/live-suites.json"):
                text = _read_preserved_text(".sdlc/live-suites.json", "live-suites config migration")
                if text is not None:
                    try:
                        live_obj = json.loads(text)
                    except json.JSONDecodeError:
                        live_obj = None
                    if isinstance(live_obj, dict) and isinstance(live_obj.get("suites"), dict):
                        changed_l = False
                        for suite in live_obj["suites"].values():
                            if not isinstance(suite, dict):
                                continue
                            cmd = suite.get("command")
                            if isinstance(cmd, list):
                                new_cmd = [
                                    _apply_layout_rules(x, script_rule=script_rule, script_only=True)
                                    if isinstance(x, str)
                                    else x
                                    for x in cmd
                                ]
                                if new_cmd != cmd:
                                    suite["command"] = new_cmd
                                    changed_l = True
                            elif isinstance(cmd, str):
                                new_cmd_s = _apply_layout_rules(cmd, script_rule=script_rule, script_only=True)
                                if new_cmd_s != cmd:
                                    suite["command"] = new_cmd_s
                                    changed_l = True
                            globs = suite.get("dependency_globs")
                            if moved_sdlc_scripts and isinstance(globs, list):
                                new_globs = [
                                    _apply_layout_rules(g, script_rule=script_rule, script_only=True)
                                    if isinstance(g, str)
                                    else g
                                    for g in globs
                                ]
                                if "scripts/*.py" in new_globs and ".sdlc/scripts/*.py" not in new_globs:
                                    if not has_non_sdlc_py_scripts:
                                        new_globs = [
                                            ".sdlc/scripts/*.py" if g == "scripts/*.py" else g for g in new_globs
                                        ]
                                    else:
                                        new_globs.append(".sdlc/scripts/*.py")
                                if new_globs != globs:
                                    suite["dependency_globs"] = new_globs
                                    changed_l = True
                        if changed_l:
                            _commit_phase_c(
                                ".sdlc/live-suites.json",
                                text,
                                json.dumps(live_obj, indent=2) + "\n",
                                "migrate live suite commands and globs to .sdlc/",
                                validator="json",
                            )

        # C.5 User-Owned .gitignore, Makefile, Directives & Living Docs
        if _is_preserved(".gitignore"):
            text = _read_preserved_text(".gitignore", ".claude/* and .sdlc/.backup/ normalization")
            if text is not None:
                lines = text.splitlines()
                trailing_nl = text.endswith("\n")
                if any(line.strip() == ".claude/*" for line in lines):
                    filtered = [
                        line
                        for line in lines
                        if not re.match(r"^\s*!\.claude/(commands|agents|skills)(/.*)?$", line)
                    ]
                    anchor_idx = None
                    for i, line in enumerate(filtered):
                        if line.strip() == "!.claude/settings.json":
                            anchor_idx = i
                            break
                    if anchor_idx is None:
                        for i, line in enumerate(filtered):
                            if line.strip() == ".claude/*":
                                anchor_idx = i
                                break
                    if anchor_idx is not None:
                        filtered[anchor_idx + 1 : anchor_idx + 1] = ["!.claude/skills", "!.claude/agents"]
                    lines = filtered
                updated = "\n".join(lines) + ("\n" if (trailing_nl or lines) else "")
                if ".sdlc/.backup/" not in updated:
                    if updated and not updated.endswith("\n"):
                        updated += "\n"
                    updated += "\n# SDLC updater backups\n.sdlc/.backup/\n"
                if "evals/last-results.json" not in updated:
                    if updated and not updated.endswith("\n"):
                        updated += "\n"
                    updated += "\n# Ephemeral AI eval history\nevals/last-results.json\n"
                _commit_phase_c(
                    ".gitignore",
                    text,
                    updated,
                    "normalize .claude/* symlink rules and exclude .sdlc/.backup/ and evals/last-results.json",
                )

        if layout == "tidy" and _is_preserved("Makefile"):
            text = _read_preserved_text("Makefile", "Makefile tidy path migration")
            if text is not None:
                updated = _apply_layout_rules(text, script_rule=script_rule)
                if moved_sdlc_scripts:
                    updated = re.sub(
                        r"(?m)^(SDLC_SCRIPTS\s*(?:\?|:)?=\s*)scripts\s*$",
                        r"\1.sdlc/scripts",
                        updated,
                    )
                updated = re.sub(
                    r"(?m)^(BOUNDARIES_CFG\s*(?:\?|:)?=\s*)boundaries\.json\s*$",
                    r"\1.sdlc/boundaries.json",
                    updated,
                )
                updated = re.sub(
                    r"(?m)^(SURFACE_CFG\s*(?:\?|:)?=\s*)sdlc-surface\.json\s*$",
                    r"\1.sdlc/surface.json",
                    updated,
                )
                _commit_phase_c("Makefile", text, updated, "legacy layout paths -> .sdlc/")

        for rel in DIRECTIVE_AND_LIVING_DOCS:
            if not _is_preserved(rel):
                continue
            text = _read_preserved_text(rel, "retired-surface and layout path rewrite")
            if text is None:
                continue
            updated = text
            for old, new in TEXT_REWRITES.get(rel, ()):
                updated = updated.replace(old, new)
            if layout == "tidy":
                updated = _apply_layout_rules(
                    updated,
                    script_rule=script_rule,
                    include_review=(rel != "docs/REVIEW.md"),
                )
            for old, new in (
                (".gemini/skills/", ".agents/skills/"),
                (".gemini/agents/", ".agents/agents/"),
                (".gemini/hooks.json", ".agents/hooks.json"),
                (".claude/agents/verifier.md", ".agents/agents/verifier.md"),
            ):
                updated = updated.replace(old, new)
            _commit_phase_c(rel, text, updated, "retired-surface and layout path migration")
            if rel == "CLAUDE.md" and not any(line.strip() == "@AGENTS.md" for line in updated.splitlines()):
                hint_msg = (
                    "merge '@AGENTS.md' from __UPSTREAM_REF__:CLAUDE.md"
                    if "CLAUDE.md" in upstream_copy_rels
                    else "add '@AGENTS.md' import line"
                )
                phase_c_manual.append(("CLAUDE.md", f"customized CLAUDE.md is missing '@AGENTS.md' ({hint_msg})"))
            if rel == "AGENTS.md" and "## SDLC Trigger Matrix" not in updated:
                hint_msg = (
                    "merge '## SDLC Trigger Matrix' from __UPSTREAM_REF__:AGENTS.md"
                    if "AGENTS.md" in upstream_copy_rels
                    else "add '## SDLC Trigger Matrix' section"
                )
                phase_c_manual.append(("AGENTS.md", f"customized AGENTS.md is missing '## SDLC Trigger Matrix' ({hint_msg})"))

        if summary_only:
            n_moves = sum(1 for k, _, _ in phase_a_ops if k == "MOVE")
            n_removes = sum(1 for k, _, _ in phase_a_ops if k == "REMOVE")
            n_rewrites = len(phase_c_ops)
            n_manuals = len(phase_a_manual) + len(phase_c_manual)
            if n_moves == 0 and n_removes == 0 and n_rewrites == 0 and n_manuals == 0:
                return 0, "none detected"
            return 0, f"{n_moves} migrate · {n_removes} remove · {n_rewrites} rewrite · {n_manuals} manual merge"

        # ----------------------------------------------------------------------
        # Post-Phase-C Finalizers
        # ----------------------------------------------------------------------
        surfaces_report = ""
        resolved_upstream_paths: dict[str, str] = {}

        if dry_run:
            if (target / ".git").exists() and (is_physical_dir(target, ".githooks") or ".githooks" in required_dirs):
                configure_conditional_hooks_path(
                    target,
                    scripts_dir_rel=scripts_dir_rel,
                    dry_run=True,
                    force=force,
                    activate_hooks=activate_hooks,
                    no_hooks=no_hooks,
                    mode_flag="--update",
                    advisories=advisories,
                )
        else:
            # 1. Refresh evals/manifest.json dataset hashes if eval-config or eval-manifest changed
            if "gates" in active_set and (eval_cfg_changed or eval_manifest_changed) and exact_regular_file(
                target, "evals/manifest.json"
            ):
                audit_script = target / scripts_dir_rel / "audit_eval_integrity.py"
                if exact_regular_file(target, f"{scripts_dir_rel}/audit_eval_integrity.py"):
                    _backup("evals/manifest.json")
                    before_em = (target / "evals" / "manifest.json").read_bytes()
                    subprocess.run(
                        [sys.executable, str(audit_script), "--repo", str(target), "--update-manifest"],
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                    if (target / "evals" / "manifest.json").read_bytes() != before_em:
                        mutated = True

            # 2. Sync agent symlinks and tool adapters
            surfaces_script = target / scripts_dir_rel / "agent_surfaces.py"
            if (
                "surfaces" in active_set
                and not abort_agents
                and exact_regular_file(target, f"{scripts_dir_rel}/agent_surfaces.py")
            ):
                sync_tools = ",".join(t for t in tools if t in ("codex", "copilot"))
                sync_res = subprocess.run(
                    [sys.executable, str(surfaces_script), "sync", "--root", str(target), "--tools", sync_tools],
                    check=False,
                    capture_output=True,
                    text=True,
                )
                if any(line.startswith(("linked ", "wrote ", "removed ")) for line in sync_res.stdout.splitlines()):
                    mutated = True

            # 3. Stamp freshly created docs/FEATURE-MAP.md
            fmap = target / "docs" / "FEATURE-MAP.md"
            if (
                any(kind == "CREATE" and rel == "docs/FEATURE-MAP.md" for kind, rel, *_ in actions)
                and exact_regular_file(target, "docs/FEATURE-MAP.md")
            ):
                head = subprocess.run(
                    ["git", "-C", str(target), "rev-parse", "--short", "HEAD"],
                    capture_output=True,
                    text=True,
                    check=False,
                ).stdout.strip()
                if head:
                    fmap.write_text(fmap.read_text(encoding="utf-8").replace("`0000000`", f"`{head}`"), encoding="utf-8")
                    print(f"  [STAMP] docs/FEATURE-MAP.md verified against {head}")
                    mutated = True

            # 4. Generate / refresh docs/INDEX.md when gates active
            index_script = target / scripts_dir_rel / "generate_docs_index.py"
            if "gates" in active_set and exact_regular_file(target, f"{scripts_dir_rel}/generate_docs_index.py"):
                if not (target / "docs" / "INDEX.md").is_file():
                    gen = subprocess.run(
                        [sys.executable, str(index_script), "--repo", str(target)],
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                    if gen.returncode == 0:
                        print("  [CREATE] docs/INDEX.md (generated)")
                        mutated = True
                    else:
                        advisories.append(
                            f"[ADVISORY] {scripts_dir_rel}/generate_docs_index.py failed (exit {gen.returncode}); docs/INDEX.md not generated."
                        )
                else:
                    stale = subprocess.run(
                        [sys.executable, str(index_script), "--repo", str(target), "--check"],
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                    if stale.returncode != 0:
                        before_idx = (
                            (target / "docs" / "INDEX.md").read_bytes()
                            if (target / "docs" / "INDEX.md").is_file()
                            else b""
                        )
                        gen = subprocess.run(
                            [sys.executable, str(index_script), "--repo", str(target)],
                            check=False,
                            capture_output=True,
                            text=True,
                        )
                        if gen.returncode == 0:
                            after_idx = (
                                (target / "docs" / "INDEX.md").read_bytes()
                                if (target / "docs" / "INDEX.md").is_file()
                                else b""
                            )
                            if after_idx != before_idx:
                                print("  [UPDATE] docs/INDEX.md (regenerated)")
                                mutated = True
                        else:
                            advisories.append(
                                f"[ADVISORY] {scripts_dir_rel}/generate_docs_index.py failed (exit {gen.returncode}); docs/INDEX.md not regenerated."
                            )

            # 5. Conditional git core.hooksPath
            if configure_conditional_hooks_path(
                target,
                scripts_dir_rel=scripts_dir_rel,
                dry_run=False,
                force=force,
                activate_hooks=activate_hooks,
                no_hooks=no_hooks,
                mode_flag="--update",
                advisories=advisories,
            ):
                mutated = True

            # 6. Conditional upstream/ reference copies
            for rel, src_path, src_sha in upstream_copies:
                existing_snap = _find_existing_upstream_snapshot(target, rel, src_sha)
                if mutated or existing_snap is None:
                    up_dest = _ensure_backup_dir() / "upstream" / rel
                    up_dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_path, up_dest)
                    resolved_upstream_paths[rel] = up_dest.relative_to(target).as_posix()
                else:
                    resolved_upstream_paths[rel] = existing_snap

            # 7. Idempotent .sdlc/manifest.json write
            new_files_map: dict[str, dict[str, Any]] = dict(prev_files)
            action_by_rel: dict[str, str] = {}
            phase_c_rewritten = {rel for _, rel, _ in phase_c_ops}
            for kind, rel, ownership, src_path, dst_path, recorded_sha in actions:
                action_by_rel[rel] = kind
                if kind in ("CREATE", "UPDATE", "UNCHANGED"):
                    new_files_map[rel] = {"sha256": recorded_sha, "ownership": ownership}
                elif kind == "SKIP (user-owned)":
                    final_sha = recorded_sha
                    if rel in phase_c_rewritten and exact_regular_file(target, rel):
                        on_disk_sha = sha256_bytes(dst_path.read_bytes())
                        if on_disk_sha == sha256_bytes(src_path.read_bytes()):
                            final_sha = on_disk_sha
                    new_files_map[rel] = {"sha256": final_sha, "ownership": ownership}
                elif kind == "WARN+SKIP (modified)" and rel in phase_c_rewritten and exact_regular_file(target, rel):
                    on_disk_sha = sha256_bytes(dst_path.read_bytes())
                    if on_disk_sha == sha256_bytes(src_path.read_bytes()):
                        new_files_map[rel] = {"sha256": on_disk_sha, "ownership": ownership}

            if "gates" in active_set and action_by_rel.get("evals/manifest.json") in ("CREATE", "UPDATE", "UNCHANGED"):
                em_path = target / "evals" / "manifest.json"
                if exact_regular_file(target, "evals/manifest.json"):
                    new_files_map["evals/manifest.json"] = {
                        "sha256": sha256_bytes(em_path.read_bytes()),
                        "ownership": "managed",
                    }
            for rel in list(new_files_map):
                p = target / rel
                if not (p.exists() or p.is_symlink()) or (p.is_dir() and not p.is_symlink()):
                    del new_files_map[rel]
            for rel in (".claude/skills", ".claude/agents"):
                p = target / rel
                if p.is_symlink():
                    new_files_map[rel] = {"ownership": "managed", "symlink_target": os.readlink(p)}

            updated_manifest = build_manifest_dict(
                root=target,
                layout=layout,
                version=resolve_bootstrap_version(),
                project_name=project_name,
                stack=stack,
                detected_stacks=detected_stacks,
                components=active_components,
                with_live_gate=with_live_gate,
                with_eval_integrity=with_eval_integrity,
                with_ci=with_ci,
                tools=tools,
                files_map=new_files_map,
            )

            def _without_ts(obj: dict[str, Any] | None) -> dict[str, Any] | None:
                if obj is None:
                    return None
                return {k: v for k, v in obj.items() if k != "updated_at"}

            if (
                mutated
                or existing_manifest_obj is None
                or _without_ts(updated_manifest) != _without_ts(existing_manifest_obj)
            ):
                write_manifest_atomic(prev_manifest_path, updated_manifest)

            # 8. Agent surfaces check
            if "surfaces" in active_set and exact_regular_file(target, f"{scripts_dir_rel}/agent_surfaces.py"):
                chk = subprocess.run(
                    [sys.executable, str(surfaces_script), "check", "--root", str(target)],
                    check=False,
                    capture_output=True,
                    text=True,
                )
                surfaces_report = chk.stdout.strip()

        def _resolve_upstream_refs(msg: str) -> str:
            def _sub(m: re.Match[str]) -> str:
                rel_key = m.group(1)
                return resolved_upstream_paths.get(
                    rel_key, f".sdlc/.backup/{timestamp}/upstream/{rel_key}"
                )

            return re.sub(r"__UPSTREAM_REF__:([^\s)]+)", _sub, msg)

        if phase_c_ops or phase_c_manual:
            for kind, rel, detail in phase_c_ops:
                print(f"  [{kind}] {rel} ({detail})")
            for rel, msg in phase_c_manual:
                print(f"  [MANUAL MIGRATION] {rel}: {_resolve_upstream_refs(msg)}")

        print("")
        print("Update Summary:")
        print(f"  Layout        : {layout}")
        print(f"  CREATE        : {counts['CREATE']}")
        print(f"  UPDATE        : {counts['UPDATE']}")
        print(f"  UNCHANGED     : {counts['UNCHANGED']}")
        print(f"  REWRITE       : {len(phase_c_ops)}")
        print(f"  WARN+SKIP     : {counts['WARN+SKIP (modified)']}")
        print(f"  SKIP(user)    : {counts['SKIP (user-owned)']}")
        if backup_dir is not None and backup_dir.exists():
            print(f"  Backup        : {backup_dir.relative_to(target).as_posix()}/")
        for adv in advisories:
            print(f"  {_resolve_upstream_refs(adv)}")
        if not dry_run and surfaces_report:
            print("Agent surfaces check:")
            for line in surfaces_report.splitlines():
                print(f"  {line}")
        if counts["WARN+SKIP (modified)"] > 0 and dry_run:
            print("  [DRY-RUN] Zero files modified.")
        elif counts["WARN+SKIP (modified)"] > 0 and not force:
            print(
                "  [WARN] Locally modified/pre-manifest managed files were skipped. "
                "Re-run with --interactive or --force (after reviewing --dry-run) to apply."
            )
        return 0, ""
    finally:
        if staging_tmp_obj is not None:
            staging_tmp_obj.cleanup()
        if hooks_tmp_dir is not None and hooks_tmp_dir.exists():
            shutil.rmtree(hooks_tmp_dir, ignore_errors=True)


def _required_dirs_for(layout: str, components: set[str]) -> list[str]:
    scripts_dir_rel = LAYOUT_PATHS[layout]["scripts_dir"]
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
    if "gates" in components:
        dirs.extend(["evals", scripts_dir_rel, ".githooks"])
    if "ci" in components:
        dirs.append(".github/workflows")
    return dirs


def _detect_remaining_non_sdlc_scripts(
    target: pathlib.Path,
    *,
    layout: str,
    dry_run: bool,
    virtual_removed: set[str],
) -> tuple[bool, bool]:
    scripts_dir = target / "scripts"
    if not scripts_dir.is_dir():
        return False, False
    sdlc_script_rels = {f"scripts/{n}" for n in SDLC_SCRIPT_NAMES}
    has_any = False
    has_py = False
    for p in scripts_dir.rglob("*"):
        if not p.is_file() or p.is_symlink() or "__pycache__" in p.parts:
            continue
        rel = p.relative_to(target).as_posix()
        if dry_run and rel in virtual_removed:
            continue
        if layout == "tidy" and rel in sdlc_script_rels:
            continue
        has_any = True
        if p.suffix == ".py":
            has_py = True
    return has_any, has_py


def compute_migration_summary(
    target: pathlib.Path,
    *,
    layout: str = "tidy",
    layout_from: str = "tidy",
    project_name: str = "",
    stack: str = "generic",
    detected_stacks: Sequence[str] = (),
    tools: Sequence[str] = ("antigravity", "claude"),
    with_live_gate: bool = False,
    with_eval_integrity: bool = False,
    with_ci: bool = True,
    force: bool = False,
    components: Sequence[str] | None = None,
    payload_source: pathlib.Path | None = None,
) -> str:
    """Compute staging-free Phase A/C migration summary string for the update wizard."""
    eff_components = list(components) if components is not None else list(VALID_COMPONENTS)
    if not with_ci and "ci" in eff_components:
        eff_components = [c for c in eff_components if c != "ci"]
    elif with_ci and "ci" not in eff_components:
        eff_components.append("ci")
    _, summary = _execute_update(
        target,
        layout=layout,
        layout_from=layout_from,
        project_name=project_name or target.resolve().name,
        stack=stack,
        detected_stacks=detected_stacks,
        tools=tools,
        with_live_gate=with_live_gate,
        with_eval_integrity=with_eval_integrity,
        with_ci=with_ci,
        components=eff_components,
        dry_run=True,
        interactive=False,
        force=force,
        activate_hooks=False,
        no_hooks=False,
        summary_only=True,
        payload_source=payload_source,
    )
    return summary


def run_update(
    target: pathlib.Path,
    *,
    layout: str | None = None,
    layout_from: str | None = None,
    project_name: str | None = None,
    stack: str | None = None,
    detected_stacks: Sequence[str] | None = None,
    tools: Sequence[str] | None = None,
    with_live_gate: bool | None = None,
    with_eval_integrity: bool | None = None,
    with_ci: bool | None = None,
    ci_explicit: bool = False,
    components: Sequence[str] | None = None,
    dry_run: bool = False,
    interactive: bool = False,
    force: bool = False,
    activate_hooks: bool = False,
    no_hooks: bool = False,
    payload_source: pathlib.Path | None = None,
) -> int:
    """Run provenance-gated, component-filtered safe SDLC update on ``target``."""
    resolved = target.resolve()
    inspection = inspect_repo(resolved, corpus=load_corpus(payload_source))
    if inspection.classification not in ("sdlc-tidy", "sdlc-legacy"):
        prog = resolve_bootstrap_prog()
        print(
            f"❌ Error: Target directory '{resolved}' is classified as '{inspection.classification}', "
            "not an AI-Native SDLC-managed repository.\n"
            "   --update only runs on repositories managed by AI-Native SDLC ('sdlc-tidy' or 'sdlc-legacy').\n"
            f"   Remediation: Run '{prog} {shlex.quote(str(target))} --adopt --audit' to inspect conflicts and onboard safely.",
            file=sys.stderr,
        )
        return 2

    eff_layout_from = layout_from or inspection.layout
    eff_layout = layout or ("tidy" if eff_layout_from == "legacy" else eff_layout_from)
    eff_project_name = project_name or inspection.project_name
    eff_stack = stack or inspection.stack
    eff_detected_stacks = (
        list(detected_stacks) if detected_stacks is not None else list(inspection.detected_stacks)
    )
    eff_tools = list(tools) if tools is not None else list(inspection.tools)
    eff_live = inspection.with_live_gate if with_live_gate is None else with_live_gate
    eff_eval = inspection.with_eval_integrity if with_eval_integrity is None else with_eval_integrity
    if components is not None:
        eff_components = [c for c in VALID_COMPONENTS if c in components]
        if with_ci is False and "ci" in eff_components:
            eff_components = [c for c in eff_components if c != "ci"]
        elif with_ci is True and "ci" not in eff_components:
            eff_components.append("ci")
    else:
        eff_components = resolve_manifest_components(
            inspection.manifest,
            with_ci=(with_ci if ci_explicit else None),
        )
    eff_with_ci = ("ci" in eff_components) if with_ci is None else with_ci
    if not eff_with_ci and "ci" in eff_components:
        eff_components = [c for c in eff_components if c != "ci"]
    elif eff_with_ci and "ci" not in eff_components:
        eff_components.append("ci")

    rc, _ = _execute_update(
        resolved,
        layout=eff_layout,
        layout_from=eff_layout_from,
        project_name=eff_project_name,
        stack=eff_stack,
        detected_stacks=eff_detected_stacks,
        tools=eff_tools,
        with_live_gate=eff_live,
        with_eval_integrity=eff_eval,
        with_ci=eff_with_ci,
        components=eff_components,
        dry_run=dry_run,
        interactive=interactive,
        force=force,
        activate_hooks=activate_hooks,
        no_hooks=no_hooks,
        summary_only=False,
        payload_source=payload_source,
    )
    return rc
