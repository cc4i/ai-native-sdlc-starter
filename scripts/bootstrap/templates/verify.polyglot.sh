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

export UV_CACHE_DIR="${ROOT_DIR}/.uv_cache"

echo "=================================================="
echo "🚀 [SDLC Verify - Polyglot] Running Local Verification Loop..."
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

echo "🧹 (2/4) Running shell syntax and active stack lint/typecheck gates..."
for script in .sdlc/scripts/*.sh scripts/*.sh; do
    if [ -f "$script" ]; then
        bash -n "$script"
    fi
done

if [ -f "pyproject.toml" ] || [ -f "ruff.toml" ] || [ -f ".ruff.toml" ]; then
    if command -v python3 >/dev/null 2>&1; then
        find . \( -path './.venv' -o -path './node_modules' -o -path './.git' -o -path './.uv_cache' -o -path './.sdlc/.backup' -o -path './build' -o -path './dist' -o -path './target' -o -path './.next' -o -name '__pycache__' \) -prune \
            -o -type f -name '*.py' -exec python3 -m py_compile {} +
    fi
    if [ -d ".sdlc" ]; then
        RUFF_EXCLUDE=(--extend-exclude .sdlc,evals)
    elif [ -f "scripts/agent_guard.py" ]; then
        RUFF_EXCLUDE=(--extend-exclude scripts,evals)
    else
        RUFF_EXCLUDE=(--extend-exclude evals)
    fi
    if command -v uv >/dev/null 2>&1 && { [ -f "pyproject.toml" ] || [ -d ".venv" ]; } && { [ -x ".venv/bin/ruff" ] || uv run --no-sync ruff --version >/dev/null 2>&1; }; then
        uv run --no-sync ruff check "${RUFF_EXCLUDE[@]}" .
    elif command -v ruff >/dev/null 2>&1; then
        ruff check "${RUFF_EXCLUDE[@]}" .
    fi
fi

if [ "$MODE" = "full" ] && [ -f "${ROOT_DIR}/mypy-baseline.json" ] && [ -f "${SDLC_SCRIPTS_DIR}/mypy_ratchet.py" ] && { [ -f "pyproject.toml" ] || [ -f "mypy.ini" ] || [ -f ".mypy.ini" ] || [ -f "setup.cfg" ]; }; then
    MYPY_CMD=()
    if command -v uv >/dev/null 2>&1 && { [ -f "pyproject.toml" ] || [ -d ".venv" ]; } && { [ -x ".venv/bin/mypy" ] || uv run --no-sync mypy --version >/dev/null 2>&1; }; then
        MYPY_CMD=(uv run --no-sync mypy)
    elif command -v mypy >/dev/null 2>&1; then
        MYPY_CMD=(mypy)
    else
        echo "  ❌ Error: mypy-baseline.json exists but mypy was not found." >&2
        exit 1
    fi
    if [ -d ".sdlc" ]; then
        MYPY_EXCLUDE='(^|/)(\.sdlc|evals|\.venv|\.uv_cache|node_modules)(/|$)'
    elif [ -f "scripts/agent_guard.py" ]; then
        MYPY_EXCLUDE='(^|/)(scripts|evals|\.venv|\.uv_cache|node_modules)(/|$)'
    else
        MYPY_EXCLUDE='(^|/)(evals|\.venv|\.uv_cache|node_modules)(/|$)'
    fi
    MYPY_TARGETS=()
    for d in src app lib; do
        [ -d "$d" ] && MYPY_TARGETS+=("$d")
    done
    if [ ${#MYPY_TARGETS[@]} -eq 0 ]; then
        MYPY_TARGETS=(".")
    fi
    MYPY_RC=0
    MYPY_OUT="$("${MYPY_CMD[@]}" --exclude "$MYPY_EXCLUDE" "${MYPY_TARGETS[@]}" 2>&1)" || MYPY_RC=$?
    if [ "$MYPY_RC" -ge 2 ]; then
        printf '%s\n' "$MYPY_OUT"
        exit "$MYPY_RC"
    fi
    printf '%s\n' "$MYPY_OUT" | python3 "${SDLC_SCRIPTS_DIR}/mypy_ratchet.py" --baseline "${ROOT_DIR}/mypy-baseline.json"
fi

if [ -f "tsconfig.json" ]; then
    if [ -x "./node_modules/.bin/tsc" ]; then
        ./node_modules/.bin/tsc --noEmit
    elif command -v tsc >/dev/null 2>&1; then
        tsc --noEmit
    else
        echo "  ❌ Error: tsconfig.json exists but tsc was not found (./node_modules/.bin/tsc or PATH)." >&2
        exit 1
    fi
fi

if [ -f "package.json" ]; then
    PM="npm"
    if [ -f "pnpm-lock.yaml" ] && command -v pnpm >/dev/null 2>&1; then
        PM="pnpm"
    fi
    if python3 -c 'import json,sys; d=json.load(open("package.json",encoding="utf-8")); s=d.get("scripts"); sys.exit(0 if isinstance(s,dict) and isinstance(s.get("lint"),str) and s["lint"].strip() else 1)' 2>/dev/null; then
        "$PM" run lint
    elif [ -x "./node_modules/.bin/eslint" ]; then
        ./node_modules/.bin/eslint .
    fi
fi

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
fi

if [ -f "Cargo.toml" ]; then
    if ! command -v cargo >/dev/null 2>&1; then
        echo "  ❌ Error: Cargo.toml exists but 'cargo' was not found on PATH." >&2
        exit 1
    fi
    cargo fmt --check
    cargo check --tests
fi
echo "  ✓ Scripts and polyglot checks valid."

echo "🧪 (3/4) Executing polyglot test suites..."
if [ "$MODE" = "fast" ] && [ -f "${SDLC_SCRIPTS_DIR}/check_affected_tests.py" ]; then
    python3 "${SDLC_SCRIPTS_DIR}/check_affected_tests.py" --run
elif [ -n "${SDLC_VERIFY_CMD:-}" ]; then
    bash -c "$SDLC_VERIFY_CMD"
else
    HAS_MANIFEST=0
    if [ -f "package.json" ]; then
        HAS_MANIFEST=1
        PM="npm"
        if [ -f "pnpm-lock.yaml" ] && command -v pnpm >/dev/null 2>&1; then
            PM="pnpm"
        fi
        TS_TEST_KIND="$(python3 -c 'import json,os,re,sys; d=json.load(open("package.json",encoding="utf-8")); s=d.get("scripts"); s=s if isinstance(s,dict) else {}; tr=s.get("test:run"); tc=s.get("test:ci"); t=s.get("test");
(print("run:test:run") or sys.exit(0)) if isinstance(tr,str) and tr.strip() else None;
(print("run:test:ci") or sys.exit(0)) if isinstance(tc,str) and tc.strip() else None;
ci=os.environ.get("CI","").lower()=="true";
nw=isinstance(t,str) and (not re.search(r"\b(vitest|jest)\b",t) or ci or "--watch=false" in t or "--watchAll=false" in t or bool(re.search(r"\brun\b",t)));
(print("test") or sys.exit(0)) if isinstance(t,str) and t.strip() and nw else None;
print("skip_watch") if isinstance(t,str) and t.strip() else print("none")' 2>/dev/null || echo "none")"
        if [ "$TS_TEST_KIND" = "run:test:run" ]; then
            "$PM" run test:run
        elif [ "$TS_TEST_KIND" = "run:test:ci" ]; then
            "$PM" run test:ci
        elif [ "$TS_TEST_KIND" = "test" ]; then
            "$PM" test
        elif [ -x "./node_modules/.bin/vitest" ]; then
            ./node_modules/.bin/vitest run
        else
            echo "  [skip] No non-watch TypeScript test script or vitest binary configured."
        fi
    fi

    if [ -f "pyproject.toml" ]; then
        HAS_MANIFEST=1
        if [ ! -d "tests" ]; then
            echo "  [skip] No root tests/ directory; skipping root pytest."
        elif command -v uv >/dev/null 2>&1 && { [ -f "pyproject.toml" ] || [ -d ".venv" ]; } && { [ -x ".venv/bin/pytest" ] || uv run --no-sync pytest --version >/dev/null 2>&1; }; then
            uv run --no-sync pytest
        elif command -v pytest >/dev/null 2>&1; then
            pytest
        elif command -v python3 >/dev/null 2>&1; then
            python3 -m unittest discover -s tests -v
        else
            echo "  ❌ Error: python3 not found on PATH." >&2
            exit 1
        fi
    fi

    if [ -f "go.mod" ]; then
        HAS_MANIFEST=1
        if ! command -v go >/dev/null 2>&1; then
            echo "  ❌ Error: go.mod exists but 'go' was not found on PATH." >&2
            exit 1
        fi
        go test ./...
    fi

    if [ -f "Cargo.toml" ]; then
        HAS_MANIFEST=1
        if ! command -v cargo >/dev/null 2>&1; then
            echo "  ❌ Error: Cargo.toml exists but 'cargo' was not found on PATH." >&2
            exit 1
        fi
        cargo test
    fi

    if [ "$HAS_MANIFEST" -eq 0 ]; then
        if [ -d "tests" ] && command -v python3 >/dev/null 2>&1; then
            python3 -m unittest discover -s tests -v
        elif [ -x "./scripts/test.sh" ]; then
            ./scripts/test.sh
        else
            echo "  [skip] No root stack manifests, tests/ directory, or executable scripts/test.sh yet."
        fi
    fi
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
