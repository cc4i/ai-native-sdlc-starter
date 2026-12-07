#!/usr/bin/env bash
# ==============================================================================
# update-sdlc.sh - Safe Repository SDLC Updater Wrapper
# ==============================================================================
# Invokes upstream bootstrap.sh in --update mode (or --adopt mode when --adopt is passed) against the current repository.
# Resolves both .sdlc/scripts/ (tidy layout) and scripts/ (legacy layout).
# Remote sources are fetched over HTTPS only and verified with SHA-256 before
# they run: a --sha256 pin, or the release's sibling SHA256SUMS file.
# ==============================================================================

set -euo pipefail

ORIG_PWD="$(pwd)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$(basename "${SCRIPT_DIR}")" = "scripts" ] && [ "$(basename "$(dirname "${SCRIPT_DIR}")")" = ".sdlc" ]; then
    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
else
    ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
fi

RELEASE_BASE="https://github.com/cc4i/ai-native-sdlc-starter/releases"
DEFAULT_BOOTSTRAP_URL="${RELEASE_BASE}/latest/download/bootstrap.sh"
SEMVER_REGEX='^v[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9.]+)?$'
HEX64_REGEX='^[0-9A-Fa-f]{64}$'
SCHEME_REGEX='^[A-Za-z][A-Za-z0-9+.-]*://'
SUMS_LINE_REGEX='^[0-9A-Fa-f]{64}[[:space:]]+\*?bootstrap\.sh$'
VERIFY_HINT='pass --sha256=<hex> or --allow-unverified'

SOURCE_ARG=""
TAG_ARG=""
SHA256_PIN="${SDLC_BOOTSTRAP_SHA256:-}"
CHECKSUM_URL=""
ALLOW_UNVERIFIED=false
ACTION="--update"
PASS_ARGS=()
TEMP_DIR=""

cleanup() {
    if [ -n "${TEMP_DIR}" ] && [ -d "${TEMP_DIR}" ]; then
        rm -rf "${TEMP_DIR}"
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

usage() {
    cat << EOF
Usage: $(basename "$0") [options]

Safely update SDLC scripts, templates, skills, and hooks in this repository.

Options:
  --from=<path|url>     Use a specific local bootstrap.sh file or https:// URL
  --from <path|url>     Same as --from=<path|url>
  --tag=<vX.Y.Z>        Use bootstrap.sh from a specific GitHub release (cannot combine with --from)
  --sha256=<hex64>      Require this SHA-256 for bootstrap.sh (skips SHA256SUMS lookup)
  --checksum-url=<url>  Fetch SHA256SUMS from this https:// URL instead of the source's directory
  --allow-unverified    Run a remote bootstrap.sh without SHA-256 verification (prints a warning)
  --adopt               Run bootstrap.sh in brownfield --adopt mode (default: --update)
  --audit               Run read-only brownfield preflight audit (requires --adopt)
  --json                Emit machine-readable sdlc-adopt-audit/v1 JSON (with --adopt --audit)
  --components=<csv>    Select adoption components (baseline,surfaces,gates,ci,all)
  --activate-hooks      Configure git core.hooksPath to .githooks when eligible
  --no-hooks            Leave git core.hooksPath unchanged
  --dry-run             Preview CREATE/UPDATE/SKIP classification and JSON advisories only
  --interactive         Prompt [y/N/d] on locally modified managed files
  --force               Force overwrite modified managed files after backup (never overwrites user-owned)
  --tools=<csv|all>     Override optional directive tools (codex,dsh,cursor,copilot,all)
  --install-plugins=<csv|all>  Install companion plugins (egm,superpowers,modern-web-guidance,chrome-devtools,all)
  --with-live-gate      Enable Tier 3 cryptographic live verification receipt gate
  --with-eval-integrity Enable Tier 3 eval SHA-256 lock & grader meta-validation
  --no-ci               Do not generate .github/workflows/sdlc-ci.yml
  --with-ci             Re-enable the generated CI workflow
  --stack=<stack>       Override detected tech stack (python|typescript|go|rust|polyglot|generic)
  --name=<name>         Override detected project name
  --yes, -y             Skip the setup wizard and accept defaults
  --keep-layout         Keep a legacy root layout instead of migrating to .sdlc/
  -h, --help            Show this help message

Environment:
  SDLC_BOOTSTRAP_PATH   Local bootstrap.sh override
  SDLC_BOOTSTRAP_URL    Remote bootstrap.sh https:// URL override
  SDLC_BOOTSTRAP_SHA256 SHA-256 pin, same as --sha256

Remote sources default to ${DEFAULT_BOOTSTRAP_URL}
and are verified against the SHA256SUMS file next to them. Pin --sha256 from a
trusted out-of-band source to protect against a compromised release.
EOF
}

die() {
    echo "❌ $1" >&2
    exit 1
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
                die "Error: --from requires a path or URL argument."
            fi
            SOURCE_ARG="$2"
            shift
            ;;
        --tag=*)
            TAG_ARG="${1#*=}"
            ;;
        --sha256=*)
            SHA256_PIN="${1#*=}"
            ;;
        --checksum-url=*)
            CHECKSUM_URL="${1#*=}"
            ;;
        --allow-unverified)
            ALLOW_UNVERIFIED=true
            ;;
        --adopt)
            ACTION="--adopt"
            ;;
        --dry-run|--interactive|--force|--audit|--json|--components=*|--activate-hooks|--no-hooks|--tools=*|--install-plugins=*|--with-live-gate|--with-eval-integrity|--no-ci|--with-ci|--stack=*|--name=*|--yes|-y|--keep-layout)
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

if [ -n "$TAG_ARG" ] && [ -n "$SOURCE_ARG" ]; then
    die "Error: --tag and --from cannot be combined"
fi
if [ -n "$TAG_ARG" ] && ! [[ "$TAG_ARG" =~ $SEMVER_REGEX ]]; then
    die "Error: --tag must match vX.Y.Z"
fi
if [ -n "$SHA256_PIN" ] && ! [[ "$SHA256_PIN" =~ $HEX64_REGEX ]]; then
    die "Error: --sha256 must be 64 hexadecimal characters"
fi
if [ -n "$CHECKSUM_URL" ] && [[ "$CHECKSUM_URL" != https://* ]]; then
    die "Error: only https:// URLs are allowed for checksum sources"
fi

resolve_local_path() {
    local candidate="$1"
    if [[ "$candidate" = /* ]]; then
        printf '%s\n' "$candidate"
    else
        printf '%s/%s\n' "$ORIG_PWD" "$candidate"
    fi
}

to_lower() {
    printf '%s' "$1" | tr '[:upper:]' '[:lower:]'
}

compute_sha256() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | awk '{print $1}'
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 "$1" | awk '{print $1}'
    else
        python3 -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$1"
    fi
}

download() {
    curl --proto '=https' --proto-redir '=https' --tlsv1.2 -fsSL --retry 2 --max-time 120 "$1" -o "$2"
}

verify_sha256() {
    local file="$1" label="$2" expected="$3" actual
    actual="$(to_lower "$(compute_sha256 "$file")")"
    if [ "$actual" != "$expected" ]; then
        die "Error: SHA-256 mismatch for ${label} (expected ${expected}, got ${actual}); ${VERIFY_HINT}"
    fi
}

if [ -n "$SOURCE_ARG" ]; then
    SOURCE_VALUE="$SOURCE_ARG"
elif [ -n "$TAG_ARG" ]; then
    SOURCE_VALUE="${RELEASE_BASE}/download/${TAG_ARG}/bootstrap.sh"
elif [ -n "${SDLC_BOOTSTRAP_PATH:-}" ]; then
    SOURCE_VALUE="${SDLC_BOOTSTRAP_PATH}"
elif [ -n "${SDLC_BOOTSTRAP_URL:-}" ]; then
    SOURCE_VALUE="${SDLC_BOOTSTRAP_URL}"
elif [ -f "${ROOT_DIR}/bootstrap.sh" ]; then
    SOURCE_VALUE="${ROOT_DIR}/bootstrap.sh"
else
    SOURCE_VALUE="${DEFAULT_BOOTSTRAP_URL}"
fi

SOURCE_IS_REMOTE=false
if [[ "$SOURCE_VALUE" =~ $SCHEME_REGEX ]]; then
    if [[ "$SOURCE_VALUE" != https://* ]]; then
        die "Error: only https:// URLs are allowed for bootstrap sources (got '${SOURCE_VALUE%%://*}://')"
    fi
    SOURCE_IS_REMOTE=true
fi
if [ -n "$CHECKSUM_URL" ] && [ "$SOURCE_IS_REMOTE" = false ]; then
    die "Error: --checksum-url requires a remote https:// source"
fi

EXPECTED=""
if [ -n "$SHA256_PIN" ]; then
    EXPECTED="$(to_lower "$SHA256_PIN")"
fi

if [ "$SOURCE_IS_REMOTE" = true ]; then
    if ! command -v curl >/dev/null 2>&1; then
        die "Error: 'curl' is required to fetch ${SOURCE_VALUE} (or pass --from /path/to/bootstrap.sh)."
    fi
    TEMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/sdlc-update.XXXXXX")"
    BOOTSTRAP_FILE="${TEMP_DIR}/bootstrap.sh"
    if ! download "$SOURCE_VALUE" "$BOOTSTRAP_FILE"; then
        die "Error: failed to download ${SOURCE_VALUE}"
    fi
    if [ -z "$EXPECTED" ]; then
        if [ "$ALLOW_UNVERIFIED" = true ]; then
            echo "WARNING: running unverified bootstrap.sh from ${SOURCE_VALUE}" >&2
        else
            SUMS_URL="${CHECKSUM_URL:-${SOURCE_VALUE%/*}/SHA256SUMS}"
            SUMS_FILE="${TEMP_DIR}/SHA256SUMS"
            if ! download "$SUMS_URL" "$SUMS_FILE"; then
                die "Error: cannot verify SHA-256 of ${SOURCE_VALUE} (failed to download ${SUMS_URL}); ${VERIFY_HINT}"
            fi
            MATCH_COUNT="$(grep -cE "$SUMS_LINE_REGEX" "$SUMS_FILE" || true)"
            if [ "$MATCH_COUNT" = "0" ]; then
                die "Error: cannot verify SHA-256 of ${SOURCE_VALUE} (no bootstrap.sh entry in ${SUMS_URL}); ${VERIFY_HINT}"
            fi
            if [ "$MATCH_COUNT" != "1" ]; then
                die "Error: cannot verify SHA-256 of ${SOURCE_VALUE} (${MATCH_COUNT} bootstrap.sh entries in ${SUMS_URL}); ${VERIFY_HINT}"
            fi
            EXPECTED="$(to_lower "$(grep -E "$SUMS_LINE_REGEX" "$SUMS_FILE" | awk '{print $1}')")"
        fi
    fi
else
    BOOTSTRAP_FILE="$(resolve_local_path "$SOURCE_VALUE")"
fi

if [ ! -f "$BOOTSTRAP_FILE" ]; then
    die "Error: bootstrap source not found at '$BOOTSTRAP_FILE'."
fi
if [ -n "$EXPECTED" ]; then
    verify_sha256 "$BOOTSTRAP_FILE" "$SOURCE_VALUE" "$EXPECTED"
fi

cd "${ROOT_DIR}"
set +e
if [ ${#PASS_ARGS[@]} -gt 0 ]; then
    bash "$BOOTSTRAP_FILE" "$ROOT_DIR" "$ACTION" "${PASS_ARGS[@]}"
else
    bash "$BOOTSTRAP_FILE" "$ROOT_DIR" "$ACTION"
fi
rc=$?
set -e
exit "$rc"
