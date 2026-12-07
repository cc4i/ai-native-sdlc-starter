"""Brownfield repository audit, baseline guard synthesis, and safe adoption."""

from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Sequence

from .constants import (
    SDLC_VERSION,
    USER_OWNED_SET,
    VALID_COMPONENTS,
    resolve_bootstrap_version,
)
from .corpus import load_corpus, sha256_bytes
from .emit import (
    backup_file,
    check_write_safety,
    emit_sdlc_tree,
    ensure_agents_unignored,
    load_embeds_payload,
    read_packed_file,
    safe_write_bytes,
)
from .inspect_repo import (
    RepoInspection,
    exact_regular_file,
    inspect_repo,
)
from .manifest import write_manifest
from .update import (
    _handle_surfaces_without_gates_hooks,
    _required_dirs_for,
    configure_conditional_hooks_path,
)

__all__ = [
    "build_audit_report",
    "build_auto_baseline_guard",
    "count_docs_chain_errors",
    "recommend_components",
    "run_adopt",
]


def _tomorrow_iso() -> str:
    return (dt.date.today() + dt.timedelta(days=1)).isoformat()


def recommend_components(inspection: RepoInspection) -> list[str]:
    """Recommend non-overlapping SDLC components for a brownfield or foreign repo."""
    comps = ["baseline", "surfaces"]
    has_claude_guard = exact_regular_file(inspection.target, ".claude/hooks/guard.py")
    if inspection.classification != "foreign-sdlc" and not inspection.custom_scripts and not has_claude_guard:
        comps.append("gates")
    if not inspection.existing_ci_workflows:
        comps.append("ci")
    return comps


def build_auto_baseline_guard(
    inspection: RepoInspection,
    *,
    with_live_gate: bool = False,
) -> dict[str, Any]:
    """Build all 26 canonical forward-only guard fields from a read-only inspection."""
    tomorrow = _tomorrow_iso()
    words = inspection.agents_md_words
    word_ceiling = max(2500, ((words + 200 + 499) // 500) * 500) if words > 2500 else 2500
    prefixes = list(inspection.code_prefixes) if inspection.code_prefixes else [
        "src/",
        "app/",
        "backend/",
        "frontend/",
        "packages/",
        "lib/",
        "cmd/",
        "pkg/",
        "services/",
        "scripts/",
        "README.md",
        "AGENTS.md",
    ]
    return {
        "code_prefixes": prefixes,
        "require_plan_before_code": True,
        "require_design_confirm": True,
        "block_self_promotion": True,
        "require_approval_stamp": True,
        "approval_stamp_since": tomorrow,
        "enable_stop_gate": True,
        "enforce_plan_file_boundary": False,
        "require_spec_mermaid": True,
        "spec_mermaid_since": tomorrow,
        "require_spec_alternatives": True,
        "spec_alternatives_since": tomorrow,
        "legacy_max_number": inspection.legacy_max_number,
        "protected_paths": [],
        "screenshot_dir": ".playwright-mcp/",
        "forbid_em_dash": False,
        "forbid_coauthored_by": False,
        "enable_feature_map_gate": True,
        "enable_affected_tests_gate": False,
        "enable_live_receipt_gate": bool(with_live_gate),
        "live_receipt_path": ".playwright-mcp/live-verification-receipt.json",
        "live_receipt_max_age_hours": 24,
        "feature_map_rule_from": tomorrow,
        "allow_inherited_root_stamps": inspection.inherited_root_stamps > 0,
        "agents_md_word_ceiling": word_ceiling,
        "docs_index_unspeced": [dict(item) for item in inspection.docs_index_unspeced],
    }


def _load_check_docs_chain_bytes(payload_source: Path | None) -> bytes | None:
    repo_script = Path(__file__).resolve().parents[2] / "check_docs_chain.py"
    try:
        embeds = load_embeds_payload(payload_source)
        entry = next((e for e in embeds if e.get("id") == "check-docs-chain"), None)
        if entry is not None:
            return read_packed_file(entry, payload_source)
    except OSError as exc:
        if repo_script.is_file():
            return repo_script.read_bytes()
        print(
            f"⚠️  Could not load packed check_docs_chain.py ({exc}); docs-chain counts unavailable.",
            file=sys.stderr,
        )
        return None
    if repo_script.is_file():
        return repo_script.read_bytes()
    return None


def count_docs_chain_errors(
    target: Path,
    *,
    guard_config: dict[str, Any],
    payload_source: Path | None = None,
) -> int:
    """Run packed check_docs_chain read-only against ``target`` with ``guard_config``."""
    raw = _load_check_docs_chain_bytes(payload_source)
    if raw is None:
        return 0
    with tempfile.TemporaryDirectory(prefix="sdlc-audit-chain-") as tmpdir:
        script_path = Path(tmpdir) / "check_docs_chain.py"
        script_path.write_bytes(raw)
        mod_name = f"_sdlc_audit_docs_chain_{os.getpid()}"
        spec = importlib.util.spec_from_file_location(mod_name, script_path)
        if spec is None or spec.loader is None:
            return 0
        mod = importlib.util.module_from_spec(spec)
        prev_dont_write = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        sys.modules[mod_name] = mod
        try:
            spec.loader.exec_module(mod)
            cfg_copy = dict(guard_config)
            setattr(mod, "_load_guard_config", lambda _repo: cfg_copy)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                rc = int(mod.main(["--repo", str(target)]))
            if rc == 0:
                return 0
            text = buf.getvalue()
            match = re.search(r"docs-chain:\s*(\d+)\s+problem\(s\)", text)
            if match:
                return int(match.group(1))
            return max(1, len([ln for ln in text.splitlines() if ln.strip().startswith("- ")]))
        finally:
            sys.dont_write_bytecode = prev_dont_write
            sys.modules.pop(mod_name, None)


def _collect_conflicts(inspection: RepoInspection) -> list[dict[str, str]]:
    conflicts: list[dict[str, str]] = []
    for rel in inspection.case_mismatches:
        conflicts.append(
            {
                "code": "case-mismatch",
                "severity": "warning",
                "path": rel,
                "message": "Case-mismatched file collides on case-insensitive filesystems; existing file is preserved.",
                "resolution": "Preserve existing file during adoption; reconcile casing manually or pass --force to replace.",
            }
        )
    for rel, link_target in sorted(inspection.symlinked_directives.items()):
        conflicts.append(
            {
                "code": "symlinked-directive",
                "severity": "warning",
                "path": rel,
                "message": f"Existing directive symlink -> {link_target} will be preserved.",
                "resolution": "Preserve directive symlink unless migrating explicitly to canonical root files.",
            }
        )
    if inspection.gitignored_agents:
        conflicts.append(
            {
                "code": "gitignored-agents",
                "severity": "warning",
                "path": ".gitignore",
                "message": ".gitignore ignores .agents/; adoption un-ignores .agents/skills/, .agents/agents/, .agents/hooks.json.",
                "resolution": "Rewrite .gitignore via ensure_agents_unignored to un-ignore .agents/ subpaths.",
            }
        )
    for rel in inspection.custom_scripts:
        conflicts.append(
            {
                "code": "custom-script",
                "severity": "warning",
                "path": rel,
                "message": "Custom repository script collides with SDLC gate script; preserved unless --force.",
                "resolution": "Preserve custom script and omit overlapping 'gates' component unless explicitly replacing.",
            }
        )
    for rel in inspection.custom_skills:
        conflicts.append(
            {
                "code": "custom-skill",
                "severity": "info",
                "path": rel,
                "message": "Existing custom skill will be preserved.",
                "resolution": "Keep custom skill intact and map it in AGENTS.md SDLC Trigger Matrix via /adopt-sdlc.",
            }
        )
    for rel in inspection.custom_agents:
        conflicts.append(
            {
                "code": "custom-agent",
                "severity": "info",
                "path": rel,
                "message": "Existing custom agent will be preserved.",
                "resolution": "Keep custom agent intact and reconcile any upstream additions manually.",
            }
        )
    for rel in inspection.existing_ci_workflows:
        conflicts.append(
            {
                "code": "existing-ci",
                "severity": "info",
                "path": rel,
                "message": "Existing CI workflow detected; 'ci' component is omitted by default.",
                "resolution": "Omit 'ci' component to avoid colliding workflows, or pass --with-ci to add sdlc-ci.yml.",
            }
        )
    if inspection.existing_makefile:
        conflicts.append(
            {
                "code": "existing-makefile",
                "severity": "warning",
                "path": "Makefile",
                "message": "Existing Makefile will be preserved unless --force is passed.",
                "resolution": "Preserve existing Makefile and merge SDLC targets manually via /adopt-sdlc.",
            }
        )
    if inspection.existing_hooks_path and inspection.existing_hooks_path != ".githooks":
        conflicts.append(
            {
                "code": "existing-hooks-path",
                "severity": "warning",
                "path": ".git/config",
                "message": f"Existing git core.hooksPath='{inspection.existing_hooks_path}' will be preserved.",
                "resolution": "Preserve existing core.hooksPath unless --force is passed.",
            }
        )
    if inspection.home_path_hits_in_docs > 0:
        conflicts.append(
            {
                "code": "home-path-hits-in-docs",
                "severity": "warning",
                "path": "docs/",
                "message": f"{inspection.home_path_hits_in_docs} machine-local home path(s) referenced in docs.",
                "resolution": "Leave historical docs untouched; CI home-path gate scans PR/push diffs under docs/ only.",
            }
        )
    return conflicts


def build_audit_report(
    target: Path,
    *,
    stack: str | None = None,
    with_live_gate: bool = False,
    payload_source: Path | None = None,
) -> dict[str, Any]:
    """Assemble the 19-key ``sdlc-adopt-audit/v1`` JSON report without writing to ``target``."""
    resolved = target.resolve()
    inspection = inspect_repo(resolved, corpus=load_corpus(payload_source))
    rec_stack = stack if stack else inspection.recommended_stack
    rec_components = recommend_components(inspection)
    auto_guard = build_auto_baseline_guard(inspection, with_live_gate=with_live_gate)
    unbaselined = count_docs_chain_errors(resolved, guard_config={}, payload_source=payload_source)
    post_baseline = count_docs_chain_errors(resolved, guard_config=auto_guard, payload_source=payload_source)
    return {
        "schema_version": "sdlc-adopt-audit/v1",
        "target": str(resolved),
        "classification": inspection.classification,
        "detected_stacks": list(inspection.detected_stacks),
        "recommended_stack": rec_stack,
        "recommended_components": rec_components,
        "recommended_with_ci": "ci" in rec_components,
        "gitignored_agents": inspection.gitignored_agents,
        "case_mismatches": list(inspection.case_mismatches),
        "symlinked_directives": dict(inspection.symlinked_directives),
        "custom_scripts": list(inspection.custom_scripts),
        "custom_skills": list(inspection.custom_skills),
        "custom_agents": list(inspection.custom_agents),
        "existing_ci_workflows": list(inspection.existing_ci_workflows),
        "existing_makefile": inspection.existing_makefile,
        "existing_hooks_path": inspection.existing_hooks_path,
        "historical_stats": {
            "legacy_max_number": inspection.legacy_max_number,
            "inherited_root_stamps": inspection.inherited_root_stamps,
            "unbaselined_docs_chain_errors": unbaselined,
            "post_baseline_docs_chain_errors": post_baseline,
            "agents_md_words": inspection.agents_md_words,
            "home_path_hits_in_docs": inspection.home_path_hits_in_docs,
        },
        "auto_baseline_guard": auto_guard,
        "conflicts": _collect_conflicts(inspection),
    }


def _print_audit_human(report: dict[str, Any]) -> None:
    print(f"SDLC Adopt Audit ({report['schema_version']}):")
    print(f"  Target         : {report['target']}")
    print(f"  Classification : {report['classification']}")
    print(f"  Detected stacks: {', '.join(report['detected_stacks']) or '(none)'}")
    print(f"  Rec. stack     : {report['recommended_stack']}")
    print(f"  Rec. components: {','.join(report['recommended_components'])}")
    print(f"  Rec. with CI   : {'yes' if report['recommended_with_ci'] else 'no'}")
    print(f"  Gitignored .agents/: {'yes' if report['gitignored_agents'] else 'no'}")
    stats = report["historical_stats"]
    print(
        f"  Docs-chain errs: {stats['unbaselined_docs_chain_errors']} unbaselined -> "
        f"{stats['post_baseline_docs_chain_errors']} post-baseline"
    )
    print(
        f"  Directives     : AGENTS words={stats['agents_md_words']}, "
        f"case_mismatches={len(report['case_mismatches'])}, "
        f"symlinks={len(report['symlinked_directives'])}"
    )
    conflicts = report["conflicts"]
    if conflicts:
        print(f"  Conflicts ({len(conflicts)}):")
        for c in conflicts:
            print(f"    - [{c['severity']}] {c['code']} ({c['path']}): {c['message']}")
    else:
        print("  Conflicts      : none")


def _update_adopt_gitignore(
    target: Path,
    *,
    dry_run: bool,
    force: bool,
    has_surfaces: bool,
    has_gates: bool,
    backup_root: Path | None,
    backed_up: set[str],
    ops_log: list[str],
    advisories: list[str],
    manual_migrations: list[tuple[str, str]],
) -> tuple[bool, bytes | None, bool, bool]:
    gi_path = target / ".gitignore"
    gi_regular = exact_regular_file(target, ".gitignore")
    if gi_path.is_symlink() and not force:
        advisories.append("[ADVISORY] .gitignore is a symlink; left untouched.")

    mutated = False
    planned_rewrite = False
    abort_agents = False

    if has_surfaces:
        res = ensure_agents_unignored(
            target,
            dry_run=dry_run,
            backup_root=backup_root,
            backed_up=backed_up,
        )
        if res.changed:
            planned_rewrite = True
            if not dry_run:
                mutated = True
        ops_log.extend(res.messages)
        advisories.extend(res.advisories)
        manual_migrations.extend(res.manual_migrations)
        abort_agents = res.aborted
        if res.still_ignored and not res.advisories and not res.manual_migrations:
            advisories.append("[ADVISORY] External gitignore rules still ignore .agents/ entries.")

    if not gi_regular or force:
        return mutated, None, planned_rewrite, abort_agents

    needed_ignores = [".sdlc/.backup/"]
    if has_gates:
        needed_ignores.append("evals/last-results.json")

    current_text = gi_path.read_text(encoding="utf-8", errors="ignore")
    lines = [ln.rstrip("\r") for ln in current_text.splitlines()]
    existing_set = {ln.strip() for ln in lines}
    to_add = [item for item in needed_ignores if item not in existing_set]

    if to_add:
        planned_rewrite = True
        if not dry_run:
            if backup_root is not None and ".gitignore" not in backed_up:
                backup_file(target, ".gitignore", backup_root, backed_up)
            body = current_text
            if body and not body.endswith("\n"):
                body += "\n"
            if not mutated:
                body += "\n# AI-Native SDLC\n"
            body += "".join(f"{item}\n" for item in to_add)
            gi_path.write_bytes(body.encode("utf-8"))
            mutated = True
        if not any(line.startswith("  [REWRITE] .gitignore") for line in ops_log):
            ops_log.append("  [REWRITE] .gitignore (ignore SDLC scratch)")

    final_bytes = gi_path.read_bytes() if (not dry_run and gi_path.is_file()) else None
    return mutated, final_bytes, planned_rewrite, abort_agents


def _stamp_feature_map_head(target: Path) -> bool:
    fm_path = target / "docs" / "FEATURE-MAP.md"
    if not exact_regular_file(target, "docs/FEATURE-MAP.md"):
        return False
    text = fm_path.read_text(encoding="utf-8", errors="ignore")
    if "`0000000`" not in text:
        return False
    head = subprocess.run(
        ["git", "-C", str(target), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    sha = head.stdout.strip()
    if head.returncode != 0 or not sha:
        return False
    fm_path.write_text(text.replace("`0000000`", f"`{sha}`"), encoding="utf-8")
    return True


def run_adopt(
    target: Path,
    *,
    audit: bool = False,
    json_output: bool = False,
    project_name: str | None = None,
    stack: str | None = None,
    detected_stacks: Sequence[str] | None = None,
    tools: Sequence[str] | None = None,
    components: Sequence[str] | None = None,
    with_live_gate: bool | None = None,
    with_eval_integrity: bool | None = None,
    with_ci: bool | None = None,
    ci_explicit: bool = False,
    dry_run: bool = False,
    force: bool = False,
    activate_hooks: bool = False,
    no_hooks: bool = False,
    payload_source: Path | None = None,
) -> int:
    """Audit or safely onboard an existing brownfield or foreign-SDLC repository."""
    resolved = target.resolve()
    if not resolved.exists() or not resolved.is_dir():
        print(f"❌ Error: Target directory '{resolved}' does not exist.", file=sys.stderr)
        return 1

    inspection = inspect_repo(resolved, corpus=load_corpus(payload_source))

    if audit:
        report = build_audit_report(
            resolved,
            stack=stack,
            with_live_gate=bool(with_live_gate),
            payload_source=payload_source,
        )
        if json_output:
            print(json.dumps(report, indent=2))
        else:
            _print_audit_human(report)
        return 0

    eff_project_name = project_name or inspection.project_name
    eff_stack = stack or inspection.recommended_stack
    eff_detected = list(detected_stacks) if detected_stacks is not None else list(inspection.detected_stacks)
    eff_tools = list(tools) if tools is not None else list(inspection.tools)
    eff_live = bool(with_live_gate)
    eff_eval = True if with_eval_integrity is None else bool(with_eval_integrity)

    if components is not None:
        eff_components = [c for c in VALID_COMPONENTS if c in components]
    else:
        eff_components = recommend_components(inspection)
    if ci_explicit:
        if with_ci is False and "ci" in eff_components:
            eff_components = [c for c in eff_components if c != "ci"]
        elif with_ci is True and "ci" not in eff_components:
            eff_components.append("ci")
    elif with_ci is False and "ci" in eff_components:
        eff_components = [c for c in eff_components if c != "ci"]

    active_components = [c for c in VALID_COMPONENTS if c in eff_components]
    active_set = set(active_components)
    eff_with_ci = "ci" in active_set

    auto_guard = build_auto_baseline_guard(inspection, with_live_gate=eff_live)
    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    backup_dir: Path | None = None
    backed_up: set[str] = set()

    def _ensure_backup_dir() -> Path:
        nonlocal backup_dir
        if backup_dir is None:
            backup_dir = resolved / ".sdlc" / ".backup" / timestamp
        return backup_dir

    advisories: list[str] = []
    if inspection.classification == "sdlc-tidy" and inspection.has_prev_manifest:
        advisories.append(
            "[ADVISORY] Target already contains .sdlc/manifest.json; existing customized files are preserved "
            "(use --update for routine upgrades)."
        )
    if inspection.case_mismatches:
        advisories.append(
            f"[ADVISORY] Preserved case-mismatched file(s): {', '.join(inspection.case_mismatches)}."
        )
    if inspection.symlinked_directives:
        pairs = ", ".join(f"{k} -> {v}" for k, v in sorted(inspection.symlinked_directives.items()))
        advisories.append(f"[ADVISORY] Preserved directive symlink(s): {pairs}.")
    if exact_regular_file(resolved, "sdlc-guard.json"):
        advisories.append(
            "[ADVISORY] Legacy root sdlc-guard.json preserved; tidy layout reads .sdlc/guard.json."
        )

    ops_log: list[str] = []
    manual_migrations: list[tuple[str, str]] = []
    upstream_copies: list[tuple[str, Path, str]] = []
    files_map: dict[str, dict[str, Any]] = {}
    counts = {"CREATE": 0, "WARN+SKIP": 0, "REWRITE": 0}
    mutated = False
    resolved_upstream_paths: dict[str, str] = {}

    staging_tmp_obj: tempfile.TemporaryDirectory[str] | None = None
    hooks_tmp_dir: Path | None = None
    try:
        staging_tmp_obj = tempfile.TemporaryDirectory(prefix="sdlc-adopt-stage-")
        staging = Path(staging_tmp_obj.name)
        emit_sdlc_tree(
            staging,
            layout="tidy",
            stack=eff_stack,
            detected_stacks=eff_detected,
            project_name=eff_project_name,
            tools=eff_tools,
            with_live_gate=eff_live,
            with_eval_integrity=eff_eval,
            with_ci=eff_with_ci,
            force=True,
            components=active_components,
            payload_source=payload_source,
            guard_override=auto_guard,
            run_post_hooks=True,
        )

        # Ensure .agents/ is un-ignored and .gitignore baseline updated BEFORE writing .agents/* or symlinks
        gi_exists = exact_regular_file(resolved, ".gitignore")
        gi_mutated, gi_bytes, gi_planned, abort_agents = _update_adopt_gitignore(
            resolved,
            dry_run=dry_run,
            force=force,
            has_surfaces=("surfaces" in active_set),
            has_gates=("gates" in active_set),
            backup_root=_ensure_backup_dir() if not dry_run else None,
            backed_up=backed_up,
            ops_log=ops_log,
            advisories=advisories,
            manual_migrations=manual_migrations,
        )
        if gi_planned and not (force and gi_exists):
            counts["REWRITE"] += 1
        if gi_mutated:
            mutated = True
        if gi_bytes is not None:
            files_map[".gitignore"] = {"sha256": sha256_bytes(gi_bytes), "ownership": "managed"}

        # Ensure required directories exist before copying staged files
        for d in _required_dirs_for("tidy", active_set):
            if abort_agents and d.startswith(".agents"):
                continue
            p = resolved / d
            if not (p.is_dir() and not p.is_symlink()):
                ops_log.append(f"  [MKDIR] {d}/")
                if not dry_run:
                    p.mkdir(parents=True, exist_ok=True)
                    mutated = True

        staged_files: list[tuple[str, Path]] = []
        staged_symlinks: list[tuple[str, Path]] = []
        for dirpath, dirnames, filenames in os.walk(staging, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if d not in {".git", "__pycache__"})
            dp = Path(dirpath)
            for dname in list(dirnames):
                dp_sub = dp / dname
                if dp_sub.is_symlink():
                    rel = dp_sub.relative_to(staging).as_posix()
                    if abort_agents and (
                        rel.startswith(".agents/") or rel in (".claude/skills", ".claude/agents")
                    ):
                        dirnames.remove(dname)
                        continue
                    staged_symlinks.append((rel, dp_sub))
                    dirnames.remove(dname)
            for fname in sorted(filenames):
                fpath = dp / fname
                rel = fpath.relative_to(staging).as_posix()
                if rel in {".sdlc/manifest.json", "docs/INDEX.md"}:
                    continue
                if abort_agents and (
                    rel.startswith(".agents/") or rel in (".claude/skills", ".claude/agents")
                ):
                    if (
                        rel == ".agents/hooks.json"
                        and "gates" not in active_set
                        and exact_regular_file(resolved, ".claude/hooks/guard.py")
                    ):
                        manual_migrations.append(
                            (
                                rel,
                                "aborted writing .agents/hooks.json while .agents/ is externally gitignored",
                            )
                        )
                    continue
                if fpath.is_symlink():
                    staged_symlinks.append((rel, fpath))
                else:
                    staged_files.append((rel, fpath))

        has_any_guard = exact_regular_file(resolved, ".sdlc/scripts/agent_guard.py") or exact_regular_file(
            resolved, "scripts/agent_guard.py"
        )
        if "surfaces" in active_set and "gates" not in active_set and not has_any_guard:
            staged_files, hooks_tmp_dir = _handle_surfaces_without_gates_hooks(
                target=resolved,
                layout="tidy",
                project_name=eff_project_name,
                stack=eff_stack,
                force=force,
                dry_run=dry_run,
                backup_root=_ensure_backup_dir() if not dry_run else resolved / ".sdlc" / ".backup" / timestamp,
                backed_up=backed_up,
                payload_source=payload_source,
                staged_files=staged_files,
                advisories=advisories,
                upstream_copies=upstream_copies,
            )

        for rel, src_path in staged_files:
            if rel == ".gitignore" and gi_exists and not force:
                continue
            ownership = "user-owned" if rel in USER_OWNED_SET else "managed"
            src_bytes = src_path.read_bytes()
            src_sha = sha256_bytes(src_bytes)

            safety = check_write_safety(resolved, rel, force=force)
            if not safety.safe:
                counts["WARN+SKIP"] += 1
                ops_log.append(f"  [WARN+SKIP] {rel} ({safety.detail})")
                upstream_copies.append((rel, src_path, src_sha))
                continue

            dst_path = resolved / rel
            exists_phys = dst_path.exists() or dst_path.is_symlink()
            if exists_phys and not force:
                existing_bytes = dst_path.read_bytes() if dst_path.is_file() and not dst_path.is_symlink() else None
                if existing_bytes == src_bytes:
                    files_map[rel] = {"sha256": src_sha, "ownership": ownership}
                    continue
                counts["WARN+SKIP"] += 1
                ops_log.append(f"  [WARN+SKIP] {rel} (preserved existing {ownership} file)")
                upstream_copies.append((rel, src_path, src_sha))
                if rel == ".sdlc/guard.json" and existing_bytes is not None:
                    try:
                        cur_guard = json.loads(existing_bytes.decode("utf-8"))
                        if isinstance(cur_guard, dict):
                            missing_keys = [k for k in auto_guard if k not in cur_guard]
                            if missing_keys:
                                advisories.append(
                                    f"[ADVISORY] .sdlc/guard.json preserved; missing baseline keys "
                                    f"({', '.join(missing_keys[:6])}"
                                    f"{'...' if len(missing_keys) > 6 else ''}) in __UPSTREAM_REF__:.sdlc/guard.json"
                                )
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        advisories.append(
                            "[ADVISORY] .sdlc/guard.json preserved; compare against __UPSTREAM_REF__:.sdlc/guard.json"
                        )
                continue

            is_exec = bool(src_path.stat().st_mode & 0o111)
            counts["CREATE"] += 1
            ops_log.append(f"  [{'FORCE' if exists_phys else 'CREATE'}] {rel} ({ownership})")
            if not dry_run:
                wres = safe_write_bytes(
                    resolved,
                    rel,
                    src_bytes,
                    force=force,
                    backup_root=_ensure_backup_dir(),
                    backed_up=backed_up,
                    executable=is_exec,
                )
                if not wres.safe:
                    counts["CREATE"] -= 1
                    counts["WARN+SKIP"] += 1
                    ops_log.append(f"  [WARN+SKIP] {rel} ({wres.detail})")
                    upstream_copies.append((rel, src_path, src_sha))
                    continue
                mutated = True
                files_map[rel] = {"sha256": src_sha, "ownership": ownership}

        # Preserve or create staged symlinks (e.g. .claude/skills -> ../.agents/skills when absent)
        for rel, src_link in staged_symlinks:
            if abort_agents and (
                rel.startswith(".agents/") or rel in (".claude/skills", ".claude/agents")
            ):
                continue
            dst_link = resolved / rel
            if dst_link.exists() or dst_link.is_symlink():
                if dst_link.is_symlink():
                    files_map[rel] = {"ownership": "managed", "symlink_target": os.readlink(dst_link)}
                continue
            link_target = os.readlink(src_link)
            ops_log.append(f"  [CREATE] {rel} -> {link_target}")
            if not dry_run:
                dst_link.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(link_target, dst_link)
                mutated = True
                files_map[rel] = {"ownership": "managed", "symlink_target": link_target}

        # Stamp FEATURE-MAP.md short HEAD if newly created with placeholder
        if not dry_run and "baseline" in active_set and _stamp_feature_map_head(resolved):
            fm_path = resolved / "docs" / "FEATURE-MAP.md"
            files_map["docs/FEATURE-MAP.md"] = {
                "sha256": sha256_bytes(fm_path.read_bytes()),
                "ownership": "user-owned",
            }

        # Run gates-only post-hooks on live target (docs index + surface sync)
        if not dry_run and "gates" in active_set:
            index_script = resolved / ".sdlc" / "scripts" / "generate_docs_index.py"
            if exact_regular_file(resolved, ".sdlc/scripts/generate_docs_index.py"):
                gen = subprocess.run(
                    [sys.executable, "-B", str(index_script), "--repo", str(resolved)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if gen.returncode != 0:
                    advisories.append(
                        f"[ADVISORY] .sdlc/scripts/generate_docs_index.py failed (exit {gen.returncode})."
                    )
            surfaces_script = resolved / ".sdlc" / "scripts" / "agent_surfaces.py"
            if (
                "surfaces" in active_set
                and not abort_agents
                and exact_regular_file(resolved, ".sdlc/scripts/agent_surfaces.py")
            ):
                sync_tools = ",".join(t for t in eff_tools if t in ("codex", "copilot"))
                surf_res = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(surfaces_script),
                        "sync",
                        "--root",
                        str(resolved),
                        "--tools",
                        sync_tools,
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if surf_res.returncode != 0:
                    advisories.append(
                        f"[ADVISORY] .sdlc/scripts/agent_surfaces.py sync failed (exit {surf_res.returncode})."
                    )
            audit_eval = resolved / ".sdlc" / "scripts" / "audit_eval_integrity.py"
            if (
                eff_eval
                and exact_regular_file(resolved, ".sdlc/scripts/audit_eval_integrity.py")
                and exact_regular_file(resolved, "evals/manifest.json")
            ):
                eval_res = subprocess.run(
                    [sys.executable, "-B", str(audit_eval), "--repo", str(resolved), "--update-manifest"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if eval_res.returncode != 0:
                    err_lines = [
                        ln.strip()
                        for ln in (eval_res.stderr + "\n" + eval_res.stdout).splitlines()
                        if ln.strip()
                    ]
                    detail = err_lines[0] if err_lines else f"exit {eval_res.returncode}"
                    advisories.append(
                        f"[ADVISORY] .sdlc/scripts/audit_eval_integrity.py --update-manifest failed ({detail})."
                    )
                else:
                    mutated = True
                em_path = resolved / "evals" / "manifest.json"
                files_map["evals/manifest.json"] = {
                    "sha256": sha256_bytes(em_path.read_bytes()),
                    "ownership": "managed",
                }

        # Persist upstream snapshots for preserved / adapted files
        if not dry_run:
            for rel, src_path, _sha in upstream_copies:
                up_dest = _ensure_backup_dir() / "upstream" / rel
                up_dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_path, up_dest)
                resolved_upstream_paths[rel] = up_dest.relative_to(resolved).as_posix()

        # Conditional git core.hooksPath
        if configure_conditional_hooks_path(
            resolved,
            scripts_dir_rel=".sdlc/scripts",
            dry_run=dry_run,
            force=force,
            activate_hooks=activate_hooks,
            no_hooks=no_hooks,
            mode_flag="--adopt",
            advisories=advisories,
        ):
            mutated = True

        # Persist .sdlc/manifest.json
        if not dry_run:
            write_manifest(
                resolved,
                layout="tidy",
                version=resolve_bootstrap_version() or SDLC_VERSION,
                project_name=eff_project_name,
                stack=eff_stack,
                detected_stacks=eff_detected,
                components=active_components,
                with_live_gate=eff_live,
                with_eval_integrity=eff_eval,
                with_ci=eff_with_ci,
                tools=eff_tools,
                files_map=files_map,
            )

        def _resolve_refs(msg: str) -> str:
            return re.sub(
                r"__UPSTREAM_REF__:([^\s)]+)",
                lambda m: resolved_upstream_paths.get(
                    m.group(1), f".sdlc/.backup/{timestamp}/upstream/{m.group(1)}"
                ),
                msg,
            )

        for line in ops_log:
            print(line)
        for rel_path, msg in manual_migrations:
            print(f"  [MANUAL MIGRATION] {rel_path}: {_resolve_refs(msg)}")
        print("")
        print("Adopt Summary:")
        print(f"  Target         : {resolved}")
        print(f"  Classification : {inspection.classification}")
        print(f"  Stack          : {eff_stack} (detected: {', '.join(eff_detected) or 'none'})")
        print(f"  Components     : {','.join(active_components)}")
        print(f"  CREATE         : {counts['CREATE']}")
        print(f"  REWRITE        : {counts['REWRITE']}")
        print(f"  WARN+SKIP      : {counts['WARN+SKIP']}")
        if backup_dir is not None and backup_dir.exists():
            print(f"  Backup         : {backup_dir.relative_to(resolved).as_posix()}/")
        for adv in advisories:
            print(f"  {_resolve_refs(adv)}")
        if dry_run:
            print("  [DRY-RUN] Zero files modified.")
        else:
            print("")
            print("Next steps:")
            print("  1. Review .sdlc/guard.json baseline fields and preserved files.")
            if resolved_upstream_paths:
                print(
                    f"  2. Run '/adopt-sdlc' in your coding agent to reconcile upstream snapshots in "
                    f".sdlc/.backup/{timestamp}/upstream/."
                )
            else:
                print("  2. Run '/adopt-sdlc' (or 'make verify' if gates are enabled) to complete onboarding.")
            if mutated:
                print("  3. Review git diff and commit when ready (no automatic commit was made).")
        return 0
    finally:
        if staging_tmp_obj is not None:
            staging_tmp_obj.cleanup()
        if hooks_tmp_dir is not None and hooks_tmp_dir.exists():
            shutil.rmtree(hooks_tmp_dir, ignore_errors=True)
