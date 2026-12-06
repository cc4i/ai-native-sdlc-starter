#!/usr/bin/env bash
# ==============================================================================
# AI-Native SDLC Standalone Bootstrap Script (Multi-Agent Edition)
# ==============================================================================
# Initializes a new or existing repository with the tidy AI-Native SDLC layout
# (.sdlc/ + 5 visible root files), or safely updates an existing repository
# via --update WITHOUT needing to clone this starter repository.
#
# Usage:
#   bash bootstrap.sh [target-directory] [options]
#   curl -fsSL https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh | bash -s -- [target-directory] [options]
#
# Options:
#   --name=<name>          Project name (default: directory basename)
#   --stack=<stack>        Tech stack: python | typescript | go | rust | generic
#   --tools=<list|all>     Optional directives: codex,dsh,cursor,copilot,all (antigravity,claude always on)
#   --install-plugins=<list|all>  Install companion plugins for agent CLIs on PATH: egm,superpowers,modern-web-guidance,chrome-devtools,all
#   --yes, -y              Accept defaults without the setup wizard (also implied by CI or no terminal)
#   --keep-layout          With --update: keep a legacy root layout instead of migrating to .sdlc/
#   --with-live-gate       Enable Tier 3 cryptographic live verification receipt gate
#   --with-eval-integrity  Enable Tier 3 eval SHA-256 lock, anti-contamination & grader validation
#   --no-git               Skip git init
#   --no-ci                Do not generate .github/workflows/sdlc-ci.yml
#   --with-ci              Re-enable the generated CI workflow (with --update)
#   --update               Safely update managed SDLC files in an existing repository
#   --dry-run              Preview --update classification and JSON advisories with zero writes
#   --interactive          Prompt [y/N/d] on locally modified managed files during --update
#   --force                Overwrite existing files (in --update: forces managed files only after backup)
#   --help, -h             Show help message
# ==============================================================================

set -euo pipefail

SDLC_VERSION="1.1.0"

BOLD="\033[1m"
GREEN="\033[0;32m"
BLUE="\033[0;34m"
YELLOW="\033[0;33m"
CYAN="\033[0;36m"
RED="\033[0;31m"
RESET="\033[0m"

TARGET_DIR=""
PROJECT_NAME=""
STACK=""
TOOLS_ARG=""
TOOLS_EXPLICIT=false
STACK_EXPLICIT=false
NAME_EXPLICIT=false
LIVE_EXPLICIT=false
EVAL_EXPLICIT=false
INIT_GIT=true
FORCE=false
WITH_LIVE_GATE=false
WITH_EVAL_INTEGRITY=false
UPDATE_MODE=false
DRY_RUN=false
INTERACTIVE=false
ASSUME_YES=false
GIT_EXPLICIT=false
INSTALL_PLUGINS_ARG=""
INSTALL_PLUGINS_EXPLICIT=false
PLUGINS_CSV=""
STACK_SOURCE="default"
MIGRATE_LAYOUT=true
KEEP_LAYOUT_EXPLICIT=false
WITH_CI=true
CI_EXPLICIT=false
NO_CI_FLAG=false
WITH_CI_FLAG=false
LAYOUT_FROM=""
TARGET_CREATED=false

LAYOUT="tidy"
HAS_ANTIGRAVITY=true
HAS_CLAUDE=true
HAS_CODEX=false
HAS_DSH=false
HAS_CURSOR=false
HAS_COPILOT=false
TOOLS_CSV="antigravity,claude"

STAGING_DIR=""
BOOTSTRAP_TMP_DIR=""
cleanup_staging() {
    if [ -n "${STAGING_DIR}" ] && [ -d "${STAGING_DIR}" ]; then
        rm -rf "${STAGING_DIR}"
    fi
    if [ -n "${BOOTSTRAP_TMP_DIR}" ] && [ -d "${BOOTSTRAP_TMP_DIR}" ]; then
        rm -rf "${BOOTSTRAP_TMP_DIR}"
    fi
}
trap cleanup_staging EXIT

print_banner() {
    echo -e "${CYAN}${BOLD}"
    echo "================================================================================"
    echo "  🚀 AI-Native SDLC Project Bootstrapper (Multi-Agent Edition v${SDLC_VERSION})"
    echo "================================================================================"
    echo -e "${RESET}"
}

usage() {
    local exit_code="${1:-0}"
    print_banner
    local script_name
    script_name="$(basename "$0")"
    echo "Usage: ${script_name} <target-directory> [options]"
    echo ""
    echo "Arguments:"
    echo "  <target-directory>     Path to new or existing project folder (defaults to '.' with --update)"
    echo ""
    echo "Options:"
    echo "  --name=<name>          Project name (default: directory basename)"
    echo "  --stack=<stack>        Tech stack: python | typescript | go | rust | generic"
    echo "  --tools=<list|all>     Optional directives: codex,dsh,cursor,copilot,all (antigravity,claude always enabled)"
    echo "  --install-plugins=<list|all>  Install companion plugins (egm,superpowers,modern-web-guidance,chrome-devtools,all)"
    echo "  --yes, -y              Skip the setup wizard and accept defaults (CI or no terminal also skip it)"
    echo "  --keep-layout          With --update, keep a legacy root layout (default: migrate to tidy .sdlc/)"
    echo "  --with-live-gate       Enable Tier 3 cryptographic live verification receipt gate"
    echo "  --with-eval-integrity  Enable Tier 3 eval SHA-256 lock & grader meta-validation"
    echo "  --no-git               Do not initialize a Git repository"
    echo "  --no-ci                Do not generate .github/workflows/sdlc-ci.yml"
    echo "  --with-ci              Re-enable the generated CI workflow (with --update)"
    echo "  --update               Safely update an existing SDLC-managed repository"
    echo "  --dry-run              Preview --update actions and JSON key advisories without writing"
    echo "  --interactive          Prompt [y/N/d] on locally modified managed files during --update"
    echo "  --force                Overwrite existing configuration files (managed files only under --update)"
    echo "  -h, --help             Show this help message"
    echo ""
    echo "Examples:"
    echo "  ${script_name} ./my-new-app --name='Billing Service' --stack=python"
    echo "  ${script_name} ./my-new-app --stack=typescript --tools=codex,cursor --with-live-gate"
    echo "  ${script_name} ./existing-app --update --dry-run"
    echo "  ${script_name} ./existing-app --update --interactive"
    exit "$exit_code"
}

parse_tools() {
    local spec="$1"
    HAS_ANTIGRAVITY=true
    HAS_CLAUDE=true
    HAS_CODEX=false
    HAS_DSH=false
    HAS_CURSOR=false
    HAS_COPILOT=false

    if [ -n "$spec" ]; then
        local old_ifs="$IFS"
        IFS=','
        read -r -a raw_tokens <<< "$spec"
        IFS="$old_ifs"
        for raw_tok in "${raw_tokens[@]}"; do
            local tok
            tok="$(echo "$raw_tok" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
            if [ -z "$tok" ]; then
                continue
            fi
            case "$tok" in
                antigravity|claude)
                    ;;
                codex)
                    HAS_CODEX=true
                    ;;
                dsh)
                    HAS_DSH=true
                    ;;
                cursor)
                    HAS_CURSOR=true
                    ;;
                copilot)
                    HAS_COPILOT=true
                    ;;
                all)
                    HAS_CODEX=true
                    HAS_DSH=true
                    HAS_CURSOR=true
                    HAS_COPILOT=true
                    ;;
                *)
                    echo -e "${RED}❌ Error: Unknown tool '$raw_tok' in --tools. Allowed: antigravity, claude, codex, dsh, cursor, copilot, all.${RESET}" >&2
                    exit 1
                    ;;
            esac
        done
    fi

    local enabled=("antigravity" "claude")
    [ "$HAS_CODEX" = true ] && enabled+=("codex")
    [ "$HAS_DSH" = true ] && enabled+=("dsh")
    [ "$HAS_CURSOR" = true ] && enabled+=("cursor")
    [ "$HAS_COPILOT" = true ] && enabled+=("copilot")
    local joined
    joined="$(IFS=','; echo "${enabled[*]}")"
    TOOLS_CSV="$joined"
}

ALL_PLUGINS="egm superpowers modern-web-guidance chrome-devtools"

parse_plugins() {
    local spec="$1"
    local selected=()
    if [ -n "$spec" ]; then
        local old_ifs="$IFS"
        IFS=','
        read -r -a raw_tokens <<< "$spec"
        IFS="$old_ifs"
        for raw_tok in "${raw_tokens[@]}"; do
            local tok
            tok="$(echo "$raw_tok" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
            [ -z "$tok" ] && continue
            case "$tok" in
                egm|superpowers|modern-web-guidance|chrome-devtools)
                    case " ${selected[*]:-} " in *" $tok "*) ;; *) selected+=("$tok") ;; esac
                    ;;
                all)
                    selected=(egm superpowers modern-web-guidance chrome-devtools)
                    ;;
                *)
                    echo -e "${RED}❌ Error: Unknown plugin '$raw_tok' in --install-plugins. Allowed: egm, superpowers, modern-web-guidance, chrome-devtools, all.${RESET}" >&2
                    exit 1
                    ;;
            esac
        done
    fi
    PLUGINS_CSV="$(IFS=','; echo "${selected[*]:-}")"
}

plugin_selected() {
    case ",$PLUGINS_CSV," in *",$1,"*) return 0 ;; esac
    return 1
}

set_layout_paths() {
    if [ "$LAYOUT" = "legacy" ]; then
        SDLC_SCRIPTS_REL="scripts"
        GUARD_CFG_REL="sdlc-guard.json"
        SURFACE_CFG_REL="sdlc-surface.json"
        BOUNDARIES_CFG_REL="boundaries.json"
        BANDS_CFG_REL="bands.yaml"
        LIVE_SUITES_CFG_REL="live-suites.json"
        REVIEW_REL="REVIEW.md"
    else
        SDLC_SCRIPTS_REL=".sdlc/scripts"
        GUARD_CFG_REL=".sdlc/guard.json"
        SURFACE_CFG_REL=".sdlc/surface.json"
        BOUNDARIES_CFG_REL=".sdlc/boundaries.json"
        BANDS_CFG_REL=".sdlc/bands.yaml"
        LIVE_SUITES_CFG_REL=".sdlc/live-suites.json"
        REVIEW_REL="docs/REVIEW.md"
    fi
}

if [ $# -eq 0 ]; then
    usage 0
fi

while [ $# -gt 0 ]; do
    arg="$1"
    case "$arg" in
        -h|--help)
            usage 0
            ;;
        --name=*)
            PROJECT_NAME="${arg#*=}"
            NAME_EXPLICIT=true
            ;;
        --stack=*)
            STACK="${arg#*=}"
            STACK_EXPLICIT=true
            ;;
        --stack)
            STACK_EXPLICIT=true
            if [ $# -ge 2 ]; then
                case "$2" in
                    -*)
                        STACK=""
                        ;;
                    *)
                        STACK="$2"
                        shift
                        ;;
                esac
            else
                STACK=""
            fi
            ;;
        --tools=*)
            TOOLS_ARG="${arg#*=}"
            TOOLS_EXPLICIT=true
            ;;
        --with-live-gate)
            WITH_LIVE_GATE=true
            LIVE_EXPLICIT=true
            ;;
        --with-eval-integrity)
            WITH_EVAL_INTEGRITY=true
            EVAL_EXPLICIT=true
            ;;
        --no-git)
            INIT_GIT=false
            GIT_EXPLICIT=true
            ;;
        --no-ci)
            WITH_CI=false
            CI_EXPLICIT=true
            NO_CI_FLAG=true
            ;;
        --with-ci)
            WITH_CI=true
            CI_EXPLICIT=true
            WITH_CI_FLAG=true
            ;;
        --install-plugins=*)
            INSTALL_PLUGINS_ARG="${arg#*=}"
            INSTALL_PLUGINS_EXPLICIT=true
            ;;
        --yes|-y)
            ASSUME_YES=true
            ;;
        --keep-layout)
            MIGRATE_LAYOUT=false
            KEEP_LAYOUT_EXPLICIT=true
            ;;
        --update)
            UPDATE_MODE=true
            ;;
        --dry-run)
            DRY_RUN=true
            ;;
        --interactive)
            INTERACTIVE=true
            ;;
        --force)
            FORCE=true
            ;;
        -*)
            echo -e "${RED}Unknown option: $arg${RESET}" >&2
            usage 1
            ;;
        *)
            TARGET_DIR="$arg"
            ;;
    esac
    shift
done

if [ "$STACK_EXPLICIT" = true ]; then
    STACK="$(printf '%s' "$STACK" | tr '[:upper:]' '[:lower:]')"
    case "$STACK" in
        python|typescript|go|rust|generic)
            ;;
        *)
            echo -e "${RED}❌ Error: Unsupported --stack '${STACK}'. Expected one of: python, typescript, go, rust, generic.${RESET}" >&2
            exit 1
            ;;
    esac
fi

if { [ "$DRY_RUN" = true ] || [ "$INTERACTIVE" = true ]; } && [ "$UPDATE_MODE" = false ]; then
    echo -e "${RED}❌ Error: --dry-run and --interactive can only be used with --update.${RESET}" >&2
    exit 1
fi

if [ "$UPDATE_MODE" = true ] && [ "$INTERACTIVE" = true ] && [ "$FORCE" = true ]; then
    echo -e "${RED}❌ Error: --interactive and --force cannot be combined.${RESET}" >&2
    exit 1
fi

if [ "$NO_CI_FLAG" = true ] && [ "$WITH_CI_FLAG" = true ]; then
    echo -e "${RED}❌ Error: --no-ci and --with-ci cannot be combined.${RESET}" >&2
    exit 1
fi

if [ -z "$TARGET_DIR" ]; then
    if [ "$UPDATE_MODE" = true ]; then
        TARGET_DIR="."
    else
        echo -e "${RED}Error: Target directory required.${RESET}" >&2
        echo ""
        usage 1
    fi
fi

parse_tools "$TOOLS_ARG"
parse_plugins "$INSTALL_PLUGINS_ARG"

if ! command -v python3 >/dev/null 2>&1; then
    echo -e "${RED}❌ Error: python3 (>= 3.9) is required but was not found on PATH.${RESET}" >&2
    exit 1
fi
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
    PY_FOUND="$(python3 -c 'import sys; print("%d.%d.%d" % tuple(sys.version_info[:3]))' 2>/dev/null || echo unknown)"
    echo -e "${RED}❌ Error: python3 >= 3.9 is required (found ${PY_FOUND}).${RESET}" >&2
    exit 1
fi

if [ "$UPDATE_MODE" = true ]; then
    if [ ! -d "$TARGET_DIR" ]; then
        echo -e "${RED}Error: Target directory '$TARGET_DIR' does not exist for --update.${RESET}" >&2
        exit 1
    fi
else
    [ -d "$TARGET_DIR" ] || TARGET_CREATED=true
    mkdir -p "$TARGET_DIR"
fi

TARGET_DIR_FULL="$(cd "$TARGET_DIR" && pwd)"

# Starter repository self-overwrite protection guard
if [ "$UPDATE_MODE" = true ]; then
    if [ -f "$TARGET_DIR_FULL/scripts/bootstrap.sh" ] && [ -f "$TARGET_DIR_FULL/bootstrap.sh" ] && [ -d "$TARGET_DIR_FULL/docs" ]; then
        echo -e "${RED}❌ Safety Guard: Target directory '$TARGET_DIR_FULL' is the starter repository itself.${RESET}"
        echo "   Running --update against the starter repo itself is blocked to protect source files."
        exit 1
    fi
else
    if ([ -f "$TARGET_DIR_FULL/scripts/bootstrap.sh" ] || [ -f "$TARGET_DIR_FULL/bootstrap.sh" ]) && [ -d "$TARGET_DIR_FULL/docs" ] && [ "$FORCE" = false ]; then
        echo -e "${RED}❌ Safety Guard: Target directory '$TARGET_DIR_FULL' is the starter repository itself.${RESET}"
        echo "   Bootstrapping into the starter repo will overwrite repository source files."
        echo "   Remediation: Specify a separate target directory (e.g. $(basename "$0") ./my-app) or use --force if intentional."
        exit 1
    fi
fi

write_corpus_module() {
    if [ -z "${BOOTSTRAP_TMP_DIR}" ] || [ ! -d "${BOOTSTRAP_TMP_DIR}" ]; then
        BOOTSTRAP_TMP_DIR="$(mktemp -d)"
    fi
    if [ -f "${BOOTSTRAP_TMP_DIR}/sdlc_corpus.py" ]; then
        return 0
    fi
    cat << 'PY_CORPUS_MOD' > "${BOOTSTRAP_TMP_DIR}/sdlc_corpus.py"
from __future__ import annotations

import base64
import hashlib
import json
import re
import zlib

# @@RELEASE_CORPUS_B64@@
_release_corpus = None
LAYOUT_TOKEN_VALUES = {
    "legacy": {
        "@SDLC_SCRIPTS_REL@": "scripts", "@GUARD_CFG_REL@": "sdlc-guard.json", "@SURFACE_CFG_REL@": "sdlc-surface.json",
        "@BOUNDARIES_CFG_REL@": "boundaries.json", "@BANDS_CFG_REL@": "bands.yaml",
        "@LIVE_SUITES_CFG_REL@": "live-suites.json", "@REVIEW_REL@": "REVIEW.md",
    },
    "tidy": {
        "@SDLC_SCRIPTS_REL@": ".sdlc/scripts", "@GUARD_CFG_REL@": ".sdlc/guard.json", "@SURFACE_CFG_REL@": ".sdlc/surface.json",
        "@BOUNDARIES_CFG_REL@": ".sdlc/boundaries.json", "@BANDS_CFG_REL@": ".sdlc/bands.yaml",
        "@LIVE_SUITES_CFG_REL@": ".sdlc/live-suites.json", "@REVIEW_REL@": "docs/REVIEW.md",
    },
}
CORPUS_KEYS = {
    "REVIEW.md": "@REVIEW@", "docs/REVIEW.md": "@REVIEW@",
    "sdlc-guard.json": "@GUARD@", ".sdlc/guard.json": "@GUARD@",
    "sdlc-surface.json": "@SURFACE@", ".sdlc/surface.json": "@SURFACE@",
    "boundaries.json": "@BOUNDARIES@", ".sdlc/boundaries.json": "@BOUNDARIES@",
    "bands.yaml": "@BANDS@", ".sdlc/bands.yaml": "@BANDS@",
    "live-suites.json": "@LIVE@", ".sdlc/live-suites.json": "@LIVE@",
}
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize_eval_manifest(data: bytes) -> str | None:
    try:
        obj = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(obj, dict):
        return None
    ds = obj.get("datasets")
    if isinstance(ds, list):
        for item in ds:
            if isinstance(item, dict) and "sha256" in item:
                item["sha256"] = "@SHA256@"
    return json.dumps(obj, sort_keys=True)


def _corpus() -> dict:
    global _release_corpus
    if _release_corpus is None:
        try:
            _release_corpus = json.loads(zlib.decompress(base64.b64decode("".join(RELEASE_CORPUS_B64))))
        except (ValueError, zlib.error):
            _release_corpus = {"hashes": {}, "templates": {}}
    return _release_corpus


def _corpus_key(rel: str) -> str:
    if rel in CORPUS_KEYS:
        return CORPUS_KEYS[rel]
    for prefix in (".sdlc/scripts/", "scripts/"):
        if rel.startswith(prefix):
            return "scripts/" + rel[len(prefix):]
    for prefix in (".gemini/skills/", ".agents/skills/"):
        if rel.startswith(prefix):
            return "skills/" + rel[len(prefix):]
    return rel


def known_upstream(rel: str, data: bytes, *, project_name: str, stack: str) -> bool:
    """True when `data` equals what some past bootstrap.sh release generated for `rel`."""
    corpus = _corpus()
    key = _corpus_key(rel)
    known_hashes = set(corpus["hashes"].get(key, ()))
    if sha256_bytes(data) in known_hashes:
        return True
    if key == "evals/manifest.json":
        norm = normalize_eval_manifest(data)
        if norm is not None and sha256_bytes(norm.encode("utf-8")) in known_hashes:
            return True
    templates = corpus["templates"].get(key, ())
    if not templates:
        return False
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    wanted = _DATE.sub("@DATE@", text.rstrip("\n"))

    def _render(template: str, values: dict) -> str:
        rendered = template
        for token, value in values.items():
            rendered = rendered.replace(token, value)
        rendered = rendered.replace("@PROJECT_NAME@", project_name).replace("@STACK@", stack)
        return _DATE.sub("@DATE@", rendered.replace("@DATE_TODAY@", "@DATE@").rstrip("\n"))

    for values in LAYOUT_TOKEN_VALUES.values():
        appends = {_render(a, values) for a in corpus["templates"].get("README.md#append", ())} if key == "README.md" else None
        for template in templates:
            rendered = _render(template, values)
            if rendered == wanted:
                return True
            if appends and wanted.startswith(rendered):
                rest = [line for line in wanted[len(rendered):].split("\n") if line.strip()]
                if rest and all(line in appends for line in rest):
                    return True
    return False
PY_CORPUS_MOD
}

if [ "$UPDATE_MODE" = true ]; then
    write_corpus_module
    while IFS='=' read -r k v; do
        case "$k" in
            LAYOUT) LAYOUT="$v" ;;
            TOOLS_CSV) [ "$TOOLS_EXPLICIT" = false ] && TOOLS_ARG="$v" ;;
            PROJECT_NAME) [ "$NAME_EXPLICIT" = false ] && [ -n "$v" ] && PROJECT_NAME="$v" ;;
            STACK) [ "$STACK_EXPLICIT" = false ] && [ -n "$v" ] && STACK="$v" ;;
            WITH_LIVE_GATE) [ "$LIVE_EXPLICIT" = false ] && [ "$v" = "true" ] && WITH_LIVE_GATE=true ;;
            WITH_EVAL_INTEGRITY) [ "$EVAL_EXPLICIT" = false ] && [ "$v" = "true" ] && WITH_EVAL_INTEGRITY=true ;;
            WITH_CI) [ "$CI_EXPLICIT" = false ] && WITH_CI="$v" ;;
        esac
    done < <(python3 - "$TARGET_DIR_FULL" "$BOOTSTRAP_TMP_DIR" << 'PY_INSPECT'
import json
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1])
sys.path.insert(0, sys.argv[2])
import sdlc_corpus

manifest_path = root / ".sdlc" / "manifest.json"
manifest = {}
if manifest_path.is_file():
    try:
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            manifest = loaded
    except (OSError, json.JSONDecodeError):
        manifest = {}

layout = str(manifest.get("layout") or "").strip().lower()
if layout not in ("tidy", "legacy"):
    if (root / ".sdlc" / "guard.json").is_file() or (root / ".sdlc" / "scripts" / "agent_guard.py").is_file():
        layout = "tidy"
    elif (root / "sdlc-guard.json").is_file() or (root / "scripts" / "agent_guard.py").is_file() or (root / "REVIEW.md").is_file():
        layout = "legacy"
    else:
        layout = "tidy"

project_name = str(manifest.get("project_name") or "").strip()
if not project_name and (root / "README.md").is_file():
    for line in (root / "README.md").read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("# "):
            project_name = line[2:].strip()
            break
if not project_name and (root / "GEMINI.md").is_file():
    m = re.search(r"Project:\s*\*\*([^\n*]+)\*\*", (root / "GEMINI.md").read_text(encoding="utf-8", errors="ignore"))
    if m:
        project_name = m.group(1).strip()

stack = str(manifest.get("stack") or "").strip()
if not stack and (root / "README.md").is_file():
    m = re.search(r"Stack:\s*\*\*([A-Za-z0-9_.-]+)\*\*", (root / "README.md").read_text(encoding="utf-8", errors="ignore"))
    if m:
        stack = m.group(1)
if not stack and (root / "GEMINI.md").is_file():
    m = re.search(r"Stack:\s*\*\*([A-Za-z0-9_.-]+)\*\*", (root / "GEMINI.md").read_text(encoding="utf-8", errors="ignore"))
    if m:
        stack = m.group(1)

eff_name = project_name or root.name
eff_stack = stack
if not eff_stack:
    if (root / "package.json").is_file() or (root / "tsconfig.json").is_file():
        eff_stack = "typescript"
    elif (root / "requirements.txt").is_file() or (root / "pyproject.toml").is_file() or (root / "Pipfile").is_file():
        eff_stack = "python"
    elif (root / "go.mod").is_file():
        eff_stack = "go"
    elif (root / "Cargo.toml").is_file():
        eff_stack = "rust"
    else:
        eff_stack = "generic"

raw_tools = manifest.get("tools")
if isinstance(raw_tools, list) and raw_tools:
    tools_csv = ",".join(str(x) for x in raw_tools)
else:
    def _is_customized(rel: str) -> bool:
        p = root / rel
        if not p.is_file():
            return False
        return not sdlc_corpus.known_upstream(rel, p.read_bytes(), project_name=eff_name, stack=eff_stack)

    detected = ["antigravity", "claude"]
    if (root / ".codex" / "agents").is_dir() or _is_customized("CODEX.md"):
        detected.append("codex")
    if _is_customized("DSH.md"):
        detected.append("dsh")
    if _is_customized(".cursorrules") or _is_customized(".cursor/rules/sdlc.mdc"):
        detected.append("cursor")
    if (root / ".github" / "agents").is_dir() or _is_customized(".github/copilot-instructions.md"):
        detected.append("copilot")
    tools_csv = ",".join(detected)

with_live = bool(
    manifest.get("with_live_gate")
    or (root / ".sdlc" / "live-suites.json").is_file()
    or (root / "live-suites.json").is_file()
    or (root / ".sdlc" / "scripts" / "verify_live_receipt.py").is_file()
    or (root / "scripts" / "verify_live_receipt.py").is_file()
)
with_eval = bool(
    manifest.get("with_eval_integrity")
    or (root / "evals" / "manifest.json").is_file()
    or (root / ".sdlc" / "scripts" / "audit_eval_integrity.py").is_file()
    or (root / "scripts" / "audit_eval_integrity.py").is_file()
)

print(f"LAYOUT={layout}")
print(f"TOOLS_CSV={tools_csv}")
print(f"PROJECT_NAME={project_name}")
print(f"STACK={stack}")
print(f"WITH_LIVE_GATE={'true' if with_live else 'false'}")
print(f"WITH_EVAL_INTEGRITY={'true' if with_eval else 'false'}")
with_ci = manifest.get("with_ci")
print(f"WITH_CI={'false' if with_ci is False else 'true'}")
PY_INSPECT
    )
    parse_tools "$TOOLS_ARG"
fi

LAYOUT_FROM="$LAYOUT"
if [ "$UPDATE_MODE" = true ] && [ "$LAYOUT" = "legacy" ] && [ "$MIGRATE_LAYOUT" = true ]; then
    LAYOUT="tidy"
fi
set_layout_paths

if [ -z "$PROJECT_NAME" ]; then
    PROJECT_NAME="$(basename "$TARGET_DIR_FULL")"
fi

if [ "$STACK_EXPLICIT" = false ] && [ -n "$STACK" ]; then
    STACK="$(printf '%s' "$STACK" | tr '[:upper:]' '[:lower:]')"
    case "$STACK" in
        python|typescript|go|rust|generic) ;;
        *) STACK="" ;;
    esac
fi

if [ "$STACK_EXPLICIT" = true ]; then
    STACK_SOURCE="flag"
elif [ -n "$STACK" ]; then
    STACK_SOURCE="detected"
fi
if [ -z "$STACK" ]; then
    STACK_SOURCE="detected"
    if [ -f "$TARGET_DIR_FULL/package.json" ] || [ -f "$TARGET_DIR_FULL/tsconfig.json" ]; then
        STACK="typescript"
    elif [ -f "$TARGET_DIR_FULL/requirements.txt" ] || [ -f "$TARGET_DIR_FULL/pyproject.toml" ] || [ -f "$TARGET_DIR_FULL/Pipfile" ]; then
        STACK="python"
    elif [ -f "$TARGET_DIR_FULL/go.mod" ]; then
        STACK="go"
    elif [ -f "$TARGET_DIR_FULL/Cargo.toml" ]; then
        STACK="rust"
    else
        STACK="generic"
        STACK_SOURCE="default"
    fi
fi

DATE_TODAY="$(date +"%Y-%m-%d")"

sync_tools_csv() {
    local out=()
    [ "$HAS_CODEX" = true ] && out+=("codex")
    [ "$HAS_COPILOT" = true ] && out+=("copilot")
    (IFS=','; echo "${out[*]:-}")
}

apply_layout_tokens() {
    local dest="$1"
    python3 - "$dest" "$SDLC_SCRIPTS_REL" "$GUARD_CFG_REL" "$SURFACE_CFG_REL" "$BOUNDARIES_CFG_REL" "$BANDS_CFG_REL" "$LIVE_SUITES_CFG_REL" "$REVIEW_REL" "$PROJECT_NAME" "$STACK" "$DATE_TODAY" << 'PY_TOKENS'
import pathlib
import sys

dest = pathlib.Path(sys.argv[1])
replacements = {
    "@SDLC_SCRIPTS_REL@": sys.argv[2],
    "@GUARD_CFG_REL@": sys.argv[3],
    "@SURFACE_CFG_REL@": sys.argv[4],
    "@BOUNDARIES_CFG_REL@": sys.argv[5],
    "@BANDS_CFG_REL@": sys.argv[6],
    "@LIVE_SUITES_CFG_REL@": sys.argv[7],
    "@REVIEW_REL@": sys.argv[8],
    "@PROJECT_NAME@": sys.argv[9],
    "@STACK@": sys.argv[10],
    "@DATE_TODAY@": sys.argv[11],
}
surface_cfg = sys.argv[4]
live_suites_cfg = sys.argv[7]
targets = [
    "docs/intent/README.md",
    "docs/specs/README.md",
    "docs/plans/README.md",
    "docs/plans/00-ROADMAP.md",
    "docs/references/lessons.md",
    "docs/FEATURE-MAP.md",
    ".claude/settings.json",
    "AGENTS.md",
    "CLAUDE.md",
    "DSH.md",
    surface_cfg,
    live_suites_cfg,
    "Makefile",
    ".github/workflows/sdlc-ci.yml",
    "README.md",
    "evals/README.md",
]
agents_root = dest / ".agents"
if agents_root.is_dir():
    targets += sorted(
        p.relative_to(dest).as_posix()
        for p in agents_root.rglob("*")
        if p.is_file() and not p.is_symlink()
    )
for rel in targets:
    p = dest / rel
    if not p.is_file():
        continue
    text = p.read_text(encoding="utf-8")
    updated = text
    for token, val in replacements.items():
        if token in updated:
            updated = updated.replace(token, val)
    if updated != text:
        p.write_text(updated, encoding="utf-8")
PY_TOKENS
}

emit_sdlc_tree() {
    local dest="$1"
    local EMIT_FORCE="$2"
    local EMIT_QUIET="${3:-false}"
    mkdir -p "$dest"
    (
        cd "$dest"

# ------------------------------------------------------------------------------
# 1. Directory Structure Creation (Tiers 1-2 Default)
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}📁 (1/7) Creating AI-Native SDLC directory hierarchy...${RESET}"; fi
mkdir -p \
    docs/intent \
    docs/specs \
    docs/plans \
    docs/reviews \
    docs/templates \
    docs/references \
    evals \
    .sdlc \
    "${SDLC_SCRIPTS_REL}" \
    .githooks \
    .claude \
    .agents/skills/adversarial-review \
    .agents/skills/bug-fix \
    .agents/skills/drift-report \
    .agents/skills/intent-capture \
    .agents/skills/plan-author \
    .agents/skills/pr-review \
    .agents/skills/secure-api-design \
    .agents/skills/spec-architect \
    .agents/skills/tdd \
    .agents/skills/verifier-loop \
    .agents/agents \
    .github/workflows

# ------------------------------------------------------------------------------
# 2. Write YAML-Front-Matter Templates & References (Tiers 1-2)
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}📝 (2/7) Writing lifecycle Markdown templates and references...${RESET}"; fi
: SDLC_EMBED intent-template
: SDLC_EMBED spec-template
: SDLC_EMBED plan-template
: SDLC_EMBED review-template
: SDLC_EMBED incident-intent-template
: SDLC_EMBED plans-readme
: SDLC_EMBED lessons
: SDLC_EMBED operational-recipes

: SDLC_EMBED companion-plugins

: SDLC_EMBED intent-readme

: SDLC_EMBED specs-readme

: SDLC_EMBED roadmap

: SDLC_EMBED feature-map

# ------------------------------------------------------------------------------
# 3. Write Multi-Agent Skills, Subagents & Hook Configurations
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}🧠 (3/7) Installing skills, subagents, and dual-harness safety hooks...${RESET}"; fi
: SDLC_EMBED skill-adversarial-review
: SDLC_EMBED skill-bug-fix
: SDLC_EMBED skill-drift-report
: SDLC_EMBED skill-intent-capture
: SDLC_EMBED skill-plan-author
: SDLC_EMBED skill-pr-review
: SDLC_EMBED skill-secure-api-design
: SDLC_EMBED skill-secure-api-design-checklist
: SDLC_EMBED skill-spec-architect
: SDLC_EMBED skill-tdd
: SDLC_EMBED skill-tdd-mocking
: SDLC_EMBED skill-tdd-tests
: SDLC_EMBED skill-verifier-loop
: SDLC_EMBED agent-architect
: SDLC_EMBED agent-engineer
: SDLC_EMBED agent-product-owner
: SDLC_EMBED agent-verifier
: SDLC_EMBED claude-settings
: SDLC_EMBED agents-hooks
: SDLC_EMBED agents-md
: SDLC_EMBED claude-md
if [ "$HAS_DSH" = true ]; then
: SDLC_EMBED dsh-md
fi

: SDLC_EMBED review-md

# ------------------------------------------------------------------------------
# 5. Install Tier 1 & Tier 2 Enforcement Scripts, Configs & Git Hooks
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}🛡️  (5/7) Installing Tier 1 & Tier 2 enforcement gates and hooks...${RESET}"; fi
: SDLC_EMBED agent-guard
: SDLC_EMBED check-docs-chain
: SDLC_EMBED generate-docs-index
: SDLC_EMBED check-agents-md
: SDLC_EMBED agent-surfaces
: SDLC_EMBED check-feature-map
: SDLC_EMBED mypy-ratchet
: SDLC_EMBED check-affected-tests
: SDLC_EMBED check-boundaries
: SDLC_EMBED check-todos
: SDLC_EMBED sdlc-doctor
: SDLC_EMBED new-intent
: SDLC_EMBED check-artifacts
: SDLC_EMBED dependabot

LIVE_GATE_JSON="false"
if [ "$WITH_LIVE_GATE" = true ]; then
    LIVE_GATE_JSON="true"
fi

cat << EOF > "${GUARD_CFG_REL}"
{
  "code_prefixes": [
    "src/",
    "app/",
    "backend/",
    "frontend/",
    "packages/",
    "lib/",
    "cmd/",
    "pkg/",
    "services/",
    ".sdlc/scripts/",
    "scripts/",
    "README.md",
    "AGENTS.md"
  ],
  "require_plan_before_code": true,
  "require_design_confirm": true,
  "block_self_promotion": true,
  "require_approval_stamp": true,
  "approval_stamp_since": "",
  "enable_stop_gate": true,
  "enforce_plan_file_boundary": false,
  "require_spec_mermaid": true,
  "spec_mermaid_since": "",
  "require_spec_alternatives": true,
  "spec_alternatives_since": "",
  "legacy_max_number": -1,
  "protected_paths": [],
  "screenshot_dir": ".playwright-mcp/",
  "forbid_em_dash": false,
  "forbid_coauthored_by": false,
  "enable_feature_map_gate": true,
  "enable_affected_tests_gate": false,
  "enable_live_receipt_gate": $LIVE_GATE_JSON,
  "live_receipt_path": ".playwright-mcp/live-verification-receipt.json",
  "live_receipt_max_age_hours": 24
}
EOF

: SDLC_EMBED surface-json

: SDLC_EMBED boundaries-json

case "$STACK" in
    python)
        : SDLC_EMBED verify-python
        ;;
    typescript)
        : SDLC_EMBED verify-typescript
        ;;
    go)
        : SDLC_EMBED verify-go
        ;;
    rust)
        : SDLC_EMBED verify-rust
        ;;
    generic|*)
        : SDLC_EMBED verify-generic
        ;;
esac

: SDLC_EMBED update-sdlc

: SDLC_EMBED install-hooks

: SDLC_EMBED pre-commit

: SDLC_EMBED pre-push

# ------------------------------------------------------------------------------
# 6. Continuous AI Evaluation Suite & Optional Tier 3 Addons
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}🧪 (6/7) Setting up Continuous AI Evals and optional Tier 3 addons...${RESET}"; fi

: SDLC_EMBED evals-readme

: SDLC_EMBED eval-config

: SDLC_EMBED run-evals

if [ "$WITH_LIVE_GATE" = true ]; then
    if [ "${EMIT_QUIET}" != true ]; then echo -e "${CYAN}  + Installing Tier 3 opt-in cryptographic live verification receipt gate...${RESET}"; fi
    : SDLC_EMBED verify-live-receipt
    : SDLC_EMBED audit-live-coverage
    : SDLC_EMBED live-suites-template
    : SDLC_EMBED live-suites-json
fi

if [ "$WITH_EVAL_INTEGRITY" = true ]; then
    if [ "${EMIT_QUIET}" != true ]; then echo -e "${CYAN}  + Installing Tier 3 opt-in eval integrity & grader meta-validation gates...${RESET}"; fi
    : SDLC_EMBED audit-eval-integrity
    : SDLC_EMBED validate-eval-graders
    : SDLC_EMBED eval-manifest
    python3 "${SDLC_SCRIPTS_REL}/audit_eval_integrity.py" --update-manifest >/dev/null
fi

chmod +x "${SDLC_SCRIPTS_REL}"/*.sh "${SDLC_SCRIPTS_REL}"/*.py evals/*.py .githooks/* 2>/dev/null || true

# ------------------------------------------------------------------------------
# 7. Makefile, CI/CD Workflows, .gitignore, Control Bands, Index & Git Init
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}📦 (7/7) Generating Makefile, CI workflows, .gitignore, and docs/INDEX.md...${RESET}"; fi

case "$STACK" in
    python)
        : SDLC_EMBED makefile-python
        ;;
    typescript)
        : SDLC_EMBED makefile-typescript
        ;;
    go)
        : SDLC_EMBED makefile-go
        ;;
    rust)
        : SDLC_EMBED makefile-rust
        ;;
    generic|*)
        : SDLC_EMBED makefile-generic
        ;;
esac

if [ "$WITH_CI" = true ]; then
    case "$STACK" in
        python)
            : SDLC_EMBED sdlc-ci-python
            ;;
        typescript)
            : SDLC_EMBED sdlc-ci-typescript
            ;;
        go)
            : SDLC_EMBED sdlc-ci-go
            ;;
        rust)
            : SDLC_EMBED sdlc-ci-rust
            ;;
        generic|*)
            : SDLC_EMBED sdlc-ci-generic
            ;;
    esac
fi

if [ ! -f ".gitignore" ] || [ "$EMIT_FORCE" = true ]; then
: SDLC_EMBED gitignore
fi

if [ ! -f ".editorconfig" ] || [ "$EMIT_FORCE" = true ]; then
: SDLC_EMBED editorconfig
fi

if [ ! -f "${BANDS_CFG_REL}" ] || [ "$EMIT_FORCE" = true ]; then
: SDLC_EMBED bands-yaml
fi

: SDLC_EMBED check-control-bands
chmod +x "${SDLC_SCRIPTS_REL}/check-control-bands.py"


if [ ! -f "README.md" ] || [ "$EMIT_FORCE" = true ]; then
: SDLC_EMBED readme
if [ "$HAS_DSH" = true ]; then
    echo "- **DeepSeek Harness**: \`DSH.md\` points to \`AGENTS.md\`; skills load from \`.agents/skills/\`." >> README.md
fi
if [ "$HAS_CODEX" = true ]; then
    echo "- **OpenAI Codex**: \`AGENTS.md\` and \`.agents/skills/\`; subagents generated in \`.codex/agents/\`." >> README.md
fi
if [ "$HAS_CURSOR" = true ]; then
    echo "- **Cursor**: \`AGENTS.md\`, \`.agents/skills/\`, and \`.claude/agents\` load natively." >> README.md
fi
if [ "$HAS_COPILOT" = true ]; then
    echo "- **GitHub Copilot**: \`AGENTS.md\` and \`.agents/skills/\`; custom agents generated in \`.github/agents/\`." >> README.md
fi
companion_markdown > .sdlc/companion-block.md
python3 - README.md .sdlc/companion-block.md << 'PY_COMPANION'
import pathlib
import sys

readme = pathlib.Path(sys.argv[1])
block = pathlib.Path(sys.argv[2]).read_text(encoding="utf-8").rstrip("\n")
readme.write_text(readme.read_text(encoding="utf-8").replace("@COMPANION_PLUGINS@", block), encoding="utf-8")
PY_COMPANION
rm -f .sdlc/companion-block.md
fi

        apply_layout_tokens "$dest"
        python3 "${SDLC_SCRIPTS_REL}/agent_surfaces.py" sync --root "$dest" --tools "$(sync_tools_csv)" >/dev/null
        if [ "$WITH_EVAL_INTEGRITY" = true ] && [ -f "evals/manifest.json" ]; then
            python3 "${SDLC_SCRIPTS_REL}/audit_eval_integrity.py" --repo "$dest" --update-manifest >/dev/null
        fi
    )
}

write_manifest_file() {
    local target="$1"
    python3 - "$target" "$LAYOUT" "$SDLC_VERSION" "$PROJECT_NAME" "$STACK" "$WITH_LIVE_GATE" "$WITH_EVAL_INTEGRITY" "$TOOLS_CSV" << 'PY_MANIFEST'
import datetime as dt
import hashlib
import json
import os
import pathlib
import sys

root = pathlib.Path(sys.argv[1]).resolve()
layout = sys.argv[2]
version = sys.argv[3]
project_name = sys.argv[4]
stack = sys.argv[5]
with_live = sys.argv[6] == "true"
with_eval = sys.argv[7] == "true"
tools = [t for t in sys.argv[8].split(",") if t]
with_ci = os.environ.get("SDLC_WITH_CI", "true") == "true"

scripts_prefix = ".sdlc/scripts/" if layout == "tidy" else "scripts/"
user_owned_set = {
    "README.md",
    "Makefile",
    "AGENTS.md",
    "CLAUDE.md",
    "DSH.md",
    ".github/dependabot.yml",
    ".gitignore",
    ".editorconfig",
    ".claude/settings.json",
    ".agents/hooks.json",
    "docs/REVIEW.md",
    "REVIEW.md",
    "docs/plans/00-ROADMAP.md",
    "docs/FEATURE-MAP.md",
    "docs/references/lessons.md",
    "docs/references/operational-recipes.md",
    ".sdlc/guard.json",
    "sdlc-guard.json",
    ".sdlc/surface.json",
    "sdlc-surface.json",
    ".sdlc/boundaries.json",
    "boundaries.json",
    ".sdlc/bands.yaml",
    "bands.yaml",
    ".sdlc/live-suites.json",
    "live-suites.json",
}

def is_tracked_sdlc_path(rel: str) -> bool:
    if rel in user_owned_set:
        return True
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
    if rel in (
        "docs/intent/README.md",
        "docs/specs/README.md",
        "docs/plans/README.md",
        "docs/references/companion-plugins.md",
        "evals/README.md",
        "evals/run_evals.py",
        "evals/eval-config.json",
        "evals/manifest.json",
    ):
        return True
    return False

files_map = {}
for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
    dirnames[:] = sorted(d for d in dirnames if d not in {".git", ".backup", "__pycache__", ".venv", ".uv_cache"})
    dp = pathlib.Path(dirpath)
    # Record managed directory symlinks (.claude/skills, .claude/agents) without descending
    for d in list(dirnames):
        cand = dp / d
        if cand.is_symlink():
            rel = cand.relative_to(root).as_posix()
            if rel in (".claude/skills", ".claude/agents"):
                files_map[rel] = {"ownership": "managed", "symlink_target": os.readlink(cand)}
            dirnames.remove(d)
    for fname in sorted(filenames):
        fpath = dp / fname
        rel = fpath.relative_to(root).as_posix()
        if rel in {".sdlc/manifest.json", "docs/INDEX.md"}:
            continue
        if not is_tracked_sdlc_path(rel):
            continue
        ownership = "user-owned" if rel in user_owned_set else "managed"
        if fpath.is_symlink():
            files_map[rel] = {"ownership": ownership, "symlink_target": os.readlink(fpath)}
        else:
            digest = hashlib.sha256(fpath.read_bytes()).hexdigest()
            files_map[rel] = {"sha256": digest, "ownership": ownership}

manifest_dir = root / ".sdlc"
manifest_dir.mkdir(parents=True, exist_ok=True)
manifest = {
    "schema_version": 1,
    "layout": layout,
    "bootstrap_version": version,
    "project_name": project_name,
    "stack": stack,
    "with_live_gate": with_live,
    "with_eval_integrity": with_eval,
    "with_ci": with_ci,
    "tools": tools,
    "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "files": dict(sorted(files_map.items())),
}
(manifest_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
PY_MANIFEST
}

run_safe_update() {
    local staging="$1"
    local target="$2"
    write_corpus_module
    SDLC_CORPUS_DIR="${BOOTSTRAP_TMP_DIR}" SDLC_LAYOUT_FROM="${LAYOUT_FROM:-$LAYOUT}" python3 - "$staging" "$target" "$LAYOUT" "$SDLC_VERSION" "$PROJECT_NAME" "$STACK" "$WITH_LIVE_GATE" "$WITH_EVAL_INTEGRITY" "$TOOLS_CSV" "$DRY_RUN" "$INTERACTIVE" "$FORCE" << 'PY_UPDATE'
from __future__ import annotations

import ast
import datetime as dt
import difflib
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

staging = pathlib.Path(sys.argv[1]).resolve()
target = pathlib.Path(sys.argv[2]).resolve()
layout = sys.argv[3]
version = sys.argv[4]
project_name = sys.argv[5]
stack = sys.argv[6]
with_live = sys.argv[7] == "true"
with_eval = sys.argv[8] == "true"
tools = [t for t in sys.argv[9].split(",") if t]
dry_run = sys.argv[10] == "true"
interactive = sys.argv[11] == "true"
force = sys.argv[12] == "true"
with_ci = os.environ.get("SDLC_WITH_CI", "true") == "true"
summary_only = os.environ.get("SDLC_MIGRATION_SUMMARY_ONLY") == "1"
if summary_only:
    dry_run = True

user_owned_set = {
    "README.md",
    "Makefile",
    "AGENTS.md",
    "CLAUDE.md",
    "DSH.md",
    ".github/dependabot.yml",
    ".gitignore",
    ".editorconfig",
    ".claude/settings.json",
    ".agents/hooks.json",
    "docs/REVIEW.md",
    "REVIEW.md",
    "docs/plans/00-ROADMAP.md",
    "docs/FEATURE-MAP.md",
    "docs/references/lessons.md",
    "docs/references/operational-recipes.md",
    ".sdlc/guard.json",
    "sdlc-guard.json",
    ".sdlc/surface.json",
    "sdlc-surface.json",
    ".sdlc/boundaries.json",
    "boundaries.json",
    ".sdlc/bands.yaml",
    "bands.yaml",
    ".sdlc/live-suites.json",
    "live-suites.json",
}

json_config_set = {
    ".sdlc/guard.json",
    "sdlc-guard.json",
    ".sdlc/surface.json",
    "sdlc-surface.json",
    ".sdlc/boundaries.json",
    "boundaries.json",
    ".sdlc/live-suites.json",
    "live-suites.json",
}

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def missing_json_keys(upstream: object, current: object, prefix: str = "") -> list[str]:
    if not isinstance(upstream, dict) or not isinstance(current, dict):
        return []
    missing = []
    for k in sorted(upstream.keys()):
        dotted = f"{prefix}.{k}" if prefix else str(k)
        if k not in current:
            missing.append(dotted)
        elif isinstance(upstream[k], dict) and isinstance(current[k], dict):
            missing.extend(missing_json_keys(upstream[k], current[k], dotted))
    return missing


sys.path.insert(0, os.environ["SDLC_CORPUS_DIR"])
import sdlc_corpus

normalize_eval_manifest = sdlc_corpus.normalize_eval_manifest


def known_upstream(rel: str, data: bytes) -> bool:
    return sdlc_corpus.known_upstream(rel, data, project_name=project_name, stack=stack)

prev_manifest_path = target / ".sdlc" / "manifest.json"
has_prev_manifest = prev_manifest_path.is_file()
prev_files: dict[str, dict] = {}
existing_manifest_obj: dict | None = None
if has_prev_manifest:
    try:
        loaded = json.loads(prev_manifest_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and isinstance(loaded.get("files"), dict):
            existing_manifest_obj = loaded
            prev_files = dict(loaded["files"])
    except (OSError, json.JSONDecodeError):
        prev_files = {}
        existing_manifest_obj = None
        has_prev_manifest = False


# ------------------------------------------------------------------------------
# Constants & Rules
# ------------------------------------------------------------------------------
CATALOG_SKILLS = {
    "intent-capture", "spec-architect", "plan-author", "adversarial-review",
    "secure-api-design", "tdd", "verifier-loop", "pr-review", "drift-report",
    "bug-fix",
}
LEGACY_RULE_FILES = [
    "GEMINI.md", "CODEX.md", ".cursorrules", ".cursor/rules/sdlc.mdc",
    ".github/copilot-instructions.md", ".gemini/hooks.json", "hooks.json",
]
LEGACY_WORKFLOWS = (
    ".github/workflows/artifact-integrity.yml",
    ".github/workflows/ai-evals.yml",
    ".github/workflows/ai-pr-review.yml",
)
MANAGED_COMMANDS = {
    "grill-me.md", "new-intent.md", "spec-architect.md", "verify.md", "review-pr.md", "drift-report.md",
}
MANAGED_LEGACY_AGENTS = {
    ".gemini/agents/product-owner.md", ".gemini/agents/architect.md", ".gemini/agents/engineer.md",
    ".gemini/agents/auditor.md", ".claude/agents/verifier.md",
}
# User-owned entry/hook files upgraded when untouched since the last bootstrap (sha == manifest or corpus).
PRISTINE_UPGRADE = {
    "AGENTS.md", "CLAUDE.md", "DSH.md", "README.md", "Makefile", ".gitignore",
    ".editorconfig", ".claude/settings.json", ".agents/hooks.json",
}
# Bootstrap-authored sentences inside living user-owned docs (applied BEFORE generic path rewrites).
TEXT_REWRITES = {
    "docs/references/lessons.md": [
        (
            "Root agent directives (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`, `CODEX.md`) stay concise and navigable.",
            "Root agent directives (`AGENTS.md` plus the thin `CLAUDE.md` and `DSH.md` adapters) stay concise and navigable.",
        ),
        (
            "| Skill under `.gemini/skills/` + `.agents/skills/` paired with a regression test |",
            "| Skill under `.agents/skills/` paired with a regression test |",
        ),
    ],
    "docs/FEATURE-MAP.md": [
        ("(`.claude/settings.json` & `.gemini/hooks.json`).", "(`.claude/settings.json` & `.agents/hooks.json`)."),
    ],
}
SDLC_SCRIPT_NAMES = [
    "agent_guard.py", "agent_surfaces.py", "audit_eval_integrity.py", "audit_live_coverage_template.py",
    "check-artifacts.sh", "check-control-bands.py", "check_affected_tests.py", "check_agents_md.py",
    "check_boundaries.py", "check_docs_chain.py", "check_feature_map.py", "check_todos.py",
    "generate_docs_index.py", "install-hooks.sh", "mypy_ratchet.py", "new-intent.sh",
    "sdlc_doctor.py", "update-sdlc.sh", "validate_eval_graders.py", "verify.sh",
    "verify_live_receipt.py",
]
LAYOUT_CONFIG_MOVES = [
    ("sdlc-guard.json", ".sdlc/guard.json"), ("sdlc-surface.json", ".sdlc/surface.json"),
    ("boundaries.json", ".sdlc/boundaries.json"), ("bands.yaml", ".sdlc/bands.yaml"),
    ("live-suites.json", ".sdlc/live-suites.json"), ("REVIEW.md", "docs/REVIEW.md"),
]
_script_alt = "|".join(re.escape(n) for n in SDLC_SCRIPT_NAMES)
SCRIPT_LAYOUT_RULE = (
    re.compile(r"(?<!\.sdlc/)(?<!sdlc/)(?<![\w.-])scripts/(?=(?:" + _script_alt + r")\b)"),
    ".sdlc/scripts/",
)
_CFG_PREFIX = r"(?:(?<![\w./-]\./)(?<=\./)|(?<![\w./-]))"
LAYOUT_CONFIG_RULES = [
    (re.compile(_CFG_PREFIX + r"sdlc-guard\.json"), ".sdlc/guard.json"),
    (re.compile(_CFG_PREFIX + r"sdlc-surface\.json"), ".sdlc/surface.json"),
    (re.compile(_CFG_PREFIX + r"boundaries\.json"), ".sdlc/boundaries.json"),
    (re.compile(_CFG_PREFIX + r"bands\.yaml"), ".sdlc/bands.yaml"),
    (re.compile(_CFG_PREFIX + r"live-suites\.json"), ".sdlc/live-suites.json"),
]
REVIEW_LAYOUT_RULE = (re.compile(_CFG_PREFIX + r"REVIEW\.md"), "docs/REVIEW.md")
LAYOUT_PATH_RULES = [SCRIPT_LAYOUT_RULE, *LAYOUT_CONFIG_RULES, REVIEW_LAYOUT_RULE]

scripts_dir_rel = ".sdlc/scripts" if layout == "tidy" else "scripts"
REQUIRED_DIRS = [
    "docs/intent",
    "docs/specs",
    "docs/plans",
    "docs/reviews",
    "docs/templates",
    "docs/references",
    "evals",
    ".sdlc",
    scripts_dir_rel,
    ".githooks",
    ".claude",
    ".agents/skills",
    ".agents/agents",
    ".github/workflows",
]

timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
backup_dir: pathlib.Path | None = None
backed_up_rels: set[str] = set()
moved_src_for_dst: dict[str, str] = {}
virtual_moved: dict[str, str] = {}
virtual_removed: set[str] = set()
mutated = False


def _ensure_backup_dir() -> pathlib.Path:
    global backup_dir
    if backup_dir is None:
        backup_dir = target / ".sdlc" / ".backup" / timestamp
    return backup_dir


def _backup(rel: str) -> None:
    if rel in backed_up_rels:
        return
    orig_src = moved_src_for_dst.get(rel)
    if orig_src and orig_src in backed_up_rels:
        return
    src = target / rel
    if not (src.exists() or src.is_symlink()):
        return
    dst = _ensure_backup_dir() / rel
    if dst.exists() or dst.is_symlink():
        backed_up_rels.add(rel)
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink():
        dst.with_name(dst.name + ".symlink").write_text(os.readlink(src) + "\n", encoding="utf-8")
    elif src.is_dir():
        shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
    elif src.is_file():
        shutil.copy2(src, dst)
    backed_up_rels.add(rel)


def _remove(rel: str) -> None:
    p = target / rel
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.is_dir():
        shutil.rmtree(p)


def _effective_path(rel: str) -> pathlib.Path | None:
    if dry_run:
        if rel in virtual_moved:
            return target / virtual_moved[rel]
        if rel in virtual_removed:
            return None
    p = target / rel
    return p if (p.exists() or p.is_symlink()) else None


def _exists_effective(rel: str) -> bool:
    p = _effective_path(rel)
    return p is not None and p.is_file()


def _read_effective_bytes(rel: str) -> bytes | None:
    p = _effective_path(rel)
    if p is None or not p.is_file():
        return None
    return p.read_bytes()


def _pristine(rel: str) -> bool:
    p = target / rel
    if not p.is_file():
        return False
    data = p.read_bytes()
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


def _is_physical_dir(rel: str) -> bool:
    p = target / rel
    return p.is_dir() and not p.is_symlink()


def _apply_layout_rules(text: str, *, script_only: bool = False, include_review: bool = True) -> str:
    if script_only:
        rules = [SCRIPT_LAYOUT_RULE]
    elif include_review:
        rules = LAYOUT_PATH_RULES
    else:
        rules = [SCRIPT_LAYOUT_RULE, *LAYOUT_CONFIG_RULES]
    out = text
    for pattern, replacement in rules:
        out = pattern.sub(replacement, out)
    return out


def _validate_bash(text: str) -> bool:
    tmp_path = None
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


def _detect_legacy_max_number() -> int | None:
    pat = re.compile(r"^([0-9]{3})-.*\.md$")
    max_num: int | None = None
    for subdir in ("intent", "specs", "plans", "reviews", "reports"):
        d = target / "docs" / subdir
        if not d.is_dir():
            continue
        for f in d.iterdir():
            if not f.is_file():
                continue
            m = pat.match(f.name)
            if not m:
                continue
            txt = f.read_text(encoding="utf-8", errors="ignore")
            if txt.startswith("---\n") and txt.find("\n---\n", 4) != -1:
                continue
            num = int(m.group(1))
            if max_num is None or num > max_num:
                max_num = num
    return max_num


def _find_existing_upstream_snapshot(rel: str, wanted_sha: str) -> str | None:
    broot = target / ".sdlc" / ".backup"
    if not broot.is_dir():
        return None
    for bdir in sorted((p for p in broot.iterdir() if p.is_dir()), reverse=True):
        cand = bdir / "upstream" / rel
        if cand.is_file() and sha256_bytes(cand.read_bytes()) == wanted_sha:
            return cand.relative_to(target).as_posix()
    return None


def _detect_remaining_non_sdlc_scripts() -> tuple[bool, bool]:
    scripts_dir = target / "scripts"
    if not scripts_dir.is_dir():
        return False, False
    sdlc_script_rels = {f"scripts/{n}" for n in SDLC_SCRIPT_NAMES}
    has_any = False
    has_py = False
    for p in scripts_dir.rglob("*"):
        if not p.is_file() or "__pycache__" in p.parts:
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


# ------------------------------------------------------------------------------
# Phase A: Structural Moves & Retired-Surface Removals (zero file body edits)
# ------------------------------------------------------------------------------
phase_a_ops: list[tuple[str, str, str]] = []  # (kind, rel, detail)
pre_advisories: list[str] = []
phase_a_manual: list[tuple[str, str]] = []
handled: set[str] = set()

# 1. Retired rule and hook files
for rel in LEGACY_RULE_FILES:
    if not (target / rel).is_file():
        continue
    handled.add(rel)
    if _pristine(rel) or force:
        phase_a_ops.append(("REMOVE", rel, "retired surface"))
    else:
        phase_a_manual.append((rel, f"merge {rel} into AGENTS.md, then delete it"))

# 2. Claude Code slash commands -> skills
if _is_physical_dir(".claude/commands"):
    for f in sorted(p for p in (target / ".claude" / "commands").rglob("*") if p.is_file()):
        rel = f.relative_to(target).as_posix()
        handled.add(rel)
        if f.name in MANAGED_COMMANDS or force:
            phase_a_ops.append(("REMOVE", rel, "converted to a skill"))
        else:
            stem = f.stem
            phase_a_manual.append((rel, f"convert to .agents/skills/{stem}/SKILL.md, then delete it"))

# 3. Skills -> .agents/skills
if (target / ".agents" / "skills").is_symlink():
    phase_a_ops.append(("REMOVE", ".agents/skills", "legacy symlink replaced by canonical directory"))
for src_root in (".gemini/skills", ".claude/skills"):
    if not _is_physical_dir(src_root):
        continue
    for f in sorted(p for p in (target / src_root).rglob("*") if p.is_file()):
        rel_src = f.relative_to(target).as_posix()
        handled.add(rel_src)
        rel_dst = ".agents/skills/" + rel_src[len(src_root) + 1 :]
        dst = target / rel_dst
        if _is_physical_dir(".agents/skills") and dst.is_file():
            if dst.read_bytes() == f.read_bytes():
                phase_a_ops.append(("REMOVE", rel_src, f"duplicate of {rel_dst}"))
            else:
                phase_a_ops.append(("REMOVE", rel_src, f"kept {rel_dst}; differing copy backed up"))
        else:
            phase_a_ops.append(("MOVE", rel_src, rel_dst))
            if rel_src in prev_files:
                prev_files[rel_dst] = prev_files[rel_src]
        skill_name = rel_src[len(src_root) + 1 :].split("/", 1)[0]
        hint = (f".agents/skills/{skill_name}", "map it to a stage in the AGENTS.md SDLC Trigger Matrix (Skills fired column)")
        if skill_name not in CATALOG_SKILLS and hint not in phase_a_manual:
            phase_a_manual.append(hint)

# 4. Subagents -> .agents/agents
for src_root in (".gemini/agents", ".claude/agents"):
    if not _is_physical_dir(src_root):
        continue
    for f in sorted(p for p in (target / src_root).rglob("*") if p.is_file()):
        rel_src = f.relative_to(target).as_posix()
        handled.add(rel_src)
        if rel_src in MANAGED_LEGACY_AGENTS:
            phase_a_ops.append(("REMOVE", rel_src, "replaced by .agents/agents catalog"))
            continue
        rel_dst = ".agents/agents/" + f.name
        if (target / rel_dst).exists():
            phase_a_ops.append(("REMOVE", rel_src, f"kept {rel_dst}; differing copy backed up"))
            continue
        phase_a_ops.append(("MOVE", rel_src, rel_dst))
        if not f.read_text(encoding="utf-8", errors="ignore").startswith("---"):
            phase_a_manual.append((rel_dst, "add front matter (name, description, tools, readonly)"))
        phase_a_manual.append((rel_dst, "map it to a stage in the AGENTS.md SDLC Trigger Matrix (Subagent column)"))

# 5. Any other file under the retired .gemini/ tree
if _is_physical_dir(".gemini"):
    for f in sorted(p for p in (target / ".gemini").rglob("*") if p.is_file() or p.is_symlink()):
        rel = f.relative_to(target).as_posix()
        if rel in handled:
            continue
        handled.add(rel)
        if force:
            phase_a_ops.append(("REMOVE", rel, "retired Gemini CLI file"))
        else:
            phase_a_manual.append((rel, "retired Gemini CLI file; move anything still needed into .agents/, then delete it"))

# 6. Legacy root layout -> tidy .sdlc/ layout moves (default on; --keep-layout declines)
layout_from = os.environ.get("SDLC_LAYOUT_FROM", layout)
if layout_from == "legacy" and layout == "tidy":
    moves = [(f"scripts/{n}", f".sdlc/scripts/{n}") for n in SDLC_SCRIPT_NAMES] + LAYOUT_CONFIG_MOVES
    for src_rel, dst_rel in moves:
        src = target / src_rel
        if not src.is_file() or src.is_symlink():
            continue
        handled.add(src_rel)
        if (target / dst_rel).exists():
            phase_a_ops.append(("REMOVE", src_rel, f"tidy copy {dst_rel} already present; legacy copy backed up"))
            continue
        phase_a_ops.append(("MOVE", src_rel, dst_rel))
        if src_rel in prev_files:
            prev_files[dst_rel] = prev_files.pop(src_rel)

# 7. Surfaces of tools that are no longer selected
if "dsh" not in tools and (target / "DSH.md").is_file():
    handled.add("DSH.md")
    if _pristine("DSH.md") or force:
        phase_a_ops.append(("REMOVE", "DSH.md", "dsh no longer selected"))
    else:
        phase_a_manual.append(("DSH.md", "dsh is no longer selected; delete DSH.md or keep dsh with --tools=dsh"))
for tool_name, adapter_dir in (("codex", ".codex/agents"), ("copilot", ".github/agents")):
    if tool_name in tools or not _is_physical_dir(adapter_dir):
        continue
    for f in sorted(p for p in (target / adapter_dir).iterdir() if p.is_file()):
        rel = f.relative_to(target).as_posix()
        if "GENERATED by agent_surfaces.py" in f.read_text(encoding="utf-8", errors="ignore") or force:
            phase_a_ops.append(("REMOVE", rel, f"{tool_name} no longer selected"))
        else:
            phase_a_manual.append((rel, f"{tool_name} is no longer selected; move it to .agents/agents/ or delete it"))

# 8. Legacy generated CI workflows -> .github/workflows/sdlc-ci.yml
for rel in LEGACY_WORKFLOWS:
    if not (target / rel).is_file():
        continue
    handled.add(rel)
    if _pristine(rel) or force:
        if not with_ci:
            phase_a_ops.append(("REMOVE", rel, "CI disabled by --no-ci"))
        elif rel == ".github/workflows/ai-evals.yml":
            phase_a_ops.append((
                "REMOVE",
                rel,
                "replaced by .github/workflows/sdlc-ci.yml; required check 'Run AI Instruction Evals' is retired, "
                "evals now run in 'Verify Review Policies & Harness'",
            ))
        else:
            phase_a_ops.append(("REMOVE", rel, "replaced by .github/workflows/sdlc-ci.yml"))
    elif with_ci:
        phase_a_manual.append((rel, "customized; merge team-specific steps into .github/workflows/sdlc-ci.yml, then delete it"))
    else:
        phase_a_manual.append((rel, "CI is disabled (--no-ci); delete it or keep it as your own workflow"))

# 9. Generated CI workflow when CI is disabled (--no-ci)
if not with_ci and (target / ".github/workflows/sdlc-ci.yml").is_file():
    handled.add(".github/workflows/sdlc-ci.yml")
    if _pristine(".github/workflows/sdlc-ci.yml") or force:
        phase_a_ops.append(("REMOVE", ".github/workflows/sdlc-ci.yml", "CI disabled by --no-ci"))
    else:
        phase_a_manual.append((".github/workflows/sdlc-ci.yml", "CI is disabled (--no-ci); delete it or keep it as your own workflow"))

# Populate virtual path map for --dry-run and summary-only preview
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
            shutil.move(str(target / rel), str(dst))
            moved_src_for_dst[detail] = rel
            mutated = True
    for leftover in (".gemini/skills", ".gemini/agents", ".gemini", ".claude/commands", ".claude/skills",
                     ".claude/agents", ".cursor/rules", ".cursor", ".codex/agents", ".codex", ".github/agents",
                     "scripts"):
        p = target / leftover
        if p.is_dir() and not p.is_symlink():
            for sub in sorted((q for q in p.rglob("*") if q.is_dir()), key=lambda q: len(q.parts), reverse=True):
                if not any(sub.iterdir()):
                    sub.rmdir()
                    mutated = True
            if not any(p.iterdir()):
                p.rmdir()
                mutated = True


# ------------------------------------------------------------------------------
# Phase B: Staged-File Classification, Required Dirs & Safe Apply
# ------------------------------------------------------------------------------
pristine_upgrade = {rel for rel in PRISTINE_UPGRADE if _pristine_effective(rel)}
upstream_copies: list[tuple[str, pathlib.Path, str]] = []  # (rel, src_path, src_sha)
upstream_copy_rels: set[str] = set()
actions: list[tuple[str, str, str, pathlib.Path, pathlib.Path, str | None]] = []
advisories = list(pre_advisories)
eval_cfg_changed = False
eval_manifest_changed = False
replaced_in_phase_b: set[str] = set()
unchanged_in_phase_b: set[str] = set()

if not summary_only:
    # Required directories (ensure missing dirs like docs/reviews/ exist)
    missing_dirs: list[str] = []
    for d in REQUIRED_DIRS:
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
            staged_files.append((rel, fpath))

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
            sys.exit(1)

    if not has_prev_manifest:
        advisories.append(
            "[ADVISORY] No prior .sdlc/manifest.json baseline found (legacy pre-manifest repo). "
            "Files matching a past release are upgraded; other changed managed files default to WARN+SKIP "
            "(pass --interactive or --force to upgrade them after backup)."
        )

    try:
        for rel, src_path in staged_files:
            ownership = "user-owned" if rel in user_owned_set else "managed"
            dst_path = target / rel
            src_bytes = src_path.read_bytes()
            src_sha = sha256_bytes(src_bytes)
            dst_bytes = _read_effective_bytes(rel)

            if dst_bytes is None:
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
                    ("UNCHANGED", rel, ownership, src_path, dst_path, dst_sha if rel == "evals/manifest.json" else src_sha)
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
                if rel in json_config_set:
                    try:
                        up_obj = json.loads(src_bytes.decode("utf-8"))
                        cur_obj = json.loads(dst_bytes.decode("utf-8"))
                        miss = missing_json_keys(up_obj, cur_obj)
                        if miss:
                            advisories.append(f"[ADVISORY] {rel} is missing upstream default key(s): {', '.join(miss)}")
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        advisories.append(f"[ADVISORY] {rel} could not be parsed as JSON; skipped key diff.")
                continue

            # Managed file differs on disk
            prev_entry = prev_files.get(rel) or {}
            baseline_sha = prev_entry.get("sha256")
            unmodified_against_baseline = bool(has_prev_manifest and baseline_sha and baseline_sha == dst_sha) or (
                not baseline_sha and known_upstream(rel, dst_bytes)
            )

            if unmodified_against_baseline or force:
                actions.append(("UPDATE", rel, ownership, src_path, dst_path, src_sha))
            elif dry_run or not interactive:
                upstream_copies.append((rel, src_path, src_sha))
                upstream_copy_rels.add(rel)
                actions.append(("WARN+SKIP (modified)", rel, ownership, src_path, dst_path, baseline_sha or dst_sha))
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
                    sys.stdout.write(f"Apply upstream update to {rel} (old file backed up)? [y/N/d]: ")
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
                    actions.append(("WARN+SKIP (modified)", rel, ownership, src_path, dst_path, baseline_sha or dst_sha))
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
                        actions[idx] = ("UNCHANGED", rel, ownership, src_path, dst_path, sha256_bytes(old_bytes or b""))
                    else:
                        manifest_override_bytes = merged_bytes
                        upstream_copies.append((rel, src_path, rec_sha or sha256_bytes(new_bytes)))
                        upstream_copy_rels.add(rel)
                        advisories.append(
                            "[ADVISORY] evals/manifest.json preserved existing grader_validation to match customized evals/run_evals.py; "
                            "merge upstream grader_validation from __UPSTREAM_REF__:evals/manifest.json when upgrading evals/run_evals.py"
                        )
                break

    counts = {"CREATE": 0, "UPDATE": 0, "UNCHANGED": 0, "WARN+SKIP (modified)": 0, "SKIP (user-owned)": 0}
    for kind, rel, ownership, src_path, dst_path, _ in actions:
        counts[kind] += 1
        if kind in ("CREATE", "UPDATE"):
            replaced_in_phase_b.add(rel)
        elif kind == "UNCHANGED":
            unchanged_in_phase_b.add(rel)
        if kind != "UNCHANGED":
            print(f"  [{kind}] {rel} ({ownership})")

    if not dry_run:
        for kind, rel, ownership, src_path, dst_path, _ in actions:
            if kind == "CREATE":
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_path, dst_path)
                mutated = True
                if rel in (".sdlc/guard.json", "sdlc-guard.json"):
                    legacy_max = _detect_legacy_max_number()
                    try:
                        guard_obj = json.loads(dst_path.read_text(encoding="utf-8"))
                        if isinstance(guard_obj, dict):
                            guard_changed = False
                            if legacy_max is not None and guard_obj.get("legacy_max_number", -1) < legacy_max:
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
            elif kind == "UPDATE":
                _backup(rel)
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                if rel == "evals/manifest.json" and manifest_override_bytes is not None:
                    dst_path.write_bytes(manifest_override_bytes)
                else:
                    shutil.copy2(src_path, dst_path)
                mutated = True
                if rel == "evals/eval-config.json":
                    eval_cfg_changed = True
                elif rel == "evals/manifest.json":
                    eval_manifest_changed = True


# ------------------------------------------------------------------------------
# Phase C: Post-Classification Invariant Patcher (Preserved Files Only)
# ------------------------------------------------------------------------------
phase_c_ops: list[tuple[str, str, str]] = []  # ("REWRITE", rel, detail)
phase_c_manual: list[tuple[str, str]] = []


def _is_preserved(rel: str) -> bool:
    data = _read_effective_bytes(rel)
    if data is None:
        return False
    if not summary_only:
        return rel not in replaced_in_phase_b and rel not in unchanged_in_phase_b
    # Staging-free preservation check for SDLC_MIGRATION_SUMMARY_ONLY=1
    if rel in user_owned_set:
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
    global mutated
    if updated == original:
        return False
    if validator == "bash" and not _validate_bash(updated):
        hint = f"reconcile with __UPSTREAM_REF__:{rel}" if rel in upstream_copy_rels else "fix syntax and migrate paths manually"
        phase_c_manual.append((rel, f"auto-patch failed bash -n validation; kept original untouched ({hint})"))
        return False
    if validator == "python" and not _validate_python(updated):
        hint = f"reconcile with __UPSTREAM_REF__:{rel}" if rel in upstream_copy_rels else "fix syntax and migrate paths manually"
        phase_c_manual.append((rel, f"auto-patch failed ast.parse validation; kept original untouched ({hint})"))
        return False
    if validator == "json" and not _validate_json(updated):
        hint = f"reconcile with __UPSTREAM_REF__:{rel}" if rel in upstream_copy_rels else "fix JSON syntax and migrate paths manually"
        phase_c_manual.append((rel, f"auto-patch failed JSON validation; kept original untouched ({hint})"))
        return False
    phase_c_ops.append(("REWRITE", rel, detail))
    if not dry_run:
        _backup(rel)
        (target / rel).write_text(updated, encoding="utf-8")
        mutated = True
    return True


# C.1 Preserved Bash scripts in <scripts_dir_rel>/*.sh (tidy paths + retired dirs in both layouts)
sh_candidates = {f"{scripts_dir_rel}/{n}" for n in SDLC_SCRIPT_NAMES if n.endswith(".sh")}
if (target / scripts_dir_rel).is_dir():
    sh_candidates |= {p.relative_to(target).as_posix() for p in (target / scripts_dir_rel).glob("*.sh") if p.is_file()}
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
        updated = SCRIPT_LAYOUT_RULE[0].sub(SCRIPT_LAYOUT_RULE[1], updated)
        for pat, target_cfg in LAYOUT_CONFIG_RULES:
            if target_cfg not in text:
                updated = pat.sub(target_cfg, updated)
        if "docs/REVIEW.md" not in text:
            updated = REVIEW_LAYOUT_RULE[0].sub(REVIEW_LAYOUT_RULE[1], updated)
        if rel.endswith("/verify.sh"):
            if "for script in .sdlc/scripts/*.sh" not in updated:
                updated = updated.replace("for script in scripts/*.sh", "for script in .sdlc/scripts/*.sh scripts/*.sh")
            if "for pyfile in .sdlc/scripts/*.py" not in updated:
                updated = updated.replace("for pyfile in scripts/*.py", "for pyfile in .sdlc/scripts/*.py scripts/*.py")
    if rel.endswith("/check-artifacts.sh"):
        def _rewrite_req_dirs(m: re.Match) -> str:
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

# C.2 Preserved Python scripts in <scripts_dir_rel>/*.py (tidy paths + retired directives in both layouts)
def _has_tidy_cfg(src: str, cfg: str) -> bool:
    return (
        f'/ ".sdlc" / "{cfg}"' in src
        or f"/ '.sdlc' / '{cfg}'" in src
        or f".sdlc/{cfg}" in src
    )

py_candidates = {f"{scripts_dir_rel}/{n}" for n in SDLC_SCRIPT_NAMES if n.endswith(".py")}
if (target / scripts_dir_rel).is_dir():
    py_candidates |= {p.relative_to(target).as_posix() for p in (target / scripts_dir_rel).glob("*.py") if p.is_file()}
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
        # Per-config guards (check both single- and double-quoted tidy paths; never run generic config regexes on .py)
        if not _has_tidy_cfg(updated, "bands.yaml"):
            updated = updated.replace('/ "bands.yaml"', '/ ".sdlc" / "bands.yaml"').replace("/ 'bands.yaml'", "/ '.sdlc' / 'bands.yaml'")
        if not _has_tidy_cfg(updated, "surface.json"):
            updated = updated.replace('/ "sdlc-surface.json"', '/ ".sdlc" / "surface.json"').replace("/ 'sdlc-surface.json'", "/ '.sdlc' / 'surface.json'")
        if not _has_tidy_cfg(updated, "guard.json"):
            updated = updated.replace('/ "sdlc-guard.json"', '/ ".sdlc" / "guard.json"').replace("/ 'sdlc-guard.json'", "/ '.sdlc' / 'guard.json'")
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
        # Apply ONLY the scripts/<sdlc> rule on non-tidy-aware .py files
        if ".sdlc" not in text and (layout_from == "legacy" or updated != text):
            updated = _apply_layout_rules(updated, script_only=True)
    if rel.endswith("/check_agents_md.py"):
        def _rewrite_primary_directives(m: re.Match) -> str:
            block = m.group(0)
            if any(tok in block for tok in ('"GEMINI.md"', "'GEMINI.md'", '"CODEX.md"', "'CODEX.md'")):
                return 'PRIMARY_DIRECTIVES = ("AGENTS.md", "CLAUDE.md", "DSH.md")'
            return block
        updated = re.sub(r"(?ms)^PRIMARY_DIRECTIVES\s*=\s*\([^)]*\)", _rewrite_primary_directives, updated)
    _commit_phase_c(rel, text, updated, "python script root-depth, path, and retired-surface migration", validator="python")

# C.3 Preserved Hooks, Settings, Workflows, and Evals
if layout == "tidy":
    for rel in (".githooks/pre-commit", ".githooks/pre-push"):
        if not _is_preserved(rel):
            continue
        text = _read_preserved_text(rel, "hook path migration")
        if text is None:
            continue
        updated = _apply_layout_rules(text)
        _commit_phase_c(rel, text, updated, "tidy hook path migration", validator="bash")

    for rel in (".claude/settings.json", ".agents/hooks.json"):
        if not _is_preserved(rel):
            continue
        text = _read_preserved_text(rel, "hook settings path migration")
        if text is None:
            continue
        updated = _apply_layout_rules(text)
        _commit_phase_c(rel, text, updated, "tidy hook config path migration", validator="json")


def _map_wf_path(val: str, is_tidy: bool) -> str:
    if val == "GEMINI.md":
        return "AGENTS.md"
    if val == ".gemini/**":
        return ".agents/**"
    if is_tidy and val == "REVIEW.md":
        return "docs/REVIEW.md"
    return val


def _patch_ai_evals_workflow(text: str, is_tidy: bool) -> str:
    def _rewrite_flow(m: re.Match) -> str:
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
                m_item = re.match(r"^(\s*-\s+)(['\"]?)([^'\"#\r\n]+?)\2(\s*(?:#.*)?\r?\n?)$", line)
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
        updated = _apply_layout_rules(updated, include_review=(rel != ".github/workflows/ai-evals.yml"))
    updated = re.sub(r"(--[^\n]*?)\s+\.gemini(?=\s|$)", r"\1", updated)
    if rel == ".github/workflows/ai-evals.yml":
        updated = _patch_ai_evals_workflow(updated, layout == "tidy")
    _commit_phase_c(rel, text, updated, "workflow path and retired-surface migration")

if _is_preserved("evals/run_evals.py"):
    text = _read_preserved_text("evals/run_evals.py", "eval runner migration")
    if text is not None:
        updated = text
        if layout == "tidy":
            updated = _apply_layout_rules(updated, script_only=True)
            if (
                '/ ".sdlc" / "scripts" / script_name' not in updated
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
        updated = _apply_layout_rules(text) if layout == "tidy" else text
        updated = updated.replace(".gemini/skills", ".agents/skills").replace(".gemini/agents", ".agents/agents")
        if _commit_phase_c("evals/eval-config.json", text, updated, "eval config path migration", validator="json"):
            eval_cfg_changed = True

if _is_preserved("evals/manifest.json"):
    text = _read_preserved_text("evals/manifest.json", "eval manifest scan_dirs migration")
    if text is not None:
        try:
            em_obj = json.loads(text)
        except json.JSONDecodeError:
            hint = "reconcile with __UPSTREAM_REF__:evals/manifest.json" if "evals/manifest.json" in upstream_copy_rels else "fix JSON syntax manually"
            phase_c_manual.append(("evals/manifest.json", f"could not parse JSON for scan_dirs migration ({hint})"))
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
                    if _commit_phase_c("evals/manifest.json", text, updated, "eval manifest scan_dirs migration", validator="json"):
                        eval_manifest_changed = True

if _is_preserved("evals/README.md"):
    text = _read_preserved_text("evals/README.md", "eval README migration")
    if text is not None:
        updated = _apply_layout_rules(text) if layout == "tidy" else text
        updated = updated.replace(".gemini/skills", ".agents/skills").replace(".gemini/agents", ".agents/agents")
        _commit_phase_c("evals/README.md", text, updated, "eval README path migration")

# C.4 User-Owned JSON Configs (guard.json, surface.json, live-suites.json)
if layout == "tidy":
    has_non_sdlc_scripts, has_non_sdlc_py_scripts = _detect_remaining_non_sdlc_scripts()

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
                if isinstance(prefixes, list) and "scripts/" in prefixes and ".sdlc/scripts/" not in prefixes:
                    prefixes.append(".sdlc/scripts/")
                    changed_g = True
                protected = guard_obj.get("protected_paths")
                if isinstance(protected, list):
                    new_prot: list[object] = []
                    seen_p: set[str] = set()
                    for item in protected:
                        if isinstance(item, str):
                            mapped = _apply_layout_rules(item)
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
                    _commit_phase_c(".sdlc/guard.json", text, json.dumps(guard_obj, indent=2) + "\n", "add .sdlc/scripts/ and update moved paths", validator="json")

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
                            mapped = _apply_layout_rules(entry["path"])
                            if mapped != entry["path"]:
                                entry["path"] = mapped
                                changed_s = True
                dir_triggers = surf_obj.get("surface_dir_triggers")
                if isinstance(dir_triggers, list):
                    existing_paths = {e.get("path") for e in dir_triggers if isinstance(e, dict)}
                    if ".sdlc/scripts/" not in existing_paths:
                        to_append: list[dict] = []
                        for entry in dir_triggers:
                            if isinstance(entry, dict) and entry.get("path") == "scripts/":
                                if not has_non_sdlc_scripts:
                                    entry["path"] = ".sdlc/scripts/"
                                else:
                                    to_append.append({"path": ".sdlc/scripts/", "section": entry.get("section", "")})
                                existing_paths.add(".sdlc/scripts/")
                                changed_s = True
                                break
                        dir_triggers.extend(to_append)
                if changed_s:
                    _commit_phase_c(".sdlc/surface.json", text, json.dumps(surf_obj, indent=2) + "\n", "migrate surface triggers to .sdlc/", validator="json")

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
                        new_cmd = [_apply_layout_rules(x, script_only=True) if isinstance(x, str) else x for x in cmd]
                        if new_cmd != cmd:
                            suite["command"] = new_cmd
                            changed_l = True
                    elif isinstance(cmd, str):
                        new_cmd_s = _apply_layout_rules(cmd, script_only=True)
                        if new_cmd_s != cmd:
                            suite["command"] = new_cmd_s
                            changed_l = True
                    globs = suite.get("dependency_globs")
                    if isinstance(globs, list):
                        new_globs = [_apply_layout_rules(g, script_only=True) if isinstance(g, str) else g for g in globs]
                        if "scripts/*.py" in new_globs and ".sdlc/scripts/*.py" not in new_globs:
                            if not has_non_sdlc_py_scripts:
                                new_globs = [".sdlc/scripts/*.py" if g == "scripts/*.py" else g for g in new_globs]
                            else:
                                new_globs.append(".sdlc/scripts/*.py")
                        if new_globs != globs:
                            suite["dependency_globs"] = new_globs
                            changed_l = True
                if changed_l:
                    _commit_phase_c(".sdlc/live-suites.json", text, json.dumps(live_obj, indent=2) + "\n", "migrate live suite commands and globs to .sdlc/", validator="json")

# C.5 User-Owned .gitignore, Makefile, Directives & Living Docs
if _is_preserved(".gitignore"):
    text = _read_preserved_text(".gitignore", ".claude/* and .sdlc/.backup/ normalization")
    if text is not None:
        lines = text.splitlines()
        trailing_nl = text.endswith("\n")
        if any(line.strip() == ".claude/*" for line in lines):
            filtered = [
                line for line in lines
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
        _commit_phase_c(".gitignore", text, updated, "normalize .claude/* symlink rules and exclude .sdlc/.backup/ and evals/last-results.json")

if layout == "tidy" and _is_preserved("Makefile"):
    text = _read_preserved_text("Makefile", "Makefile tidy path migration")
    if text is not None:
        updated = _apply_layout_rules(text)
        updated = re.sub(r"(?m)^(SDLC_SCRIPTS\s*(?:\?|:)?=\s*)scripts\s*$", r"\1.sdlc/scripts", updated)
        updated = re.sub(r"(?m)^(BOUNDARIES_CFG\s*(?:\?|:)?=\s*)boundaries\.json\s*$", r"\1.sdlc/boundaries.json", updated)
        updated = re.sub(r"(?m)^(SURFACE_CFG\s*(?:\?|:)?=\s*)sdlc-surface\.json\s*$", r"\1.sdlc/surface.json", updated)
        _commit_phase_c("Makefile", text, updated, "legacy layout paths -> .sdlc/")

DIRECTIVE_AND_LIVING_DOCS = [
    "AGENTS.md",
    "CLAUDE.md",
    "DSH.md",
    "README.md",
    "docs/FEATURE-MAP.md",
    "docs/REVIEW.md",
    "REVIEW.md",
    "docs/plans/00-ROADMAP.md",
    "docs/references/lessons.md",
    "docs/references/operational-recipes.md",
]
for rel in DIRECTIVE_AND_LIVING_DOCS:
    if not _is_preserved(rel):
        continue
    text = _read_preserved_text(rel, "retired-surface and layout path rewrite")
    if text is None:
        continue
    updated = text
    # Step 1: Bootstrap-authored TEXT_REWRITES FIRST (prevents duplicated .agents/skills/ tokens)
    for old, new in TEXT_REWRITES.get(rel, ()):
        updated = updated.replace(old, new)
    # Step 2: Layout path rules (tidy only; never rewrite REVIEW.md heading inside docs/REVIEW.md itself)
    if layout == "tidy":
        updated = _apply_layout_rules(updated, include_review=(rel != "docs/REVIEW.md"))
    # Step 3: Retired-surface path rewrites (both tidy and legacy)
    for old, new in (
        (".gemini/skills/", ".agents/skills/"),
        (".gemini/agents/", ".agents/agents/"),
        (".gemini/hooks.json", ".agents/hooks.json"),
        (".claude/agents/verifier.md", ".agents/agents/verifier.md"),
    ):
        updated = updated.replace(old, new)
    _commit_phase_c(rel, text, updated, "retired-surface and layout path migration")
    if rel == "CLAUDE.md" and not any(line.strip() == "@AGENTS.md" for line in updated.splitlines()):
        hint = "merge '@AGENTS.md' from __UPSTREAM_REF__:CLAUDE.md" if "CLAUDE.md" in upstream_copy_rels else "add '@AGENTS.md' import line"
        phase_c_manual.append(("CLAUDE.md", f"customized CLAUDE.md is missing '@AGENTS.md' ({hint})"))
    if rel == "AGENTS.md" and "## SDLC Trigger Matrix" not in updated:
        hint = "merge '## SDLC Trigger Matrix' from __UPSTREAM_REF__:AGENTS.md" if "AGENTS.md" in upstream_copy_rels else "add '## SDLC Trigger Matrix' section"
        phase_c_manual.append(("AGENTS.md", f"customized AGENTS.md is missing '## SDLC Trigger Matrix' ({hint})"))


if summary_only:
    print(
        "MIGRATION_SUMMARY "
        f"{sum(1 for k, _, _ in phase_a_ops if k == 'MOVE')} "
        f"{sum(1 for k, _, _ in phase_a_ops if k == 'REMOVE')} "
        f"{len(phase_c_ops)} "
        f"{len(phase_a_manual) + len(phase_c_manual)}"
    )
    sys.exit(0)


# ------------------------------------------------------------------------------
# Post-Phase-C Finalizers
# ------------------------------------------------------------------------------
surfaces_report = ""
resolved_upstream_paths: dict[str, str] = {}

if dry_run:
    if (target / ".git").exists() and ((target / ".githooks").is_dir() or ".githooks" in REQUIRED_DIRS):
        hooks_cfg = subprocess.run(
            ["git", "-C", str(target), "config", "--get", "core.hooksPath"],
            capture_output=True,
            text=True,
            check=False,
        )
        current_hooks = hooks_cfg.stdout.strip()
        if current_hooks and current_hooks != ".githooks" and not force:
            advisories.append(
                f"[ADVISORY] git core.hooksPath is '{current_hooks}' "
                "(preserved; local 'make verify' expects '.githooks' — run 'make init' or '--update --force' to switch)."
            )
else:
    # 1. Refresh evals/manifest.json dataset hashes if eval-config or eval-manifest changed
    if (eval_cfg_changed or eval_manifest_changed) and (target / "evals" / "manifest.json").is_file():
        audit_script = target / scripts_dir_rel / "audit_eval_integrity.py"
        if audit_script.is_file():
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
    if surfaces_script.is_file():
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
    if any(kind == "CREATE" and rel == "docs/FEATURE-MAP.md" for kind, rel, *_ in actions) and fmap.is_file():
        head = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False
        ).stdout.strip()
        if head:
            fmap.write_text(fmap.read_text(encoding="utf-8").replace("`0000000`", f"`{head}`"), encoding="utf-8")
            print(f"  [STAMP] docs/FEATURE-MAP.md verified against {head}")
            mutated = True

    # 4. Generate / refresh docs/INDEX.md using post-Phase-C generate_docs_index.py
    index_script = target / scripts_dir_rel / "generate_docs_index.py"
    if not (target / "docs" / "INDEX.md").is_file() and index_script.is_file():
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
    elif index_script.is_file():
        stale = subprocess.run(
            [sys.executable, str(index_script), "--repo", str(target), "--check"],
            check=False,
            capture_output=True,
            text=True,
        )
        if stale.returncode != 0:
            before_idx = (target / "docs" / "INDEX.md").read_bytes() if (target / "docs" / "INDEX.md").is_file() else b""
            gen = subprocess.run(
                [sys.executable, str(index_script), "--repo", str(target)],
                check=False,
                capture_output=True,
                text=True,
            )
            if gen.returncode == 0:
                after_idx = (target / "docs" / "INDEX.md").read_bytes() if (target / "docs" / "INDEX.md").is_file() else b""
                if after_idx != before_idx:
                    print("  [UPDATE] docs/INDEX.md (regenerated)")
                    mutated = True
            else:
                advisories.append(
                    f"[ADVISORY] {scripts_dir_rel}/generate_docs_index.py failed (exit {gen.returncode}); docs/INDEX.md not regenerated."
                )

    # 5. Non-destructive git core.hooksPath
    if (target / ".git").exists() and (target / ".githooks").is_dir():
        hooks_cfg = subprocess.run(
            ["git", "-C", str(target), "config", "--get", "core.hooksPath"], capture_output=True, text=True, check=False
        )
        current_hooks = hooks_cfg.stdout.strip()
        if not current_hooks or (current_hooks != ".githooks" and force):
            subprocess.run(["git", "-C", str(target), "config", "core.hooksPath", ".githooks"], check=False)
            print("  [CONFIG] git core.hooksPath -> .githooks (activates SDLC git hooks)")
            mutated = True
        elif current_hooks != ".githooks":
            advisories.append(
                f"[ADVISORY] git core.hooksPath is '{current_hooks}' "
                "(preserved; local 'make verify' expects '.githooks' — run 'make init' or '--update --force' to switch)."
            )

    # 6. Conditional upstream/ reference copies (reuse matching prior backup on no-op re-runs)
    for rel, src_path, src_sha in upstream_copies:
        existing_snap = _find_existing_upstream_snapshot(rel, src_sha)
        if mutated or existing_snap is None:
            up_dest = _ensure_backup_dir() / "upstream" / rel
            up_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, up_dest)
            resolved_upstream_paths[rel] = up_dest.relative_to(target).as_posix()
        else:
            resolved_upstream_paths[rel] = existing_snap

    # 7. Idempotent .sdlc/manifest.json write
    new_files_map = dict(prev_files)
    action_by_rel: dict[str, str] = {}
    phase_c_rewritten = {rel for _, rel, _ in phase_c_ops}
    for kind, rel, ownership, src_path, dst_path, recorded_sha in actions:
        action_by_rel[rel] = kind
        if kind in ("CREATE", "UPDATE", "UNCHANGED"):
            new_files_map[rel] = {"sha256": recorded_sha, "ownership": ownership}
        elif kind == "SKIP (user-owned)":
            final_sha = recorded_sha
            if rel in phase_c_rewritten and dst_path.is_file():
                on_disk_sha = sha256_bytes(dst_path.read_bytes())
                if on_disk_sha == sha256_bytes(src_path.read_bytes()):
                    final_sha = on_disk_sha
            new_files_map[rel] = {"sha256": final_sha, "ownership": ownership}
        elif kind == "WARN+SKIP (modified)" and rel in phase_c_rewritten and dst_path.is_file():
            on_disk_sha = sha256_bytes(dst_path.read_bytes())
            if on_disk_sha == sha256_bytes(src_path.read_bytes()):
                new_files_map[rel] = {"sha256": on_disk_sha, "ownership": ownership}
    # Record post-finalizer on-disk SHA for evals/manifest.json ONLY when not WARN+SKIP
    if action_by_rel.get("evals/manifest.json") in ("CREATE", "UPDATE", "UNCHANGED"):
        em_path = target / "evals" / "manifest.json"
        if em_path.is_file():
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

    updated_manifest = {
        "schema_version": 1,
        "layout": layout,
        "bootstrap_version": version,
        "project_name": project_name,
        "stack": stack,
        "with_live_gate": with_live,
        "with_eval_integrity": with_eval,
        "with_ci": with_ci,
        "tools": tools,
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": dict(sorted(new_files_map.items())),
    }

    def _without_ts(obj: dict | None) -> dict | None:
        if obj is None:
            return None
        return {k: v for k, v in obj.items() if k != "updated_at"}

    if mutated or existing_manifest_obj is None or _without_ts(updated_manifest) != _without_ts(existing_manifest_obj):
        (target / ".sdlc").mkdir(parents=True, exist_ok=True)
        prev_manifest_path.write_text(json.dumps(updated_manifest, indent=2) + "\n", encoding="utf-8")

    # 8. Agent surfaces check
    if surfaces_script.is_file():
        chk = subprocess.run(
            [sys.executable, str(surfaces_script), "check", "--root", str(target)],
            check=False,
            capture_output=True,
            text=True,
        )
        surfaces_report = chk.stdout.strip()


def _resolve_upstream_refs(msg: str) -> str:
    def _sub(m: re.Match) -> str:
        rel = m.group(1)
        return resolved_upstream_paths.get(rel, f".sdlc/.backup/{timestamp}/upstream/{rel}")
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
if backup_dir is not None:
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
    print("  [WARN] Locally modified/pre-manifest managed files were skipped. Re-run with --interactive or --force (after reviewing --dry-run) to apply.")
PY_UPDATE
}

# ------------------------------------------------------------------------------
# Companion plugins (single source for README, summary, and --install-plugins)
# Format: id|harness|cli|mode|command   (mode: run = executed when the CLI is on PATH; print = manual)
# ------------------------------------------------------------------------------
plugin_rows() {
    cat << 'SDLC_PLUGIN_ROWS'
egm|Antigravity|agy|run|agy plugin install https://github.com/google/elephant-goldfish-model
egm|Claude Code|claude|run|claude plugin marketplace add google/elephant-goldfish-model && claude plugin install egm@egm
egm|Codex|codex|run|codex plugin marketplace add google/elephant-goldfish-model && codex plugin add egm@egm
superpowers|Antigravity|agy|run|agy plugin install https://github.com/obra/superpowers
superpowers|Claude Code|claude|run|claude plugin marketplace add obra/superpowers-marketplace && claude plugin install superpowers@superpowers-marketplace
superpowers|Copilot CLI|copilot|run|copilot plugin marketplace add obra/superpowers-marketplace && copilot plugin install superpowers@superpowers-marketplace
superpowers|Codex|codex|print|In Codex CLI run /plugins, search superpowers, select Install Plugin
superpowers|Cursor|cursor|print|In Cursor Agent chat run /add-plugin superpowers
modern-web-guidance|Antigravity|agy|run|agy plugin install https://github.com/GoogleChrome/modern-web-guidance
modern-web-guidance|Claude Code|claude|run|claude plugin marketplace add GoogleChrome/modern-web-guidance && claude plugin install modern-web-guidance@googlechrome
modern-web-guidance|Codex|codex|run|codex plugin marketplace add GoogleChrome/modern-web-guidance && codex plugin add modern-web-guidance@googlechrome
modern-web-guidance|Copilot CLI|copilot|run|copilot plugin marketplace add GoogleChrome/modern-web-guidance && copilot plugin install modern-web-guidance@googlechrome
modern-web-guidance|Cursor / any agent|npx|print|npx modern-web-guidance@latest install
chrome-devtools|Antigravity|agy|print|Agent Marketplace: Chrome DevTools (chrome-devtools-plugin)
chrome-devtools|Claude Code|claude|run|claude plugin marketplace add ChromeDevTools/chrome-devtools-mcp && claude plugin install chrome-devtools-mcp@chrome-devtools-plugins
chrome-devtools|Codex|codex|run|codex plugin marketplace add ChromeDevTools/chrome-devtools-mcp && codex plugin add chrome-devtools-mcp@chrome-devtools-plugins
chrome-devtools|Copilot / VS Code|code|print|Chat: Install Plugin From Source -> ChromeDevTools/chrome-devtools-mcp
chrome-devtools|Cursor|cursor|print|Cursor Settings -> MCP -> New MCP Server: npx -y chrome-devtools-mcp@latest
SDLC_PLUGIN_ROWS
}

plugin_label() {
    case "$1" in
        egm) echo "Elephant-Goldfish Model (EGM): Goldfish spec/plan review and drift checks" ;;
        superpowers) echo "Superpowers (obra/superpowers v7.0.2): brainstorm, plan, TDD, review workflows" ;;
        modern-web-guidance) echo "Modern Web Guidance (GoogleChrome/modern-web-guidance v1.0.3): web best practices" ;;
        chrome-devtools) echo "Chrome DevTools for agents (chrome-devtools-mcp v1.15.0): browser debugging and performance" ;;
    esac
}

plugin_recommended() {
    [ "$STACK" = "typescript" ] && { [ "$1" = "modern-web-guidance" ] || [ "$1" = "chrome-devtools" ]; }
}

companion_markdown() {
    local id harness cli mode cmd last=""
    while IFS='|' read -r id harness cli mode cmd; do
        [ -z "$id" ] && continue
        if [ "$id" != "$last" ]; then
            local star=""
            plugin_recommended "$id" && star=" ★ Recommended for this stack"
            echo "- **$(plugin_label "$id")** (\`$id\`)${star}:"
            last="$id"
        fi
        echo "  - ${harness}: \`${cmd}\`"
    done <<< "$(plugin_rows)"
    echo "- **CodeGraph**: Run \`codegraph init\` once the repository grows beyond 25 files."
    echo "- Telemetry opt-outs: \`SUPERPOWERS_DISABLE_TELEMETRY=1\`, \`CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1\`. Install during bootstrap with \`--install-plugins=<list|all>\`."
}

print_companion_summary() {
    local id harness cli mode cmd last=""
    echo -e "🧩 Optional Companion Plugins (Recommended, not required; see ${BOLD}docs/references/companion-plugins.md${RESET}):"
    while IFS='|' read -r id harness cli mode cmd; do
        [ -z "$id" ] && continue
        if [ "$id" != "$last" ]; then
            local star=""
            plugin_recommended "$id" && star=" ${YELLOW}★ Recommended for this stack${RESET}"
            echo -e "  • $(plugin_label "$id")${star}"
            last="$id"
        fi
        printf "      %-18s: ${CYAN}%s${RESET}\n" "$harness" "$cmd"
    done <<< "$(plugin_rows)"
    echo -e "  • CodeGraph: Run ${CYAN}codegraph init${RESET} once your codebase exceeds 25 files."
    echo -e "  • Telemetry opt-outs: ${CYAN}SUPERPOWERS_DISABLE_TELEMETRY=1${RESET}, ${CYAN}CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1${RESET}"
    echo -e "  • Install now with ${CYAN}--install-plugins=<egm,superpowers,modern-web-guidance,chrome-devtools|all>${RESET}"
}

plugin_cli_found() {
    local lookup="${SDLC_PLUGIN_PATH:-$PATH}" dir
    local IFS=':'
    for dir in $lookup; do
        if [ -n "$dir" ] && [ -x "$dir/$1" ] && [ ! -d "$dir/$1" ]; then
            return 0
        fi
    done
    return 1
}

install_companion_plugins() {
    [ -z "$PLUGINS_CSV" ] && return 0
    local exec_path="$PATH"
    [ -n "${SDLC_PLUGIN_PATH:-}" ] && exec_path="${SDLC_PLUGIN_PATH}:$PATH"
    local missing="" id harness cli mode cmd out
    echo ""
    echo -e "🧩 Installing companion plugins (${PLUGINS_CSV}) into your user agent profile, not this repository:"
    while IFS='|' read -r id harness cli mode cmd; do
        [ -z "$id" ] && continue
        plugin_selected "$id" || continue
        if [ "$mode" = "run" ]; then
            if plugin_cli_found "$cli"; then
                if out="$(PATH="$exec_path" bash -c "$cmd" 2>&1)"; then
                    echo -e "  ${GREEN}✅${RESET} ${id} (${harness}): ${cmd}"
                else
                    echo -e "  ${RED}❌${RESET} ${id} (${harness}) failed: ${cmd}"
                    printf '%s\n' "$out" | sed 's/^/       /'
                fi
            else
                case " $missing " in *" $cli "*) ;; *) missing="$missing $cli" ;; esac
            fi
        else
            echo -e "  → ${id} (${harness}, run it yourself): ${cmd}"
        fi
    done <<< "$(plugin_rows)"
    for cli in $missing; do
        echo "  skipped: $cli not found"
    done
    echo "  Telemetry opt-outs: SUPERPOWERS_DISABLE_TELEMETRY=1, CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1"
    return 0
}

# ------------------------------------------------------------------------------
# Setup wizard: numbered settings table; Enter accepts, <n> changes one row, c changes all
# ------------------------------------------------------------------------------
WIZ_FROM_FILE=false
SRC_NAME="default"; SRC_TOOLS="default"; SRC_PLUGINS="default"; SRC_LIVE="default"; SRC_EVAL="default"
SRC_GIT="default"; SRC_CONFLICT="default"; MIGRATION_SUMMARY=""

wizard_enabled() {
    [ "$ASSUME_YES" = true ] && return 1
    [ -n "${CI:-}" ] && return 1
    if [ -n "${SDLC_PROMPT_INPUT:-}" ]; then
        [ -r "$SDLC_PROMPT_INPUT" ] || return 1
        exec 3<"$SDLC_PROMPT_INPUT"
        WIZ_FROM_FILE=true
        return 0
    fi
    { : </dev/tty; } 2>/dev/null || return 1
    exec 3</dev/tty
    return 0
}

wiz_read() {
    WIZ_ANS=""
    if IFS= read -r WIZ_ANS <&3; then
        [ "$WIZ_FROM_FILE" = true ] && echo "$WIZ_ANS"
        return 0
    fi
    [ "$WIZ_FROM_FILE" = true ] && echo ""
    WIZ_ANS=""
    return 1
}

wiz_yes_no() {  # $1 prompt, $2 current true|false -> WIZ_BOOL
    local hint="[y/N]"
    [ "$2" = true ] && hint="[Y/n]"
    WIZ_BOOL="$2"
    while true; do
        printf "%s %s: " "$1" "$hint"
        wiz_read || return 0
        case "$(echo "$WIZ_ANS" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')" in
            "") return 0 ;;
            y|yes) WIZ_BOOL=true; return 0 ;;
            n|no) WIZ_BOOL=false; return 0 ;;
            *) echo "  ⚠ Please answer y or n." ;;
        esac
    done
}

wiz_choice() {  # $1 prompt, $2 allowed (space separated), $3 current -> WIZ_VAL
    WIZ_VAL="$3"
    while true; do
        printf "%s (%s) [%s]: " "$1" "$(echo "$2" | tr ' ' '|')" "$3"
        wiz_read || return 0
        local ans
        ans="$(echo "$WIZ_ANS" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
        [ -z "$ans" ] && return 0
        case " $2 " in *" $ans "*) WIZ_VAL="$ans"; return 0 ;; esac
        echo "  ⚠ Allowed values: $(echo "$2" | tr ' ' ',')"
    done
}

wiz_bool_label() { [ "$1" = true ] && echo "yes" || echo "no"; }

wiz_extra_tools() {
    local out=()
    [ "$HAS_CODEX" = true ] && out+=("codex")
    [ "$HAS_DSH" = true ] && out+=("dsh")
    [ "$HAS_CURSOR" = true ] && out+=("cursor")
    [ "$HAS_COPILOT" = true ] && out+=("copilot")
    (IFS=','; echo "${out[*]:-}")
}

wiz_conflict_mode() {
    if [ "$FORCE" = true ]; then echo "overwrite"; elif [ "$INTERACTIVE" = true ]; then echo "ask"; else echo "skip"; fi
}

wiz_cli_found_list() {
    local found=() c
    for c in agy claude codex copilot; do plugin_cli_found "$c" && found+=("$c"); done
    [ ${#found[@]} -eq 0 ] && echo "none" || (IFS=','; echo "${found[*]:-}" | sed 's/,/, /g')
}

wiz_rows() {  # prints key per numbered row
    if [ "$UPDATE_MODE" = true ]; then
        if [ "$LAYOUT_FROM" = "legacy" ]; then
            echo "name stack tools plugins live eval conflict layout"
        else
            echo "name stack tools plugins live eval conflict"
        fi
    else
        echo "name stack tools plugins live eval git"
    fi
}

wiz_selectable() {  # $1 key
    case "$1" in
        name) [ "$UPDATE_MODE" = false ] && [ "$SRC_NAME" != "flag" ] ;;
        stack) [ "$STACK_SOURCE" != "flag" ] ;;
        tools) [ "$SRC_TOOLS" != "flag" ] ;;
        plugins) [ "$SRC_PLUGINS" != "flag" ] ;;
        live) [ "$SRC_LIVE" != "flag" ] ;;
        eval) [ "$SRC_EVAL" != "flag" ] ;;
        git) [ "$SRC_GIT" != "flag" ] ;;
        conflict) [ "$SRC_CONFLICT" != "flag" ] ;;
        layout) [ "$KEEP_LAYOUT_EXPLICIT" = false ] ;;
    esac
}

wiz_render() {
    local i=0 key label value src extra
    echo ""
    printf "  %-3s %-34s %-46s %s\n" "#" "Setting" "Value" "Source"
    printf "  %-3s %-34s %-46s %s\n" "---" "----------------------------------" "----------------------------------------------" "--------"
    for key in $(wiz_rows); do
        i=$((i + 1))
        extra=""
        case "$key" in
            name) label="Project name"; value="$PROJECT_NAME"; src="$SRC_NAME"; [ "$UPDATE_MODE" = true ] && src="manifest" ;;
            stack) label="Stack"; value="$STACK"; src="$STACK_SOURCE" ;;
            tools) label="Extra agent tools"; value="$(wiz_extra_tools)"; [ -z "$value" ] && value="none"; src="$SRC_TOOLS"
                   extra="Antigravity + Claude Code are always on" ;;
            plugins) label="Companion plugins (install now)"; value="${PLUGINS_CSV:-none}"; src="$SRC_PLUGINS"
                     extra="CLIs found on PATH: $(wiz_cli_found_list)" ;;
            live) label="Live verification gate"; value="$(wiz_bool_label "$WITH_LIVE_GATE")"; src="$SRC_LIVE" ;;
            eval) label="Eval integrity lock"; value="$(wiz_bool_label "$WITH_EVAL_INTEGRITY")"; src="$SRC_EVAL" ;;
            git) label="Initialize git"; value="$(wiz_bool_label "$INIT_GIT")"; src="$SRC_GIT" ;;
            conflict) label="Modified managed files"; value="$(wiz_conflict_mode)"; src="$SRC_CONFLICT" ;;
            layout) label="Layout"; src="default"; [ "$KEEP_LAYOUT_EXPLICIT" = true ] && src="flag"
                    if [ "$LAYOUT" = "tidy" ]; then value="legacy root -> tidy .sdlc/ (migrate)"; else value="legacy root (kept)"; fi ;;
        esac
        local num="$i"
        wiz_selectable "$key" || num="($i)"
        printf "  %-3s %-34s %-46s %s\n" "$num" "$label" "$value" "$src"
        [ -n "$extra" ] && printf "  %-3s %-34s %s\n" "" "" "$extra"
    done
    if [ "$UPDATE_MODE" = true ] && [ -n "$MIGRATION_SUMMARY" ]; then
        printf "  %-3s %-34s %s\n" "" "Old Gemini-era files" "$MIGRATION_SUMMARY"
    fi
    echo ""
}

wiz_ask() {  # $1 key
    case "$1" in
        name)
            printf "Project name [%s]: " "$PROJECT_NAME"
            if wiz_read && [ -n "$WIZ_ANS" ]; then PROJECT_NAME="$WIZ_ANS"; SRC_NAME="changed"; fi
            ;;
        stack)
            wiz_choice "Stack" "python typescript go rust generic" "$STACK"
            if [ "$WIZ_VAL" != "$STACK" ]; then STACK="$WIZ_VAL"; STACK_SOURCE="changed"; fi
            ;;
        tools)
            local before t
            before="$(wiz_extra_tools)"
            echo "Extra agent tools (Antigravity + Claude Code are always on):"
            for t in codex dsh cursor copilot; do
                local var cur desc
                case "$t" in
                    codex) var=HAS_CODEX; desc="codex   - OpenAI Codex subagent adapters (.codex/agents/)" ;;
                    dsh) var=HAS_DSH; desc="dsh     - DeepSeek Harness DSH.md" ;;
                    cursor) var=HAS_CURSOR; desc="cursor  - Cursor (reads AGENTS.md natively)" ;;
                    copilot) var=HAS_COPILOT; desc="copilot - GitHub Copilot agent adapters (.github/agents/)" ;;
                esac
                cur="${!var}"
                wiz_yes_no "  $desc" "$cur"
                printf -v "$var" '%s' "$WIZ_BOOL"
            done
            local csv
            csv="$(wiz_extra_tools)"
            parse_tools "$csv"
            if [ "$csv" != "$before" ]; then
                SRC_TOOLS="changed"
                compute_migration_summary
            fi
            ;;
        plugins)
            local before p sel=()
            before="$PLUGINS_CSV"
            echo "Companion plugins to install now (into your user agent profile; CLIs found: $(wiz_cli_found_list)):"
            for p in $ALL_PLUGINS; do
                local cur=false star=""
                plugin_selected "$p" && cur=true
                plugin_recommended "$p" && star=" ★ stack"
                wiz_yes_no "  $(printf '%-20s' "$p") - $(plugin_label "$p" | sed 's/^[^:]*: //')${star}" "$cur"
                [ "$WIZ_BOOL" = true ] && sel+=("$p")
            done
            PLUGINS_CSV="$(IFS=','; echo "${sel[*]:-}")"
            [ "$PLUGINS_CSV" != "$before" ] && SRC_PLUGINS="changed"
            ;;
        live)
            wiz_yes_no "Live verification gate" "$WITH_LIVE_GATE"
            [ "$WIZ_BOOL" != "$WITH_LIVE_GATE" ] && { WITH_LIVE_GATE="$WIZ_BOOL"; SRC_LIVE="changed"; }
            ;;
        eval)
            wiz_yes_no "Eval integrity lock" "$WITH_EVAL_INTEGRITY"
            [ "$WIZ_BOOL" != "$WITH_EVAL_INTEGRITY" ] && { WITH_EVAL_INTEGRITY="$WIZ_BOOL"; SRC_EVAL="changed"; }
            ;;
        git)
            wiz_yes_no "Initialize git" "$INIT_GIT"
            [ "$WIZ_BOOL" != "$INIT_GIT" ] && { INIT_GIT="$WIZ_BOOL"; SRC_GIT="changed"; }
            ;;
        conflict)
            local before_mode
            before_mode="$(wiz_conflict_mode)"
            wiz_choice "Modified managed files" "skip ask overwrite" "$before_mode"
            case "$WIZ_VAL" in
                skip) INTERACTIVE=false; FORCE=false ;;
                ask) INTERACTIVE=true; FORCE=false ;;
                overwrite) INTERACTIVE=false; FORCE=true ;;
            esac
            if [ "$WIZ_VAL" != "$before_mode" ]; then
                SRC_CONFLICT="changed"
                compute_migration_summary
            fi
            ;;
        layout)
            wiz_choice "Layout" "tidy legacy" "$LAYOUT"
            if [ "$WIZ_VAL" != "$LAYOUT" ]; then
                LAYOUT="$WIZ_VAL"
                if [ "$LAYOUT" = "tidy" ]; then MIGRATE_LAYOUT=true; else MIGRATE_LAYOUT=false; fi
                set_layout_paths
                compute_migration_summary
            fi
            ;;
    esac
    return 0
}

compute_migration_summary() {
    [ "$UPDATE_MODE" = true ] || return 0
    local line
    line="$(SDLC_WITH_CI="$WITH_CI" SDLC_MIGRATION_SUMMARY_ONLY=1 run_safe_update "/nonexistent-staging" "$TARGET_DIR_FULL" 2>/dev/null | grep '^MIGRATION_SUMMARY ' | tail -1 || true)"
    MIGRATION_SUMMARY="unavailable (details print during the update)"
    if [ -n "$line" ]; then
        set -- $line
        MIGRATION_SUMMARY="$2 migrate · $3 remove · $4 rewrite · $5 manual merge"
        if [ "$2$3$4$5" = "0000" ]; then
            MIGRATION_SUMMARY="none detected"
        fi
    fi
    return 0
}

shell_quote() {
    printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"
}

print_equivalent_command() {
    local cmd="bootstrap.sh $(shell_quote "$TARGET_DIR")"
    [ "$UPDATE_MODE" = true ] && cmd="$cmd --update"
    if [ "$UPDATE_MODE" = false ]; then
        [ "$PROJECT_NAME" != "$(basename "$TARGET_DIR_FULL")" ] && cmd="$cmd --name=$(shell_quote "$PROJECT_NAME")"
        [ "$INIT_GIT" = false ] && cmd="$cmd --no-git"
    fi
    { [ "$STACK_SOURCE" = "flag" ] || [ "$STACK_SOURCE" = "changed" ]; } && cmd="$cmd --stack=$STACK"
    local extra
    extra="$(wiz_extra_tools)"
    [ -n "$extra" ] && cmd="$cmd --tools=$extra"
    [ -n "$PLUGINS_CSV" ] && cmd="$cmd --install-plugins=$PLUGINS_CSV"
    [ "$WITH_LIVE_GATE" = true ] && cmd="$cmd --with-live-gate"
    [ "$WITH_EVAL_INTEGRITY" = true ] && cmd="$cmd --with-eval-integrity"
    [ "$WITH_CI" = false ] && cmd="$cmd --no-ci"
    [ "$WITH_CI_FLAG" = true ] && cmd="$cmd --with-ci"
    [ "$INTERACTIVE" = true ] && cmd="$cmd --interactive"
    [ "$FORCE" = true ] && [ "$UPDATE_MODE" = true ] && cmd="$cmd --force"
    [ "$DRY_RUN" = true ] && cmd="$cmd --dry-run"
    if [ "$UPDATE_MODE" = true ] && [ "$LAYOUT_FROM" = "legacy" ] && [ "$LAYOUT" = "legacy" ]; then
        cmd="$cmd --keep-layout"
    fi
    echo "Equivalent command (no prompts):"
    echo "  $cmd --yes"
}

run_setup_wizard() {
    [ "$NAME_EXPLICIT" = true ] && SRC_NAME="flag"
    [ "$TOOLS_EXPLICIT" = true ] && SRC_TOOLS="flag"
    [ "$TOOLS_EXPLICIT" = false ] && [ "$UPDATE_MODE" = true ] && SRC_TOOLS="detected"
    [ "$INSTALL_PLUGINS_EXPLICIT" = true ] && SRC_PLUGINS="flag"
    [ "$LIVE_EXPLICIT" = true ] && SRC_LIVE="flag"
    [ "$EVAL_EXPLICIT" = true ] && SRC_EVAL="flag"
    [ "$UPDATE_MODE" = true ] && [ "$LIVE_EXPLICIT" = false ] && SRC_LIVE="current"
    [ "$UPDATE_MODE" = true ] && [ "$EVAL_EXPLICIT" = false ] && SRC_EVAL="current"
    [ "$GIT_EXPLICIT" = true ] && SRC_GIT="flag"
    if [ "$GIT_EXPLICIT" = false ] && [ -d "$TARGET_DIR_FULL/.git" ]; then
        INIT_GIT=false
        SRC_GIT="detected"
    fi
    { [ "$INTERACTIVE" = true ] || [ "$FORCE" = true ]; } && SRC_CONFLICT="flag"
    compute_migration_summary

    if ! wizard_enabled; then
        echo "Non-interactive: using defaults"
        wiz_render
        return 0
    fi

    echo -e "${CYAN}${BOLD}🧭 Setup — review the settings below${RESET}"
    while true; do
        wiz_render
        printf "Proceed? [Y/n] or a number to change it (c = change all): "
        if ! wiz_read; then
            break
        fi
        local ans
        ans="$(echo "$WIZ_ANS" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
        case "$ans" in
            ""|y|yes)
                break
                ;;
            n|no)
                echo "Aborted. No files were written."
                if [ "$TARGET_CREATED" = true ]; then
                    rmdir "$TARGET_DIR_FULL" 2>/dev/null || true
                fi
                exit 0
                ;;
            c)
                local key
                for key in $(wiz_rows); do
                    wiz_selectable "$key" && wiz_ask "$key"
                done
                ;;
            *)
                local idx=0 key picked="" valid=()
                for key in $(wiz_rows); do
                    idx=$((idx + 1))
                    wiz_selectable "$key" && valid+=("$idx")
                    [ "$ans" = "$idx" ] && picked="$key"
                done
                if [ -n "$picked" ] && wiz_selectable "$picked"; then
                    wiz_ask "$picked"
                else
                    echo "  ⚠ Choose one of: ${valid[*]:-none}, c, y, or n."
                fi
                ;;
        esac
    done
    exec 3<&-
}

run_setup_wizard
parse_tools "$(wiz_extra_tools)"
print_equivalent_command

print_banner
echo -e "${BOLD}Target Directory    :${RESET} ${BLUE}$TARGET_DIR_FULL${RESET}"
echo -e "${BOLD}Project Name        :${RESET} ${GREEN}$PROJECT_NAME${RESET}"
echo -e "${BOLD}Tech Stack          :${RESET} ${YELLOW}$STACK${RESET}"
echo -e "${BOLD}Layout              :${RESET} $LAYOUT (${SDLC_SCRIPTS_REL}/)"
echo -e "${BOLD}Enabled Tools       :${RESET} $TOOLS_CSV"
echo -e "${BOLD}Live Receipt Gate   :${RESET} $WITH_LIVE_GATE"
echo -e "${BOLD}Eval Integrity Gate :${RESET} $WITH_EVAL_INTEGRITY"
echo -e "${BOLD}CI Workflow         :${RESET} $WITH_CI"

if [ "$UPDATE_MODE" = true ]; then
    echo -e "${BOLD}Mode                :${RESET} ${CYAN}SAFE UPDATE${RESET} (dry-run=$DRY_RUN, interactive=$INTERACTIVE, force=$FORCE)"
    echo ""
    STAGING_DIR="$(mktemp -d)"
    emit_sdlc_tree "$STAGING_DIR" "true" "true"
    SDLC_WITH_CI="$WITH_CI" run_safe_update "$STAGING_DIR" "$TARGET_DIR_FULL"
    if [ "$DRY_RUN" = false ]; then
        install_companion_plugins
    fi
    exit 0
fi

echo -e "${BOLD}Git Init            :${RESET} $INIT_GIT"
echo ""

emit_sdlc_tree "$TARGET_DIR_FULL" "$FORCE" "false"

cd "$TARGET_DIR_FULL"

# Generate initial docs/INDEX.md and .sdlc/manifest.json
python3 "${SDLC_SCRIPTS_REL}/generate_docs_index.py" --repo "$TARGET_DIR_FULL" >/dev/null
SDLC_WITH_CI="$WITH_CI" write_manifest_file "$TARGET_DIR_FULL"

# Optional Git initialization
if [ "$INIT_GIT" = true ] && [ ! -d ".git" ]; then
    echo -e "${BLUE}🔧 Initializing Git repository...${RESET}"
    git init -q -b main 2>/dev/null || git init -q
    git add -- .
    git commit -q -m "feat: initialize repository with AI-Native SDLC architecture" || true
    INIT_SHA="$(git rev-parse --short HEAD 2>/dev/null || true)"
    if [ -n "$INIT_SHA" ]; then
        python3 - "$INIT_SHA" << 'PY_STAMP'
import pathlib
import sys

p = pathlib.Path("docs/FEATURE-MAP.md")
p.write_text(p.read_text(encoding="utf-8").replace("`0000000`", f"`{sys.argv[1]}`"), encoding="utf-8")
PY_STAMP
        SDLC_WITH_CI="$WITH_CI" write_manifest_file "$TARGET_DIR_FULL"
        git add -- docs/FEATURE-MAP.md .sdlc/manifest.json
        git commit -q -m "chore: stamp docs/FEATURE-MAP.md and manifest against initial commit" || true
    fi
    git config core.hooksPath .githooks
    echo -e "${GREEN}  ✓ Git initialized, initial commits created, and .githooks activated.${RESET}"
fi

echo ""
echo -e "${GREEN}${BOLD}================================================================================${RESET}"
echo -e "${GREEN}${BOLD}✅ AI-Native SDLC Bootstrap Complete!${RESET}"
echo -e "${GREEN}${BOLD}================================================================================${RESET}"
echo ""
echo -e "🚀 Next Steps to start building with your AI coding tool:"
echo -e "  • Rules & triggers:   ${BOLD}AGENTS.md${RESET} (SDLC Trigger Matrix shows which skill/subagent/gate fires per stage)"
echo -e "  • Claude Code:        Run ${CYAN}claude${RESET} and prompt ${CYAN}/intent-capture${RESET} or ${CYAN}/verifier-loop${RESET}"
echo -e "  • Google Antigravity: Open Antigravity and prompt: ${CYAN}\"Use the intent-capture skill\"${RESET}"
[ "$HAS_DSH" = true ] && echo -e "  • DeepSeek Harness:   ${BOLD}DSH.md${RESET} points to ${BOLD}AGENTS.md${RESET}; skills auto-loaded from ${BOLD}.agents/skills/${RESET}"
[ "$HAS_CODEX" = true ] && echo -e "  • OpenAI Codex:       ${BOLD}AGENTS.md${RESET} + ${BOLD}.agents/skills/${RESET}; subagents in ${BOLD}.codex/agents/${RESET}"
[ "$HAS_CURSOR" = true ] && echo -e "  • Cursor:             ${BOLD}AGENTS.md${RESET}, ${BOLD}.agents/skills/${RESET}, and ${BOLD}.claude/agents${RESET} load natively"
[ "$HAS_COPILOT" = true ] && echo -e "  • GitHub Copilot:     ${BOLD}AGENTS.md${RESET} + ${BOLD}.agents/skills/${RESET}; custom agents in ${BOLD}.github/agents/${RESET}"
echo -e "  • Activate Git hooks: Run ${CYAN}make init${RESET}"
echo -e "  • Verify harness:     Run ${CYAN}make verify && make eval${RESET}"
echo -e "  • Safe updates later: Run ${CYAN}make update-sdlc ARGS='--dry-run'${RESET}"
echo ""
print_companion_summary
install_companion_plugins
echo ""
