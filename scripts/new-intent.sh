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
