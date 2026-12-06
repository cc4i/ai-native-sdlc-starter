#!/usr/bin/env bash
# ==============================================================================
# release.sh - AI-Native SDLC Release Management Script
# ==============================================================================
# Synchronizes the four SSOT version declarations (--sync-version) or validates,
# builds, checksums, and tags a release (<vX.Y.Z>) without modifying commits.
#
# Usage:
#   bash scripts/release.sh <vX.Y.Z> [--dry-run] [--skip-verify] [--push]
#   bash scripts/release.sh --sync-version <X.Y.Z> [--dry-run]
# ==============================================================================

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

BOLD="\033[1m"
GREEN="\033[0;32m"
BLUE="\033[0;34m"
YELLOW="\033[0;33m"
RED="\033[0;31m"
RESET="\033[0m"

VERSION=""
SYNC_MODE=false
SYNC_VERSION=""
DRY_RUN=false
SKIP_VERIFY=false
PUSH=false
TMP_STAGE_DIR=""

cleanup() {
    if [ -n "${TMP_STAGE_DIR}" ] && [ -d "${TMP_STAGE_DIR}" ]; then
        rm -rf "${TMP_STAGE_DIR}"
    fi
}
trap cleanup EXIT INT TERM

usage() {
    echo "Usage:"
    echo "  $0 <vX.Y.Z> [--dry-run] [--skip-verify] [--push]"
    echo "  $0 --sync-version <X.Y.Z> [--dry-run]"
}

sha256_hash_files() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$@"
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 "$@"
    else
        echo -e "${RED}Error: Neither sha256sum nor shasum is installed.${RESET}" >&2
        return 1
    fi
}

sha256_verify_file() {
    local sums_file="$1"
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum -c "$sums_file"
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 -c "$sums_file"
    else
        echo -e "${RED}Error: Neither sha256sum nor shasum is installed.${RESET}" >&2
        return 1
    fi
}

verify_ssot_parity() {
    local expected="$1"
    python3 - "$expected" << 'PY_SSOT'
import pathlib
import re
import sys
import tomllib

expected = sys.argv[1]

pyproject_path = pathlib.Path("pyproject.toml")
if not pyproject_path.is_file():
    raise SystemExit("Error: pyproject.toml not found.")
pyproject_ver = tomllib.loads(pyproject_path.read_text(encoding="utf-8")).get("project", {}).get("version")

init_path = pathlib.Path("src/ai_sdlc/__init__.py")
if not init_path.is_file():
    raise SystemExit("Error: src/ai_sdlc/__init__.py not found.")
init_m = re.search(
    r'(?m)^__version__\s*=\s*["\']([^"\']+)["\']',
    init_path.read_text(encoding="utf-8"),
)

tpl_path = pathlib.Path("scripts/bootstrap/template.sh")
if not tpl_path.is_file():
    raise SystemExit("Error: scripts/bootstrap/template.sh not found.")
tpl_m = re.search(
    r'(?m)^SDLC_VERSION="([^"]+)"',
    tpl_path.read_text(encoding="utf-8"),
)

boot_path = pathlib.Path("bootstrap.sh")
if not boot_path.is_file():
    raise SystemExit("Error: bootstrap.sh not found.")
boot_m = re.search(
    r'(?m)^SDLC_VERSION="([^"]+)"',
    boot_path.read_text(encoding="utf-8"),
)

values = {
    "pyproject.toml": pyproject_ver,
    "src/ai_sdlc/__init__.py": init_m.group(1) if init_m else None,
    "scripts/bootstrap/template.sh": tpl_m.group(1) if tpl_m else None,
    "bootstrap.sh": boot_m.group(1) if boot_m else None,
}
mismatches = {name: val for name, val in values.items() if val != expected}
if mismatches:
    raise SystemExit(
        f"Error: SSOT version drift detected (expected '{expected}'): {mismatches}"
    )
PY_SSOT
}

while [[ $# -gt 0 ]]; do
    arg="$1"
    case "$arg" in
        -h|--help)
            usage
            exit 0
            ;;
        --dry-run)
            DRY_RUN=true
            ;;
        --skip-verify)
            SKIP_VERIFY=true
            ;;
        --push)
            PUSH=true
            ;;
        --sync-version)
            if [[ $# -lt 2 ]]; then
                echo -e "${RED}Error: --sync-version requires a semantic version argument (e.g. 1.2.0).${RESET}" >&2
                exit 1
            fi
            SYNC_MODE=true
            SYNC_VERSION="$2"
            shift
            ;;
        --sync-version=*)
            SYNC_MODE=true
            SYNC_VERSION="${arg#*=}"
            ;;
        -*)
            echo -e "${RED}Error: Unknown option '$arg'.${RESET}" >&2
            usage >&2
            exit 1
            ;;
        *)
            if [ -n "$VERSION" ]; then
                echo -e "${RED}Error: Unexpected extra argument '$arg'.${RESET}" >&2
                usage >&2
                exit 1
            fi
            VERSION="$arg"
            ;;
    esac
    shift
done

if [ "$SYNC_MODE" = true ] && [ -n "$VERSION" ]; then
    echo -e "${RED}Error: --sync-version cannot be combined with positional tag '$VERSION'.${RESET}" >&2
    exit 1
fi

if [ "$SYNC_MODE" = true ]; then
    SYNC_SEMVER_REGEX='^v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?(\+[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?$'
    if [[ ! "$SYNC_VERSION" =~ $SYNC_SEMVER_REGEX ]]; then
        echo -e "${RED}Error: Invalid version format '$SYNC_VERSION'. Must match 'X.Y.Z' (e.g. 1.2.0).${RESET}" >&2
        exit 1
    fi
    PKG_VER="${SYNC_VERSION#v}"
    if [ "$DRY_RUN" = true ]; then
        echo -e "${YELLOW}Dry run: would synchronize version ${PKG_VER} across pyproject.toml, src/ai_sdlc/__init__.py, scripts/bootstrap/template.sh, and bootstrap.sh.${RESET}"
        exit 0
    fi

    python3 - "$PKG_VER" << 'PY_SYNC'
import pathlib
import re
import sys

ver = sys.argv[1]

pyproject_path = pathlib.Path("pyproject.toml")
pyproject_text = pyproject_path.read_text(encoding="utf-8")
lines = pyproject_text.splitlines(keepends=True)
in_project = False
updated_pyproject = []
replaced_pyproject = False
for line in lines:
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        in_project = stripped == "[project]"
    elif in_project and not replaced_pyproject and re.match(r'^version\s*=\s*["\'][^"\']*["\']', stripped):
        line = re.sub(r'^(version\s*=\s*["\'])[^"\']*(["\'])', rf'\g<1>{ver}\g<2>', line, count=1)
        replaced_pyproject = True
    updated_pyproject.append(line)
if not replaced_pyproject:
    raise SystemExit("Error: Could not find [project].version in pyproject.toml")
pyproject_path.write_text("".join(updated_pyproject), encoding="utf-8")

init_path = pathlib.Path("src/ai_sdlc/__init__.py")
init_text = init_path.read_text(encoding="utf-8")
new_init, init_n = re.subn(
    r'(?m)^(__version__\s*=\s*["\'])[^"\']*(["\'])',
    rf'\g<1>{ver}\g<2>',
    init_text,
    count=1,
)
if init_n != 1:
    raise SystemExit("Error: Could not find __version__ in src/ai_sdlc/__init__.py")
init_path.write_text(new_init, encoding="utf-8")

tpl_path = pathlib.Path("scripts/bootstrap/template.sh")
tpl_text = tpl_path.read_text(encoding="utf-8")
new_tpl, tpl_n = re.subn(
    r'(?m)^(?:SDLC_VERSION|BOOTSTRAP_VERSION)="[^"]*"',
    f'SDLC_VERSION="{ver}"',
    tpl_text,
    count=1,
)
if tpl_n != 1:
    raise SystemExit("Error: Could not find SDLC_VERSION in scripts/bootstrap/template.sh")
tpl_path.write_text(new_tpl, encoding="utf-8")
PY_SYNC

    python3 scripts/build_bootstrap.py build
    verify_ssot_parity "$PKG_VER"
    python3 scripts/build_bootstrap.py --check
    echo -e "${GREEN}✅ Synchronized all 4 SSOT version targets to ${PKG_VER}.${RESET}"
    echo "Review 'git diff' and stage/branch your changes before cutting a release."
    exit 0
fi

if [ -z "$VERSION" ]; then
    echo -e "${RED}Error: Version argument required (e.g. v1.1.0).${RESET}" >&2
    usage >&2
    exit 1
fi

TAG_SEMVER_REGEX='^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?(\+[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?$'
if [[ ! "$VERSION" =~ $TAG_SEMVER_REGEX ]]; then
    echo -e "${RED}Error: Invalid version format '$VERSION'. Must match 'vX.Y.Z' (e.g. v1.1.0).${RESET}" >&2
    exit 1
fi

PKG_VER="${VERSION#v}"

echo -e "${BLUE}${BOLD}🚀 [AI-Native SDLC Release] Preparing release ${VERSION}...${RESET}"

# 1. Check if tag already exists
if git rev-parse -q --verify "refs/tags/${VERSION}" >/dev/null 2>&1; then
    echo -e "${RED}❌ Error: Git tag '${VERSION}' already exists.${RESET}" >&2
    exit 1
fi

# 2. Verify working tree is clean (including untracked files)
if [ -n "$(git status --porcelain)" ]; then
    if [ "$DRY_RUN" = true ]; then
        echo -e "${YELLOW}⚠️  Warning: Working tree has uncommitted or untracked changes; continuing dry run.${RESET}"
    else
        echo -e "${RED}❌ Error: Working tree has uncommitted or untracked changes. Please clean or branch first.${RESET}" >&2
        exit 1
    fi
fi

# 3. Verify 4-target SSOT parity and packed bootstrap integrity
verify_ssot_parity "$PKG_VER"
python3 scripts/build_bootstrap.py --check

# 4. Run verification harness (skipped in --dry-run to avoid pytest recursion and mutations)
if [ "$DRY_RUN" = true ]; then
    echo -e "${YELLOW}ℹ️  [dry-run] Skipping ./scripts/verify.sh.${RESET}"
elif [ "$SKIP_VERIFY" = false ]; then
    echo -e "${BLUE}🧪 Running full verification loop before release...${RESET}"
    bash ./scripts/verify.sh
fi

# 5. Build distributions via uv and verify flat-basename SHA256SUMS
if ! command -v uv >/dev/null 2>&1; then
    echo -e "${RED}❌ Error: 'uv' is required to build Python distributions.${RESET}" >&2
    exit 1
fi

TMP_STAGE_DIR="$(mktemp -d)"
if [ "$DRY_RUN" = true ]; then
    OUT_DIR="${TMP_STAGE_DIR}/dist"
    mkdir -p "${OUT_DIR}"
else
    OUT_DIR="${ROOT_DIR}/dist"
    mkdir -p "${OUT_DIR}"
    rm -f "${OUT_DIR}"/*.whl "${OUT_DIR}"/*.tar.gz "${OUT_DIR}/SHA256SUMS"
fi

uv build --out-dir "${OUT_DIR}"

SUMS_FILE="${OUT_DIR}/SHA256SUMS"
{
    (cd "${ROOT_DIR}" && sha256_hash_files bootstrap.sh)
    (cd "${OUT_DIR}" && sha256_hash_files *.whl *.tar.gz)
} > "${SUMS_FILE}"

VERIFY_STAGE="${TMP_STAGE_DIR}/verify"
mkdir -p "${VERIFY_STAGE}"
cp "${ROOT_DIR}/bootstrap.sh" "${VERIFY_STAGE}/bootstrap.sh"
cp "${OUT_DIR}"/*.whl "${OUT_DIR}"/*.tar.gz "${SUMS_FILE}" "${VERIFY_STAGE}/"
(cd "${VERIFY_STAGE}" && sha256_verify_file SHA256SUMS)

if [ "$DRY_RUN" = true ]; then
    echo -e "${YELLOW}ℹ️  Dry run mode enabled (read-only simulation; dist/ and git tags untouched).${RESET}"
    echo "  - Target Tag: $VERSION"
    echo "  - Clean Version: $PKG_VER"
    echo "  - Preview SHA256SUMS:"
    sed 's/^/      /' "${SUMS_FILE}"
    echo -e "${GREEN}✓ Dry run completed successfully.${RESET}"
    exit 0
fi

# 6. Create & Verify Annotated Git Tag
git tag -a "$VERSION" -m "Release $VERSION - AI-Native SDLC"
git rev-parse -q --verify "refs/tags/${VERSION}" >/dev/null
echo -e "${GREEN}${BOLD}✅ Release tag '$VERSION' created successfully!${RESET}"

# 7. Push Tag if --push requested, otherwise prompt
if [ "$PUSH" = true ]; then
    echo -e "${BLUE}🚀 Pushing tag '$VERSION' to origin...${RESET}"
    git push origin "refs/tags/${VERSION}"
    echo -e "${GREEN}${BOLD}✅ Tag '$VERSION' pushed to GitHub! Release workflow triggered.${RESET}"
else
    echo ""
    echo "To publish this release to GitHub and trigger release workflow, run:"
    echo -e "  git push origin refs/tags/$VERSION"
    echo "Or run with --push: bash scripts/release.sh $VERSION --push"
fi
