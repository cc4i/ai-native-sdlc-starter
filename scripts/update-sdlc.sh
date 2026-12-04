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
