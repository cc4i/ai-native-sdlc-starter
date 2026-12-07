#!/usr/bin/env bash
# AI-Native SDLC Bootstrapper — thin POSIX/Bash 3.2+ shim (packs engine/*.py + payload as sdlc.pyz)
set -euo pipefail

SDLC_VERSION="1.1.0"

RAW_PROG="${0:-bootstrap.sh}"
BASE_PROG="$(basename "$RAW_PROG" 2>/dev/null || printf 'bootstrap.sh')"
case "$BASE_PROG" in
  ""|bash|-bash|sh|-sh)
    PROG_NAME="bootstrap.sh"
    ;;
  *)
    PROG_NAME="$BASE_PROG"
    ;;
esac

usage() {
  cat <<USAGE_EOF
AI-Native SDLC Template Bootstrapper (v${SDLC_VERSION})

Usage: ${PROG_NAME} <target-directory> [OPTIONS]

Initialize, update, or adopt an AI-Native SDLC workflow with docs-chain gates,
agent surfaces, evaluation integrity, and stack-aware verification.

Arguments:
  <target-directory>    Target repository path to initialize, adopt, or update

Modes:
  (default)             Initialize AI-Native SDLC in a new or greenfield directory
  --adopt               Onboard an existing brownfield or foreign-SDLC repository safely
  --audit               With --adopt, inspect conflicts & baseline without writing files
  --update              Upgrade an existing AI-Native SDLC repo (refuses non-SDLC repos)

Options:
  --name=NAME           Project display name (default: directory basename)
  --stack=STACK         Stack profile: python, typescript, go, rust, polyglot, generic
                        (default: auto-detected in brownfield; generic in empty dirs)
  --layout=LAYOUT       Artifact layout: tidy (.sdlc/) or legacy (scripts/) (default: tidy)
  --components=LIST     Comma-separated subset for --adopt: baseline,surfaces,gates,ci
  --tools=TOOLS         Optional agent tools beyond antigravity+claude:
                        codex, dsh, cursor, copilot, or all
  --install-plugins=P   Install companion plugins: superpowers, modern-web-guidance,
                        chrome-devtools, egm, or all
  --with-live-gate      Enable live browser verification receipt gate (default: off)
  --with-eval-integrity Require eval manifest SHA verification (default on in --adopt)
  --with-ci             Include GitHub Actions workflow (.github/workflows/sdlc-ci.yml)
  --no-ci               Omit GitHub Actions CI workflow
  --activate-hooks      Set git core.hooksPath=.githooks even if docs-chain audit fails
  --no-hooks            Do not configure git core.hooksPath automatically
  --json                Emit machine-readable JSON (only with --adopt --audit)
  --dry-run             Preview changes without modifying target files (--adopt/--update)
  --interactive         Interactively resolve modified files (only with --update)
  --keep-layout         With --update, keep a legacy root layout instead of migrating to .sdlc/
  --force               Overwrite modified files / re-initialize starter check
  --yes, -y             Accept defaults non-interactively
  --no-git              Skip automatic git init and initial commit during init
  -h, --help            Show this help message and exit (0)
USAGE_EOF
}

if [ "$#" -eq 0 ]; then
  usage
  exit 0
fi

for _arg in "$@"; do
  case "$_arg" in
    -h|--help)
      usage
      exit 0
      ;;
  esac
done

if ! command -v python3 >/dev/null 2>&1; then
  echo "❌ Error: python3 (>= 3.9) is required but was not found on PATH." >&2
  exit 1
fi

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
  _py_ver="$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))' 2>/dev/null || printf 'unknown')"
  echo "❌ Error: python3 >= 3.9 is required (found ${_py_ver})." >&2
  exit 1
fi

TMP_DIR="$(mktemp -d 2>/dev/null || mktemp -d -t 'sdlc-bootstrap')"
cleanup() {
  if [ -n "${TMP_DIR:-}" ] && [ -d "${TMP_DIR}" ]; then
    rm -rf "${TMP_DIR}"
  fi
}
trap cleanup EXIT
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM

# @@SDLC_PYZ_B64@@

rc=0
SDLC_BOOTSTRAP_VERSION="$SDLC_VERSION" SDLC_BOOTSTRAP_PROG="$PROG_NAME" python3 "${TMP_DIR}/sdlc.pyz" "$@" || rc=$?
exit "$rc"
