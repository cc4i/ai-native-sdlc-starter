"""Command-line entrypoint and flag validation for the AI-Native SDLC bootstrap engine."""

from __future__ import annotations

import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Sequence

from .adopt import run_adopt
from .constants import (
    ALWAYS_ON_TOOLS,
    LAYOUT_PATHS,
    OPTIONAL_TOOLS,
    SDLC_VERSION,
    SUPPORTED_STACKS,
    VALID_COMPONENTS,
    resolve_bootstrap_prog,
    resolve_bootstrap_version,
)
from .corpus import load_corpus
from .emit import emit_sdlc_tree
from .inspect_repo import exact_regular_file, inspect_repo, recommend_stack
from .manifest import resolve_manifest_components, write_manifest
from .plugins import install_companion_plugins, parse_plugins, print_companion_summary
from .update import compute_migration_summary, run_update
from .wizard import (
    WizardState,
    parse_tools,
    print_banner,
    print_equivalent_command,
    run_setup_wizard,
)

__all__ = ["is_starter_repo", "main", "usage"]


def _payload_from_env() -> Path | None:
    if sys.argv and sys.argv[0].endswith(".pyz"):
        cand = Path(sys.argv[0])
        if cand.is_file():
            return cand
    return None


def is_starter_repo(target: Path) -> bool:
    """Return True when ``target`` resolves to the starter repository itself."""
    resolved = target.resolve()
    return (resolved / "scripts" / "bootstrap" / "template.sh").is_file() and (
        resolved / "scripts" / "build_bootstrap.py"
    ).is_file()


def usage() -> str:
    """Return full CLI usage and flag reference."""
    prog = resolve_bootstrap_prog()
    ver = resolve_bootstrap_version() or SDLC_VERSION
    return f"""AI-Native SDLC Template Bootstrapper (v{ver})

Usage: {prog} <target-directory> [OPTIONS]

Initialize, update, or adopt an AI-Native SDLC workflow with docs-chain gates,
agent surfaces, evaluation integrity, and stack-aware verification.

Arguments:
  <target-directory>    Target repository path to initialize, adopt, or update

Modes:
  (default)             Initialize AI-Native SDLC in a new or greenfield directory
  --adopt               Onboard an existing brownfield or foreign-SDLC repository safely
  --audit               With --adopt, inspect conflicts & baseline without writing files
  --update              Upgrade an existing AI-Native SDLC repo (refuses non-SDLC repos)

Options:
  --name=NAME           Project display name (default: directory basename)
  --stack=STACK         Stack profile: python, typescript, go, rust, polyglot, generic
                        (default: auto-detected in brownfield; generic in empty dirs)
  --layout=LAYOUT       Artifact layout: tidy (.sdlc/) or legacy (scripts/) (default: tidy)
  --components=LIST     Comma-separated subset for --adopt: baseline,surfaces,gates,ci
  --tools=TOOLS         Optional agent tools beyond antigravity+claude:
                        codex, dsh, cursor, copilot, or all
  --install-plugins=P   Install companion plugins: superpowers, modern-web-guidance,
                        chrome-devtools, egm, or all
  --with-live-gate      Enable live browser verification receipt gate (default: off)
  --with-eval-integrity Require eval manifest SHA verification (default on in --adopt)
  --with-ci             Include GitHub Actions workflow (.github/workflows/sdlc-ci.yml)
  --no-ci               Omit GitHub Actions CI workflow
  --activate-hooks      Set git core.hooksPath=.githooks even if docs-chain audit fails
  --no-hooks            Do not configure git core.hooksPath automatically
  --json                Emit machine-readable JSON (only with --adopt --audit)
  --dry-run             Preview changes without modifying target files (--adopt/--update)
  --interactive         Interactively resolve modified files (only with --update)
  --keep-layout         With --update, keep a legacy root layout instead of migrating to .sdlc/
  --force               Overwrite modified files / re-initialize starter check
  --yes, -y             Accept defaults non-interactively
  --no-git              Skip automatic git init and initial commit during init
  -h, --help            Show this help message and exit (0)
"""


def _parse_flag_value(argv: Sequence[str], idx: int, flag: str) -> tuple[str, int]:
    arg = argv[idx]
    if "=" in arg:
        return arg.split("=", 1)[1], idx + 1
    if idx + 1 < len(argv) and not argv[idx + 1].startswith("-"):
        return argv[idx + 1], idx + 2
    return "", idx + 1


def _err(msg: str) -> None:
    print(f"❌ {msg}", file=sys.stderr)


def _git_commit_user_args(repo: Path) -> list[str]:
    name_res = subprocess.run(
        ["git", "-C", str(repo), "config", "--get", "user.name"],
        capture_output=True,
        text=True,
        check=False,
    )
    email_res = subprocess.run(
        ["git", "-C", str(repo), "config", "--get", "user.email"],
        capture_output=True,
        text=True,
        check=False,
    )
    args: list[str] = ["git", "-C", str(repo)]
    if not name_res.stdout.strip():
        args.extend(["-c", "user.name=SDLC Bootstrap"])
    if not email_res.stdout.strip():
        args.extend(["-c", "user.email=sdlc-bootstrap@example.com"])
    return args


def _init_git_repo(target: Path) -> bool:
    """Initialize git if needed and create the initial commit; return True if committed."""
    if shutil.which("git") is None:
        return False
    git_dir = target / ".git"
    had_git = git_dir.exists()
    if not had_git:
        init_res = subprocess.run(
            ["git", "-C", str(target), "init", "-q", "-b", "main"],
            capture_output=True,
            check=False,
        )
        if init_res.returncode != 0:
            subprocess.run(["git", "-C", str(target), "init", "-q"], check=False)

    has_head = (
        subprocess.run(
            ["git", "-C", str(target), "rev-parse", "--verify", "HEAD"],
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )

    committed = False
    if not had_git or not has_head:
        subprocess.run(["git", "-C", str(target), "add", "--", "."], check=False)
        cmt = subprocess.run(
            [*_git_commit_user_args(target), "commit", "-q", "-m", "feat: initialize repository with AI-Native SDLC architecture"],
            capture_output=True,
            check=False,
        )
        committed = cmt.returncode == 0
    return committed


def _configure_init_hooks_path(target: Path, *, no_hooks: bool, force: bool) -> None:
    if no_hooks or not (target / ".githooks").is_dir():
        return
    cur_hp = subprocess.run(
        ["git", "-C", str(target), "config", "--get", "core.hooksPath"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if not cur_hp or cur_hp == ".githooks" or force:
        subprocess.run(["git", "-C", str(target), "config", "core.hooksPath", ".githooks"], check=False)


def _run_init(
    *,
    target_path: Path,
    project_name: str,
    name_explicit: bool,
    stack_arg: str | None,
    layout_arg: str,
    tools: list[str],
    tools_explicit: bool,
    plugins: list[str],
    plugins_explicit: bool,
    with_live_gate: bool,
    with_eval_integrity: bool | None,
    with_ci: bool,
    ci_explicit: bool,
    force: bool,
    yes: bool,
    no_git: bool,
    no_hooks: bool,
    activate_hooks: bool,
    payload_source: Path | None,
) -> int:
    resolved = target_path.resolve()
    existed_before = resolved.exists()
    resolved.mkdir(parents=True, exist_ok=True)
    inspection = inspect_repo(resolved)
    eff_detected = list(inspection.detected_stacks)
    eff_stack = stack_arg if stack_arg else recommend_stack(eff_detected)
    eff_project_name = project_name or resolved.name
    eff_layout = layout_arg or "tidy"
    had_git_dir = (resolved / ".git").exists()
    init_git_default = (not no_git) and (not had_git_dir)
    stack_source = "flag" if stack_arg is not None else ("detected" if eff_detected else "default")

    state = WizardState(
        target_dir=str(target_path),
        target_full=resolved,
        target_created=not existed_before,
        mode="init",
        layout=eff_layout,
        layout_from=eff_layout,
        project_name=eff_project_name,
        stack=eff_stack,
        detected_stacks=eff_detected,
        stack_source=stack_source,
        tools=list(tools),
        plugins=list(plugins),
        with_live_gate=with_live_gate,
        with_eval_integrity=bool(with_eval_integrity),
        init_git=init_git_default,
        with_ci=with_ci,
        ci_explicit=ci_explicit,
        no_ci_flag=(ci_explicit and not with_ci),
        with_ci_flag=(ci_explicit and with_ci),
        force=force,
        assume_yes=yes,
        activate_hooks=activate_hooks,
        no_hooks=no_hooks,
        src_name=("flag" if name_explicit else "default"),
        src_tools=("flag" if tools_explicit else "default"),
        src_plugins=("flag" if plugins_explicit else "default"),
        src_live=("flag" if with_live_gate else "default"),
        src_eval=("flag" if with_eval_integrity is not None else "default"),
        src_git=("flag" if no_git else ("detected" if had_git_dir else "default")),
    )

    if not run_setup_wizard(state):
        return 0
    print_equivalent_command(state)
    print_banner(use_color=True)

    eff_layout = state.layout or "tidy"
    eff_stack = state.stack or "generic"
    eff_project_name = state.project_name or resolved.name
    eff_tools = list(state.tools)
    eff_plugins = list(state.plugins)
    eff_live = state.with_live_gate
    eff_eval = state.with_eval_integrity
    eff_ci = state.with_ci
    eff_no_git = not state.init_git
    eff_no_hooks = state.no_hooks

    if exact_regular_file(resolved, ".sdlc/manifest.json") and not force:
        print(
            "ℹ️  Target already contains .sdlc/manifest.json; preserving existing modified files "
            "(use --update for routine upgrades or --force to overwrite)."
        )

    scripts_dir_rel = LAYOUT_PATHS[eff_layout]["scripts_dir"]
    init_components = ["baseline", "surfaces", "gates"] + (["ci"] if eff_ci else [])

    report = emit_sdlc_tree(
        resolved,
        layout=eff_layout,
        stack=eff_stack,
        detected_stacks=eff_detected,
        project_name=eff_project_name,
        tools=eff_tools,
        with_live_gate=eff_live,
        with_eval_integrity=eff_eval,
        with_ci=eff_ci,
        force=force,
        preserve_existing=not force,
        components=init_components,
        payload_source=payload_source,
        run_post_hooks=True,
    )

    index_script = resolved / scripts_dir_rel / "generate_docs_index.py"
    if exact_regular_file(resolved, f"{scripts_dir_rel}/generate_docs_index.py"):
        subprocess.run(
            [sys.executable, "-B", str(index_script), "--repo", str(resolved)],
            capture_output=True,
            text=True,
            check=False,
        )

    write_manifest(
        resolved,
        layout=eff_layout,
        version=resolve_bootstrap_version() or SDLC_VERSION,
        project_name=eff_project_name,
        stack=eff_stack,
        detected_stacks=eff_detected,
        components=init_components,
        with_live_gate=eff_live,
        with_eval_integrity=eff_eval,
        with_ci=eff_ci,
        tools=eff_tools,
    )

    if not eff_no_git and shutil.which("git") is not None:
        committed_initial = _init_git_repo(resolved)
        head_res = subprocess.run(
            ["git", "-C", str(resolved), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        sha = head_res.stdout.strip()
        fm_path = resolved / "docs" / "FEATURE-MAP.md"
        if (
            head_res.returncode == 0
            and sha
            and exact_regular_file(resolved, "docs/FEATURE-MAP.md")
        ):
            fm_text = fm_path.read_text(encoding="utf-8", errors="ignore")
            if "`0000000`" in fm_text:
                fm_path.write_text(fm_text.replace("`0000000`", f"`{sha}`"), encoding="utf-8")
                write_manifest(
                    resolved,
                    layout=eff_layout,
                    version=resolve_bootstrap_version() or SDLC_VERSION,
                    project_name=eff_project_name,
                    stack=eff_stack,
                    detected_stacks=eff_detected,
                    components=init_components,
                    with_live_gate=eff_live,
                    with_eval_integrity=eff_eval,
                    with_ci=eff_ci,
                    tools=eff_tools,
                )
                if committed_initial:
                    subprocess.run(
                        ["git", "-C", str(resolved), "add", "--", "docs/FEATURE-MAP.md", ".sdlc/manifest.json"],
                        check=False,
                    )
                    subprocess.run(
                        [*_git_commit_user_args(resolved), "commit", "-q", "-m", "chore: stamp docs/FEATURE-MAP.md and manifest against initial commit"],
                        capture_output=True,
                        check=False,
                    )
        _configure_init_hooks_path(resolved, no_hooks=eff_no_hooks, force=force)

    print(f"✅ AI-Native SDLC initialized in '{resolved}' ({eff_stack}, layout={eff_layout}).")
    if report.skipped:
        print(f"   Preserved {len(report.skipped)} existing file(s); pass --force to overwrite.")
    print("")
    print("Next steps:")
    print(f"  cd {shlex.quote(str(target_path))}")
    print("  • Rules & triggers:   AGENTS.md")
    if "dsh" in eff_tools:
        print("  • DeepSeek Harness:   DSH.md points to AGENTS.md; skills auto-loaded from .agents/skills/")
    if "codex" in eff_tools:
        print("  • OpenAI Codex:       AGENTS.md + .agents/skills/; subagents in .codex/agents/")
    if "cursor" in eff_tools:
        print("  • Cursor:             AGENTS.md, .agents/skills/, and .claude/agents load natively")
    if "copilot" in eff_tools:
        print("  • GitHub Copilot:     AGENTS.md + .agents/skills/; custom agents in .github/agents/")
    print("  make verify")
    print_companion_summary(stack=eff_stack, detected_stacks=eff_detected)
    if eff_plugins:
        install_companion_plugins(eff_plugins)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint called by ``engine/__main__.py`` inside ``sdlc.pyz``."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(usage(), end="")
        return 0

    for a in args:
        if a in ("-h", "--help"):
            print(usage(), end="")
            return 0

    target_dir: str | None = None
    name_arg: str | None = None
    stack_arg: str | None = None
    layout_arg: str | None = None
    tools_arg: str | None = None
    plugins_arg: str | None = None
    components_arg: str | None = None
    components_passed = False

    mode_adopt = False
    mode_audit = False
    mode_update = False
    json_output = False
    dry_run = False
    interactive = False
    force = False
    yes = False
    no_git = False
    with_live_gate = False
    with_eval_integrity: bool | None = None
    with_ci_flag = False
    no_ci_flag = False
    activate_hooks = False
    no_hooks = False
    migrate_layout = True
    keep_layout_explicit = False

    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--adopt":
            mode_adopt = True
            i += 1
        elif arg == "--audit":
            mode_audit = True
            i += 1
        elif arg == "--update":
            mode_update = True
            i += 1
        elif arg == "--json":
            json_output = True
            i += 1
        elif arg == "--dry-run":
            dry_run = True
            i += 1
        elif arg == "--interactive":
            interactive = True
            i += 1
        elif arg == "--keep-layout":
            migrate_layout = False
            keep_layout_explicit = True
            i += 1
        elif arg == "--force":
            force = True
            i += 1
        elif arg in ("--yes", "-y"):
            yes = True
            i += 1
        elif arg == "--no-git":
            no_git = True
            i += 1
        elif arg == "--with-live-gate":
            with_live_gate = True
            i += 1
        elif arg == "--with-eval-integrity":
            with_eval_integrity = True
            i += 1
        elif arg == "--with-ci":
            with_ci_flag = True
            i += 1
        elif arg == "--no-ci":
            no_ci_flag = True
            i += 1
        elif arg == "--activate-hooks":
            activate_hooks = True
            i += 1
        elif arg == "--no-hooks":
            no_hooks = True
            i += 1
        elif arg == "--name" or arg.startswith("--name="):
            name_arg, i = _parse_flag_value(args, i, "--name")
        elif arg == "--stack" or arg.startswith("--stack="):
            stack_arg, i = _parse_flag_value(args, i, "--stack")
        elif arg == "--layout" or arg.startswith("--layout="):
            layout_arg, i = _parse_flag_value(args, i, "--layout")
        elif arg == "--tools" or arg.startswith("--tools="):
            tools_arg, i = _parse_flag_value(args, i, "--tools")
        elif arg == "--install-plugins" or arg.startswith("--install-plugins="):
            plugins_arg, i = _parse_flag_value(args, i, "--install-plugins")
        elif arg == "--components" or arg.startswith("--components="):
            components_passed = True
            components_arg, i = _parse_flag_value(args, i, "--components")
        elif arg.startswith("-"):
            _err(f"Unknown option: {arg}")
            return 1
        else:
            if target_dir is None:
                target_dir = arg
            else:
                _err(f"Unexpected positional argument: {arg}")
                return 1
            i += 1

    # ------------------------------------------------------------------
    # Exit 2 validation gate (Spec §3.4.2) BEFORE any target writes
    # ------------------------------------------------------------------
    if mode_adopt and mode_update:
        _err("Cannot combine --adopt and --update.")
        return 2
    if mode_audit and not mode_adopt:
        _err("--audit requires --adopt.")
        return 2
    if mode_audit and interactive:
        _err("Cannot combine --audit and --interactive.")
        return 2
    if mode_audit and force:
        _err("Cannot combine --audit and --force.")
        return 2
    if json_output and not (mode_adopt and mode_audit):
        _err("--json requires both --adopt and --audit.")
        return 2
    if components_passed and not mode_adopt:
        _err("--components is only supported with --adopt.")
        return 2
    parsed_components: list[str] | None = None
    if components_passed:
        raw_parts = [p.strip() for p in (components_arg or "").split(",") if p.strip()]
        if not raw_parts:
            _err("--components cannot be empty. Valid values: " + ", ".join(VALID_COMPONENTS))
            return 2
        unknown_comps = [p for p in raw_parts if p not in VALID_COMPONENTS]
        if unknown_comps:
            _err(
                f"Unknown component(s) in --components: {', '.join(unknown_comps)}. "
                f"Valid values: {', '.join(VALID_COMPONENTS)}"
            )
            return 2
        parsed_components = [c for c in VALID_COMPONENTS if c in raw_parts]
        if no_ci_flag and "ci" in parsed_components:
            _err("Conflicting flags: --components includes 'ci' and --no-ci was specified.")
            return 2
        if with_ci_flag and "ci" not in parsed_components:
            _err("Conflicting flags: --with-ci specified while --components excludes 'ci'.")
            return 2
    if activate_hooks and no_hooks:
        _err("Cannot combine --activate-hooks and --no-hooks.")
        return 2

    # ------------------------------------------------------------------
    # Exit 1 legacy & target validation BEFORE creating directories
    # ------------------------------------------------------------------
    if with_ci_flag and no_ci_flag:
        _err("--no-ci and --with-ci cannot be combined.")
        return 1
    if stack_arg is not None and stack_arg not in SUPPORTED_STACKS:
        _err(
            f"Unsupported --stack '{stack_arg}'. "
            f"Supported stacks: {', '.join(SUPPORTED_STACKS)}"
        )
        return 1
    if layout_arg is not None and layout_arg not in LAYOUT_PATHS:
        _err(f"Unsupported --layout '{layout_arg}'. Valid layouts: tidy, legacy")
        return 1
    if mode_adopt and layout_arg == "legacy":
        _err("--adopt only supports tidy (.sdlc/) layout.")
        return 1

    parsed_tools = list(ALWAYS_ON_TOOLS)
    if tools_arg is not None:
        try:
            parsed_tools = parse_tools(tools_arg)
        except ValueError as exc:
            _err(f"{exc} (optional tools: {', '.join(OPTIONAL_TOOLS)})")
            return 1

    parsed_plugins: list[str] = []
    if plugins_arg is not None:
        try:
            parsed_plugins = parse_plugins(plugins_arg)
        except ValueError as exc:
            _err(str(exc))
            return 1

    if mode_update and interactive and force:
        _err("Cannot pass both --interactive and --force with --update.")
        return 1
    if dry_run and not (mode_update or mode_adopt):
        _err("--dry-run requires --update or --adopt.")
        return 1
    if interactive and not mode_update:
        _err("--interactive requires --update.")
        return 1

    if target_dir is None:
        if mode_adopt:
            target_dir = "."
        else:
            _err("Missing required <target-directory>. Run with --help for usage.")
            return 1

    target_path = Path(target_dir)
    payload_source = _payload_from_env()

    if (mode_update or mode_adopt) and (not target_path.exists() or not target_path.is_dir()):
        _err(f"Target directory '{target_path}' does not exist.")
        return 1

    if is_starter_repo(target_path):
        if mode_adopt:
            print(
                "🛡️  Safety Guard: target is the starter repository itself — cannot run --adopt on it.",
                file=sys.stderr,
            )
            return 1
        if mode_update:
            print(
                "🛡️  Safety Guard: target is the starter repository itself — cannot run --update on it.",
                file=sys.stderr,
            )
            return 1
        if not force:
            print(
                "🛡️  Safety Guard: target is the starter repository itself — pass --force to overwrite.",
                file=sys.stderr,
            )
            return 1

    ci_explicit = with_ci_flag or no_ci_flag
    eff_with_ci: bool | None = True if with_ci_flag else (False if no_ci_flag else None)

    if mode_adopt:
        if not mode_audit and not dry_run and not yes and sys.stdin.isatty() and sys.stdout.isatty():
            print_banner(use_color=True)
        rc = run_adopt(
            target_path,
            audit=mode_audit,
            json_output=json_output,
            project_name=name_arg,
            stack=stack_arg,
            tools=(parsed_tools if tools_arg is not None else None),
            components=parsed_components,
            with_live_gate=(True if with_live_gate else None),
            with_eval_integrity=with_eval_integrity,
            with_ci=eff_with_ci,
            ci_explicit=ci_explicit,
            dry_run=dry_run,
            force=force,
            activate_hooks=activate_hooks,
            no_hooks=no_hooks,
            payload_source=payload_source,
        )
        if rc == 0 and parsed_plugins and not mode_audit and not dry_run:
            install_companion_plugins(parsed_plugins)
        return rc

    if mode_update:
        resolved = target_path.resolve()
        inspection = inspect_repo(resolved, corpus=load_corpus(payload_source))
        if inspection.classification not in ("sdlc-tidy", "sdlc-legacy"):
            return run_update(
                resolved,
                payload_source=payload_source,
            )

        eff_layout = layout_arg or (
            "tidy" if (inspection.layout == "legacy" and migrate_layout) else inspection.layout
        )
        eff_stack = stack_arg or inspection.stack
        eff_project_name = name_arg or inspection.project_name
        eff_tools = parsed_tools if tools_arg is not None else list(inspection.tools)
        eff_live = True if with_live_gate else inspection.with_live_gate
        eff_eval = inspection.with_eval_integrity if with_eval_integrity is None else with_eval_integrity
        eff_components = resolve_manifest_components(
            inspection.manifest,
            with_ci=(eff_with_ci if ci_explicit else None),
        )
        eff_ci_bool = ("ci" in eff_components) if eff_with_ci is None else eff_with_ci

        state = WizardState(
            target_dir=str(target_path),
            target_full=resolved,
            target_created=False,
            mode="update",
            layout=eff_layout,
            layout_from=inspection.layout,
            migrate_layout=migrate_layout,
            keep_layout_explicit=keep_layout_explicit,
            project_name=eff_project_name,
            stack=eff_stack,
            detected_stacks=list(inspection.detected_stacks),
            stack_source=("flag" if stack_arg is not None else "detected"),
            tools=eff_tools,
            plugins=parsed_plugins,
            with_live_gate=eff_live,
            with_eval_integrity=eff_eval,
            with_ci=eff_ci_bool,
            ci_explicit=ci_explicit,
            with_ci_flag=with_ci_flag,
            no_ci_flag=no_ci_flag,
            dry_run=dry_run,
            interactive=interactive,
            force=force,
            assume_yes=yes,
            activate_hooks=activate_hooks,
            no_hooks=no_hooks,
            components=eff_components,
            src_name=("flag" if name_arg is not None else "manifest"),
            src_tools=("flag" if tools_arg is not None else "detected"),
            src_plugins=("flag" if plugins_arg is not None else "default"),
            src_live=("flag" if with_live_gate else "current"),
            src_eval=("flag" if with_eval_integrity is not None else "current"),
            src_conflict=("flag" if (interactive or force) else "default"),
        )

        def _summary_cb(st: WizardState) -> str:
            return compute_migration_summary(
                resolved,
                layout=st.layout,
                layout_from=st.layout_from,
                project_name=st.project_name,
                stack=st.stack,
                detected_stacks=st.detected_stacks,
                tools=st.tools,
                with_live_gate=st.with_live_gate,
                with_eval_integrity=st.with_eval_integrity,
                with_ci=st.with_ci,
                components=st.components,
                force=st.force,
                payload_source=payload_source,
            )

        if not run_setup_wizard(state, migration_summary_cb=_summary_cb):
            return 0
        print_equivalent_command(state)
        print_banner(use_color=True)

        eff_layout = state.layout
        eff_project_name = state.project_name
        eff_stack = state.stack
        eff_tools = list(state.tools)
        eff_live = state.with_live_gate
        eff_eval = state.with_eval_integrity
        eff_ci_bool = state.with_ci
        eff_components = list(state.components)
        dry_run = state.dry_run
        interactive = state.interactive
        force = state.force
        activate_hooks = state.activate_hooks
        no_hooks = state.no_hooks

        rc = run_update(
            resolved,
            layout=eff_layout,
            layout_from=inspection.layout,
            project_name=eff_project_name,
            stack=eff_stack,
            detected_stacks=list(inspection.detected_stacks),
            tools=eff_tools,
            with_live_gate=eff_live,
            with_eval_integrity=eff_eval,
            with_ci=eff_ci_bool,
            ci_explicit=ci_explicit,
            components=eff_components,
            dry_run=dry_run,
            interactive=interactive,
            force=force,
            activate_hooks=activate_hooks,
            no_hooks=no_hooks,
            payload_source=payload_source,
        )
        if rc == 0 and parsed_plugins and not dry_run:
            install_companion_plugins(parsed_plugins)
        return rc

    return _run_init(
        target_path=target_path,
        project_name=name_arg or "",
        name_explicit=(name_arg is not None),
        stack_arg=stack_arg,
        layout_arg=layout_arg or "tidy",
        tools=parsed_tools,
        tools_explicit=(tools_arg is not None),
        plugins=parsed_plugins,
        plugins_explicit=(plugins_arg is not None),
        with_live_gate=with_live_gate,
        with_eval_integrity=with_eval_integrity,
        with_ci=(False if no_ci_flag else True),
        ci_explicit=ci_explicit,
        force=force,
        yes=yes,
        no_git=no_git,
        no_hooks=no_hooks,
        activate_hooks=activate_hooks,
        payload_source=payload_source,
    )
