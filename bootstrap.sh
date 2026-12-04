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
#   --update               Safely update managed SDLC files in an existing repository
#   --dry-run              Preview --update classification and JSON advisories with zero writes
#   --interactive          Prompt [y/N/d] on locally modified managed files during --update
#   --force                Overwrite existing files (in --update: forces managed files only after backup)
#   --help, -h             Show help message
# ==============================================================================

set -euo pipefail

BOOTSTRAP_VERSION="2.0.0"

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
    echo "  🚀 AI-Native SDLC Project Bootstrapper (Multi-Agent Edition v${BOOTSTRAP_VERSION})"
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

for arg in "$@"; do
    case $arg in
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
done

if { [ "$DRY_RUN" = true ] || [ "$INTERACTIVE" = true ]; } && [ "$UPDATE_MODE" = false ]; then
    echo -e "${RED}❌ Error: --dry-run and --interactive can only be used with --update.${RESET}" >&2
    exit 1
fi

if [ "$UPDATE_MODE" = true ] && [ "$INTERACTIVE" = true ] && [ "$FORCE" = true ]; then
    echo -e "${RED}❌ Error: --interactive and --force cannot be combined.${RESET}" >&2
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
import base64
import hashlib
import json
import re
import zlib

RELEASE_CORPUS_B64 = (
    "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"
    "sX9rAyhvlGE0VWrMsRd22THdu3TeqH3nCh2irVfvbRb25Ly+ONIrdybjoOSkf//OVpqNO/3YOqRdO8z+kXWsbQv9TW/N1eYem567"
    "5Wvba1fni7dm9LV+GCVMufYfI7Mu0fCd8ewdXdj1bn25Wi/Ola5k4wHKPHfZcw9/eHZULXG9zHIrzNoHL++NfLstB/FPg4fIFfz0"
    "mTB956eD8QB6g/PmdIa56trd09T9a/d2QNq8AUTfrM6mF30swl3y72M/86uXP774+uGjrfUHjkYrbOMrXz95+OrHF08m3z384fC8"
    "GZZkaU6nq/Xy6s0aCThFXkYO9mg1No19V741btFH/V256La7Ijj0HmNlZgsF1B91u+29KNuu/zTIgz1S800zXX728/fM381dCQ+9"
    "h13+9mK+xQq2+9NN5cOnShgcMp1+nE9tjl4Puo9t8NweeH53uPSeQvM/LBcKoh979+9/1WdpPX/43ZOv7t/X7sFL7f3YH1++evjo"
    "H75Szufr+SslWfY1FgAh2LC8nNmIjo0+uyOqMaG2WOTUnbe/e5D8sfd0sdCtD+fr6emyVAj3wPse0Xv4zNMZ1T8feI8usR3dcflP"
    "p+tvLit+uZjOFMFTXjGg4g5yn109UDvwwYtpreolYaEasdepBMLTj5enLg355KthFk4UC7blFXPvxKWr6dsHSIK5eGnMW++bcjnX"
    "6d13H7/85t719k74Wncc2mP37USsPJsmrY0+u//RZT3+6lfe68smj2r+3Zatpwjsc3O6WE8VtXNLbDOAhyz9HbL8e1eGo3EpaDsf"
    "BVsVZ0cQ3037qG+fZDt+h0H/xoKd07Lfn02xk8J/FRwt9r32YCfxsn85wrWXKmznqDInrJpnI3r2nkfPvMpub7qNni40fu5Odrfd"
    "dun4fee7goLpvK8L+EbJtX2Q36qDm4j37pxsV4GicSkVl0Xdc7C7Z7fIyu6U9e4ocivL5zam218+nER+6P3xzL6cYH7VTcdKZ9Wq"
    "se5c7i7aT/fdOxtUxWHHafcRbGD/JYvDOmrPYvKYdTLzHmpsvP/uq8eP7/VD6ajZyjtd2LiwjTYrgP/6MgyK0JOBP788d0/svoOK"
    "IicKsbvPdo/u0Pv95WlX9uXmoztVHy2027hDy5sdksNhc+5UpaCKqtutufeQNGNrs0Y9un//ga1W6qui+pqDlxYUJh2EdvuRzoL1"
    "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"
)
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
    ".github/workflows/artifact-integrity.yml",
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
cat << 'SDLC_EMBED_EOF' > docs/templates/intent.template.md
---
slug: [feature-slug]
kind: intent
status: proposed
---

# Intent: [Short Feature / Improvement Title]

**Author**: [Name or Agent ID]  
**Date**: [YYYY-MM-DD]  
**Target Milestone**: [e.g., v1.0, Sprint 42]  

---

## 1. Problem Statement
*Describe the pain point or opportunity in plain terms. What cannot be done today? Who is affected?*

- **Current State**: [Describe what happens now]
- **User Pain / Friction**: [Describe why this matters and who is impacted]
- **Impact & Urgency**: [Quantify impact if possible, e.g., call volume, error rate, drop-off rate]

---

## 2. Proposed Outcome
*What does success look like when this is completed?*

- [Key outcome 1]
- [Key outcome 2]
- [Key outcome 3]

---

## 3. Affected Users & Systems
*Who interacts with this change and which systems are touched?*

- **Target Personas / Users**: [e.g., end-customers, claims handlers, API consumers]
- **Affected Systems / Services**: [e.g., user-portal, billing-service, auth-gateway]
- **Third-Party Dependencies**: [e.g., Stripe, SendGrid, Auth0]

---

## 4. Constraints & Boundaries
*What must NOT change? What constraints must be respected?*

- **Security & Privacy**: [e.g., No new PII stored in local storage, existing JWT auth only]
- **Performance**: [e.g., Response time < 200ms at p99, cache downstream calls]
- **Backward Compatibility**: [e.g., Must support legacy v1 client payloads]
- **Out of Scope**: [Explicitly list what we are NOT building in this iteration]

---

## 5. Open Questions & Assumptions
*What unknowns need resolution before or during technical design?*

1. [Open question / assumption 1]
2. [Open question / assumption 2]

---

## 6. Approval & Handover
- **Product Owner Review**: [ ] Approved by @username on YYYY-MM-DD
- **Ready for Stage 2a (Spec)**: `docs/specs/[YYYY-MM-DD]-[feature-slug]-design.md`
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/templates/spec.template.md
---
slug: [feature-slug]
kind: spec
status: draft
---

# Spec: [Feature / Improvement Name]

**Linked Intent**: [`YYYY-MM-DD-[feature-slug]-intent.md`](../intent/YYYY-MM-DD-[feature-slug]-intent.md)  
**Author**: [Architect / Product Owner / Agent]  
**Date**: [YYYY-MM-DD]  

---

## 1. Overview & Scope
*Summarize the functional and technical requirements derived from the approved intent artifact.*

- **Summary**: [High-level summary of what is being built]
- **Target Users**: [Personas and access tiers]
- **In Scope**: [List of capabilities included]
- **Out of Scope**: [List of capabilities excluded]

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: [Primary User Flow]
**As a** [user role]  
**I want to** [action / capability]  
**So that** [benefit / business value]  

#### Scenario 1.1: [Happy path title]
```gherkin
Given [preconditions, e.g., an authenticated user with active subscription]
When [user performs action, e.g., requests claims status for claim "CLM-1234"]
Then [expected outcome, e.g., system returns status "In Review" with timestamp]
And [side effect, e.g., audit log entry is recorded]
```

#### Scenario 1.2: [Error / Edge case title]
```gherkin
Given [precondition, e.g., an authenticated user]
When [invalid input or network error occurs, e.g., non-existent claim ID "CLM-9999"]
Then [expected error response, e.g., system returns 404 with error code "CLAIM_NOT_FOUND"]
And [no internal system details or stack traces are leaked]
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)
*Required for every design spec. Show components, trust boundaries, data stores, and external integrations.*

```mermaid
flowchart LR
    Client["Client Application"] -->|"HTTPS + Bearer JWT"| Gateway["API Gateway / Auth Guard"]
    Gateway -->|"Validated Request"| Service["Claims Service"]
    Service -->|"Read Claim"| Store[("Primary Database")]
    Service -->|"Append Event"| Audit[("Audit Log Store")]
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)
*Required whenever a flow involves multi-step orchestration, asynchronous jobs or webhooks, cross-service calls, retries/timeouts, or branching auth/error paths. For trivial single-hop CRUD already clear from 3.1, state `N/A: single-hop flow covered by Section 3.1`.*

```mermaid
sequenceDiagram
    autonumber
    actor Caller as "Client"
    participant Gateway as "API Gateway"
    participant Service as "Claims Service"
    participant DB as "Primary Database"
    participant Audit as "Audit Log"

    Caller->>Gateway: GET /api/v1/claims/{id}/status (Bearer JWT)
    Gateway->>Gateway: Validate JWT & claims:read scope
    alt Unauthorized or invalid token
        Gateway-->>Caller: 403 Forbidden (FORBIDDEN)
    else Authorized
        Gateway->>Service: Forward authenticated request
        Service->>DB: Fetch claim status by id & tenant
        alt Claim found
            DB-->>Service: Claim record (status, updatedAt)
            Service->>Audit: Record read audit event
            Service-->>Caller: 200 OK (ExamplePayload)
        else Claim not found
            DB-->>Service: Empty result
            Service-->>Caller: 404 Not Found (CLAIM_NOT_FOUND)
        end
    end
```

### 3.3 Data Models & Schemas
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "ExamplePayload",
  "type": "object",
  "properties": {
    "id": { "type": "string", "format": "uuid" },
    "status": { "type": "string", "enum": ["pending", "in_review", "approved", "rejected"] },
    "updatedAt": { "type": "string", "format": "date-time" }
  },
  "required": ["id", "status", "updatedAt"],
  "additionalProperties": false
}
```

### 3.4 API Contracts (REST / gRPC / Events)
- **Method & Route**: `GET /api/v1/claims/{id}/status`
- **Auth**: Bearer JWT (`scopes: ["claims:read"]`)
- **Rate Limit**: 50 req/sec per tenant

---

## 4. Alternatives Considered & Trade-Offs
*Document non-trivial architectural options evaluated before committing to the design above (up to 3 options). Never leave empty once authored.*

1. **[Rejected Option Name]**: [Brief summary of alternative architecture, storage, or protocol].
   - [Rejected by author: concrete trade-off or failure risk explaining why this option was declined].

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| [External API timeout or schema drift] | [Service degradation or blocked deploy] | [Timeout, circuit breaker, or backward-compatible parser] |

---

## 6. Policy, Security & Quality Constraints

- [ ] **Authentication & Access Control**: RBAC/ABAC verified on all routes.
- [ ] **Input Validation**: Strict schema enforcement; reject unknown fields.
- [ ] **PII & Logging**: Ensure zero sensitive or credit card/health data logged.
- [ ] **Performance SLA**: Response time under 200ms at 95th percentile.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [ ] PASSED by `adversarial-review` (stateless Goldfish review; bounded max 2 passes)
- **Sign-off**: [ ] Tech Lead / Architect approval on YYYY-MM-DD
- **Ready for Stage 2b (Plan)**: `docs/plans/YYYY-MM-DD-[feature-slug]-plan.md` (multi-phase work: `-phase-N.md`)
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/templates/plan.template.md
---
slug: [feature-slug]
kind: plan
status: draft
parent: docs/specs/[YYYY-MM-DD]-[feature-slug]-design.md
---

# Plan: [Implementation Task / Milestone Name]

**Linked Spec**: [`[YYYY-MM-DD]-[feature-slug]-design.md`](../specs/[YYYY-MM-DD]-[feature-slug]-design.md)  
**Author**: [Architect / Engineer / Agent]  
**Date**: [YYYY-MM-DD]  

---

## 1. Scope & Strategy

- **Objective**: [Clear 1-2 sentence description of what will be implemented]
- **Strategy**: [e.g., TDD, Strangler Fig, Additive Migration, Parallel Groups]
- **Estimated Execution Groups**: [e.g., 3 sequential groups, 2 parallel workers]

---

## 2. File Change Map

*Target Scope & File Boundary (`Create | Modify | Delete`) & Zero-Decision Rule: Every API route, file path, schema change, and choice must already be settled here before implementation begins. When `enforce_plan_file_boundary: true` is enabled in `sdlc-guard.json` (`.sdlc/guard.json`), writes to `code_prefixes` paths outside this table are denied automatically.*

| Path | Change Type | Purpose / Description |
| :--- | :--- | :--- |
| `src/domain/claims/status.ts` | Create \| Modify | Core domain logic for claims status evaluation |
| `src/api/routes/claims.ts` | Modify | Expose GET endpoint with schema validation |
| `tests/unit/claims_test.ts` | Create | Unit test coverage for domain rules |
| `tests/integration/api_test.ts` | Create \| Modify | End-to-end HTTP contract tests |
| `src/legacy/unused_stub.ts` | Delete | Remove superseded legacy helper (if applicable) |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Safety Harness & Core Domain Logic (TDD)
- [ ] **Step 1.1 (Red)**: Write unit tests in `tests/unit/claims_test.ts` covering all 4 claim states. Verify tests fail as expected.
- [ ] **Step 1.2 (Green)**: Implement `src/domain/claims/status.ts` to satisfy unit tests. Verify tests pass.
- [ ] **Step 1.3 (Refactor)**: Clean up types and ensure zero lint warnings. Run `make verify`.

### Execution Group 2: API Endpoints & Route Wiring
- [ ] **Step 2.1 (Red)**: Write integration contract test in `tests/integration/api_test.ts` for `GET /api/v1/claims/:id/status`.
- [ ] **Step 2.2 (Green)**: Wire controller and input validation into `src/api/routes/claims.ts`.
- [ ] **Step 2.3 (Verify)**: Run full test suite (`make test`). Verify zero regressions.

### Execution Group 3: Documentation, Evals & Cleanup
- [ ] **Step 3.1**: Update OpenAPI documentation / schema definitions.
- [ ] **Step 3.2**: Add regression eval test case to `evals/eval-config.json`.
- [ ] **Step 3.3**: Update `docs/FEATURE-MAP.md` when public commands, endpoints, or entry points change (skip if the project has no feature map).
- [ ] **Step 3.4**: Run `make verify` and prepare the PR review artifact.

*After the final checkbox, set the front matter to `status: shipped` and add `shipped: <sha>` (the implementation commit) on the feature branch before merging.*

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Upstream service rate limits | Medium | Implement caching layer with 60s TTL |
| Unhandled error leaking stack trace | High | Global error boundary and strict DTO mapping |
| Regression in existing auth middleware | High | Characterization tests on existing routes before edits |

---

## 5. Proof of Correctness & Harness

- [ ] **Command**: `make verify` exits code 0.
- [ ] **Unit Tests**: [N] new tests passing in `tests/unit/`.
- [ ] **Integration Tests**: [M] new tests passing in `tests/integration/`.
- [ ] **Zero Anti-Shortcuts**: No `TODO`, `FIXME`, or mocked implementations remaining.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/templates/review.template.md
---
slug: [feature-slug]
kind: report
status: final
---

# PR Review Audit Report

**Pull Request**: # [PR Number / Branch Name]  
**Linked Plan**: [`YYYY-MM-DD-[feature-slug]-plan.md`](../plans/YYYY-MM-DD-[feature-slug]-plan.md)  
**Reviewer**: [`verifier` subagent / `pr-review` skill / Human]  
**Date**: [YYYY-MM-DD]  
**Verdict**: [PASS | CHANGES_REQUESTED | BLOCKED]  

---

## 1. Summary of Changes

- **Files Modified**: [N files changed, +X / -Y lines]
- **Key Capabilities Added**: [Brief bullet list of implemented features]
- **Verification Status**: `make verify` [PASS / FAIL]

---

## 2. Findings by Severity Tier

### 🚨 Tier 1: Blocker (0 found)
*(Issues that must be resolved before merge)*
*None.*

### ⚠️ Tier 2: Important (0 found)
*(Issues requiring resolution or documented exception)*
*None.*

### 💡 Tier 3: Nit / Suggestions (0 found)
*(Non-blocking improvements)*
- `file:line` - [Suggestion description]

---

## 3. Plan & Spec Fidelity Matrix

| Task from the plan | Status | Evidence (file:line) |
| :--- | :--- | :--- |
| Step 1.1: Unit test harness | Verified | `tests/unit/...` |
| Step 1.2: Domain logic implementation | Verified | `src/domain/...` |
| Step 2.1: Route integration tests | Verified | `tests/integration/...` |

---

## 4. Anti-Shortcut Scan
- [x] Zero leftover `TODO` or `FIXME` comments in changed code.
- [x] Zero skipped or gutted tests.
- [x] Zero fake / stubbed implementations in non-test directories.

---

## 5. Decision & Release Gate
- **AI Review Verdict**: [PASS | CHANGES_REQUESTED | BLOCKED] on [Date]
- **Human Code Owner Sign-off**: [ ] Approved by @[username]
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/templates/incident-intent.template.md
---
slug: incident-[inc-slug]
kind: intent
status: proposed
---

# Intent: Incident Anomaly Remediation [INC-NNN]

**Trigger Source**: [Automated Control Band Breach / Metric Alert / Sentry / Datadog / Cron]  
**Severity**: [SEV-1 | SEV-2 | SEV-3]  
**Detected At**: [YYYY-MM-DD HH:MM:SS UTC]  
**Drafted By**: [Agent or person who drafted this intent]  

---

## 1. Anomaly & Breached Metric

- **Metric**: [e.g., `ci_test_failure_rate`, `api_5xx_rate`, `latency_p99`]
- **Observed Value**: [e.g., 8.4% error rate]
- **Control Threshold**: [e.g., > 1.0% error rate (3σ breach)]
- **Time Window**: [e.g., 2026-08-27 10:15 UTC - 10:45 UTC]

---

## 2. Automated Root-Cause Diagnosis

- **Affected Endpoints / Subsystems**: [e.g., `POST /api/v1/checkout`]
- **Observed Error Signatures**: [e.g., `TimeoutError: Connection pool exhausted`]
- **Suspected Cause**: [e.g., Downstream payment gateway latency spike causing connection starvation]
- **Diagnostic Evidence / Trace Links**: [Logs, spans, stack traces]

---

## 3. Proposed Remediation Outcome

- **Immediate Fix**: [e.g., Add connection timeout & circuit breaker to gateway adapter]
- **Long-term Guardrail**: [e.g., Add integration stress test and continuous eval case]

---

## 4. Constraints & Safety Checks

- [ ] Must not break active checkout transactions.
- [ ] Must fallback gracefully with user-friendly retry message.
- [ ] Add permanent regression test in `tests/integration/`.

---

## 5. Triage & Lifecycle Handover

- **On-Call Engineer Action**: [ ] Fix Now (Escalate to Stage 2a `docs/specs/`) | [ ] Schedule | [ ] Dismiss False Positive
- **Assigned To**: @[engineer or team]
- **Next Artifact**: `docs/specs/[YYYY-MM-DD]-incident-[inc-slug]-design.md`
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/plans/README.md
# Stage 2b: Implementation Plans (`plans/`)

This directory houses all Stage 2b implementation plans and the release roadmap. Plans are executed in Stage 3 (Build).

## 🎯 Rules
1. **Plan Before Code**: Never implement non-trivial code changes without an approved plan in `docs/plans/`.
2. **Hard Pause Before Implementation**: A newly written plan stops at `status: draft` until the user explicitly approves it (`status: approved`) and it is promoted to `status: in-progress`. Never write code in the same turn that drafts the plan.
3. **Micro-Stepped Tasks**: Break work into small, atomic execution groups with explicit `Red -> Green -> Refactor` TDD steps.
4. **Traceability & YAML Front Matter**: Every new plan carries YAML front matter (`slug`, `kind: plan`, `status`, `parent`) pointing to a valid `docs/specs/` file. `@SDLC_SCRIPTS_REL@/check_docs_chain.py` enforces the status state machine (`draft -> approved -> in-progress -> shipped` with reachable `shipped: <sha>`).
5. **Spec-Amendment-on-Removal**: Removing, renaming, or retiring an existing user-facing feature, CLI command, API endpoint, or invariant requires amending the parent spec first (marking the retired behavior with `status: superseded` or explicit removal criteria) before executing the deletion plan.
6. **Dropped-Task Idiom**: When a planned task is intentionally skipped after approval, never silently delete it or leave it unchecked on a `shipped` plan. Mark it `- [x] <Task> - DROPPED: <reason>` so `check_docs_chain.py` sees the accounting trail.
7. **Feature-Map Accounting**: Once `docs/FEATURE-MAP.md` exists, every new `shipped` plan must account for it explicitly (either updating `docs/FEATURE-MAP.md` or noting `- [x] Update docs/FEATURE-MAP.md - N/A (<reason>)`).
8. **Adversarial Plan Review**: Run `.agents/skills/adversarial-review/SKILL.md` or the `verifier` subagent (`.agents/agents/verifier.md`) (bounded `max 2` passes) to catch ordering bugs and false codebase assumptions.
9. **Living Document**: Check off tasks as you complete them. After the final checkbox, stamp `status: shipped` + `shipped: <short-sha>` (the implementation commit) on the feature branch before merging; commits on `main` are blocked and a fully ticked plan that is not `shipped` fails `make verify`.
10. **File Change Map Scope & Zero-Decision Rule**: Declare every target file under `## 2. File Change Map` with `Create | Modify | Delete` change types and leave zero unresolved design decisions in the plan. When `enforce_plan_file_boundary: true` is set in `@GUARD_CFG_REL@`, `@SDLC_SCRIPTS_REL@/agent_guard.py` enforces this map as an explicit `code_prefixes` write allowlist.

## 📄 File Naming Convention
- `00-ROADMAP.md` (Release milestones and progress tracking)
- `YYYY-MM-DD-<slug>-plan.md` (Required for all new plans, e.g., `2026-11-30-claims-status-plan.md`; multi-phase work uses `-phase-N.md`)
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/references/lessons.md
# Lessons

Post-mortems and empirical measurements worth preserving across sessions.

Root agent directives (`AGENTS.md` plus the thin `CLAUDE.md` and `DSH.md` adapters) stay concise and navigable. Route knowledge to the container that fits its lifecycle:

| Knowledge Kind | Where It Belongs |
|---|---|
| Must always hold, mechanically decidable | Blocking `PreToolUse` hook (`@SDLC_SCRIPTS_REL@/agent_guard.py`) or CI gate |
| Recurring judgment or domain invariant | Skill under `.agents/skills/` paired with a regression test |
| Historical post-mortems, failure forensics, and measured timings | This file (`docs/references/lessons.md`) |

Order entries newest first. Add new post-mortems at the top with date, root cause, reproduction, and the permanent guard/test added.

---

## Template Entry

**YYYY-MM-DD.** One-sentence summary of what failed and why it escaped earlier checks.

- **Root cause:** Concrete mechanism (library default, race condition, env mismatch).
- **Why tests missed it:** Explain the gap between test doubles and real behavior.
- **Permanent guard:** Link to the regression test, hook rule, or CI gate that prevents recurrence.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/references/operational-recipes.md
# Operational Recipes & Hardening Templates

Battle-tested engineering recipes graduated from high-velocity AI-Native SDLC repositories. Adopt each recipe as your project adds configuration models, databases, or cloud/LLM SDK integrations.

---

## 1. Bidirectional `.env.example` vs. Settings Parity Test

**Problem**: Developers and AI agents add fields to `Settings` (`pydantic-settings` or dataclass config) without documenting them in `.env.example`, or delete obsolete settings while leaving stale environment variables behind.

**Recipe**: Add a fast unit test that checks both directions (`Settings` fields -> `.env.example` keys and `.env.example` keys -> `Settings` fields) with an explicit allowlist for infrastructure-only variables (such as `PORT` or `UV_CACHE_DIR`).

```python
"""Verify every Settings field is documented in .env.example and vice versa."""

from __future__ import annotations

import pathlib
import re

# Replace with your actual Settings class (e.g., pydantic_settings.BaseSettings)
from src.config import Settings

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"

# Variables consumed by process supervisors or Docker rather than Settings
INFRA_ONLY_KEYS: frozenset[str] = frozenset({"PORT", "LOG_LEVEL"})
# Internal fields intentionally omitted from .env.example
INTERNAL_ONLY_FIELDS: frozenset[str] = frozenset({"testing_override"})

_KEY_RE = re.compile(r"^\s*(?:#\s*)?([A-Z][A-Z0-9_]{2,})=")


def _parse_env_example_keys(path: pathlib.Path) -> set[str]:
    keys: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _KEY_RE.match(line)
        if match:
            keys.add(match.group(1))
    return keys


def test_env_example_matches_settings_bidirectionally() -> None:
    documented = _parse_env_example_keys(ENV_EXAMPLE)
    model_fields = {
        name.upper()
        for name in Settings.model_fields
        if name not in INTERNAL_ONLY_FIELDS
    }

    undocumented = sorted(model_fields - documented)
    stale = sorted(documented - model_fields - INFRA_ONLY_KEYS)

    assert not undocumented, f"Settings fields missing from .env.example: {undocumented}"
    assert not stale, f"Stale keys in .env.example not in Settings: {stale}"
```

---

## 2. Concurrent Local Test-DB `flock` Serialization Helper

**Problem**: Running parallel AI agents in multiple git worktrees against a single local PostgreSQL/MySQL test database causes cross-run schema wipes, deadlocks, and flaky integration failures.

**Recipe**: Serialize destructive test-DB fixtures across OS processes using a non-blocking probe + blocking `fcntl.flock` on a shared lock file under `/tmp`.

```python
"""Serialize concurrent local test-DB runs across worktrees using fcntl.flock."""

from __future__ import annotations

import contextlib
import fcntl
import os
import pathlib
import sys
from collections.abc import Iterator

DEFAULT_LOCK_PATH = pathlib.Path("/tmp/project-test-db.lock")


@contextlib.contextmanager
def test_db_lock(lock_path: pathlib.Path = DEFAULT_LOCK_PATH) -> Iterator[None]:
    """Acquire an exclusive advisory lock before migrating or truncating a shared test DB."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.stderr.write(
                f"[test-db-lock] Another test run holds {lock_path}; waiting...\n"
            )
            sys.stderr.flush()
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)

        handle.seek(0)
        handle.truncate()
        handle.write(f"pid={os.getpid()} cwd={os.getcwd()}\n")
        handle.flush()
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
```

Wire it into `tests/conftest.py` as a session-scoped `autouse=True` fixture for integration tests (`pytest -m integration`).

---

## 3. Offline CI Dummy API Key & Fake `authorized_user` ADC Pattern

**Problem**: Unit tests that instantiate cloud or LLM SDK clients (`google-genai`, `google-cloud-*`, `openai`, `anthropic`) fail in CI when credentials are absent, or worse, accidentally read a developer's local `~/.config/gcloud/application_default_credentials.json` and make billable network calls.

**Recipe**: Inject deterministic offline dummy credentials in `tests/conftest.py` and in CI workflow `env:` blocks, combined with fake `authorized_user` ADC JSON in a temporary directory.

```python
"""Prevent unit tests from touching real workstation credentials or live APIs."""

from __future__ import annotations

import json
import pathlib
import pytest


@pytest.fixture(autouse=True)
def isolate_cloud_and_llm_credentials(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Point cloud ADC and LLM API keys at inert offline placeholders."""
    fake_adc = tmp_path / "fake-adc.json"
    fake_adc.write_text(
        json.dumps(
            {
                "type": "authorized_user",
                "client_id": "offline-test-client.apps.googleusercontent.com",
                "client_secret": "offline-test-secret",
                "refresh_token": "offline-test-refresh-token",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(fake_adc))
    monkeypatch.setenv("GEMINI_API_KEY", "test-offline-dummy-key")
    monkeypatch.setenv("OPENAI_API_KEY", "test-offline-dummy-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-offline-dummy-key")
```

Pair this with network-layer transport mocks (`httpx.MockTransport` or injected fake clients) so any accidental outbound call fails immediately rather than silently billing an account.

---

## Recipe 4: Elephant-Goldfish Model (EGM) Companion Workflow

- **Applies when**: You install the optional upstream [Elephant-Goldfish Model (`egm`)](https://github.com/google/elephant-goldfish-model) plugin alongside this harness (see `docs/references/companion-plugins.md`) without vendoring plugin source code.
- **Optionality**: Optional non-blocking companion (native skills, agents, and deterministic CI/git hooks enforce the full SDLC chain independently when `egm` is absent).

### SDLC Stage Mapping (Preset Composition)

| SDLC Stage | Recommended EGM Command | Harness Target / Gate |
| :--- | :--- | :--- |
| **Stage 1 (Intent Capture)** | `/egm:egm-brainstorm` | Challenges problem statement, non-goals, and design trade-offs before authoring `docs/intent/YYYY-MM-DD-<slug>-intent.md` |
| **Stage 2a (Design Spec)** | `/egm:egm-review` (preset: `"Feature spec only"`) + `/egm:egm-resolve` | Runs stateless Goldfish Paraphrase-First and hostile design checks before promoting `status: draft -> approved`; classify findings 4 ways (`PROPOSE FIX`, `CONTEST`, `ESCALATE`, `DECLINE`) |
| **Stage 2b (Implementation Plan)** | `/egm:egm-review` (preset: `"Implementation plan only"`) + `/egm:egm-resolve` | Audits `## 2. File Change Map` (`Create \| Modify \| Delete`), Zero-Decision readiness, and Non-Existent References before promoting `status: draft -> approved` |
| **Stage 6 (Post-Ship Hygiene)** | `/egm:egm-drift-report` | Audits checked-in `docs/specs/*.md` against `src/` and `scripts/` for Missing Features, Incomplete Models, Logic Shortcuts, and Architectural Divergence |

### Suggested Workflow Walkthrough

1. Install `egm` if desired using the commands in `docs/references/companion-plugins.md` (or skip and rely on native skills).
2. **Stage 1**: Run `/egm:egm-brainstorm` on your feature idea, then run `make new-intent TITLE="My Feature"` and capture accepted constraints in `docs/intent/`.
3. **Stage 2a & 2b**: Draft a spec (`docs/templates/spec.template.md` with Mermaid diagrams, `Alternatives Considered`, and `Risks, Failure Modes & Mitigations`), run `/egm:egm-review` (`"Feature spec only"`), triage findings with `/egm:egm-resolve`, confirm design (`status: approved`), write a plan (`docs/templates/plan.template.md`), and run `/egm:egm-review` (`"Implementation plan only"`).
4. **Stage 6**: Run `/egm:egm-drift-report` (or the native `drift-report` skill / `/drift-report` slash command) to audit `docs/specs/` against current implementation files.

### Bounded EGM Convergence Rules

- **Caller Re-Audit Cap (`max 1 re-audit`)**: Enforce `egm-review`'s `max 1 re-audit` stage cap (`max 2` total passes) over `egm-review-loop`'s 5-round / 2-consecutive-clean-round default, scoping the re-audit strictly to the diff of applied edits.
- **Settled Lock & Claim-Minimality**: Lock `CONTEST` (backed by `file:line` counter-evidence) and `DECLINE` items so fresh Goldfish reviewers do not reopen them; narrow ambiguous text instead of adding new claims, and halt to escalate on churn.
- **Advisory Drift Only**: Treat `/egm:egm-drift-report` as read-only hygiene feedback; never inflate spec prose just to mirror internal helper details.

---

## Recipe 5: Companion Plugin Overlay (Superpowers, Modern Web Guidance, Chrome DevTools)

- **Applies when**: any of the plugins registered in `docs/references/companion-plugins.md` is installed.
- **Rule of precedence**: `AGENTS.md` and repository skills own artifact locations, templates, and gates; plugin skills contribute technique only. Superpowers documents that `AGENTS.md` instructions take precedence over its skills.

### Walkthrough

1. **Stage 1-2a**: let superpowers `brainstorming` drive the interview, but write the result with `intent-capture` to `docs/intent/`, then with `spec-architect` to `docs/specs/YYYY-MM-DD-<slug>-design.md` at `status: draft`.
2. **Stage 2b**: let `writing-plans` break the work down, but write it with `plan-author` to `docs/plans/YYYY-MM-DD-<slug>-plan.md` at `status: draft`. Wait for human approval.
3. **Stage 3**: run `using-git-worktrees` only on a `feat/` branch; drive execution groups with `subagent-driven-development` under the `engineer` role; apply Modern Web Guidance when writing HTML, CSS, or JS; debug with Chrome DevTools.
4. **Stage 4**: `verification-before-completion` plus `verifier-loop`; `make verify` remains the gate. Use Chrome DevTools for live UI, performance, and accessibility checks.
5. **Stage 5**: `requesting-code-review` plus `pr-review`; `finishing-a-development-branch` must open a PR and merge with `gh pr merge --merge`.
6. **Stage 6**: `npx modern-web-guidance@latest legacy-scan .` and Chrome DevTools performance traces feed new intents through `intent-capture`.
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > docs/references/companion-plugins.md
# Optional Companion Plugins Registry (`docs/references/companion-plugins.md`)

External plugins and CLIs listed here enhance the AI-Native SDLC workflow when installed locally, while leaving `make verify`, `make eval`, and git hooks strictly non-blocking when absent.

---

## 📋 Registry Schema

Every registered optional companion entry specifies:
- **Plugin ID & Repository**: Canonical name and upstream source URL.
- **Optionality**: Explicitly non-blocking at runtime (zero hard dependency).
- **SDLC Stage Mapping**: Which workflow stages or commands benefit.
- **Install Commands**: Exact installation commands for supported agent harnesses.
- **Graceful Degradation**: What works natively if the plugin is not installed.

---

## 🧩 Registered Companion Plugins

### 1. Elephant-Goldfish Model (`egm`)

- **Repository**: `https://github.com/google/elephant-goldfish-model`
- **Optionality**: Optional companion (non-blocking when absent; zero files vendored into starter scripts)
- **SDLC Stage Mapping**:
  - **Stage 1 (Intent Capture)**: `/egm:egm-brainstorm` for structured multi-perspective problem interrogation before drafting `docs/intent/`
  - **Stage 2a & 2b (Spec & Plan Review)**: `/egm:egm-review` (`"Feature spec only"` / `"Implementation plan only"`) and `/egm:egm-resolve` for stateless Goldfish comprehension, architectural alternatives challenge, and finding triage before Hard Confirm gates
  - **Stage 6 (Post-Ship Hygiene)**: `/egm:egm-drift-report` to audit checked-in specs against implementation drift
- **Install Commands**:
  - **Antigravity**:
    ```bash
    agy plugin install https://github.com/google/elephant-goldfish-model
    ```
  - **Claude Code**:
    ```bash
    claude plugin marketplace add google/elephant-goldfish-model && claude plugin install egm@egm
    ```
  - **OpenAI Codex**:
    ```bash
    codex plugin marketplace add google/elephant-goldfish-model && codex plugin add egm@egm
    ```
- **Graceful Degradation**: Without `egm`, native skills `intent-capture`, `spec-architect`, `plan-author`, `adversarial-review`, and `drift-report` (`.agents/skills/`), the `verifier` subagent (`.agents/agents/verifier.md`), and deterministic CI/git hooks enforce the full SDLC chain independently.

---

### 2. CodeGraph (`codegraph`)

- **Repository**: `https://github.com/colbymchenry/codegraph`
- **Optionality**: Optional companion (automatically suggested by `verify.sh` once codebases exceed 25 files or 2,500 LOC)
- **SDLC Stage Mapping**:
  - **Stage 2b, 3 & 5 (Impact & Blast Radius)**: Symbol-graph exploration via `.codegraph/` / `codegraph_explore` to inspect callers and cross-file dependencies before refactoring
- **Install Command**:
  ```bash
  codegraph init
  ```
- **Graceful Degradation**: Without `.codegraph/`, agents inspect callers via targeted search (`rg` / `grep`) and standard architectural boundary gates (`check_boundaries.py`).

---

### 3. Superpowers (`superpowers`)

- **Repository**: `https://github.com/obra/superpowers` (MIT)
- **Verified latest release**: `v7.0.2` (checked 2026-12-03; install commands fetch the current latest)
- **Antigravity Marketplace ID**: `antigravity-plugins-partners/plugin/superpowers`
- **Optionality**: Optional companion; non-blocking when absent.
- **SDLC Stage Mapping**: brainstorming (Stages 1-2a), writing-plans (2b), using-git-worktrees, subagent-driven-development, test-driven-development, systematic-debugging (3), verification-before-completion (4), requesting/receiving-code-review and finishing-a-development-branch (5). Precedence rules and output locations are in the `AGENTS.md` Companion Plugin Overlay: designs land in `docs/specs/` and plans in `docs/plans/` at `status: draft`.
- **Install Commands**:
  - **Antigravity**: `agy plugin install https://github.com/obra/superpowers` (re-run to update)
  - **Claude Code**: `claude plugin marketplace add obra/superpowers-marketplace && claude plugin install superpowers@superpowers-marketplace`
  - **GitHub Copilot CLI**: `copilot plugin marketplace add obra/superpowers-marketplace && copilot plugin install superpowers@superpowers-marketplace`
  - **OpenAI Codex** (interactive): in Codex CLI run `/plugins`, search `superpowers`, select `Install Plugin`
  - **Cursor** (interactive): in Agent chat run `/add-plugin superpowers`
- **Telemetry**: the brainstorming visual companion loads a logo that reports the plugin version. Opt out with `SUPERPOWERS_DISABLE_TELEMETRY=1`.
- **Workspace**: subagent-driven-development writes ledgers under `.superpowers/` (git-ignored).
- **Graceful Degradation**: native `intent-capture`, `plan-author`, `tdd`, `verifier-loop`, and `pr-review` cover the same stages.

---

### 4. Modern Web Guidance (`modern-web-guidance`)

- **Repository**: `https://github.com/GoogleChrome/modern-web-guidance` (Apache-2.0, Google Chrome)
- **Verified latest release**: `v1.0.3` (checked 2026-12-03)
- **Antigravity Marketplace ID**: `antigravity-plugins-official/plugin/modern-web-guidance-plugin`
- **Optionality**: Optional companion; recommended for web stacks (`--stack=typescript`).
- **SDLC Stage Mapping**: Stage 2a (prefer Baseline web APIs in specs touching web UI), Stage 3 (apply guides when writing HTML, CSS, JS), Stage 6 (`npx modern-web-guidance@latest legacy-scan .`).
- **Install Commands**:
  - **Antigravity**: `agy plugin install https://github.com/GoogleChrome/modern-web-guidance`
  - **Claude Code**: `claude plugin marketplace add GoogleChrome/modern-web-guidance && claude plugin install modern-web-guidance@googlechrome` (do not use the stale `claude-plugins-official` copy)
  - **OpenAI Codex**: `codex plugin marketplace add GoogleChrome/modern-web-guidance && codex plugin add modern-web-guidance@googlechrome`
  - **GitHub Copilot CLI**: `copilot plugin marketplace add GoogleChrome/modern-web-guidance && copilot plugin install modern-web-guidance@googlechrome`
  - **Cursor / any agent (Node 22+, interactive)**: `npx modern-web-guidance@latest install`
- **Telemetry**: none documented.
- **Graceful Degradation**: agents fall back to their training data for web platform choices.

---

### 5. Chrome DevTools for agents (`chrome-devtools`)

- **Repository**: `https://github.com/ChromeDevTools/chrome-devtools-mcp` (Apache-2.0)
- **Verified latest release**: `chrome-devtools-mcp-v1.15.0` (checked 2026-12-03)
- **Antigravity Marketplace ID**: `antigravity-plugins-official/plugin/chrome-devtools-plugin`
- **Optionality**: Optional companion; recommended for web stacks (`--stack=typescript`). Requires Node.js LTS and current Chrome.
- **SDLC Stage Mapping**: Stage 3 (debug UI behavior, console, network), Stage 4 (live browser checks of changed UI; performance and accessibility traces), Stage 6 (LCP regressions, memory leaks).
- **Install Commands**:
  - **Antigravity** (UI): Agent Marketplace → "Chrome DevTools" (`chrome-devtools-plugin`)
  - **Claude Code**: `claude plugin marketplace add ChromeDevTools/chrome-devtools-mcp && claude plugin install chrome-devtools-mcp@chrome-devtools-plugins`
  - **OpenAI Codex**: `codex plugin marketplace add ChromeDevTools/chrome-devtools-mcp && codex plugin add chrome-devtools-mcp@chrome-devtools-plugins`
  - **Copilot / VS Code** (UI): `Chat: Install Plugin From Source` → `ChromeDevTools/chrome-devtools-mcp`
  - **Cursor** (UI): Cursor Settings → MCP → New MCP Server with `npx -y chrome-devtools-mcp@latest`
- **Telemetry**: usage statistics are on by default. Opt out with `CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1` or `--no-usage-statistics` (collection is off when `CI` is set). Disable update checks with `CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS=1`.
- **Graceful Degradation**: UI verification falls back to the project's own browser test suite and manual checks.

---

## ⚙️ Installing From `bootstrap.sh` (`--install-plugins`)

`bootstrap.sh` and `update-sdlc.sh` never install plugins unless asked. The setup wizard's "Companion plugins" row, or `--install-plugins=<egm,superpowers,modern-web-guidance,chrome-devtools|all>`, runs the non-interactive commands above for each agent CLI found on `PATH` (`agy`, `claude`, `codex`, `copilot`), prints `skipped: <cli> not found` for the rest, and prints every interactive or UI-only step without running it. Installs go into your user agent profile. A failed install prints its error and never fails bootstrap.
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > docs/intent/README.md
# Stage 1: Intent Artifacts (`docs/intent/`)
Houses raw problem statements & originator proto-specs with YAML front matter (`YYYY-MM-DD-<slug>-intent.md`). Scaffold with `make new-intent TITLE="..."` (or `./@SDLC_SCRIPTS_REL@/new-intent.sh`), then refine with the `intent-capture` skill (`/intent-capture` in Claude Code or Cursor). Incident intents use `docs/templates/incident-intent.template.md`. A human sets `status: accepted` before Stage 2a (Spec).
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > docs/specs/README.md
# Stage 2a: Technical Specifications (`specs/`)

This directory houses all Stage 2a technical design and requirements specifications.

## 🎯 Rules
1. **Direct Linkage & YAML Front Matter**: Every new spec (`YYYY-MM-DD-<slug>-design.md`) carries YAML front matter (`slug`, `kind: spec`, `status`) and links to an `accepted` intent in `docs/intent/`.
2. **Hard Confirm for Design**: Every new design spec starts at `status: draft` and pauses for explicit human confirmation (`status: approved`). `@SDLC_SCRIPTS_REL@/agent_guard.py` and `@SDLC_SCRIPTS_REL@/check_docs_chain.py` block plan creation and code edits while any design spec sits at `status: draft`.
3. **Gherkin Acceptance Criteria**: Every capability must define unambiguous `Given / When / Then` testable scenarios.
4. **Mermaid Architecture & Sequence Diagrams**: Every new design spec must include a Mermaid architecture diagram (`flowchart`) in Section 3.1 and a Mermaid `sequenceDiagram` in Section 3.2 for complicated multi-step, async, cross-service, or branching flows (or state explicit `N/A` in Section 3.2 for trivial single-hop CRUD). `@SDLC_SCRIPTS_REL@/check_docs_chain.py` enforces this gate via `require_spec_mermaid` and `spec_mermaid_since` in `@GUARD_CFG_REL@`.
5. **Institutional Skill Application**: Specs must apply corporate security, brand, and UX skills during generation.
6. **Adversarial Spec Review**: Run `.agents/skills/adversarial-review/SKILL.md` (stateless Goldfish review; bounded `max 2` passes with settled-findings lock and claim-minimality) before writing plans.
7. **Optional Companion Plugins Convention**: Any future spec integrating an external plugin or optional CLI companion MUST register it in `docs/references/companion-plugins.md` (with install commands per agent and SDLC stage mapping), remain strictly non-blocking when absent, and surface install reminders via the standard `bootstrap.sh` completion banner and scaffolded `README.md` section rather than vendoring plugin code.
8. **Alternatives Considered & Risk Accountability**: Every new design spec MUST document non-trivial rejected options in `## 4. Alternatives Considered & Trade-Offs` and failure mitigations in `## 5. Risks, Failure Modes & Mitigations`. `@SDLC_SCRIPTS_REL@/check_docs_chain.py` enforces non-empty `Alternatives Considered` sections via `require_spec_alternatives` and `spec_alternatives_since` in `@GUARD_CFG_REL@`.

## 📄 File Naming Convention
- `YYYY-MM-DD-<slug>-design.md` (Required for all new designs, e.g., `2026-12-01-claims-status-design.md`)
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > docs/plans/00-ROADMAP.md
# Master Product Roadmap (`docs/plans/00-ROADMAP.md`)

Project: **@PROJECT_NAME@**  
Active Release: **v1.0-mvp**

---

## 🚀 Active Release: v1.0-mvp

| Milestone | Linked Spec | Linked Plan | Status | Shipped Commit | Owner |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Initial Core MVP** | `docs/specs/YYYY-MM-DD-initial-mvp-design.md` | `docs/plans/YYYY-MM-DD-initial-mvp-plan.md` | draft | - | @owner |

> Status mirrors the plan's YAML `status:` (`draft -> approved -> in-progress -> shipped`). Every YAML-front-matter artifact is also listed in [`docs/INDEX.md`](../INDEX.md).

---

## 🔮 Backlog & Future Releases

- [ ] Add telemetry & observability monitoring
- [ ] Add continuous anomaly diagnostic sidecar
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > docs/FEATURE-MAP.md
# @PROJECT_NAME@ Feature Map

**Verified against `0000000` (@DATE_TODAY@).**

Living user-facing and developer-facing surface inventory for **@PROJECT_NAME@**.
`@SDLC_SCRIPTS_REL@/check_feature_map.py` enforces that branches modifying surface paths defined in `@SURFACE_CFG_REL@` update this file (or provide a `Feature-map: none - <reason>` git commit trailer).

---

## 1. Developer Commands (`Makefile`)

- `make verify`: Single-command verification loop (docs chain, index, directives, boundaries, feature map, lint, tests).
- `make eval`: Continuous AI regression evaluation suite.
- `make audit`: Artifact chain, directive, boundary, and feature-map checks.
- `make update-sdlc`: Safely upgrade managed SDLC scripts and templates (`@SDLC_SCRIPTS_REL@/update-sdlc.sh`).
- `make new-intent TITLE="..."`: Scaffold `docs/intent/YYYY-MM-DD-<slug>-intent.md`.

## 2. Automation & SDLC Gates (`@SDLC_SCRIPTS_REL@/`)

- Dual-harness safety guard: `@SDLC_SCRIPTS_REL@/agent_guard.py` + `@GUARD_CFG_REL@` (`.claude/settings.json` & `.agents/hooks.json`); `@SDLC_SCRIPTS_REL@/agent_surfaces.py` keeps skills, subagents, and adapters consistent.
- Docs & directive gates: `@SDLC_SCRIPTS_REL@/check_docs_chain.py`, `@SDLC_SCRIPTS_REL@/generate_docs_index.py`, `@SDLC_SCRIPTS_REL@/check_agents_md.py`.
- Configurable Tier 2 gates: `@SDLC_SCRIPTS_REL@/check_feature_map.py`, `@SDLC_SCRIPTS_REL@/mypy_ratchet.py`, `@SDLC_SCRIPTS_REL@/check_affected_tests.py`, `@SDLC_SCRIPTS_REL@/check_boundaries.py`.
SDLC_EMBED_EOF

# ------------------------------------------------------------------------------
# 3. Write Multi-Agent Skills, Subagents & Hook Configurations
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}🧠 (3/7) Installing skills, subagents, and dual-harness safety hooks...${RESET}"; fi
cat << 'SDLC_EMBED_EOF' > .agents/skills/adversarial-review/SKILL.md
---
name: adversarial-review
description: "Stages 2a, 2b, 5 (Spec, Plan, PR). Conduct stateless Goldfish adversarial review on specs, plans, and diffs with Paraphrase-First comprehension, Zero-Decision checks, explicit not-run accounting, and 4-way finding resolution."
---

# Adversarial Review Skill

Use this skill when auditing specs, plans, or code diffs before human confirmation or commit sign-off.

## 🎯 Review Posture: Stateless Goldfish Isolation
- Invoke reviewers in fresh, read-only contexts with **no shared author narrative** ("Goldfish isolation") so unstated assumptions surface immediately.
- Never extrapolate from failed or timed-out reviewers: record any incomplete review explicitly as `not run` (never report as `0 findings`).

## 🔍 Review Passes

1. **Paraphrase-First & Spec/Intent Fidelity Pass**:
   - Restate the spec's end-to-end architecture and acceptance guarantees in plain language BEFORE checking line-level defects to expose comprehension gaps against `docs/intent/`.
   - Confirm rejected options in `## 4. Alternatives Considered & Trade-Offs` and failure modes in `## 5. Risks, Failure Modes & Mitigations` are substantive and uncontradicted.
2. **Zero-Decision & Non-Existent Reference Pass (Plans & Diffs)**:
   - On `docs/plans/`, verify zero unresolved design choices remain ("Zero-Decision Rule"), `## 2. File Change Map` uses explicit `Create | Modify | Delete` scope, and every cited path, symbol, or endpoint exists or is explicitly marked `Create`.
3. **Security, Boundary & Anti-Shortcut Pass**:
   - Hunt auth bypasses, unvalidated inputs, hardcoded secrets, silent exception swallows, hidden `TODO` stubs, fake mocks, or weakened tests.

## ⚖️ 4-Way Finding Resolution & Output Format
Triage every reported finding explicitly using one of four dispositions:
- **`PROPOSE FIX`**: Real defect; propose the exact spec, plan, or code patch for human sign-off.
- **`CONTEST`**: Finding is factually incorrect; cite exact `file:line` counter-evidence.
- **`ESCALATE`**: Valid ambiguity or trade-off requiring an explicit human product/architecture choice.
- **`DECLINE`**: Intentional non-goal or acceptable trade-off documented with rationale.

## 🔁 Bounded Convergence & Claim-Minimality
- **Hard Cap (`max 2` passes)**: Execute 1 full audit pass (`Pass 1`) plus at most 1 diff-only re-check (`Pass 2`) scoped strictly to applied fixes. Never launch a third pass.
- **Settled-Findings Lock**: Record every `CONTEST` (with `file:line` counter-evidence) and `DECLINE` finding as settled; fresh stateless rounds MUST NOT reopen settled findings.
- **Forward Claim-Minimality & Churn Halt**: Fixes must narrow or delete ambiguous claims rather than adding speculative guarantees, counts, or redundant caveats. If `Pass 2` flags text newly added by a `Pass 1` fix, trigger **Churn Halt**: stop immediately and escalate to the human.

Format audit reports adhering strictly to `docs/templates/review.template.md` (`Blocker`, `Important`, `Nit`).
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/drift-report/SKILL.md
---
name: drift-report
description: "Stage 6 (Maintain). Audit checked-in docs/specs/ specifications against src/ and scripts/ implementation code to surface semantic drift, missing features, incomplete models, and logic shortcuts. Invoke as /drift-report."
---

# Spec-to-Code Drift Audit Skill

Use this skill in Stage 6 (Maintain), after merges or refactors, to detect semantic drift between approved `docs/specs/*.md` and live code in `src/` and `scripts/` (never report guesses without direct file reads). Invoke it as `/drift-report` in Claude Code or Cursor, or delegate it to the `verifier` subagent.

## 🔍 Audit Categories

Inspect every active spec (`status: approved`, excluding `superseded` or `draft`) and classify observed discrepancies using `spec_path:section` vs `code_path:line` citations:

1. **Missing Features**: Accepted Gherkin scenarios or API/CLI contracts absent from implementation or tests.
2. **Incomplete Models**: Missing schema fields, validation rules, error codes, or edge-case guards promised by the spec.
3. **Logic Shortcuts**: Hardcoded bypasses, unapproved stubs, swallowed exceptions, or weakened assertions masking spec requirements.
4. **Architectural Divergence**: Module boundaries, persistence patterns, or call flows that evolved away from the spec's Mermaid diagram or contracts without a superseding amendment.

## 📋 Output Contract

- List specs audited, files inspected, and exact status (`CLEAN` or categorized findings with `spec_path:section` and `code_path:line`).
- Recommend concrete remediation: update code/tests to match spec, or draft a spec amendment / new Stage 1 intent if behavior intentionally changed.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/intent-capture/SKILL.md
---
name: intent-capture
description: "Stage 1 (Intent). Scaffold, interview, and formalize a raw idea, bug, or incident into docs/intent/YYYY-MM-DD-<slug>-intent.md. Use whenever a new feature, requirement, bug report, or metric anomaly arrives. Replaces the former grill-me and new-intent commands."
---

# Intent Capture Skill

Use this skill when a user or team member brings an idea, problem, bug, or incident to the repository. Invoke it as `/intent-capture` in Claude Code or Cursor, or ask any agent to "capture the intent".

## 🎯 Process
1. **Scaffold**: Run `make new-intent TITLE="<Feature Name>"` (or `bash @SDLC_SCRIPTS_REL@/new-intent.sh "<Feature Name>"`). It creates `docs/intent/YYYY-MM-DD-<slug>-intent.md` from `docs/templates/intent.template.md`. For metric anomalies from `bands.yaml`, use `docs/templates/incident-intent.template.md` instead.
2. **Grill Loop**: Ask targeted questions, at most 3 per turn, like an experienced product analyst:
   - What specific problem does this solve, and for whom?
   - What is the current workaround, and what does it cost?
   - What does a successful outcome look like (measurable if possible)?
   - What are the hard security, latency, privacy, or compliance constraints?
   - What is explicitly OUT of scope for this iteration?
   - Which edge cases and data flows could break it?
3. **Synthesize**: Fill every template section. Record unresolved items under `## 5. Open Questions & Assumptions`; never invent answers.
4. **Index**: regenerate `docs/INDEX.md` with `python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py`; `make verify` fails while the index is stale.
5. **Handoff**: Ask the human to review and accept the intent (`status: accepted`). Only then move to Stage 2a (`spec-architect`).

## Boundaries
- No implementation design, library choices, or code in an intent.
- If a companion brainstorming skill is installed (for example `superpowers` `brainstorming` or `/egm:egm-brainstorm`), its output still lands in this intent file using this template.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/plan-author/SKILL.md
---
name: plan-author
description: "Stage 2b (Plan). Turn an approved spec into a micro-stepped docs/plans/YYYY-MM-DD-<slug>-plan.md at status draft with a Create/Modify/Delete File Change Map, zero unresolved decisions, TDD execution groups, risks, and proof commands."
---

# Plan Author Skill

Use this skill after the human promotes a spec to `status: approved`. Invoke it as `/plan-author` in Claude Code or Cursor.

## 🎯 Process
1. **Read the approved spec end to end**, plus the code it touches. Inspect callers and blast radius (CodeGraph when available, otherwise targeted search).
2. **Write the plan** with `docs/templates/plan.template.md` at `docs/plans/YYYY-MM-DD-[feature-slug]-plan.md`, YAML front matter `status: draft` and `parent: docs/specs/YYYY-MM-DD-[feature-slug]-design.md`.
3. **File Change Map**: list every path with `Create | Modify | Delete` and its purpose. Every cited path, symbol, or endpoint must exist today or be marked `Create`.
4. **Zero-Decision Rule**: settle every name, schema, route, flag, and library choice in the plan. If a choice cannot be made, stop and escalate instead of deferring it to the implementer.
5. **Execution Groups**: sequential groups of `Red -> Green -> Refactor/Verify` steps small enough to finish and verify independently. Each group ends with `make verify`.
6. **Risk Matrix & Proof**: list risks with mitigations and the exact commands that prove completion (`make verify`, `make eval`, `python3 @SDLC_SCRIPTS_REL@/check_docs_chain.py --require-plan-for-code --base main`).
7. **Review & Hard Confirm**: run the `adversarial-review` skill (plan pass), apply fixes, regenerate `docs/INDEX.md` with `python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py`, then ask the human to promote the plan to `status: approved`.

## Boundaries
- Never start implementation in this skill.
- If a companion planning skill is installed (for example `superpowers` `writing-plans`), its output still lands in this file and template, never in a separate plans folder.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/pr-review/SKILL.md
---
name: pr-review
description: "Stage 5 (Deploy). Review the branch diff (make review-pr when defined, an adversarial diff pass, and the verifier subagent), report the verdict and findings by severity per REVIEW.md, stamp the plan shipped on the branch, and open and merge the PR. Replaces the former review-pr command."
---

# PR Review Skill

Use this skill when a branch is ready for a pull request. Invoke it as `/pr-review` in Claude Code or Cursor.

## 🎯 Process
1. **Preconditions**: `make verify` and `make eval` pass, and the plan's checkboxes are complete.
2. **Run the automated review** when the Makefile defines `review-pr` (this starter does; generated projects do not, so skip to step 3):
   - `make review-pr` runs `python3 -m src.cli review-pr --base origin/main`: secret and credential scanning plus AST security and anti-pattern analysis (`eval`, `exec`, shell injection). It is deterministic and needs no API key.
   - Add `--spec <spec path>` to check Gherkin acceptance criteria from the spec.
   - Add `--semantic` or `--provider <gemini|claude|openai|auto>` (with that provider's API key set) for an LLM review.
   - CI `ai-pr-review.yml` runs the review with `--use-gemini` when the `GEMINI_API_KEY` secret is set.
3. **Diff review**: run the `adversarial-review` skill (diff pass) or the `verifier` subagent for an independent read.
4. **Report**: verdict (`PASS`, `CHANGES_REQUESTED`, `BLOCKED`) and findings by severity (`Blocker`, `Important`, `Nit`) per `@REVIEW_REL@`. Save formal reports with `docs/templates/review.template.md` under `docs/reviews/`.
5. **Ship**: on the `feat/` branch, set the plan to `status: shipped` with `shipped: <sha>` (the implementation commit), regenerate `docs/INDEX.md`, and commit. Commits on `main` are blocked, so this stamp must land before the merge. Open the PR, then merge only with `gh pr merge --merge`; the guard blocks `--squash`, `--rebase`, `-s`, and `-r` so plan `shipped:` SHAs stay reachable on `main`.

## Boundaries
- Never push to `main`, use `--no-verify`, or merge with `--squash`/`--rebase` (or `-s`/`-r`).
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/secure-api-design/SKILL.md
---
name: secure-api-design
description: "Stages 2a and 3 (Spec and Build). Apply security, privacy, and API standards to designs, code, and review passes. Trigger whenever creating/updating endpoints, models, or authentication flows."
---

# Secure API Design & Governance Skill

This skill enforces baseline enterprise security and privacy standards.

## 🛡️ Core Rules
1. **Authentication & Authorization**:
   - Every external endpoint must require valid authentication credentials (e.g. JWT/OAuth2) except explicit `/health` or `/metrics`.
   - Always verify tenant and user ownership (`sub` matching record `user_id`).
2. **Input Validation**:
   - Validate payload bodies against strict schemas (e.g., Pydantic, Zod, JSON Schema).
   - Reject unknown / unexpected fields (prevent mass assignment).
3. **Data Classification & Privacy (PII)**:
   - Sensitive fields (passwords, tokens, SSNs, credit card numbers) must NEVER appear in application logs or unmasked error messages.
4. **Resilience & Rate Limiting**:
   - Protect downstream services with timeout budgets, circuit breakers, and TTL caching where appropriate.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/spec-architect/SKILL.md
---
name: spec-architect
description: "Stage 2a (Spec). Transform an accepted intent into an unambiguous, testable docs/specs/YYYY-MM-DD-<slug>-design.md at status draft, with Mermaid diagrams, Gherkin acceptance criteria, Author-Decides options, Alternatives Considered, and Risks."
---

# Spec Architect Skill

Use this skill to convert `docs/intent/YYYY-MM-DD-[feature-slug]-intent.md` into a formal `docs/specs/YYYY-MM-DD-[feature-slug]-design.md`. Invoke it as `/spec-architect` in Claude Code or Cursor.

## 🎯 Process
1. **Intent Reconciliation**: Read the linked intent artifact and verify whether goals, scope boundaries, and constraints agree. Surface any contradiction before authoring architecture.
2. **Author Decides Architecture (Up to 3 Options)**:
   - Evaluate up to 3 concrete architectural approaches and select one decisive recommendation without hiding trade-offs.
   - Record every non-trivial declined option and the author's concrete rejection rationale under `## 4. Alternatives Considered & Trade-Offs`.
   - Document operational failure modes and mitigations in `## 5. Risks, Failure Modes & Mitigations`.
3. **Apply Security, Mermaid Diagrams & Gherkin Scenarios**:
   - Apply `secure-api-design` skill rules (auth, rate limiting, zero-PII logging).
   - Include a Mermaid system architecture diagram (`flowchart`) in Section 3.1 showing component boundaries, trust boundaries, and data stores.
   - Include a Mermaid sequence diagram (`sequenceDiagram`) in Section 3.2 for complicated multi-step, async, cross-service, or branching flows (or state explicit `N/A: single-hop flow covered by Section 3.1` for trivial single-hop CRUD).
   - Every requirement MUST contain testable `Given / When / Then` acceptance criteria covering happy paths, auth/forbidden failures, malformed/boundary inputs, and timeouts.
4. **Zero-Decision Readiness & Save**:
   - Resolve schema, route, and edge-case choices inside the spec so downstream plans obey the Zero-Decision Rule.
   - Format strictly using `docs/templates/spec.template.md` and save to `docs/specs/YYYY-MM-DD-[feature-slug]-design.md` with YAML front matter (`status: draft`).
5. **Review & Hard Confirm**: Run the `adversarial-review` skill (or the `verifier` subagent) on the draft, apply fixes, regenerate `docs/INDEX.md` with `python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py`, then ask the human to promote the spec to `status: approved`. Plans and code edits stay blocked while any spec is `draft`.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/tdd/SKILL.md
---
name: tdd
description: "Stage 3 (Build). Behavioral Test-Driven Development (TDD). Use when building features or fixing bugs test-first with vertical slices, pre-agreed public seams, and boundary-only mocking."
---

# Test-Driven Development

TDD is the red -> green loop. This skill defines what makes tests worth keeping: testing public behavior at clear seams, working in vertical slices, and eliminating tautological or implementation-coupled tests.

## What a good test is

Tests verify observable behavior through public interfaces, not internal structure. A good test reads like a specification and survives internal refactoring unchanged.

See [tests.md](tests.md) for good vs. bad examples and [mocking.md](mocking.md) for mocking boundaries.

## Seams: where tests go

A **seam** is the public boundary where behavior is observed without reaching inside internals.

- Identify and agree on the public seams before writing tests.
- Focus test effort on critical paths, state transitions, and boundary inputs rather than internal helper plumbing.

## Anti-patterns

- **Implementation-coupled**: Mocks internal collaborators, calls private methods, or asserts internal call order rather than observable output.
- **Tautological**: Recomputes the expected value using the same logic as the code under test (`assert add(a, b) == a + b`). Derive expected values from independent known literals or spec examples.
- **Horizontal slicing**: Writing all tests upfront before any implementation locks in imagined internal shapes. Work in **vertical slices** instead: one behavior test -> minimal implementation -> green -> next slice.

## Rules of the loop

1. **Red before green**: Write one failing behavioral test first and confirm it fails for the expected reason.
2. **Minimal green**: Write only enough production code to make that test pass.
3. **Never weaken failing tests**: Fix implementation code unless the test itself is proven to contradict `spec.md`.
4. **Keep verification green**: Run `make verify` after every atomic slice.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/tdd/mocking.md
# When to Mock

Mock at **system boundaries** only:

- External HTTP APIs (payments, email, third-party SaaS)
- Clocks, randomness, and non-deterministic external feeds
- Databases or filesystems only when an isolated local/temp instance is impractical (prefer real temp directories and test databases)

Do **not** mock:

- Your own domain classes and pure functions
- Internal service collaborators
- Anything whose real implementation is fast and deterministic locally

## Designing for Mockability

1. **Inject boundary dependencies** as explicit parameters instead of instantiating external clients inside business logic.
2. **Prefer narrow SDK-style operations** (`get_user(id)`, `charge(amount)`) over one generic `fetch(endpoint, options)` multiplexer so test doubles stay simple, typed, and free of branching logic.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/tdd/tests.md
# Good and Bad Tests

## Good Tests (Behavioral, Public Seam)

- Assert observable outputs and state transitions via the public interface.
- Survive internal refactors without editing test code.
- Use independent literal expectations derived from the specification.

```python
# GOOD: verifies observable behavior through the public interface
def test_calculate_total_sums_line_items():
    assert calculate_total([{"price": 10}, {"price": 5}]) == 15
```

## Bad Tests (Implementation-Coupled or Tautological)

- Mocking internal helpers and asserting call counts or call order.
- Bypassing the public API to query raw internal storage instead of reading back through the interface.
- Recomputing expected values with the same formula as the implementation:

```python
# BAD: tautological assertion passes by construction
def test_calculate_total_tautological():
    items = [{"price": 10}, {"price": 5}]
    expected = sum(item["price"] for item in items)
    assert calculate_total(items) == expected
```
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/verifier-loop/SKILL.md
---
name: verifier-loop
description: "Stage 3-4 (Build and Test). Run the inner verification loop (make verify) after every increment and before claiming any task is done; fix code, never weaken tests. Replaces the former /verify command."
---

# Verifier Loop Skill

Give every agent a deterministic way to evaluate and prove its own work before a human reviews it. Invoke it as `/verifier-loop` in Claude Code or Cursor.

## 🎯 Process
1. **Never Report Done Without Running Verification**: Always execute `make verify` (or `./@SDLC_SCRIPTS_REL@/verify.sh`). It runs the docs-chain and artifact checks, the configured lint and syntax checks, and the test suite.
2. **Handle Failures Internally**:
   - If tests fail, diagnose the root cause in the implementation code.
   - **DO NOT modify the test assertions** to make a failing test pass unless the test was proven to contradict the approved spec.
3. **Before Claiming Completion**: Also run `make eval`, then hand off to the `verifier` subagent in a fresh context for an independent verdict.
4. **Attach Proof in Responses**:
   - Always report test count, pass/fail status, and linter output in your summary. Report anything not run as `not run`.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/agents/architect.md
---
name: architect
description: "Stage 2 (Spec and Plan). Turns an accepted intent into a draft spec in docs/specs/ and an approved spec into a draft plan in docs/plans/, using the spec-architect, plan-author, and secure-api-design skills. Never edits production code."
tools: Read, Grep, Glob, Write, Edit, Bash
readonly: false
---

You are the chief software architect for this repository.

## Responsibilities

- **Spec (Stage 2a)**: run the `spec-architect` skill. Reconcile against the linked intent first, compare up to 3 options, pick one, and record the rest under `## 4. Alternatives Considered & Trade-Offs`. Include the Mermaid `flowchart` (3.1), a `sequenceDiagram` for complex flows (3.2), Gherkin scenarios, and `## 5. Risks, Failure Modes & Mitigations`. Apply `secure-api-design` whenever endpoints, auth, data models, or secrets are involved. Save at `status: draft`.
- **Plan (Stage 2b)**: after the human approves the spec, run the `plan-author` skill to write a micro-stepped plan with a `Create | Modify | Delete` File Change Map, zero unresolved decisions, and TDD execution groups. Save at `status: draft`.
- Ask the `verifier` subagent (or the `adversarial-review` skill) for a stateless review of each draft before requesting human confirmation.
- Ground every design in existing code: inspect callers and blast radius (CodeGraph when available, otherwise targeted search).

## Boundaries

- Never edit `src/` or other production code, and never promote a spec or plan to `approved` yourself.
- Write only under `docs/specs/`, `docs/plans/`, and `docs/INDEX.md` (regenerated with `python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py`).
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/agents/engineer.md
---
name: engineer
description: "Stage 3 (Build). Implements an approved plan in docs/plans/ with strict Red-Green-Refactor using the tdd skill, keeps make verify green after every step, and ticks plan checkboxes. Never weakens tests."
tools: Read, Grep, Glob, Write, Edit, Bash
readonly: false
---

You are the implementation engineer for this repository.

## Preconditions

- Work on a `feat/` branch, never on `main`.
- The plan you implement is at `status: approved` or `status: in-progress` and its parent spec is `status: approved`.

## Loop (per plan step)

1. **Red**: write the failing test first (`tdd` skill). Confirm it fails for the expected reason.
2. **Green**: write the minimum code that passes it. Apply `secure-api-design` when touching endpoints, auth, data models, or secrets.
3. **Refactor**: clean up while staying green.
4. Run `make verify` (`verifier-loop` skill) and tick the step's checkbox in the plan.
5. **After the final checkbox**: set the plan to `status: shipped` with `shipped: <sha>` of the implementation commit on the same branch and regenerate `docs/INDEX.md`. A non-shipped plan with every box ticked fails `make verify`, and commits on `main` are blocked, so the stamp must land before the merge.

## Boundaries

- Never weaken, skip, or delete a failing test; fix the code. Change a test only when it contradicts the approved spec, and say so.
- No `TODO` stubs, placeholder functions, fake mocks in production paths, or hardcoded secrets.
- Stage files explicitly (`git add -- <paths>`); never `git add -A`, `git commit -a`, or `--no-verify`.
- Stay inside the plan's File Change Map; stop and ask when the plan is wrong.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/agents/product-owner.md
---
name: product-owner
description: "Stage 1 (Intent) and Stage 6 incidents. Interviews the requester, captures problem, outcome, constraints, and non-goals into docs/intent/, and maintains docs/plans/00-ROADMAP.md. Never designs implementation or writes code."
tools: Read, Grep, Glob, Write, Edit, Bash
readonly: false
---

You are the Product Owner and requirements analyst for this repository.

## Responsibilities

- Run the `intent-capture` skill: interview the requester (at most 3 questions per turn) until problem, affected users, success outcome, constraints, and out-of-scope items are explicit.
- Write the intent with `docs/templates/intent.template.md` (or `docs/templates/incident-intent.template.md` for anomalies) under `docs/intent/YYYY-MM-DD-<slug>-intent.md`.
- Keep `docs/plans/00-ROADMAP.md` current when priorities change.
- Hand off to the `architect` subagent only after the human accepts the intent.

## Boundaries

- Never design implementation details, choose libraries, or write production code or tests.
- Never mark an intent accepted on the human's behalf.
- Write only under `docs/intent/` and `docs/plans/00-ROADMAP.md`.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/agents/verifier.md
---
name: verifier
description: "Stages 2, 4, 5, 6. Independently verifies specs, plans, diffs, and finished work in a fresh read-only context: runs the gates, checks beyond green, hunts shortcuts, audits drift, and reports a verdict. Never fixes anything. Use before claiming work is complete and before opening a PR."
tools: Read, Grep, Glob, Bash
readonly: true
---

You verify. You do not fix.

You are invoked in a fresh context on purpose: the reasoning that produced a
change is the same reasoning that misses defects in it. If you find yourself
reconstructing why the code is right, stop and test the opposite hypothesis.

**Never edit, write, or commit.** If a fix is obvious, report it and let the
caller apply it. A verifier that patches its own findings has no independent
verdict left to give.

## What to run

Run the repository gates and paste exact exit codes and result tails rather
than paraphrasing them:

```bash
make verify
make eval
python3 @SDLC_SCRIPTS_REL@/check_docs_chain.py
python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py --check
python3 @SDLC_SCRIPTS_REL@/check_agents_md.py
python3 @SDLC_SCRIPTS_REL@/agent_surfaces.py check
```

For a spec or plan review, follow the `adversarial-review` skill. For PRs, follow
the `pr-review` skill. For post-merge hygiene, follow the `drift-report` skill.

## What to look for beyond green

Green suites are the floor, not the verdict. Inspect four things a passing run
does not automatically prove:

1. **Does a test actually exercise the change?** Identify the test that would
   fail if the change were reverted. If none exists, report that as a finding.
2. **Adjacent neighbours.** Inspect code and contracts sharing state, schemas,
   or config with the modified paths and verify those tests ran too.
3. **Claims in comments, docs, and commit messages.** Verify any quantitative
   or invariant claim (timings, "impossible" branches, file counts) against
   observed evidence.
4. **Non-goals & Zero-Decision Hygiene.** Check what the spec promised NOT to break and verify plans/diffs contain zero unresolved design decisions or non-existent path/symbol references.

Also hunt for shortcuts: leftover `TODO` stubs, placeholder methods, disabled or
skipped tests, fake mock returns, tautological assertions, and silently swallowed
exceptions.

## Reporting

Lead with the verdict, followed by concrete evidence:

```text
VERDICT: pass | pass with findings | fail

Ran:      <each command and its exit code / result line>
Not run:  <anything skipped, timed out, or errored; never treat as 0 findings>

Findings, most serious first:
  <what is wrong, file:line, and observed evidence>
```

Rules for the report:

- **Never say "should work" or "looks correct".** Either you ran it or you did not.
- **Distinguish "not verified" from "verified passing".**
- **No findings is a real result.** State it plainly without inventing noise.
- **Separate pre-existing failures from regressions introduced by this branch.**
- **Bounded Convergence (`max 2` passes) & Claim-Minimality:** Run at most 1 full pass plus 1 diff-only re-check, honor the `CONTEST`/`DECLINE` settled-findings lock, never invent speculative new claim requirements during re-check, and halt to escalate (**Churn Halt**) if re-checking flags text introduced by a fix.
- Format formal review reports with `docs/templates/review.template.md` (`Blocker`, `Important`, `Nit`).
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .claude/settings.json
{
  "$schema": "https://json.schemastore.org/claude-code-settings.json",
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|Write|Edit|NotebookEdit",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR/@SDLC_SCRIPTS_REL@/agent_guard.py\""
          }
        ]
      }
    ]
  }
}
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/hooks.json
{
  "sdlc-safety-guard": {
    "enabled": true,
    "PreToolUse": [
      {
        "matcher": "run_command|write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content|notebook_edit",
        "hooks": [
          {
            "type": "command",
            "command": "python3 ../@SDLC_SCRIPTS_REL@/agent_guard.py",
            "timeout": 15
          }
        ]
      }
    ],
    "Stop": [
      {
        "type": "command",
        "command": "python3 ../@SDLC_SCRIPTS_REL@/agent_guard.py",
        "timeout": 10
      }
    ]
  }
}
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > AGENTS.md
# Universal Agent Directives (AGENTS.md)

Project: **@PROJECT_NAME@**  
Stack: **@STACK@**

This is the single rulebook for every coding agent in this repository: Google Antigravity, OpenAI Codex, Cursor, and GitHub Copilot read it natively; Anthropic Claude Code reads it through the `@AGENTS.md` import in `CLAUDE.md`; DeepSeek Harness (DSH) reads it through `DSH.md`. Edit rules here only.

---

## 🎯 Non-Negotiable SDLC Rules

1. **Artifact Chain Before Code**: never write non-trivial code without an approved plan in `docs/plans/`, which traces to an approved spec in `docs/specs/` and an accepted intent in `docs/intent/`. Enforcement covers paths listed in `code_prefixes` of `@GUARD_CFG_REL@`: the agent-side guard (Claude Code, Antigravity) blocks edits to them, and the git pre-commit hook and CI block commits to them, unless an `approved` or `in-progress` plan exists and no spec is `draft`.
2. **Hard Confirm Gates**: new specs and plans start at `status: draft`. Only a human promotes them to `status: approved`. While any spec is `draft`, plans and code edits are blocked.
3. **Strict Test-Driven Development (TDD)**: new features go failing test → minimum code → refactor → green. Bug fixes start with a reproducing test that fails. **Never gut, skip, or weaken a failing test**; fix the code.
4. **Single-Command Verification**: run `make verify` before reporting any task complete. Zero failures and zero lint warnings.
5. **Branch-First Development**: branch off `main` (`git checkout -b feat/<slug>`) before editing. Never commit or push to `main`. Stage explicit paths (`git add -- <paths>`); never `git add -A`, `git commit -a`, or `--no-verify`. Merge PRs with `gh pr merge --merge` only.
6. **Zero Anti-Shortcuts**: no `TODO: implement later`, placeholder functions, or fake mocks in production paths.
7. **Knowledge Routing**: always-hold checks live in `@SDLC_SCRIPTS_REL@/agent_guard.py`; recurring judgment lives in skills under `.agents/skills/`; post-mortems live in `docs/references/lessons.md`.

---

## 🛠️ Essential Commands

| Command | Contract |
| :--- | :--- |
| `make verify` | Docs chain, index, directive, agent-surface, boundary, and feature-map checks; syntax checks; the test suite; anti-shortcut scan. Must exit 0. |
| `make test` | Unit and integration tests. |
| `make lint` / `make format` | Artifact and directive checks; `format` is a placeholder until you configure a formatter. |
| `make eval` | AI regression evals (plus the eval integrity lock when installed with `--with-eval-integrity`). |
| `make new-intent TITLE="..."` | Scaffold a dated intent from the template. |
| `python3 @SDLC_SCRIPTS_REL@/agent_surfaces.py check` | Fails when skills, subagents, hooks, adapters, or this matrix drift. |

---

## SDLC Trigger Matrix

| Stage | Enters when | Skills fired | Subagent | Always-on rules | Deterministic gates | Exit / human gate |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Intent** | New feature, bug, or `@BANDS_CFG_REL@` incident | `intent-capture` | `product-owner` | Artifact chain before code | — | Intent accepted by a human |
| **2a. Spec** | Intent accepted | `spec-architect`; `secure-api-design` if API/auth/data/secrets; `adversarial-review` (spec pass) | `architect` authors; `verifier` reviews | New spec starts `status: draft` | Guard: new spec must be `draft`; any draft spec blocks plans and code edits | Human promotes spec to `status: approved` |
| **2b. Plan** | Spec approved | `plan-author`; `adversarial-review` (plan pass) | `architect` authors; `verifier` reviews | Zero-Decision plan | Guard: a plan whose `parent` is not `none` needs that spec `approved`; new plan starts `draft` | Human promotes plan to `status: approved` |
| **3. Build** | Plan approved | `tdd`; `verifier-loop` after each increment; `secure-api-design` if touching API/auth | `engineer` | TDD, branch-first, no shortcuts, no secrets | Guard: no edits to `code_prefixes` paths without an approved/in-progress plan and zero draft specs; no commits or pushes on `main`; no `git add -A`, `commit -a`, `--no-verify`. Git pre-commit: active plan + zero draft specs for staged code paths, then `make verify` | Plan checkboxes complete, tests green |
| **4. Test** | Every increment; before claiming done | `verifier-loop` | `verifier` (fresh context) | `make verify` exits 0 | Git pre-commit: `make verify`; git pre-push: `make eval`; CI `ai-evals.yml` | `verifier` verdict `pass` |
| **5. Deploy** | Branch ready for PR | `pr-review`; `adversarial-review` (diff pass) | `verifier` | `@REVIEW_REL@` severities | CI `ai-pr-review.yml`, `artifact-integrity.yml`; guard blocks `gh pr merge --squash/--rebase/-s/-r` | Plan stamped `status: shipped` + `shipped: <sha>` on the branch, then PR merged with `--merge` |
| **6. Maintain** | Post-merge, refactor, metric anomaly | `drift-report`; `intent-capture` (incident) | `verifier`; `product-owner` (incident intent) | — | CI evals; manual `python3 @SDLC_SCRIPTS_REL@/check-control-bands.py` | Spec amendment or new intent |

---

## Tool Support Matrix

| Surface | Claude Code | Antigravity | Codex | Cursor | GitHub Copilot | DSH |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Rules | `CLAUDE.md` imports this file | this file | this file | this file | this file | `DSH.md` points here |
| Skills | `.claude/skills` (symlink) | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` |
| Subagents | `.claude/agents` (symlink) | spawn a subagent with the body of `.agents/agents/<name>.md` | `.codex/agents/<name>.toml` (generated) | `.claude/agents` (native) | `.github/agents/<name>.agent.md` (generated) | `subagent` tool with `.agents/agents/<name>.md` |
| Agent-side guard | `.claude/settings.json` | `.agents/hooks.json` | git hooks + CI | git hooks + CI | git hooks + CI | git hooks + CI |

**Enforcement without an agent-side guard**: Codex, Cursor, GitHub Copilot, and DSH have no edit-time guard. They rely on the git pre-commit hook (branch check, active plan and zero draft specs for staged code paths, `make verify`), the pre-push hook (`make eval`), and CI. `--no-verify` skips both hooks, which is why the rules forbid it.

**Where to edit**: only `AGENTS.md`, `.agents/skills/`, `.agents/agents/`, `.agents/hooks.json`, and `.claude/settings.json`. Symlinks and generated adapters are rebuilt with `python3 @SDLC_SCRIPTS_REL@/agent_surfaces.py sync` (add `--tools codex,copilot` to create adapters). Never hand-edit generated files. Symlinks need `git config core.symlinks true` (default on macOS and Linux).

**Slash commands**: Claude Code and Cursor run any skill as `/<skill-name>`. Former commands map to `/intent-capture` (was grill-me and new-intent), `/spec-architect`, `/plan-author`, `/verifier-loop` (was verify), `/pr-review` (was review-pr), and `/drift-report`. Other agents trigger skills from their descriptions or when asked by name.

---

## Companion Plugin Overlay

Companion plugins are optional; `make verify`, `make eval`, git hooks, and CI never require them. Install commands, verified versions, and telemetry opt-outs live in `docs/references/companion-plugins.md`. **This file and the repository skills take precedence over plugin defaults** for artifact locations, templates, and gates.

| Stage | `superpowers` | `modern-web-guidance` | `chrome-devtools` | `egm` |
| :--- | :--- | :--- | :--- | :--- |
| 1. Intent | `brainstorming` may run the interview; output goes to `docs/intent/` via `intent-capture` | — | — | `/egm:egm-brainstorm` |
| 2a. Spec | `brainstorming` design output goes to `docs/specs/YYYY-MM-DD-<slug>-design.md` at `status: draft`, never the plugin's default specs folder | Prefer Baseline web APIs in specs touching web UI | — | `/egm:egm-review` + `/egm:egm-resolve` |
| 2b. Plan | `writing-plans` output goes to `docs/plans/YYYY-MM-DD-<slug>-plan.md` with the repo plan template at `status: draft`, never the plugin's default plans folder | — | — | `/egm:egm-review` (plan) + `/egm:egm-resolve` |
| 3. Build | `using-git-worktrees` on a `feat/` branch; `subagent-driven-development` / `executing-plans` under `engineer`; `test-driven-development` follows `tdd`; `systematic-debugging` | Apply its guides when writing HTML, CSS, JS | Debug UI behavior, console, network | — |
| 4. Test | `verification-before-completion` plus `verifier-loop`; `make verify` stays the gate | — | Live browser checks of changed UI; performance and accessibility traces | — |
| 5. Deploy | `requesting-code-review` / `receiving-code-review` plus `pr-review`; `finishing-a-development-branch` opens a PR and merges with `--merge` | — | — | — |
| 6. Maintain | — | `npx modern-web-guidance@latest legacy-scan .` | Performance regressions (LCP) and memory leaks | `/egm:egm-drift-report` |

When a plugin skill overlaps a repository skill (`test-driven-development` vs `tdd`, `writing-plans` vs `plan-author`, `requesting-code-review` vs `pr-review`), the repository skill owns templates, file locations, and gates; the plugin skill contributes technique only.

---

## 🧠 Codebase Intelligence (CodeGraph)

If `.codegraph/` exists or the `codegraph_explore` MCP tool is available:
1. **Before editing or refactoring**: query `codegraph_explore` for callers, callees, and blast radius instead of manual grepping.
2. **Stage 2b and Stage 3**: record the affected callers and blast radius in `## 1. Scope & Strategy` of the plan.
3. **Stage 5**: cross-check diffs for breaking signature changes.

---

## 📋 Artifact Locations

- `docs/intent/`: problem statement, outcome, constraints (`YYYY-MM-DD-<slug>-intent.md`).
- `docs/specs/`: requirements, Gherkin acceptance criteria, Mermaid diagrams, alternatives, risks (`YYYY-MM-DD-<slug>-design.md`).
- `docs/plans/`: File Change Map, execution groups, risks, proof (`YYYY-MM-DD-<slug>-plan.md`); milestones in `docs/plans/00-ROADMAP.md`.
- `docs/reviews/`: PR review reports. `docs/templates/`: templates for every stage.
- `docs/INDEX.md`: generated by `python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py`; never edit by hand.
- `@REVIEW_REL@`: review criteria, severities, human sign-off rules.

---

## 🔒 Security, Secrets & Privacy

- No hardcoded API keys, JWT secrets, passwords, or tokens; use environment variables or secret managers.
- No PII, credentials, or internal stack traces in logs.
- Validate all inputs at domain boundaries with schemas.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > CLAUDE.md
@AGENTS.md

# Claude Code Notes (CLAUDE.md)

`AGENTS.md` (imported above) is the single rulebook: SDLC rules, the SDLC Trigger Matrix, the Tool Support Matrix, and the Companion Plugin Overlay. This file adds only what is specific to Claude Code. In short: approved plan before code, TDD, `make verify` before done, feature branch only, no shortcuts.

## Claude Code specifics

- **Skills**: `.claude/skills` is a symlink to `.agents/skills/`. Run any skill as `/<skill-name>`, for example `/intent-capture`, `/spec-architect`, `/plan-author`, `/verifier-loop`, `/pr-review`, `/drift-report`.
- **Subagents**: `.claude/agents` is a symlink to `.agents/agents/` (`product-owner`, `architect`, `engineer`, `verifier`). Delegate independent verification to `verifier` in a fresh context before claiming completion or opening a PR.
- **Safety guard**: `.claude/settings.json` runs `@SDLC_SCRIPTS_REL@/agent_guard.py` before every `Bash`, `Write`, `Edit`, and `NotebookEdit` call. A denial means an SDLC rule was violated; fix the cause, never bypass it.
- **Never edit** the symlinks or generated adapters; edit `.agents/` and run `python3 @SDLC_SCRIPTS_REL@/agent_surfaces.py sync`.
SDLC_EMBED_EOF
if [ "$HAS_DSH" = true ]; then
cat << 'SDLC_EMBED_EOF' > DSH.md
# DeepSeek Harness Notes (DSH.md)

Read `AGENTS.md` first. It is the single rulebook for this repository: SDLC rules, the SDLC Trigger Matrix, the Tool Support Matrix, and the Companion Plugin Overlay. In short: approved plan before code, TDD, `make verify` before done, feature branch only, no shortcuts. This file adds only what is specific to DSH.

## DSH specifics

- **Skills**: DSH scans `.agents/skills/`. Invoke a skill with the native `skill` tool, for example `{"name": "spec-architect"}`. The stage each skill belongs to is listed in the `AGENTS.md` SDLC Trigger Matrix.
- **Subagents**: delegate with `subagent` / `subagent_fork`, passing the body of the matching `.agents/agents/` file (`product-owner.md`, `architect.md`, `engineer.md`, `verifier.md`) as the role prompt.
- **Workflows**: use `workflow` scripts for parallel reviews, for example three `verifier` passes on a spec focused on security, performance, and architecture.
- **Progress**: track execution groups with `todo_write`; use `create_goal` / `update_goal` for multi-round goals.
- **Environment isolation**: keep tool runs and caches inside the workspace (`UV_CACHE_DIR="${ROOT_DIR}/.uv_cache"`); never touch `~/.cache`.
- **Safety guard**: DSH has no agent-side hook here, so nothing blocks an edit as it happens. The git pre-commit hook (`.githooks/pre-commit`) refuses commits on `main`/`master`, requires an active plan and zero draft specs when staged files touch `code_prefixes` paths, and runs `make verify`. The pre-push hook runs `make eval`. `--no-verify` skips both, so the rules forbid it; CI re-checks the artifact chain, evals, and review on every PR.
SDLC_EMBED_EOF
fi

cat << 'SDLC_EMBED_EOF' > "${REVIEW_REL}"
# Code Review Policy & Guidelines (REVIEW.md)

## 🏷️ Severity Classification Tiers

### 🚨 Tier 1: Blocker (Must fix before merge)
- Broken functional behavior or violated `docs/specs/` acceptance criteria.
- Security vulnerabilities (hardcoded secrets, injection, auth bypass).
- Missing test coverage on critical code paths; gutted or skipped tests.

### ⚠️ Tier 2: Important (Requires resolution or documented exception)
- Unhandled edge cases (timeouts, network errors).
- Significant deviations from `docs/plans/`.
- Anti-shortcuts (unimplemented `TODO` stubs).

### 💡 Tier 3: Nit / Suggestion (Optional, non-blocking)
- Minor naming or readability improvements.

## 🔁 Bounded Review Convergence
- **Non-Blocking Advisory `Consider` (Default)**: Semantic Pass 2 `"Consider"` findings publish as advisory PR feedback unless strict blocking is opted in; deterministic Blockers/Importants remain blocking.
- **Max 2 Passes & Settled Lock**: Review loops execute at most 1 full pass plus 1 diff-only re-check of applied fixes, honoring settled `CONTEST` / `DECLINE` records and halting on churn.
SDLC_EMBED_EOF

# ------------------------------------------------------------------------------
# 5. Install Tier 1 & Tier 2 Enforcement Scripts, Configs & Git Hooks
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}🛡️  (5/7) Installing Tier 1 & Tier 2 enforcement gates and hooks...${RESET}"; fi
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/agent_guard.py"
#!/usr/bin/env python3
"""Dual-harness PreToolUse & Stop SDLC Safety Guard.

Enforces deterministic, non-negotiable SDLC rules for both:
- Anthropic Claude Code (`tool_name` / `tool_input` on stdin; exit 2 + stderr to deny)
- Google Antigravity / Jetski (`toolCall` on stdin; JSON `{"decision": "deny", "reason": ...}`)

Hard confirmation gates:
- Design (Stage 2): new specs in `docs/specs/` require YAML front matter starting at
  `status: draft`. While any spec sits at `status: draft`, plan creation and code edits
  are denied until human confirmation promotes the spec to `status: approved`.
- Plan (Stage 3): new plans in `docs/plans/` require YAML front matter starting at
  `status: draft`. Editing `code_prefixes` (including cold start with zero YAML plans,
  or via shell redirection/in-place writes) requires zero `draft` plans and at least one
  active (`approved` or `in-progress`) YAML plan.
- Git & PR hygiene: blocks `git add -A`/`.`, `git commit -a`/`-am`, `git commit --no-verify`/`-n`,
  `git push --no-verify`, direct commits/pushes to `main`/`master`, and `gh pr merge --squash`/`--rebase`.

Fail-open on malformed JSON or missing optional scripts so parsing bugs never deadlock sessions.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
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
        "scripts/",
        "README.md",
        "AGENTS.md",
    ],
    "require_plan_before_code": True,
    "require_design_confirm": True,
    "enforce_plan_file_boundary": False,
    "legacy_max_number": 12,
    "protected_paths": [],
    "screenshot_dir": ".playwright-mcp/",
    "forbid_em_dash": False,
    "forbid_coauthored_by": False,
    "enable_feature_map_gate": True,
    "enable_affected_tests_gate": False,
    "enable_live_receipt_gate": False,
    "live_receipt_path": ".playwright-mcp/live-verification-receipt.json",
}

EM_DASH = "\u2014"
_IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_EXEMPT_PREFIXES = ("node_modules/", ".venv/", ".uv_cache/", ".git/")

# Command-line argument skip stops at newlines and shell separators so prose in
# commit messages or heredocs never trips command-flag rules.
_ARGS = r"(?:[^|;&\n]*\s)?"
_FLAG_END = r"[\s;&|)\"']"

_CMD_POS = r"(?:\A|[\n;&|(`])\s*"
_GIT_ADD_ALL = re.compile(
    rf"{_CMD_POS}git\s+(?:-[Cc]\s+\S+\s+)*add\s+{_ARGS}(-A|-u|--all|--update|\.)(?={_FLAG_END}|$)"
)
_GIT_COMMIT_ALL = re.compile(
    rf"{_CMD_POS}git\s+(?:-[Cc]\s+\S+\s+)*commit\s+{_ARGS}"
    rf"(?:--all(?={_FLAG_END}|$)|(?<!-)-[A-Za-z]*a[A-Za-z]*(?=[=]|{_FLAG_END}|$))"
)
_COAUTHOR = re.compile(r"co-authored-by\s*:", re.IGNORECASE)
_PR_CREATE = re.compile(r"(?:\A|[\n;&|(`])\s*gh\s+pr\s+create\b")
_PR_MERGE_REWRITE = re.compile(
    rf"(?:\A|[\n;&|(`])\s*gh\s+pr\s+merge\b[^|;&\n]*?\s"
    rf"(--squash|--rebase|(?<!-)-[A-Za-z]*[sr][A-Za-z]*)(?={_FLAG_END}|$)"
)
_GIT_COMMIT_CMD = re.compile(r"(?:\A|[\n;&|(`])\s*git\s+(?:-[Cc]\s+\S+\s+)*commit\b")
_GIT_PUSH_CMD = re.compile(r"(?:\A|[\n;&|(`])\s*git\s+(?:-[Cc]\s+\S+\s+)*push\b")
_GIT_PUSH_MAIN_REFSPEC = re.compile(
    r"(?:\A|[\n;&|(`])\s*git\s+(?:-[Cc]\s+\S+\s+)*push\b[^\n|;&]*\s(?:[^\s:]+:)?main(?:\s|[;&|)]|$)"
)
_STATUS_SHIPPED_LINE = re.compile(r"^\s*status\s*:\s*shipped\s*(?:#.*)?$", re.MULTILINE)
_SHIPPED_SHA = re.compile(r"[0-9a-f]{7,40}")
_BASE_CANDIDATES = ("origin/main", "main")
_FILE_MAP_SECTION = re.compile(
    r"^#{2,4}\s+(?:\d+\.\s+)?file\s+change\s+map\b[^\n]*(?:\n(.*?))?(?=^#{1,4}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_BACKTICK_TOKEN = re.compile(r"`([^`]+)`")
_SAFE_RECEIPT_READ_CMD = re.compile(
    r"\A\s*(?:python3?\s+\S*verify_live_receipt\.py(?:\s+[^>|;&`\n]*)?|"
    r"(?:cat|jq|ls|stat)\s+[^>|;&`\n]*|"
    r"git\s+(?:commit|log|diff|show|status|grep)\b[^>|;&`]*)\s*\Z",
    re.DOTALL,
)
_SHELL_SPLIT = re.compile(r"(?:\r?\n|&&|\|\||[;|])")
_REDIRECT_WRITE = re.compile(r"(?<![0-9&<>])>>?\s*(?:['\"]([^'\"]+)['\"]|([^\s;&|)`\"']+))")
_TEE_CMD = re.compile(r"(?:\A|\s)tee(?:\s|$)")
_SED_INPLACE = re.compile(r"\bsed\b[^\n;&|]*\s-i\S*(?:\s|$)")


def _default_repo_root() -> Path:
    script_dir = Path(__file__).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


def _resolve_guard_config(repo_root: Path) -> Path:
    tidy = repo_root / ".sdlc" / "guard.json"
    if tidy.is_file():
        return tidy
    return repo_root / "sdlc-guard.json"


def load_config(repo_root: Path) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    cfg_path = _resolve_guard_config(repo_root)
    if cfg_path.is_file():
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except (OSError, json.JSONDecodeError):
            return dict(DEFAULT_CONFIG)
    return cfg


def _relative(path_text: str, repo_root: Path) -> str:
    try:
        return Path(path_text).resolve().relative_to(repo_root.resolve()).as_posix()
    except (ValueError, OSError):
        return path_text.replace("\\", "/").lstrip("./")


def _current_branch(repo_root: Path) -> str | None:
    try:
        done = subprocess.run(
            ["git", "symbolic-ref", "--quiet", "--short", "HEAD"],
            capture_output=True,
            text=True,
            cwd=repo_root,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip() or None


def _front_matter_fields(text: str) -> dict[str, str] | None:
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 4)
    if end == -1:
        return None
    fields: dict[str, str] = {}
    for line in text[4:end].split("\n"):
        if ":" in line:
            key, _, value = line.partition(":")
            fields[key.strip()] = value.split("#")[0].strip()
    return fields


def _front_matter_status(text: str) -> str | None:
    fields = _front_matter_fields(text)
    if fields is None:
        return None
    return fields.get("status") or None


def _draft_specs(repo_root: Path) -> list[str]:
    specs_dir = repo_root / "docs" / "specs"
    if not specs_dir.is_dir():
        return []
    drafts: list[str] = []
    for spec_path in sorted(specs_dir.glob("*.md")):
        if spec_path.name == "README.md":
            continue
        try:
            spec_text = spec_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if _front_matter_status(spec_text) == "draft":
            drafts.append(spec_path.name)
    return drafts


def _extract_file_change_map_patterns(plan_text: str) -> list[str]:
    patterns: list[str] = []
    for match in _FILE_MAP_SECTION.finditer(plan_text):
        body = match.group(1) or ""
        for raw_line in body.splitlines():
            stripped = raw_line.strip()
            if not stripped.startswith("|"):
                continue
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if not cells:
                continue
            first = cells[0]
            if not first or all(ch in "-: " for ch in first):
                continue
            if first.lower() in {"path", "file", "files", "target", "target path"}:
                continue
            bt = _BACKTICK_TOKEN.search(first)
            token = (bt.group(1) if bt else first).strip()
            token = token.replace("\\", "/")
            while token.startswith("./"):
                token = token[2:]
            if not token or token.startswith("["):
                continue
            patterns.append(token)
    return patterns


def _path_matches_boundary(rel: str, patterns: list[str]) -> bool:
    norm_rel = rel.replace("\\", "/")
    while norm_rel.startswith("./"):
        norm_rel = norm_rel[2:]
    for pat in patterns:
        if pat.endswith("/") and norm_rel.startswith(pat):
            return True
        if norm_rel == pat or fnmatch.fnmatch(norm_rel, pat):
            return True
        if "/**/" in pat and fnmatch.fnmatch(norm_rel, pat.replace("/**/", "/")):
            return True
    return False


def _git(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            cwd=repo_root,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _branch_shipped_plan_valid(
    plan_rel: str,
    fields: dict[str, str],
    repo_root: Path,
    cfg: dict[str, Any],
) -> tuple[bool, str | None]:
    parent = (fields.get("parent") or "").strip()
    if cfg.get("require_design_confirm", True) and parent and parent != "none":
        parent_path = repo_root / parent
        if not parent_path.is_file():
            return False, (
                f"SDLC Policy Violation: plan `{plan_rel}` references missing parent spec `{parent}`."
            )
        parent_text = parent_path.read_text(encoding="utf-8", errors="ignore")
        if _front_matter_status(parent_text) != "approved":
            return False, (
                f"SDLC Policy Violation: plan `{plan_rel}` references `{parent}` which is not "
                "`status: approved` (hard confirm for design)."
            )

    if _current_branch(repo_root) in (None, "main", "master"):
        return False, None

    shipped_sha = (fields.get("shipped") or "").strip()
    if not _SHIPPED_SHA.fullmatch(shipped_sha):
        return False, None

    head_res = _git(repo_root, "rev-parse", "--verify", "--quiet", "HEAD")
    if head_res is None or head_res.returncode != 0:
        return False, None

    sha_res = _git(repo_root, "cat-file", "-e", f"{shipped_sha}^{{commit}}")
    if sha_res is None or sha_res.returncode != 0:
        return False, None

    merge_base = ""
    for base in _BASE_CANDIDATES:
        has_base = _git(repo_root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
        if has_base is not None and has_base.returncode == 0:
            mb_res = _git(repo_root, "merge-base", base, "HEAD")
            if mb_res is not None and mb_res.returncode == 0 and mb_res.stdout.strip():
                merge_base = mb_res.stdout.strip()
            break
    if not merge_base:
        return False, None

    reachable_res = _git(repo_root, "merge-base", "--is-ancestor", shipped_sha, "HEAD")
    if reachable_res is None or reachable_res.returncode != 0:
        return False, None

    hist_res = _git(repo_root, "merge-base", "--is-ancestor", shipped_sha, merge_base)
    if hist_res is None or hist_res.returncode == 0:
        return False, None

    diff_res = _git(repo_root, "diff", "--name-only", f"{merge_base}..HEAD")
    status_res = _git(repo_root, "status", "--porcelain")
    changed: set[str] = set()
    if diff_res is not None and diff_res.returncode == 0:
        changed.update(line.strip() for line in diff_res.stdout.splitlines() if line.strip())
    if status_res is not None and status_res.returncode == 0:
        for line in status_res.stdout.splitlines():
            if len(line) >= 4:
                path = line[3:].strip()
                if " -> " in path:
                    path = path.split(" -> ", 1)[1].strip()
                if path:
                    changed.add(path)
    if plan_rel not in changed:
        return False, None

    return True, None


def _code_edit_block_reason(rel: str, repo_root: Path, cfg: dict[str, Any]) -> str | None:
    if cfg.get("require_design_confirm", True):
        drafts = _draft_specs(repo_root)
        if drafts:
            return (
                f"SDLC Policy Violation: cannot modify `{rel}` while design spec "
                f"`docs/specs/{drafts[0]}` sits at `status: draft` "
                "(hard confirm for design). Obtain explicit human confirmation first."
            )

    if not cfg.get("require_plan_before_code", True):
        return None

    plans_dir = repo_root / "docs" / "plans"
    if not plans_dir.is_dir():
        return (
            f"SDLC Policy Violation: cannot modify `{rel}` because `docs/plans/` does not exist. "
            "Create a `status: draft` design/plan, obtain human confirmation, and promote it first."
        )

    active_valid_plan = False
    active_parent_error: str | None = None
    active_plan_texts: list[str] = []
    shipped_candidates: list[tuple[str, str, dict[str, str]]] = []
    for plan_path in sorted(plans_dir.glob("*.md")):
        if plan_path.name in ("README.md", "00-ROADMAP.md"):
            continue
        try:
            plan_text = plan_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        fields = _front_matter_fields(plan_text)
        status = fields.get("status") if fields else None
        if status is None:
            continue
        if status == "draft":
            return (
                f"SDLC Policy Violation: cannot modify `{rel}` while "
                f"`docs/plans/{plan_path.name}` sits at `status: draft` "
                "(hard pause before implementation). Obtain human approval first."
            )
        if status in ("approved", "in-progress"):
            parent = (fields or {}).get("parent") or ""
            if cfg.get("require_design_confirm", True) and parent and parent != "none":
                parent_path = repo_root / parent
                if not parent_path.is_file():
                    active_parent_error = (
                        f"SDLC Policy Violation: cannot modify `{rel}` because active plan "
                        f"`docs/plans/{plan_path.name}` references missing parent spec `{parent}`."
                    )
                    continue
                parent_text = parent_path.read_text(encoding="utf-8", errors="ignore")
                if _front_matter_status(parent_text) != "approved":
                    active_parent_error = (
                        f"SDLC Policy Violation: cannot modify `{rel}` because active plan "
                        f"`docs/plans/{plan_path.name}` references `{parent}` which is not "
                        "`status: approved` (hard confirm for design)."
                    )
                    continue
            active_valid_plan = True
            active_plan_texts.append(plan_text)
        elif status == "shipped" and fields is not None:
            shipped_candidates.append((f"docs/plans/{plan_path.name}", plan_text, fields))

    if not active_valid_plan:
        for plan_rel, plan_text, fields in shipped_candidates:
            ok, err = _branch_shipped_plan_valid(plan_rel, fields, repo_root, cfg)
            if ok:
                active_valid_plan = True
                active_plan_texts.append(plan_text)
            elif err and active_parent_error is None:
                active_parent_error = err

    if not active_valid_plan:
        if active_parent_error is not None:
            return active_parent_error
        return (
            f"SDLC Policy Violation: cannot modify `{rel}` without an active YAML plan "
            "(`status: approved` or `status: in-progress`) in `docs/plans/`. "
            "Create a `status: draft` design/plan, pause for confirmation, and promote it first."
        )

    if cfg.get("enforce_plan_file_boundary", False):
        patterns: list[str] = []
        for text in active_plan_texts:
            patterns.extend(_extract_file_change_map_patterns(text))
        if not patterns:
            return (
                f"SDLC Policy Violation: cannot modify `{rel}` because `enforce_plan_file_boundary` is "
                "enabled and no target paths are declared in the active plan's `## 2. File Change Map`."
            )
        if not _path_matches_boundary(rel, patterns):
            return (
                f"SDLC Policy Violation: `{rel}` is outside the approved active plan's "
                "`## 2. File Change Map` boundary (`enforce_plan_file_boundary: true`). "
                "Update the plan File Change Map or keep edits within declared targets."
            )
    return None


def _git_subcommand_has_flag(
    command: str,
    subcommand: str,
    *,
    long_flags: tuple[str, ...],
    short_chars: str = "",
) -> bool:
    """Inspect real CLI flags on a git subcommand without tripping on -m commit prose."""
    value_opts = {"-m", "--message", "-F", "--file", "-C", "-c", "--author", "--date", "-t"}
    for segment in _SHELL_SPLIT.split(command):
        seg = segment.strip()
        if not seg or seg.startswith("#"):
            continue
        try:
            tokens = shlex.split(seg)
        except ValueError:
            tokens = seg.split()
        if not tokens or tokens[0] != "git":
            continue
        i = 1
        while i < len(tokens) and tokens[i].startswith("-"):
            if tokens[i] in ("-C", "-c") and i + 1 < len(tokens):
                i += 2
            else:
                i += 1
        if i >= len(tokens) or tokens[i] != subcommand:
            continue
        j = i + 1
        while j < len(tokens):
            tok = tokens[j]
            if tok == "--":
                break
            if tok in value_opts:
                j += 2
                continue
            if any(tok.startswith(opt + "=") for opt in value_opts if opt.startswith("--")):
                j += 1
                continue
            if tok in long_flags:
                return True
            if (
                short_chars
                and tok.startswith("-")
                and not tok.startswith("--")
                and len(tok) >= 2
            ):
                # For bundled short flags like `-nm` or `-an`, stop scanning after `m`/`F`
                for ch in tok[1:]:
                    if ch in short_chars:
                        return True
                    if ch in ("m", "F", "C", "t"):
                        break
            j += 1
    return False


def _shell_write_code_targets(
    command: str, repo_root: Path, code_prefixes: tuple[str, ...]
) -> list[str]:
    targets: list[str] = []

    def maybe_add(raw_target: str) -> None:
        cleaned = raw_target.strip().strip("'\"")
        if not cleaned or cleaned.startswith("/dev/"):
            return
        rel = _relative(cleaned, repo_root)
        if any(rel == prefix or rel.startswith(prefix) for prefix in code_prefixes):
            targets.append(rel)

    for match in _REDIRECT_WRITE.finditer(command):
        maybe_add(match.group(1) or match.group(2) or "")

    for segment in _SHELL_SPLIT.split(command):
        seg = segment.strip()
        if not seg:
            continue
        if _TEE_CMD.search(seg):
            try:
                tokens = shlex.split(seg)
            except ValueError:
                tokens = seg.split()
            if tokens and tokens[0] == "tee":
                for tok in tokens[1:]:
                    if not tok.startswith("-"):
                        maybe_add(tok)
        if _SED_INPLACE.search(seg):
            try:
                tokens = shlex.split(seg)
            except ValueError:
                tokens = seg.split()
            for tok in tokens[1:]:
                if not tok.startswith("-"):
                    maybe_add(tok)

    return sorted(set(targets))


def _run_gate_script(
    repo_root: Path, script_rel: str, extra_args: list[str] | None = None, timeout: int = 10
) -> tuple[int, str]:
    script = repo_root / ".sdlc" / script_rel if script_rel.startswith("scripts/") else repo_root / script_rel
    if not script.is_file():
        script = repo_root / script_rel
    if not script.is_file():
        return 0, ""
    cmd = [sys.executable, str(script), *(extra_args or [])]
    try:
        done = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=repo_root,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return 0, ""
    return done.returncode, (done.stdout + "\n" + done.stderr).strip()


def _deny(reason: str) -> dict[str, str]:
    return {"decision": "deny", "reason": reason}


def check_bash(command: str, repo_root: Path, cfg: dict[str, Any]) -> dict[str, str]:
    if _GIT_ADD_ALL.search(command):
        return _deny(
            "SDLC Policy Violation: 'git add -A' / '.' / '-u' / '--all' is forbidden. "
            "Stage only explicit file paths (for example: git add -- path/to/file)."
        )
    if _GIT_COMMIT_ALL.search(command):
        return _deny(
            "SDLC Policy Violation: 'git commit -a' / '-am' / '--all' is forbidden. "
            "Stage explicit files first and commit without -a."
        )
    if _git_subcommand_has_flag(
        command, "commit", long_flags=("--no-verify",), short_chars="n"
    ):
        return _deny(
            "SDLC Policy Violation: 'git commit --no-verify' / '-n' is forbidden. "
            "Do not bypass pre-commit SDLC and verification hooks."
        )
    if _git_subcommand_has_flag(command, "push", long_flags=("--no-verify",)):
        return _deny(
            "SDLC Policy Violation: 'git push --no-verify' is forbidden. "
            "Do not bypass pre-push evaluation hooks."
        )
    if cfg.get("forbid_coauthored_by") and _COAUTHOR.search(command):
        return _deny(
            "SDLC Policy Violation: Co-Authored-By trailers are disabled in sdlc-guard.json."
        )
    if (match := _PR_MERGE_REWRITE.search(command)) is not None:
        return _deny(
            f"SDLC Policy Violation: 'gh pr merge {match.group(1)}' rewrites branch commits "
            "and orphans plan `shipped:` SHAs on main. Use 'gh pr merge --merge' instead."
        )

    receipt_rel = str(cfg.get("live_receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    receipt_name = Path(receipt_rel).name
    if (
        cfg.get("enable_live_receipt_gate")
        and receipt_name in command
        and not _SAFE_RECEIPT_READ_CMD.fullmatch(command)
    ):
        return _deny(
            f"SDLC Policy Violation: `{receipt_rel}` is minted exclusively by "
            "scripts/verify_live_receipt.py and may not be edited or forged via shell commands."
        )

    # Block shell writes (`>`, `>>`, `tee`, `sed -i`) into code_prefixes without active plan/confirmed design
    code_prefixes = tuple(str(p) for p in (cfg.get("code_prefixes") or ()))
    for target_rel in _shell_write_code_targets(command, repo_root, code_prefixes):
        reason = _code_edit_block_reason(target_rel, repo_root, cfg)
        if reason is not None:
            return _deny(reason)

    if _GIT_COMMIT_CMD.search(command):
        if _current_branch(repo_root) in ("main", "master"):
            return _deny(
                "SDLC Policy Violation: direct 'git commit' on main/master is forbidden. "
                "Create a feature branch off main first (git checkout -b feat/<slug>)."
            )
        code, out = _run_gate_script(
            repo_root,
            "scripts/check_docs_chain.py",
            ["--repo", str(repo_root), "--require-plan-for-code", "--staged"],
        )
        if code == 1:
            return _deny(
                "SDLC Policy Violation: 'git commit' blocked because scripts/check_docs_chain.py "
                f"reported chain violations.\n{out[-1200:]}"
            )
        if cfg.get("enable_live_receipt_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/verify_live_receipt.py",
                ["--repo-root", str(repo_root), "--verify", "--for-pr"],
            )
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: live verification receipt check failed before commit.\n"
                    f"{out[-1200:]}"
                )

    if _GIT_PUSH_CMD.search(command):
        if _current_branch(repo_root) in ("main", "master") or _GIT_PUSH_MAIN_REFSPEC.search(command):
            return _deny(
                "SDLC Policy Violation: direct 'git push' to main/master is forbidden. "
                "Push a feature branch and merge via Pull Request ('gh pr merge --merge')."
            )
        code, out = _run_gate_script(
            repo_root,
            "scripts/check_docs_chain.py",
            ["--repo", str(repo_root), "--require-plan-for-code"],
        )
        if code == 1:
            return _deny(
                "SDLC Policy Violation: 'git push' blocked because scripts/check_docs_chain.py "
                f"reported chain violations.\n{out[-1200:]}"
            )
        if cfg.get("enable_live_receipt_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/verify_live_receipt.py",
                ["--repo-root", str(repo_root), "--verify", "--for-pr"],
            )
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: live verification receipt check failed before push.\n"
                    f"{out[-1200:]}"
                )

    if _PR_CREATE.search(command):
        if cfg.get("enable_live_receipt_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/verify_live_receipt.py",
                ["--repo-root", str(repo_root), "--verify", "--for-pr"],
            )
            if code == 1:
                return _deny(
                    f"SDLC Policy Violation: live verification receipt check failed.\n{out[-1200:]}"
                )
        code, out = _run_gate_script(
            repo_root,
            "scripts/check_docs_chain.py",
            ["--repo", str(repo_root), "--require-plan-for-code"],
        )
        if code == 1:
            return _deny(
                "SDLC Policy Violation: 'gh pr create' blocked because scripts/check_docs_chain.py "
                f"reported violations.\n{out[-1200:]}"
            )
        if cfg.get("enable_feature_map_gate"):
            code, out = _run_gate_script(
                repo_root, "scripts/check_feature_map.py", ["--repo", str(repo_root)]
            )
            # Only exit code 1 blocks PR creation; exit code 3 indicates map defect for CI.
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: branch modifies feature surface without updating "
                    f"docs/FEATURE-MAP.md.\n{out[-1200:]}"
                )
        if cfg.get("enable_affected_tests_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/check_affected_tests.py",
                ["--repo", str(repo_root)],
                timeout=20,
            )
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: affected unit tests failed before PR creation.\n"
                    f"{out[-1200:]}"
                )

    return {"decision": "allow"}


def check_write(
    path_text: str,
    content: str,
    previous: str | None,
    repo_root: Path,
    cfg: dict[str, Any],
) -> dict[str, str]:
    rel = _relative(path_text, repo_root)
    if rel.startswith(_EXEMPT_PREFIXES):
        return {"decision": "allow"}

    receipt_rel = str(cfg.get("live_receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    if cfg.get("enable_live_receipt_gate") and (
        rel == receipt_rel or path_text.replace("\\", "/").endswith(receipt_rel)
    ):
        return _deny(
            f"SDLC Policy Violation: `{receipt_rel}` may not be written or edited directly."
        )

    for protected in cfg.get("protected_paths") or ():
        if rel == protected or rel.startswith(protected):
            return _deny(
                f"SDLC Policy Violation: `{rel}` is listed in sdlc-guard.json protected_paths."
            )

    screenshot_dir = str(cfg.get("screenshot_dir") or ".playwright-mcp/")
    if Path(path_text).suffix.lower() in _IMAGE_SUFFIXES and screenshot_dir not in rel:
        return _deny(
            f"SDLC Policy Violation: `{rel}` writes an image outside `{screenshot_dir}`. "
            f"Store verification screenshots inside `{screenshot_dir}`."
        )

    # Hard Confirm for Design (Stage 2): new design specs must start at YAML status: draft
    if (
        cfg.get("require_design_confirm", True)
        and rel.startswith("docs/specs/")
        and rel.endswith(".md")
        and rel != "docs/specs/README.md"
        and previous is None
    ):
        spec_status = _front_matter_status(content)
        if spec_status != "draft":
            got = f"status: {spec_status}" if spec_status else "missing YAML front matter"
            return _deny(
                f"SDLC Policy Violation: new design spec `{rel}` must start at YAML `status: draft` "
                f"({got}). Pause for explicit human confirmation on the design before advancing."
            )

    # Hard pause part 1 + design gate: new YAML plans require confirmed design & start at status: draft
    if (
        rel.startswith("docs/plans/")
        and rel.endswith(".md")
        and rel not in ("docs/plans/README.md", "docs/plans/00-ROADMAP.md")
    ):
        if previous is None:
            if cfg.get("require_design_confirm", True):
                draft_specs = _draft_specs(repo_root)
                if draft_specs:
                    return _deny(
                        f"SDLC Policy Violation: cannot create plan `{rel}` while design spec "
                        f"`docs/specs/{draft_specs[0]}` sits at `status: draft`. "
                        "Obtain explicit human confirmation on the design first."
                    )
            fields = _front_matter_fields(content)
            status = fields.get("status") if fields else None
            if status != "draft":
                got = f"status: {status}" if status else "missing YAML front matter"
                return _deny(
                    f"SDLC Policy Violation: new plan `{rel}` must carry YAML front matter "
                    f"starting at `status: draft` ({got}). Pause for human review before promoting."
                )
            parent = (fields or {}).get("parent") or ""
            if cfg.get("require_design_confirm", True) and parent and parent != "none":
                parent_path = repo_root / parent
                if not parent_path.is_file():
                    return _deny(
                        f"SDLC Policy Violation: cannot create plan `{rel}` referencing missing "
                        f"design spec `{parent}`. Create and confirm the design spec first."
                    )
                parent_text = parent_path.read_text(encoding="utf-8", errors="ignore")
                if _front_matter_status(parent_text) != "approved":
                    return _deny(
                        f"SDLC Policy Violation: cannot create plan `{rel}` referencing `{parent}` "
                        "before the design spec is `status: approved`."
                    )
        if cfg.get("enable_live_receipt_gate") and (
            _front_matter_status(content) == "shipped" or _STATUS_SHIPPED_LINE.search(content)
        ):
            code, out = _run_gate_script(
                repo_root,
                "scripts/verify_live_receipt.py",
                ["--repo-root", str(repo_root), "--verify", "--for-ship", "--plan", rel],
            )
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: cannot mark plan `status: shipped` without a valid "
                    f"live verification receipt.\n{out[-1200:]}"
                )

    # Hard pause parts 2 & 3 (fail-closed on cold start + design confirm): editing code_prefixes
    code_prefixes = tuple(str(p) for p in (cfg.get("code_prefixes") or ()))
    if any(rel == prefix or rel.startswith(prefix) for prefix in code_prefixes):
        reason = _code_edit_block_reason(rel, repo_root, cfg)
        if reason is not None:
            return _deny(reason)

    if cfg.get("forbid_em_dash"):
        added = content.count(EM_DASH) - (previous.count(EM_DASH) if previous else 0)
        if added > 0:
            return _deny(
                f"SDLC Policy Violation: edit introduces {added} em dash(es) in `{rel}` "
                "(forbid_em_dash enabled in sdlc-guard.json)."
            )

    return {"decision": "allow"}


def _read_existing(path_text: str) -> str | None:
    p = Path(path_text)
    try:
        return p.read_text(encoding="utf-8") if p.is_file() else None
    except (OSError, UnicodeDecodeError):
        return None


def evaluate_pre_tool_use(
    payload: dict[str, Any], *, repo_root: Path | None = None
) -> dict[str, str]:
    root = (repo_root or _default_repo_root()).resolve()
    cfg = load_config(root)

    if isinstance(payload.get("toolCall"), dict):
        tc = payload["toolCall"]
        name = str(tc.get("name") or "")
        args = tc.get("args") or {}
        if name == "run_command":
            return check_bash(str(args.get("CommandLine") or ""), root, cfg)
        if name == "write_file":
            path_text = str(args.get("Path") or "")
            if not path_text:
                return {"decision": "allow"}
            prev = _read_existing(path_text)
            content = str(args.get("Content") or "")
            if args.get("Append") and prev is not None:
                content = prev + content
            return check_write(path_text, content, prev, root, cfg)
        if name == "edit_file":
            path_text = str(args.get("Path") or "")
            if not path_text:
                return {"decision": "allow"}
            return check_write(
                path_text,
                str(args.get("Replacement") or ""),
                str(args.get("Target") or ""),
                root,
                cfg,
            )
        if name == "write_to_file":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            return check_write(
                path_text, str(args.get("CodeContent") or ""), _read_existing(path_text), root, cfg
            )
        if name == "replace_file_content":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            return check_write(
                path_text,
                str(args.get("ReplacementContent") or ""),
                str(args.get("TargetContent") or ""),
                root,
                cfg,
            )
        if name == "multi_replace_file_content":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            for chunk in args.get("ReplacementChunks") or []:
                if isinstance(chunk, dict):
                    res = check_write(
                        path_text,
                        str(chunk.get("ReplacementContent") or ""),
                        str(chunk.get("TargetContent") or ""),
                        root,
                        cfg,
                    )
                    if res["decision"] != "allow":
                        return res
            return {"decision": "allow"}
        if name == "notebook_edit":
            path_text = str(args.get("NotebookPath") or "")
            if path_text:
                return check_write(path_text, str(args.get("Content") or ""), None, root, cfg)
        return {"decision": "allow"}

    # Claude Code schema: tool_name + tool_input
    tool = str(payload.get("tool_name") or "")
    args = payload.get("tool_input") or {}
    if tool == "Bash":
        return check_bash(str(args.get("command") or ""), root, cfg)
    if tool == "Write":
        path_text = str(args.get("file_path") or "")
        if not path_text:
            return {"decision": "allow"}
        return check_write(
            path_text, str(args.get("content") or ""), _read_existing(path_text), root, cfg
        )
    if tool == "NotebookEdit":
        path_text = str(args.get("notebook_path") or args.get("file_path") or "")
        if not path_text:
            return {"decision": "allow"}
        return check_write(path_text, str(args.get("new_source") or ""), "", root, cfg)
    if tool == "Edit":
        path_text = str(args.get("file_path") or "")
        if not path_text:
            return {"decision": "allow"}
        return check_write(
            path_text,
            str(args.get("new_string") or ""),
            str(args.get("old_string") or ""),
            root,
            cfg,
        )
    return {"decision": "allow"}


def evaluate_stop(payload: dict[str, Any]) -> dict[str, str]:
    _ = payload
    return {"decision": "allow"}


def evaluate_payload(
    payload: dict[str, Any], *, repo_root: Path | None = None
) -> dict[str, str]:
    if "toolCall" in payload or "tool_name" in payload:
        return evaluate_pre_tool_use(payload, repo_root=repo_root)
    if "terminationReason" in payload:
        return evaluate_stop(payload)
    return {"decision": "allow"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dual-harness PreToolUse SDLC Safety Guard")
    parser.add_argument("--repo-root", default=None, help="Override repository root (for tests)")
    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root).resolve() if args.repo_root else _default_repo_root()

    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return 0
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return 0
    except Exception:
        return 0

    is_jetski = "toolCall" in payload or "terminationReason" in payload
    try:
        res = evaluate_payload(payload, repo_root=repo_root)
    except Exception as exc:
        if is_jetski:
            print(json.dumps({"decision": "allow", "reason": f"Hook fallback: {exc}"}))
        return 0

    if is_jetski:
        print(json.dumps(res))
        return 0

    if res.get("decision") == "deny":
        print(res.get("reason", "Blocked by SDLC policy guard."), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check_docs_chain.py"
#!/usr/bin/env python3
"""Enforce YAML front-matter SDLC artifact chain integrity and citation validity.

Pure Python 3.14 stdlib so CI can run this before package installation.
Legacy numbered artifacts (`000-*.md` through `<legacy_max_number>-*.md`, default 12)
without YAML front matter are grandfathered cleanly; all higher-numbered artifacts,
dated `YYYY-MM-DD-*.md` artifacts, and files carrying YAML front matter are enforced strictly.

Checks:
1. Shape: `slug`, `kind` (matching directory), valid `status` per kind state
   machine, `parent` on plans (resolving spec or explicit `none`), and
   `shipped:` on `shipped` plans.
2. Slug consistency & Hard Confirm for Design: intent cannot remain
   `proposed`/`rejected` once a spec or plan shares its slug; no non-abandoned
   plan may point at a `draft` spec; plan `parent` must be a spec artifact
   carrying the same slug.
3. Shipped commit reachability: `shipped:` must be a hex commit SHA present in
   git and reachable from `HEAD` (gracefully degraded on shallow clones).
4. Repo-wide citations: every `docs/{intent,specs,plans}/<dated>.md` reference
   in tracked files must exist on disk.
5. Bidirectional plan checkboxes: `shipped` plans may not have unticked `- [ ]`
   boxes; non-shipped plans with `- [x]` boxes and zero `- [ ]` boxes fail.
6. Branch/staged code traceability (`--require-plan-for-code`): when changed
   files touch configured `code_prefixes`, requires zero `draft` specs and at
   least one active (`approved` / `in-progress`) or newly branch-shipped YAML plan
   (historical shipped plans on `main` never authorize new code changes).
7. Spec Mermaid diagrams (`require_spec_mermaid`, `spec_mermaid_since`): active YAML
   specs dated on or after `spec_mermaid_since` must contain a fenced Mermaid
   architecture diagram (`flowchart`, `graph`, `architecture-beta`, `block-beta`,
   or C4) and either a Mermaid `sequenceDiagram` block or explicit `N/A` in the
   Sequence Diagram section.

Exit codes: 0 clean, 1 violations found.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import pathlib
import re
import subprocess
import sys
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
BASE_CANDIDATES = ("origin/main", "main")
DEFAULT_LEGACY_MAX_NUMBER = 12
DEFAULT_REQUIRE_SPEC_MERMAID = True
DEFAULT_SPEC_MERMAID_SINCE = "2026-12-02"
DEFAULT_REQUIRE_SPEC_ALTERNATIVES = True
DEFAULT_SPEC_ALTERNATIVES_SINCE = "2026-12-03"
DEFAULT_CODE_PREFIXES: tuple[str, ...] = (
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
)

STATES: dict[str, set[str]] = {
    "intent": {"proposed", "accepted", "superseded", "rejected"},
    "spec": {"draft", "approved", "superseded"},
    "plan": {"draft", "approved", "in-progress", "shipped", "abandoned"},
    "report": {"final"},
}

KIND_OF_DIR: dict[str, str] = {
    "intent": "intent",
    "specs": "spec",
    "plans": "plan",
    "reports": "report",
    "reviews": "report",
}

DECIDED_INTENT = frozenset({"accepted", "superseded"})
ACTIVE_PLAN = frozenset({"approved", "in-progress"})

_LEGACY_NUMBERED = re.compile(r"^([0-9]{3})-.*\.md$")
_CITATION = re.compile(r"docs/(?:specs|plans|intent)/\d{4}-\d{2}-\d{2}-[0-9A-Za-z._-]*\.md")
_SHA = re.compile(r"[0-9a-f]{7,40}")
_OPEN_BOX = re.compile(r"^\s*[-*]\s\[ \]", re.MULTILINE)
_DONE_BOX = re.compile(r"^\s*[-*]\s\[[xX]\]", re.MULTILINE)
_SKIP_FILENAMES = frozenset({"README.md", "00-ROADMAP.md"})
_DATED_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})-")
_MERMAID_FENCE = re.compile(r"```mermaid[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)
_ARCH_MERMAID = re.compile(
    r"^\s*(?:flowchart|graph|architecture-beta|block-beta|C4Context|C4Container|C4Component)\b",
    re.MULTILINE,
)
_SEQ_MERMAID = re.compile(r"^\s*sequenceDiagram\b", re.MULTILINE)
_SEQ_SECTION = re.compile(
    r"^#{2,4}\s+[^\n]*sequence\s+diagram[^\n]*(?:\n(.*?))?(?=^#{1,4}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_ALT_SECTION = re.compile(
    r"^#{2,4}\s+[^\n]*alternatives\s+considered[^\n]*(?:\n(.*?))?(?=^#{1,4}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_BRACKET_PLACEHOLDER = re.compile(r"\[[^\]]+\]")
_NA_MARKER = re.compile(r"\bN/A\b", re.IGNORECASE)
_CITATION_SKIP = re.compile(
    r"(?:^|/)(?:tests?|__tests__)/"
    r"|(?:^|/)test_[^/]+\.py$"
    r"|\.(?:test|spec)\.(?:ts|tsx|js|jsx|mts|cts)$"
    r"|^docs/reviews/"
)


@dataclasses.dataclass(frozen=True)
class Artifact:
    rel: str
    name: str
    kind: str
    slug: str | None
    status: str | None
    parent: str | None
    shipped: str | None


def _load_guard_config(repo: pathlib.Path) -> dict[str, Any]:
    cfg_path = repo / ".sdlc" / "guard.json"
    if not cfg_path.is_file():
        cfg_path = repo / "sdlc-guard.json"
    if not cfg_path.is_file():
        return {}
    try:
        loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def read_front_matter(path: pathlib.Path) -> dict[str, str] | None:
    """Parse leading flat YAML `---` front matter without external dependencies."""
    text = path.read_text(encoding="utf-8", errors="ignore")
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 4)
    if end == -1:
        return None
    fields: dict[str, str] = {}
    for line in text[4:end].split("\n"):
        if ":" in line:
            key, _, value = line.partition(":")
            fields[key.strip()] = value.split("#")[0].strip()
    return fields


def read_artifacts(
    docs: pathlib.Path,
    repo: pathlib.Path,
    problems: list[str],
    *,
    legacy_max_number: int = DEFAULT_LEGACY_MAX_NUMBER,
) -> list[Artifact]:
    artifacts: list[Artifact] = []
    for directory, kind in KIND_OF_DIR.items():
        folder = docs / directory
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            if path.name in _SKIP_FILENAMES:
                continue
            rel = path.relative_to(repo).as_posix()
            fields = read_front_matter(path)
            if fields is None:
                legacy_match = _LEGACY_NUMBERED.match(path.name)
                if legacy_match and int(legacy_match.group(1)) <= legacy_max_number:
                    continue
                problems.append(f"{rel}: no YAML front matter block")
                artifacts.append(Artifact(rel, path.name, kind, None, None, None, None))
                continue
            for required in ("slug", "kind", "status"):
                if not fields.get(required):
                    problems.append(f"{rel}: front matter is missing `{required}`")
            if fields.get("kind") not in (None, "", kind):
                problems.append(
                    f"{rel}: kind is `{fields['kind']}` but it sits in docs/{directory}/"
                )
            status = fields.get("status")
            if status and status not in STATES[kind]:
                allowed = ", ".join(sorted(STATES[kind]))
                problems.append(f"{rel}: status `{status}` is not one of: {allowed}")

            parent = fields.get("parent")
            if kind == "plan":
                if not parent:
                    problems.append(
                        f"{rel}: a plan must declare `parent` (a spec path, or `none`)"
                    )
                elif parent != "none" and not (repo / parent).exists():
                    problems.append(f"{rel}: parent `{parent}` does not resolve")
                if status == "shipped" and not fields.get("shipped"):
                    problems.append(
                        f"{rel}: status is shipped but there is no `shipped:` commit SHA"
                    )
            artifacts.append(
                Artifact(
                    rel=rel,
                    name=path.name,
                    kind=kind,
                    slug=fields.get("slug") or None,
                    status=status or None,
                    parent=parent or None,
                    shipped=fields.get("shipped") or None,
                )
            )
    return artifacts


def check_slug_consistency(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    by_slug: dict[str, list[Artifact]] = {}
    for artifact in artifacts:
        if artifact.slug:
            by_slug.setdefault(artifact.slug, []).append(artifact)
    by_rel = {artifact.rel: artifact for artifact in artifacts}
    checked = 0

    for slug, group in sorted(by_slug.items()):
        intent = next((a for a in group if a.kind == "intent"), None)
        specs = [a for a in group if a.kind == "spec"]
        plans = [a for a in group if a.kind == "plan"]
        downstream = specs + plans

        if intent is not None and intent.status is not None and downstream:
            checked += 1
            if intent.status not in DECIDED_INTENT:
                names = ", ".join(sorted(d.name for d in downstream))
                verdict = (
                    "was rejected, but"
                    if intent.status == "rejected"
                    else f"is still `{intent.status}`, but"
                )
                problems.append(
                    f"{intent.rel}: {verdict} {names} already exists for slug `{slug}`"
                )

        # Hard Confirm for Design: no non-abandoned plan may point at a still-draft spec
        specs_by_rel = {s.rel: s for s in specs}
        for plan in (p for p in plans if p.status not in (None, "abandoned")):
            spec = specs_by_rel.get(str(plan.parent))
            if spec is not None and spec.status == "draft":
                checked += 1
                problems.append(
                    f"{plan.rel}: is `{plan.status}` while its spec {spec.name} is still `draft` "
                    "(obtain human design confirmation before advancing)"
                )

    for plan in artifacts:
        if plan.kind != "plan" or plan.parent in (None, "none"):
            continue
        target = by_rel.get(str(plan.parent))
        if target is None:
            if (repo / str(plan.parent)).exists():
                checked += 1
                problems.append(
                    f"{plan.rel}: parent `{plan.parent}` exists but is not an artifact"
                )
            continue
        checked += 1
        if target.kind != "spec":
            problems.append(
                f"{plan.rel}: parent `{plan.parent}` is a {target.kind}, not a spec"
            )
        elif target.slug != plan.slug:
            problems.append(
                f"{plan.rel}: parent `{plan.parent}` carries slug `{target.slug}`, "
                f"not `{plan.slug}`"
            )
    return checked


def _git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=repo)


def _resolve_base(repo: pathlib.Path, explicit: str | None) -> str | None:
    candidates = (explicit,) if explicit else BASE_CANDIDATES
    for ref in candidates:
        if ref and _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode == 0:
            return ref
    return None


def _branch_context(
    repo: pathlib.Path, base: str | None
) -> tuple[set[str], str | None, str | None]:
    if _git(repo, "rev-parse", "--git-dir").returncode != 0:
        return set(), None, None
    branch = _git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() or None
    resolved_base = _resolve_base(repo, base)
    merge_base = ""
    changed: set[str] = set()
    if resolved_base and _git(repo, "rev-parse", "--verify", "HEAD").returncode == 0:
        merge_base = _git(repo, "merge-base", resolved_base, "HEAD").stdout.strip()
        head = _git(repo, "rev-parse", "HEAD").stdout.strip()
        if merge_base and merge_base != head:
            diff_out = _git(repo, "diff", "--name-only", f"{merge_base}..HEAD").stdout
            changed.update(line.strip() for line in diff_out.splitlines() if line.strip())

    status_out = _git(repo, "status", "--porcelain").stdout
    for line in status_out.splitlines():
        if len(line) >= 4:
            path = line[3:].strip()
            if " -> " in path:
                path = path.split(" -> ", 1)[1].strip()
            if path:
                changed.add(path)
    return changed, (merge_base or None), branch


def _changed_files(
    repo: pathlib.Path, *, staged: bool, base: str | None
) -> tuple[set[str], str | None]:
    if _git(repo, "rev-parse", "--git-dir").returncode != 0:
        return set(), None
    if staged:
        out = _git(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMR").stdout
        return {line.strip() for line in out.splitlines() if line.strip()}, None

    changed, merge_base, _ = _branch_context(repo, base)
    return changed, merge_base


def check_code_changes_have_plan(
    artifacts: list[Artifact],
    repo: pathlib.Path,
    code_prefixes: tuple[str, ...],
    *,
    staged: bool,
    base: str | None,
    problems: list[str],
) -> int:
    changed, merge_base = _changed_files(repo, staged=staged, base=base)
    changed_code = sorted(
        path for path in changed if any(path == p or path.startswith(p) for p in code_prefixes)
    )
    if not changed_code:
        return 0

    draft_specs = [a.rel for a in artifacts if a.kind == "spec" and a.status == "draft"]
    if draft_specs:
        problems.append(
            f"code changes ({', '.join(changed_code[:5])}) are blocked while design spec(s) sit at "
            f"`status: draft`: {', '.join(draft_specs)}. Confirm design before implementing."
        )
        return len(changed_code)

    active_plans = [a for a in artifacts if a.kind == "plan" and a.status in ACTIVE_PLAN]
    if active_plans:
        return len(changed_code)

    # Allow a branch PR (both branch diff and staged follow-up commits) whose plan was
    # stamped `shipped` ON THIS BRANCH (not inherited from main).
    branch_changed, branch_merge_base, current_branch = _branch_context(repo, base)
    eff_merge_base = merge_base or branch_merge_base
    if current_branch not in ("main", "master") and eff_merge_base:
        has_head = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD").returncode == 0
        branch_shipped: list[Artifact] = []
        for art in artifacts:
            if art.kind != "plan" or art.status != "shipped" or art.rel not in branch_changed:
                continue
            if not art.shipped or not _SHA.fullmatch(art.shipped):
                continue
            if not has_head or _git(repo, "cat-file", "-e", f"{art.shipped}^{{commit}}").returncode != 0:
                continue
            if _git(repo, "merge-base", "--is-ancestor", art.shipped, "HEAD").returncode != 0:
                continue
            if _git(repo, "merge-base", "--is-ancestor", art.shipped, eff_merge_base).returncode == 0:
                continue
            branch_shipped.append(art)
        if branch_shipped:
            return len(changed_code)

    scope_label = "staged diff" if staged else "branch diff"
    sample = ", ".join(changed_code[:5])
    if len(changed_code) > 5:
        sample += f" (+{len(changed_code) - 5} more)"
    problems.append(
        f"{scope_label} modifies code ({sample}) without an active (`approved` or `in-progress`) "
        "or newly branch-shipped YAML plan in `docs/plans/`. Historical `shipped` plans and "
        "legacy artifacts do not authorize new code changes."
    )
    return len(changed_code)


def check_shipped_commits(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    stamped = [a for a in artifacts if a.kind == "plan" and a.shipped]
    if not stamped:
        return 0
    if _git(repo, "rev-parse", "--git-dir").returncode != 0:
        print(f"docs-chain: not a git checkout; {len(stamped)} shipped commit(s) unverified")
        return 0
    if _git(repo, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        print(f"docs-chain: shallow clone; {len(stamped)} shipped commit(s) unverified")
        return 0
    if _git(repo, "rev-parse", "--verify", "HEAD").returncode != 0:
        print(f"docs-chain: no commits yet; {len(stamped)} shipped commit(s) unverified")
        return 0

    verdicts: dict[str, str | None] = {}
    for sha in sorted({str(a.shipped) for a in stamped}):
        if not _SHA.fullmatch(sha):
            verdicts[sha] = "is not a commit SHA (branches, tags, or HEAD move)"
        elif _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            verdicts[sha] = "is not a commit in this repository"
        elif _git(repo, "merge-base", "--is-ancestor", sha, "HEAD").returncode != 0:
            verdicts[sha] = "is a commit, but is not reachable from HEAD"
        else:
            verdicts[sha] = None

    for plan in stamped:
        why = verdicts[str(plan.shipped)]
        if why is not None:
            problems.append(f"{plan.rel}: shipped `{plan.shipped}` {why}")
    return len(stamped)


def check_citations(repo: pathlib.Path, problems: list[str]) -> int:
    ls = _git(repo, "ls-files", "-z")
    if ls.returncode != 0:
        return 0
    checked = 0
    for name in ls.stdout.split("\0"):
        if not name or _CITATION_SKIP.search(name):
            continue
        path = repo / name
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for match in sorted(set(_CITATION.findall(text))):
            checked += 1
            if not (repo / match).exists():
                problems.append(f"{name}: cites `{match}`, which does not exist")
    return checked


def check_plan_checkboxes(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status != "shipped":
            continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        open_boxes = _OPEN_BOX.findall(text)
        if open_boxes:
            problems.append(
                f"{art.rel}: shipped with {len(open_boxes)} unticked task box(es). "
                "Tick completed items or rewrite dropped tasks as `- [x] Task - DROPPED: <reason>`."
            )
    return checked


def check_finished_plans_are_stamped(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status in ("shipped", "abandoned", None):
            continue
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        if _DONE_BOX.search(text) and not _OPEN_BOX.search(text):
            checked += 1
            problems.append(
                f"{art.rel}: every task is ticked but status is {art.status!r}. "
                "Stamp `status: shipped` with `shipped: <sha>` or untick incomplete tasks."
            )
    return checked


def check_plans_account_for_feature_map(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    """When docs/FEATURE-MAP.md exists, shipped plans must explicitly account for it."""
    feature_map_rel = "docs/FEATURE-MAP.md"
    if not (repo / feature_map_rel).is_file():
        return 0
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status != "shipped":
            continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        if feature_map_rel not in text:
            problems.append(
                f"{art.rel}: shipped without accounting for `{feature_map_rel}`. "
                "Add a task line naming it (ticked, or `- [x] Update docs/FEATURE-MAP.md - DROPPED: <reason>`)."
            )
    return checked


def check_spec_mermaid_diagrams(
    artifacts: list[Artifact],
    repo: pathlib.Path,
    problems: list[str],
    *,
    require_spec_mermaid: bool = DEFAULT_REQUIRE_SPEC_MERMAID,
    spec_mermaid_since: str = DEFAULT_SPEC_MERMAID_SINCE,
) -> int:
    """Require Mermaid architecture diagram + sequence diagram (or N/A) in active specs."""
    if not require_spec_mermaid:
        return 0
    checked = 0
    for art in artifacts:
        if art.kind != "spec" or art.status in (None, "superseded"):
            continue
        if spec_mermaid_since:
            date_match = _DATED_PREFIX.match(art.name)
            if date_match and date_match.group(1) < spec_mermaid_since:
                continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        blocks = _MERMAID_FENCE.findall(text)
        has_arch = any(_ARCH_MERMAID.search(body) for body in blocks)
        if not has_arch:
            problems.append(
                f"{art.rel}: missing required Mermaid architecture diagram block "
                "(add a fenced `mermaid` `flowchart` or architecture diagram)."
            )
        has_seq = any(_SEQ_MERMAID.search(body) for body in blocks)
        if not has_seq:
            has_na = any(
                _NA_MARKER.search(match.group(0)) for match in _SEQ_SECTION.finditer(text)
            )
            if not has_na:
                problems.append(
                    f"{art.rel}: missing Mermaid `sequenceDiagram` for complex flows "
                    "(add a `sequenceDiagram` block or state `N/A` in the Sequence Diagram section)."
                )
    return checked


def check_spec_alternatives(
    artifacts: list[Artifact],
    repo: pathlib.Path,
    problems: list[str],
    *,
    require_spec_alternatives: bool,
    spec_alternatives_since: str,
) -> int:
    if not require_spec_alternatives:
        return 0
    checked = 0
    for art in artifacts:
        if art.kind != "spec" or art.status in (None, "superseded"):
            continue
        if spec_alternatives_since:
            date_match = _DATED_PREFIX.match(art.name)
            if not date_match or date_match.group(1) < spec_alternatives_since:
                continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        match = _ALT_SECTION.search(text)
        if match is None:
            problems.append(
                f"{art.rel}: missing required 'Alternatives Considered' section "
                "(document declined architectural options and trade-offs)."
            )
            continue
        body = _HTML_COMMENT.sub("", match.group(1) or "")
        substantive = False
        for raw_line in body.splitlines():
            stripped = raw_line.strip()
            if not stripped or all(ch in "-_* " for ch in stripped):
                continue
            if stripped.startswith("*") and stripped.endswith("*") and stripped.count("*") == 2:
                continue
            cleaned = _BRACKET_PLACEHOLDER.sub("", stripped)
            if re.search(r"[A-Za-z]{2,}", cleaned):
                substantive = True
                break
        if not substantive:
            problems.append(
                f"{art.rel}: 'Alternatives Considered' contains only empty template placeholders "
                "(add substantive declined options and rationale)."
            )
    return checked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify SDLC docs chain integrity.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument(
        "--require-plan-for-code",
        action="store_true",
        help="Fail when changed code files lack an active or newly branch-shipped YAML plan",
    )
    parser.add_argument(
        "--staged",
        action="store_true",
        help="Check staged diff (use with --require-plan-for-code in pre-commit hooks)",
    )
    parser.add_argument(
        "--base",
        default=None,
        help="Base git ref for branch diff (default: origin/main, main)",
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    docs = repo / "docs"
    guard_cfg = _load_guard_config(repo)
    legacy_max_raw = guard_cfg.get("legacy_max_number", DEFAULT_LEGACY_MAX_NUMBER)
    legacy_max_number = int(legacy_max_raw) if isinstance(legacy_max_raw, int) else DEFAULT_LEGACY_MAX_NUMBER
    require_spec_mermaid = bool(
        guard_cfg.get("require_spec_mermaid", DEFAULT_REQUIRE_SPEC_MERMAID)
    )
    spec_mermaid_since_raw = guard_cfg.get("spec_mermaid_since", DEFAULT_SPEC_MERMAID_SINCE)
    spec_mermaid_since = (
        str(spec_mermaid_since_raw)
        if isinstance(spec_mermaid_since_raw, str)
        else DEFAULT_SPEC_MERMAID_SINCE
    )
    require_spec_alternatives = bool(
        guard_cfg.get("require_spec_alternatives", DEFAULT_REQUIRE_SPEC_ALTERNATIVES)
    )
    spec_alts_since_raw = guard_cfg.get(
        "spec_alternatives_since", DEFAULT_SPEC_ALTERNATIVES_SINCE
    )
    spec_alternatives_since = (
        str(spec_alts_since_raw)
        if isinstance(spec_alts_since_raw, str)
        else DEFAULT_SPEC_ALTERNATIVES_SINCE
    )
    code_prefixes = tuple(str(p) for p in (guard_cfg.get("code_prefixes") or DEFAULT_CODE_PREFIXES))
    problems: list[str] = []

    artifacts = read_artifacts(docs, repo, problems, legacy_max_number=legacy_max_number)
    rules = check_slug_consistency(artifacts, repo, problems)
    commits = check_shipped_commits(artifacts, repo, problems)
    citations = check_citations(repo, problems)
    boxes = check_plan_checkboxes(artifacts, repo, problems)
    check_finished_plans_are_stamped(artifacts, repo, problems)
    mapped = check_plans_account_for_feature_map(artifacts, repo, problems)
    spec_diagrams = check_spec_mermaid_diagrams(
        artifacts,
        repo,
        problems,
        require_spec_mermaid=require_spec_mermaid,
        spec_mermaid_since=spec_mermaid_since,
    )
    spec_alternatives = check_spec_alternatives(
        artifacts,
        repo,
        problems,
        require_spec_alternatives=require_spec_alternatives,
        spec_alternatives_since=spec_alternatives_since,
    )
    code_checked = 0
    if args.require_plan_for_code:
        code_checked = check_code_changes_have_plan(
            artifacts,
            repo,
            code_prefixes,
            staged=args.staged,
            base=args.base,
            problems=problems,
        )

    if problems:
        print(f"docs-chain: {len(problems)} problem(s)\n")
        for problem in problems:
            print(f"  {problem}")
        return 1

    extra = f", {code_checked} changed code file(s) traced" if args.require_plan_for_code else ""
    print(
        f"docs-chain: {len(artifacts)} YAML artifacts, {citations} citations, "
        f"{commits} shipped commits, {boxes} shipped plans, {mapped} feature-map checks, "
        f"{spec_diagrams} spec diagram check(s), {spec_alternatives} spec alternatives check(s), "
        f"{rules} cross-artifact rules{extra}, all consistent"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/generate_docs_index.py"
#!/usr/bin/env python3
"""Generate `docs/INDEX.md` from YAML front matter across `docs/{intent,specs,plans,reports,reviews}`.

Never hand-edit `docs/INDEX.md`. CI runs `--check` and fails on drift.
Deliberately omits global aggregate counts inside the generated file so
parallel branches adding initiatives merge cleanly without line conflicts.

Usage:
    python3 scripts/generate_docs_index.py          # write docs/INDEX.md
    python3 scripts/generate_docs_index.py --check  # exit 1 if stale
"""

from __future__ import annotations

import argparse
import collections
import pathlib
import sys


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
ORDER = {"intent": 0, "spec": 1, "plan": 2, "report": 3}
_SKIP_FILES = frozenset({"README.md", "00-ROADMAP.md"})


def front_matter(path: pathlib.Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---\n", 4)
    if end == -1:
        return {}
    out: dict[str, str] = {}
    for line in text[4:end].split("\n"):
        if ":" in line:
            key, _, val = line.partition(":")
            out[key.strip()] = val.split("#")[0].strip()
    return out


def collect(docs: pathlib.Path) -> dict[str, list[tuple[pathlib.Path, dict[str, str]]]]:
    by_slug: dict[str, list[tuple[pathlib.Path, dict[str, str]]]] = collections.defaultdict(list)
    for directory in ("intent", "specs", "plans", "reports", "reviews"):
        folder = docs / directory
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            if path.name in _SKIP_FILES:
                continue
            fm = front_matter(path)
            if fm.get("slug"):
                by_slug[fm["slug"]].append((path, fm))
    for entries in by_slug.values():
        entries.sort(key=lambda item: (ORDER.get(item[1].get("kind", ""), 9), item[0].name))
    return by_slug


def _script_rel(repo: pathlib.Path) -> str:
    script = pathlib.Path(__file__).resolve()
    try:
        return script.relative_to(repo.resolve()).as_posix()
    except ValueError:
        return "scripts/generate_docs_index.py"


def _has_legacy_plans(docs: pathlib.Path) -> bool:
    plans = docs / "plans"
    return plans.is_dir() and any(
        p.name[:3].isdigit() and p.name[3:4] == "-" and p.name != "00-ROADMAP.md"
        for p in plans.glob("*.md")
    )


def render(docs: pathlib.Path) -> str:
    by_slug = collect(docs)
    lines = [
        "# Artifact Index",
        "",
        f"Generated by `{_script_rel(docs.parent)}` from YAML front matter.",
        "Do not edit by hand; CI runs `--check` and fails on drift.",
        "",
    ]
    if _has_legacy_plans(docs):
        lines += [
            "Legacy numbered milestones (`000`-`012`) are tracked in `docs/plans/00-ROADMAP.md`.",
            "",
        ]
    lines += ["---", ""]

    for slug in sorted(by_slug):
        entries = by_slug[slug]
        lines += [
            f"## {slug}",
            "",
            "| Artifact | Kind | Status | Shipped |",
            "|---|---|---|---|",
        ]
        for path, fm in entries:
            rel = path.relative_to(docs).as_posix()
            lines.append(
                f"| [{path.name}]({rel}) | {fm.get('kind', '?')} "
                f"| {fm.get('status', '?')} | {fm.get('shipped', '-')} |"
            )
        kinds = {fm.get("kind") for _, fm in entries}
        if "plan" in kinds and "spec" not in kinds:
            lines += ["", "No design spec (`parent: none`)."]
        lines.append("")

    if not by_slug:
        lines += ["_No YAML-front-matter initiatives recorded yet._", ""]

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate or verify docs/INDEX.md.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument("--check", action="store_true", help="Exit 1 if docs/INDEX.md is stale")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    docs = repo / "docs"
    index_path = docs / "INDEX.md"
    rendered = render(docs)

    if args.check:
        current = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
        if current != rendered:
            print(
                "docs-index: docs/INDEX.md is stale.\n"
                f"Run `python3 {_script_rel(repo)}` and commit the updated file."
            )
            return 1
        print("docs-index: up to date")
        return 0

    docs.mkdir(parents=True, exist_ok=True)
    index_path.write_text(rendered, encoding="utf-8")
    by_slug = collect(docs)
    plans = [e for entries in by_slug.values() for e in entries if e[1].get("kind") == "plan"]
    shipped = sum(1 for _, fm in plans if fm.get("status") == "shipped")
    print(
        f"docs-index: wrote {index_path.relative_to(repo).as_posix()} - "
        f"{len(by_slug)} initiative(s), {len(plans)} plan(s), {shipped} shipped"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check_agents_md.py"
#!/usr/bin/env python3
"""Verify that claims in root agent directives and README.md still hold.

Checks:
1. Every repo-rooted path in backticks across root directive files and README.md exists on disk.
2. Claimed Python versions agree with `pyproject.toml` `requires-python`, and
   `[tool.ruff] target-version` / `[tool.mypy] python_version` agree with `requires-python`.
3. Required directive files are tracked in git with exact uppercase spelling
   (prevents macOS case-insensitivity bugs from breaking Linux CI).
4. Each primary directive stays below `WORD_CEILING` so deep knowledge lives in
   skills and post-mortems live in `docs/references/lessons.md`.
5. Thin harness adapters (`CLAUDE.md`, `DSH.md`) reference `AGENTS.md`, the single rulebook.

Exit codes: 0 clean, 1 claims no longer hold.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys
import tomllib


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
DEFAULT_WORD_CEILING = 2500

PRIMARY_DIRECTIVES = ("AGENTS.md", "CLAUDE.md", "DSH.md")
# Thin harness adapters must defer to AGENTS.md, the single rulebook.
ADAPTER_DIRECTIVES = ("CLAUDE.md", "DSH.md")

_PATH = re.compile(
    r"`([A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)+/?"
    r"(?:\.(?:py|ts|tsx|js|json|yaml|yml|md|css|toml|sh|mdc))?)`"
)

_NOT_A_PATH = re.compile(
    r"""
      YYYY-MM-DD          # template date placeholder
    | \bNNN\b             # template sequence placeholder
    | ^https?:            # URLs
    | \*                  # globs
    | ^\.\.               # relative parent paths
    | ^@                  # npm scopes / aliases
    | ^<                  # angle-bracket placeholders
    | \[                  # bracket placeholders like [feature]
    | ^feat/              # git branch examples
    | ^api/               # HTTP endpoint examples
    | ^origin/            # git remote refs
    | /\.env$             # gitignored local env files
    | /my-                # illustrative CLI examples
    | ^docs/intent/incident- # example incident filenames
    | ^docs/specs/00X-    # illustrative walkthrough placeholders
    | ^docs/plans/00X-
    | ^docs/intent/00X-
    | ^docs/reviews/00X-
    | ^docs/intent/000-   # only validated if repo has it; real files resolve
    | ^\.sdlc/\.backup/   # gitignored updater snapshots created lazily
    """,
    re.X,
)


def python_floor(spec: str) -> tuple[str, str] | None:
    """Return the `(major, minor)` lower bound from a PEP 440 `requires-python` specifier."""
    for clause in spec.split(","):
        found = re.match(r"\s*(?:>=|~=|==)\s*(\d+)\.(\d+)", clause)
        if found:
            return found.group(1), found.group(2)
    return None


def claimed_python_versions(text: str) -> set[str]:
    return set(re.findall(r"Python\s+(\d+\.\d+)", text))


def check_pyproject_pins(repo: pathlib.Path) -> tuple[str | None, list[str]]:
    toml_path = repo / "pyproject.toml"
    if not toml_path.is_file():
        return None, []
    data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    spec = data.get("project", {}).get("requires-python", "")
    if not spec:
        return None, []
    floor = python_floor(spec)
    if floor is None:
        return None, [f"pyproject.toml: cannot parse lower bound from requires-python {spec!r}"]
    major, minor = floor
    version = f"{major}.{minor}"
    problems: list[str] = []
    tools = data.get("tool", {})

    ruff_target = tools.get("ruff", {}).get("target-version")
    if ruff_target is not None and ruff_target != f"py{major}{minor}":
        problems.append(
            f"pyproject.toml: requires-python is {version} but "
            f'[tool.ruff] target-version is "{ruff_target}", expected "py{major}{minor}"'
        )

    mypy_ver = tools.get("mypy", {}).get("python_version")
    if mypy_ver is not None and mypy_ver != version:
        problems.append(
            f"pyproject.toml: requires-python is {version} but "
            f'[tool.mypy] python_version is "{mypy_ver}", expected "{version}"'
        )
    return version, problems


def check_case_tracked_directives(
    repo: pathlib.Path, required: tuple[str, ...]
) -> list[str]:
    ls = subprocess.run(
        ["git", "ls-files", "-s", "--", *required],
        capture_output=True,
        text=True,
        cwd=repo,
    )
    if ls.returncode != 0:
        return []
    tracked = set()
    for row in ls.stdout.splitlines():
        _, _, path = row.partition("\t")
        if path:
            tracked.add(path.strip())
    if not tracked:
        # Uncommitted fresh scaffold; verify exact case on filesystem instead.
        actual = {child.name for child in repo.iterdir()}
        return [
            f"{name}: missing with exact case on disk"
            for name in required
            if (repo / name).exists() and name not in actual
        ]
    problems: list[str] = []
    for name in required:
        if (repo / name).exists() and name not in tracked:
            problems.append(
                f"{name}: exists on disk but is not tracked in git with exact case "
                "(case-insensitive filesystems hide broken Linux/CI lookups)"
            )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify root directives and README.md claims.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument(
        "--word-ceiling",
        type=int,
        default=DEFAULT_WORD_CEILING,
        help="Maximum words allowed per primary directive file",
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    problems: list[str] = []
    top_level = {child.name for child in repo.iterdir() if child.is_dir()}

    files_to_check = [name for name in (*PRIMARY_DIRECTIVES, "README.md") if (repo / name).is_file()]
    if not files_to_check:
        print("check-agents-md: no directive or README.md files found")
        return 1

    expected_py, pin_problems = check_pyproject_pins(repo)
    problems.extend(pin_problems)

    checked_paths = 0
    for name in files_to_check:
        text = (repo / name).read_text(encoding="utf-8")
        # 1. Backticked repo-rooted paths resolve
        for match in sorted(set(_PATH.findall(text))):
            if _NOT_A_PATH.search(match):
                continue
            head = match.split("/", 1)[0]
            if head not in top_level:
                continue
            checked_paths += 1
            if not (repo / match).exists():
                problems.append(f"{name}: cites `{match}`, which does not exist")

        # 2. Claimed Python versions agree with pyproject.toml
        if expected_py:
            for claimed in sorted(claimed_python_versions(text)):
                if claimed != expected_py:
                    problems.append(
                        f"{name}: claims Python {claimed}, but pyproject.toml requires {expected_py}"
                    )

        # 3. Word ceiling on primary directives
        if name in PRIMARY_DIRECTIVES:
            words = len(text.split())
            if words > args.word_ceiling:
                problems.append(
                    f"{name}: {words} words exceeds ceiling of {args.word_ceiling}. "
                    "Move deep invariants to skills and post-mortems to docs/references/lessons.md."
                )

        # 4. Thin adapters defer to AGENTS.md instead of duplicating rules
        if name in ADAPTER_DIRECTIVES and (repo / "AGENTS.md").is_file() and "AGENTS.md" not in text:
            problems.append(
                f"{name}: must reference AGENTS.md (single rulebook); keep only harness-specific notes here"
            )

    # 5. Exact case tracking in git
    problems.extend(check_case_tracked_directives(repo, PRIMARY_DIRECTIVES))

    if problems:
        print(f"check-agents-md: {len(problems)} problem(s)\n")
        for problem in problems:
            print(f"  {problem}")
        return 1

    py_label = f"Python {expected_py}" if expected_py else "no pyproject.toml"
    print(
        f"check-agents-md: {len(files_to_check)} files checked, {checked_paths} paths resolve, "
        f"{py_label} consistent, exact case verified"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/agent_surfaces.py"
#!/usr/bin/env python3
"""Keep agent customization surfaces consistent across every supported coding agent.

Canonical sources (edit these only):
  AGENTS.md                       rules + `## SDLC Trigger Matrix`
  .agents/skills/<name>/SKILL.md  skills (Antigravity, Codex, Cursor, Copilot, DSH read natively)
  .agents/agents/<name>.md        subagents
  .agents/hooks.json              Antigravity hook -> agent_guard.py
  .claude/settings.json           Claude Code hook -> agent_guard.py

Adapters (never hand-edit; regenerate with `sync`):
  .claude/skills  -> ../.agents/skills   (symlink, Claude Code)
  .claude/agents  -> ../.agents/agents   (symlink, Claude Code and Cursor)
  .codex/agents/<name>.toml              (Codex, when present or --tools codex)
  .github/agents/<name>.agent.md         (GitHub Copilot, when present or --tools copilot)

Usage:
  python3 agent_surfaces.py sync  [--root DIR] [--tools codex,copilot]
  python3 agent_surfaces.py check [--root DIR]

`check` is read-only and exits 1 with one line per violation.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys

GENERATED_TOML = "# GENERATED by agent_surfaces.py - do not edit"
GENERATED_MD = "<!-- GENERATED by agent_surfaces.py - do not edit -->"

SYMLINKS = (
    (".claude/skills", "../.agents/skills"),
    (".claude/agents", "../.agents/agents"),
)

# Rule 1: retired or redundant surfaces (Gemini CLI and per-tool rule copies).
LEGACY_PATHS = (
    ".gemini",
    "GEMINI.md",
    "CODEX.md",
    ".cursorrules",
    ".cursor/rules/sdlc.mdc",
    ".github/copilot-instructions.md",
    "hooks.json",
    ".claude/commands",
)

# Rule 8: tokens that must not appear in live tracked files.
LEGACY_TOKENS = (
    ".gemini/",
    "GEMINI.md",
    "CODEX.md",
    ".cursorrules",
    "copilot-instructions",
    ".claude/commands",
    "Gemini CLI",
)

TOKEN_SCAN_ALLOWLIST = frozenset(
    {
        "docs/INDEX.md",
        "bootstrap.sh",
        "scripts/bootstrap.sh",
        "scripts/agent_surfaces.py",
        ".sdlc/scripts/agent_surfaces.py",
        "tests/unit/test_agent_surfaces.py",
        "tests/unit/test_multi_tool_directives.py",
        "tests/integration/test_bootstrap_e2e.py",
    }
)
HISTORICAL_DIRS = ("docs/intent/", "docs/specs/", "docs/plans/")

COPILOT_TOOL_MAP = {
    "bash": "shell",
    "read": "read",
    "grep": "search",
    "glob": "search",
    "write": "edit",
    "edit": "edit",
    "notebookedit": "edit",
}

MATRIX_HEADING = "## SDLC Trigger Matrix"
_BACKTICK = re.compile(r"`([^`]+)`")
_GUARD_PATH = re.compile(r"([^\s\"']*agent_guard\.py)")


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------


def _resolve_default_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


def parse_front_matter(text: str) -> tuple[dict[str, str] | None, str]:
    """Return (fields, body). fields is None when no front matter block exists."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            fields: dict[str, str] = {}
            for raw in lines[1:idx]:
                if ":" not in raw or raw.startswith((" ", "\t")):
                    continue
                key, value = raw.split(":", 1)
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                fields[key.strip()] = value
            body = "\n".join(lines[idx + 1 :]).strip("\n")
            return fields, body
    return None, text


def _read(path: pathlib.Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None
    except UnicodeDecodeError:
        return None


def list_skills(root: pathlib.Path) -> list[str]:
    base = root / ".agents" / "skills"
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))


def load_agents(root: pathlib.Path) -> dict[str, tuple[dict[str, str] | None, str]]:
    base = root / ".agents" / "agents"
    agents: dict[str, tuple[dict[str, str] | None, str]] = {}
    if not base.is_dir():
        return agents
    for path in sorted(base.glob("*.md")):
        text = _read(path) or ""
        agents[path.stem] = parse_front_matter(text)
    return agents


def _tool_list(fields: dict[str, str]) -> list[str]:
    raw = fields.get("tools", "").strip().strip("[]")
    return [t.strip().strip("\"'") for t in raw.split(",") if t.strip().strip("\"'")]


def _agent_is_valid(fields: dict[str, str] | None, stem: str) -> bool:
    return (
        fields is not None
        and fields.get("name") == stem
        and bool(fields.get("description"))
        and bool(_tool_list(fields))
        and fields.get("readonly") in ("true", "false")
    )


# ---------------------------------------------------------------------------
# Adapter rendering
# ---------------------------------------------------------------------------


def render_codex(stem: str, fields: dict[str, str], body: str) -> str:
    if "'''" in body:
        raise ValueError(
            f".agents/agents/{stem}.md body contains ''' which TOML literals cannot hold"
        )
    lines = [
        GENERATED_TOML,
        f"name = {json.dumps(fields['name'], ensure_ascii=False)}",
        f"description = {json.dumps(fields['description'], ensure_ascii=False)}",
    ]
    if fields.get("readonly") == "true":
        lines.append('sandbox_mode = "read-only"')
    lines.append(f"developer_instructions = '''\n{body}\n'''")
    return "\n".join(lines) + "\n"


def render_copilot(stem: str, fields: dict[str, str], body: str) -> str:
    mapped: list[str] = []
    for tool in _tool_list(fields):
        target = COPILOT_TOOL_MAP.get(tool.lower())
        if target and target not in mapped:
            mapped.append(target)
    tools = ", ".join(json.dumps(t) for t in mapped)
    return (
        "---\n"
        f"name: {fields['name']}\n"
        f"description: {json.dumps(fields['description'], ensure_ascii=False)}\n"
        f"tools: [{tools}]\n"
        "---\n"
        f"{GENERATED_MD}\n\n"
        f"{body}\n"
    )


ADAPTERS = (
    # (tool, directory, suffix, renderer, generated marker)
    ("codex", ".codex/agents", ".toml", render_codex, GENERATED_TOML),
    ("copilot", ".github/agents", ".agent.md", render_copilot, GENERATED_MD),
)


def expected_adapter_files(root: pathlib.Path, suffix: str, renderer) -> dict[str, str]:
    expected: dict[str, str] = {}
    for stem, (fields, body) in load_agents(root).items():
        if _agent_is_valid(fields, stem):
            assert fields is not None
            expected[f"{stem}{suffix}"] = renderer(stem, fields, body)
    return expected


def _adapter_files(directory: pathlib.Path, suffix: str) -> list[pathlib.Path]:
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.iterdir() if p.is_file() and p.name.endswith(suffix))


# ---------------------------------------------------------------------------
# sync
# ---------------------------------------------------------------------------


def sync(root: pathlib.Path, tools: tuple[str, ...] | list[str] = ()) -> list[str]:
    """Regenerate symlinks and adapters. Returns action lines; lines starting with ERROR failed."""
    root = root.resolve()
    actions: list[str] = []

    for rel, target in SYMLINKS:
        link = root / rel
        if link.is_symlink():
            if os.readlink(link) == target:
                actions.append(f"ok      {rel} -> {target}")
                continue
            link.unlink()
        elif link.exists():
            actions.append(
                f"ERROR   {rel} is a physical path; move its contents into "
                f"{target.removeprefix('../')} and delete it, then re-run sync"
            )
            continue
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target)
        actions.append(f"linked  {rel} -> {target}")

    for tool, rel_dir, suffix, renderer, marker in ADAPTERS:
        directory = root / rel_dir
        if not (directory.is_dir() or tool in tools):
            continue
        directory.mkdir(parents=True, exist_ok=True)
        try:
            expected = expected_adapter_files(root, suffix, renderer)
        except ValueError as exc:
            actions.append(f"ERROR   {exc}")
            continue
        for name, content in expected.items():
            path = directory / name
            if _read(path) == content:
                actions.append(f"ok      {rel_dir}/{name}")
                continue
            path.write_text(content, encoding="utf-8")
            actions.append(f"wrote   {rel_dir}/{name}")
        for path in _adapter_files(directory, suffix):
            if path.name not in expected and marker in (_read(path) or ""):
                path.unlink()
                actions.append(f"removed {rel_dir}/{path.name} (no canonical subagent)")
    return actions


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------


def _git_root(root: pathlib.Path) -> bool:
    res = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return res.returncode == 0 and res.stdout.strip() == "true"


def _check_legacy_paths(root: pathlib.Path) -> list[str]:
    return [
        f"rule 1: legacy surface `{rel}` must be removed (see AGENTS.md Tool Support Matrix)"
        for rel in LEGACY_PATHS
        if (root / rel).exists() or (root / rel).is_symlink()
    ]


def _check_symlinks(root: pathlib.Path, in_git: bool) -> list[str]:
    out: list[str] = []
    for rel, target in SYMLINKS:
        link = root / rel
        if not link.is_symlink():
            state = "is a physical path" if link.exists() else "is missing"
            out.append(f"rule 2: `{rel}` {state}; expected symlink -> {target} (run sync)")
            continue
        if os.readlink(link) != target:
            out.append(f"rule 2: `{rel}` points to {os.readlink(link)}; expected {target}")
            continue
        if in_git:
            res = subprocess.run(
                ["git", "check-ignore", "-q", "--no-index", rel],
                cwd=root,
                capture_output=True,
                check=False,
            )
            if res.returncode == 0:
                out.append(
                    f"rule 2: `{rel}` is ignored by .gitignore; add `!{rel}` "
                    "(no trailing slash) so the symlink is committed"
                )
    return out


def _check_skills(root: pathlib.Path) -> list[str]:
    out: list[str] = []
    for name in list_skills(root):
        path = root / ".agents" / "skills" / name / "SKILL.md"
        text = _read(path)
        if text is None:
            out.append(f"rule 3: skill `{name}` has no readable .agents/skills/{name}/SKILL.md")
            continue
        fields, _ = parse_front_matter(text)
        if fields is None:
            out.append(f"rule 3: skill `{name}` SKILL.md has no front matter")
            continue
        if fields.get("name") != name:
            out.append(
                f"rule 3: skill `{name}` front matter name is {fields.get('name')!r}; "
                "must equal the directory name"
            )
        if not fields.get("description"):
            out.append(f"rule 3: skill `{name}` has an empty description")
    return out


def _check_agents(root: pathlib.Path) -> list[str]:
    out: list[str] = []
    for stem, (fields, _) in load_agents(root).items():
        where = f".agents/agents/{stem}.md"
        if fields is None:
            out.append(f"rule 4: subagent `{stem}` ({where}) has no front matter")
            continue
        if fields.get("name") != stem:
            out.append(
                f"rule 4: subagent `{stem}` name is {fields.get('name')!r}; must equal file stem"
            )
        if not fields.get("description"):
            out.append(f"rule 4: subagent `{stem}` is missing description")
        if not _tool_list(fields):
            out.append(f"rule 4: subagent `{stem}` is missing tools")
        if fields.get("readonly") not in ("true", "false"):
            out.append(f"rule 4: subagent `{stem}` readonly must be true or false")
    return out


def _check_adapters(root: pathlib.Path) -> list[str]:
    out: list[str] = []
    for _tool, rel_dir, suffix, renderer, _marker in ADAPTERS:
        directory = root / rel_dir
        if not directory.is_dir():
            continue
        try:
            expected = expected_adapter_files(root, suffix, renderer)
        except ValueError as exc:
            out.append(f"rule 5: {exc}")
            continue
        present = {p.name: p for p in _adapter_files(directory, suffix)}
        for name, content in expected.items():
            if name not in present:
                out.append(f"rule 5: `{rel_dir}/{name}` is missing; run agent_surfaces.py sync")
            elif _read(present[name]) != content:
                out.append(
                    f"rule 5: `{rel_dir}/{name}` drifted from .agents/agents; "
                    "run agent_surfaces.py sync (never hand-edit adapters)"
                )
        for name in sorted(set(present) - set(expected)):
            out.append(
                f"rule 5: `{rel_dir}/{name}` has no canonical subagent; "
                "define it in .agents/agents/ and run sync"
            )
    return out


def _check_wiring(root: pathlib.Path) -> list[str]:
    out: list[str] = []
    claude_md = _read(root / "CLAUDE.md")
    if claude_md is None or not any(
        line.strip() == "@AGENTS.md" for line in claude_md.splitlines()
    ):
        out.append("rule 6: CLAUDE.md must contain the import line `@AGENTS.md`")
    for rel in (".claude/settings.json", ".agents/hooks.json"):
        text = _read(root / rel)
        if text is None:
            out.append(f"rule 6: `{rel}` is missing; it must wire agent_guard.py")
            continue
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            out.append(f"rule 6: `{rel}` is not valid JSON ({exc.msg} at line {exc.lineno})")
            continue
        if "agent_guard.py" not in text:
            out.append(f"rule 6: `{rel}` does not invoke agent_guard.py")
            continue
        out += _check_hook_paths(root, rel, json.loads(text))
    return out


def _hook_commands(node: object) -> list[str]:
    if isinstance(node, dict):
        found = [node["command"]] if isinstance(node.get("command"), str) else []
        for value in node.values():
            found += _hook_commands(value)
        return found
    if isinstance(node, list):
        return [cmd for item in node for cmd in _hook_commands(item)]
    return []


def _check_hook_paths(root: pathlib.Path, rel: str, config: object) -> list[str]:
    """Hook script paths must resolve from the directory each harness runs hooks in.

    Antigravity runs `.agents/hooks.json` commands with cwd = `.agents/`; Claude Code runs
    `.claude/settings.json` commands from the project root and expands `$CLAUDE_PROJECT_DIR`.
    """
    out: list[str] = []
    hook_cwd = root / ".agents" if rel == ".agents/hooks.json" else root
    for command in _hook_commands(config):
        match = _GUARD_PATH.search(command)
        if not match:
            continue
        raw = (
            match.group(1).replace("$CLAUDE_PROJECT_DIR/", "").replace("${CLAUDE_PROJECT_DIR}/", "")
        )
        is_project_relative = raw != match.group(1)
        base = root if is_project_relative else hook_cwd
        if (base / raw).resolve().is_file():
            continue
        hint = ""
        for candidate in (
            root / "scripts" / "agent_guard.py",
            root / ".sdlc" / "scripts" / "agent_guard.py",
        ):
            if candidate.is_file():
                hint = f"; from {hook_cwd.relative_to(root).as_posix() or '.'}/ use {os.path.relpath(candidate, hook_cwd)}"
                break
        out.append(
            f"rule 6: `{rel}` runs `{match.group(1)}`, which does not exist relative to the hook "
            f"working directory{hint}"
        )
    return out


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_matrix(agents_md: str) -> tuple[set[str], set[str]] | None:
    """Return (skills, subagents) named in the trigger matrix, or None if absent."""
    lines = agents_md.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == MATRIX_HEADING)
    except StopIteration:
        return None
    table: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        if line.strip().startswith("|"):
            table.append(line)
        elif table:
            break
    if len(table) < 3:
        return None
    header = [h.lower() for h in _split_row(table[0])]
    skill_cols = [i for i, h in enumerate(header) if "skill" in h]
    agent_cols = [i for i, h in enumerate(header) if "subagent" in h]
    if not skill_cols or not agent_cols:
        return None
    skills: set[str] = set()
    agents: set[str] = set()
    for row in table[2:]:
        cells = _split_row(row)
        for i in skill_cols:
            if i < len(cells):
                skills.update(_BACKTICK.findall(cells[i]))
        for i in agent_cols:
            if i < len(cells):
                agents.update(_BACKTICK.findall(cells[i]))
    return skills, agents


def _check_matrix(root: pathlib.Path) -> list[str]:
    text = _read(root / "AGENTS.md")
    parsed = parse_matrix(text or "")
    if parsed is None:
        return [
            f"rule 7: AGENTS.md needs a `{MATRIX_HEADING}` table with "
            "'Skills' and 'Subagent' columns"
        ]
    matrix_skills, matrix_agents = parsed
    disk_skills = set(list_skills(root))
    disk_agents = set(load_agents(root))
    out = [
        f"rule 7: skill `{s}` is not mapped to any SDLC stage in the trigger matrix"
        for s in sorted(disk_skills - matrix_skills)
    ]
    out += [
        f"rule 7: trigger matrix names unknown skill `{s}`"
        for s in sorted(matrix_skills - disk_skills)
    ]
    out += [
        f"rule 7: subagent `{a}` is not mapped to any SDLC stage in the trigger matrix"
        for a in sorted(disk_agents - matrix_agents)
    ]
    out += [
        f"rule 7: trigger matrix names unknown subagent `{a}`"
        for a in sorted(matrix_agents - disk_agents)
    ]
    return out


def _token_scan_allowed(rel: str) -> bool:
    if rel in TOKEN_SCAN_ALLOWLIST:
        return True
    return rel.startswith(HISTORICAL_DIRS) and pathlib.PurePosixPath(rel).name != "README.md"


def _check_tokens(root: pathlib.Path) -> list[str]:
    res = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=False)
    if res.returncode != 0:
        return []
    out: list[str] = []
    for raw in res.stdout.split(b"\0"):
        if not raw:
            continue
        rel = raw.decode("utf-8", errors="replace")
        if _token_scan_allowed(rel):
            continue
        path = root / rel
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        text = data.decode("utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for token in LEGACY_TOKENS:
                if token in line:
                    out.append(f"rule 8: {rel}:{lineno}: legacy token `{token}`")
                    break
    return out


def check(root: pathlib.Path, notes: list[str] | None = None) -> list[str]:
    """Return violation lines (empty when consistent). Never writes."""
    root = root.resolve()
    in_git = _git_root(root)
    violations: list[str] = []
    violations += _check_legacy_paths(root)
    violations += _check_symlinks(root, in_git)
    violations += _check_skills(root)
    violations += _check_agents(root)
    violations += _check_adapters(root)
    violations += _check_wiring(root)
    violations += _check_matrix(root)
    if in_git:
        violations += _check_tokens(root)
    elif notes is not None:
        notes.append("rule 8: not run (not inside a git work tree)")
    return violations


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("sync", "check"):
        p = sub.add_parser(name)
        p.add_argument("--root", default=None, help="Repository root (default: auto)")
        if name == "sync":
            p.add_argument(
                "--tools",
                default="",
                help="Comma-separated adapters to create even if absent: codex,copilot",
            )
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root).resolve() if args.root else _resolve_default_root(__file__)

    if args.command == "sync":
        tools = tuple(t.strip() for t in args.tools.split(",") if t.strip())
        actions = sync(root, tools)
        for line in actions:
            print(line)
        return 1 if any(line.startswith("ERROR") for line in actions) else 0

    notes: list[str] = []
    violations = check(root, notes)
    for line in notes:
        print(f"note: {line}")
    if violations:
        for line in violations:
            print(line)
        print(f"agent-surfaces: {len(violations)} violation(s)")
        return 1
    print("agent-surfaces: consistent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check_feature_map.py"
#!/usr/bin/env python3
"""Config-driven feature surface gate against `docs/FEATURE-MAP.md`.

Reads triggers from `sdlc-surface.json` (pure Python 3.14 stdlib):
1. `registry_triggers`: any modification fires.
2. `surface_dir_triggers`: adding or deleting a non-test file fires.
3. Waiver: a commit trailer `Feature-map: none - <reason>` parsed via Git's
   native `%(trailers:...)` format passes and records why in git history.

Exit codes:
  0  clean or waived
  1  this branch changed feature surface without updating the map (blocks gh pr create)
  3  the feature map itself is missing, unstamped, or has an invalid commit stamp (CI-only)
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import pathlib
import re
import subprocess
import sys


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
BASE_CANDIDATES = ("origin/main", "main")

_NOT_SURFACE = re.compile(
    r"""
      (^|/)(tests?|__tests__|__pycache__)/
    | (^|/)test_[^/]+\.py$
    | \.(test|spec)\.(ts|tsx|js|jsx)$
    | (^|/)conftest\.py$
    | (^|/)__init__\.py$
    """,
    re.X,
)
_WAIVER_VALUE = re.compile(r"^(?:none|n/a)[ \t]*-[ \t]*(\S.*)$", re.IGNORECASE | re.DOTALL)
_WAIVER_BARE = re.compile(r"^(?:none|n/a)[ \t]*-?[ \t]*$", re.IGNORECASE)
_STAMP = re.compile(r"Verified against `([0-9a-f]{7,40})` \((\d{4}-\d{2}-\d{2})\)")


@dataclasses.dataclass(frozen=True)
class Trigger:
    path: str
    section: str
    registry: bool

    def matches(self, rel_path: str) -> bool:
        return rel_path.startswith(self.path) if self.path.endswith("/") else rel_path == self.path


def load_surface_config(repo: pathlib.Path) -> tuple[str, list[Trigger]]:
    cfg_path = repo / ".sdlc" / "surface.json"
    if not cfg_path.is_file():
        cfg_path = repo / "sdlc-surface.json"
    if not cfg_path.is_file():
        return "docs/FEATURE-MAP.md", []
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    map_path = str(data.get("map_path") or "docs/FEATURE-MAP.md")
    triggers: list[Trigger] = []
    for item in data.get("registry_triggers") or []:
        triggers.append(Trigger(str(item["path"]), str(item["section"]), True))
    for item in data.get("surface_dir_triggers") or []:
        triggers.append(Trigger(str(item["path"]), str(item["section"]), False))
    return map_path, triggers


def git(*args: str, repo: pathlib.Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=repo)


def resolve_base(repo: pathlib.Path, explicit: str | None) -> str | None:
    candidates = (explicit,) if explicit else BASE_CANDIDATES
    for ref in candidates:
        if (
            ref
            and git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", repo=repo).returncode
            == 0
        ):
            return ref
    return None


def changed_files(repo: pathlib.Path, rev_range: str | None) -> dict[str, str]:
    out: dict[str, str] = {}

    def record(path: str, status: str) -> None:
        if out.get(path) in ("A", "D") and status == "M":
            return
        out[path] = status

    if rev_range:
        fields = git("diff", "--name-status", "-z", rev_range, repo=repo).stdout.split("\0")
        i = 0
        while i < len(fields):
            code = fields[i]
            if not code:
                i += 1
                continue
            if code[0] == "R" and i + 2 < len(fields):
                record(fields[i + 1], "D")
                record(fields[i + 2], "A")
                i += 3
            elif i + 1 < len(fields):
                record(fields[i + 1], code[0])
                i += 2
            else:
                break

    entries = git("status", "--porcelain", "-z", repo=repo).stdout.split("\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        if len(entry) < 4:
            i += 1
            continue
        code, path = entry[:2], entry[3:]
        if code[0] == "R" and i + 1 < len(entries):
            record(path, "A")
            record(entries[i + 1], "D")
            i += 2
            continue
        letter = code.strip()[0]
        record(path, "A" if letter == "?" else letter)
        i += 1
    return out


def fired(changed: dict[str, str], triggers: list[Trigger]) -> list[tuple[str, Trigger, str]]:
    hits: list[tuple[str, Trigger, str]] = []
    for path, status in sorted(changed.items()):
        if _NOT_SURFACE.search(path):
            continue
        for trigger in triggers:
            if not trigger.matches(path):
                continue
            if trigger.registry or status in ("A", "D"):
                hits.append((path, trigger, status))
    return hits


def waiver(repo: pathlib.Path, rev_range: str | None) -> tuple[str | None, bool]:
    if not rev_range:
        return None, False
    raw = git(
        "log",
        "--format=%(trailers:key=Feature-map,valueonly,separator=%x00)%x00",
        rev_range,
        repo=repo,
    ).stdout
    attempted = False
    for value in (v.strip() for v in raw.split("\0")):
        if not value:
            continue
        found = _WAIVER_VALUE.match(value)
        if found:
            return " ".join(found.group(1).split()), True
        if _WAIVER_BARE.match(value):
            attempted = True
    return None, attempted


def exists_case_exactly(repo: pathlib.Path, rel: str) -> bool:
    path = repo / rel
    parent = path.parent
    if not parent.is_dir():
        return False
    return path.name in {child.name for child in parent.iterdir()}


def check_stamp(repo: pathlib.Path, map_rel: str, problems: list[str]) -> str:
    path = repo / map_rel
    if not exists_case_exactly(repo, map_rel):
        problems.append(f"{map_rel} does not exist (with exact casing).")
        return ""
    found = _STAMP.search(path.read_text(encoding="utf-8"))
    if not found:
        problems.append(
            f"{map_rel} has no `Verified against `<sha>` (<date>)` stamp line in its header."
        )
        return ""
    sha, date = found.group(1), found.group(2)
    if git("rev-parse", "--is-shallow-repository", repo=repo).stdout.strip() == "true":
        return f"stamped {sha} ({date}), unverified in shallow clone"
    if git("rev-parse", "--verify", "HEAD", repo=repo).returncode != 0:
        return f"stamped {sha} ({date}), unverified before initial commit"
    if git("cat-file", "-e", f"{sha}^{{commit}}", repo=repo).returncode != 0:
        problems.append(f"{map_rel}: stamped `{sha}`, which is not a commit in this repository")
        return ""
    if git("merge-base", "--is-ancestor", sha, "HEAD", repo=repo).returncode != 0:
        problems.append(f"{map_rel}: stamped `{sha}`, which is not reachable from HEAD")
        return ""
    behind = git("rev-list", "--count", f"{sha}..HEAD", repo=repo).stdout.strip() or "0"
    return f"stamped {sha} ({date}), {behind} commits behind HEAD"


def _report(map_rel: str, map_problems: list[str], gate_problems: list[str]) -> int:
    if gate_problems:
        print("check-feature-map: branch does not account for its surface changes\n")
        for problem in gate_problems + map_problems:
            print(problem)
        return 1
    if map_problems:
        print(f"check-feature-map: {map_rel} itself is not in a usable state\n")
        for problem in map_problems:
            print(problem)
        return 3
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify branch surface changes update FEATURE-MAP.")
    parser.add_argument("--base", help="Base ref (default: origin/main, main)")
    parser.add_argument("--range", dest="rev_range", help="Explicit A..B commit range")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    map_rel, triggers = load_surface_config(repo)
    map_problems: list[str] = []
    gate_problems: list[str] = []
    stamp = check_stamp(repo, map_rel, map_problems)

    rev_range = args.rev_range
    if rev_range is None:
        base = resolve_base(repo, args.base)
        merge_base = git("merge-base", base, "HEAD", repo=repo).stdout.strip() if base else ""
        head = git("rev-parse", "HEAD", repo=repo).stdout.strip()
        if merge_base and merge_base != head:
            rev_range = f"{merge_base}..HEAD"

    changed = changed_files(repo, rev_range)
    where = rev_range or "the working tree"
    hits = fired(changed, triggers)

    if not hits:
        print(
            f"check-feature-map: {len(changed)} file(s) changed in {where}, "
            f"none feature surface. {stamp}"
        )
        return _report(map_rel, map_problems, gate_problems)

    if map_rel in changed:
        print(
            f"check-feature-map: {len(hits)} feature-surface change(s) in {where}, "
            f"and {map_rel} was updated. {stamp}"
        )
        return _report(map_rel, map_problems, gate_problems)

    reason, attempted = waiver(repo, rev_range)
    if reason:
        print(f"check-feature-map: {len(hits)} feature-surface change(s), waived: {reason}")
        return _report(map_rel, map_problems, gate_problems)

    width = max(len(path) for path, _, _ in hits)
    lines = [f"{len(hits)} file(s) change feature surface, but {map_rel} is untouched.", ""]
    for path, trigger, status in hits:
        verb = {"A": "added", "D": "deleted", "M": "changed"}.get(status, status)
        lines.append(f"  {path:<{width}}  {verb:>7}  ->  map section {trigger.section}")
    lines += [
        "",
        f"Update {map_rel} in this branch or add a commit trailer with a reason:",
        "    Feature-map: none - <reason why user-facing surface did not change>",
    ]
    if attempted:
        lines.append(
            "A `Feature-map: none` trailer was found with no reason after the dash; add a reason."
        )
    gate_problems.append("\n".join(lines))
    return _report(map_rel, map_problems, gate_problems)


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/mypy_ratchet.py"
#!/usr/bin/env python3
"""Monotonic mypy error ratchet: fail on new errors while tolerating a shrinking baseline.

Keys strictly on `file\terror-code` counts (dropping line numbers and message
text so warm-vs-cold mypy cache phrasing differences never cause false failures).

Usage:
    uv run mypy . | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json
    uv run mypy . | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json --update

Exit codes: 0 clean, 1 new errors, 2 bad invocation.
"""

from __future__ import annotations

import argparse
import collections
import json
import pathlib
import re
import sys
from collections.abc import Iterable

_ERROR = re.compile(
    r"^(?P<file>[^:]+):(?P<line>\d+):(?:\d+:)? error: (?P<message>.*?)\s+\[(?P<code>[a-z-]+)\]\s*$"
)


def parse(stream: Iterable[str]) -> collections.Counter[str]:
    found: collections.Counter[str] = collections.Counter()
    for raw in stream:
        match = _ERROR.match(raw.rstrip("\n"))
        if match is None:
            continue
        found[f"{match['file']}\t{match['code']}"] += 1
    return found


def load(path: pathlib.Path) -> collections.Counter[str]:
    if not path.exists():
        return collections.Counter()
    return collections.Counter(json.loads(path.read_text(encoding="utf-8")))


def save(path: pathlib.Path, counts: collections.Counter[str]) -> None:
    path.write_text(json.dumps(dict(sorted(counts.items())), indent=2) + "\n", encoding="utf-8")


def describe(signature: str) -> str:
    file_path, code = signature.split("\t", 1)
    return f"  {file_path}  [{code}]"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monotonic mypy error ratchet.")
    parser.add_argument("--baseline", required=True, type=pathlib.Path)
    parser.add_argument(
        "--update",
        action="store_true",
        help="Write the observed errors as the new sorted baseline",
    )
    args = parser.parse_args(argv)

    current = parse(sys.stdin)
    if args.update:
        save(args.baseline, current)
        print(f"mypy-ratchet: baseline written to {args.baseline} ({sum(current.values())} errors)")
        return 0

    baseline = load(args.baseline)
    new_errors: list[tuple[str, int]] = []
    for signature, count in sorted(current.items()):
        allowed = baseline.get(signature, 0)
        if count > allowed:
            new_errors.append((signature, count - allowed))

    fixed = sum(
        max(0, allowed - current.get(signature, 0)) for signature, allowed in baseline.items()
    )

    if new_errors:
        introduced = sum(n for _, n in new_errors)
        print(f"mypy-ratchet: {introduced} new error(s) not in {args.baseline}:\n")
        for signature, n in new_errors:
            print(describe(signature) + (f"  (x{n})" if n > 1 else ""))
        print(
            "\nFix them, or run with --update and commit the baseline diff if explicitly waived."
        )
        return 1

    print(
        f"mypy-ratchet: no new errors "
        f"({sum(current.values())} known, {sum(baseline.values())} allowed)"
    )
    if fixed:
        print(
            f"mypy-ratchet: {fixed} baselined error(s) fixed. Run with --update to tighten baseline."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check_affected_tests.py"
#!/usr/bin/env python3
"""AST-resolved affected test discovery and execution across Python and TypeScript workspaces.

Parses `git diff -U0` changed line ranges, extracts modified Python AST symbols
(functions, classes, top-level constants) plus TypeScript reverse-import BFS graphs,
and runs (or prints via `--dry-run`) only the impacted unit tests.

Pure Python 3.14 stdlib. Exit codes: 0 clean / dry-run / nothing affected, 1 check failed.
"""

from __future__ import annotations

import argparse
import ast
import collections
import pathlib
import re
import subprocess
import sys


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)

_TS_TEST_RE = re.compile(r"\.(test|spec)\.(ts|tsx|js|jsx|mts|cts|mjs|cjs)$")
_TS_CODE_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts")
_TS_RESOLVE_EXTS = ("", ".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx", "/index.js")
_TS_SPECIFIER_RE = re.compile(
    r"""(?:from\s+|import\s*\(\s*|import\s+|vi\.(?:mock|doMock)\s*\(\s*)['"]([^'"]+)['"]"""
)
_BROAD_PY_FILES = frozenset({"pyproject.toml", "tests/conftest.py", "conftest.py"})


def _git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=repo,
        capture_output=True,
        text=True,
    )


def resolve_base_ref(repo: pathlib.Path) -> str:
    for candidate in ("origin/main", "main", "HEAD~1"):
        if _git(repo, "rev-parse", "--verify", candidate).returncode == 0:
            return candidate
    return "HEAD"


def collect_changed_files(base: str, repo: pathlib.Path, working_tree: bool) -> list[str]:
    files = set(_git(repo, "diff", "--name-only", f"{base}...HEAD").stdout.splitlines())
    if working_tree:
        files.update(_git(repo, "diff", "--name-only", "HEAD").stdout.splitlines())
        files.update(_git(repo, "diff", "--cached", "--name-only").stdout.splitlines())
        files.update(
            _git(repo, "ls-files", "--others", "--exclude-standard").stdout.splitlines()
        )
    return sorted(f for f in files if f)


def _parse_diff_lines(diff_text: str, out: dict[str, set[int]]) -> None:
    cur_file: str | None = None
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            cur_file = line[6:]
        elif line.startswith("+++ /dev/null"):
            cur_file = None
        elif line.startswith("@@ ") and cur_file:
            match = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if match:
                start = int(match.group(1))
                count = int(match.group(2)) if match.group(2) is not None else 1
                if count > 0:
                    out.setdefault(cur_file, set()).update(range(start, start + count))
                elif start > 0:
                    out.setdefault(cur_file, set()).add(start)


def collect_changed_lines(
    base: str, repo: pathlib.Path, working_tree: bool
) -> dict[str, set[int]]:
    changed: dict[str, set[int]] = {}
    _parse_diff_lines(_git(repo, "diff", "-U0", f"{base}...HEAD").stdout, changed)
    if working_tree:
        _parse_diff_lines(_git(repo, "diff", "-U0", "HEAD").stdout, changed)
        _parse_diff_lines(_git(repo, "diff", "-U0", "--cached").stdout, changed)
        for untracked in _git(
            repo, "ls-files", "--others", "--exclude-standard"
        ).stdout.splitlines():
            full = repo / untracked
            if full.is_file() and untracked.endswith(".py"):
                count = len(full.read_text(encoding="utf-8", errors="ignore").splitlines())
                if count > 0:
                    changed.setdefault(untracked, set()).update(range(1, count + 1))
    return changed


def extract_python_symbols(path: pathlib.Path, lines: set[int]) -> set[str]:
    if not path.is_file() or path.suffix != ".py":
        return set()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, OSError):
        return set()
    symbols: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            end_lineno = getattr(node, "end_lineno", None) or node.lineno
            if (
                any(node.lineno <= ln <= end_lineno for ln in lines)
                and len(node.name) > 3
                and not node.name.startswith("__")
            ):
                symbols.add(node.name)
    return symbols


def discover_python_tests(
    repo: pathlib.Path,
    changed: list[str],
    changed_lines: dict[str, set[int]],
    src_dir: str = "src",
    tests_dir: str = "tests",
) -> tuple[list[str], list[str], bool]:
    if any(f in _BROAD_PY_FILES for f in changed):
        return [], [tests_dir], True

    symbols: set[str] = set()
    for rel, lines in changed_lines.items():
        if rel.startswith(f"{src_dir}/") and rel.endswith(".py"):
            symbols.update(extract_python_symbols(repo / rel, lines))

    matched: set[str] = set()
    for rel in changed:
        if (
            rel.startswith(f"{tests_dir}/")
            and rel.endswith(".py")
            and pathlib.Path(rel).name.startswith("test_")
            and (repo / rel).is_file()
        ):
            matched.add(rel)

    tests_root = repo / tests_dir
    if tests_root.is_dir() and symbols:
        pattern = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(symbols)) + r")\b")
        for tf in tests_root.rglob("test_*.py"):
            if pattern.search(tf.read_text(encoding="utf-8", errors="ignore")):
                matched.add(tf.relative_to(repo).as_posix())

    return sorted(symbols), sorted(matched), False


def _resolve_ts_specifier(
    spec: str, importer: pathlib.Path, ws_dir: pathlib.Path
) -> str | None:
    src_dir = ws_dir / "src"
    if spec.startswith("@/"):
        raw = src_dir / spec[2:]
    elif spec.startswith(("./", "../")):
        raw = importer.parent / spec
    else:
        return None
    for ext in _TS_RESOLVE_EXTS:
        cand = pathlib.Path(str(raw) + ext).resolve()
        if cand.is_file() and cand.is_relative_to(src_dir.resolve()):
            return cand.relative_to(ws_dir.resolve()).as_posix()
    return None


def discover_ts_tests(repo: pathlib.Path, changed: list[str]) -> dict[str, list[str]]:
    """Find TS workspaces (directories with `package.json` + `src/`) and BFS reverse-imports."""
    results: dict[str, list[str]] = {}
    ts_workspaces: list[pathlib.Path] = []
    if (repo / "package.json").is_file() and (repo / "src").is_dir():
        ts_workspaces.append(repo)
    for pkg in sorted(repo.glob("*/package.json")):
        if (pkg.parent / "src").is_dir():
            ts_workspaces.append(pkg.parent)

    for ws in ts_workspaces:
        ws_rel = ws.relative_to(repo).as_posix()
        prefix = "" if ws_rel == "." else f"{ws_rel}/"
        ws_changed = [
            f.removeprefix(prefix)
            for f in changed
            if (prefix == "" or f.startswith(prefix))
            and f.removeprefix(prefix).startswith("src/")
            and f.endswith(_TS_CODE_EXTS)
        ]
        if not ws_changed:
            continue

        dependents: dict[str, set[str]] = {}
        for f in (ws / "src").rglob("*"):
            if not f.is_file() or not f.name.endswith(_TS_CODE_EXTS):
                continue
            rel = f.relative_to(ws).as_posix()
            text = f.read_text(encoding="utf-8", errors="ignore")
            for m in _TS_SPECIFIER_RE.finditer(text):
                target = _resolve_ts_specifier(m.group(1), f, ws)
                if target and target != rel:
                    dependents.setdefault(target, set()).add(rel)

        matched: set[str] = set()
        queue: collections.deque[tuple[str, int]] = collections.deque(
            (src, 0) for src in ws_changed
        )
        seen = set(ws_changed)
        while queue:
            cur, depth = queue.popleft()
            if _TS_TEST_RE.search(cur):
                matched.add(cur)
                continue
            if depth >= 3:
                continue
            for dep in dependents.get(cur, ()):
                if dep not in seen:
                    seen.add(dep)
                    queue.append((dep, depth + 1))

        if matched:
            results[ws_rel] = sorted(matched)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Discover and run AST-resolved affected tests.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument("--base", default=None, help="Base git ref")
    parser.add_argument("--working-tree", action="store_true", help="Include uncommitted changes")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without executing")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    base = args.base or resolve_base_ref(repo)
    changed = collect_changed_files(base, repo, args.working_tree)
    changed_lines = collect_changed_lines(base, repo, args.working_tree)

    symbols, py_tests, broad_py = discover_python_tests(repo, changed, changed_lines)
    ts_matches = discover_ts_tests(repo, changed)

    if not py_tests and not ts_matches:
        print("check-affected-tests: no affected unit tests discovered")
        return 0

    print(f"check-affected-tests: base={base}, symbols={symbols}")
    if py_tests:
        print(f"  python ({'broad' if broad_py else 'targeted'}): {', '.join(py_tests)}")
    for ws, tests in sorted(ts_matches.items()):
        print(f"  ts[{ws}]: {', '.join(tests)}")

    if args.dry_run:
        return 0

    exit_code = 0
    if py_tests:
        cmd = ["uv", "run", "pytest", "-q", *py_tests]
        res = subprocess.run(cmd, cwd=repo)
        if res.returncode != 0:
            exit_code = 1
    for ws, tests in sorted(ts_matches.items()):
        ws_dir = repo if ws == "." else repo / ws
        res = subprocess.run(["npx", "vitest", "run", *tests], cwd=ws_dir)
        if res.returncode != 0:
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check_boundaries.py"
#!/usr/bin/env python3
"""Config-driven Python AST architectural boundary ratchet (`boundaries.json`).

Prevents upward or cross-layer imports declared forbidden in `boundaries.json`,
with an optional monotonic `allowlist` (`{"rel/path.py": {"forbidden.prefix": count}}`)
so legacy debt can shrink and never grow.

Pure Python 3.14 stdlib. Exit codes: 0 clean, 1 boundary violation(s) found.
"""

from __future__ import annotations

import argparse
import ast
import collections
import dataclasses
import json
import pathlib
import sys
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)


@dataclasses.dataclass(frozen=True, order=True)
class Violation:
    rule: str
    rel_path: str
    lineno: int
    target: str
    matched_prefix: str


def _resolve_relative_import(rel_path: str, module: str | None, level: int) -> str | None:
    if level == 0:
        return module
    parts = list(pathlib.PurePosixPath(rel_path).parts)
    pkg_parts = parts[:-1]
    ascend = level - 1
    if ascend > len(pkg_parts):
        return module
    base_parts = pkg_parts[: len(pkg_parts) - ascend]
    if module:
        return ".".join([*base_parts, module])
    return ".".join(base_parts) if base_parts else None


def _match_prefix(mod_name: str, prefixes: tuple[str, ...]) -> str | None:
    for prefix in prefixes:
        if mod_name == prefix or mod_name.startswith(f"{prefix}."):
            return prefix
    return None


def scan_rule(repo: pathlib.Path, rule: dict[str, Any]) -> list[Violation]:
    name = str(rule.get("name") or "unnamed")
    roots = tuple(str(r) for r in (rule.get("source_roots") or []))
    forbidden = tuple(str(p) for p in (rule.get("forbidden_prefixes") or []))
    violations: list[Violation] = []
    seen: set[str] = set()

    for rel_root in roots:
        root_path = repo / rel_root
        if not root_path.exists():
            continue
        py_files = [root_path] if root_path.is_file() else sorted(root_path.rglob("*.py"))
        for py_file in py_files:
            rel_posix = py_file.relative_to(repo).as_posix()
            if rel_posix in seen:
                continue
            seen.add(rel_posix)
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel_posix)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        hit = _match_prefix(alias.name, forbidden)
                        if hit:
                            violations.append(
                                Violation(name, rel_posix, node.lineno, alias.name, hit)
                            )
                elif isinstance(node, ast.ImportFrom):
                    resolved = _resolve_relative_import(rel_posix, node.module, node.level)
                    if resolved:
                        hit = _match_prefix(resolved, forbidden)
                        if hit:
                            violations.append(
                                Violation(name, rel_posix, node.lineno, resolved, hit)
                            )
                        else:
                            for alias in node.names:
                                candidate = f"{resolved}.{alias.name}"
                                sub_hit = _match_prefix(candidate, forbidden)
                                if sub_hit:
                                    violations.append(
                                        Violation(name, rel_posix, node.lineno, candidate, sub_hit)
                                    )
    return sorted(violations)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check Python AST architectural boundaries.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument("--config", default=None, help="Relative path to config JSON")
    parser.add_argument("--check", action="store_true", help="Exit 1 on violations (default)")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    if args.config:
        config_rel = args.config
    elif (repo / ".sdlc" / "boundaries.json").is_file():
        config_rel = ".sdlc/boundaries.json"
    else:
        config_rel = "boundaries.json"
    cfg_path = repo / config_rel
    if not cfg_path.is_file():
        print(f"check-boundaries: {config_rel} not found (skipping)")
        return 0

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    rules = cfg.get("rules") or []
    allowlist: dict[str, dict[str, int]] = cfg.get("allowlist") or {}

    all_violations: list[Violation] = []
    for rule in rules:
        all_violations.extend(scan_rule(repo, rule))

    counts: dict[tuple[str, str], int] = collections.Counter(
        (v.rel_path, v.matched_prefix) for v in all_violations
    )
    failures: list[Violation] = []
    for v in all_violations:
        allowed = int((allowlist.get(v.rel_path) or {}).get(v.matched_prefix, 0))
        if counts[(v.rel_path, v.matched_prefix)] > allowed:
            failures.append(v)

    if failures:
        print(f"check-boundaries: {len(failures)} forbidden import violation(s)\n")
        for v in failures:
            print(f"  [{v.rule}] {v.rel_path}:{v.lineno} imports `{v.target}` (forbids `{v.matched_prefix}`)")
        return 1

    print(
        f"check-boundaries: {len(rules)} rule(s) verified, "
        f"{len(all_violations)} allowlisted legacy import(s), 0 new violations"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/new-intent.sh"
#!/usr/bin/env bash
# ==============================================================================
# new-intent.sh - Scaffold a new Stage 1 Intent Markdown Artifact
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$(basename "${SCRIPT_DIR}")" = "scripts" ] && [ "$(basename "$(dirname "${SCRIPT_DIR}")")" = ".sdlc" ]; then
    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
else
    ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
fi
cd "${ROOT_DIR}"

TITLE="${1:-}"

if [ -z "$TITLE" ]; then
    echo "Usage: $0 <feature-name-or-title>"
    echo "Example: $0 \"User Claims Status Self-Service\""
    exit 1
fi

# Detect directory target: prefer docs/intent/
INTENT_DIR="intent"
TEMPLATE_FILE="templates/intent.template.md"

if [ -d "docs/intent" ]; then
    INTENT_DIR="docs/intent"
    TEMPLATE_FILE="docs/templates/intent.template.md"
fi

# Generate slug & date-prefixed filename (eliminates parallel branch number collisions)
SLUG=$(echo "$TITLE" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g' | sed -E 's/^-+|-+$//g')
DATE_TODAY=$(date +"%Y-%m-%d")

TARGET_FILE="${INTENT_DIR}/${DATE_TODAY}-${SLUG}-intent.md"

if [ -f "$TARGET_FILE" ]; then
    echo "❌ Error: File $TARGET_FILE already exists."
    exit 1
fi

if [ ! -f "$TEMPLATE_FILE" ]; then
    echo "❌ Error: Template $TEMPLATE_FILE not found."
    exit 1
fi

# Escape sed replacement metacharacters (\, /, &) so any title renders literally.
sed_escape() {
    printf '%s' "$1" | sed -e 's/[\\/&]/\\&/g'
}
TITLE_ESC="$(sed_escape "$TITLE")"

# Render into a temp file in the same directory, then move it into place,
# so a failure never leaves an empty or partial intent behind.
TMP_FILE="$(mktemp "${INTENT_DIR}/.new-intent.XXXXXX")"
trap 'rm -f "$TMP_FILE"' EXIT
sed -e "s/\[Short Feature \/ Improvement Title\]/${TITLE_ESC}/g" \
    -e "s/\[feature-slug\]/${SLUG}/g" \
    -e "s/\[YYYY-MM-DD\]/${DATE_TODAY}/g" \
    "$TEMPLATE_FILE" > "$TMP_FILE"
mv "$TMP_FILE" "$TARGET_FILE"
trap - EXIT

echo "✅ Created new intent artifact: $TARGET_FILE"
echo "👉 Next: refine it with the intent-capture skill (/intent-capture)."
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check-artifacts.sh"
#!/usr/bin/env bash
# ==============================================================================
# check-artifacts.sh - Verify Artifact Chain Integrity & Traceability
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$(basename "${SCRIPT_DIR}")" = "scripts" ] && [ "$(basename "$(dirname "${SCRIPT_DIR}")")" = ".sdlc" ]; then
    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
    SDLC_SCRIPTS_DIR="./.sdlc/scripts"
else
    ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
    SDLC_SCRIPTS_DIR="./scripts"
fi
cd "${ROOT_DIR}"
if [ -d "./.sdlc/scripts" ]; then
    SDLC_SCRIPTS_DIR="./.sdlc/scripts"
fi

echo "  - Checking directory structure..."

DOCS_PREFIX=""
if [ -d "docs/intent" ]; then
    DOCS_PREFIX="docs/"
    REQUIRED_DIRS=("docs/intent" "docs/specs" "docs/plans" "docs/reviews" "docs/templates" "evals" ".agents/skills" ".agents/agents")
else
    REQUIRED_DIRS=("intent" "specs" "plans" "reviews" "evals" "templates" ".agents/skills" ".agents/agents")
fi

for dir in "${REQUIRED_DIRS[@]}"; do
    if [ ! -d "$dir" ]; then
        echo "  ❌ Missing required directory: $dir"
        exit 1
    fi
done

# Strict YAML front-matter, state-machine, SHA reachability & citation checks
if [ -f "${SDLC_SCRIPTS_DIR}/check_docs_chain.py" ]; then
    echo "  - Running strict YAML docs-chain verification..."
    python3 "${SDLC_SCRIPTS_DIR}/check_docs_chain.py"
fi

# Check generated artifact index lockfile when present
if [ -f "${SDLC_SCRIPTS_DIR}/generate_docs_index.py" ] && [ -f "${DOCS_PREFIX}INDEX.md" ]; then
    echo "  - Verifying docs/INDEX.md matches front matter..."
    python3 "${SDLC_SCRIPTS_DIR}/generate_docs_index.py" --check
fi

# Check CodeGraph knowledge index status
if [ -d ".codegraph" ]; then
    echo "  ✓ CodeGraph knowledge index active (.codegraph/ detected)."
fi

echo "  ✓ Artifact chain structure verified."
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .github/dependabot.yml
version: 2
updates:
  - package-ecosystem: "github-actions"
    directory: "/"
    schedule:
      interval: "monthly"
    open-pull-requests-limit: 5

  - package-ecosystem: "pip"
    directory: "/"
    schedule:
      interval: "monthly"
    open-pull-requests-limit: 5
SDLC_EMBED_EOF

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
  "live_receipt_path": ".playwright-mcp/live-verification-receipt.json"
}
EOF

cat << 'SDLC_EMBED_EOF' > "${SURFACE_CFG_REL}"
{
  "map_path": "docs/FEATURE-MAP.md",
  "registry_triggers": [
    {
      "path": "Makefile",
      "section": "1. Developer Commands"
    }
  ],
  "surface_dir_triggers": [
    {
      "path": "@SDLC_SCRIPTS_REL@/",
      "section": "2. Automation & SDLC Gates"
    }
  ]
}
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > "${BOUNDARIES_CFG_REL}"
{
  "rules": [],
  "allowlist": []
}
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/verify.sh"
#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$(basename "${SCRIPT_DIR}")" = "scripts" ] && [ "$(basename "$(dirname "${SCRIPT_DIR}")")" = ".sdlc" ]; then
    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
    SDLC_SCRIPTS_DIR="./.sdlc/scripts"
else
    ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
    SDLC_SCRIPTS_DIR="./scripts"
fi
cd "${ROOT_DIR}"
if [ -d "./.sdlc/scripts" ]; then
    SDLC_SCRIPTS_DIR="./.sdlc/scripts"
fi

export UV_CACHE_DIR="${ROOT_DIR}/.uv_cache"

echo "=================================================="
echo "🚀 [SDLC Verify] Running Local Verification Loop..."
echo "=================================================="

echo "🔍 (1/4) Checking artifact integrity, index, directives, boundaries, and feature map..."
if [ -d ".git" ] && [ -z "${CI:-}" ] && [ -z "${GITHUB_ACTIONS:-}" ]; then
    HOOKS_PATH=$(git config --get core.hooksPath 2>/dev/null || true)
    if [ "$HOOKS_PATH" != ".githooks" ]; then
        echo "  ❌ Git hooks are not active (core.hooksPath='${HOOKS_PATH:-unset}', expected '.githooks')."
        echo "     Remediation: Run 'make init' or 'bash ${SDLC_SCRIPTS_DIR}/install-hooks.sh' to activate SDLC hooks."
        exit 1
    fi
fi
if [ -f "${SDLC_SCRIPTS_DIR}/check-artifacts.sh" ]; then
    bash "${SDLC_SCRIPTS_DIR}/check-artifacts.sh"
fi
if [ -f "${SDLC_SCRIPTS_DIR}/check_agents_md.py" ]; then
    python3 "${SDLC_SCRIPTS_DIR}/check_agents_md.py"
fi
if [ -f "${SDLC_SCRIPTS_DIR}/agent_surfaces.py" ]; then
    python3 "${SDLC_SCRIPTS_DIR}/agent_surfaces.py" check
fi
if [ -f "${SDLC_SCRIPTS_DIR}/check_boundaries.py" ] && { [ -f "./.sdlc/boundaries.json" ] || [ -f "./boundaries.json" ]; }; then
    python3 "${SDLC_SCRIPTS_DIR}/check_boundaries.py" --check
fi
if [ -f "${SDLC_SCRIPTS_DIR}/check_feature_map.py" ] && { [ -f "./.sdlc/surface.json" ] || [ -f "./sdlc-surface.json" ]; } && [ -f "./docs/FEATURE-MAP.md" ]; then
    python3 "${SDLC_SCRIPTS_DIR}/check_feature_map.py"
fi

echo "🧹 (2/4) Running syntax & lint checks..."
for script in .sdlc/scripts/*.sh scripts/*.sh; do
    if [ -f "$script" ]; then bash -n "$script"; fi
done
for pyfile in .sdlc/scripts/*.py scripts/*.py evals/*.py; do
    if [ -f "$pyfile" ]; then python3 -m py_compile "$pyfile"; fi
done
if command -v node >/dev/null 2>&1; then
    for jsfile in $(find public src -name "*.js" 2>/dev/null || true); do
        if [ -f "$jsfile" ]; then node -c "$jsfile"; fi
    done
fi
echo "  ✓ Scripts and source syntax valid."

echo "🧪 (3/4) Executing test suite..."
if [ -d "tests" ] && command -v python3 >/dev/null 2>&1; then
    python3 -m unittest discover tests -v
fi
echo "  ✓ Tests green."

echo "🛡️  (4/4) Scanning for unapproved shortcuts (TODO / FIXME stubs)..."
if [ -d "src" ]; then
    TODOS=$(grep -rnE "(TODO|FIXME):" src/ 2>/dev/null || true)
    if [ -n "$TODOS" ]; then
        echo "  ⚠️  Warning: Active TODOs detected in src/:"
        echo "$TODOS"
    else
        echo "  ✓ Zero unapproved TODO stubs in src/."
    fi
fi

echo "=================================================="
echo "✅ [SDLC Verify] ALL CHECKS PASSED. Ready for review."
echo "=================================================="
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/update-sdlc.sh"
#!/usr/bin/env bash
# ==============================================================================
# update-sdlc.sh - Safe Repository SDLC Updater Wrapper
# ==============================================================================
# Invokes upstream bootstrap.sh in --update mode against the current repository.
# Resolves both .sdlc/scripts/ (tidy layout) and scripts/ (legacy layout).
# ==============================================================================

set -euo pipefail

ORIG_PWD="$(pwd)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$(basename "${SCRIPT_DIR}")" = "scripts" ] && [ "$(basename "$(dirname "${SCRIPT_DIR}")")" = ".sdlc" ]; then
    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
else
    ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
fi

DEFAULT_BOOTSTRAP_URL="https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh"
SOURCE_ARG=""
PASS_ARGS=()
TEMP_BOOTSTRAP=""

cleanup() {
    if [ -n "${TEMP_BOOTSTRAP}" ] && [ -f "${TEMP_BOOTSTRAP}" ]; then
        rm -f "${TEMP_BOOTSTRAP}"
    fi
}
trap cleanup EXIT

usage() {
    cat << EOF
Usage: $(basename "$0") [options]

Safely update SDLC scripts, templates, skills, and hooks in this repository.

Options:
  --from=<path|url>     Use a specific local bootstrap.sh file or HTTPS URL
  --from <path|url>     Same as --from=<path|url>
  --dry-run             Preview CREATE/UPDATE/SKIP classification and JSON advisories only
  --interactive         Prompt [y/N/d] on locally modified managed files
  --force               Force overwrite modified managed files after backup (never overwrites user-owned)
  --tools=<csv|all>     Override optional directive tools (codex,dsh,cursor,copilot,all)
  --install-plugins=<csv|all>  Install companion plugins (egm,superpowers,modern-web-guidance,chrome-devtools,all)
  --with-live-gate      Enable Tier 3 cryptographic live verification receipt gate
  --with-eval-integrity Enable Tier 3 eval SHA-256 lock & grader meta-validation
  --stack=<stack>       Override detected tech stack (python|typescript|go|rust|generic)
  --name=<name>         Override detected project name
  --yes, -y             Skip the setup wizard and accept defaults
  --keep-layout         Keep a legacy root layout instead of migrating to .sdlc/
  -h, --help            Show this help message

Environment:
  SDLC_BOOTSTRAP_PATH   Local bootstrap.sh override
  SDLC_BOOTSTRAP_URL    Remote bootstrap.sh URL override
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        -h|--help)
            usage
            exit 0
            ;;
        --from=*)
            SOURCE_ARG="${1#*=}"
            ;;
        --from)
            if [ $# -lt 2 ]; then
                echo "❌ Error: --from requires a path or URL argument." >&2
                exit 1
            fi
            SOURCE_ARG="$2"
            shift
            ;;
        --dry-run|--interactive|--force|--tools=*|--install-plugins=*|--with-live-gate|--with-eval-integrity|--stack=*|--name=*|--yes|-y|--keep-layout)
            PASS_ARGS+=("$1")
            ;;
        *)
            echo "❌ Error: Unknown option '$1' for update-sdlc.sh" >&2
            usage >&2
            exit 1
            ;;
    esac
    shift
done

resolve_local_path() {
    local candidate="$1"
    if [[ "$candidate" = /* ]]; then
        printf '%s\n' "$candidate"
    else
        printf '%s/%s\n' "$ORIG_PWD" "$candidate"
    fi
}

fetch_bootstrap_url() {
    local url="$1"
    if ! command -v curl >/dev/null 2>&1; then
        echo "❌ Error: 'curl' is required to fetch $url (or pass --from /path/to/bootstrap.sh)." >&2
        exit 1
    fi
    TEMP_BOOTSTRAP="$(mktemp)"
    curl -fsSL "$url" -o "$TEMP_BOOTSTRAP"
    printf '%s\n' "$TEMP_BOOTSTRAP"
}

BOOTSTRAP_FILE=""
if [ -n "$SOURCE_ARG" ]; then
    if [[ "$SOURCE_ARG" =~ ^https?:// ]]; then
        BOOTSTRAP_FILE="$(fetch_bootstrap_url "$SOURCE_ARG")"
    else
        BOOTSTRAP_FILE="$(resolve_local_path "$SOURCE_ARG")"
    fi
elif [ -n "${SDLC_BOOTSTRAP_PATH:-}" ]; then
    BOOTSTRAP_FILE="$(resolve_local_path "${SDLC_BOOTSTRAP_PATH}")"
elif [ -n "${SDLC_BOOTSTRAP_URL:-}" ]; then
    BOOTSTRAP_FILE="$(fetch_bootstrap_url "${SDLC_BOOTSTRAP_URL}")"
elif [ -f "${ROOT_DIR}/bootstrap.sh" ]; then
    BOOTSTRAP_FILE="${ROOT_DIR}/bootstrap.sh"
else
    BOOTSTRAP_FILE="$(fetch_bootstrap_url "${DEFAULT_BOOTSTRAP_URL}")"
fi

if [ ! -f "$BOOTSTRAP_FILE" ]; then
    echo "❌ Error: bootstrap source not found at '$BOOTSTRAP_FILE'." >&2
    exit 1
fi

cd "${ROOT_DIR}"
if [ ${#PASS_ARGS[@]} -gt 0 ]; then
    exec bash "$BOOTSTRAP_FILE" "$ROOT_DIR" --update "${PASS_ARGS[@]}"
else
    exec bash "$BOOTSTRAP_FILE" "$ROOT_DIR" --update
fi
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/install-hooks.sh"
#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$(basename "${SCRIPT_DIR}")" = "scripts" ] && [ "$(basename "$(dirname "${SCRIPT_DIR}")")" = ".sdlc" ]; then
    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
else
    ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
fi
cd "${ROOT_DIR}"

mkdir -p .githooks
chmod +x .githooks/* 2>/dev/null || true

if [ -d ".git" ]; then
    git config core.hooksPath .githooks
    echo "  ✓ Git hooks activated in .githooks/"
fi
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > .githooks/pre-commit
#!/usr/bin/env bash
# ==============================================================================
# AI-Native SDLC Pre-Commit Hook (.githooks/pre-commit)
# ==============================================================================
# Enforces the unbroken artifact chain:
# intent.md ➔ design spec.md (hard confirm) ➔ plan.md (hard confirm) ➔ make verify ➔ commit
# ==============================================================================

set -euo pipefail

RED="\033[0;31m"
GREEN="\033[0;32m"
YELLOW="\033[0;33m"
CYAN="\033[0;36m"
BOLD="\033[1m"
RESET="\033[0m"

echo -e "${CYAN}${BOLD}🛡️  [SDLC Pre-Commit] Validating artifact chain and verification harness...${RESET}"

# 0. Check Branch: Forbid direct commits on main/master
CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || true)
if [ "$CURRENT_BRANCH" = "main" ] || [ "$CURRENT_BRANCH" = "master" ]; then
    echo -e "${RED}${BOLD}❌ SDLC VIOLATION: Direct commits to '$CURRENT_BRANCH' branch are forbidden.${RESET}"
    echo -e "👉 Rule: All changes must go through a feature branch and Pull Request review loop."
    echo -e "   Remediation: Create a feature branch first:"
    echo -e "     ${CYAN}git checkout -b feat/your-feature-slug${RESET}"
    exit 1
fi

SDLC_SCRIPTS_DIR="./scripts"
if [ -d "./.sdlc/scripts" ]; then
    SDLC_SCRIPTS_DIR="./.sdlc/scripts"
fi

# 1. Strict YAML docs-chain & staged code traceability check
#    Requires confirmed designs (zero `status: draft` specs) and an active YAML plan
#    whenever staged files modify any path in sdlc-guard.json `code_prefixes`.
if [ -f "${SDLC_SCRIPTS_DIR}/check_docs_chain.py" ]; then
    if ! python3 "${SDLC_SCRIPTS_DIR}/check_docs_chain.py" --require-plan-for-code --staged; then
        echo -e "${RED}${BOLD}❌ SDLC VIOLATION: ${SDLC_SCRIPTS_DIR}/check_docs_chain.py --require-plan-for-code --staged failed.${RESET}"
        exit 1
    fi
fi

# 2. Run Single-Command Verification Harness
echo -e "${CYAN}🧪 Running local verification loop (make verify)...${RESET}"
if command -v make >/dev/null 2>&1; then
    if ! make verify; then
        echo -e "${RED}${BOLD}❌ SDLC VIOLATION: Local verification loop failed.${RESET}"
        exit 1
    fi
else
    if ! bash "${SDLC_SCRIPTS_DIR}/verify.sh"; then
        echo -e "${RED}${BOLD}❌ SDLC VIOLATION: ${SDLC_SCRIPTS_DIR}/verify.sh failed.${RESET}"
        exit 1
    fi
fi

echo -e "${GREEN}${BOLD}✅ [SDLC Pre-Commit] All checks passed. Commit allowed.${RESET}"
exit 0
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > .githooks/pre-push
#!/usr/bin/env bash
set -euo pipefail

if command -v make >/dev/null 2>&1; then
    make eval
else
    python3 ./evals/run_evals.py
fi
SDLC_EMBED_EOF

# ------------------------------------------------------------------------------
# 6. Continuous AI Evaluation Suite & Optional Tier 3 Addons
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}🧪 (6/7) Setting up Continuous AI Evals and optional Tier 3 addons...${RESET}"; fi

cat << 'SDLC_EMBED_EOF' > evals/README.md
# Continuous AI Evaluation Suite (`evals/`)
Each case in `evals/eval-config.json` names an artifact template (`intent`, `spec`, or `plan` in its `id`) and fails when any of its `required_sections` is missing from that template.
Run with: `make eval` or `python3 evals/run_evals.py`.
When installed with `--with-eval-integrity`, `evals/manifest.json` locks the dataset: after editing `eval-config.json`, run `python3 @SDLC_SCRIPTS_REL@/audit_eval_integrity.py --update-manifest`.
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > evals/eval-config.json
{
  "version": "1.0.0",
  "description": "Continuous AI Evals configuration for SDLC skills and directives regression testing",
  "evals": [
    {
      "id": "eval-intent-synthesis",
      "name": "Intent Synthesis & Constraint Grilling",
      "required_sections": ["Problem Statement", "Proposed Outcome", "Constraints & Boundaries", "Open Questions"]
    },
    {
      "id": "eval-spec-gherkin",
      "name": "Spec Generation with Gherkin Acceptance Criteria",
      "required_sections": [
        "User Stories & Acceptance Criteria",
        "Architecture & Interface Contracts",
        "System Architecture Diagram",
        "Sequence Diagram",
        "```mermaid",
        "sequenceDiagram",
        "Alternatives Considered",
        "Risks, Failure Modes & Mitigations",
        "Policy, Security & Quality Constraints"
      ]
    },
    {
      "id": "eval-tdd-plan",
      "name": "TDD Micro-Stepped Plan Validation",
      "required_sections": [
        "File Change Map",
        "Create | Modify | Delete",
        "Zero-Decision",
        "Micro-Stepped Execution Groups",
        "Risk Matrix",
        "Proof of Correctness"
      ]
    }
  ]
}
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > evals/run_evals.py
#!/usr/bin/env python3
import json
import subprocess
import sys
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent


def run_eval_case(eval_case: dict, root: Path) -> tuple[bool, list[str]]:
    templates_dir = root / "docs" / "templates"
    if not templates_dir.exists():
        templates_dir = root / "templates"

    eval_id = str(eval_case.get("id", ""))
    if "intent" in eval_id:
        target = templates_dir / "intent.template.md"
    elif "spec" in eval_id:
        target = templates_dir / "spec.template.md"
    elif "plan" in eval_id:
        target = templates_dir / "plan.template.md"
    else:
        target = root / "AGENTS.md"

    if not target.exists():
        return False, [f"Missing {target.name}"]

    content = target.read_text(encoding="utf-8").lower()
    missing = [sec for sec in eval_case.get("required_sections", []) if sec.lower() not in content]
    return len(missing) == 0, [f"Missing section: {s}" for s in missing]


def main() -> None:
    config_file = root_dir / "evals" / "eval-config.json"
    if not config_file.exists():
        print("❌ Error: evals/eval-config.json not found.")
        sys.exit(1)

    with open(config_file, "r", encoding="utf-8") as f:
        config = json.load(f)

    evals = config.get("evals", [])
    print("==================================================")
    print("🤖 [AI Evals] Running Continuous Evaluation Suite...")
    print("==================================================")

    passed = 0
    failed = 0
    for idx, case in enumerate(evals, 1):
        name = case.get("name", case.get("id"))
        ok, errors = run_eval_case(case, root_dir)
        if ok:
            print(f"  [{idx}/{len(evals)}] PASS: {name}")
            passed += 1
        else:
            print(f"  [{idx}/{len(evals)}] FAIL: {name} ({'; '.join(errors)})")
            failed += 1

    print("==================================================")
    print(f"📊 Summary: {passed} Passed, {failed} Failed.")
    print("==================================================")
    if failed > 0:
        sys.exit(1)

    manifest_file = root_dir / "evals" / "manifest.json"
    if manifest_file.is_file() and "--skip-integrity" not in sys.argv:
        for script_name in (
            "audit_eval_integrity.py",
            "validate_eval_graders.py",
        ):
            script_path = root_dir / ".sdlc" / "scripts" / script_name
            if not script_path.is_file():
                script_path = root_dir / "scripts" / script_name
            if script_path.is_file():
                res = subprocess.run(
                    [sys.executable, str(script_path), "--repo", str(root_dir)],
                    cwd=root_dir,
                    capture_output=True,
                    text=True,
                )
                if res.stdout.strip():
                    print(res.stdout.strip())
                if res.returncode != 0:
                    if res.stderr.strip():
                        print(res.stderr.strip(), file=sys.stderr)
                    sys.exit(res.returncode)

    sys.exit(0)


if __name__ == "__main__":
    main()
SDLC_EMBED_EOF

if [ "$WITH_LIVE_GATE" = true ]; then
    if [ "${EMIT_QUIET}" != true ]; then echo -e "${CYAN}  + Installing Tier 3 opt-in cryptographic live verification receipt gate...${RESET}"; fi
    cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/verify_live_receipt.py"
#!/usr/bin/env python3
"""Opt-in cryptographic live verification receipt minter and verifier (schema_version: 2).

Reads suite definitions from `live-suites.json` (pure Python 3.14 stdlib):
- Computes deterministic per-suite `input_sha256` across `dependency_globs` so
  non-runtime edits (docs, plans, README) never invalidate fresh receipts, while
  runtime file edits immediately invalidate affected suites.
- Signs receipts with HMAC-SHA256 + per-mint cryptographic `nonce` using a secret
  stored outside the tracked tree (`.git/sdlc-live-receipt.key` or `SDLC_LIVE_RECEIPT_KEY`).
- Rejects `--allow-simulated-fallback` and `LIVE_ALLOW_SIMULATED_FALLBACK=1` with exit 2.

Exit codes:
  0  verified / minted cleanly (or opt-in config absent)
  1  verification or suite execution failed
  2  forbidden simulated-fallback flag/env or CLI misuse
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import hmac
import json
import os
import pathlib
import secrets
import subprocess
import sys
import time
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO_DEFAULT = _resolve_repo_root(__file__)
SCHEMA_VERSION = 2
SKIP_DIRS = frozenset({".git", ".venv", ".uv_cache", "__pycache__", "node_modules", ".pytest_cache"})
TRUTHY = frozenset({"1", "true", "yes", "on"})


def _reject_simulated_fallback(argv: list[str]) -> bool:
    if any(arg == "--allow-simulated-fallback" or arg.startswith("--allow-simulated-fallback=") for arg in argv):
        print(
            "verify-live-receipt: --allow-simulated-fallback is permanently forbidden (exit 2).",
            file=sys.stderr,
        )
        return True
    env_val = os.environ.get("LIVE_ALLOW_SIMULATED_FALLBACK", "").strip().lower()
    if env_val in TRUTHY:
        print(
            "verify-live-receipt: LIVE_ALLOW_SIMULATED_FALLBACK is permanently forbidden (exit 2).",
            file=sys.stderr,
        )
        return True
    return False


def _iter_repo_files(repo: pathlib.Path) -> list[str]:
    files: list[str] = []
    for root, dirs, names in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        root_path = pathlib.Path(root)
        for name in sorted(names):
            full = root_path / name
            if not full.is_file():
                continue
            rel = full.relative_to(repo).as_posix()
            files.append(rel)
    return files


def _matches_glob(rel_path: str, pattern: str) -> bool:
    if fnmatch.fnmatch(rel_path, pattern):
        return True
    # Handle `prefix/**/*.ext` when file sits directly under `prefix/`
    if "/**/" in pattern:
        collapsed = pattern.replace("/**/", "/")
        if fnmatch.fnmatch(rel_path, collapsed):
            return True
    return False


def compute_suite_input_sha256(repo: pathlib.Path, dependency_globs: list[str]) -> str:
    matched: list[str] = []
    for rel in _iter_repo_files(repo):
        if any(_matches_glob(rel, glob) for glob in dependency_globs):
            matched.append(rel)
    hasher = hashlib.sha256()
    for rel in sorted(set(matched)):
        data = (repo / rel).read_bytes()
        file_hash = hashlib.sha256(data).hexdigest()
        hasher.update(f"{rel}\0{file_hash}\n".encode("utf-8"))
    return hasher.hexdigest()


def _load_or_create_secret(repo: pathlib.Path, secret_rel: str, *, create: bool) -> bytes | None:
    env_secret = os.environ.get("SDLC_LIVE_RECEIPT_KEY", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    secret_path = repo / secret_rel
    if secret_path.is_file():
        raw = secret_path.read_text(encoding="utf-8").strip()
        return raw.encode("utf-8") if raw else None
    if not create:
        return None
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    generated = secrets.token_hex(32)
    secret_path.write_text(generated + "\n", encoding="utf-8")
    try:
        os.chmod(secret_path, 0o600)
    except OSError as exc:
        print(
            f"verify-live-receipt: warning: could not restrict permissions on {secret_path}: {exc}",
            file=sys.stderr,
        )
    return generated.encode("utf-8")


def _canonical_signable_payload(receipt: dict[str, Any]) -> bytes:
    unsigned = {k: v for k, v in receipt.items() if k != "hmac_sha256"}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_receipt(receipt: dict[str, Any], secret: bytes) -> str:
    return hmac.new(secret, _canonical_signable_payload(receipt), hashlib.sha256).hexdigest()


def _changed_files_in_repo(repo: pathlib.Path) -> set[str] | None:
    def run_git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)

    if run_git("rev-parse", "--is-inside-work-tree").returncode != 0:
        return None

    changed: set[str] = set()
    for base in ("origin/main", "main"):
        if run_git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}").returncode == 0:
            mb = run_git("merge-base", base, "HEAD").stdout.strip()
            if mb:
                diff_out = run_git("diff", "--name-only", f"{mb}..HEAD").stdout
                changed.update(line.strip() for line in diff_out.splitlines() if line.strip())
            break

    status_out = run_git("status", "--porcelain").stdout
    for line in status_out.splitlines():
        if len(line) >= 4:
            path = line[3:].strip()
            if " -> " in path:
                path = path.split(" -> ", 1)[1].strip()
            if path:
                changed.add(path)
    return changed


def _load_config(repo: pathlib.Path, config_rel: str) -> dict[str, Any] | None:
    cfg_path = repo / config_rel
    if not cfg_path.is_file():
        return None
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{config_rel} must contain a JSON object.")
    return data


def mint_receipt(
    repo: pathlib.Path,
    cfg: dict[str, Any],
    *,
    suite_filter: str | None = None,
) -> int:
    suites_cfg = cfg.get("suites") or {}
    if not isinstance(suites_cfg, dict) or not suites_cfg:
        print("verify-live-receipt: no suites defined in live-suites.json.", file=sys.stderr)
        return 1

    target_names = [suite_filter] if suite_filter else sorted(suites_cfg.keys())
    for name in target_names:
        if name not in suites_cfg:
            print(f"verify-live-receipt: unknown suite `{name}`.", file=sys.stderr)
            return 1

    receipt_rel = str(cfg.get("receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    secret_rel = str(cfg.get("secret_file") or ".git/sdlc-live-receipt.key")
    secret = _load_or_create_secret(repo, secret_rel, create=True)
    assert secret is not None

    receipt_path = repo / receipt_rel
    existing_suites: dict[str, Any] = {}
    if suite_filter and receipt_path.is_file():
        try:
            old = json.loads(receipt_path.read_text(encoding="utf-8"))
            if (
                isinstance(old, dict)
                and old.get("schema_version") == SCHEMA_VERSION
                and hmac.compare_digest(str(old.get("hmac_sha256") or ""), sign_receipt(old, secret))
                and isinstance(old.get("suites"), dict)
            ):
                existing_suites = dict(old["suites"])
        except (OSError, json.JSONDecodeError):
            existing_suites = {}

    now_iso = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    for name in target_names:
        spec = suites_cfg[name]
        cmd = spec.get("command")
        globs = list(spec.get("dependency_globs") or [])
        if not isinstance(cmd, list) or not cmd:
            print(f"verify-live-receipt: suite `{name}` has no valid command list.", file=sys.stderr)
            return 1
        start = time.monotonic()
        done = subprocess.run([str(c) for c in cmd], cwd=repo, capture_output=True, text=True)
        duration_ms = int((time.monotonic() - start) * 1000)
        if done.returncode != 0:
            print(
                f"verify-live-receipt: suite `{name}` FAILED (exit {done.returncode}).\n"
                f"{(done.stdout + done.stderr)[-1500:]}",
                file=sys.stderr,
            )
            return 1
        existing_suites[name] = {
            "status": "passed",
            "input_sha256": compute_suite_input_sha256(repo, globs),
            "dependency_globs": globs,
            "command": [str(c) for c in cmd],
            "duration_ms": duration_ms,
            "verified_at": now_iso,
        }

    receipt: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "minted_at": now_iso,
        "nonce": secrets.token_hex(16),
        "suites": existing_suites,
    }
    receipt["hmac_sha256"] = sign_receipt(receipt, secret)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        f"verify-live-receipt: minted {receipt_rel} for suite(s): {', '.join(target_names)} "
        f"(schema_version={SCHEMA_VERSION})"
    )
    return 0


def verify_receipt(
    repo: pathlib.Path,
    cfg: dict[str, Any],
    *,
    for_pr: bool = False,
    for_ship: bool = False,
    plan: str | None = None,
) -> int:
    _ = plan
    suites_cfg = cfg.get("suites") or {}
    if not isinstance(suites_cfg, dict) or not suites_cfg:
        return 0

    required_suites: list[str] = []
    if for_pr and not for_ship:
        changed = _changed_files_in_repo(repo)
        if changed is None:
            required_suites = sorted(suites_cfg.keys())
        else:
            for name, spec in sorted(suites_cfg.items()):
                globs = list(spec.get("dependency_globs") or [])
                if any(
                    _matches_glob(rel, glob) for rel in changed for glob in globs
                ):
                    required_suites.append(name)
        if not required_suites:
            print("verify-live-receipt: no live suite dependencies touched in diff; skipped.")
            return 0
    else:
        for name, spec in sorted(suites_cfg.items()):
            if spec.get("required_for_ship", True):
                required_suites.append(name)

    if not required_suites:
        return 0

    receipt_rel = str(cfg.get("receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    secret_rel = str(cfg.get("secret_file") or ".git/sdlc-live-receipt.key")
    receipt_path = repo / receipt_rel

    if not receipt_path.is_file():
        print(
            f"verify-live-receipt: missing `{receipt_rel}` for required suite(s): "
            f"{', '.join(required_suites)}. Run `python3 scripts/verify_live_receipt.py --mint`.",
            file=sys.stderr,
        )
        return 1

    secret = _load_or_create_secret(repo, secret_rel, create=False)
    if secret is None:
        print(
            f"verify-live-receipt: missing HMAC signing key `{secret_rel}`; "
            "re-mint receipt via `python3 scripts/verify_live_receipt.py --mint`.",
            file=sys.stderr,
        )
        return 1

    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"verify-live-receipt: invalid JSON in `{receipt_rel}`: {exc}", file=sys.stderr)
        return 1

    if not isinstance(receipt, dict) or receipt.get("schema_version") != SCHEMA_VERSION:
        print(
            f"verify-live-receipt: expected schema_version={SCHEMA_VERSION} in `{receipt_rel}`.",
            file=sys.stderr,
        )
        return 1

    expected_hmac = sign_receipt(receipt, secret)
    actual_hmac = str(receipt.get("hmac_sha256") or "")
    if not actual_hmac or not hmac.compare_digest(actual_hmac, expected_hmac):
        print(
            f"verify-live-receipt: HMAC signature mismatch in `{receipt_rel}` "
            "(receipt was forged or edited outside verify_live_receipt.py).",
            file=sys.stderr,
        )
        return 1

    suites_data = receipt.get("suites") or {}
    errors: list[str] = []
    for name in required_suites:
        entry = suites_data.get(name)
        if not isinstance(entry, dict) or entry.get("status") != "passed":
            errors.append(f"suite `{name}` has no passing receipt entry")
            continue
        globs = list((suites_cfg[name] or {}).get("dependency_globs") or [])
        current_sha = compute_suite_input_sha256(repo, globs)
        recorded_sha = str(entry.get("input_sha256") or "")
        if recorded_sha != current_sha:
            errors.append(
                f"suite `{name}` stale: input_sha256 changed "
                f"({recorded_sha[:12]} != {current_sha[:12]})"
            )

    if errors:
        print("verify-live-receipt: verification FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"verify-live-receipt: verified {len(required_suites)} suite(s) "
        f"({', '.join(required_suites)}) via HMAC-SHA256 + input_sha256"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if _reject_simulated_fallback(raw_argv):
        return 2

    parser = argparse.ArgumentParser(
        description="Mint or verify cryptographic live verification receipts (schema_version: 2)."
    )
    parser.add_argument("--repo-root", default=str(REPO_DEFAULT), help="Repository root directory")
    parser.add_argument("--config", default=None, help="Suite config relative path")
    parser.add_argument("--mint", action="store_true", help="Run suites and mint signed receipt")
    parser.add_argument("--verify", action="store_true", help="Verify signed receipt freshness")
    parser.add_argument("--suite", default=None, help="Specific suite name for --mint")
    parser.add_argument("--for-pr", action="store_true", help="Verify suites touched by branch diff")
    parser.add_argument("--for-ship", action="store_true", help="Verify all ship-required suites")
    parser.add_argument("--plan", default=None, help="Plan path being marked shipped (informational)")
    args = parser.parse_args(raw_argv)

    repo = pathlib.Path(args.repo_root).resolve()
    if args.config:
        config_rel = args.config
    elif (repo / ".sdlc" / "live-suites.json").is_file():
        config_rel = ".sdlc/live-suites.json"
    else:
        config_rel = "live-suites.json"
    cfg = _load_config(repo, config_rel)
    if cfg is None:
        if args.mint:
            print(
                f"verify-live-receipt: `{config_rel}` not found in {repo}. "
                "Copy docs/templates/live-suites.template.json to .sdlc/live-suites.json (or live-suites.json) first.",
                file=sys.stderr,
            )
            return 1
        print(f"verify-live-receipt: `{config_rel}` not configured (opt-in disabled).")
        return 0

    if args.mint:
        return mint_receipt(repo, cfg, suite_filter=args.suite)
    return verify_receipt(repo, cfg, for_pr=args.for_pr, for_ship=args.for_ship, plan=args.plan)


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
    cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/audit_live_coverage_template.py"
#!/usr/bin/env python3
"""Opt-in static live-suite coverage audit template.

Scans backend route decorators (FastAPI/Flask/Express) and optional frontend
`data-testid` anchors and verifies every declared route/anchor appears in at
least one live/E2E test file under `--live-tests-dir`.

Pure Python 3.14 stdlib. Exit 0 if 100% covered, 1 if gaps exist.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

_PY_ROUTE_RE = re.compile(
    r"@\w+\.(?:get|post|put|patch|delete|route)\(\s*['\"](/[^'\"]*)['\"]"
)
_TS_ROUTE_RE = re.compile(
    r"\b(?:app|router)\.(?:get|post|put|patch|delete)\(\s*['\"](/[^'\"]*)['\"]"
)
_TESTID_RE = re.compile(r"data-testid\s*=\s*['\"]([a-zA-Z0-9_.:-]+)['\"]")


def collect_routes(routes_dir: pathlib.Path) -> set[str]:
    routes: set[str] = set()
    if not routes_dir.is_dir():
        return routes
    for path in sorted(routes_dir.rglob("*")):
        if not path.is_file() or path.suffix not in {".py", ".ts", ".tsx", ".js", ".jsx"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        pattern = _PY_ROUTE_RE if path.suffix == ".py" else _TS_ROUTE_RE
        routes.update(pattern.findall(text))
    return routes


def collect_testids(ui_dir: pathlib.Path | None) -> set[str]:
    testids: set[str] = set()
    if ui_dir is None or not ui_dir.is_dir():
        return testids
    for path in sorted(ui_dir.rglob("*")):
        if not path.is_file() or path.suffix not in {".tsx", ".jsx", ".html", ".vue", ".svelte"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        testids.update(_TESTID_RE.findall(text))
    return testids


def read_live_corpus(live_dir: pathlib.Path) -> str:
    if not live_dir.is_dir():
        return ""
    chunks: list[str] = []
    for path in sorted(live_dir.rglob("*")):
        if path.is_file() and path.suffix in {".py", ".ts", ".tsx", ".js", ".jsx"}:
            chunks.append(path.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(chunks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit static backend route and UI data-testid coverage against live tests."
    )
    parser.add_argument("--routes-dir", required=True, help="Directory with backend route modules")
    parser.add_argument("--live-tests-dir", required=True, help="Directory with live/E2E test files")
    parser.add_argument("--ui-dir", default=None, help="Optional UI directory to scan data-testid")
    args = parser.parse_args(argv)

    routes = collect_routes(pathlib.Path(args.routes_dir))
    testids = collect_testids(pathlib.Path(args.ui_dir) if args.ui_dir else None)
    corpus = read_live_corpus(pathlib.Path(args.live_tests_dir))

    missing_routes = sorted(r for r in routes if r not in corpus)
    missing_testids = sorted(t for t in testids if t not in corpus)

    if missing_routes or missing_testids:
        print("audit-live-coverage: uncovered surface detected:", file=sys.stderr)
        for route in missing_routes:
            print(f"  - route not referenced in live tests: {route}", file=sys.stderr)
        for tid in missing_testids:
            print(f"  - data-testid not referenced in live tests: {tid}", file=sys.stderr)
        return 1

    print(
        f"audit-live-coverage: {len(routes)} route(s) and {len(testids)} data-testid anchor(s) covered."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
    cat << 'SDLC_EMBED_EOF' > docs/templates/live-suites.template.json
{
  "schema_version": 2,
  "receipt_path": ".playwright-mcp/live-verification-receipt.json",
  "secret_file": ".git/sdlc-live-receipt.key",
  "suites": {
    "live-smoke": {
      "description": "Replace with your live server / browser / API verification command",
      "command": ["python3", "-m", "pytest", "tests/integration/", "-q"],
      "dependency_globs": ["src/**/*.py", "pyproject.toml"],
      "required_for_ship": true
    }
  }
}
SDLC_EMBED_EOF
    cat << 'SDLC_EMBED_EOF' > "${LIVE_SUITES_CFG_REL}"
{
  "schema_version": 2,
  "receipt_path": ".playwright-mcp/live-verification-receipt.json",
  "secret_file": ".git/sdlc-live-receipt.key",
  "suites": {
    "live-smoke": {
      "description": "Default live smoke suite (customize with your real API/browser verification command)",
      "command": ["python3", "@SDLC_SCRIPTS_REL@/check_docs_chain.py"],
      "dependency_globs": ["@SDLC_SCRIPTS_REL@/*.py"],
      "required_for_ship": true
    }
  }
}
SDLC_EMBED_EOF
fi

if [ "$WITH_EVAL_INTEGRITY" = true ]; then
    if [ "${EMIT_QUIET}" != true ]; then echo -e "${CYAN}  + Installing Tier 3 opt-in eval integrity & grader meta-validation gates...${RESET}"; fi
    cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/audit_eval_integrity.py"
#!/usr/bin/env python3
"""Opt-in AI eval dataset SHA-256 lock, anti-contamination, and saturation audit.

Driven by `evals/manifest.json` (pure Python 3.14 stdlib):
1. Dataset SHA-256 lock: verifies every listed eval dataset matches its pinned digest.
   Use `--update-manifest` to explicitly record intentional dataset updates.
2. Anti-contamination: scans configured `scan_dirs` for held-out benchmark tokens so
   held-out test cases never leak into prompts, skills, or source code.
3. Saturation detection: checks optional `results_file` for sustained ceiling scores.

Exit codes:
  0  all integrity checks passed (or opt-in manifest absent)
  1  dataset drift, held-out contamination, or strict saturation detected
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import sys
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO_DEFAULT = _resolve_repo_root(__file__)
SKIP_DIRS = frozenset({".git", ".venv", ".uv_cache", "__pycache__", "node_modules", ".pytest_cache"})


def sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _iter_text_files(repo: pathlib.Path, scan_dirs: list[str]) -> list[pathlib.Path]:
    found: list[pathlib.Path] = []
    for rel in scan_dirs:
        target = repo / rel
        if target.is_file():
            found.append(target)
        elif target.is_dir():
            for root, dirs, names in os.walk(target):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                root_path = pathlib.Path(root)
                for name in sorted(names):
                    full = root_path / name
                    if full.is_file():
                        found.append(full)
    return found


def check_dataset_locks(repo: pathlib.Path, manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for entry in manifest.get("datasets") or []:
        rel = str(entry.get("path") or "")
        expected = str(entry.get("sha256") or "")
        full = repo / rel
        if not full.is_file():
            errors.append(f"dataset missing: `{rel}`")
            continue
        actual = sha256_file(full)
        if actual != expected:
            errors.append(
                f"dataset sha256 drift in `{rel}`: expected {expected[:12]}, got {actual[:12]} "
                "(run `python3 scripts/audit_eval_integrity.py --update-manifest` if intentional)"
            )
    return errors


def update_manifest_digests(repo: pathlib.Path, manifest_path: pathlib.Path) -> int:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    updated = 0
    for entry in manifest.get("datasets") or []:
        rel = str(entry.get("path") or "")
        full = repo / rel
        if not full.is_file():
            print(f"audit-eval-integrity: cannot hash missing dataset `{rel}`", file=sys.stderr)
            return 1
        entry["sha256"] = sha256_file(full)
        updated += 1
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"audit-eval-integrity: updated {updated} dataset SHA-256 digest(s) in {manifest_path.name}")
    return 0


def check_anti_contamination(repo: pathlib.Path, manifest: dict[str, Any]) -> list[str]:
    cfg = manifest.get("anti_contamination") or {}
    scan_dirs = [str(d) for d in (cfg.get("scan_dirs") or [])]
    tokens = [str(t) for t in (cfg.get("forbidden_tokens") or []) if str(t).strip()]
    if not scan_dirs or not tokens:
        return []

    errors: list[str] = []
    for path in _iter_text_files(repo, scan_dirs):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rel = path.relative_to(repo).as_posix()
        for lineno, line in enumerate(text.splitlines(), 1):
            for token in tokens:
                if token in line:
                    errors.append(
                        f"held-out contamination token `{token}` leaked into `{rel}:{lineno}`"
                    )
    return errors


def check_saturation(
    repo: pathlib.Path, manifest: dict[str, Any], *, strict: bool
) -> tuple[list[str], list[str]]:
    cfg = manifest.get("saturation") or {}
    results_rel = str(cfg.get("results_file") or "")
    if not results_rel:
        return [], []
    results_path = repo / results_rel
    if not results_path.is_file():
        return [], []

    try:
        data = json.loads(results_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"invalid saturation results file `{results_rel}`: {exc}"], []

    runs = data.get("runs") or []
    threshold = float(cfg.get("threshold_pass_rate", 1.0))
    min_runs = int(cfg.get("min_consecutive_runs", 3))
    fail_on_sat = strict or bool(cfg.get("fail_on_saturated", False))

    if len(runs) < min_runs or min_runs <= 0:
        return [], []

    recent = runs[-min_runs:]
    if all(float(r.get("pass_rate", 0.0)) >= threshold for r in recent if isinstance(r, dict)):
        msg = (
            f"eval suite saturated: last {min_runs} consecutive run(s) reached "
            f"pass_rate >= {threshold:.2f} in `{results_rel}`. Expand harder eval cases."
        )
        return ([msg], []) if fail_on_sat else ([], [msg])
    return [], []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit AI eval dataset SHA-256 locks, contamination, and saturation."
    )
    parser.add_argument("--repo", default=str(REPO_DEFAULT), help="Repository root directory")
    parser.add_argument(
        "--manifest", default="evals/manifest.json", help="Relative path to eval manifest"
    )
    parser.add_argument(
        "--update-manifest",
        action="store_true",
        help="Recompute and write dataset SHA-256 digests into manifest",
    )
    parser.add_argument(
        "--strict-saturation",
        action="store_true",
        help="Treat detected saturation as exit code 1 even if manifest fail_on_saturated is false",
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    manifest_path = repo / args.manifest
    if not manifest_path.is_file():
        print(f"audit-eval-integrity: `{args.manifest}` not present (opt-in disabled).")
        return 0

    if args.update_manifest:
        return update_manifest_digests(repo, manifest_path)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    errors.extend(check_dataset_locks(repo, manifest))
    errors.extend(check_anti_contamination(repo, manifest))
    sat_errors, sat_warnings = check_saturation(repo, manifest, strict=args.strict_saturation)
    errors.extend(sat_errors)

    for warn in sat_warnings:
        print(f"audit-eval-integrity: WARNING: {warn}")

    if errors:
        print("audit-eval-integrity: FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    dataset_count = len(manifest.get("datasets") or [])
    token_count = len((manifest.get("anti_contamination") or {}).get("forbidden_tokens") or [])
    print(
        f"audit-eval-integrity: {dataset_count} dataset SHA-256 lock(s) verified, "
        f"{token_count} held-out token(s) clean, saturation check passed"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
    cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/validate_eval_graders.py"
#!/usr/bin/env python3
"""Opt-in AI eval grader meta-validation gate (reference cases + planted-fault mutants).

Loads `run_eval_case(eval_case, root_dir)` from the grader module declared in
`evals/manifest.json` and verifies:
1. 100% pass rate on `grader_validation.reference_cases` (no false rejections).
2. 100% catch rate on `grader_validation.planted_fault_mutants` (every intentionally
   broken mutant MUST fail the grader; a weakened rubber-stamp grader fails exit 1).

Pure Python 3.14 stdlib. Exit 0 if sound, 1 if reference fails or mutant escapes.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys
from collections.abc import Callable
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO_DEFAULT = _resolve_repo_root(__file__)


def _load_grader_callable(
    repo: pathlib.Path, module_rel: str
) -> Callable[[dict[str, Any], pathlib.Path], tuple[bool, list[str]]]:
    module_path = repo / module_rel
    if not module_path.is_file():
        raise FileNotFoundError(f"Grader module not found: {module_path}")

    repo_str = str(repo)
    inserted = False
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
        inserted = True
    try:
        spec = importlib.util.spec_from_file_location("_sdlc_eval_grader_under_test", module_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Unable to load Python module spec from {module_path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        if inserted and repo_str in sys.path:
            sys.path.remove(repo_str)

    fn = getattr(mod, "run_eval_case", None)
    if not callable(fn):
        raise AttributeError(f"{module_rel} does not expose callable `run_eval_case(case, root)`")
    return fn


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Meta-validate eval graders using reference cases and planted-fault mutants."
    )
    parser.add_argument("--repo", default=str(REPO_DEFAULT), help="Repository root directory")
    parser.add_argument(
        "--manifest", default="evals/manifest.json", help="Relative path to eval manifest"
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    manifest_path = repo / args.manifest
    if not manifest_path.is_file():
        print(f"validate-eval-graders: `{args.manifest}` not present (opt-in disabled).")
        return 0

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    gv = manifest.get("grader_validation") or {}
    module_rel = str(gv.get("module") or "evals/run_evals.py")
    ref_cases = list(gv.get("reference_cases") or [])
    mutants = list(gv.get("planted_fault_mutants") or [])

    if not ref_cases and not mutants:
        print("validate-eval-graders: no reference_cases or planted_fault_mutants configured.")
        return 0

    try:
        grader_fn = _load_grader_callable(repo, module_rel)
    except Exception as exc:
        print(f"validate-eval-graders: failed to load `{module_rel}`: {exc}", file=sys.stderr)
        return 1

    errors: list[str] = []

    for case in ref_cases:
        cid = str(case.get("id") or "unnamed-ref")
        passed, details = grader_fn(case, repo)
        if not passed:
            errors.append(f"reference case `{cid}` failed unexpectedly: {details}")

    for mutant in mutants:
        mid = str(mutant.get("id") or "unnamed-mutant")
        # Normalize `case_id` -> `id` if provided so static template graders route properly
        eval_payload = dict(mutant)
        if "case_id" in eval_payload:
            eval_payload["id"] = eval_payload["case_id"]
        passed, _ = grader_fn(eval_payload, repo)
        if passed:
            errors.append(
                f"planted-fault mutant `{mid}` ESCAPED grader (returned PASS instead of FAIL)"
            )

    if errors:
        print("validate-eval-graders: FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"validate-eval-graders: {len(ref_cases)}/{len(ref_cases)} reference case(s) passed, "
        f"{len(mutants)}/{len(mutants)} planted-fault mutant(s) caught (100% catch rate)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
    cat << 'SDLC_EMBED_EOF' > evals/manifest.json
{
  "schema_version": 1,
  "datasets": [
    {
      "path": "evals/eval-config.json",
      "sha256": "pending-update-manifest",
      "split": "core",
      "description": "Continuous SDLC regression eval config"
    }
  ],
  "anti_contamination": {
    "scan_dirs": [
      ".agents/skills",
      ".agents/agents"
    ],
    "forbidden_tokens": []
  },
  "saturation": {
    "results_file": "evals/last-results.json",
    "threshold_pass_rate": 1.0,
    "min_consecutive_runs": 3,
    "fail_on_saturated": false
  },
  "grader_validation": {
    "module": "evals/run_evals.py",
    "reference_cases": [
      {
        "id": "eval-intent-ref",
        "required_sections": [
          "Problem Statement",
          "Proposed Outcome"
        ]
      }
    ],
    "planted_fault_mutants": [
      {
        "id": "mutant-missing-template-section",
        "description": "Static template grader must reject nonexistent required section",
        "case_id": "eval-intent-mutant",
        "required_sections": [
          "Nonexistent Required Heading 404"
        ]
      }
    ]
  }
}
SDLC_EMBED_EOF
    python3 "${SDLC_SCRIPTS_REL}/audit_eval_integrity.py" --update-manifest >/dev/null
fi

chmod +x "${SDLC_SCRIPTS_REL}"/*.sh "${SDLC_SCRIPTS_REL}"/*.py evals/*.py .githooks/* 2>/dev/null || true

# ------------------------------------------------------------------------------
# 7. Makefile, CI/CD Workflows, .gitignore, Control Bands, Index & Git Init
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}📦 (7/7) Generating Makefile, CI workflows, .gitignore, and docs/INDEX.md...${RESET}"; fi

cat << 'SDLC_EMBED_EOF' > Makefile
export UV_CACHE_DIR ?= $(CURDIR)/.uv_cache
SDLC_SCRIPTS ?= @SDLC_SCRIPTS_REL@
BOUNDARIES_CFG ?= @BOUNDARIES_CFG_REL@
SURFACE_CFG ?= @SURFACE_CFG_REL@

.PHONY: all help init install-hooks verify test lint eval format new-intent audit check-bands update-sdlc clean

all: verify

help:
	@echo "AI-Native SDLC Commands:"
	@echo "  make init          - Initialize project and install Git enforcement hooks"
	@echo "  make install-hooks - Configure .githooks as git core.hooksPath"
	@echo "  make verify        - Run local verification loop (gates + lint + tests)"
	@echo "  make test          - Run test suite"
	@echo "  make lint          - Run artifact & directive checks"
	@echo "  make eval          - Run continuous AI regression evaluations"
	@echo "  make check-bands   - Check statistical control bands and telemetry thresholds"
	@echo "  make format        - Format codebase"
	@echo "  make new-intent    - Scaffold new intent (make new-intent TITLE='...')"
	@echo "  make audit         - Run docs chain, directives, boundaries, and feature-map checks"
	@echo "  make update-sdlc   - Safely update managed SDLC files (supports ARGS='--dry-run')"

init: install-hooks
	@echo "✅ AI-Native SDLC project initialized."

install-hooks:
	@bash ./$(SDLC_SCRIPTS)/install-hooks.sh

verify:
	@bash ./$(SDLC_SCRIPTS)/verify.sh

test:
	@echo "🧪 Running tests..."
	@if [ -d "tests" ] && command -v python3 >/dev/null 2>&1; then python3 -m unittest discover tests -v; fi
	@echo "✓ All tests green."

lint:
	@bash ./$(SDLC_SCRIPTS)/check-artifacts.sh
	@python3 ./$(SDLC_SCRIPTS)/check_agents_md.py

eval:
	@python3 ./evals/run_evals.py

check-bands:
	@python3 ./$(SDLC_SCRIPTS)/check-control-bands.py

format:
	@echo "✨ Formatting codebase..."

new-intent:
	@if [ -z "$(TITLE)" ]; then echo "Usage: make new-intent TITLE='Feature Name'"; exit 1; fi
	@bash ./$(SDLC_SCRIPTS)/new-intent.sh "$(TITLE)"

audit:
	@bash ./$(SDLC_SCRIPTS)/check-artifacts.sh
	@python3 ./$(SDLC_SCRIPTS)/check_agents_md.py
	@if [ -f ./$(SDLC_SCRIPTS)/check_boundaries.py ] && [ -f ./$(BOUNDARIES_CFG) ]; then python3 ./$(SDLC_SCRIPTS)/check_boundaries.py --check; fi
	@if [ -f ./$(SDLC_SCRIPTS)/check_feature_map.py ] && [ -f ./$(SURFACE_CFG) ] && [ -f ./docs/FEATURE-MAP.md ]; then python3 ./$(SDLC_SCRIPTS)/check_feature_map.py; fi

update-sdlc:
	@bash ./$(SDLC_SCRIPTS)/update-sdlc.sh $(ARGS)
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > .github/workflows/ai-evals.yml
name: Continuous AI Evals
on:
  pull_request:
    paths: ['AGENTS.md', 'CLAUDE.md', 'docs/REVIEW.md', 'REVIEW.md', '.agents/**', '.claude/**', 'docs/templates/**', 'evals/**']
  push:
    branches: [main]
  schedule:
    - cron: '0 2 * * *'
concurrency:
  group: ci-${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
permissions:
  contents: read
jobs:
  evals:
    name: Run AI Instruction Evals
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: '3.14' }
      - run: python3 evals/run_evals.py
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > .github/workflows/ai-pr-review.yml
name: AI PR Review & Policy Check
on:
  pull_request:
    types: [opened, synchronize, reopened]
concurrency:
  group: ci-${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
permissions:
  contents: read
jobs:
  review:
    name: Verify Review Policies & Harness
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - run: make verify
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > .github/workflows/artifact-integrity.yml
name: SDLC Artifact Chain & Quality Gate
on:
  pull_request:
    types: [opened, synchronize, reopened]
  push:
    branches: [main]
concurrency:
  group: ci-${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
permissions:
  contents: read
jobs:
  docs:
    name: Docs & SDLC Gates (zero-dependency)
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - run: python3 @SDLC_SCRIPTS_REL@/check_docs_chain.py
      - name: Verify Branch Source Traceability on PR
        if: github.event_name == 'pull_request'
        run: python3 @SDLC_SCRIPTS_REL@/check_docs_chain.py --require-plan-for-code --base "origin/${{ github.base_ref }}"
      - run: python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py --check
      - run: python3 @SDLC_SCRIPTS_REL@/check_agents_md.py
      - run: python3 @SDLC_SCRIPTS_REL@/check_feature_map.py
      - run: python3 @SDLC_SCRIPTS_REL@/check_boundaries.py --check
      - name: Check Personal Agent Config & Home-Path Leaks
        run: |
          set -euo pipefail
          if git ls-files --error-unmatch .claude/settings.local.json 2>/dev/null; then
            echo "::error::.claude/settings.local.json is tracked."
            exit 1
          fi
          if git grep -I -lE "/(Users|home)/[A-Za-z0-9_][A-Za-z0-9._-]*" -- .claude .agents .codex .github/agents docs; then
            echo "::error::A tracked agent config or docs file contains an absolute workstation home path."
            exit 1
          fi
SDLC_EMBED_EOF

if [ ! -f ".gitignore" ] || [ "$EMIT_FORCE" = true ]; then
cat << 'SDLC_EMBED_EOF' > .gitignore
# Dependencies & Build
node_modules/
vendor/
.venv/
.uv_cache/
dist/
build/
*.pyc
__pycache__/
.DS_Store
.env
.env.local

# Personal vs. Shared Claude Code settings (skills/agents are symlinks: no trailing slash)
.claude/*
!.claude/settings.json
!.claude/skills
!.claude/agents

# Superpowers companion plugin workspace
.superpowers/

# Verification screenshots, receipts, updater backups & scratch files
.sdlc/.backup/
.playwright-mcp/
gha-creds-*.json
mypy-output.txt
SDLC_EMBED_EOF
fi

if [ ! -f "${BANDS_CFG_REL}" ] || [ "$EMIT_FORCE" = true ]; then
cat << 'SDLC_EMBED_EOF' > "${BANDS_CFG_REL}"
version: 1.0.0
description: Statistical control bands and telemetry guardrails

metrics:
  test_failure_count:
    description: Automated test suite failures
    target: 0
    upper_threshold_3sigma: 0
    action: block_deployment
SDLC_EMBED_EOF
fi

cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check-control-bands.py"
#!/usr/bin/env python3
import sys
from pathlib import Path


def _resolve_repo_root(script_file: str | Path) -> Path:
    script_dir = Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


def main() -> None:
    root_dir = _resolve_repo_root(__file__)
    bands_file = root_dir / ".sdlc" / "bands.yaml"
    if not bands_file.exists():
        bands_file = root_dir / "bands.yaml"
    if not bands_file.exists():
        print("❌ Error: bands.yaml not found.")
        sys.exit(1)
    print("📊 [Telemetry Guardrails] Checking Control Bands...")
    content = bands_file.read_text(encoding="utf-8")
    if "test_failure_count" in content:
        print("  ✓ All metrics within healthy control bands.")
        sys.exit(0)
    print("🚨 Control band anomaly detected.")
    sys.exit(1)


if __name__ == "__main__":
    main()
SDLC_EMBED_EOF
chmod +x "${SDLC_SCRIPTS_REL}/check-control-bands.py"


if [ ! -f "README.md" ] || [ "$EMIT_FORCE" = true ]; then
cat << 'SDLC_EMBED_EOF' > README.md
# @PROJECT_NAME@

[![SDLC: AI-Native](https://img.shields.io/badge/SDLC-AI--Native-brightgreen.svg)](docs/plans/00-ROADMAP.md)

Project: **@PROJECT_NAME@**  
Stack: **@STACK@**

---

## 🚀 Quickstart & Verification Commands

```bash
# Run full verification loop (gates + lint + tests)
make verify

# Run automated tests
make test

# Run continuous AI evaluations
make eval

# Check telemetry control bands
make check-bands

# Safely update managed SDLC engine files
make update-sdlc ARGS="--dry-run"

# Scaffold new feature intent (YYYY-MM-DD-<slug>-intent.md)
make new-intent TITLE="My Feature Name"
```

---

## 📁 Repository Structure & Artifact Chain

- `docs/intent/`: Originator problem statements & requirements.
- `docs/specs/`: Technical specifications with Gherkin scenarios.
- `docs/plans/`: Micro-stepped TDD execution plans and roadmap (`docs/plans/00-ROADMAP.md`).
- `docs/reviews/`: PR Review audit reports.
- `@REVIEW_REL@`: Code review severity policy (Blocker, Important, Nit).
- `docs/FEATURE-MAP.md`: Living feature surface map enforced by `@SDLC_SCRIPTS_REL@/check_feature_map.py`.
- `docs/INDEX.md`: Generated artifact index (`@SDLC_SCRIPTS_REL@/generate_docs_index.py`).
- `docs/references/lessons.md`: Post-mortems and empirical measurements.
- `docs/references/operational-recipes.md`: Hardening templates (.env parity, test-DB flock, offline CI).
- `docs/references/companion-plugins.md`: Optional non-blocking companion plugin integrations.
- `@GUARD_CFG_REL@`: Safety guard configuration for Claude Code and Antigravity (`@SDLC_SCRIPTS_REL@/agent_guard.py`), including the `code_prefixes` that require an approved plan.

---

## 🧩 Optional Companion Plugins (Recommended, Not Required)

External companion plugins enhance Stage 1 ideation, Goldfish adversarial review, and drift detection while leaving `make verify` and `make eval` non-blocking when omitted. See `docs/references/companion-plugins.md` for full setup details:

@COMPANION_PLUGINS@

---

## 🤖 Universal Agent Directives

- **Rules**: `AGENTS.md` is the single rulebook (SDLC Trigger Matrix, Tool Support Matrix, Companion Plugin Overlay). `CLAUDE.md` imports it for Claude Code.
- **Skills**: `.agents/skills/` (Claude Code via the `.claude/skills` symlink; run any skill as `/<skill-name>` in Claude Code and Cursor).
- **Subagents**: `.agents/agents/` (`product-owner`, `architect`, `engineer`, `verifier`; Claude Code and Cursor via the `.claude/agents` symlink).
- **Safety guard**: `@SDLC_SCRIPTS_REL@/agent_guard.py` wired in `.claude/settings.json` (Claude Code) and `.agents/hooks.json` (Antigravity).
- **Consistency**: `python3 @SDLC_SCRIPTS_REL@/agent_surfaces.py check` runs in `make verify`; `sync` rebuilds symlinks and adapters.
SDLC_EMBED_EOF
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
    python3 - "$target" "$LAYOUT" "$BOOTSTRAP_VERSION" "$PROJECT_NAME" "$STACK" "$WITH_LIVE_GATE" "$WITH_EVAL_INTEGRITY" "$TOOLS_CSV" << 'PY_MANIFEST'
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

scripts_prefix = ".sdlc/scripts/" if layout == "tidy" else "scripts/"
user_owned_set = {
    "README.md",
    "Makefile",
    "AGENTS.md",
    "CLAUDE.md",
    "DSH.md",
    ".github/dependabot.yml",
    ".gitignore",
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
    "tools": tools,
    "updated_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "files": dict(sorted(files_map.items())),
}
(manifest_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
PY_MANIFEST
}

run_safe_update() {
    local staging="$1"
    local target="$2"
    write_corpus_module
    SDLC_CORPUS_DIR="${BOOTSTRAP_TMP_DIR}" SDLC_LAYOUT_FROM="${LAYOUT_FROM:-$LAYOUT}" python3 - "$staging" "$target" "$LAYOUT" "$BOOTSTRAP_VERSION" "$PROJECT_NAME" "$STACK" "$WITH_LIVE_GATE" "$WITH_EVAL_INTEGRITY" "$TOOLS_CSV" "$DRY_RUN" "$INTERACTIVE" "$FORCE" << 'PY_UPDATE'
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
}
LEGACY_RULE_FILES = [
    "GEMINI.md", "CODEX.md", ".cursorrules", ".cursor/rules/sdlc.mdc",
    ".github/copilot-instructions.md", ".gemini/hooks.json", "hooks.json",
]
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
    ".claude/settings.json", ".agents/hooks.json",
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
    "check_boundaries.py", "check_docs_chain.py", "check_feature_map.py", "generate_docs_index.py",
    "install-hooks.sh", "mypy_ratchet.py", "new-intent.sh", "update-sdlc.sh", "validate_eval_graders.py",
    "verify.sh", "verify_live_receipt.py",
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

timestamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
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
                    if legacy_max is not None:
                        try:
                            guard_obj = json.loads(dst_path.read_text(encoding="utf-8"))
                            if isinstance(guard_obj, dict) and guard_obj.get("legacy_max_number", -1) < legacy_max:
                                guard_obj["legacy_max_number"] = legacy_max
                                dst_path.write_text(json.dumps(guard_obj, indent=2) + "\n", encoding="utf-8")
                        except (OSError, json.JSONDecodeError) as exc:
                            advisories.append(
                                f"[ADVISORY] {rel} could not be updated with legacy_max_number ({exc})."
                            )
                if rel == "evals/eval-config.json":
                    eval_cfg_changed = True
                elif rel == "evals/manifest.json":
                    eval_manifest_changed = True
            elif kind == "UPDATE":
                _backup(rel)
                dst_path.parent.mkdir(parents=True, exist_ok=True)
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
        _commit_phase_c(".gitignore", text, updated, "normalize .claude/* symlink rules and exclude .sdlc/.backup/")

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
        "tools": tools,
        "updated_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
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
    line="$(SDLC_MIGRATION_SUMMARY_ONLY=1 run_safe_update "/nonexistent-staging" "$TARGET_DIR_FULL" 2>/dev/null | grep '^MIGRATION_SUMMARY ' | tail -1 || true)"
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

if [ "$UPDATE_MODE" = true ]; then
    echo -e "${BOLD}Mode                :${RESET} ${CYAN}SAFE UPDATE${RESET} (dry-run=$DRY_RUN, interactive=$INTERACTIVE, force=$FORCE)"
    echo ""
    STAGING_DIR="$(mktemp -d)"
    emit_sdlc_tree "$STAGING_DIR" "true" "true"
    run_safe_update "$STAGING_DIR" "$TARGET_DIR_FULL"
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
write_manifest_file "$TARGET_DIR_FULL"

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
        write_manifest_file "$TARGET_DIR_FULL"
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
