#!/usr/bin/env bash
# ==============================================================================
# check-artifacts.sh - Verify Artifact Chain Integrity & Traceability
# ==============================================================================

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

echo "  - Checking directory structure..."

DOCS_PREFIX=""
if [ -d "docs/intent" ]; then
    DOCS_PREFIX="docs/"
    REQUIRED_DIRS=("docs/intent" "docs/specs" "docs/plans" "docs/reviews" "docs/templates" "evals" ".agents/skills" ".gemini/skills" ".gemini/agents")
else
    REQUIRED_DIRS=("intent" "specs" "plans" "reviews" "evals" "templates" ".agents/skills" ".gemini/skills" ".gemini/agents")
fi

for dir in "${REQUIRED_DIRS[@]}"; do
    if [ ! -d "$dir" ]; then
        echo "  ❌ Missing required directory: $dir"
        exit 1
    fi
done

# Strict YAML front-matter, state-machine, SHA reachability & citation checks
if [ -f "./scripts/check_docs_chain.py" ]; then
    echo "  - Running strict YAML docs-chain verification..."
    python3 ./scripts/check_docs_chain.py
fi

# Check generated artifact index lockfile when present
if [ -f "./scripts/generate_docs_index.py" ] && [ -f "${DOCS_PREFIX}INDEX.md" ]; then
    echo "  - Verifying docs/INDEX.md matches front matter..."
    python3 ./scripts/generate_docs_index.py --check
fi

# Check CodeGraph knowledge index status
if [ -d ".codegraph" ]; then
    echo "  ✓ CodeGraph knowledge index active (.codegraph/ detected)."
fi

echo "  ✓ Artifact chain structure verified."
