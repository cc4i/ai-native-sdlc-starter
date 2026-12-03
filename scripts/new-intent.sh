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

# Copy template and populate title, slug, and date
sed -e "s/\[Short Feature \/ Improvement Title\]/${TITLE}/g" \
    -e "s/\[feature-slug\]/${SLUG}/g" \
    -e "s/\[YYYY-MM-DD\]/${DATE_TODAY}/g" \
    "$TEMPLATE_FILE" > "$TARGET_FILE"

echo "✅ Created new intent artifact: $TARGET_FILE"
echo "👉 Next Step: Open your AI agent and brainstorm requirements using /grill-me!"
