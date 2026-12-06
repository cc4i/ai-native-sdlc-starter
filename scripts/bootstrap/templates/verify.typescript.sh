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
echo "🚀 [SDLC Verify - TypeScript] Running Local Verification Loop..."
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

echo "🧹 (2/4) Running shell syntax, TypeScript typecheck, and lint checks..."
for script in .sdlc/scripts/*.sh scripts/*.sh; do
    if [ -f "$script" ]; then
        bash -n "$script"
    fi
done

PM="npm"
if [ -f "pnpm-lock.yaml" ] && command -v pnpm >/dev/null 2>&1; then
    PM="pnpm"
fi

TS_LINT_RAN=false
if [ -f "tsconfig.json" ]; then
    if [ -x "./node_modules/.bin/tsc" ]; then
        ./node_modules/.bin/tsc --noEmit
    elif command -v tsc >/dev/null 2>&1; then
        tsc --noEmit
    else
        echo "  ❌ Error: tsconfig.json exists but tsc was not found (./node_modules/.bin/tsc or PATH)." >&2
        exit 1
    fi
    TS_LINT_RAN=true
fi

if [ -f "package.json" ]; then
    if python3 -c 'import json,sys; d=json.load(open("package.json",encoding="utf-8")); s=d.get("scripts"); sys.exit(0 if isinstance(s,dict) and "lint" in s else 1)' 2>/dev/null; then
        "$PM" run lint
        TS_LINT_RAN=true
    elif [ -x "./node_modules/.bin/eslint" ]; then
        ./node_modules/.bin/eslint .
        TS_LINT_RAN=true
    elif command -v eslint >/dev/null 2>&1; then
        eslint .
        TS_LINT_RAN=true
    fi
fi

if [ "$TS_LINT_RAN" = false ] && command -v node >/dev/null 2>&1; then
    find . \( -path './node_modules' -o -path './.git' -o -path './.sdlc' -o -path './dist' -o -path './build' -o -path './.next' -o -path './coverage' \) -prune \
        -o -type f \( -name '*.js' -o -name '*.mjs' \) -exec sh -c 'for f do node -c "$f" || exit 1; done' _ {} +
fi
echo "  ✓ Scripts and TypeScript checks valid."

echo "🧪 (3/4) Executing TypeScript/JS test suite..."
if [ "$MODE" = "fast" ] && [ -f "${SDLC_SCRIPTS_DIR}/check_affected_tests.py" ]; then
    python3 "${SDLC_SCRIPTS_DIR}/check_affected_tests.py" --run
elif [ ! -f "package.json" ]; then
    echo "  [skip] No package.json yet."
elif python3 -c 'import json,sys; d=json.load(open("package.json",encoding="utf-8")); s=d.get("scripts"); sys.exit(0 if isinstance(s,dict) and "test" in s else 1)' 2>/dev/null; then
    "$PM" test
elif [ -x "./node_modules/.bin/vitest" ]; then
    ./node_modules/.bin/vitest run
else
    echo "  [skip] No test script or vitest binary configured."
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
