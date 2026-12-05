#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo "Usage: verify.sh [--fast]" >&2
}

MODE="full"
if [ "$#" -gt 1 ]; then
    usage
    exit 2
fi
if [ "$#" -eq 1 ]; then
    case "$1" in
        --fast) MODE="fast" ;;
        *)
            usage
            exit 2
            ;;
    esac
fi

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

echo "=================================================="
echo "🚀 [SDLC Verify - Go] Running Local Verification Loop..."
echo "Mode: ${MODE}"
echo "=================================================="

echo "🔍 (1/4) Checking artifact integrity, index, directives, boundaries, and feature map..."
if [ -e ".git" ] && [ -z "${CI:-}" ] && [ -z "${GITHUB_ACTIONS:-}" ]; then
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

echo "🧹 (2/4) Running shell syntax, gofmt, and go vet checks..."
for script in .sdlc/scripts/*.sh scripts/*.sh; do
    if [ -f "$script" ]; then
        bash -n "$script"
    fi
done
if [ -f "go.mod" ]; then
    if ! command -v gofmt >/dev/null 2>&1 || ! command -v go >/dev/null 2>&1; then
        echo "  ❌ Error: go.mod exists but 'go'/'gofmt' was not found on PATH." >&2
        exit 1
    fi
    UNFORMATTED="$(gofmt -l .)"
    if [ -n "$UNFORMATTED" ]; then
        echo "  ❌ Go files are not formatted with gofmt:" >&2
        printf '%s\n' "$UNFORMATTED" >&2
        exit 1
    fi
    go vet ./...
else
    echo "  [skip] No go.mod yet; skipping Go format/vet checks."
fi
echo "  ✓ Scripts and Go checks valid."

echo "🧪 (3/4) Executing Go test suite..."
if [ "$MODE" = "fast" ] && [ -f "${SDLC_SCRIPTS_DIR}/check_affected_tests.py" ]; then
    python3 "${SDLC_SCRIPTS_DIR}/check_affected_tests.py" --run
elif [ -f "go.mod" ]; then
    if ! command -v go >/dev/null 2>&1; then
        echo "  ❌ Error: go.mod exists but 'go' was not found on PATH." >&2
        exit 1
    fi
    go test ./...
else
    echo "  [skip] No go.mod yet."
fi
echo "  ✓ Tests green."

echo "🛡️  (4/4) Scanning newly added code for untracked TODO / FIXME stubs..."
if [ -f "${SDLC_SCRIPTS_DIR}/check_todos.py" ]; then
    if [ "$MODE" = "fast" ] && git rev-parse --git-dir >/dev/null 2>&1 && ! git diff --cached --quiet 2>/dev/null; then
        python3 "${SDLC_SCRIPTS_DIR}/check_todos.py" --repo "${ROOT_DIR}" --staged
    else
        python3 "${SDLC_SCRIPTS_DIR}/check_todos.py" --repo "${ROOT_DIR}"
    fi
else
    echo "  [skip] check_todos.py not present."
fi

echo "=================================================="
echo "✅ [SDLC Verify] ALL CHECKS PASSED. Ready for review."
echo "=================================================="
