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
    CATALOG_AGENTS,
    CATALOG_SKILLS,
    RETIRED_SDLC_AGENTS,
    SDLC_AGENT_HINT_KEYWORDS,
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
    custom_docs_chain_exempts_roadmap,
    exact_regular_file,
    inspect_repo,
    is_physical_dir,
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
    has_claude_guard = inspection.has_claude_guard or exact_regular_file(
        inspection.target, ".claude/hooks/guard.py"
    )
    if (
        inspection.classification != "foreign-sdlc"
        and not inspection.custom_scripts
        and not has_claude_guard
    ):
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
    cg = inspection.claude_guard
    return {
        "code_prefixes": prefixes,
        "require_plan_before_code": True,
        "require_design_confirm": True,
        "block_self_promotion": False,
        "require_approval_stamp": False,
        "approval_stamp_since": tomorrow,
        "enable_stop_gate": True,
        "enforce_plan_file_boundary": False,
        "require_spec_mermaid": True,
        "spec_mermaid_since": tomorrow,
        "require_spec_alternatives": True,
        "spec_alternatives_since": tomorrow,
        "legacy_max_number": inspection.legacy_max_number,
        "protected_paths": list(cg.protected_paths),
        "screenshot_dir": ".playwright-mcp/",
        "forbid_em_dash": bool(cg.forbid_em_dash),
        "forbid_coauthored_by": bool(cg.forbid_coauthored_by),
        "enable_feature_map_gate": True,
        "enable_affected_tests_gate": False,
        "enable_live_receipt_gate": bool(with_live_gate or cg.enable_live_receipt_gate),
        "live_receipt_path": cg.live_receipt_path or ".playwright-mcp/live-verification-receipt.json",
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


_POINTER_TARGETS: tuple[tuple[str, frozenset[str]], ...] = (
    ("_agents/skills.json", frozenset({".claude/skills", ".agents/skills"})),
    ("_agents/agents.json", frozenset({".claude/agents", ".agents/agents"})),
)


def _normalize_pointer_path(raw: str) -> str:
    s = raw.replace("\\", "/").strip()
    while s.startswith("./"):
        s = s[2:]
    return s.rstrip("/")


def _has_sdlc_agent_hints(path: Path) -> bool:
    if not path.is_file() or path.is_symlink():
        return False
    try:
        text = path.read_text(encoding="utf-8", errors="ignore").lower()
    except OSError:
        return False
    return any(kw in text for kw in SDLC_AGENT_HINT_KEYWORDS)


def _tree_snapshot_ignoring_ds_store(root: Path) -> list[tuple[str, str, bytes | str]]:
    items: list[tuple[str, str, bytes | str]] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d != ".DS_Store")
        dp = Path(dirpath)
        for dname in list(dirnames):
            sub = dp / dname
            rel = sub.relative_to(root).as_posix()
            if sub.is_symlink():
                items.append((rel, "link", os.readlink(sub)))
                dirnames.remove(dname)
            else:
                items.append((rel, "dir", ""))
        for fname in sorted(filenames):
            if fname == ".DS_Store":
                continue
            fpath = dp / fname
            rel = fpath.relative_to(root).as_posix()
            if fpath.is_symlink():
                items.append((rel, "link", os.readlink(fpath)))
            else:
                items.append((rel, "file", fpath.read_bytes()))
    return sorted(items)


def _trees_equal_ignoring_ds_store(dir_a: Path, dir_b: Path) -> bool:
    if not (dir_a.is_dir() and not dir_a.is_symlink() and dir_b.is_dir() and not dir_b.is_symlink()):
        return False
    return _tree_snapshot_ignoring_ds_store(dir_a) == _tree_snapshot_ignoring_ds_store(dir_b)


def _collect_conflicts(
    inspection: RepoInspection,
    recommended_components: Sequence[str] | None = None,
) -> list[dict[str, str]]:
    rec_set = set(
        recommended_components
        if recommended_components is not None
        else recommend_components(inspection)
    )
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
    if "gates" not in rec_set:
        roadmap_path = inspection.target / "docs" / "plans" / "00-ROADMAP.md"
        if not inspection.roadmap_exempted and not roadmap_path.exists() and not roadmap_path.is_symlink():
            conflicts.append(
                {
                    "code": "roadmap-incompatible-docs-chain",
                    "severity": "warning",
                    "path": "docs/plans/00-ROADMAP.md",
                    "message": "Custom scripts/check_docs_chain.py does not exempt 00-ROADMAP.md; adoption skips creating docs/plans/00-ROADMAP.md when 'gates' is excluded.",
                    "resolution": "Keep docs/plans/00-ROADMAP.md skipped (upstream template saved in .sdlc/.backup/) or exempt 00-ROADMAP.md in scripts/check_docs_chain.py.",
                }
            )
        if inspection.has_antigravity_hooks or exact_regular_file(inspection.target, "_agents/hooks.json"):
            conflicts.append(
                {
                    "code": "existing-antigravity-hooks",
                    "severity": "info",
                    "path": "_agents/hooks.json",
                    "message": "Existing _agents/hooks.json detected; adoption skips creating duplicate .agents/hooks.json when 'gates' is excluded.",
                    "resolution": "Keep _agents/hooks.json and merge any desired rules from the upstream snapshot under .sdlc/.backup/.",
                }
            )
        guard_py_active = inspection.has_claude_guard or exact_regular_file(
            inspection.target, ".claude/hooks/guard.py"
        )
        guard_json_path = inspection.target / ".sdlc" / "guard.json"
        if guard_py_active and not guard_json_path.exists() and not guard_json_path.is_symlink():
            conflicts.append(
                {
                    "code": "dormant-guard-config-deferred",
                    "severity": "info",
                    "path": ".sdlc/guard.json",
                    "message": ".claude/hooks/guard.py is active and 'gates' is excluded; dormant .sdlc/guard.json is deferred to backup upstream reference.",
                    "resolution": "Review AST-inherited baseline in .sdlc/.backup/<UTC>/upstream/.sdlc/guard.json or include 'gates' when migrating.",
                }
            )
    cg = inspection.claude_guard
    if cg.dynamic_flags or cg.parse_error:
        reason = cg.parse_error or ("dynamic non-literal guard constants: " + ", ".join(cg.dynamic_flags))
        conflicts.append(
            {
                "code": "guard-ast-dynamic",
                "severity": "info",
                "path": ".claude/hooks/guard.py",
                "message": f"Static AST guard inspection fell back to defaults ({reason}).",
                "resolution": "Verify fallback guard settings manually in auto_baseline_guard / .claude/hooks/guard.py.",
            }
        )
    for rel in inspection.custom_skills:
        if rel.startswith(".claude/skills/"):
            skill_name = rel[len(".claude/skills/") :]
            if skill_name in CATALOG_SKILLS:
                conflicts.append(
                    {
                        "code": "catalog-skill-replace",
                        "severity": "info",
                        "path": rel,
                        "message": f"Catalog skill '{skill_name}' in .claude/skills/ will be backed up and replaced by upstream .agents/skills/{skill_name}/.",
                        "resolution": "Review backed up copy under .sdlc/.backup/ if custom edits need manual merging.",
                    }
                )
                continue
        conflicts.append(
            {
                "code": "custom-skill",
                "severity": "info",
                "path": rel,
                "message": "Existing custom skill will be preserved.",
                "resolution": "Keep custom skill intact and map it in AGENTS.md SDLC Trigger Matrix via /adopt-sdlc.",
            }
        )
    seen_agent_rels: set[str] = set()
    claude_agents_dir = inspection.target / ".claude" / "agents"
    if (
        is_physical_dir(inspection.target, ".claude/agents")
        and not (claude_agents_dir / ".agent-surfaces-copy").is_file()
    ):
        for entry in sorted(claude_agents_dir.iterdir()):
            if entry.name == ".DS_Store":
                continue
            if not entry.is_file() or entry.is_symlink() or entry.suffix != ".md":
                continue
            rel = f".claude/agents/{entry.name}"
            seen_agent_rels.add(rel)
            stem = entry.stem
            if stem in CATALOG_AGENTS:
                conflicts.append(
                    {
                        "code": "catalog-agent-replace",
                        "severity": "info",
                        "path": rel,
                        "message": f"Catalog agent '{stem}' in .claude/agents/ will be backed up and replaced by upstream .agents/agents/{entry.name}.",
                        "resolution": "Review backed up copy under .sdlc/.backup/ if custom edits need manual merging.",
                    }
                )
            elif stem in RETIRED_SDLC_AGENTS:
                conflicts.append(
                    {
                        "code": "retired-sdlc-agent",
                        "severity": "warning",
                        "path": rel,
                        "message": f"Retired SDLC-pipeline agent '{stem}' will be backed up and removed during consolidation.",
                        "resolution": "Verify no workflow depends on this retired SDLC agent; recover from .sdlc/.backup/ if needed.",
                    }
                )
            elif _has_sdlc_agent_hints(entry):
                conflicts.append(
                    {
                        "code": "custom-agent-sdlc-check",
                        "severity": "warning",
                        "path": rel,
                        "message": "Bespoke agent references SDLC review/chain keywords and will be retained in .agents/agents/ for review.",
                        "resolution": "Review for overlap with catalog agents during /adopt-sdlc and map in AGENTS.md if retained.",
                    }
                )
            else:
                conflicts.append(
                    {
                        "code": "custom-agent",
                        "severity": "info",
                        "path": rel,
                        "message": "Existing custom agent will be preserved.",
                        "resolution": "Keep custom agent intact and reconcile any upstream additions manually.",
                    }
                )
    for rel in inspection.custom_agents:
        if rel in seen_agent_rels:
            continue
        if _has_sdlc_agent_hints(inspection.target / rel):
            conflicts.append(
                {
                    "code": "custom-agent-sdlc-check",
                    "severity": "warning",
                    "path": rel,
                    "message": "Bespoke agent references SDLC review/chain keywords and will be retained in .agents/agents/ for review.",
                    "resolution": "Review for overlap with catalog agents during /adopt-sdlc and map in AGENTS.md if retained.",
                }
            )
        else:
            conflicts.append(
                {
                    "code": "custom-agent",
                    "severity": "info",
                    "path": rel,
                    "message": "Existing custom agent will be preserved.",
                    "resolution": "Keep custom agent intact and reconcile any upstream additions manually.",
                }
            )
    for ptr_rel, redundant_set in _POINTER_TARGETS:
        if not exact_regular_file(inspection.target, ptr_rel):
            continue
        try:
            ptr_obj = json.loads((inspection.target / ptr_rel).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            conflicts.append(
                {
                    "code": "invalid-agents-pointer",
                    "severity": "warning",
                    "path": ptr_rel,
                    "message": f"{ptr_rel} could not be parsed as JSON ({exc}); adoption leaves it untouched.",
                    "resolution": f"Fix JSON formatting or entries list in {ptr_rel} manually.",
                }
            )
            continue
        if not isinstance(ptr_obj, dict) or not isinstance(ptr_obj.get("entries"), list):
            conflicts.append(
                {
                    "code": "invalid-agents-pointer",
                    "severity": "warning",
                    "path": ptr_rel,
                    "message": f"{ptr_rel} is missing a list 'entries' field; adoption leaves it untouched.",
                    "resolution": f"Ensure {ptr_rel} contains a top-level object with an 'entries' array.",
                }
            )
            continue
        if any(
            isinstance(e, dict)
            and isinstance(e.get("path"), str)
            and _normalize_pointer_path(e["path"]) in redundant_set
            for e in ptr_obj["entries"]
        ):
            conflicts.append(
                {
                    "code": "redundant-agents-pointer",
                    "severity": "info",
                    "path": ptr_rel,
                    "message": f"{ptr_rel} contains redundant .claude/.agents pointer entries that will be pruned after symlink consolidation.",
                    "resolution": "Allow --adopt to back up and prune or retire redundant entries after .claude/ symlinks succeed.",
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
        "conflicts": _collect_conflicts(inspection, rec_components),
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


def _strip_ds_store_in_tree(root: Path) -> None:
    for ds_file in list(root.rglob(".DS_Store")):
        if ds_file.is_file() and not ds_file.is_symlink():
            ds_file.unlink()


def _prune_agents_pointer(
    resolved: Path,
    ptr_rel: str,
    redundant_set: frozenset[str],
    *,
    dry_run: bool,
    ensure_backup: Any,
    backed_up: set[str],
    ops_log: list[str],
    advisories: list[str],
) -> bool:
    if not exact_regular_file(resolved, ptr_rel):
        return False
    ptr_path = resolved / ptr_rel
    try:
        data = json.loads(ptr_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        advisories.append(
            f"[ADVISORY] {ptr_rel} is invalid JSON or missing an 'entries' list; left untouched."
        )
        return False
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        advisories.append(
            f"[ADVISORY] {ptr_rel} is invalid JSON or missing an 'entries' list; left untouched."
        )
        return False
    entries = data["entries"]
    kept = [
        item
        for item in entries
        if not (
            isinstance(item, dict)
            and isinstance(item.get("path"), str)
            and _normalize_pointer_path(item["path"]) in redundant_set
        )
    ]
    if len(kept) == len(entries):
        return False
    if not dry_run:
        backup_file(resolved, ptr_rel, ensure_backup(), backed_up)
    if len(kept) == 0:
        if not dry_run:
            ptr_path.unlink()
        ops_log.append(f"  [REMOVE] {ptr_rel} (all redundant pointers retired; backed up)")
    else:
        if not dry_run:
            data["entries"] = kept
            ptr_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        ops_log.append(
            f"  [REWRITE] {ptr_rel} (pruned redundant .claude/.agents entries; retained {len(kept)})"
        )
    return not dry_run


def _consolidate_claude_surfaces(
    resolved: Path,
    *,
    dry_run: bool,
    force: bool,
    ensure_backup: Any,
    backed_up: set[str],
    files_map: dict[str, dict[str, Any]],
    ops_log: list[str],
    advisories: list[str],
    manual_migrations: list[tuple[str, str]],
) -> tuple[bool, bool, bool]:
    """Consolidate physical ``.claude/{skills,agents}/`` into ``.agents/`` + symlinks."""
    mutated = False
    skills_ready_dry = False
    agents_ready_dry = False

    def _finalize_symlink(
        phys_dir: Path,
        rel_dir: str,
        link_target: str,
    ) -> tuple[bool, bool]:
        nonlocal mutated
        if dry_run:
            ops_log.append(f"  [CONSOLIDATE] {rel_dir} -> {link_target}")
            return False, True
        leftovers = list(phys_dir.iterdir())
        if not all(
            p.name == ".DS_Store" and p.is_file() and not p.is_symlink()
            for p in leftovers
        ):
            manual_migrations.append(
                (rel_dir, f"unresolved entries remain in {rel_dir}; resolve manually")
            )
            return False, False
        for ds_entry in leftovers:
            backup_file(resolved, f"{rel_dir}/{ds_entry.name}", ensure_backup(), backed_up)
            ds_entry.unlink()
        phys_dir.rmdir()
        try:
            os.symlink(link_target, phys_dir)
        except (OSError, NotImplementedError) as exc:
            bak_dir = ensure_backup() / rel_dir
            if bak_dir.is_dir():
                shutil.copytree(bak_dir, phys_dir, symlinks=True, dirs_exist_ok=True)
            else:
                phys_dir.mkdir(parents=True, exist_ok=True)
            manual_migrations.append(
                (rel_dir, f"could not create symlink -> {link_target} ({exc})")
            )
            return False, False
        mutated = True
        files_map[rel_dir] = {"ownership": "managed", "symlink_target": link_target}
        ops_log.append(f"  [CONSOLIDATE] {rel_dir} -> {link_target}")
        return True, False

    skills_dir = resolved / ".claude" / "skills"
    if (
        is_physical_dir(resolved, ".claude/skills")
        and not (skills_dir / ".agent-surfaces-copy").is_file()
    ):
        skills_ok = True
        for entry in sorted(skills_dir.iterdir()):
            if entry.name == ".DS_Store":
                continue
            src_rel = f".claude/skills/{entry.name}"
            if entry.is_dir() and not entry.is_symlink():
                if entry.name in CATALOG_SKILLS:
                    if not dry_run:
                        backup_file(resolved, src_rel, ensure_backup(), backed_up)
                        shutil.rmtree(entry)
                        mutated = True
                    ops_log.append(
                        f"  [BACKUP+REPLACE] {src_rel} -> .agents/skills/{entry.name}/ (upstream catalog)"
                    )
                else:
                    dst_rel = f".agents/skills/{entry.name}"
                    safety = check_write_safety(resolved, dst_rel, force=force)
                    if not safety.safe:
                        manual_migrations.append((src_rel, safety.detail))
                        skills_ok = False
                        continue
                    dst = resolved / dst_rel
                    if not dst.exists() and not dst.is_symlink():
                        if not dry_run:
                            backup_file(resolved, src_rel, ensure_backup(), backed_up)
                            dst.parent.mkdir(parents=True, exist_ok=True)
                            shutil.move(str(entry), str(dst))
                            _strip_ds_store_in_tree(dst)
                            mutated = True
                        ops_log.append(f"  [MOVE] {src_rel} -> {dst_rel}/")
                    elif dst.is_dir() and not dst.is_symlink() and _trees_equal_ignoring_ds_store(entry, dst):
                        if not dry_run:
                            backup_file(resolved, src_rel, ensure_backup(), backed_up)
                            shutil.rmtree(entry)
                            mutated = True
                        ops_log.append(f"  [REMOVE] {src_rel} (duplicate of {dst_rel}/; backed up)")
                    else:
                        if not dry_run:
                            backup_file(resolved, src_rel, ensure_backup(), backed_up)
                        manual_migrations.append(
                            (src_rel, f"collision with existing {dst_rel}; merge manually and remove {src_rel}")
                        )
                        skills_ok = False
            elif entry.is_symlink():
                manual_migrations.append(
                    (src_rel, f"symlink entry in .claude/skills cannot be auto-consolidated; resolve {src_rel} manually")
                )
                skills_ok = False
            elif entry.is_file():
                dst_rel = f".agents/skills/{entry.name}"
                safety = check_write_safety(resolved, dst_rel, force=force)
                dst = resolved / dst_rel
                if safety.safe and not dst.exists() and not dst.is_symlink():
                    if not dry_run:
                        backup_file(resolved, src_rel, ensure_backup(), backed_up)
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(entry), str(dst))
                        mutated = True
                    ops_log.append(f"  [MOVE] {src_rel} -> {dst_rel}")
                else:
                    if not dry_run and safety.safe and (dst.exists() or dst.is_symlink()):
                        backup_file(resolved, src_rel, ensure_backup(), backed_up)
                    detail = (
                        safety.detail
                        if not safety.safe
                        else f"collision with existing {dst_rel}; merge manually and remove {src_rel}"
                    )
                    manual_migrations.append((src_rel, detail))
                    skills_ok = False
            else:
                manual_migrations.append(
                    (src_rel, f"unsupported entry in .claude/skills; resolve {src_rel} manually")
                )
                skills_ok = False
        if skills_ok:
            _, skills_ready_dry = _finalize_symlink(
                skills_dir, ".claude/skills", "../.agents/skills"
            )

    agents_dir = resolved / ".claude" / "agents"
    if (
        is_physical_dir(resolved, ".claude/agents")
        and not (agents_dir / ".agent-surfaces-copy").is_file()
    ):
        agents_ok = True
        for entry in sorted(agents_dir.iterdir()):
            if entry.name == ".DS_Store":
                continue
            src_rel = f".claude/agents/{entry.name}"
            if entry.is_file() and not entry.is_symlink() and entry.suffix == ".md":
                stem = entry.stem
                if stem in CATALOG_AGENTS:
                    if not dry_run:
                        backup_file(resolved, src_rel, ensure_backup(), backed_up)
                        entry.unlink()
                        mutated = True
                    ops_log.append(
                        f"  [BACKUP+REPLACE] {src_rel} -> .agents/agents/{entry.name} (upstream catalog)"
                    )
                elif stem in RETIRED_SDLC_AGENTS:
                    if not dry_run:
                        backup_file(resolved, src_rel, ensure_backup(), backed_up)
                        entry.unlink()
                        mutated = True
                    ops_log.append(f"  [REMOVE] {src_rel} (retired SDLC agent)")
                else:
                    dst_rel = f".agents/agents/{entry.name}"
                    safety = check_write_safety(resolved, dst_rel, force=force)
                    has_hint = _has_sdlc_agent_hints(entry)
                    if not safety.safe:
                        manual_migrations.append((src_rel, safety.detail))
                        agents_ok = False
                        continue
                    dst = resolved / dst_rel
                    if not dst.exists() and not dst.is_symlink():
                        if not dry_run:
                            backup_file(resolved, src_rel, ensure_backup(), backed_up)
                            dst.parent.mkdir(parents=True, exist_ok=True)
                            shutil.move(str(entry), str(dst))
                            mutated = True
                        ops_log.append(f"  [MOVE] {src_rel} -> {dst_rel}")
                        if has_hint:
                            advisories.append(
                                f"[ADVISORY] Retained bespoke {dst_rel} contains SDLC-overlap keywords; "
                                "review against catalog agents during /adopt-sdlc."
                            )
                    elif (
                        dst.is_file()
                        and not dst.is_symlink()
                        and dst.read_bytes() == entry.read_bytes()
                    ):
                        if not dry_run:
                            backup_file(resolved, src_rel, ensure_backup(), backed_up)
                            entry.unlink()
                            mutated = True
                        ops_log.append(f"  [REMOVE] {src_rel} (duplicate of {dst_rel}; backed up)")
                        if has_hint:
                            advisories.append(
                                f"[ADVISORY] Retained bespoke {dst_rel} contains SDLC-overlap keywords; "
                                "review against catalog agents during /adopt-sdlc."
                            )
                    else:
                        if not dry_run:
                            backup_file(resolved, src_rel, ensure_backup(), backed_up)
                        manual_migrations.append(
                            (src_rel, f"collision with existing {dst_rel}; merge manually and remove {src_rel}")
                        )
                        agents_ok = False
            elif entry.is_file() and not entry.is_symlink():
                dst_rel = f".agents/agents/{entry.name}"
                safety = check_write_safety(resolved, dst_rel, force=force)
                dst = resolved / dst_rel
                if safety.safe and not dst.exists() and not dst.is_symlink():
                    if not dry_run:
                        backup_file(resolved, src_rel, ensure_backup(), backed_up)
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(entry), str(dst))
                        mutated = True
                    ops_log.append(f"  [MOVE] {src_rel} -> {dst_rel}")
                else:
                    if not dry_run and safety.safe and (dst.exists() or dst.is_symlink()):
                        backup_file(resolved, src_rel, ensure_backup(), backed_up)
                    detail = (
                        safety.detail
                        if not safety.safe
                        else f"collision with existing {dst_rel}; merge manually and remove {src_rel}"
                    )
                    manual_migrations.append((src_rel, detail))
                    agents_ok = False
            else:
                manual_migrations.append(
                    (src_rel, f"unsupported entry in .claude/agents; resolve {src_rel} manually")
                )
                agents_ok = False
        if agents_ok:
            _, agents_ready_dry = _finalize_symlink(
                agents_dir, ".claude/agents", "../.agents/agents"
            )

    return mutated, skills_ready_dry, agents_ready_dry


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
    deferred_guard_json = False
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
            if not (p.exists() or p.is_symlink()):
                ops_log.append(f"  [MKDIR] {d}/")
                if not dry_run:
                    p.mkdir(parents=True, exist_ok=True)
                    mutated = True

        skills_symlink_ready_dry = False
        agents_symlink_ready_dry = False
        if "surfaces" in active_set and not abort_agents:
            cons_mutated, skills_symlink_ready_dry, agents_symlink_ready_dry = _consolidate_claude_surfaces(
                resolved,
                dry_run=dry_run,
                force=force,
                ensure_backup=_ensure_backup_dir,
                backed_up=backed_up,
                files_map=files_map,
                ops_log=ops_log,
                advisories=advisories,
                manual_migrations=manual_migrations,
            )
            if cons_mutated:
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
                        and not exact_regular_file(resolved, "_agents/hooks.json")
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

            dst_path = resolved / rel
            exists_phys = dst_path.exists() or dst_path.is_symlink()
            if (
                rel == "docs/plans/00-ROADMAP.md"
                and "gates" not in active_set
                and not force
                and not exists_phys
                and not custom_docs_chain_exempts_roadmap(resolved)
            ):
                upstream_copies.append((rel, src_path, src_sha))
                advisories.append(
                    f"[ADVISORY] Skipped {rel} because 'gates' is excluded and scripts/check_docs_chain.py "
                    f"does not exempt it; template saved in __UPSTREAM_REF__:{rel}"
                )
                continue
            if (
                rel == ".sdlc/guard.json"
                and "gates" not in active_set
                and not force
                and not exists_phys
                and exact_regular_file(resolved, ".claude/hooks/guard.py")
            ):
                deferred_guard_json = True
                upstream_copies.append((rel, src_path, src_sha))
                advisories.append(
                    "[ADVISORY] Omitted dormant .sdlc/guard.json because 'gates' is excluded and "
                    ".claude/hooks/guard.py is active; reference baseline saved in __UPSTREAM_REF__:.sdlc/guard.json"
                )
                continue

            safety = check_write_safety(resolved, rel, force=force)
            if not safety.safe:
                counts["WARN+SKIP"] += 1
                ops_log.append(f"  [WARN+SKIP] {rel} ({safety.detail})")
                upstream_copies.append((rel, src_path, src_sha))
                continue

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
                try:
                    os.symlink(link_target, dst_link)
                except (OSError, NotImplementedError) as exc:
                    manual_migrations.append((rel, f"could not create symlink -> {link_target} ({exc})"))
                else:
                    mutated = True
                    files_map[rel] = {"ownership": "managed", "symlink_target": link_target}

        # Record pre-existing .claude/{skills,agents} symlinks even when gates is excluded (#62 Nit)
        if not dry_run and not abort_agents and "surfaces" in active_set:
            for rel in (".claude/skills", ".claude/agents"):
                p = resolved / rel
                if p.is_symlink():
                    files_map[rel] = {"ownership": "managed", "symlink_target": os.readlink(p)}

        # Prune/retire redundant _agents/{skills,agents}.json pointers strictly after symlink success
        if "surfaces" in active_set and not abort_agents:
            for ptr_rel, redundant_set, link_rel, expected_target, dry_ready in (
                ("_agents/skills.json", frozenset({".claude/skills", ".agents/skills"}), ".claude/skills", "../.agents/skills", skills_symlink_ready_dry),
                ("_agents/agents.json", frozenset({".claude/agents", ".agents/agents"}), ".claude/agents", "../.agents/agents", agents_symlink_ready_dry),
            ):
                link_path = resolved / link_rel
                if not dry_run:
                    ready = link_path.is_symlink() and os.readlink(link_path) == expected_target
                elif is_physical_dir(resolved, link_rel):
                    ready = dry_ready
                elif link_path.is_symlink():
                    ready = os.readlink(link_path) == expected_target
                else:
                    ready = any(r == link_rel for r, _ in staged_symlinks)
                if ready:
                    if _prune_agents_pointer(
                        resolved,
                        ptr_rel,
                        redundant_set,
                        dry_run=dry_run,
                        ensure_backup=_ensure_backup_dir,
                        backed_up=backed_up,
                        ops_log=ops_log,
                        advisories=advisories,
                    ):
                        mutated = True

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
            if deferred_guard_json:
                guard_ref = resolved_upstream_paths.get(
                    ".sdlc/guard.json",
                    f".sdlc/.backup/{timestamp}/upstream/.sdlc/guard.json",
                )
                print(
                    f"  1. Review preserved .claude/hooks/guard.py (upstream reference in {guard_ref})."
                )
            else:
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
