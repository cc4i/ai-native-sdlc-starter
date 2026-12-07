"""Interactive setup/update/adopt wizard using SDLC_PROMPT_INPUT or /dev/tty."""

from __future__ import annotations

import dataclasses
import os
import pathlib
import shlex
import sys
from typing import Callable, Sequence, TextIO

from .constants import (
    ALL_PLUGINS,
    ALWAYS_ON_TOOLS,
    OPTIONAL_TOOLS,
    SUPPORTED_STACKS,
    resolve_bootstrap_prog,
    resolve_bootstrap_version,
)
from .plugins import PLUGIN_LABELS, plugin_cli_found, plugin_recommended


@dataclasses.dataclass
class WizardState:
    target_dir: str
    target_full: pathlib.Path
    target_created: bool = False
    mode: str = "init"
    layout: str = "tidy"
    layout_from: str = "tidy"
    migrate_layout: bool = True
    keep_layout_explicit: bool = False
    project_name: str = ""
    stack: str = "generic"
    detected_stacks: list[str] = dataclasses.field(default_factory=list)
    stack_source: str = "default"
    tools: list[str] = dataclasses.field(default_factory=lambda: list(ALWAYS_ON_TOOLS))
    plugins: list[str] = dataclasses.field(default_factory=list)
    with_live_gate: bool = False
    with_eval_integrity: bool = False
    init_git: bool = True
    with_ci: bool = True
    ci_explicit: bool = False
    with_ci_flag: bool = False
    no_ci_flag: bool = False
    dry_run: bool = False
    interactive: bool = False
    force: bool = False
    assume_yes: bool = False
    activate_hooks: bool = False
    no_hooks: bool = False
    components: list[str] = dataclasses.field(default_factory=list)
    src_name: str = "default"
    src_tools: str = "default"
    src_plugins: str = "default"
    src_live: str = "default"
    src_eval: str = "default"
    src_git: str = "default"
    src_conflict: str = "default"
    migration_summary: str = ""

    def extra_tools(self) -> list[str]:
        return [t for t in OPTIONAL_TOOLS if t in self.tools]

    def conflict_mode(self) -> str:
        if self.force:
            return "overwrite"
        if self.interactive:
            return "ask"
        return "skip"


def parse_tools(spec: str) -> list[str]:
    """Parse ``--tools`` CSV into normalized ordered tool list; raise ``ValueError`` on unknown."""
    enabled = set(ALWAYS_ON_TOOLS)
    if spec:
        for raw_tok in spec.split(","):
            tok = "".join(raw_tok.split()).lower()
            if not tok:
                continue
            if tok in ALWAYS_ON_TOOLS:
                continue
            if tok in OPTIONAL_TOOLS:
                enabled.add(tok)
            elif tok == "all":
                enabled.update(OPTIONAL_TOOLS)
            else:
                raise ValueError(
                    f"Unknown tool '{raw_tok}' in --tools. "
                    "Allowed: antigravity, claude, codex, dsh, cursor, copilot, all."
                )
    out = list(ALWAYS_ON_TOOLS)
    for t in OPTIONAL_TOOLS:
        if t in enabled:
            out.append(t)
    return out


def open_wizard_stream(
    *,
    assume_yes: bool,
    ci_env: str | None = None,
    prompt_input_env: str | None = None,
) -> tuple[bool, bool, TextIO | None]:
    """Return ``(enabled, from_file, stream)`` using ``SDLC_PROMPT_INPUT`` or ``/dev/tty``."""
    if assume_yes:
        return False, False, None
    eff_ci = ci_env if ci_env is not None else os.environ.get("CI", "")
    if eff_ci:
        return False, False, None
    eff_prompt = (
        prompt_input_env
        if prompt_input_env is not None
        else os.environ.get("SDLC_PROMPT_INPUT", "")
    )
    if eff_prompt:
        path = pathlib.Path(eff_prompt)
        if not path.is_file() or not os.access(path, os.R_OK):
            return False, False, None
        return True, True, path.open("r", encoding="utf-8", errors="ignore")
    try:
        tty = open("/dev/tty", "r", encoding="utf-8", errors="ignore")
        return True, False, tty
    except OSError:
        return False, False, None


def _make_reader(stream: TextIO, *, from_file: bool, out: TextIO) -> Callable[[], str | None]:
    def _read() -> str | None:
        line = stream.readline()
        if not line:
            if from_file:
                out.write("\n")
            return None
        ans = line.rstrip("\r\n")
        if from_file:
            out.write(ans + "\n")
        return ans

    return _read


def wiz_yes_no(
    prompt: str,
    current: bool,
    read_fn: Callable[[], str | None],
    *,
    out: TextIO | None = None,
) -> bool:
    """Prompt for yes/no answer keeping ``current`` on empty input or EOF."""
    stream = out or sys.stdout
    hint = "[Y/n]" if current else "[y/N]"
    while True:
        stream.write(f"{prompt} {hint}: ")
        stream.flush()
        raw = read_fn()
        if raw is None:
            return current
        norm = "".join(raw.split()).lower()
        if not norm:
            return current
        if norm in ("y", "yes"):
            return True
        if norm in ("n", "no"):
            return False
        stream.write("  ⚠ Please answer y or n.\n")


def wiz_choice(
    prompt: str,
    allowed: Sequence[str],
    current: str,
    read_fn: Callable[[], str | None],
    *,
    out: TextIO | None = None,
) -> str:
    """Prompt for one of ``allowed`` choices keeping ``current`` on empty input or EOF."""
    stream = out or sys.stdout
    pipe_opts = "|".join(allowed)
    comma_opts = ",".join(allowed)
    allowed_set = set(allowed)
    while True:
        stream.write(f"{prompt} ({pipe_opts}) [{current}]: ")
        stream.flush()
        raw = read_fn()
        if raw is None:
            return current
        ans = "".join(raw.split()).lower()
        if not ans:
            return current
        if ans in allowed_set:
            return ans
        stream.write(f"  ⚠ Allowed values: {comma_opts}\n")


def wiz_rows(state: WizardState) -> list[str]:
    """Return ordered wizard row keys for ``state.mode``."""
    if state.mode == "update":
        rows = ["name", "stack", "tools", "plugins", "live", "eval", "conflict"]
        if state.layout_from == "legacy":
            rows.append("layout")
        return rows
    return ["name", "stack", "tools", "plugins", "live", "eval", "git"]


def wiz_selectable(key: str, state: WizardState) -> bool:
    """Return True if wizard row ``key`` can be interactively edited."""
    if key == "name":
        return state.mode != "update" and state.src_name != "flag"
    if key == "stack":
        return state.stack_source != "flag"
    if key == "tools":
        return state.src_tools != "flag"
    if key == "plugins":
        return state.src_plugins != "flag"
    if key == "live":
        return state.src_live != "flag"
    if key == "eval":
        return state.src_eval != "flag"
    if key == "git":
        return state.src_git != "flag"
    if key == "conflict":
        return state.src_conflict != "flag"
    if key == "layout":
        return not state.keep_layout_explicit
    return False


def _cli_found_list() -> str:
    found = [c for c in ("agy", "claude", "codex", "copilot") if plugin_cli_found(c)]
    return ", ".join(found) if found else "none"


def wiz_render(state: WizardState, *, stdout: TextIO | None = None) -> None:
    """Render the numbered wizard summary table."""
    out = stdout or sys.stdout
    out.write("\n")
    out.write(f"  {'#':<3s} {'Setting':<34s} {'Value':<46s} {'Source'}\n")
    out.write(
        f"  {'---':<3s} {'----------------------------------':<34s} "
        f"{'----------------------------------------------':<46s} {'--------'}\n"
    )
    for idx, key in enumerate(wiz_rows(state), start=1):
        extra = ""
        label = key
        value = ""
        src = "default"
        if key == "name":
            label = "Project name"
            value = state.project_name
            src = "manifest" if state.mode == "update" else state.src_name
        elif key == "stack":
            label = "Stack"
            value = state.stack
            src = state.stack_source
        elif key == "tools":
            label = "Extra agent tools"
            extra_list = state.extra_tools()
            value = ",".join(extra_list) if extra_list else "none"
            src = state.src_tools
            extra = "Antigravity + Claude Code are always on"
        elif key == "plugins":
            label = "Companion plugins (install now)"
            value = ",".join(state.plugins) if state.plugins else "none"
            src = state.src_plugins
            extra = f"CLIs found on PATH: {_cli_found_list()}"
        elif key == "live":
            label = "Live verification gate"
            value = "yes" if state.with_live_gate else "no"
            src = state.src_live
        elif key == "eval":
            label = "Eval integrity lock"
            value = "yes" if state.with_eval_integrity else "no"
            src = state.src_eval
        elif key == "git":
            label = "Initialize git"
            value = "yes" if state.init_git else "no"
            src = state.src_git
        elif key == "conflict":
            label = "Modified managed files"
            value = state.conflict_mode()
            src = state.src_conflict
        elif key == "layout":
            label = "Layout"
            src = "flag" if state.keep_layout_explicit else "default"
            value = (
                "legacy root -> tidy .sdlc/ (migrate)"
                if state.layout == "tidy"
                else "legacy root (kept)"
            )

        num = str(idx) if wiz_selectable(key, state) else f"({idx})"
        out.write(f"  {num:<3s} {label:<34s} {value:<46s} {src}\n")
        if extra:
            out.write(f"  {'':<3s} {'':<34s} {extra}\n")

    if state.mode == "update" and state.migration_summary:
        out.write(f"  {'':<3s} {'Old Gemini-era files':<34s} {state.migration_summary}\n")
    out.write("\n")


def _wiz_ask(
    key: str,
    state: WizardState,
    read_fn: Callable[[], str | None],
    *,
    migration_summary_cb: Callable[[WizardState], str] | None,
    out: TextIO,
) -> None:
    if key == "name":
        out.write(f"Project name [{state.project_name}]: ")
        out.flush()
        ans = read_fn()
        if ans:
            state.project_name = ans
            state.src_name = "changed"
    elif key == "stack":
        val = wiz_choice("Stack", SUPPORTED_STACKS, state.stack, read_fn, out=out)
        if val != state.stack:
            state.stack = val
            state.stack_source = "changed"
    elif key == "tools":
        before = state.extra_tools()
        out.write("Extra agent tools (Antigravity + Claude Code are always on):\n")
        descriptions = {
            "codex": "codex   - OpenAI Codex subagent adapters (.codex/agents/)",
            "dsh": "dsh     - DeepSeek Harness DSH.md",
            "cursor": "cursor  - Cursor (reads AGENTS.md natively)",
            "copilot": "copilot - GitHub Copilot agent adapters (.github/agents/)",
        }
        chosen: list[str] = []
        for tool in OPTIONAL_TOOLS:
            if wiz_yes_no(f"  {descriptions[tool]}", tool in state.tools, read_fn, out=out):
                chosen.append(tool)
        state.tools = [*ALWAYS_ON_TOOLS, *chosen]
        if chosen != before:
            state.src_tools = "changed"
            if migration_summary_cb is not None and state.mode == "update":
                state.migration_summary = migration_summary_cb(state)
    elif key == "plugins":
        before_plugins = list(state.plugins)
        out.write(
            f"Companion plugins to install now (into your user agent profile; CLIs found: {_cli_found_list()}):\n"
        )
        sel: list[str] = []
        for pid in ALL_PLUGINS:
            star = (
                " ★ stack"
                if plugin_recommended(
                    pid, stack=state.stack, detected_stacks=state.detected_stacks
                )
                else ""
            )
            short_desc = PLUGIN_LABELS[pid].split(": ", 1)[1]
            if wiz_yes_no(f"  {pid:<20s} - {short_desc}{star}", pid in state.plugins, read_fn, out=out):
                sel.append(pid)
        state.plugins = sel
        if sel != before_plugins:
            state.src_plugins = "changed"
    elif key == "live":
        val_b = wiz_yes_no("Live verification gate", state.with_live_gate, read_fn, out=out)
        if val_b != state.with_live_gate:
            state.with_live_gate = val_b
            state.src_live = "changed"
    elif key == "eval":
        val_b = wiz_yes_no("Eval integrity lock", state.with_eval_integrity, read_fn, out=out)
        if val_b != state.with_eval_integrity:
            state.with_eval_integrity = val_b
            state.src_eval = "changed"
    elif key == "git":
        val_b = wiz_yes_no("Initialize git", state.init_git, read_fn, out=out)
        if val_b != state.init_git:
            state.init_git = val_b
            state.src_git = "changed"
    elif key == "conflict":
        before_mode = state.conflict_mode()
        val = wiz_choice(
            "Modified managed files",
            ("skip", "ask", "overwrite"),
            before_mode,
            read_fn,
            out=out,
        )
        if val == "skip":
            state.interactive = False
            state.force = False
        elif val == "ask":
            state.interactive = True
            state.force = False
        else:
            state.interactive = False
            state.force = True
        if val != before_mode:
            state.src_conflict = "changed"
            if migration_summary_cb is not None and state.mode == "update":
                state.migration_summary = migration_summary_cb(state)
    elif key == "layout":
        val = wiz_choice("Layout", ("tidy", "legacy"), state.layout, read_fn, out=out)
        if val != state.layout:
            state.layout = val
            state.migrate_layout = val == "tidy"
            if migration_summary_cb is not None and state.mode == "update":
                state.migration_summary = migration_summary_cb(state)


def print_banner(*, stdout: TextIO | None = None, use_color: bool = False) -> None:
    """Print the AI-Native SDLC banner using the runtime bootstrap version."""
    out = stdout or sys.stdout
    ver = resolve_bootstrap_version()
    cyan_bold = "\033[0;36m\033[1m" if use_color else ""
    reset = "\033[0m" if use_color else ""
    out.write(f"{cyan_bold}\n")
    out.write("=" * 80 + "\n")
    out.write(f"  🚀 AI-Native SDLC Project Bootstrapper (Multi-Agent Edition v{ver})\n")
    out.write("=" * 80 + "\n")
    out.write(f"{reset}\n")


def print_equivalent_command(
    state: WizardState, *, stdout: TextIO | None = None
) -> str:
    """Build and print the non-interactive equivalent bootstrap command."""
    out = stdout or sys.stdout
    prog = resolve_bootstrap_prog()
    parts = [prog, shlex.quote(state.target_dir)]
    if state.mode == "update":
        parts.append("--update")
    elif state.mode == "adopt":
        parts.append("--adopt")
    else:
        if state.project_name and state.project_name != state.target_full.name:
            parts.append(f"--name={shlex.quote(state.project_name)}")
        if not state.init_git:
            parts.append("--no-git")
    if state.stack_source in ("flag", "changed"):
        parts.append(f"--stack={state.stack}")
    extra = state.extra_tools()
    if extra:
        parts.append(f"--tools={','.join(extra)}")
    if state.plugins:
        parts.append(f"--install-plugins={','.join(state.plugins)}")
    if state.with_live_gate:
        parts.append("--with-live-gate")
    if state.with_eval_integrity:
        parts.append("--with-eval-integrity")
    if not state.with_ci:
        parts.append("--no-ci")
    if state.with_ci_flag:
        parts.append("--with-ci")
    if state.interactive:
        parts.append("--interactive")
    if state.force and state.mode in ("update", "adopt"):
        parts.append("--force")
    if state.dry_run:
        parts.append("--dry-run")
    if state.activate_hooks:
        parts.append("--activate-hooks")
    if state.no_hooks:
        parts.append("--no-hooks")
    if state.mode == "adopt" and state.components:
        parts.append(f"--components={','.join(state.components)}")
    if (
        state.mode == "update"
        and state.layout_from == "legacy"
        and state.layout == "legacy"
    ):
        parts.append("--keep-layout")
    cmd = " ".join(parts) + " --yes"
    out.write("Equivalent command (no prompts):\n")
    out.write(f"  {cmd}\n")
    return cmd


def run_setup_wizard(
    state: WizardState,
    *,
    migration_summary_cb: Callable[[WizardState], str] | None = None,
    ci_env: str | None = None,
    prompt_input_env: str | None = None,
    stdout: TextIO | None = None,
) -> bool:
    """Run the interactive settings review table; return False if the user aborts."""
    out = stdout or sys.stdout
    if migration_summary_cb is not None and state.mode == "update" and not state.migration_summary:
        state.migration_summary = migration_summary_cb(state)

    enabled, from_file, stream = open_wizard_stream(
        assume_yes=state.assume_yes,
        ci_env=ci_env,
        prompt_input_env=prompt_input_env,
    )
    if not enabled or stream is None:
        out.write("Non-interactive: using defaults\n")
        wiz_render(state, stdout=out)
        return True

    read_fn = _make_reader(stream, from_file=from_file, out=out)
    try:
        out.write("🧭 Setup — review the settings below\n")
        while True:
            wiz_render(state, stdout=out)
            out.write("Proceed? [Y/n] or a number to change it (c = change all): ")
            out.flush()
            raw = read_fn()
            if raw is None:
                break
            ans = "".join(raw.split()).lower()
            if ans in ("", "y", "yes"):
                break
            if ans in ("n", "no"):
                out.write("Aborted. No files were written.\n")
                if state.target_created and state.target_full.is_dir():
                    try:
                        if not any(state.target_full.iterdir()):
                            state.target_full.rmdir()
                    except OSError:
                        return False
                return False
            if ans == "c":
                for key in wiz_rows(state):
                    if wiz_selectable(key, state):
                        _wiz_ask(
                            key,
                            state,
                            read_fn,
                            migration_summary_cb=migration_summary_cb,
                            out=out,
                        )
                continue

            rows = wiz_rows(state)
            valid_nums = [str(i) for i, k in enumerate(rows, 1) if wiz_selectable(k, state)]
            picked: str | None = None
            for i, key in enumerate(rows, 1):
                if ans == str(i) and wiz_selectable(key, state):
                    picked = key
                    break
            if picked is not None:
                _wiz_ask(
                    picked,
                    state,
                    read_fn,
                    migration_summary_cb=migration_summary_cb,
                    out=out,
                )
            else:
                opts = " ".join(valid_nums) if valid_nums else "none"
                out.write(f"  ⚠ Choose one of: {opts}, c, y, or n.\n")
    finally:
        stream.close()
    return True
