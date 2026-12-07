"""Companion plugin catalog, recommendation logic, and safe PATH-only installer."""

from __future__ import annotations

import dataclasses
import os
import shlex
import subprocess
import sys
from typing import Sequence, TextIO

from .constants import ALL_PLUGINS


@dataclasses.dataclass(frozen=True)
class PluginRow:
    id: str
    harness: str
    cli: str
    mode: str
    command: str


PLUGIN_ROWS: tuple[PluginRow, ...] = (
    PluginRow(
        "egm",
        "Antigravity",
        "agy",
        "run",
        "agy plugin install https://github.com/google/elephant-goldfish-model",
    ),
    PluginRow(
        "egm",
        "Claude Code",
        "claude",
        "run",
        "claude plugin marketplace add google/elephant-goldfish-model && claude plugin install egm@egm",
    ),
    PluginRow(
        "egm",
        "Codex",
        "codex",
        "run",
        "codex plugin marketplace add google/elephant-goldfish-model && codex plugin add egm@egm",
    ),
    PluginRow(
        "superpowers",
        "Antigravity",
        "agy",
        "run",
        "agy plugin install https://github.com/obra/superpowers",
    ),
    PluginRow(
        "superpowers",
        "Claude Code",
        "claude",
        "run",
        "claude plugin marketplace add obra/superpowers-marketplace && claude plugin install superpowers@superpowers-marketplace",
    ),
    PluginRow(
        "superpowers",
        "Copilot CLI",
        "copilot",
        "run",
        "copilot plugin marketplace add obra/superpowers-marketplace && copilot plugin install superpowers@superpowers-marketplace",
    ),
    PluginRow(
        "superpowers",
        "Codex",
        "codex",
        "print",
        "In Codex CLI run /plugins, search superpowers, select Install Plugin",
    ),
    PluginRow(
        "superpowers",
        "Cursor",
        "cursor",
        "print",
        "In Cursor Agent chat run /add-plugin superpowers",
    ),
    PluginRow(
        "modern-web-guidance",
        "Antigravity",
        "agy",
        "run",
        "agy plugin install https://github.com/GoogleChrome/modern-web-guidance",
    ),
    PluginRow(
        "modern-web-guidance",
        "Claude Code",
        "claude",
        "run",
        "claude plugin marketplace add GoogleChrome/modern-web-guidance && claude plugin install modern-web-guidance@googlechrome",
    ),
    PluginRow(
        "modern-web-guidance",
        "Codex",
        "codex",
        "run",
        "codex plugin marketplace add GoogleChrome/modern-web-guidance && codex plugin add modern-web-guidance@googlechrome",
    ),
    PluginRow(
        "modern-web-guidance",
        "Copilot CLI",
        "copilot",
        "run",
        "copilot plugin marketplace add GoogleChrome/modern-web-guidance && copilot plugin install modern-web-guidance@googlechrome",
    ),
    PluginRow(
        "modern-web-guidance",
        "Cursor / any agent",
        "npx",
        "print",
        "npx modern-web-guidance@latest install",
    ),
    PluginRow(
        "chrome-devtools",
        "Antigravity",
        "agy",
        "print",
        "Agent Marketplace: Chrome DevTools (chrome-devtools-plugin)",
    ),
    PluginRow(
        "chrome-devtools",
        "Claude Code",
        "claude",
        "run",
        "claude plugin marketplace add ChromeDevTools/chrome-devtools-mcp && claude plugin install chrome-devtools-mcp@chrome-devtools-plugins",
    ),
    PluginRow(
        "chrome-devtools",
        "Codex",
        "codex",
        "run",
        "codex plugin marketplace add ChromeDevTools/chrome-devtools-mcp && codex plugin add chrome-devtools-mcp@chrome-devtools-plugins",
    ),
    PluginRow(
        "chrome-devtools",
        "Copilot / VS Code",
        "code",
        "print",
        "Chat: Install Plugin From Source -> ChromeDevTools/chrome-devtools-mcp",
    ),
    PluginRow(
        "chrome-devtools",
        "Cursor",
        "cursor",
        "print",
        "Cursor Settings -> MCP -> New MCP Server: npx -y chrome-devtools-mcp@latest",
    ),
)

PLUGIN_LABELS: dict[str, str] = {
    "egm": "Elephant-Goldfish Model (EGM): Goldfish spec/plan review and drift checks",
    "superpowers": "Superpowers (obra/superpowers v7.0.2): brainstorm, plan, TDD, review workflows",
    "modern-web-guidance": "Modern Web Guidance (GoogleChrome/modern-web-guidance v1.0.3): web best practices",
    "chrome-devtools": "Chrome DevTools for agents (chrome-devtools-mcp v1.15.0): browser debugging and performance",
}


def parse_plugins(spec: str) -> list[str]:
    """Parse ``--install-plugins`` comma-separated tokens; raise ``ValueError`` on unknown."""
    if not spec:
        return []
    selected: list[str] = []
    for raw_tok in spec.split(","):
        tok = "".join(raw_tok.split()).lower()
        if not tok:
            continue
        if tok == "all":
            selected = list(ALL_PLUGINS)
        elif tok in ALL_PLUGINS:
            if tok not in selected:
                selected.append(tok)
        else:
            raise ValueError(
                f"Unknown plugin '{raw_tok}' in --install-plugins. "
                "Allowed: egm, superpowers, modern-web-guidance, chrome-devtools, all."
            )
    return selected


def plugin_recommended(
    plugin_id: str, *, stack: str, detected_stacks: Sequence[str] = ()
) -> bool:
    """Return True if ``plugin_id`` is recommended for the active/detected stack."""
    has_ts = stack == "typescript" or "typescript" in detected_stacks
    return has_ts and plugin_id in ("modern-web-guidance", "chrome-devtools")


def plugin_cli_found(
    cli: str, *, path_env: str | None = None, plugin_path: str | None = None
) -> bool:
    """Return True when ``cli`` is an executable file in ``SDLC_PLUGIN_PATH`` or ``PATH``."""
    lookup = (
        plugin_path
        if plugin_path is not None
        else (os.environ.get("SDLC_PLUGIN_PATH") or (path_env if path_env is not None else os.environ.get("PATH", "")))
    )
    for directory in lookup.split(os.pathsep):
        if not directory:
            continue
        cand = os.path.join(directory, cli)
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return True
    return False


def companion_markdown(*, stack: str = "generic", detected_stacks: Sequence[str] = ()) -> str:
    """Render Markdown companion plugin summary for ``README.md``."""
    lines: list[str] = []
    last = ""
    for row in PLUGIN_ROWS:
        if row.id != last:
            star = (
                " ★ Recommended for this stack"
                if plugin_recommended(row.id, stack=stack, detected_stacks=detected_stacks)
                else ""
            )
            lines.append(f"- **{PLUGIN_LABELS[row.id]}** (`{row.id}`){star}:")
            last = row.id
        lines.append(f"  - {row.harness}: `{row.command}`")
    lines.append("- **CodeGraph**: Run `codegraph init` once the repository grows beyond 25 files.")
    lines.append(
        "- Telemetry opt-outs: `SUPERPOWERS_DISABLE_TELEMETRY=1`, `CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1`. "
        "Install during bootstrap with `--install-plugins=<list|all>`."
    )
    return "\n".join(lines) + "\n"


def format_companion_summary(
    *,
    stack: str = "generic",
    detected_stacks: Sequence[str] = (),
    use_color: bool = False,
) -> str:
    """Format terminal companion plugin listing."""
    bold = "\033[1m" if use_color else ""
    yellow = "\033[0;33m" if use_color else ""
    cyan = "\033[0;36m" if use_color else ""
    reset = "\033[0m" if use_color else ""

    lines = [
        f"🧩 Optional Companion Plugins (Recommended, not required; see {bold}docs/references/companion-plugins.md{reset}):"
    ]
    last = ""
    for row in PLUGIN_ROWS:
        if row.id != last:
            star = (
                f" {yellow}★ Recommended for this stack{reset}"
                if plugin_recommended(row.id, stack=stack, detected_stacks=detected_stacks)
                else ""
            )
            lines.append(f"  • {PLUGIN_LABELS[row.id]}{star}")
            last = row.id
        lines.append(f"      {row.harness:<18s}: {cyan}{row.command}{reset}")
    lines.append(
        f"  • CodeGraph: Run {cyan}codegraph init{reset} once your codebase exceeds 25 files."
    )
    lines.append(
        f"  • Telemetry opt-outs: {cyan}SUPERPOWERS_DISABLE_TELEMETRY=1{reset}, "
        f"{cyan}CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1{reset}"
    )
    lines.append(
        f"  • Install now with {cyan}--install-plugins=<egm,superpowers,modern-web-guidance,chrome-devtools|all>{reset}"
    )
    return "\n".join(lines)


def print_companion_summary(
    *,
    stack: str = "generic",
    detected_stacks: Sequence[str] = (),
    stdout: TextIO | None = None,
    use_color: bool = False,
) -> None:
    """Print terminal companion plugin summary."""
    out = stdout or sys.stdout
    out.write(
        format_companion_summary(
            stack=stack, detected_stacks=detected_stacks, use_color=use_color
        )
        + "\n"
    )


def _run_plugin_command(cmd: str, exec_env: dict[str, str]) -> tuple[int, str]:
    outputs: list[str] = []
    for part in cmd.split(" && "):
        argv = shlex.split(part.strip())
        if not argv:
            continue
        res = subprocess.run(
            argv,
            env=exec_env,
            capture_output=True,
            text=True,
            check=False,
        )
        combined = "\n".join(x for x in (res.stdout.rstrip(), res.stderr.rstrip()) if x)
        if combined:
            outputs.append(combined)
        if res.returncode != 0:
            return res.returncode, "\n".join(outputs)
    return 0, "\n".join(outputs)


def install_companion_plugins(
    selected_plugins: Sequence[str],
    *,
    path_env: str | None = None,
    plugin_path: str | None = None,
    stdout: TextIO | None = None,
    use_color: bool = False,
) -> int:
    """Install selected companion plugins for agent CLIs found on PATH without failing bootstrap."""
    if not selected_plugins:
        return 0
    out = stdout or sys.stdout
    green = "\033[0;32m" if use_color else ""
    red = "\033[0;31m" if use_color else ""
    reset = "\033[0m" if use_color else ""

    base_path = path_env if path_env is not None else os.environ.get("PATH", "")
    extra_plugin_path = (
        plugin_path if plugin_path is not None else os.environ.get("SDLC_PLUGIN_PATH", "")
    )
    exec_path = f"{extra_plugin_path}{os.pathsep}{base_path}" if extra_plugin_path else base_path
    exec_env = dict(os.environ, PATH=exec_path)

    selected_set = set(selected_plugins)
    missing: list[str] = []
    out.write("\n")
    out.write(
        f"🧩 Installing companion plugins ({','.join(selected_plugins)}) into your user agent profile, not this repository:\n"
    )
    for row in PLUGIN_ROWS:
        if row.id not in selected_set:
            continue
        if row.mode == "run":
            if plugin_cli_found(row.cli, path_env=base_path, plugin_path=extra_plugin_path or None):
                rc, cmd_out = _run_plugin_command(row.command, exec_env)
                if rc == 0:
                    out.write(f"  {green}✅{reset} {row.id} ({row.harness}): {row.command}\n")
                else:
                    out.write(f"  {red}❌{reset} {row.id} ({row.harness}) failed: {row.command}\n")
                    for ln in cmd_out.splitlines():
                        out.write(f"       {ln}\n")
            else:
                if row.cli not in missing:
                    missing.append(row.cli)
        else:
            out.write(f"  → {row.id} ({row.harness}, run it yourself): {row.command}\n")

    for cli in missing:
        out.write(f"  skipped: {cli} not found\n")
    out.write(
        "  Telemetry opt-outs: SUPERPOWERS_DISABLE_TELEMETRY=1, CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1\n"
    )
    return 0
