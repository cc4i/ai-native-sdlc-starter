#!/usr/bin/env bash
# ==============================================================================
# verify.sh - Single-Command Local Feedback Verification Harness
# ==============================================================================
# This script is the single source of truth for repository health.
# Antigravity and human developers run this script to ensure zero regressions.
# ==============================================================================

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

# Enforce project-local UV cache to avoid touching external environment or ~/.cache
export UV_CACHE_DIR="${ROOT_DIR}/.uv_cache"

# Check for uv package manager
USE_UV=false
if command -v uv >/dev/null 2>&1; then
    USE_UV=true
fi

echo "=================================================="
echo "🚀 [SDLC Verify] Running Local Verification Loop..."
if [ "$MODE" = "fast" ] && ! { [ "$USE_UV" = true ] && [ -f "pyproject.toml" ]; }; then
    echo "Mode: fast (unittest fallback: tests/unit only; integration tests run in full mode)"
else
    echo "Mode: ${MODE}"
fi
echo "=================================================="

# 1. Check Artifact Integrity, Index & Directives
echo "🔍 (1/4) Checking artifact integrity, index, and directives..."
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
if [ -f "${SDLC_SCRIPTS_DIR}/build_bootstrap.py" ] && [ -f "./scripts/bootstrap/embeds.json" ]; then
    python3 "${SDLC_SCRIPTS_DIR}/build_bootstrap.py" --check
fi
if [ -f "${SDLC_SCRIPTS_DIR}/check_boundaries.py" ] && { [ -f "./.sdlc/boundaries.json" ] || [ -f "./boundaries.json" ]; }; then
    python3 "${SDLC_SCRIPTS_DIR}/check_boundaries.py" --check
fi
if [ -f "${SDLC_SCRIPTS_DIR}/check_feature_map.py" ] && { [ -f "./.sdlc/surface.json" ] || [ -f "./sdlc-surface.json" ]; } && [ -f "./docs/FEATURE-MAP.md" ]; then
    python3 "${SDLC_SCRIPTS_DIR}/check_feature_map.py"
fi

# 2. Syntax / Linting Checks
echo "🧹 (2/4) Running code quality and syntax checks..."
for script in .sdlc/scripts/*.sh scripts/*.sh; do
    if [ -f "$script" ]; then
        bash -n "$script"
    fi
done

if [ "$USE_UV" = true ] && [ -f "pyproject.toml" ]; then
    uv run ruff check .
else
    for pyfile in .sdlc/scripts/*.py scripts/*.py evals/*.py; do
        if [ -f "$pyfile" ]; then
            python3 -m py_compile "$pyfile"
        fi
    done
    PY_GIT=$(git ls-files 'src/**/*.py' 'src/*.py' 'tests/**/*.py' 'tests/*.py' 2>/dev/null || true)
    if [ -n "$PY_GIT" ]; then
        python3 -m py_compile $PY_GIT
    fi
fi

if [ "$MODE" = "full" ] && [ -f "pyproject.toml" ] && [ -f "mypy-baseline.json" ]; then
    MYPY_CMD=()
    if [ "$USE_UV" = true ]; then
        MYPY_CMD=(uv run mypy src scripts)
    elif [ -x ".venv/bin/mypy" ]; then
        MYPY_CMD=(.venv/bin/mypy src scripts)
    elif command -v mypy >/dev/null 2>&1; then
        MYPY_CMD=(mypy src scripts)
    else
        echo "  ❌ mypy missing; run uv sync --dev" >&2
        exit 1
    fi
    if [ -f "${SDLC_SCRIPTS_DIR}/mypy_ratchet.py" ]; then
        MYPY_RC=0
        MYPY_OUT="$("${MYPY_CMD[@]}" 2>&1)" || MYPY_RC=$?
        if [ "$MYPY_RC" -ge 2 ]; then
            printf '%s\n' "$MYPY_OUT"
            exit "$MYPY_RC"
        fi
        printf '%s\n' "$MYPY_OUT" | python3 "${SDLC_SCRIPTS_DIR}/mypy_ratchet.py" --baseline "${ROOT_DIR}/mypy-baseline.json"
    fi
fi
echo "  ✓ Scripts and Python syntax valid."

# 3. Automated Test Suite
echo "🧪 (3/4) Executing automated test suite..."
if [ -d "tests" ]; then
    if [ "$USE_UV" = true ] && [ -f "pyproject.toml" ]; then
        if [ "$MODE" = "fast" ]; then
            uv run pytest tests/ -n auto --dist load -v --ignore=tests/integration/test_bootstrap_e2e.py
        else
            uv run pytest tests/ -n auto --dist load -v
        fi
    else
        if [ "$MODE" = "fast" ]; then
            python3 -m unittest discover -s tests/unit -t . -v
        else
            python3 -m unittest discover tests -v
        fi
    fi
fi
echo "  ✓ Test suite passed cleanly."

# 4. Anti-Shortcut Scan
echo "🛡️  (4/4) Scanning for unapproved shortcuts (TODO / FIXME stubs)..."
if [ -f "${SDLC_SCRIPTS_DIR}/check_todos.py" ]; then
    TODO_ARGS=(--repo "${ROOT_DIR}")
    if [ "$MODE" = "fast" ] && [ -d ".git" ] && ! git diff --cached --quiet 2>/dev/null; then
        TODO_ARGS+=(--staged)
    fi
    python3 "${SDLC_SCRIPTS_DIR}/check_todos.py" "${TODO_ARGS[@]}"
fi

# 5. Codebase Growth & CodeGraph Intelligence Check
SRC_FILE_COUNT=$(git ls-files 'src/*' 'scripts/*' 'tests/*' 2>/dev/null | wc -l | tr -d ' ')
SRC_LOC=$(git ls-files 'src/*' 'scripts/*' 'tests/*' 2>/dev/null | xargs wc -l 2>/dev/null | tail -n 1 | awk '{print $1}' || echo "0")
if [ "${SRC_FILE_COUNT:-0}" -gt 25 ] || [ "${SRC_LOC:-0}" -gt 2500 ]; then
    if [ ! -d ".codegraph" ]; then
        echo ""
        echo "💡 [SDLC Scalability Tip]: Codebase has grown to ${SRC_FILE_COUNT} files (${SRC_LOC} LOC)."
        echo "   AI agents may burn excess tokens or encounter context blindness grepping flat files."
        echo "   Recommended: Run 'codegraph init' to enable instant symbol indexing & blast radius detection."
        echo "   Powered by: https://github.com/colbymchenry/codegraph (colbymchenry/codegraph)"
    fi
fi

echo "=================================================="
echo "✅ [SDLC Verify] ALL CHECKS PASSED. Ready for review."
echo "=================================================="
