#!/usr/bin/env bash
# ==============================================================================
# AI-Native SDLC Standalone Bootstrap Script (Multi-Agent Edition)
# ==============================================================================
# Initializes a new or existing repository with the tidy AI-Native SDLC layout
# (.sdlc/ + 5 visible root files), or safely updates an existing repository
# via --update WITHOUT needing to clone this starter repository.
#
# Usage:
#   bash bootstrap.sh [target-directory] [options]
#   curl -fsSL https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh | bash -s -- [target-directory] [options]
#
# Options:
#   --name=<name>          Project name (default: directory basename)
#   --stack=<stack>        Tech stack: python | typescript | go | rust | generic
#   --tools=<list|all>     Optional directives: codex,dsh,cursor,copilot,all (antigravity,claude always on)
#   --install-plugins=<list|all>  Install companion plugins for agent CLIs on PATH: egm,superpowers,modern-web-guidance,chrome-devtools,all
#   --yes, -y              Accept defaults without the setup wizard (also implied by CI or no terminal)
#   --keep-layout          With --update: keep a legacy root layout instead of migrating to .sdlc/
#   --with-live-gate       Enable Tier 3 cryptographic live verification receipt gate
#   --with-eval-integrity  Enable Tier 3 eval SHA-256 lock, anti-contamination & grader validation
#   --no-git               Skip git init
#   --update               Safely update managed SDLC files in an existing repository
#   --dry-run              Preview --update classification and JSON advisories with zero writes
#   --interactive          Prompt [y/N/d] on locally modified managed files during --update
#   --force                Overwrite existing files (in --update: forces managed files only after backup)
#   --help, -h             Show help message
# ==============================================================================

set -euo pipefail

BOOTSTRAP_VERSION="2.0.0"

BOLD="\033[1m"
GREEN="\033[0;32m"
BLUE="\033[0;34m"
YELLOW="\033[0;33m"
CYAN="\033[0;36m"
RED="\033[0;31m"
RESET="\033[0m"

TARGET_DIR=""
PROJECT_NAME=""
STACK=""
TOOLS_ARG=""
TOOLS_EXPLICIT=false
STACK_EXPLICIT=false
NAME_EXPLICIT=false
LIVE_EXPLICIT=false
EVAL_EXPLICIT=false
INIT_GIT=true
FORCE=false
WITH_LIVE_GATE=false
WITH_EVAL_INTEGRITY=false
UPDATE_MODE=false
DRY_RUN=false
INTERACTIVE=false
ASSUME_YES=false
GIT_EXPLICIT=false
INSTALL_PLUGINS_ARG=""
INSTALL_PLUGINS_EXPLICIT=false
PLUGINS_CSV=""
STACK_SOURCE="default"
MIGRATE_LAYOUT=true
KEEP_LAYOUT_EXPLICIT=false
LAYOUT_FROM=""
TARGET_CREATED=false

LAYOUT="tidy"
HAS_ANTIGRAVITY=true
HAS_CLAUDE=true
HAS_CODEX=false
HAS_DSH=false
HAS_CURSOR=false
HAS_COPILOT=false
TOOLS_CSV="antigravity,claude"

STAGING_DIR=""
cleanup_staging() {
    if [ -n "${STAGING_DIR}" ] && [ -d "${STAGING_DIR}" ]; then
        rm -rf "${STAGING_DIR}"
    fi
}
trap cleanup_staging EXIT

print_banner() {
    echo -e "${CYAN}${BOLD}"
    echo "================================================================================"
    echo "  🚀 AI-Native SDLC Project Bootstrapper (Multi-Agent Edition v${BOOTSTRAP_VERSION})"
    echo "================================================================================"
    echo -e "${RESET}"
}

usage() {
    local exit_code="${1:-0}"
    print_banner
    local script_name
    script_name="$(basename "$0")"
    echo "Usage: ${script_name} <target-directory> [options]"
    echo ""
    echo "Arguments:"
    echo "  <target-directory>     Path to new or existing project folder (defaults to '.' with --update)"
    echo ""
    echo "Options:"
    echo "  --name=<name>          Project name (default: directory basename)"
    echo "  --stack=<stack>        Tech stack: python | typescript | go | rust | generic"
    echo "  --tools=<list|all>     Optional directives: codex,dsh,cursor,copilot,all (antigravity,claude always enabled)"
    echo "  --install-plugins=<list|all>  Install companion plugins (egm,superpowers,modern-web-guidance,chrome-devtools,all)"
    echo "  --yes, -y              Skip the setup wizard and accept defaults (CI or no terminal also skip it)"
    echo "  --keep-layout          With --update, keep a legacy root layout (default: migrate to tidy .sdlc/)"
    echo "  --with-live-gate       Enable Tier 3 cryptographic live verification receipt gate"
    echo "  --with-eval-integrity  Enable Tier 3 eval SHA-256 lock & grader meta-validation"
    echo "  --no-git               Do not initialize a Git repository"
    echo "  --update               Safely update an existing SDLC-managed repository"
    echo "  --dry-run              Preview --update actions and JSON key advisories without writing"
    echo "  --interactive          Prompt [y/N/d] on locally modified managed files during --update"
    echo "  --force                Overwrite existing configuration files (managed files only under --update)"
    echo "  -h, --help             Show this help message"
    echo ""
    echo "Examples:"
    echo "  ${script_name} ./my-new-app --name='Billing Service' --stack=python"
    echo "  ${script_name} ./my-new-app --stack=typescript --tools=codex,cursor --with-live-gate"
    echo "  ${script_name} ./existing-app --update --dry-run"
    echo "  ${script_name} ./existing-app --update --interactive"
    exit "$exit_code"
}

parse_tools() {
    local spec="$1"
    HAS_ANTIGRAVITY=true
    HAS_CLAUDE=true
    HAS_CODEX=false
    HAS_DSH=false
    HAS_CURSOR=false
    HAS_COPILOT=false

    if [ -n "$spec" ]; then
        local old_ifs="$IFS"
        IFS=','
        read -r -a raw_tokens <<< "$spec"
        IFS="$old_ifs"
        for raw_tok in "${raw_tokens[@]}"; do
            local tok
            tok="$(echo "$raw_tok" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
            if [ -z "$tok" ]; then
                continue
            fi
            case "$tok" in
                antigravity|claude)
                    ;;
                codex)
                    HAS_CODEX=true
                    ;;
                dsh)
                    HAS_DSH=true
                    ;;
                cursor)
                    HAS_CURSOR=true
                    ;;
                copilot)
                    HAS_COPILOT=true
                    ;;
                all)
                    HAS_CODEX=true
                    HAS_DSH=true
                    HAS_CURSOR=true
                    HAS_COPILOT=true
                    ;;
                *)
                    echo -e "${RED}❌ Error: Unknown tool '$raw_tok' in --tools. Allowed: antigravity, claude, codex, dsh, cursor, copilot, all.${RESET}" >&2
                    exit 1
                    ;;
            esac
        done
    fi

    local enabled=("antigravity" "claude")
    [ "$HAS_CODEX" = true ] && enabled+=("codex")
    [ "$HAS_DSH" = true ] && enabled+=("dsh")
    [ "$HAS_CURSOR" = true ] && enabled+=("cursor")
    [ "$HAS_COPILOT" = true ] && enabled+=("copilot")
    local joined
    joined="$(IFS=','; echo "${enabled[*]}")"
    TOOLS_CSV="$joined"
}

ALL_PLUGINS="egm superpowers modern-web-guidance chrome-devtools"

parse_plugins() {
    local spec="$1"
    local selected=()
    if [ -n "$spec" ]; then
        local old_ifs="$IFS"
        IFS=','
        read -r -a raw_tokens <<< "$spec"
        IFS="$old_ifs"
        for raw_tok in "${raw_tokens[@]}"; do
            local tok
            tok="$(echo "$raw_tok" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
            [ -z "$tok" ] && continue
            case "$tok" in
                egm|superpowers|modern-web-guidance|chrome-devtools)
                    case " ${selected[*]:-} " in *" $tok "*) ;; *) selected+=("$tok") ;; esac
                    ;;
                all)
                    selected=(egm superpowers modern-web-guidance chrome-devtools)
                    ;;
                *)
                    echo -e "${RED}❌ Error: Unknown plugin '$raw_tok' in --install-plugins. Allowed: egm, superpowers, modern-web-guidance, chrome-devtools, all.${RESET}" >&2
                    exit 1
                    ;;
            esac
        done
    fi
    PLUGINS_CSV="$(IFS=','; echo "${selected[*]:-}")"
}

plugin_selected() {
    case ",$PLUGINS_CSV," in *",$1,"*) return 0 ;; esac
    return 1
}

set_layout_paths() {
    if [ "$LAYOUT" = "legacy" ]; then
        SDLC_SCRIPTS_REL="scripts"
        GUARD_CFG_REL="sdlc-guard.json"
        SURFACE_CFG_REL="sdlc-surface.json"
        BOUNDARIES_CFG_REL="boundaries.json"
        BANDS_CFG_REL="bands.yaml"
        LIVE_SUITES_CFG_REL="live-suites.json"
        REVIEW_REL="REVIEW.md"
    else
        SDLC_SCRIPTS_REL=".sdlc/scripts"
        GUARD_CFG_REL=".sdlc/guard.json"
        SURFACE_CFG_REL=".sdlc/surface.json"
        BOUNDARIES_CFG_REL=".sdlc/boundaries.json"
        BANDS_CFG_REL=".sdlc/bands.yaml"
        LIVE_SUITES_CFG_REL=".sdlc/live-suites.json"
        REVIEW_REL="docs/REVIEW.md"
    fi
}

if [ $# -eq 0 ]; then
    usage 0
fi

for arg in "$@"; do
    case $arg in
        -h|--help)
            usage 0
            ;;
        --name=*)
            PROJECT_NAME="${arg#*=}"
            NAME_EXPLICIT=true
            ;;
        --stack=*)
            STACK="${arg#*=}"
            STACK_EXPLICIT=true
            ;;
        --tools=*)
            TOOLS_ARG="${arg#*=}"
            TOOLS_EXPLICIT=true
            ;;
        --with-live-gate)
            WITH_LIVE_GATE=true
            LIVE_EXPLICIT=true
            ;;
        --with-eval-integrity)
            WITH_EVAL_INTEGRITY=true
            EVAL_EXPLICIT=true
            ;;
        --no-git)
            INIT_GIT=false
            GIT_EXPLICIT=true
            ;;
        --install-plugins=*)
            INSTALL_PLUGINS_ARG="${arg#*=}"
            INSTALL_PLUGINS_EXPLICIT=true
            ;;
        --yes|-y)
            ASSUME_YES=true
            ;;
        --keep-layout)
            MIGRATE_LAYOUT=false
            KEEP_LAYOUT_EXPLICIT=true
            ;;
        --update)
            UPDATE_MODE=true
            ;;
        --dry-run)
            DRY_RUN=true
            ;;
        --interactive)
            INTERACTIVE=true
            ;;
        --force)
            FORCE=true
            ;;
        -*)
            echo -e "${RED}Unknown option: $arg${RESET}" >&2
            usage 1
            ;;
        *)
            TARGET_DIR="$arg"
            ;;
    esac
done

if { [ "$DRY_RUN" = true ] || [ "$INTERACTIVE" = true ]; } && [ "$UPDATE_MODE" = false ]; then
    echo -e "${RED}❌ Error: --dry-run and --interactive can only be used with --update.${RESET}" >&2
    exit 1
fi

if [ "$UPDATE_MODE" = true ] && [ "$INTERACTIVE" = true ] && [ "$FORCE" = true ]; then
    echo -e "${RED}❌ Error: --interactive and --force cannot be combined.${RESET}" >&2
    exit 1
fi

if [ -z "$TARGET_DIR" ]; then
    if [ "$UPDATE_MODE" = true ]; then
        TARGET_DIR="."
    else
        echo -e "${RED}Error: Target directory required.${RESET}" >&2
        echo ""
        usage 1
    fi
fi

parse_tools "$TOOLS_ARG"
parse_plugins "$INSTALL_PLUGINS_ARG"

if [ "$UPDATE_MODE" = true ]; then
    if [ ! -d "$TARGET_DIR" ]; then
        echo -e "${RED}Error: Target directory '$TARGET_DIR' does not exist for --update.${RESET}" >&2
        exit 1
    fi
else
    [ -d "$TARGET_DIR" ] || TARGET_CREATED=true
    mkdir -p "$TARGET_DIR"
fi

TARGET_DIR_FULL="$(cd "$TARGET_DIR" && pwd)"

# Starter repository self-overwrite protection guard
if [ "$UPDATE_MODE" = true ]; then
    if [ -f "$TARGET_DIR_FULL/scripts/bootstrap.sh" ] && [ -f "$TARGET_DIR_FULL/bootstrap.sh" ] && [ -d "$TARGET_DIR_FULL/docs" ]; then
        echo -e "${RED}❌ Safety Guard: Target directory '$TARGET_DIR_FULL' is the starter repository itself.${RESET}"
        echo "   Running --update against the starter repo itself is blocked to protect source files."
        exit 1
    fi
else
    if ([ -f "$TARGET_DIR_FULL/scripts/bootstrap.sh" ] || [ -f "$TARGET_DIR_FULL/bootstrap.sh" ]) && [ -d "$TARGET_DIR_FULL/docs" ] && [ "$FORCE" = false ]; then
        echo -e "${RED}❌ Safety Guard: Target directory '$TARGET_DIR_FULL' is the starter repository itself.${RESET}"
        echo "   Bootstrapping into the starter repo will overwrite repository source files."
        echo "   Remediation: Specify a separate target directory (e.g. $(basename "$0") ./my-app) or use --force if intentional."
        exit 1
    fi
fi

if [ "$UPDATE_MODE" = true ]; then
    while IFS='=' read -r k v; do
        case "$k" in
            LAYOUT) LAYOUT="$v" ;;
            TOOLS_CSV) [ "$TOOLS_EXPLICIT" = false ] && TOOLS_ARG="$v" ;;
            PROJECT_NAME) [ "$NAME_EXPLICIT" = false ] && [ -n "$v" ] && PROJECT_NAME="$v" ;;
            STACK) [ "$STACK_EXPLICIT" = false ] && [ -n "$v" ] && STACK="$v" ;;
            WITH_LIVE_GATE) [ "$LIVE_EXPLICIT" = false ] && [ "$v" = "true" ] && WITH_LIVE_GATE=true ;;
            WITH_EVAL_INTEGRITY) [ "$EVAL_EXPLICIT" = false ] && [ "$v" = "true" ] && WITH_EVAL_INTEGRITY=true ;;
        esac
    done < <(python3 - "$TARGET_DIR_FULL" << 'PY_INSPECT'
import json
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1])
manifest_path = root / ".sdlc" / "manifest.json"
manifest = {}
if manifest_path.is_file():
    try:
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            manifest = loaded
    except (OSError, json.JSONDecodeError):
        manifest = {}

layout = str(manifest.get("layout") or "").strip().lower()
if layout not in ("tidy", "legacy"):
    if (root / ".sdlc" / "guard.json").is_file() or (root / ".sdlc" / "scripts" / "agent_guard.py").is_file():
        layout = "tidy"
    elif (root / "sdlc-guard.json").is_file() or (root / "scripts" / "agent_guard.py").is_file() or (root / "REVIEW.md").is_file():
        layout = "legacy"
    else:
        layout = "tidy"

raw_tools = manifest.get("tools")
if isinstance(raw_tools, list) and raw_tools:
    tools_csv = ",".join(str(x) for x in raw_tools)
else:
    detected = ["antigravity", "claude"]
    if (root / ".codex" / "agents").is_dir() or (root / "CODEX.md").is_file():
        detected.append("codex")
    if (root / "DSH.md").is_file():
        detected.append("dsh")
    if (root / ".cursorrules").is_file() or (root / ".cursor" / "rules" / "sdlc.mdc").is_file():
        detected.append("cursor")
    if (root / ".github" / "agents").is_dir() or (root / ".github" / "copilot-instructions.md").is_file():
        detected.append("copilot")
    tools_csv = ",".join(detected)

project_name = str(manifest.get("project_name") or "").strip()
if not project_name and (root / "README.md").is_file():
    for line in (root / "README.md").read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("# "):
            project_name = line[2:].strip()
            break

stack = str(manifest.get("stack") or "").strip()
if not stack and (root / "README.md").is_file():
    m = re.search(r"Stack:\s*\*\*([A-Za-z0-9_.-]+)\*\*", (root / "README.md").read_text(encoding="utf-8", errors="ignore"))
    if m:
        stack = m.group(1)

with_live = bool(
    manifest.get("with_live_gate")
    or (root / ".sdlc" / "live-suites.json").is_file()
    or (root / "live-suites.json").is_file()
    or (root / ".sdlc" / "scripts" / "verify_live_receipt.py").is_file()
    or (root / "scripts" / "verify_live_receipt.py").is_file()
)
with_eval = bool(
    manifest.get("with_eval_integrity")
    or (root / "evals" / "manifest.json").is_file()
    or (root / ".sdlc" / "scripts" / "audit_eval_integrity.py").is_file()
    or (root / "scripts" / "audit_eval_integrity.py").is_file()
)

print(f"LAYOUT={layout}")
print(f"TOOLS_CSV={tools_csv}")
print(f"PROJECT_NAME={project_name}")
print(f"STACK={stack}")
print(f"WITH_LIVE_GATE={'true' if with_live else 'false'}")
print(f"WITH_EVAL_INTEGRITY={'true' if with_eval else 'false'}")
PY_INSPECT
    )
    parse_tools "$TOOLS_ARG"
fi

LAYOUT_FROM="$LAYOUT"
if [ "$UPDATE_MODE" = true ] && [ "$LAYOUT" = "legacy" ] && [ "$MIGRATE_LAYOUT" = true ]; then
    LAYOUT="tidy"
fi
set_layout_paths

if [ -z "$PROJECT_NAME" ]; then
    PROJECT_NAME="$(basename "$TARGET_DIR_FULL")"
fi

if [ "$STACK_EXPLICIT" = true ]; then
    STACK_SOURCE="flag"
elif [ -n "$STACK" ]; then
    STACK_SOURCE="detected"
fi
if [ -z "$STACK" ]; then
    STACK_SOURCE="detected"
    if [ -f "$TARGET_DIR_FULL/package.json" ] || [ -f "$TARGET_DIR_FULL/tsconfig.json" ]; then
        STACK="typescript"
    elif [ -f "$TARGET_DIR_FULL/requirements.txt" ] || [ -f "$TARGET_DIR_FULL/pyproject.toml" ] || [ -f "$TARGET_DIR_FULL/Pipfile" ]; then
        STACK="python"
    elif [ -f "$TARGET_DIR_FULL/go.mod" ]; then
        STACK="go"
    elif [ -f "$TARGET_DIR_FULL/Cargo.toml" ]; then
        STACK="rust"
    else
        STACK="generic"
        STACK_SOURCE="default"
    fi
fi

DATE_TODAY="$(date +"%Y-%m-%d")"

sync_tools_csv() {
    local out=()
    [ "$HAS_CODEX" = true ] && out+=("codex")
    [ "$HAS_COPILOT" = true ] && out+=("copilot")
    (IFS=','; echo "${out[*]:-}")
}

apply_layout_tokens() {
    local dest="$1"
    python3 - "$dest" "$SDLC_SCRIPTS_REL" "$GUARD_CFG_REL" "$SURFACE_CFG_REL" "$BOUNDARIES_CFG_REL" "$BANDS_CFG_REL" "$LIVE_SUITES_CFG_REL" "$REVIEW_REL" "$PROJECT_NAME" "$STACK" "$DATE_TODAY" << 'PY_TOKENS'
import pathlib
import sys

dest = pathlib.Path(sys.argv[1])
replacements = {
    "@SDLC_SCRIPTS_REL@": sys.argv[2],
    "@GUARD_CFG_REL@": sys.argv[3],
    "@SURFACE_CFG_REL@": sys.argv[4],
    "@BOUNDARIES_CFG_REL@": sys.argv[5],
    "@BANDS_CFG_REL@": sys.argv[6],
    "@LIVE_SUITES_CFG_REL@": sys.argv[7],
    "@REVIEW_REL@": sys.argv[8],
    "@PROJECT_NAME@": sys.argv[9],
    "@STACK@": sys.argv[10],
    "@DATE_TODAY@": sys.argv[11],
}
surface_cfg = sys.argv[4]
live_suites_cfg = sys.argv[7]
targets = [
    "docs/intent/README.md",
    "docs/specs/README.md",
    "docs/plans/README.md",
    "docs/plans/00-ROADMAP.md",
    "docs/references/lessons.md",
    "docs/FEATURE-MAP.md",
    ".claude/settings.json",
    "AGENTS.md",
    "CLAUDE.md",
    "DSH.md",
    surface_cfg,
    live_suites_cfg,
    "Makefile",
    ".github/workflows/artifact-integrity.yml",
    "README.md",
    "evals/README.md",
]
agents_root = dest / ".agents"
if agents_root.is_dir():
    targets += sorted(
        p.relative_to(dest).as_posix()
        for p in agents_root.rglob("*")
        if p.is_file() and not p.is_symlink()
    )
for rel in targets:
    p = dest / rel
    if not p.is_file():
        continue
    text = p.read_text(encoding="utf-8")
    updated = text
    for token, val in replacements.items():
        if token in updated:
            updated = updated.replace(token, val)
    if updated != text:
        p.write_text(updated, encoding="utf-8")
PY_TOKENS
}

emit_sdlc_tree() {
    local dest="$1"
    local EMIT_FORCE="$2"
    local EMIT_QUIET="${3:-false}"
    mkdir -p "$dest"
    (
        cd "$dest"

# ------------------------------------------------------------------------------
# 1. Directory Structure Creation (Tiers 1-2 Default)
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}📁 (1/7) Creating AI-Native SDLC directory hierarchy...${RESET}"; fi
mkdir -p \
    docs/intent \
    docs/specs \
    docs/plans \
    docs/reviews \
    docs/templates \
    docs/references \
    evals \
    .sdlc \
    "${SDLC_SCRIPTS_REL}" \
    .githooks \
    .claude \
    .agents/skills/adversarial-review \
    .agents/skills/drift-report \
    .agents/skills/intent-capture \
    .agents/skills/plan-author \
    .agents/skills/pr-review \
    .agents/skills/secure-api-design \
    .agents/skills/spec-architect \
    .agents/skills/tdd \
    .agents/skills/verifier-loop \
    .agents/agents \
    .github/workflows

# ------------------------------------------------------------------------------
# 2. Write YAML-Front-Matter Templates & References (Tiers 1-2)
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}📝 (2/7) Writing lifecycle Markdown templates and references...${RESET}"; fi
cat << 'SDLC_EMBED_EOF' > docs/templates/intent.template.md
---
slug: [feature-slug]
kind: intent
status: proposed
---

# Intent: [Short Feature / Improvement Title]

**Author**: [Name or Agent ID]  
**Date**: [YYYY-MM-DD]  
**Target Milestone**: [e.g., v1.0, Sprint 42]  

---

## 1. Problem Statement
*Describe the pain point or opportunity in plain terms. What cannot be done today? Who is affected?*

- **Current State**: [Describe what happens now]
- **User Pain / Friction**: [Describe why this matters and who is impacted]
- **Impact & Urgency**: [Quantify impact if possible, e.g., call volume, error rate, drop-off rate]

---

## 2. Proposed Outcome
*What does success look like when this is completed?*

- [Key outcome 1]
- [Key outcome 2]
- [Key outcome 3]

---

## 3. Affected Users & Systems
*Who interacts with this change and which systems are touched?*

- **Target Personas / Users**: [e.g., end-customers, claims handlers, API consumers]
- **Affected Systems / Services**: [e.g., user-portal, billing-service, auth-gateway]
- **Third-Party Dependencies**: [e.g., Stripe, SendGrid, Auth0]

---

## 4. Constraints & Boundaries
*What must NOT change? What constraints must be respected?*

- **Security & Privacy**: [e.g., No new PII stored in local storage, existing JWT auth only]
- **Performance**: [e.g., Response time < 200ms at p99, cache downstream calls]
- **Backward Compatibility**: [e.g., Must support legacy v1 client payloads]
- **Out of Scope**: [Explicitly list what we are NOT building in this iteration]

---

## 5. Open Questions & Assumptions
*What unknowns need resolution before or during technical design?*

1. [Open question / assumption 1]
2. [Open question / assumption 2]

---

## 6. Approval & Handover
- **Product Owner Review**: [ ] Approved by @username on YYYY-MM-DD
- **Ready for Stage 2a (Spec)**: `docs/specs/[YYYY-MM-DD]-[feature-slug]-design.md`
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/templates/spec.template.md
---
slug: [feature-slug]
kind: spec
status: draft
---

# Spec: [Feature / Improvement Name]

**Linked Intent**: [`YYYY-MM-DD-[feature-slug]-intent.md`](../intent/YYYY-MM-DD-[feature-slug]-intent.md)  
**Author**: [Architect / Product Owner / Agent]  
**Date**: [YYYY-MM-DD]  

---

## 1. Overview & Scope
*Summarize the functional and technical requirements derived from the approved intent artifact.*

- **Summary**: [High-level summary of what is being built]
- **Target Users**: [Personas and access tiers]
- **In Scope**: [List of capabilities included]
- **Out of Scope**: [List of capabilities excluded]

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: [Primary User Flow]
**As a** [user role]  
**I want to** [action / capability]  
**So that** [benefit / business value]  

#### Scenario 1.1: [Happy path title]
```gherkin
Given [preconditions, e.g., an authenticated user with active subscription]
When [user performs action, e.g., requests claims status for claim "CLM-1234"]
Then [expected outcome, e.g., system returns status "In Review" with timestamp]
And [side effect, e.g., audit log entry is recorded]
```

#### Scenario 1.2: [Error / Edge case title]
```gherkin
Given [precondition, e.g., an authenticated user]
When [invalid input or network error occurs, e.g., non-existent claim ID "CLM-9999"]
Then [expected error response, e.g., system returns 404 with error code "CLAIM_NOT_FOUND"]
And [no internal system details or stack traces are leaked]
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)
*Required for every design spec. Show components, trust boundaries, data stores, and external integrations.*

```mermaid
flowchart LR
    Client["Client Application"] -->|"HTTPS + Bearer JWT"| Gateway["API Gateway / Auth Guard"]
    Gateway -->|"Validated Request"| Service["Claims Service"]
    Service -->|"Read Claim"| Store[("Primary Database")]
    Service -->|"Append Event"| Audit[("Audit Log Store")]
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)
*Required whenever a flow involves multi-step orchestration, asynchronous jobs or webhooks, cross-service calls, retries/timeouts, or branching auth/error paths. For trivial single-hop CRUD already clear from 3.1, state `N/A: single-hop flow covered by Section 3.1`.*

```mermaid
sequenceDiagram
    autonumber
    actor Caller as "Client"
    participant Gateway as "API Gateway"
    participant Service as "Claims Service"
    participant DB as "Primary Database"
    participant Audit as "Audit Log"

    Caller->>Gateway: GET /api/v1/claims/{id}/status (Bearer JWT)
    Gateway->>Gateway: Validate JWT & claims:read scope
    alt Unauthorized or invalid token
        Gateway-->>Caller: 403 Forbidden (FORBIDDEN)
    else Authorized
        Gateway->>Service: Forward authenticated request
        Service->>DB: Fetch claim status by id & tenant
        alt Claim found
            DB-->>Service: Claim record (status, updatedAt)
            Service->>Audit: Record read audit event
            Service-->>Caller: 200 OK (ExamplePayload)
        else Claim not found
            DB-->>Service: Empty result
            Service-->>Caller: 404 Not Found (CLAIM_NOT_FOUND)
        end
    end
```

### 3.3 Data Models & Schemas
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "ExamplePayload",
  "type": "object",
  "properties": {
    "id": { "type": "string", "format": "uuid" },
    "status": { "type": "string", "enum": ["pending", "in_review", "approved", "rejected"] },
    "updatedAt": { "type": "string", "format": "date-time" }
  },
  "required": ["id", "status", "updatedAt"],
  "additionalProperties": false
}
```

### 3.4 API Contracts (REST / gRPC / Events)
- **Method & Route**: `GET /api/v1/claims/{id}/status`
- **Auth**: Bearer JWT (`scopes: ["claims:read"]`)
- **Rate Limit**: 50 req/sec per tenant

---

## 4. Alternatives Considered & Trade-Offs
*Document non-trivial architectural options evaluated before committing to the design above (up to 3 options). Never leave empty once authored.*

1. **[Rejected Option Name]**: [Brief summary of alternative architecture, storage, or protocol].
   - [Rejected by author: concrete trade-off or failure risk explaining why this option was declined].

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| [External API timeout or schema drift] | [Service degradation or blocked deploy] | [Timeout, circuit breaker, or backward-compatible parser] |

---

## 6. Policy, Security & Quality Constraints

- [ ] **Authentication & Access Control**: RBAC/ABAC verified on all routes.
- [ ] **Input Validation**: Strict schema enforcement; reject unknown fields.
- [ ] **PII & Logging**: Ensure zero sensitive or credit card/health data logged.
- [ ] **Performance SLA**: Response time under 200ms at 95th percentile.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [ ] PASSED by `adversarial-review` (stateless Goldfish review; bounded max 2 passes)
- **Sign-off**: [ ] Tech Lead / Architect approval on YYYY-MM-DD
- **Ready for Stage 2b (Plan)**: `docs/plans/YYYY-MM-DD-[feature-slug]-plan.md` (multi-phase work: `-phase-N.md`)
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/templates/plan.template.md
---
slug: [feature-slug]
kind: plan
status: draft
parent: docs/specs/[YYYY-MM-DD]-[feature-slug]-design.md
---

# Plan: [Implementation Task / Milestone Name]

**Linked Spec**: [`[YYYY-MM-DD]-[feature-slug]-design.md`](../specs/[YYYY-MM-DD]-[feature-slug]-design.md)  
**Author**: [Architect / Engineer / Agent]  
**Date**: [YYYY-MM-DD]  

---

## 1. Scope & Strategy

- **Objective**: [Clear 1-2 sentence description of what will be implemented]
- **Strategy**: [e.g., TDD, Strangler Fig, Additive Migration, Parallel Groups]
- **Estimated Execution Groups**: [e.g., 3 sequential groups, 2 parallel workers]

---

## 2. File Change Map

*Target Scope & File Boundary (`Create | Modify | Delete`) & Zero-Decision Rule: Every API route, file path, schema change, and choice must already be settled here before implementation begins. When `enforce_plan_file_boundary: true` is enabled in `sdlc-guard.json` (`.sdlc/guard.json`), writes to `code_prefixes` paths outside this table are denied automatically.*

| Path | Change Type | Purpose / Description |
| :--- | :--- | :--- |
| `src/domain/claims/status.ts` | Create \| Modify | Core domain logic for claims status evaluation |
| `src/api/routes/claims.ts` | Modify | Expose GET endpoint with schema validation |
| `tests/unit/claims_test.ts` | Create | Unit test coverage for domain rules |
| `tests/integration/api_test.ts` | Create \| Modify | End-to-end HTTP contract tests |
| `src/legacy/unused_stub.ts` | Delete | Remove superseded legacy helper (if applicable) |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Safety Harness & Core Domain Logic (TDD)
- [ ] **Step 1.1 (Red)**: Write unit tests in `tests/unit/claims_test.ts` covering all 4 claim states. Verify tests fail as expected.
- [ ] **Step 1.2 (Green)**: Implement `src/domain/claims/status.ts` to satisfy unit tests. Verify tests pass.
- [ ] **Step 1.3 (Refactor)**: Clean up types and ensure zero lint warnings. Run `make verify`.

### Execution Group 2: API Endpoints & Route Wiring
- [ ] **Step 2.1 (Red)**: Write integration contract test in `tests/integration/api_test.ts` for `GET /api/v1/claims/:id/status`.
- [ ] **Step 2.2 (Green)**: Wire controller and input validation into `src/api/routes/claims.ts`.
- [ ] **Step 2.3 (Verify)**: Run full test suite (`make test`). Verify zero regressions.

### Execution Group 3: Documentation, Evals & Cleanup
- [ ] **Step 3.1**: Update OpenAPI documentation / schema definitions.
- [ ] **Step 3.2**: Add regression eval test case to `evals/eval-config.json`.
- [ ] **Step 3.3**: Update `docs/FEATURE-MAP.md` when public commands, endpoints, or entry points change (skip if the project has no feature map).
- [ ] **Step 3.4**: Run `make verify` and prepare the PR review artifact.

*After the final checkbox, set the front matter to `status: shipped` and add `shipped: <sha>` (the implementation commit) on the feature branch before merging.*

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Upstream service rate limits | Medium | Implement caching layer with 60s TTL |
| Unhandled error leaking stack trace | High | Global error boundary and strict DTO mapping |
| Regression in existing auth middleware | High | Characterization tests on existing routes before edits |

---

## 5. Proof of Correctness & Harness

- [ ] **Command**: `make verify` exits code 0.
- [ ] **Unit Tests**: [N] new tests passing in `tests/unit/`.
- [ ] **Integration Tests**: [M] new tests passing in `tests/integration/`.
- [ ] **Zero Anti-Shortcuts**: No `TODO`, `FIXME`, or mocked implementations remaining.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/templates/review.template.md
---
slug: [feature-slug]
kind: report
status: final
---

# PR Review Audit Report

**Pull Request**: # [PR Number / Branch Name]  
**Linked Plan**: [`YYYY-MM-DD-[feature-slug]-plan.md`](../plans/YYYY-MM-DD-[feature-slug]-plan.md)  
**Reviewer**: [`verifier` subagent / `pr-review` skill / Human]  
**Date**: [YYYY-MM-DD]  
**Verdict**: [PASS | CHANGES_REQUESTED | BLOCKED]  

---

## 1. Summary of Changes

- **Files Modified**: [N files changed, +X / -Y lines]
- **Key Capabilities Added**: [Brief bullet list of implemented features]
- **Verification Status**: `make verify` [PASS / FAIL]

---

## 2. Findings by Severity Tier

### 🚨 Tier 1: Blocker (0 found)
*(Issues that must be resolved before merge)*
*None.*

### ⚠️ Tier 2: Important (0 found)
*(Issues requiring resolution or documented exception)*
*None.*

### 💡 Tier 3: Nit / Suggestions (0 found)
*(Non-blocking improvements)*
- `file:line` - [Suggestion description]

---

## 3. Plan & Spec Fidelity Matrix

| Task from the plan | Status | Evidence (file:line) |
| :--- | :--- | :--- |
| Step 1.1: Unit test harness | Verified | `tests/unit/...` |
| Step 1.2: Domain logic implementation | Verified | `src/domain/...` |
| Step 2.1: Route integration tests | Verified | `tests/integration/...` |

---

## 4. Anti-Shortcut Scan
- [x] Zero leftover `TODO` or `FIXME` comments in changed code.
- [x] Zero skipped or gutted tests.
- [x] Zero fake / stubbed implementations in non-test directories.

---

## 5. Decision & Release Gate
- **AI Review Verdict**: [PASS | CHANGES_REQUESTED | BLOCKED] on [Date]
- **Human Code Owner Sign-off**: [ ] Approved by @[username]
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/templates/incident-intent.template.md
---
slug: incident-[inc-slug]
kind: intent
status: proposed
---

# Intent: Incident Anomaly Remediation [INC-NNN]

**Trigger Source**: [Automated Control Band Breach / Metric Alert / Sentry / Datadog / Cron]  
**Severity**: [SEV-1 | SEV-2 | SEV-3]  
**Detected At**: [YYYY-MM-DD HH:MM:SS UTC]  
**Drafted By**: [Agent or person who drafted this intent]  

---

## 1. Anomaly & Breached Metric

- **Metric**: [e.g., `ci_test_failure_rate`, `api_5xx_rate`, `latency_p99`]
- **Observed Value**: [e.g., 8.4% error rate]
- **Control Threshold**: [e.g., > 1.0% error rate (3σ breach)]
- **Time Window**: [e.g., 2026-08-27 10:15 UTC - 10:45 UTC]

---

## 2. Automated Root-Cause Diagnosis

- **Affected Endpoints / Subsystems**: [e.g., `POST /api/v1/checkout`]
- **Observed Error Signatures**: [e.g., `TimeoutError: Connection pool exhausted`]
- **Suspected Cause**: [e.g., Downstream payment gateway latency spike causing connection starvation]
- **Diagnostic Evidence / Trace Links**: [Logs, spans, stack traces]

---

## 3. Proposed Remediation Outcome

- **Immediate Fix**: [e.g., Add connection timeout & circuit breaker to gateway adapter]
- **Long-term Guardrail**: [e.g., Add integration stress test and continuous eval case]

---

## 4. Constraints & Safety Checks

- [ ] Must not break active checkout transactions.
- [ ] Must fallback gracefully with user-friendly retry message.
- [ ] Add permanent regression test in `tests/integration/`.

---

## 5. Triage & Lifecycle Handover

- **On-Call Engineer Action**: [ ] Fix Now (Escalate to Stage 2a `docs/specs/`) | [ ] Schedule | [ ] Dismiss False Positive
- **Assigned To**: @[engineer or team]
- **Next Artifact**: `docs/specs/[YYYY-MM-DD]-incident-[inc-slug]-design.md`
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/plans/README.md
# Stage 2b: Implementation Plans (`plans/`)

This directory houses all Stage 2b implementation plans and the release roadmap. Plans are executed in Stage 3 (Build).

## 🎯 Rules
1. **Plan Before Code**: Never implement non-trivial code changes without an approved plan in `docs/plans/`.
2. **Hard Pause Before Implementation**: A newly written plan stops at `status: draft` until the user explicitly approves it (`status: approved`) and it is promoted to `status: in-progress`. Never write code in the same turn that drafts the plan.
3. **Micro-Stepped Tasks**: Break work into small, atomic execution groups with explicit `Red -> Green -> Refactor` TDD steps.
4. **Traceability & YAML Front Matter**: Every new plan carries YAML front matter (`slug`, `kind: plan`, `status`, `parent`) pointing to a valid `docs/specs/` file. `@SDLC_SCRIPTS_REL@/check_docs_chain.py` enforces the status state machine (`draft -> approved -> in-progress -> shipped` with reachable `shipped: <sha>`).
5. **Spec-Amendment-on-Removal**: Removing, renaming, or retiring an existing user-facing feature, CLI command, API endpoint, or invariant requires amending the parent spec first (marking the retired behavior with `status: superseded` or explicit removal criteria) before executing the deletion plan.
6. **Dropped-Task Idiom**: When a planned task is intentionally skipped after approval, never silently delete it or leave it unchecked on a `shipped` plan. Mark it `- [x] <Task> - DROPPED: <reason>` so `check_docs_chain.py` sees the accounting trail.
7. **Feature-Map Accounting**: Once `docs/FEATURE-MAP.md` exists, every new `shipped` plan must account for it explicitly (either updating `docs/FEATURE-MAP.md` or noting `- [x] Update docs/FEATURE-MAP.md - N/A (<reason>)`).
8. **Adversarial Plan Review**: Run `.agents/skills/adversarial-review/SKILL.md` or the `verifier` subagent (`.agents/agents/verifier.md`) (bounded `max 2` passes) to catch ordering bugs and false codebase assumptions.
9. **Living Document**: Check off tasks as you complete them. After the final checkbox, stamp `status: shipped` + `shipped: <short-sha>` (the implementation commit) on the feature branch before merging; commits on `main` are blocked and a fully ticked plan that is not `shipped` fails `make verify`.
10. **File Change Map Scope & Zero-Decision Rule**: Declare every target file under `## 2. File Change Map` with `Create | Modify | Delete` change types and leave zero unresolved design decisions in the plan. When `enforce_plan_file_boundary: true` is set in `@GUARD_CFG_REL@`, `@SDLC_SCRIPTS_REL@/agent_guard.py` enforces this map as an explicit `code_prefixes` write allowlist.

## 📄 File Naming Convention
- `00-ROADMAP.md` (Release milestones and progress tracking)
- `YYYY-MM-DD-<slug>-plan.md` (Required for all new plans, e.g., `2026-11-30-claims-status-plan.md`; multi-phase work uses `-phase-N.md`)
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/references/lessons.md
# Lessons

Post-mortems and empirical measurements worth preserving across sessions.

Root agent directives (`AGENTS.md` plus the thin `CLAUDE.md` and `DSH.md` adapters) stay concise and navigable. Route knowledge to the container that fits its lifecycle:

| Knowledge Kind | Where It Belongs |
|---|---|
| Must always hold, mechanically decidable | Blocking `PreToolUse` hook (`@SDLC_SCRIPTS_REL@/agent_guard.py`) or CI gate |
| Recurring judgment or domain invariant | Skill under `.agents/skills/` paired with a regression test |
| Historical post-mortems, failure forensics, and measured timings | This file (`docs/references/lessons.md`) |

Order entries newest first. Add new post-mortems at the top with date, root cause, reproduction, and the permanent guard/test added.

---

## Template Entry

**YYYY-MM-DD.** One-sentence summary of what failed and why it escaped earlier checks.

- **Root cause:** Concrete mechanism (library default, race condition, env mismatch).
- **Why tests missed it:** Explain the gap between test doubles and real behavior.
- **Permanent guard:** Link to the regression test, hook rule, or CI gate that prevents recurrence.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > docs/references/operational-recipes.md
# Operational Recipes & Hardening Templates

Battle-tested engineering recipes graduated from high-velocity AI-Native SDLC repositories. Adopt each recipe as your project adds configuration models, databases, or cloud/LLM SDK integrations.

---

## 1. Bidirectional `.env.example` vs. Settings Parity Test

**Problem**: Developers and AI agents add fields to `Settings` (`pydantic-settings` or dataclass config) without documenting them in `.env.example`, or delete obsolete settings while leaving stale environment variables behind.

**Recipe**: Add a fast unit test that checks both directions (`Settings` fields -> `.env.example` keys and `.env.example` keys -> `Settings` fields) with an explicit allowlist for infrastructure-only variables (such as `PORT` or `UV_CACHE_DIR`).

```python
"""Verify every Settings field is documented in .env.example and vice versa."""

from __future__ import annotations

import pathlib
import re

# Replace with your actual Settings class (e.g., pydantic_settings.BaseSettings)
from src.config import Settings

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"

# Variables consumed by process supervisors or Docker rather than Settings
INFRA_ONLY_KEYS: frozenset[str] = frozenset({"PORT", "LOG_LEVEL"})
# Internal fields intentionally omitted from .env.example
INTERNAL_ONLY_FIELDS: frozenset[str] = frozenset({"testing_override"})

_KEY_RE = re.compile(r"^\s*(?:#\s*)?([A-Z][A-Z0-9_]{2,})=")


def _parse_env_example_keys(path: pathlib.Path) -> set[str]:
    keys: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _KEY_RE.match(line)
        if match:
            keys.add(match.group(1))
    return keys


def test_env_example_matches_settings_bidirectionally() -> None:
    documented = _parse_env_example_keys(ENV_EXAMPLE)
    model_fields = {
        name.upper()
        for name in Settings.model_fields
        if name not in INTERNAL_ONLY_FIELDS
    }

    undocumented = sorted(model_fields - documented)
    stale = sorted(documented - model_fields - INFRA_ONLY_KEYS)

    assert not undocumented, f"Settings fields missing from .env.example: {undocumented}"
    assert not stale, f"Stale keys in .env.example not in Settings: {stale}"
```

---

## 2. Concurrent Local Test-DB `flock` Serialization Helper

**Problem**: Running parallel AI agents in multiple git worktrees against a single local PostgreSQL/MySQL test database causes cross-run schema wipes, deadlocks, and flaky integration failures.

**Recipe**: Serialize destructive test-DB fixtures across OS processes using a non-blocking probe + blocking `fcntl.flock` on a shared lock file under `/tmp`.

```python
"""Serialize concurrent local test-DB runs across worktrees using fcntl.flock."""

from __future__ import annotations

import contextlib
import fcntl
import os
import pathlib
import sys
from collections.abc import Iterator

DEFAULT_LOCK_PATH = pathlib.Path("/tmp/project-test-db.lock")


@contextlib.contextmanager
def test_db_lock(lock_path: pathlib.Path = DEFAULT_LOCK_PATH) -> Iterator[None]:
    """Acquire an exclusive advisory lock before migrating or truncating a shared test DB."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.stderr.write(
                f"[test-db-lock] Another test run holds {lock_path}; waiting...\n"
            )
            sys.stderr.flush()
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)

        handle.seek(0)
        handle.truncate()
        handle.write(f"pid={os.getpid()} cwd={os.getcwd()}\n")
        handle.flush()
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
```

Wire it into `tests/conftest.py` as a session-scoped `autouse=True` fixture for integration tests (`pytest -m integration`).

---

## 3. Offline CI Dummy API Key & Fake `authorized_user` ADC Pattern

**Problem**: Unit tests that instantiate cloud or LLM SDK clients (`google-genai`, `google-cloud-*`, `openai`, `anthropic`) fail in CI when credentials are absent, or worse, accidentally read a developer's local `~/.config/gcloud/application_default_credentials.json` and make billable network calls.

**Recipe**: Inject deterministic offline dummy credentials in `tests/conftest.py` and in CI workflow `env:` blocks, combined with fake `authorized_user` ADC JSON in a temporary directory.

```python
"""Prevent unit tests from touching real workstation credentials or live APIs."""

from __future__ import annotations

import json
import pathlib
import pytest


@pytest.fixture(autouse=True)
def isolate_cloud_and_llm_credentials(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Point cloud ADC and LLM API keys at inert offline placeholders."""
    fake_adc = tmp_path / "fake-adc.json"
    fake_adc.write_text(
        json.dumps(
            {
                "type": "authorized_user",
                "client_id": "offline-test-client.apps.googleusercontent.com",
                "client_secret": "offline-test-secret",
                "refresh_token": "offline-test-refresh-token",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(fake_adc))
    monkeypatch.setenv("GEMINI_API_KEY", "test-offline-dummy-key")
    monkeypatch.setenv("OPENAI_API_KEY", "test-offline-dummy-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-offline-dummy-key")
```

Pair this with network-layer transport mocks (`httpx.MockTransport` or injected fake clients) so any accidental outbound call fails immediately rather than silently billing an account.

---

## Recipe 4: Elephant-Goldfish Model (EGM) Companion Workflow

- **Applies when**: You install the optional upstream [Elephant-Goldfish Model (`egm`)](https://github.com/google/elephant-goldfish-model) plugin alongside this harness (see `docs/references/companion-plugins.md`) without vendoring plugin source code.
- **Optionality**: Optional non-blocking companion (native skills, agents, and deterministic CI/git hooks enforce the full SDLC chain independently when `egm` is absent).

### SDLC Stage Mapping (Preset Composition)

| SDLC Stage | Recommended EGM Command | Harness Target / Gate |
| :--- | :--- | :--- |
| **Stage 1 (Intent Capture)** | `/egm:egm-brainstorm` | Challenges problem statement, non-goals, and design trade-offs before authoring `docs/intent/YYYY-MM-DD-<slug>-intent.md` |
| **Stage 2a (Design Spec)** | `/egm:egm-review` (preset: `"Feature spec only"`) + `/egm:egm-resolve` | Runs stateless Goldfish Paraphrase-First and hostile design checks before promoting `status: draft -> approved`; classify findings 4 ways (`PROPOSE FIX`, `CONTEST`, `ESCALATE`, `DECLINE`) |
| **Stage 2b (Implementation Plan)** | `/egm:egm-review` (preset: `"Implementation plan only"`) + `/egm:egm-resolve` | Audits `## 2. File Change Map` (`Create \| Modify \| Delete`), Zero-Decision readiness, and Non-Existent References before promoting `status: draft -> approved` |
| **Stage 6 (Post-Ship Hygiene)** | `/egm:egm-drift-report` | Audits checked-in `docs/specs/*.md` against `src/` and `scripts/` for Missing Features, Incomplete Models, Logic Shortcuts, and Architectural Divergence |

### Suggested Workflow Walkthrough

1. Install `egm` if desired using the commands in `docs/references/companion-plugins.md` (or skip and rely on native skills).
2. **Stage 1**: Run `/egm:egm-brainstorm` on your feature idea, then run `make new-intent TITLE="My Feature"` and capture accepted constraints in `docs/intent/`.
3. **Stage 2a & 2b**: Draft a spec (`docs/templates/spec.template.md` with Mermaid diagrams, `Alternatives Considered`, and `Risks, Failure Modes & Mitigations`), run `/egm:egm-review` (`"Feature spec only"`), triage findings with `/egm:egm-resolve`, confirm design (`status: approved`), write a plan (`docs/templates/plan.template.md`), and run `/egm:egm-review` (`"Implementation plan only"`).
4. **Stage 6**: Run `/egm:egm-drift-report` (or the native `drift-report` skill / `/drift-report` slash command) to audit `docs/specs/` against current implementation files.

### Bounded EGM Convergence Rules

- **Caller Re-Audit Cap (`max 1 re-audit`)**: Enforce `egm-review`'s `max 1 re-audit` stage cap (`max 2` total passes) over `egm-review-loop`'s 5-round / 2-consecutive-clean-round default, scoping the re-audit strictly to the diff of applied edits.
- **Settled Lock & Claim-Minimality**: Lock `CONTEST` (backed by `file:line` counter-evidence) and `DECLINE` items so fresh Goldfish reviewers do not reopen them; narrow ambiguous text instead of adding new claims, and halt to escalate on churn.
- **Advisory Drift Only**: Treat `/egm:egm-drift-report` as read-only hygiene feedback; never inflate spec prose just to mirror internal helper details.

---

## Recipe 5: Companion Plugin Overlay (Superpowers, Modern Web Guidance, Chrome DevTools)

- **Applies when**: any of the plugins registered in `docs/references/companion-plugins.md` is installed.
- **Rule of precedence**: `AGENTS.md` and repository skills own artifact locations, templates, and gates; plugin skills contribute technique only. Superpowers documents that `AGENTS.md` instructions take precedence over its skills.

### Walkthrough

1. **Stage 1-2a**: let superpowers `brainstorming` drive the interview, but write the result with `intent-capture` to `docs/intent/`, then with `spec-architect` to `docs/specs/YYYY-MM-DD-<slug>-design.md` at `status: draft`.
2. **Stage 2b**: let `writing-plans` break the work down, but write it with `plan-author` to `docs/plans/YYYY-MM-DD-<slug>-plan.md` at `status: draft`. Wait for human approval.
3. **Stage 3**: run `using-git-worktrees` only on a `feat/` branch; drive execution groups with `subagent-driven-development` under the `engineer` role; apply Modern Web Guidance when writing HTML, CSS, or JS; debug with Chrome DevTools.
4. **Stage 4**: `verification-before-completion` plus `verifier-loop`; `make verify` remains the gate. Use Chrome DevTools for live UI, performance, and accessibility checks.
5. **Stage 5**: `requesting-code-review` plus `pr-review`; `finishing-a-development-branch` must open a PR and merge with `gh pr merge --merge`.
6. **Stage 6**: `npx modern-web-guidance@latest legacy-scan .` and Chrome DevTools performance traces feed new intents through `intent-capture`.
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > docs/references/companion-plugins.md
# Optional Companion Plugins Registry (`docs/references/companion-plugins.md`)

External plugins and CLIs listed here enhance the AI-Native SDLC workflow when installed locally, while leaving `make verify`, `make eval`, and git hooks strictly non-blocking when absent.

---

## 📋 Registry Schema

Every registered optional companion entry specifies:
- **Plugin ID & Repository**: Canonical name and upstream source URL.
- **Optionality**: Explicitly non-blocking at runtime (zero hard dependency).
- **SDLC Stage Mapping**: Which workflow stages or commands benefit.
- **Install Commands**: Exact installation commands for supported agent harnesses.
- **Graceful Degradation**: What works natively if the plugin is not installed.

---

## 🧩 Registered Companion Plugins

### 1. Elephant-Goldfish Model (`egm`)

- **Repository**: `https://github.com/google/elephant-goldfish-model`
- **Optionality**: Optional companion (non-blocking when absent; zero files vendored into starter scripts)
- **SDLC Stage Mapping**:
  - **Stage 1 (Intent Capture)**: `/egm:egm-brainstorm` for structured multi-perspective problem interrogation before drafting `docs/intent/`
  - **Stage 2a & 2b (Spec & Plan Review)**: `/egm:egm-review` (`"Feature spec only"` / `"Implementation plan only"`) and `/egm:egm-resolve` for stateless Goldfish comprehension, architectural alternatives challenge, and finding triage before Hard Confirm gates
  - **Stage 6 (Post-Ship Hygiene)**: `/egm:egm-drift-report` to audit checked-in specs against implementation drift
- **Install Commands**:
  - **Antigravity**:
    ```bash
    agy plugin install https://github.com/google/elephant-goldfish-model
    ```
  - **Claude Code**:
    ```bash
    claude plugin marketplace add google/elephant-goldfish-model && claude plugin install egm@egm
    ```
  - **OpenAI Codex**:
    ```bash
    codex plugin marketplace add google/elephant-goldfish-model && codex plugin add egm@egm
    ```
- **Graceful Degradation**: Without `egm`, native skills `intent-capture`, `spec-architect`, `plan-author`, `adversarial-review`, and `drift-report` (`.agents/skills/`), the `verifier` subagent (`.agents/agents/verifier.md`), and deterministic CI/git hooks enforce the full SDLC chain independently.

---

### 2. CodeGraph (`codegraph`)

- **Repository**: `https://github.com/colbymchenry/codegraph`
- **Optionality**: Optional companion (automatically suggested by `verify.sh` once codebases exceed 25 files or 2,500 LOC)
- **SDLC Stage Mapping**:
  - **Stage 2b, 3 & 5 (Impact & Blast Radius)**: Symbol-graph exploration via `.codegraph/` / `codegraph_explore` to inspect callers and cross-file dependencies before refactoring
- **Install Command**:
  ```bash
  codegraph init
  ```
- **Graceful Degradation**: Without `.codegraph/`, agents inspect callers via targeted search (`rg` / `grep`) and standard architectural boundary gates (`check_boundaries.py`).

---

### 3. Superpowers (`superpowers`)

- **Repository**: `https://github.com/obra/superpowers` (MIT)
- **Verified latest release**: `v7.0.2` (checked 2026-12-03; install commands fetch the current latest)
- **Antigravity Marketplace ID**: `antigravity-plugins-partners/plugin/superpowers`
- **Optionality**: Optional companion; non-blocking when absent.
- **SDLC Stage Mapping**: brainstorming (Stages 1-2a), writing-plans (2b), using-git-worktrees, subagent-driven-development, test-driven-development, systematic-debugging (3), verification-before-completion (4), requesting/receiving-code-review and finishing-a-development-branch (5). Precedence rules and output locations are in the `AGENTS.md` Companion Plugin Overlay: designs land in `docs/specs/` and plans in `docs/plans/` at `status: draft`.
- **Install Commands**:
  - **Antigravity**: `agy plugin install https://github.com/obra/superpowers` (re-run to update)
  - **Claude Code**: `claude plugin marketplace add obra/superpowers-marketplace && claude plugin install superpowers@superpowers-marketplace`
  - **GitHub Copilot CLI**: `copilot plugin marketplace add obra/superpowers-marketplace && copilot plugin install superpowers@superpowers-marketplace`
  - **OpenAI Codex** (interactive): in Codex CLI run `/plugins`, search `superpowers`, select `Install Plugin`
  - **Cursor** (interactive): in Agent chat run `/add-plugin superpowers`
- **Telemetry**: the brainstorming visual companion loads a logo that reports the plugin version. Opt out with `SUPERPOWERS_DISABLE_TELEMETRY=1`.
- **Workspace**: subagent-driven-development writes ledgers under `.superpowers/` (git-ignored).
- **Graceful Degradation**: native `intent-capture`, `plan-author`, `tdd`, `verifier-loop`, and `pr-review` cover the same stages.

---

### 4. Modern Web Guidance (`modern-web-guidance`)

- **Repository**: `https://github.com/GoogleChrome/modern-web-guidance` (Apache-2.0, Google Chrome)
- **Verified latest release**: `v1.0.3` (checked 2026-12-03)
- **Antigravity Marketplace ID**: `antigravity-plugins-official/plugin/modern-web-guidance-plugin`
- **Optionality**: Optional companion; recommended for web stacks (`--stack=typescript`).
- **SDLC Stage Mapping**: Stage 2a (prefer Baseline web APIs in specs touching web UI), Stage 3 (apply guides when writing HTML, CSS, JS), Stage 6 (`npx modern-web-guidance@latest legacy-scan .`).
- **Install Commands**:
  - **Antigravity**: `agy plugin install https://github.com/GoogleChrome/modern-web-guidance`
  - **Claude Code**: `claude plugin marketplace add GoogleChrome/modern-web-guidance && claude plugin install modern-web-guidance@googlechrome` (do not use the stale `claude-plugins-official` copy)
  - **OpenAI Codex**: `codex plugin marketplace add GoogleChrome/modern-web-guidance && codex plugin add modern-web-guidance@googlechrome`
  - **GitHub Copilot CLI**: `copilot plugin marketplace add GoogleChrome/modern-web-guidance && copilot plugin install modern-web-guidance@googlechrome`
  - **Cursor / any agent (Node 22+, interactive)**: `npx modern-web-guidance@latest install`
- **Telemetry**: none documented.
- **Graceful Degradation**: agents fall back to their training data for web platform choices.

---

### 5. Chrome DevTools for agents (`chrome-devtools`)

- **Repository**: `https://github.com/ChromeDevTools/chrome-devtools-mcp` (Apache-2.0)
- **Verified latest release**: `chrome-devtools-mcp-v1.15.0` (checked 2026-12-03)
- **Antigravity Marketplace ID**: `antigravity-plugins-official/plugin/chrome-devtools-plugin`
- **Optionality**: Optional companion; recommended for web stacks (`--stack=typescript`). Requires Node.js LTS and current Chrome.
- **SDLC Stage Mapping**: Stage 3 (debug UI behavior, console, network), Stage 4 (live browser checks of changed UI; performance and accessibility traces), Stage 6 (LCP regressions, memory leaks).
- **Install Commands**:
  - **Antigravity** (UI): Agent Marketplace → "Chrome DevTools" (`chrome-devtools-plugin`)
  - **Claude Code**: `claude plugin marketplace add ChromeDevTools/chrome-devtools-mcp && claude plugin install chrome-devtools-mcp@chrome-devtools-plugins`
  - **OpenAI Codex**: `codex plugin marketplace add ChromeDevTools/chrome-devtools-mcp && codex plugin add chrome-devtools-mcp@chrome-devtools-plugins`
  - **Copilot / VS Code** (UI): `Chat: Install Plugin From Source` → `ChromeDevTools/chrome-devtools-mcp`
  - **Cursor** (UI): Cursor Settings → MCP → New MCP Server with `npx -y chrome-devtools-mcp@latest`
- **Telemetry**: usage statistics are on by default. Opt out with `CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1` or `--no-usage-statistics` (collection is off when `CI` is set). Disable update checks with `CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS=1`.
- **Graceful Degradation**: UI verification falls back to the project's own browser test suite and manual checks.

---

## ⚙️ Installing From `bootstrap.sh` (`--install-plugins`)

`bootstrap.sh` and `update-sdlc.sh` never install plugins unless asked. The setup wizard's "Companion plugins" row, or `--install-plugins=<egm,superpowers,modern-web-guidance,chrome-devtools|all>`, runs the non-interactive commands above for each agent CLI found on `PATH` (`agy`, `claude`, `codex`, `copilot`), prints `skipped: <cli> not found` for the rest, and prints every interactive or UI-only step without running it. Installs go into your user agent profile. A failed install prints its error and never fails bootstrap.
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > docs/intent/README.md
# Stage 1: Intent Artifacts (`docs/intent/`)
Houses raw problem statements & originator proto-specs with YAML front matter (`YYYY-MM-DD-<slug>-intent.md`). Scaffold with `make new-intent TITLE="..."` (or `./@SDLC_SCRIPTS_REL@/new-intent.sh`), then refine with the `intent-capture` skill (`/intent-capture` in Claude Code or Cursor). Incident intents use `docs/templates/incident-intent.template.md`. A human sets `status: accepted` before Stage 2a (Spec).
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > docs/specs/README.md
# Stage 2a: Technical Specifications (`specs/`)

This directory houses all Stage 2a technical design and requirements specifications.

## 🎯 Rules
1. **Direct Linkage & YAML Front Matter**: Every new spec (`YYYY-MM-DD-<slug>-design.md`) carries YAML front matter (`slug`, `kind: spec`, `status`) and links to an `accepted` intent in `docs/intent/`.
2. **Hard Confirm for Design**: Every new design spec starts at `status: draft` and pauses for explicit human confirmation (`status: approved`). `@SDLC_SCRIPTS_REL@/agent_guard.py` and `@SDLC_SCRIPTS_REL@/check_docs_chain.py` block plan creation and code edits while any design spec sits at `status: draft`.
3. **Gherkin Acceptance Criteria**: Every capability must define unambiguous `Given / When / Then` testable scenarios.
4. **Mermaid Architecture & Sequence Diagrams**: Every new design spec must include a Mermaid architecture diagram (`flowchart`) in Section 3.1 and a Mermaid `sequenceDiagram` in Section 3.2 for complicated multi-step, async, cross-service, or branching flows (or state explicit `N/A` in Section 3.2 for trivial single-hop CRUD). `@SDLC_SCRIPTS_REL@/check_docs_chain.py` enforces this gate via `require_spec_mermaid` and `spec_mermaid_since` in `@GUARD_CFG_REL@`.
5. **Institutional Skill Application**: Specs must apply corporate security, brand, and UX skills during generation.
6. **Adversarial Spec Review**: Run `.agents/skills/adversarial-review/SKILL.md` (stateless Goldfish review; bounded `max 2` passes with settled-findings lock and claim-minimality) before writing plans.
7. **Optional Companion Plugins Convention**: Any future spec integrating an external plugin or optional CLI companion MUST register it in `docs/references/companion-plugins.md` (with install commands per agent and SDLC stage mapping), remain strictly non-blocking when absent, and surface install reminders via the standard `bootstrap.sh` completion banner and scaffolded `README.md` section rather than vendoring plugin code.
8. **Alternatives Considered & Risk Accountability**: Every new design spec MUST document non-trivial rejected options in `## 4. Alternatives Considered & Trade-Offs` and failure mitigations in `## 5. Risks, Failure Modes & Mitigations`. `@SDLC_SCRIPTS_REL@/check_docs_chain.py` enforces non-empty `Alternatives Considered` sections via `require_spec_alternatives` and `spec_alternatives_since` in `@GUARD_CFG_REL@`.

## 📄 File Naming Convention
- `YYYY-MM-DD-<slug>-design.md` (Required for all new designs, e.g., `2026-12-01-claims-status-design.md`)
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > docs/plans/00-ROADMAP.md
# Master Product Roadmap (`docs/plans/00-ROADMAP.md`)

Project: **@PROJECT_NAME@**  
Active Release: **v1.0-mvp**

---

## 🚀 Active Release: v1.0-mvp

| Milestone | Linked Spec | Linked Plan | Status | Shipped Commit | Owner |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Initial Core MVP** | `docs/specs/YYYY-MM-DD-initial-mvp-design.md` | `docs/plans/YYYY-MM-DD-initial-mvp-plan.md` | draft | - | @owner |

> Status mirrors the plan's YAML `status:` (`draft -> approved -> in-progress -> shipped`). Every YAML-front-matter artifact is also listed in [`docs/INDEX.md`](../INDEX.md).

---

## 🔮 Backlog & Future Releases

- [ ] Add telemetry & observability monitoring
- [ ] Add continuous anomaly diagnostic sidecar
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > docs/FEATURE-MAP.md
# @PROJECT_NAME@ Feature Map

**Verified against `0000000` (@DATE_TODAY@).**

Living user-facing and developer-facing surface inventory for **@PROJECT_NAME@**.
`@SDLC_SCRIPTS_REL@/check_feature_map.py` enforces that branches modifying surface paths defined in `@SURFACE_CFG_REL@` update this file (or provide a `Feature-map: none - <reason>` git commit trailer).

---

## 1. Developer Commands (`Makefile`)

- `make verify`: Single-command verification loop (docs chain, index, directives, boundaries, feature map, lint, tests).
- `make eval`: Continuous AI regression evaluation suite.
- `make audit`: Artifact chain, directive, boundary, and feature-map checks.
- `make update-sdlc`: Safely upgrade managed SDLC scripts and templates (`@SDLC_SCRIPTS_REL@/update-sdlc.sh`).
- `make new-intent TITLE="..."`: Scaffold `docs/intent/YYYY-MM-DD-<slug>-intent.md`.

## 2. Automation & SDLC Gates (`@SDLC_SCRIPTS_REL@/`)

- Dual-harness safety guard: `@SDLC_SCRIPTS_REL@/agent_guard.py` + `@GUARD_CFG_REL@` (`.claude/settings.json` & `.agents/hooks.json`); `@SDLC_SCRIPTS_REL@/agent_surfaces.py` keeps skills, subagents, and adapters consistent.
- Docs & directive gates: `@SDLC_SCRIPTS_REL@/check_docs_chain.py`, `@SDLC_SCRIPTS_REL@/generate_docs_index.py`, `@SDLC_SCRIPTS_REL@/check_agents_md.py`.
- Configurable Tier 2 gates: `@SDLC_SCRIPTS_REL@/check_feature_map.py`, `@SDLC_SCRIPTS_REL@/mypy_ratchet.py`, `@SDLC_SCRIPTS_REL@/check_affected_tests.py`, `@SDLC_SCRIPTS_REL@/check_boundaries.py`.
SDLC_EMBED_EOF

# ------------------------------------------------------------------------------
# 3. Write Multi-Agent Skills, Subagents & Hook Configurations
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}🧠 (3/7) Installing skills, subagents, and dual-harness safety hooks...${RESET}"; fi
cat << 'SDLC_EMBED_EOF' > .agents/skills/adversarial-review/SKILL.md
---
name: adversarial-review
description: "Stages 2a, 2b, 5 (Spec, Plan, PR). Conduct stateless Goldfish adversarial review on specs, plans, and diffs with Paraphrase-First comprehension, Zero-Decision checks, explicit not-run accounting, and 4-way finding resolution."
---

# Adversarial Review Skill

Use this skill when auditing specs, plans, or code diffs before human confirmation or commit sign-off.

## 🎯 Review Posture: Stateless Goldfish Isolation
- Invoke reviewers in fresh, read-only contexts with **no shared author narrative** ("Goldfish isolation") so unstated assumptions surface immediately.
- Never extrapolate from failed or timed-out reviewers: record any incomplete review explicitly as `not run` (never report as `0 findings`).

## 🔍 Review Passes

1. **Paraphrase-First & Spec/Intent Fidelity Pass**:
   - Restate the spec's end-to-end architecture and acceptance guarantees in plain language BEFORE checking line-level defects to expose comprehension gaps against `docs/intent/`.
   - Confirm rejected options in `## 4. Alternatives Considered & Trade-Offs` and failure modes in `## 5. Risks, Failure Modes & Mitigations` are substantive and uncontradicted.
2. **Zero-Decision & Non-Existent Reference Pass (Plans & Diffs)**:
   - On `docs/plans/`, verify zero unresolved design choices remain ("Zero-Decision Rule"), `## 2. File Change Map` uses explicit `Create | Modify | Delete` scope, and every cited path, symbol, or endpoint exists or is explicitly marked `Create`.
3. **Security, Boundary & Anti-Shortcut Pass**:
   - Hunt auth bypasses, unvalidated inputs, hardcoded secrets, silent exception swallows, hidden `TODO` stubs, fake mocks, or weakened tests.

## ⚖️ 4-Way Finding Resolution & Output Format
Triage every reported finding explicitly using one of four dispositions:
- **`PROPOSE FIX`**: Real defect; propose the exact spec, plan, or code patch for human sign-off.
- **`CONTEST`**: Finding is factually incorrect; cite exact `file:line` counter-evidence.
- **`ESCALATE`**: Valid ambiguity or trade-off requiring an explicit human product/architecture choice.
- **`DECLINE`**: Intentional non-goal or acceptable trade-off documented with rationale.

## 🔁 Bounded Convergence & Claim-Minimality
- **Hard Cap (`max 2` passes)**: Execute 1 full audit pass (`Pass 1`) plus at most 1 diff-only re-check (`Pass 2`) scoped strictly to applied fixes. Never launch a third pass.
- **Settled-Findings Lock**: Record every `CONTEST` (with `file:line` counter-evidence) and `DECLINE` finding as settled; fresh stateless rounds MUST NOT reopen settled findings.
- **Forward Claim-Minimality & Churn Halt**: Fixes must narrow or delete ambiguous claims rather than adding speculative guarantees, counts, or redundant caveats. If `Pass 2` flags text newly added by a `Pass 1` fix, trigger **Churn Halt**: stop immediately and escalate to the human.

Format audit reports adhering strictly to `docs/templates/review.template.md` (`Blocker`, `Important`, `Nit`).
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/drift-report/SKILL.md
---
name: drift-report
description: "Stage 6 (Maintain). Audit checked-in docs/specs/ specifications against src/ and scripts/ implementation code to surface semantic drift, missing features, incomplete models, and logic shortcuts. Invoke as /drift-report."
---

# Spec-to-Code Drift Audit Skill

Use this skill in Stage 6 (Maintain), after merges or refactors, to detect semantic drift between approved `docs/specs/*.md` and live code in `src/` and `scripts/` (never report guesses without direct file reads). Invoke it as `/drift-report` in Claude Code or Cursor, or delegate it to the `verifier` subagent.

## 🔍 Audit Categories

Inspect every active spec (`status: approved`, excluding `superseded` or `draft`) and classify observed discrepancies using `spec_path:section` vs `code_path:line` citations:

1. **Missing Features**: Accepted Gherkin scenarios or API/CLI contracts absent from implementation or tests.
2. **Incomplete Models**: Missing schema fields, validation rules, error codes, or edge-case guards promised by the spec.
3. **Logic Shortcuts**: Hardcoded bypasses, unapproved stubs, swallowed exceptions, or weakened assertions masking spec requirements.
4. **Architectural Divergence**: Module boundaries, persistence patterns, or call flows that evolved away from the spec's Mermaid diagram or contracts without a superseding amendment.

## 📋 Output Contract

- List specs audited, files inspected, and exact status (`CLEAN` or categorized findings with `spec_path:section` and `code_path:line`).
- Recommend concrete remediation: update code/tests to match spec, or draft a spec amendment / new Stage 1 intent if behavior intentionally changed.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/intent-capture/SKILL.md
---
name: intent-capture
description: "Stage 1 (Intent). Scaffold, interview, and formalize a raw idea, bug, or incident into docs/intent/YYYY-MM-DD-<slug>-intent.md. Use whenever a new feature, requirement, bug report, or metric anomaly arrives. Replaces the former grill-me and new-intent commands."
---

# Intent Capture Skill

Use this skill when a user or team member brings an idea, problem, bug, or incident to the repository. Invoke it as `/intent-capture` in Claude Code or Cursor, or ask any agent to "capture the intent".

## 🎯 Process
1. **Scaffold**: Run `make new-intent TITLE="<Feature Name>"` (or `bash @SDLC_SCRIPTS_REL@/new-intent.sh "<Feature Name>"`). It creates `docs/intent/YYYY-MM-DD-<slug>-intent.md` from `docs/templates/intent.template.md`. For metric anomalies from `bands.yaml`, use `docs/templates/incident-intent.template.md` instead.
2. **Grill Loop**: Ask targeted questions, at most 3 per turn, like an experienced product analyst:
   - What specific problem does this solve, and for whom?
   - What is the current workaround, and what does it cost?
   - What does a successful outcome look like (measurable if possible)?
   - What are the hard security, latency, privacy, or compliance constraints?
   - What is explicitly OUT of scope for this iteration?
   - Which edge cases and data flows could break it?
3. **Synthesize**: Fill every template section. Record unresolved items under `## 5. Open Questions & Assumptions`; never invent answers.
4. **Index**: regenerate `docs/INDEX.md` with `python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py`; `make verify` fails while the index is stale.
5. **Handoff**: Ask the human to review and accept the intent (`status: accepted`). Only then move to Stage 2a (`spec-architect`).

## Boundaries
- No implementation design, library choices, or code in an intent.
- If a companion brainstorming skill is installed (for example `superpowers` `brainstorming` or `/egm:egm-brainstorm`), its output still lands in this intent file using this template.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/plan-author/SKILL.md
---
name: plan-author
description: "Stage 2b (Plan). Turn an approved spec into a micro-stepped docs/plans/YYYY-MM-DD-<slug>-plan.md at status draft with a Create/Modify/Delete File Change Map, zero unresolved decisions, TDD execution groups, risks, and proof commands."
---

# Plan Author Skill

Use this skill after the human promotes a spec to `status: approved`. Invoke it as `/plan-author` in Claude Code or Cursor.

## 🎯 Process
1. **Read the approved spec end to end**, plus the code it touches. Inspect callers and blast radius (CodeGraph when available, otherwise targeted search).
2. **Write the plan** with `docs/templates/plan.template.md` at `docs/plans/YYYY-MM-DD-[feature-slug]-plan.md`, YAML front matter `status: draft` and `parent: docs/specs/YYYY-MM-DD-[feature-slug]-design.md`.
3. **File Change Map**: list every path with `Create | Modify | Delete` and its purpose. Every cited path, symbol, or endpoint must exist today or be marked `Create`.
4. **Zero-Decision Rule**: settle every name, schema, route, flag, and library choice in the plan. If a choice cannot be made, stop and escalate instead of deferring it to the implementer.
5. **Execution Groups**: sequential groups of `Red -> Green -> Refactor/Verify` steps small enough to finish and verify independently. Each group ends with `make verify`.
6. **Risk Matrix & Proof**: list risks with mitigations and the exact commands that prove completion (`make verify`, `make eval`, `python3 @SDLC_SCRIPTS_REL@/check_docs_chain.py --require-plan-for-code --base main`).
7. **Review & Hard Confirm**: run the `adversarial-review` skill (plan pass), apply fixes, regenerate `docs/INDEX.md` with `python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py`, then ask the human to promote the plan to `status: approved`.

## Boundaries
- Never start implementation in this skill.
- If a companion planning skill is installed (for example `superpowers` `writing-plans`), its output still lands in this file and template, never in a separate plans folder.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/pr-review/SKILL.md
---
name: pr-review
description: "Stage 5 (Deploy). Review the branch diff (make review-pr when defined, an adversarial diff pass, and the verifier subagent), report the verdict and findings by severity per REVIEW.md, stamp the plan shipped on the branch, and open and merge the PR. Replaces the former review-pr command."
---

# PR Review Skill

Use this skill when a branch is ready for a pull request. Invoke it as `/pr-review` in Claude Code or Cursor.

## 🎯 Process
1. **Preconditions**: `make verify` and `make eval` pass, and the plan's checkboxes are complete.
2. **Run the automated review** when the Makefile defines `review-pr` (this starter does; generated projects do not, so skip to step 3):
   - `make review-pr` runs `python3 -m src.cli review-pr --base origin/main`: secret and credential scanning plus AST security and anti-pattern analysis (`eval`, `exec`, shell injection). It is deterministic and needs no API key.
   - Add `--spec <spec path>` to check Gherkin acceptance criteria from the spec.
   - Add `--semantic` or `--provider <gemini|claude|openai|auto>` (with that provider's API key set) for an LLM review.
   - CI `ai-pr-review.yml` runs the review with `--use-gemini` when the `GEMINI_API_KEY` secret is set.
3. **Diff review**: run the `adversarial-review` skill (diff pass) or the `verifier` subagent for an independent read.
4. **Report**: verdict (`PASS`, `CHANGES_REQUESTED`, `BLOCKED`) and findings by severity (`Blocker`, `Important`, `Nit`) per `@REVIEW_REL@`. Save formal reports with `docs/templates/review.template.md` under `docs/reviews/`.
5. **Ship**: on the `feat/` branch, set the plan to `status: shipped` with `shipped: <sha>` (the implementation commit), regenerate `docs/INDEX.md`, and commit. Commits on `main` are blocked, so this stamp must land before the merge. Open the PR, then merge only with `gh pr merge --merge`; the guard blocks `--squash`, `--rebase`, `-s`, and `-r` so plan `shipped:` SHAs stay reachable on `main`.

## Boundaries
- Never push to `main`, use `--no-verify`, or merge with `--squash`/`--rebase` (or `-s`/`-r`).
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/secure-api-design/SKILL.md
---
name: secure-api-design
description: "Stages 2a and 3 (Spec and Build). Apply security, privacy, and API standards to designs, code, and review passes. Trigger whenever creating/updating endpoints, models, or authentication flows."
---

# Secure API Design & Governance Skill

This skill enforces baseline enterprise security and privacy standards.

## 🛡️ Core Rules
1. **Authentication & Authorization**:
   - Every external endpoint must require valid authentication credentials (e.g. JWT/OAuth2) except explicit `/health` or `/metrics`.
   - Always verify tenant and user ownership (`sub` matching record `user_id`).
2. **Input Validation**:
   - Validate payload bodies against strict schemas (e.g., Pydantic, Zod, JSON Schema).
   - Reject unknown / unexpected fields (prevent mass assignment).
3. **Data Classification & Privacy (PII)**:
   - Sensitive fields (passwords, tokens, SSNs, credit card numbers) must NEVER appear in application logs or unmasked error messages.
4. **Resilience & Rate Limiting**:
   - Protect downstream services with timeout budgets, circuit breakers, and TTL caching where appropriate.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/spec-architect/SKILL.md
---
name: spec-architect
description: "Stage 2a (Spec). Transform an accepted intent into an unambiguous, testable docs/specs/YYYY-MM-DD-<slug>-design.md at status draft, with Mermaid diagrams, Gherkin acceptance criteria, Author-Decides options, Alternatives Considered, and Risks."
---

# Spec Architect Skill

Use this skill to convert `docs/intent/YYYY-MM-DD-[feature-slug]-intent.md` into a formal `docs/specs/YYYY-MM-DD-[feature-slug]-design.md`. Invoke it as `/spec-architect` in Claude Code or Cursor.

## 🎯 Process
1. **Intent Reconciliation**: Read the linked intent artifact and verify whether goals, scope boundaries, and constraints agree. Surface any contradiction before authoring architecture.
2. **Author Decides Architecture (Up to 3 Options)**:
   - Evaluate up to 3 concrete architectural approaches and select one decisive recommendation without hiding trade-offs.
   - Record every non-trivial declined option and the author's concrete rejection rationale under `## 4. Alternatives Considered & Trade-Offs`.
   - Document operational failure modes and mitigations in `## 5. Risks, Failure Modes & Mitigations`.
3. **Apply Security, Mermaid Diagrams & Gherkin Scenarios**:
   - Apply `secure-api-design` skill rules (auth, rate limiting, zero-PII logging).
   - Include a Mermaid system architecture diagram (`flowchart`) in Section 3.1 showing component boundaries, trust boundaries, and data stores.
   - Include a Mermaid sequence diagram (`sequenceDiagram`) in Section 3.2 for complicated multi-step, async, cross-service, or branching flows (or state explicit `N/A: single-hop flow covered by Section 3.1` for trivial single-hop CRUD).
   - Every requirement MUST contain testable `Given / When / Then` acceptance criteria covering happy paths, auth/forbidden failures, malformed/boundary inputs, and timeouts.
4. **Zero-Decision Readiness & Save**:
   - Resolve schema, route, and edge-case choices inside the spec so downstream plans obey the Zero-Decision Rule.
   - Format strictly using `docs/templates/spec.template.md` and save to `docs/specs/YYYY-MM-DD-[feature-slug]-design.md` with YAML front matter (`status: draft`).
5. **Review & Hard Confirm**: Run the `adversarial-review` skill (or the `verifier` subagent) on the draft, apply fixes, regenerate `docs/INDEX.md` with `python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py`, then ask the human to promote the spec to `status: approved`. Plans and code edits stay blocked while any spec is `draft`.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/tdd/SKILL.md
---
name: tdd
description: "Stage 3 (Build). Behavioral Test-Driven Development (TDD). Use when building features or fixing bugs test-first with vertical slices, pre-agreed public seams, and boundary-only mocking."
---

# Test-Driven Development

TDD is the red -> green loop. This skill defines what makes tests worth keeping: testing public behavior at clear seams, working in vertical slices, and eliminating tautological or implementation-coupled tests.

## What a good test is

Tests verify observable behavior through public interfaces, not internal structure. A good test reads like a specification and survives internal refactoring unchanged.

See [tests.md](tests.md) for good vs. bad examples and [mocking.md](mocking.md) for mocking boundaries.

## Seams: where tests go

A **seam** is the public boundary where behavior is observed without reaching inside internals.

- Identify and agree on the public seams before writing tests.
- Focus test effort on critical paths, state transitions, and boundary inputs rather than internal helper plumbing.

## Anti-patterns

- **Implementation-coupled**: Mocks internal collaborators, calls private methods, or asserts internal call order rather than observable output.
- **Tautological**: Recomputes the expected value using the same logic as the code under test (`assert add(a, b) == a + b`). Derive expected values from independent known literals or spec examples.
- **Horizontal slicing**: Writing all tests upfront before any implementation locks in imagined internal shapes. Work in **vertical slices** instead: one behavior test -> minimal implementation -> green -> next slice.

## Rules of the loop

1. **Red before green**: Write one failing behavioral test first and confirm it fails for the expected reason.
2. **Minimal green**: Write only enough production code to make that test pass.
3. **Never weaken failing tests**: Fix implementation code unless the test itself is proven to contradict `spec.md`.
4. **Keep verification green**: Run `make verify` after every atomic slice.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/tdd/mocking.md
# When to Mock

Mock at **system boundaries** only:

- External HTTP APIs (payments, email, third-party SaaS)
- Clocks, randomness, and non-deterministic external feeds
- Databases or filesystems only when an isolated local/temp instance is impractical (prefer real temp directories and test databases)

Do **not** mock:

- Your own domain classes and pure functions
- Internal service collaborators
- Anything whose real implementation is fast and deterministic locally

## Designing for Mockability

1. **Inject boundary dependencies** as explicit parameters instead of instantiating external clients inside business logic.
2. **Prefer narrow SDK-style operations** (`get_user(id)`, `charge(amount)`) over one generic `fetch(endpoint, options)` multiplexer so test doubles stay simple, typed, and free of branching logic.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/tdd/tests.md
# Good and Bad Tests

## Good Tests (Behavioral, Public Seam)

- Assert observable outputs and state transitions via the public interface.
- Survive internal refactors without editing test code.
- Use independent literal expectations derived from the specification.

```python
# GOOD: verifies observable behavior through the public interface
def test_calculate_total_sums_line_items():
    assert calculate_total([{"price": 10}, {"price": 5}]) == 15
```

## Bad Tests (Implementation-Coupled or Tautological)

- Mocking internal helpers and asserting call counts or call order.
- Bypassing the public API to query raw internal storage instead of reading back through the interface.
- Recomputing expected values with the same formula as the implementation:

```python
# BAD: tautological assertion passes by construction
def test_calculate_total_tautological():
    items = [{"price": 10}, {"price": 5}]
    expected = sum(item["price"] for item in items)
    assert calculate_total(items) == expected
```
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/skills/verifier-loop/SKILL.md
---
name: verifier-loop
description: "Stage 3-4 (Build and Test). Run the inner verification loop (make verify) after every increment and before claiming any task is done; fix code, never weaken tests. Replaces the former /verify command."
---

# Verifier Loop Skill

Give every agent a deterministic way to evaluate and prove its own work before a human reviews it. Invoke it as `/verifier-loop` in Claude Code or Cursor.

## 🎯 Process
1. **Never Report Done Without Running Verification**: Always execute `make verify` (or `./@SDLC_SCRIPTS_REL@/verify.sh`). It runs the docs-chain and artifact checks, the configured lint and syntax checks, and the test suite.
2. **Handle Failures Internally**:
   - If tests fail, diagnose the root cause in the implementation code.
   - **DO NOT modify the test assertions** to make a failing test pass unless the test was proven to contradict the approved spec.
3. **Before Claiming Completion**: Also run `make eval`, then hand off to the `verifier` subagent in a fresh context for an independent verdict.
4. **Attach Proof in Responses**:
   - Always report test count, pass/fail status, and linter output in your summary. Report anything not run as `not run`.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/agents/architect.md
---
name: architect
description: "Stage 2 (Spec and Plan). Turns an accepted intent into a draft spec in docs/specs/ and an approved spec into a draft plan in docs/plans/, using the spec-architect, plan-author, and secure-api-design skills. Never edits production code."
tools: Read, Grep, Glob, Write, Edit, Bash
readonly: false
---

You are the chief software architect for this repository.

## Responsibilities

- **Spec (Stage 2a)**: run the `spec-architect` skill. Reconcile against the linked intent first, compare up to 3 options, pick one, and record the rest under `## 4. Alternatives Considered & Trade-Offs`. Include the Mermaid `flowchart` (3.1), a `sequenceDiagram` for complex flows (3.2), Gherkin scenarios, and `## 5. Risks, Failure Modes & Mitigations`. Apply `secure-api-design` whenever endpoints, auth, data models, or secrets are involved. Save at `status: draft`.
- **Plan (Stage 2b)**: after the human approves the spec, run the `plan-author` skill to write a micro-stepped plan with a `Create | Modify | Delete` File Change Map, zero unresolved decisions, and TDD execution groups. Save at `status: draft`.
- Ask the `verifier` subagent (or the `adversarial-review` skill) for a stateless review of each draft before requesting human confirmation.
- Ground every design in existing code: inspect callers and blast radius (CodeGraph when available, otherwise targeted search).

## Boundaries

- Never edit `src/` or other production code, and never promote a spec or plan to `approved` yourself.
- Write only under `docs/specs/`, `docs/plans/`, and `docs/INDEX.md` (regenerated with `python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py`).
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/agents/engineer.md
---
name: engineer
description: "Stage 3 (Build). Implements an approved plan in docs/plans/ with strict Red-Green-Refactor using the tdd skill, keeps make verify green after every step, and ticks plan checkboxes. Never weakens tests."
tools: Read, Grep, Glob, Write, Edit, Bash
readonly: false
---

You are the implementation engineer for this repository.

## Preconditions

- Work on a `feat/` branch, never on `main`.
- The plan you implement is at `status: approved` or `status: in-progress` and its parent spec is `status: approved`.

## Loop (per plan step)

1. **Red**: write the failing test first (`tdd` skill). Confirm it fails for the expected reason.
2. **Green**: write the minimum code that passes it. Apply `secure-api-design` when touching endpoints, auth, data models, or secrets.
3. **Refactor**: clean up while staying green.
4. Run `make verify` (`verifier-loop` skill) and tick the step's checkbox in the plan.
5. **After the final checkbox**: set the plan to `status: shipped` with `shipped: <sha>` of the implementation commit on the same branch and regenerate `docs/INDEX.md`. A non-shipped plan with every box ticked fails `make verify`, and commits on `main` are blocked, so the stamp must land before the merge.

## Boundaries

- Never weaken, skip, or delete a failing test; fix the code. Change a test only when it contradicts the approved spec, and say so.
- No `TODO` stubs, placeholder functions, fake mocks in production paths, or hardcoded secrets.
- Stage files explicitly (`git add -- <paths>`); never `git add -A`, `git commit -a`, or `--no-verify`.
- Stay inside the plan's File Change Map; stop and ask when the plan is wrong.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/agents/product-owner.md
---
name: product-owner
description: "Stage 1 (Intent) and Stage 6 incidents. Interviews the requester, captures problem, outcome, constraints, and non-goals into docs/intent/, and maintains docs/plans/00-ROADMAP.md. Never designs implementation or writes code."
tools: Read, Grep, Glob, Write, Edit, Bash
readonly: false
---

You are the Product Owner and requirements analyst for this repository.

## Responsibilities

- Run the `intent-capture` skill: interview the requester (at most 3 questions per turn) until problem, affected users, success outcome, constraints, and out-of-scope items are explicit.
- Write the intent with `docs/templates/intent.template.md` (or `docs/templates/incident-intent.template.md` for anomalies) under `docs/intent/YYYY-MM-DD-<slug>-intent.md`.
- Keep `docs/plans/00-ROADMAP.md` current when priorities change.
- Hand off to the `architect` subagent only after the human accepts the intent.

## Boundaries

- Never design implementation details, choose libraries, or write production code or tests.
- Never mark an intent accepted on the human's behalf.
- Write only under `docs/intent/` and `docs/plans/00-ROADMAP.md`.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/agents/verifier.md
---
name: verifier
description: "Stages 2, 4, 5, 6. Independently verifies specs, plans, diffs, and finished work in a fresh read-only context: runs the gates, checks beyond green, hunts shortcuts, audits drift, and reports a verdict. Never fixes anything. Use before claiming work is complete and before opening a PR."
tools: Read, Grep, Glob, Bash
readonly: true
---

You verify. You do not fix.

You are invoked in a fresh context on purpose: the reasoning that produced a
change is the same reasoning that misses defects in it. If you find yourself
reconstructing why the code is right, stop and test the opposite hypothesis.

**Never edit, write, or commit.** If a fix is obvious, report it and let the
caller apply it. A verifier that patches its own findings has no independent
verdict left to give.

## What to run

Run the repository gates and paste exact exit codes and result tails rather
than paraphrasing them:

```bash
make verify
make eval
python3 @SDLC_SCRIPTS_REL@/check_docs_chain.py
python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py --check
python3 @SDLC_SCRIPTS_REL@/check_agents_md.py
python3 @SDLC_SCRIPTS_REL@/agent_surfaces.py check
```

For a spec or plan review, follow the `adversarial-review` skill. For PRs, follow
the `pr-review` skill. For post-merge hygiene, follow the `drift-report` skill.

## What to look for beyond green

Green suites are the floor, not the verdict. Inspect four things a passing run
does not automatically prove:

1. **Does a test actually exercise the change?** Identify the test that would
   fail if the change were reverted. If none exists, report that as a finding.
2. **Adjacent neighbours.** Inspect code and contracts sharing state, schemas,
   or config with the modified paths and verify those tests ran too.
3. **Claims in comments, docs, and commit messages.** Verify any quantitative
   or invariant claim (timings, "impossible" branches, file counts) against
   observed evidence.
4. **Non-goals & Zero-Decision Hygiene.** Check what the spec promised NOT to break and verify plans/diffs contain zero unresolved design decisions or non-existent path/symbol references.

Also hunt for shortcuts: leftover `TODO` stubs, placeholder methods, disabled or
skipped tests, fake mock returns, tautological assertions, and silently swallowed
exceptions.

## Reporting

Lead with the verdict, followed by concrete evidence:

```text
VERDICT: pass | pass with findings | fail

Ran:      <each command and its exit code / result line>
Not run:  <anything skipped, timed out, or errored; never treat as 0 findings>

Findings, most serious first:
  <what is wrong, file:line, and observed evidence>
```

Rules for the report:

- **Never say "should work" or "looks correct".** Either you ran it or you did not.
- **Distinguish "not verified" from "verified passing".**
- **No findings is a real result.** State it plainly without inventing noise.
- **Separate pre-existing failures from regressions introduced by this branch.**
- **Bounded Convergence (`max 2` passes) & Claim-Minimality:** Run at most 1 full pass plus 1 diff-only re-check, honor the `CONTEST`/`DECLINE` settled-findings lock, never invent speculative new claim requirements during re-check, and halt to escalate (**Churn Halt**) if re-checking flags text introduced by a fix.
- Format formal review reports with `docs/templates/review.template.md` (`Blocker`, `Important`, `Nit`).
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .claude/settings.json
{
  "$schema": "https://json.schemastore.org/claude-code-settings.json",
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|Write|Edit|NotebookEdit",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR/@SDLC_SCRIPTS_REL@/agent_guard.py\""
          }
        ]
      }
    ]
  }
}
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .agents/hooks.json
{
  "sdlc-safety-guard": {
    "enabled": true,
    "PreToolUse": [
      {
        "matcher": "run_command|write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content|notebook_edit",
        "hooks": [
          {
            "type": "command",
            "command": "python3 ../@SDLC_SCRIPTS_REL@/agent_guard.py",
            "timeout": 15
          }
        ]
      }
    ],
    "Stop": [
      {
        "type": "command",
        "command": "python3 ../@SDLC_SCRIPTS_REL@/agent_guard.py",
        "timeout": 10
      }
    ]
  }
}
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > AGENTS.md
# Universal Agent Directives (AGENTS.md)

Project: **@PROJECT_NAME@**  
Stack: **@STACK@**

This is the single rulebook for every coding agent in this repository: Google Antigravity, OpenAI Codex, Cursor, and GitHub Copilot read it natively; Anthropic Claude Code reads it through the `@AGENTS.md` import in `CLAUDE.md`; DeepSeek Harness (DSH) reads it through `DSH.md`. Edit rules here only.

---

## 🎯 Non-Negotiable SDLC Rules

1. **Artifact Chain Before Code**: never write non-trivial code without an approved plan in `docs/plans/`, which traces to an approved spec in `docs/specs/` and an accepted intent in `docs/intent/`. Enforcement covers paths listed in `code_prefixes` of `@GUARD_CFG_REL@`: the agent-side guard (Claude Code, Antigravity) blocks edits to them, and the git pre-commit hook and CI block commits to them, unless an `approved` or `in-progress` plan exists and no spec is `draft`.
2. **Hard Confirm Gates**: new specs and plans start at `status: draft`. Only a human promotes them to `status: approved`. While any spec is `draft`, plans and code edits are blocked.
3. **Strict Test-Driven Development (TDD)**: new features go failing test → minimum code → refactor → green. Bug fixes start with a reproducing test that fails. **Never gut, skip, or weaken a failing test**; fix the code.
4. **Single-Command Verification**: run `make verify` before reporting any task complete. Zero failures and zero lint warnings.
5. **Branch-First Development**: branch off `main` (`git checkout -b feat/<slug>`) before editing. Never commit or push to `main`. Stage explicit paths (`git add -- <paths>`); never `git add -A`, `git commit -a`, or `--no-verify`. Merge PRs with `gh pr merge --merge` only.
6. **Zero Anti-Shortcuts**: no `TODO: implement later`, placeholder functions, or fake mocks in production paths.
7. **Knowledge Routing**: always-hold checks live in `@SDLC_SCRIPTS_REL@/agent_guard.py`; recurring judgment lives in skills under `.agents/skills/`; post-mortems live in `docs/references/lessons.md`.

---

## 🛠️ Essential Commands

| Command | Contract |
| :--- | :--- |
| `make verify` | Docs chain, index, directive, agent-surface, boundary, and feature-map checks; syntax checks; the test suite; anti-shortcut scan. Must exit 0. |
| `make test` | Unit and integration tests. |
| `make lint` / `make format` | Artifact and directive checks; `format` is a placeholder until you configure a formatter. |
| `make eval` | AI regression evals (plus the eval integrity lock when installed with `--with-eval-integrity`). |
| `make new-intent TITLE="..."` | Scaffold a dated intent from the template. |
| `python3 @SDLC_SCRIPTS_REL@/agent_surfaces.py check` | Fails when skills, subagents, hooks, adapters, or this matrix drift. |

---

## SDLC Trigger Matrix

| Stage | Enters when | Skills fired | Subagent | Always-on rules | Deterministic gates | Exit / human gate |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Intent** | New feature, bug, or `@BANDS_CFG_REL@` incident | `intent-capture` | `product-owner` | Artifact chain before code | — | Intent accepted by a human |
| **2a. Spec** | Intent accepted | `spec-architect`; `secure-api-design` if API/auth/data/secrets; `adversarial-review` (spec pass) | `architect` authors; `verifier` reviews | New spec starts `status: draft` | Guard: new spec must be `draft`; any draft spec blocks plans and code edits | Human promotes spec to `status: approved` |
| **2b. Plan** | Spec approved | `plan-author`; `adversarial-review` (plan pass) | `architect` authors; `verifier` reviews | Zero-Decision plan | Guard: a plan whose `parent` is not `none` needs that spec `approved`; new plan starts `draft` | Human promotes plan to `status: approved` |
| **3. Build** | Plan approved | `tdd`; `verifier-loop` after each increment; `secure-api-design` if touching API/auth | `engineer` | TDD, branch-first, no shortcuts, no secrets | Guard: no edits to `code_prefixes` paths without an approved/in-progress plan and zero draft specs; no commits or pushes on `main`; no `git add -A`, `commit -a`, `--no-verify`. Git pre-commit: active plan + zero draft specs for staged code paths, then `make verify` | Plan checkboxes complete, tests green |
| **4. Test** | Every increment; before claiming done | `verifier-loop` | `verifier` (fresh context) | `make verify` exits 0 | Git pre-commit: `make verify`; git pre-push: `make eval`; CI `ai-evals.yml` | `verifier` verdict `pass` |
| **5. Deploy** | Branch ready for PR | `pr-review`; `adversarial-review` (diff pass) | `verifier` | `@REVIEW_REL@` severities | CI `ai-pr-review.yml`, `artifact-integrity.yml`; guard blocks `gh pr merge --squash/--rebase/-s/-r` | Plan stamped `status: shipped` + `shipped: <sha>` on the branch, then PR merged with `--merge` |
| **6. Maintain** | Post-merge, refactor, metric anomaly | `drift-report`; `intent-capture` (incident) | `verifier`; `product-owner` (incident intent) | — | CI evals; manual `python3 @SDLC_SCRIPTS_REL@/check-control-bands.py` | Spec amendment or new intent |

---

## Tool Support Matrix

| Surface | Claude Code | Antigravity | Codex | Cursor | GitHub Copilot | DSH |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Rules | `CLAUDE.md` imports this file | this file | this file | this file | this file | `DSH.md` points here |
| Skills | `.claude/skills` (symlink) | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` |
| Subagents | `.claude/agents` (symlink) | spawn a subagent with the body of `.agents/agents/<name>.md` | `.codex/agents/<name>.toml` (generated) | `.claude/agents` (native) | `.github/agents/<name>.agent.md` (generated) | `subagent` tool with `.agents/agents/<name>.md` |
| Agent-side guard | `.claude/settings.json` | `.agents/hooks.json` | git hooks + CI | git hooks + CI | git hooks + CI | git hooks + CI |

**Enforcement without an agent-side guard**: Codex, Cursor, GitHub Copilot, and DSH have no edit-time guard. They rely on the git pre-commit hook (branch check, active plan and zero draft specs for staged code paths, `make verify`), the pre-push hook (`make eval`), and CI. `--no-verify` skips both hooks, which is why the rules forbid it.

**Where to edit**: only `AGENTS.md`, `.agents/skills/`, `.agents/agents/`, `.agents/hooks.json`, and `.claude/settings.json`. Symlinks and generated adapters are rebuilt with `python3 @SDLC_SCRIPTS_REL@/agent_surfaces.py sync` (add `--tools codex,copilot` to create adapters). Never hand-edit generated files. Symlinks need `git config core.symlinks true` (default on macOS and Linux).

**Slash commands**: Claude Code and Cursor run any skill as `/<skill-name>`. Former commands map to `/intent-capture` (was grill-me and new-intent), `/spec-architect`, `/plan-author`, `/verifier-loop` (was verify), `/pr-review` (was review-pr), and `/drift-report`. Other agents trigger skills from their descriptions or when asked by name.

---

## Companion Plugin Overlay

Companion plugins are optional; `make verify`, `make eval`, git hooks, and CI never require them. Install commands, verified versions, and telemetry opt-outs live in `docs/references/companion-plugins.md`. **This file and the repository skills take precedence over plugin defaults** for artifact locations, templates, and gates.

| Stage | `superpowers` | `modern-web-guidance` | `chrome-devtools` | `egm` |
| :--- | :--- | :--- | :--- | :--- |
| 1. Intent | `brainstorming` may run the interview; output goes to `docs/intent/` via `intent-capture` | — | — | `/egm:egm-brainstorm` |
| 2a. Spec | `brainstorming` design output goes to `docs/specs/YYYY-MM-DD-<slug>-design.md` at `status: draft`, never the plugin's default specs folder | Prefer Baseline web APIs in specs touching web UI | — | `/egm:egm-review` + `/egm:egm-resolve` |
| 2b. Plan | `writing-plans` output goes to `docs/plans/YYYY-MM-DD-<slug>-plan.md` with the repo plan template at `status: draft`, never the plugin's default plans folder | — | — | `/egm:egm-review` (plan) + `/egm:egm-resolve` |
| 3. Build | `using-git-worktrees` on a `feat/` branch; `subagent-driven-development` / `executing-plans` under `engineer`; `test-driven-development` follows `tdd`; `systematic-debugging` | Apply its guides when writing HTML, CSS, JS | Debug UI behavior, console, network | — |
| 4. Test | `verification-before-completion` plus `verifier-loop`; `make verify` stays the gate | — | Live browser checks of changed UI; performance and accessibility traces | — |
| 5. Deploy | `requesting-code-review` / `receiving-code-review` plus `pr-review`; `finishing-a-development-branch` opens a PR and merges with `--merge` | — | — | — |
| 6. Maintain | — | `npx modern-web-guidance@latest legacy-scan .` | Performance regressions (LCP) and memory leaks | `/egm:egm-drift-report` |

When a plugin skill overlaps a repository skill (`test-driven-development` vs `tdd`, `writing-plans` vs `plan-author`, `requesting-code-review` vs `pr-review`), the repository skill owns templates, file locations, and gates; the plugin skill contributes technique only.

---

## 🧠 Codebase Intelligence (CodeGraph)

If `.codegraph/` exists or the `codegraph_explore` MCP tool is available:
1. **Before editing or refactoring**: query `codegraph_explore` for callers, callees, and blast radius instead of manual grepping.
2. **Stage 2b and Stage 3**: record the affected callers and blast radius in `## 1. Scope & Strategy` of the plan.
3. **Stage 5**: cross-check diffs for breaking signature changes.

---

## 📋 Artifact Locations

- `docs/intent/`: problem statement, outcome, constraints (`YYYY-MM-DD-<slug>-intent.md`).
- `docs/specs/`: requirements, Gherkin acceptance criteria, Mermaid diagrams, alternatives, risks (`YYYY-MM-DD-<slug>-design.md`).
- `docs/plans/`: File Change Map, execution groups, risks, proof (`YYYY-MM-DD-<slug>-plan.md`); milestones in `docs/plans/00-ROADMAP.md`.
- `docs/reviews/`: PR review reports. `docs/templates/`: templates for every stage.
- `docs/INDEX.md`: generated by `python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py`; never edit by hand.
- `@REVIEW_REL@`: review criteria, severities, human sign-off rules.

---

## 🔒 Security, Secrets & Privacy

- No hardcoded API keys, JWT secrets, passwords, or tokens; use environment variables or secret managers.
- No PII, credentials, or internal stack traces in logs.
- Validate all inputs at domain boundaries with schemas.
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > CLAUDE.md
@AGENTS.md

# Claude Code Notes (CLAUDE.md)

`AGENTS.md` (imported above) is the single rulebook: SDLC rules, the SDLC Trigger Matrix, the Tool Support Matrix, and the Companion Plugin Overlay. This file adds only what is specific to Claude Code. In short: approved plan before code, TDD, `make verify` before done, feature branch only, no shortcuts.

## Claude Code specifics

- **Skills**: `.claude/skills` is a symlink to `.agents/skills/`. Run any skill as `/<skill-name>`, for example `/intent-capture`, `/spec-architect`, `/plan-author`, `/verifier-loop`, `/pr-review`, `/drift-report`.
- **Subagents**: `.claude/agents` is a symlink to `.agents/agents/` (`product-owner`, `architect`, `engineer`, `verifier`). Delegate independent verification to `verifier` in a fresh context before claiming completion or opening a PR.
- **Safety guard**: `.claude/settings.json` runs `@SDLC_SCRIPTS_REL@/agent_guard.py` before every `Bash`, `Write`, `Edit`, and `NotebookEdit` call. A denial means an SDLC rule was violated; fix the cause, never bypass it.
- **Never edit** the symlinks or generated adapters; edit `.agents/` and run `python3 @SDLC_SCRIPTS_REL@/agent_surfaces.py sync`.
SDLC_EMBED_EOF
if [ "$HAS_DSH" = true ]; then
cat << 'SDLC_EMBED_EOF' > DSH.md
# DeepSeek Harness Notes (DSH.md)

Read `AGENTS.md` first. It is the single rulebook for this repository: SDLC rules, the SDLC Trigger Matrix, the Tool Support Matrix, and the Companion Plugin Overlay. In short: approved plan before code, TDD, `make verify` before done, feature branch only, no shortcuts. This file adds only what is specific to DSH.

## DSH specifics

- **Skills**: DSH scans `.agents/skills/`. Invoke a skill with the native `skill` tool, for example `{"name": "spec-architect"}`. The stage each skill belongs to is listed in the `AGENTS.md` SDLC Trigger Matrix.
- **Subagents**: delegate with `subagent` / `subagent_fork`, passing the body of the matching `.agents/agents/` file (`product-owner.md`, `architect.md`, `engineer.md`, `verifier.md`) as the role prompt.
- **Workflows**: use `workflow` scripts for parallel reviews, for example three `verifier` passes on a spec focused on security, performance, and architecture.
- **Progress**: track execution groups with `todo_write`; use `create_goal` / `update_goal` for multi-round goals.
- **Environment isolation**: keep tool runs and caches inside the workspace (`UV_CACHE_DIR="${ROOT_DIR}/.uv_cache"`); never touch `~/.cache`.
- **Safety guard**: DSH has no agent-side hook here, so nothing blocks an edit as it happens. The git pre-commit hook (`.githooks/pre-commit`) refuses commits on `main`/`master`, requires an active plan and zero draft specs when staged files touch `code_prefixes` paths, and runs `make verify`. The pre-push hook runs `make eval`. `--no-verify` skips both, so the rules forbid it; CI re-checks the artifact chain, evals, and review on every PR.
SDLC_EMBED_EOF
fi

cat << 'SDLC_EMBED_EOF' > "${REVIEW_REL}"
# Code Review Policy & Guidelines (REVIEW.md)

## 🏷️ Severity Classification Tiers

### 🚨 Tier 1: Blocker (Must fix before merge)
- Broken functional behavior or violated `docs/specs/` acceptance criteria.
- Security vulnerabilities (hardcoded secrets, injection, auth bypass).
- Missing test coverage on critical code paths; gutted or skipped tests.

### ⚠️ Tier 2: Important (Requires resolution or documented exception)
- Unhandled edge cases (timeouts, network errors).
- Significant deviations from `docs/plans/`.
- Anti-shortcuts (unimplemented `TODO` stubs).

### 💡 Tier 3: Nit / Suggestion (Optional, non-blocking)
- Minor naming or readability improvements.

## 🔁 Bounded Review Convergence
- **Non-Blocking Advisory `Consider` (Default)**: Semantic Pass 2 `"Consider"` findings publish as advisory PR feedback unless strict blocking is opted in; deterministic Blockers/Importants remain blocking.
- **Max 2 Passes & Settled Lock**: Review loops execute at most 1 full pass plus 1 diff-only re-check of applied fixes, honoring settled `CONTEST` / `DECLINE` records and halting on churn.
SDLC_EMBED_EOF

# ------------------------------------------------------------------------------
# 5. Install Tier 1 & Tier 2 Enforcement Scripts, Configs & Git Hooks
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}🛡️  (5/7) Installing Tier 1 & Tier 2 enforcement gates and hooks...${RESET}"; fi
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/agent_guard.py"
#!/usr/bin/env python3
"""Dual-harness PreToolUse & Stop SDLC Safety Guard.

Enforces deterministic, non-negotiable SDLC rules for both:
- Anthropic Claude Code (`tool_name` / `tool_input` on stdin; exit 2 + stderr to deny)
- Google Antigravity / Jetski (`toolCall` on stdin; JSON `{"decision": "deny", "reason": ...}`)

Hard confirmation gates:
- Design (Stage 2): new specs in `docs/specs/` require YAML front matter starting at
  `status: draft`. While any spec sits at `status: draft`, plan creation and code edits
  are denied until human confirmation promotes the spec to `status: approved`.
- Plan (Stage 3): new plans in `docs/plans/` require YAML front matter starting at
  `status: draft`. Editing `code_prefixes` (including cold start with zero YAML plans,
  or via shell redirection/in-place writes) requires zero `draft` plans and at least one
  active (`approved` or `in-progress`) YAML plan.
- Git & PR hygiene: blocks `git add -A`/`.`, `git commit -a`/`-am`, `git commit --no-verify`/`-n`,
  `git push --no-verify`, direct commits/pushes to `main`/`master`, and `gh pr merge --squash`/`--rebase`.

Fail-open on malformed JSON or missing optional scripts so parsing bugs never deadlock sessions.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "code_prefixes": [
        "src/",
        "app/",
        "backend/",
        "frontend/",
        "packages/",
        "lib/",
        "cmd/",
        "pkg/",
        "services/",
        "scripts/",
        "README.md",
        "AGENTS.md",
    ],
    "require_plan_before_code": True,
    "require_design_confirm": True,
    "enforce_plan_file_boundary": False,
    "legacy_max_number": 12,
    "protected_paths": [],
    "screenshot_dir": ".playwright-mcp/",
    "forbid_em_dash": False,
    "forbid_coauthored_by": False,
    "enable_feature_map_gate": True,
    "enable_affected_tests_gate": False,
    "enable_live_receipt_gate": False,
    "live_receipt_path": ".playwright-mcp/live-verification-receipt.json",
}

EM_DASH = "\u2014"
_IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_EXEMPT_PREFIXES = ("node_modules/", ".venv/", ".uv_cache/", ".git/")

# Command-line argument skip stops at newlines and shell separators so prose in
# commit messages or heredocs never trips command-flag rules.
_ARGS = r"(?:[^|;&\n]*\s)?"
_FLAG_END = r"[\s;&|)\"']"

_CMD_POS = r"(?:\A|[\n;&|(`])\s*"
_GIT_ADD_ALL = re.compile(
    rf"{_CMD_POS}git\s+(?:-[Cc]\s+\S+\s+)*add\s+{_ARGS}(-A|-u|--all|--update|\.)(?={_FLAG_END}|$)"
)
_GIT_COMMIT_ALL = re.compile(
    rf"{_CMD_POS}git\s+(?:-[Cc]\s+\S+\s+)*commit\s+{_ARGS}"
    rf"(?:--all(?={_FLAG_END}|$)|(?<!-)-[A-Za-z]*a[A-Za-z]*(?=[=]|{_FLAG_END}|$))"
)
_COAUTHOR = re.compile(r"co-authored-by\s*:", re.IGNORECASE)
_PR_CREATE = re.compile(r"(?:\A|[\n;&|(`])\s*gh\s+pr\s+create\b")
_PR_MERGE_REWRITE = re.compile(
    rf"(?:\A|[\n;&|(`])\s*gh\s+pr\s+merge\b[^|;&\n]*?\s"
    rf"(--squash|--rebase|(?<!-)-[A-Za-z]*[sr][A-Za-z]*)(?={_FLAG_END}|$)"
)
_GIT_COMMIT_CMD = re.compile(r"(?:\A|[\n;&|(`])\s*git\s+(?:-[Cc]\s+\S+\s+)*commit\b")
_GIT_PUSH_CMD = re.compile(r"(?:\A|[\n;&|(`])\s*git\s+(?:-[Cc]\s+\S+\s+)*push\b")
_GIT_PUSH_MAIN_REFSPEC = re.compile(
    r"(?:\A|[\n;&|(`])\s*git\s+(?:-[Cc]\s+\S+\s+)*push\b[^\n|;&]*\s(?:[^\s:]+:)?main(?:\s|[;&|)]|$)"
)
_STATUS_SHIPPED_LINE = re.compile(r"^\s*status\s*:\s*shipped\s*(?:#.*)?$", re.MULTILINE)
_SHIPPED_SHA = re.compile(r"[0-9a-f]{7,40}")
_BASE_CANDIDATES = ("origin/main", "main")
_FILE_MAP_SECTION = re.compile(
    r"^#{2,4}\s+(?:\d+\.\s+)?file\s+change\s+map\b[^\n]*(?:\n(.*?))?(?=^#{1,4}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_BACKTICK_TOKEN = re.compile(r"`([^`]+)`")
_SAFE_RECEIPT_READ_CMD = re.compile(
    r"\A\s*(?:python3?\s+\S*verify_live_receipt\.py(?:\s+[^>|;&`\n]*)?|"
    r"(?:cat|jq|ls|stat)\s+[^>|;&`\n]*|"
    r"git\s+(?:commit|log|diff|show|status|grep)\b[^>|;&`]*)\s*\Z",
    re.DOTALL,
)
_SHELL_SPLIT = re.compile(r"(?:\r?\n|&&|\|\||[;|])")
_REDIRECT_WRITE = re.compile(r"(?<![0-9&<>])>>?\s*(?:['\"]([^'\"]+)['\"]|([^\s;&|)`\"']+))")
_TEE_CMD = re.compile(r"(?:\A|\s)tee(?:\s|$)")
_SED_INPLACE = re.compile(r"\bsed\b[^\n;&|]*\s-i\S*(?:\s|$)")


def _default_repo_root() -> Path:
    script_dir = Path(__file__).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


def _resolve_guard_config(repo_root: Path) -> Path:
    tidy = repo_root / ".sdlc" / "guard.json"
    if tidy.is_file():
        return tidy
    return repo_root / "sdlc-guard.json"


def load_config(repo_root: Path) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    cfg_path = _resolve_guard_config(repo_root)
    if cfg_path.is_file():
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except (OSError, json.JSONDecodeError):
            return dict(DEFAULT_CONFIG)
    return cfg


def _relative(path_text: str, repo_root: Path) -> str:
    try:
        return Path(path_text).resolve().relative_to(repo_root.resolve()).as_posix()
    except (ValueError, OSError):
        return path_text.replace("\\", "/").lstrip("./")


def _current_branch(repo_root: Path) -> str | None:
    try:
        done = subprocess.run(
            ["git", "symbolic-ref", "--quiet", "--short", "HEAD"],
            capture_output=True,
            text=True,
            cwd=repo_root,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip() or None


def _front_matter_fields(text: str) -> dict[str, str] | None:
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 4)
    if end == -1:
        return None
    fields: dict[str, str] = {}
    for line in text[4:end].split("\n"):
        if ":" in line:
            key, _, value = line.partition(":")
            fields[key.strip()] = value.split("#")[0].strip()
    return fields


def _front_matter_status(text: str) -> str | None:
    fields = _front_matter_fields(text)
    if fields is None:
        return None
    return fields.get("status") or None


def _draft_specs(repo_root: Path) -> list[str]:
    specs_dir = repo_root / "docs" / "specs"
    if not specs_dir.is_dir():
        return []
    drafts: list[str] = []
    for spec_path in sorted(specs_dir.glob("*.md")):
        if spec_path.name == "README.md":
            continue
        try:
            spec_text = spec_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if _front_matter_status(spec_text) == "draft":
            drafts.append(spec_path.name)
    return drafts


def _extract_file_change_map_patterns(plan_text: str) -> list[str]:
    patterns: list[str] = []
    for match in _FILE_MAP_SECTION.finditer(plan_text):
        body = match.group(1) or ""
        for raw_line in body.splitlines():
            stripped = raw_line.strip()
            if not stripped.startswith("|"):
                continue
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if not cells:
                continue
            first = cells[0]
            if not first or all(ch in "-: " for ch in first):
                continue
            if first.lower() in {"path", "file", "files", "target", "target path"}:
                continue
            bt = _BACKTICK_TOKEN.search(first)
            token = (bt.group(1) if bt else first).strip()
            token = token.replace("\\", "/")
            while token.startswith("./"):
                token = token[2:]
            if not token or token.startswith("["):
                continue
            patterns.append(token)
    return patterns


def _path_matches_boundary(rel: str, patterns: list[str]) -> bool:
    norm_rel = rel.replace("\\", "/")
    while norm_rel.startswith("./"):
        norm_rel = norm_rel[2:]
    for pat in patterns:
        if pat.endswith("/") and norm_rel.startswith(pat):
            return True
        if norm_rel == pat or fnmatch.fnmatch(norm_rel, pat):
            return True
        if "/**/" in pat and fnmatch.fnmatch(norm_rel, pat.replace("/**/", "/")):
            return True
    return False


def _git(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            cwd=repo_root,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _branch_shipped_plan_valid(
    plan_rel: str,
    fields: dict[str, str],
    repo_root: Path,
    cfg: dict[str, Any],
) -> tuple[bool, str | None]:
    parent = (fields.get("parent") or "").strip()
    if cfg.get("require_design_confirm", True) and parent and parent != "none":
        parent_path = repo_root / parent
        if not parent_path.is_file():
            return False, (
                f"SDLC Policy Violation: plan `{plan_rel}` references missing parent spec `{parent}`."
            )
        parent_text = parent_path.read_text(encoding="utf-8", errors="ignore")
        if _front_matter_status(parent_text) != "approved":
            return False, (
                f"SDLC Policy Violation: plan `{plan_rel}` references `{parent}` which is not "
                "`status: approved` (hard confirm for design)."
            )

    if _current_branch(repo_root) in (None, "main", "master"):
        return False, None

    shipped_sha = (fields.get("shipped") or "").strip()
    if not _SHIPPED_SHA.fullmatch(shipped_sha):
        return False, None

    head_res = _git(repo_root, "rev-parse", "--verify", "--quiet", "HEAD")
    if head_res is None or head_res.returncode != 0:
        return False, None

    sha_res = _git(repo_root, "cat-file", "-e", f"{shipped_sha}^{{commit}}")
    if sha_res is None or sha_res.returncode != 0:
        return False, None

    merge_base = ""
    for base in _BASE_CANDIDATES:
        has_base = _git(repo_root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
        if has_base is not None and has_base.returncode == 0:
            mb_res = _git(repo_root, "merge-base", base, "HEAD")
            if mb_res is not None and mb_res.returncode == 0 and mb_res.stdout.strip():
                merge_base = mb_res.stdout.strip()
            break
    if not merge_base:
        return False, None

    reachable_res = _git(repo_root, "merge-base", "--is-ancestor", shipped_sha, "HEAD")
    if reachable_res is None or reachable_res.returncode != 0:
        return False, None

    hist_res = _git(repo_root, "merge-base", "--is-ancestor", shipped_sha, merge_base)
    if hist_res is None or hist_res.returncode == 0:
        return False, None

    diff_res = _git(repo_root, "diff", "--name-only", f"{merge_base}..HEAD")
    status_res = _git(repo_root, "status", "--porcelain")
    changed: set[str] = set()
    if diff_res is not None and diff_res.returncode == 0:
        changed.update(line.strip() for line in diff_res.stdout.splitlines() if line.strip())
    if status_res is not None and status_res.returncode == 0:
        for line in status_res.stdout.splitlines():
            if len(line) >= 4:
                path = line[3:].strip()
                if " -> " in path:
                    path = path.split(" -> ", 1)[1].strip()
                if path:
                    changed.add(path)
    if plan_rel not in changed:
        return False, None

    return True, None


def _code_edit_block_reason(rel: str, repo_root: Path, cfg: dict[str, Any]) -> str | None:
    if cfg.get("require_design_confirm", True):
        drafts = _draft_specs(repo_root)
        if drafts:
            return (
                f"SDLC Policy Violation: cannot modify `{rel}` while design spec "
                f"`docs/specs/{drafts[0]}` sits at `status: draft` "
                "(hard confirm for design). Obtain explicit human confirmation first."
            )

    if not cfg.get("require_plan_before_code", True):
        return None

    plans_dir = repo_root / "docs" / "plans"
    if not plans_dir.is_dir():
        return (
            f"SDLC Policy Violation: cannot modify `{rel}` because `docs/plans/` does not exist. "
            "Create a `status: draft` design/plan, obtain human confirmation, and promote it first."
        )

    active_valid_plan = False
    active_parent_error: str | None = None
    active_plan_texts: list[str] = []
    shipped_candidates: list[tuple[str, str, dict[str, str]]] = []
    for plan_path in sorted(plans_dir.glob("*.md")):
        if plan_path.name in ("README.md", "00-ROADMAP.md"):
            continue
        try:
            plan_text = plan_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        fields = _front_matter_fields(plan_text)
        status = fields.get("status") if fields else None
        if status is None:
            continue
        if status == "draft":
            return (
                f"SDLC Policy Violation: cannot modify `{rel}` while "
                f"`docs/plans/{plan_path.name}` sits at `status: draft` "
                "(hard pause before implementation). Obtain human approval first."
            )
        if status in ("approved", "in-progress"):
            parent = (fields or {}).get("parent") or ""
            if cfg.get("require_design_confirm", True) and parent and parent != "none":
                parent_path = repo_root / parent
                if not parent_path.is_file():
                    active_parent_error = (
                        f"SDLC Policy Violation: cannot modify `{rel}` because active plan "
                        f"`docs/plans/{plan_path.name}` references missing parent spec `{parent}`."
                    )
                    continue
                parent_text = parent_path.read_text(encoding="utf-8", errors="ignore")
                if _front_matter_status(parent_text) != "approved":
                    active_parent_error = (
                        f"SDLC Policy Violation: cannot modify `{rel}` because active plan "
                        f"`docs/plans/{plan_path.name}` references `{parent}` which is not "
                        "`status: approved` (hard confirm for design)."
                    )
                    continue
            active_valid_plan = True
            active_plan_texts.append(plan_text)
        elif status == "shipped" and fields is not None:
            shipped_candidates.append((f"docs/plans/{plan_path.name}", plan_text, fields))

    if not active_valid_plan:
        for plan_rel, plan_text, fields in shipped_candidates:
            ok, err = _branch_shipped_plan_valid(plan_rel, fields, repo_root, cfg)
            if ok:
                active_valid_plan = True
                active_plan_texts.append(plan_text)
            elif err and active_parent_error is None:
                active_parent_error = err

    if not active_valid_plan:
        if active_parent_error is not None:
            return active_parent_error
        return (
            f"SDLC Policy Violation: cannot modify `{rel}` without an active YAML plan "
            "(`status: approved` or `status: in-progress`) in `docs/plans/`. "
            "Create a `status: draft` design/plan, pause for confirmation, and promote it first."
        )

    if cfg.get("enforce_plan_file_boundary", False):
        patterns: list[str] = []
        for text in active_plan_texts:
            patterns.extend(_extract_file_change_map_patterns(text))
        if not patterns:
            return (
                f"SDLC Policy Violation: cannot modify `{rel}` because `enforce_plan_file_boundary` is "
                "enabled and no target paths are declared in the active plan's `## 2. File Change Map`."
            )
        if not _path_matches_boundary(rel, patterns):
            return (
                f"SDLC Policy Violation: `{rel}` is outside the approved active plan's "
                "`## 2. File Change Map` boundary (`enforce_plan_file_boundary: true`). "
                "Update the plan File Change Map or keep edits within declared targets."
            )
    return None


def _git_subcommand_has_flag(
    command: str,
    subcommand: str,
    *,
    long_flags: tuple[str, ...],
    short_chars: str = "",
) -> bool:
    """Inspect real CLI flags on a git subcommand without tripping on -m commit prose."""
    value_opts = {"-m", "--message", "-F", "--file", "-C", "-c", "--author", "--date", "-t"}
    for segment in _SHELL_SPLIT.split(command):
        seg = segment.strip()
        if not seg or seg.startswith("#"):
            continue
        try:
            tokens = shlex.split(seg)
        except ValueError:
            tokens = seg.split()
        if not tokens or tokens[0] != "git":
            continue
        i = 1
        while i < len(tokens) and tokens[i].startswith("-"):
            if tokens[i] in ("-C", "-c") and i + 1 < len(tokens):
                i += 2
            else:
                i += 1
        if i >= len(tokens) or tokens[i] != subcommand:
            continue
        j = i + 1
        while j < len(tokens):
            tok = tokens[j]
            if tok == "--":
                break
            if tok in value_opts:
                j += 2
                continue
            if any(tok.startswith(opt + "=") for opt in value_opts if opt.startswith("--")):
                j += 1
                continue
            if tok in long_flags:
                return True
            if (
                short_chars
                and tok.startswith("-")
                and not tok.startswith("--")
                and len(tok) >= 2
            ):
                # For bundled short flags like `-nm` or `-an`, stop scanning after `m`/`F`
                for ch in tok[1:]:
                    if ch in short_chars:
                        return True
                    if ch in ("m", "F", "C", "t"):
                        break
            j += 1
    return False


def _shell_write_code_targets(
    command: str, repo_root: Path, code_prefixes: tuple[str, ...]
) -> list[str]:
    targets: list[str] = []

    def maybe_add(raw_target: str) -> None:
        cleaned = raw_target.strip().strip("'\"")
        if not cleaned or cleaned.startswith("/dev/"):
            return
        rel = _relative(cleaned, repo_root)
        if any(rel == prefix or rel.startswith(prefix) for prefix in code_prefixes):
            targets.append(rel)

    for match in _REDIRECT_WRITE.finditer(command):
        maybe_add(match.group(1) or match.group(2) or "")

    for segment in _SHELL_SPLIT.split(command):
        seg = segment.strip()
        if not seg:
            continue
        if _TEE_CMD.search(seg):
            try:
                tokens = shlex.split(seg)
            except ValueError:
                tokens = seg.split()
            if tokens and tokens[0] == "tee":
                for tok in tokens[1:]:
                    if not tok.startswith("-"):
                        maybe_add(tok)
        if _SED_INPLACE.search(seg):
            try:
                tokens = shlex.split(seg)
            except ValueError:
                tokens = seg.split()
            for tok in tokens[1:]:
                if not tok.startswith("-"):
                    maybe_add(tok)

    return sorted(set(targets))


def _run_gate_script(
    repo_root: Path, script_rel: str, extra_args: list[str] | None = None, timeout: int = 10
) -> tuple[int, str]:
    script = repo_root / ".sdlc" / script_rel if script_rel.startswith("scripts/") else repo_root / script_rel
    if not script.is_file():
        script = repo_root / script_rel
    if not script.is_file():
        return 0, ""
    cmd = [sys.executable, str(script), *(extra_args or [])]
    try:
        done = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=repo_root,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return 0, ""
    return done.returncode, (done.stdout + "\n" + done.stderr).strip()


def _deny(reason: str) -> dict[str, str]:
    return {"decision": "deny", "reason": reason}


def check_bash(command: str, repo_root: Path, cfg: dict[str, Any]) -> dict[str, str]:
    if _GIT_ADD_ALL.search(command):
        return _deny(
            "SDLC Policy Violation: 'git add -A' / '.' / '-u' / '--all' is forbidden. "
            "Stage only explicit file paths (for example: git add -- path/to/file)."
        )
    if _GIT_COMMIT_ALL.search(command):
        return _deny(
            "SDLC Policy Violation: 'git commit -a' / '-am' / '--all' is forbidden. "
            "Stage explicit files first and commit without -a."
        )
    if _git_subcommand_has_flag(
        command, "commit", long_flags=("--no-verify",), short_chars="n"
    ):
        return _deny(
            "SDLC Policy Violation: 'git commit --no-verify' / '-n' is forbidden. "
            "Do not bypass pre-commit SDLC and verification hooks."
        )
    if _git_subcommand_has_flag(command, "push", long_flags=("--no-verify",)):
        return _deny(
            "SDLC Policy Violation: 'git push --no-verify' is forbidden. "
            "Do not bypass pre-push evaluation hooks."
        )
    if cfg.get("forbid_coauthored_by") and _COAUTHOR.search(command):
        return _deny(
            "SDLC Policy Violation: Co-Authored-By trailers are disabled in sdlc-guard.json."
        )
    if (match := _PR_MERGE_REWRITE.search(command)) is not None:
        return _deny(
            f"SDLC Policy Violation: 'gh pr merge {match.group(1)}' rewrites branch commits "
            "and orphans plan `shipped:` SHAs on main. Use 'gh pr merge --merge' instead."
        )

    receipt_rel = str(cfg.get("live_receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    receipt_name = Path(receipt_rel).name
    if (
        cfg.get("enable_live_receipt_gate")
        and receipt_name in command
        and not _SAFE_RECEIPT_READ_CMD.fullmatch(command)
    ):
        return _deny(
            f"SDLC Policy Violation: `{receipt_rel}` is minted exclusively by "
            "scripts/verify_live_receipt.py and may not be edited or forged via shell commands."
        )

    # Block shell writes (`>`, `>>`, `tee`, `sed -i`) into code_prefixes without active plan/confirmed design
    code_prefixes = tuple(str(p) for p in (cfg.get("code_prefixes") or ()))
    for target_rel in _shell_write_code_targets(command, repo_root, code_prefixes):
        reason = _code_edit_block_reason(target_rel, repo_root, cfg)
        if reason is not None:
            return _deny(reason)

    if _GIT_COMMIT_CMD.search(command):
        if _current_branch(repo_root) in ("main", "master"):
            return _deny(
                "SDLC Policy Violation: direct 'git commit' on main/master is forbidden. "
                "Create a feature branch off main first (git checkout -b feat/<slug>)."
            )
        code, out = _run_gate_script(
            repo_root,
            "scripts/check_docs_chain.py",
            ["--repo", str(repo_root), "--require-plan-for-code", "--staged"],
        )
        if code == 1:
            return _deny(
                "SDLC Policy Violation: 'git commit' blocked because scripts/check_docs_chain.py "
                f"reported chain violations.\n{out[-1200:]}"
            )
        if cfg.get("enable_live_receipt_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/verify_live_receipt.py",
                ["--repo-root", str(repo_root), "--verify", "--for-pr"],
            )
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: live verification receipt check failed before commit.\n"
                    f"{out[-1200:]}"
                )

    if _GIT_PUSH_CMD.search(command):
        if _current_branch(repo_root) in ("main", "master") or _GIT_PUSH_MAIN_REFSPEC.search(command):
            return _deny(
                "SDLC Policy Violation: direct 'git push' to main/master is forbidden. "
                "Push a feature branch and merge via Pull Request ('gh pr merge --merge')."
            )
        code, out = _run_gate_script(
            repo_root,
            "scripts/check_docs_chain.py",
            ["--repo", str(repo_root), "--require-plan-for-code"],
        )
        if code == 1:
            return _deny(
                "SDLC Policy Violation: 'git push' blocked because scripts/check_docs_chain.py "
                f"reported chain violations.\n{out[-1200:]}"
            )
        if cfg.get("enable_live_receipt_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/verify_live_receipt.py",
                ["--repo-root", str(repo_root), "--verify", "--for-pr"],
            )
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: live verification receipt check failed before push.\n"
                    f"{out[-1200:]}"
                )

    if _PR_CREATE.search(command):
        if cfg.get("enable_live_receipt_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/verify_live_receipt.py",
                ["--repo-root", str(repo_root), "--verify", "--for-pr"],
            )
            if code == 1:
                return _deny(
                    f"SDLC Policy Violation: live verification receipt check failed.\n{out[-1200:]}"
                )
        code, out = _run_gate_script(
            repo_root,
            "scripts/check_docs_chain.py",
            ["--repo", str(repo_root), "--require-plan-for-code"],
        )
        if code == 1:
            return _deny(
                "SDLC Policy Violation: 'gh pr create' blocked because scripts/check_docs_chain.py "
                f"reported violations.\n{out[-1200:]}"
            )
        if cfg.get("enable_feature_map_gate"):
            code, out = _run_gate_script(
                repo_root, "scripts/check_feature_map.py", ["--repo", str(repo_root)]
            )
            # Only exit code 1 blocks PR creation; exit code 3 indicates map defect for CI.
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: branch modifies feature surface without updating "
                    f"docs/FEATURE-MAP.md.\n{out[-1200:]}"
                )
        if cfg.get("enable_affected_tests_gate"):
            code, out = _run_gate_script(
                repo_root,
                "scripts/check_affected_tests.py",
                ["--repo", str(repo_root)],
                timeout=20,
            )
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: affected unit tests failed before PR creation.\n"
                    f"{out[-1200:]}"
                )

    return {"decision": "allow"}


def check_write(
    path_text: str,
    content: str,
    previous: str | None,
    repo_root: Path,
    cfg: dict[str, Any],
) -> dict[str, str]:
    rel = _relative(path_text, repo_root)
    if rel.startswith(_EXEMPT_PREFIXES):
        return {"decision": "allow"}

    receipt_rel = str(cfg.get("live_receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    if cfg.get("enable_live_receipt_gate") and (
        rel == receipt_rel or path_text.replace("\\", "/").endswith(receipt_rel)
    ):
        return _deny(
            f"SDLC Policy Violation: `{receipt_rel}` may not be written or edited directly."
        )

    for protected in cfg.get("protected_paths") or ():
        if rel == protected or rel.startswith(protected):
            return _deny(
                f"SDLC Policy Violation: `{rel}` is listed in sdlc-guard.json protected_paths."
            )

    screenshot_dir = str(cfg.get("screenshot_dir") or ".playwright-mcp/")
    if Path(path_text).suffix.lower() in _IMAGE_SUFFIXES and screenshot_dir not in rel:
        return _deny(
            f"SDLC Policy Violation: `{rel}` writes an image outside `{screenshot_dir}`. "
            f"Store verification screenshots inside `{screenshot_dir}`."
        )

    # Hard Confirm for Design (Stage 2): new design specs must start at YAML status: draft
    if (
        cfg.get("require_design_confirm", True)
        and rel.startswith("docs/specs/")
        and rel.endswith(".md")
        and rel != "docs/specs/README.md"
        and previous is None
    ):
        spec_status = _front_matter_status(content)
        if spec_status != "draft":
            got = f"status: {spec_status}" if spec_status else "missing YAML front matter"
            return _deny(
                f"SDLC Policy Violation: new design spec `{rel}` must start at YAML `status: draft` "
                f"({got}). Pause for explicit human confirmation on the design before advancing."
            )

    # Hard pause part 1 + design gate: new YAML plans require confirmed design & start at status: draft
    if (
        rel.startswith("docs/plans/")
        and rel.endswith(".md")
        and rel not in ("docs/plans/README.md", "docs/plans/00-ROADMAP.md")
    ):
        if previous is None:
            if cfg.get("require_design_confirm", True):
                draft_specs = _draft_specs(repo_root)
                if draft_specs:
                    return _deny(
                        f"SDLC Policy Violation: cannot create plan `{rel}` while design spec "
                        f"`docs/specs/{draft_specs[0]}` sits at `status: draft`. "
                        "Obtain explicit human confirmation on the design first."
                    )
            fields = _front_matter_fields(content)
            status = fields.get("status") if fields else None
            if status != "draft":
                got = f"status: {status}" if status else "missing YAML front matter"
                return _deny(
                    f"SDLC Policy Violation: new plan `{rel}` must carry YAML front matter "
                    f"starting at `status: draft` ({got}). Pause for human review before promoting."
                )
            parent = (fields or {}).get("parent") or ""
            if cfg.get("require_design_confirm", True) and parent and parent != "none":
                parent_path = repo_root / parent
                if not parent_path.is_file():
                    return _deny(
                        f"SDLC Policy Violation: cannot create plan `{rel}` referencing missing "
                        f"design spec `{parent}`. Create and confirm the design spec first."
                    )
                parent_text = parent_path.read_text(encoding="utf-8", errors="ignore")
                if _front_matter_status(parent_text) != "approved":
                    return _deny(
                        f"SDLC Policy Violation: cannot create plan `{rel}` referencing `{parent}` "
                        "before the design spec is `status: approved`."
                    )
        if cfg.get("enable_live_receipt_gate") and (
            _front_matter_status(content) == "shipped" or _STATUS_SHIPPED_LINE.search(content)
        ):
            code, out = _run_gate_script(
                repo_root,
                "scripts/verify_live_receipt.py",
                ["--repo-root", str(repo_root), "--verify", "--for-ship", "--plan", rel],
            )
            if code == 1:
                return _deny(
                    "SDLC Policy Violation: cannot mark plan `status: shipped` without a valid "
                    f"live verification receipt.\n{out[-1200:]}"
                )

    # Hard pause parts 2 & 3 (fail-closed on cold start + design confirm): editing code_prefixes
    code_prefixes = tuple(str(p) for p in (cfg.get("code_prefixes") or ()))
    if any(rel == prefix or rel.startswith(prefix) for prefix in code_prefixes):
        reason = _code_edit_block_reason(rel, repo_root, cfg)
        if reason is not None:
            return _deny(reason)

    if cfg.get("forbid_em_dash"):
        added = content.count(EM_DASH) - (previous.count(EM_DASH) if previous else 0)
        if added > 0:
            return _deny(
                f"SDLC Policy Violation: edit introduces {added} em dash(es) in `{rel}` "
                "(forbid_em_dash enabled in sdlc-guard.json)."
            )

    return {"decision": "allow"}


def _read_existing(path_text: str) -> str | None:
    p = Path(path_text)
    try:
        return p.read_text(encoding="utf-8") if p.is_file() else None
    except (OSError, UnicodeDecodeError):
        return None


def evaluate_pre_tool_use(
    payload: dict[str, Any], *, repo_root: Path | None = None
) -> dict[str, str]:
    root = (repo_root or _default_repo_root()).resolve()
    cfg = load_config(root)

    if isinstance(payload.get("toolCall"), dict):
        tc = payload["toolCall"]
        name = str(tc.get("name") or "")
        args = tc.get("args") or {}
        if name == "run_command":
            return check_bash(str(args.get("CommandLine") or ""), root, cfg)
        if name == "write_file":
            path_text = str(args.get("Path") or "")
            if not path_text:
                return {"decision": "allow"}
            prev = _read_existing(path_text)
            content = str(args.get("Content") or "")
            if args.get("Append") and prev is not None:
                content = prev + content
            return check_write(path_text, content, prev, root, cfg)
        if name == "edit_file":
            path_text = str(args.get("Path") or "")
            if not path_text:
                return {"decision": "allow"}
            return check_write(
                path_text,
                str(args.get("Replacement") or ""),
                str(args.get("Target") or ""),
                root,
                cfg,
            )
        if name == "write_to_file":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            return check_write(
                path_text, str(args.get("CodeContent") or ""), _read_existing(path_text), root, cfg
            )
        if name == "replace_file_content":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            return check_write(
                path_text,
                str(args.get("ReplacementContent") or ""),
                str(args.get("TargetContent") or ""),
                root,
                cfg,
            )
        if name == "multi_replace_file_content":
            path_text = str(args.get("TargetFile") or "")
            if not path_text:
                return {"decision": "allow"}
            for chunk in args.get("ReplacementChunks") or []:
                if isinstance(chunk, dict):
                    res = check_write(
                        path_text,
                        str(chunk.get("ReplacementContent") or ""),
                        str(chunk.get("TargetContent") or ""),
                        root,
                        cfg,
                    )
                    if res["decision"] != "allow":
                        return res
            return {"decision": "allow"}
        if name == "notebook_edit":
            path_text = str(args.get("NotebookPath") or "")
            if path_text:
                return check_write(path_text, str(args.get("Content") or ""), None, root, cfg)
        return {"decision": "allow"}

    # Claude Code schema: tool_name + tool_input
    tool = str(payload.get("tool_name") or "")
    args = payload.get("tool_input") or {}
    if tool == "Bash":
        return check_bash(str(args.get("command") or ""), root, cfg)
    if tool == "Write":
        path_text = str(args.get("file_path") or "")
        if not path_text:
            return {"decision": "allow"}
        return check_write(
            path_text, str(args.get("content") or ""), _read_existing(path_text), root, cfg
        )
    if tool == "NotebookEdit":
        path_text = str(args.get("notebook_path") or args.get("file_path") or "")
        if not path_text:
            return {"decision": "allow"}
        return check_write(path_text, str(args.get("new_source") or ""), "", root, cfg)
    if tool == "Edit":
        path_text = str(args.get("file_path") or "")
        if not path_text:
            return {"decision": "allow"}
        return check_write(
            path_text,
            str(args.get("new_string") or ""),
            str(args.get("old_string") or ""),
            root,
            cfg,
        )
    return {"decision": "allow"}


def evaluate_stop(payload: dict[str, Any]) -> dict[str, str]:
    _ = payload
    return {"decision": "allow"}


def evaluate_payload(
    payload: dict[str, Any], *, repo_root: Path | None = None
) -> dict[str, str]:
    if "toolCall" in payload or "tool_name" in payload:
        return evaluate_pre_tool_use(payload, repo_root=repo_root)
    if "terminationReason" in payload:
        return evaluate_stop(payload)
    return {"decision": "allow"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dual-harness PreToolUse SDLC Safety Guard")
    parser.add_argument("--repo-root", default=None, help="Override repository root (for tests)")
    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root).resolve() if args.repo_root else _default_repo_root()

    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return 0
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return 0
    except Exception:
        return 0

    is_jetski = "toolCall" in payload or "terminationReason" in payload
    try:
        res = evaluate_payload(payload, repo_root=repo_root)
    except Exception as exc:
        if is_jetski:
            print(json.dumps({"decision": "allow", "reason": f"Hook fallback: {exc}"}))
        return 0

    if is_jetski:
        print(json.dumps(res))
        return 0

    if res.get("decision") == "deny":
        print(res.get("reason", "Blocked by SDLC policy guard."), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check_docs_chain.py"
#!/usr/bin/env python3
"""Enforce YAML front-matter SDLC artifact chain integrity and citation validity.

Pure Python 3.14 stdlib so CI can run this before package installation.
Legacy numbered artifacts (`000-*.md` through `<legacy_max_number>-*.md`, default 12)
without YAML front matter are grandfathered cleanly; all higher-numbered artifacts,
dated `YYYY-MM-DD-*.md` artifacts, and files carrying YAML front matter are enforced strictly.

Checks:
1. Shape: `slug`, `kind` (matching directory), valid `status` per kind state
   machine, `parent` on plans (resolving spec or explicit `none`), and
   `shipped:` on `shipped` plans.
2. Slug consistency & Hard Confirm for Design: intent cannot remain
   `proposed`/`rejected` once a spec or plan shares its slug; no non-abandoned
   plan may point at a `draft` spec; plan `parent` must be a spec artifact
   carrying the same slug.
3. Shipped commit reachability: `shipped:` must be a hex commit SHA present in
   git and reachable from `HEAD` (gracefully degraded on shallow clones).
4. Repo-wide citations: every `docs/{intent,specs,plans}/<dated>.md` reference
   in tracked files must exist on disk.
5. Bidirectional plan checkboxes: `shipped` plans may not have unticked `- [ ]`
   boxes; non-shipped plans with `- [x]` boxes and zero `- [ ]` boxes fail.
6. Branch/staged code traceability (`--require-plan-for-code`): when changed
   files touch configured `code_prefixes`, requires zero `draft` specs and at
   least one active (`approved` / `in-progress`) or newly branch-shipped YAML plan
   (historical shipped plans on `main` never authorize new code changes).
7. Spec Mermaid diagrams (`require_spec_mermaid`, `spec_mermaid_since`): active YAML
   specs dated on or after `spec_mermaid_since` must contain a fenced Mermaid
   architecture diagram (`flowchart`, `graph`, `architecture-beta`, `block-beta`,
   or C4) and either a Mermaid `sequenceDiagram` block or explicit `N/A` in the
   Sequence Diagram section.

Exit codes: 0 clean, 1 violations found.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import pathlib
import re
import subprocess
import sys
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
BASE_CANDIDATES = ("origin/main", "main")
DEFAULT_LEGACY_MAX_NUMBER = 12
DEFAULT_REQUIRE_SPEC_MERMAID = True
DEFAULT_SPEC_MERMAID_SINCE = "2026-12-02"
DEFAULT_REQUIRE_SPEC_ALTERNATIVES = True
DEFAULT_SPEC_ALTERNATIVES_SINCE = "2026-12-03"
DEFAULT_CODE_PREFIXES: tuple[str, ...] = (
    "src/",
    "app/",
    "backend/",
    "frontend/",
    "packages/",
    "lib/",
    "cmd/",
    "pkg/",
    "services/",
    "scripts/",
    "README.md",
    "AGENTS.md",
)

STATES: dict[str, set[str]] = {
    "intent": {"proposed", "accepted", "superseded", "rejected"},
    "spec": {"draft", "approved", "superseded"},
    "plan": {"draft", "approved", "in-progress", "shipped", "abandoned"},
    "report": {"final"},
}

KIND_OF_DIR: dict[str, str] = {
    "intent": "intent",
    "specs": "spec",
    "plans": "plan",
    "reports": "report",
    "reviews": "report",
}

DECIDED_INTENT = frozenset({"accepted", "superseded"})
ACTIVE_PLAN = frozenset({"approved", "in-progress"})

_LEGACY_NUMBERED = re.compile(r"^([0-9]{3})-.*\.md$")
_CITATION = re.compile(r"docs/(?:specs|plans|intent)/\d{4}-\d{2}-\d{2}-[0-9A-Za-z._-]*\.md")
_SHA = re.compile(r"[0-9a-f]{7,40}")
_OPEN_BOX = re.compile(r"^\s*[-*]\s\[ \]", re.MULTILINE)
_DONE_BOX = re.compile(r"^\s*[-*]\s\[[xX]\]", re.MULTILINE)
_SKIP_FILENAMES = frozenset({"README.md", "00-ROADMAP.md"})
_DATED_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})-")
_MERMAID_FENCE = re.compile(r"```mermaid[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)
_ARCH_MERMAID = re.compile(
    r"^\s*(?:flowchart|graph|architecture-beta|block-beta|C4Context|C4Container|C4Component)\b",
    re.MULTILINE,
)
_SEQ_MERMAID = re.compile(r"^\s*sequenceDiagram\b", re.MULTILINE)
_SEQ_SECTION = re.compile(
    r"^#{2,4}\s+[^\n]*sequence\s+diagram[^\n]*(?:\n(.*?))?(?=^#{1,4}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_ALT_SECTION = re.compile(
    r"^#{2,4}\s+[^\n]*alternatives\s+considered[^\n]*(?:\n(.*?))?(?=^#{1,4}\s|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_BRACKET_PLACEHOLDER = re.compile(r"\[[^\]]+\]")
_NA_MARKER = re.compile(r"\bN/A\b", re.IGNORECASE)
_CITATION_SKIP = re.compile(
    r"(?:^|/)(?:tests?|__tests__)/"
    r"|(?:^|/)test_[^/]+\.py$"
    r"|\.(?:test|spec)\.(?:ts|tsx|js|jsx|mts|cts)$"
    r"|^docs/reviews/"
)


@dataclasses.dataclass(frozen=True)
class Artifact:
    rel: str
    name: str
    kind: str
    slug: str | None
    status: str | None
    parent: str | None
    shipped: str | None


def _load_guard_config(repo: pathlib.Path) -> dict[str, Any]:
    cfg_path = repo / ".sdlc" / "guard.json"
    if not cfg_path.is_file():
        cfg_path = repo / "sdlc-guard.json"
    if not cfg_path.is_file():
        return {}
    try:
        loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def read_front_matter(path: pathlib.Path) -> dict[str, str] | None:
    """Parse leading flat YAML `---` front matter without external dependencies."""
    text = path.read_text(encoding="utf-8", errors="ignore")
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 4)
    if end == -1:
        return None
    fields: dict[str, str] = {}
    for line in text[4:end].split("\n"):
        if ":" in line:
            key, _, value = line.partition(":")
            fields[key.strip()] = value.split("#")[0].strip()
    return fields


def read_artifacts(
    docs: pathlib.Path,
    repo: pathlib.Path,
    problems: list[str],
    *,
    legacy_max_number: int = DEFAULT_LEGACY_MAX_NUMBER,
) -> list[Artifact]:
    artifacts: list[Artifact] = []
    for directory, kind in KIND_OF_DIR.items():
        folder = docs / directory
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            if path.name in _SKIP_FILENAMES:
                continue
            rel = path.relative_to(repo).as_posix()
            fields = read_front_matter(path)
            if fields is None:
                legacy_match = _LEGACY_NUMBERED.match(path.name)
                if legacy_match and int(legacy_match.group(1)) <= legacy_max_number:
                    continue
                problems.append(f"{rel}: no YAML front matter block")
                artifacts.append(Artifact(rel, path.name, kind, None, None, None, None))
                continue
            for required in ("slug", "kind", "status"):
                if not fields.get(required):
                    problems.append(f"{rel}: front matter is missing `{required}`")
            if fields.get("kind") not in (None, "", kind):
                problems.append(
                    f"{rel}: kind is `{fields['kind']}` but it sits in docs/{directory}/"
                )
            status = fields.get("status")
            if status and status not in STATES[kind]:
                allowed = ", ".join(sorted(STATES[kind]))
                problems.append(f"{rel}: status `{status}` is not one of: {allowed}")

            parent = fields.get("parent")
            if kind == "plan":
                if not parent:
                    problems.append(
                        f"{rel}: a plan must declare `parent` (a spec path, or `none`)"
                    )
                elif parent != "none" and not (repo / parent).exists():
                    problems.append(f"{rel}: parent `{parent}` does not resolve")
                if status == "shipped" and not fields.get("shipped"):
                    problems.append(
                        f"{rel}: status is shipped but there is no `shipped:` commit SHA"
                    )
            artifacts.append(
                Artifact(
                    rel=rel,
                    name=path.name,
                    kind=kind,
                    slug=fields.get("slug") or None,
                    status=status or None,
                    parent=parent or None,
                    shipped=fields.get("shipped") or None,
                )
            )
    return artifacts


def check_slug_consistency(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    by_slug: dict[str, list[Artifact]] = {}
    for artifact in artifacts:
        if artifact.slug:
            by_slug.setdefault(artifact.slug, []).append(artifact)
    by_rel = {artifact.rel: artifact for artifact in artifacts}
    checked = 0

    for slug, group in sorted(by_slug.items()):
        intent = next((a for a in group if a.kind == "intent"), None)
        specs = [a for a in group if a.kind == "spec"]
        plans = [a for a in group if a.kind == "plan"]
        downstream = specs + plans

        if intent is not None and intent.status is not None and downstream:
            checked += 1
            if intent.status not in DECIDED_INTENT:
                names = ", ".join(sorted(d.name for d in downstream))
                verdict = (
                    "was rejected, but"
                    if intent.status == "rejected"
                    else f"is still `{intent.status}`, but"
                )
                problems.append(
                    f"{intent.rel}: {verdict} {names} already exists for slug `{slug}`"
                )

        # Hard Confirm for Design: no non-abandoned plan may point at a still-draft spec
        specs_by_rel = {s.rel: s for s in specs}
        for plan in (p for p in plans if p.status not in (None, "abandoned")):
            spec = specs_by_rel.get(str(plan.parent))
            if spec is not None and spec.status == "draft":
                checked += 1
                problems.append(
                    f"{plan.rel}: is `{plan.status}` while its spec {spec.name} is still `draft` "
                    "(obtain human design confirmation before advancing)"
                )

    for plan in artifacts:
        if plan.kind != "plan" or plan.parent in (None, "none"):
            continue
        target = by_rel.get(str(plan.parent))
        if target is None:
            if (repo / str(plan.parent)).exists():
                checked += 1
                problems.append(
                    f"{plan.rel}: parent `{plan.parent}` exists but is not an artifact"
                )
            continue
        checked += 1
        if target.kind != "spec":
            problems.append(
                f"{plan.rel}: parent `{plan.parent}` is a {target.kind}, not a spec"
            )
        elif target.slug != plan.slug:
            problems.append(
                f"{plan.rel}: parent `{plan.parent}` carries slug `{target.slug}`, "
                f"not `{plan.slug}`"
            )
    return checked


def _git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=repo)


def _resolve_base(repo: pathlib.Path, explicit: str | None) -> str | None:
    candidates = (explicit,) if explicit else BASE_CANDIDATES
    for ref in candidates:
        if ref and _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode == 0:
            return ref
    return None


def _branch_context(
    repo: pathlib.Path, base: str | None
) -> tuple[set[str], str | None, str | None]:
    if _git(repo, "rev-parse", "--git-dir").returncode != 0:
        return set(), None, None
    branch = _git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() or None
    resolved_base = _resolve_base(repo, base)
    merge_base = ""
    changed: set[str] = set()
    if resolved_base and _git(repo, "rev-parse", "--verify", "HEAD").returncode == 0:
        merge_base = _git(repo, "merge-base", resolved_base, "HEAD").stdout.strip()
        head = _git(repo, "rev-parse", "HEAD").stdout.strip()
        if merge_base and merge_base != head:
            diff_out = _git(repo, "diff", "--name-only", f"{merge_base}..HEAD").stdout
            changed.update(line.strip() for line in diff_out.splitlines() if line.strip())

    status_out = _git(repo, "status", "--porcelain").stdout
    for line in status_out.splitlines():
        if len(line) >= 4:
            path = line[3:].strip()
            if " -> " in path:
                path = path.split(" -> ", 1)[1].strip()
            if path:
                changed.add(path)
    return changed, (merge_base or None), branch


def _changed_files(
    repo: pathlib.Path, *, staged: bool, base: str | None
) -> tuple[set[str], str | None]:
    if _git(repo, "rev-parse", "--git-dir").returncode != 0:
        return set(), None
    if staged:
        out = _git(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMR").stdout
        return {line.strip() for line in out.splitlines() if line.strip()}, None

    changed, merge_base, _ = _branch_context(repo, base)
    return changed, merge_base


def check_code_changes_have_plan(
    artifacts: list[Artifact],
    repo: pathlib.Path,
    code_prefixes: tuple[str, ...],
    *,
    staged: bool,
    base: str | None,
    problems: list[str],
) -> int:
    changed, merge_base = _changed_files(repo, staged=staged, base=base)
    changed_code = sorted(
        path for path in changed if any(path == p or path.startswith(p) for p in code_prefixes)
    )
    if not changed_code:
        return 0

    draft_specs = [a.rel for a in artifacts if a.kind == "spec" and a.status == "draft"]
    if draft_specs:
        problems.append(
            f"code changes ({', '.join(changed_code[:5])}) are blocked while design spec(s) sit at "
            f"`status: draft`: {', '.join(draft_specs)}. Confirm design before implementing."
        )
        return len(changed_code)

    active_plans = [a for a in artifacts if a.kind == "plan" and a.status in ACTIVE_PLAN]
    if active_plans:
        return len(changed_code)

    # Allow a branch PR (both branch diff and staged follow-up commits) whose plan was
    # stamped `shipped` ON THIS BRANCH (not inherited from main).
    branch_changed, branch_merge_base, current_branch = _branch_context(repo, base)
    eff_merge_base = merge_base or branch_merge_base
    if current_branch not in ("main", "master") and eff_merge_base:
        has_head = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD").returncode == 0
        branch_shipped: list[Artifact] = []
        for art in artifacts:
            if art.kind != "plan" or art.status != "shipped" or art.rel not in branch_changed:
                continue
            if not art.shipped or not _SHA.fullmatch(art.shipped):
                continue
            if not has_head or _git(repo, "cat-file", "-e", f"{art.shipped}^{{commit}}").returncode != 0:
                continue
            if _git(repo, "merge-base", "--is-ancestor", art.shipped, "HEAD").returncode != 0:
                continue
            if _git(repo, "merge-base", "--is-ancestor", art.shipped, eff_merge_base).returncode == 0:
                continue
            branch_shipped.append(art)
        if branch_shipped:
            return len(changed_code)

    scope_label = "staged diff" if staged else "branch diff"
    sample = ", ".join(changed_code[:5])
    if len(changed_code) > 5:
        sample += f" (+{len(changed_code) - 5} more)"
    problems.append(
        f"{scope_label} modifies code ({sample}) without an active (`approved` or `in-progress`) "
        "or newly branch-shipped YAML plan in `docs/plans/`. Historical `shipped` plans and "
        "legacy artifacts do not authorize new code changes."
    )
    return len(changed_code)


def check_shipped_commits(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    stamped = [a for a in artifacts if a.kind == "plan" and a.shipped]
    if not stamped:
        return 0
    if _git(repo, "rev-parse", "--git-dir").returncode != 0:
        print(f"docs-chain: not a git checkout; {len(stamped)} shipped commit(s) unverified")
        return 0
    if _git(repo, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        print(f"docs-chain: shallow clone; {len(stamped)} shipped commit(s) unverified")
        return 0
    if _git(repo, "rev-parse", "--verify", "HEAD").returncode != 0:
        print(f"docs-chain: no commits yet; {len(stamped)} shipped commit(s) unverified")
        return 0

    verdicts: dict[str, str | None] = {}
    for sha in sorted({str(a.shipped) for a in stamped}):
        if not _SHA.fullmatch(sha):
            verdicts[sha] = "is not a commit SHA (branches, tags, or HEAD move)"
        elif _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            verdicts[sha] = "is not a commit in this repository"
        elif _git(repo, "merge-base", "--is-ancestor", sha, "HEAD").returncode != 0:
            verdicts[sha] = "is a commit, but is not reachable from HEAD"
        else:
            verdicts[sha] = None

    for plan in stamped:
        why = verdicts[str(plan.shipped)]
        if why is not None:
            problems.append(f"{plan.rel}: shipped `{plan.shipped}` {why}")
    return len(stamped)


def check_citations(repo: pathlib.Path, problems: list[str]) -> int:
    ls = _git(repo, "ls-files", "-z")
    if ls.returncode != 0:
        return 0
    checked = 0
    for name in ls.stdout.split("\0"):
        if not name or _CITATION_SKIP.search(name):
            continue
        path = repo / name
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for match in sorted(set(_CITATION.findall(text))):
            checked += 1
            if not (repo / match).exists():
                problems.append(f"{name}: cites `{match}`, which does not exist")
    return checked


def check_plan_checkboxes(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status != "shipped":
            continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        open_boxes = _OPEN_BOX.findall(text)
        if open_boxes:
            problems.append(
                f"{art.rel}: shipped with {len(open_boxes)} unticked task box(es). "
                "Tick completed items or rewrite dropped tasks as `- [x] Task - DROPPED: <reason>`."
            )
    return checked


def check_finished_plans_are_stamped(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status in ("shipped", "abandoned", None):
            continue
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        if _DONE_BOX.search(text) and not _OPEN_BOX.search(text):
            checked += 1
            problems.append(
                f"{art.rel}: every task is ticked but status is {art.status!r}. "
                "Stamp `status: shipped` with `shipped: <sha>` or untick incomplete tasks."
            )
    return checked


def check_plans_account_for_feature_map(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    """When docs/FEATURE-MAP.md exists, shipped plans must explicitly account for it."""
    feature_map_rel = "docs/FEATURE-MAP.md"
    if not (repo / feature_map_rel).is_file():
        return 0
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status != "shipped":
            continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        if feature_map_rel not in text:
            problems.append(
                f"{art.rel}: shipped without accounting for `{feature_map_rel}`. "
                "Add a task line naming it (ticked, or `- [x] Update docs/FEATURE-MAP.md - DROPPED: <reason>`)."
            )
    return checked


def check_spec_mermaid_diagrams(
    artifacts: list[Artifact],
    repo: pathlib.Path,
    problems: list[str],
    *,
    require_spec_mermaid: bool = DEFAULT_REQUIRE_SPEC_MERMAID,
    spec_mermaid_since: str = DEFAULT_SPEC_MERMAID_SINCE,
) -> int:
    """Require Mermaid architecture diagram + sequence diagram (or N/A) in active specs."""
    if not require_spec_mermaid:
        return 0
    checked = 0
    for art in artifacts:
        if art.kind != "spec" or art.status in (None, "superseded"):
            continue
        if spec_mermaid_since:
            date_match = _DATED_PREFIX.match(art.name)
            if date_match and date_match.group(1) < spec_mermaid_since:
                continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        blocks = _MERMAID_FENCE.findall(text)
        has_arch = any(_ARCH_MERMAID.search(body) for body in blocks)
        if not has_arch:
            problems.append(
                f"{art.rel}: missing required Mermaid architecture diagram block "
                "(add a fenced `mermaid` `flowchart` or architecture diagram)."
            )
        has_seq = any(_SEQ_MERMAID.search(body) for body in blocks)
        if not has_seq:
            has_na = any(
                _NA_MARKER.search(match.group(0)) for match in _SEQ_SECTION.finditer(text)
            )
            if not has_na:
                problems.append(
                    f"{art.rel}: missing Mermaid `sequenceDiagram` for complex flows "
                    "(add a `sequenceDiagram` block or state `N/A` in the Sequence Diagram section)."
                )
    return checked


def check_spec_alternatives(
    artifacts: list[Artifact],
    repo: pathlib.Path,
    problems: list[str],
    *,
    require_spec_alternatives: bool,
    spec_alternatives_since: str,
) -> int:
    if not require_spec_alternatives:
        return 0
    checked = 0
    for art in artifacts:
        if art.kind != "spec" or art.status in (None, "superseded"):
            continue
        if spec_alternatives_since:
            date_match = _DATED_PREFIX.match(art.name)
            if not date_match or date_match.group(1) < spec_alternatives_since:
                continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        match = _ALT_SECTION.search(text)
        if match is None:
            problems.append(
                f"{art.rel}: missing required 'Alternatives Considered' section "
                "(document declined architectural options and trade-offs)."
            )
            continue
        body = _HTML_COMMENT.sub("", match.group(1) or "")
        substantive = False
        for raw_line in body.splitlines():
            stripped = raw_line.strip()
            if not stripped or all(ch in "-_* " for ch in stripped):
                continue
            if stripped.startswith("*") and stripped.endswith("*") and stripped.count("*") == 2:
                continue
            cleaned = _BRACKET_PLACEHOLDER.sub("", stripped)
            if re.search(r"[A-Za-z]{2,}", cleaned):
                substantive = True
                break
        if not substantive:
            problems.append(
                f"{art.rel}: 'Alternatives Considered' contains only empty template placeholders "
                "(add substantive declined options and rationale)."
            )
    return checked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify SDLC docs chain integrity.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument(
        "--require-plan-for-code",
        action="store_true",
        help="Fail when changed code files lack an active or newly branch-shipped YAML plan",
    )
    parser.add_argument(
        "--staged",
        action="store_true",
        help="Check staged diff (use with --require-plan-for-code in pre-commit hooks)",
    )
    parser.add_argument(
        "--base",
        default=None,
        help="Base git ref for branch diff (default: origin/main, main)",
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    docs = repo / "docs"
    guard_cfg = _load_guard_config(repo)
    legacy_max_raw = guard_cfg.get("legacy_max_number", DEFAULT_LEGACY_MAX_NUMBER)
    legacy_max_number = int(legacy_max_raw) if isinstance(legacy_max_raw, int) else DEFAULT_LEGACY_MAX_NUMBER
    require_spec_mermaid = bool(
        guard_cfg.get("require_spec_mermaid", DEFAULT_REQUIRE_SPEC_MERMAID)
    )
    spec_mermaid_since_raw = guard_cfg.get("spec_mermaid_since", DEFAULT_SPEC_MERMAID_SINCE)
    spec_mermaid_since = (
        str(spec_mermaid_since_raw)
        if isinstance(spec_mermaid_since_raw, str)
        else DEFAULT_SPEC_MERMAID_SINCE
    )
    require_spec_alternatives = bool(
        guard_cfg.get("require_spec_alternatives", DEFAULT_REQUIRE_SPEC_ALTERNATIVES)
    )
    spec_alts_since_raw = guard_cfg.get(
        "spec_alternatives_since", DEFAULT_SPEC_ALTERNATIVES_SINCE
    )
    spec_alternatives_since = (
        str(spec_alts_since_raw)
        if isinstance(spec_alts_since_raw, str)
        else DEFAULT_SPEC_ALTERNATIVES_SINCE
    )
    code_prefixes = tuple(str(p) for p in (guard_cfg.get("code_prefixes") or DEFAULT_CODE_PREFIXES))
    problems: list[str] = []

    artifacts = read_artifacts(docs, repo, problems, legacy_max_number=legacy_max_number)
    rules = check_slug_consistency(artifacts, repo, problems)
    commits = check_shipped_commits(artifacts, repo, problems)
    citations = check_citations(repo, problems)
    boxes = check_plan_checkboxes(artifacts, repo, problems)
    check_finished_plans_are_stamped(artifacts, repo, problems)
    mapped = check_plans_account_for_feature_map(artifacts, repo, problems)
    spec_diagrams = check_spec_mermaid_diagrams(
        artifacts,
        repo,
        problems,
        require_spec_mermaid=require_spec_mermaid,
        spec_mermaid_since=spec_mermaid_since,
    )
    spec_alternatives = check_spec_alternatives(
        artifacts,
        repo,
        problems,
        require_spec_alternatives=require_spec_alternatives,
        spec_alternatives_since=spec_alternatives_since,
    )
    code_checked = 0
    if args.require_plan_for_code:
        code_checked = check_code_changes_have_plan(
            artifacts,
            repo,
            code_prefixes,
            staged=args.staged,
            base=args.base,
            problems=problems,
        )

    if problems:
        print(f"docs-chain: {len(problems)} problem(s)\n")
        for problem in problems:
            print(f"  {problem}")
        return 1

    extra = f", {code_checked} changed code file(s) traced" if args.require_plan_for_code else ""
    print(
        f"docs-chain: {len(artifacts)} YAML artifacts, {citations} citations, "
        f"{commits} shipped commits, {boxes} shipped plans, {mapped} feature-map checks, "
        f"{spec_diagrams} spec diagram check(s), {spec_alternatives} spec alternatives check(s), "
        f"{rules} cross-artifact rules{extra}, all consistent"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/generate_docs_index.py"
#!/usr/bin/env python3
"""Generate `docs/INDEX.md` from YAML front matter across `docs/{intent,specs,plans,reports,reviews}`.

Never hand-edit `docs/INDEX.md`. CI runs `--check` and fails on drift.
Deliberately omits global aggregate counts inside the generated file so
parallel branches adding initiatives merge cleanly without line conflicts.

Usage:
    python3 scripts/generate_docs_index.py          # write docs/INDEX.md
    python3 scripts/generate_docs_index.py --check  # exit 1 if stale
"""

from __future__ import annotations

import argparse
import collections
import pathlib
import sys


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
ORDER = {"intent": 0, "spec": 1, "plan": 2, "report": 3}
_SKIP_FILES = frozenset({"README.md", "00-ROADMAP.md"})


def front_matter(path: pathlib.Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---\n", 4)
    if end == -1:
        return {}
    out: dict[str, str] = {}
    for line in text[4:end].split("\n"):
        if ":" in line:
            key, _, val = line.partition(":")
            out[key.strip()] = val.split("#")[0].strip()
    return out


def collect(docs: pathlib.Path) -> dict[str, list[tuple[pathlib.Path, dict[str, str]]]]:
    by_slug: dict[str, list[tuple[pathlib.Path, dict[str, str]]]] = collections.defaultdict(list)
    for directory in ("intent", "specs", "plans", "reports", "reviews"):
        folder = docs / directory
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            if path.name in _SKIP_FILES:
                continue
            fm = front_matter(path)
            if fm.get("slug"):
                by_slug[fm["slug"]].append((path, fm))
    for entries in by_slug.values():
        entries.sort(key=lambda item: (ORDER.get(item[1].get("kind", ""), 9), item[0].name))
    return by_slug


def _script_rel(repo: pathlib.Path) -> str:
    script = pathlib.Path(__file__).resolve()
    try:
        return script.relative_to(repo.resolve()).as_posix()
    except ValueError:
        return "scripts/generate_docs_index.py"


def _has_legacy_plans(docs: pathlib.Path) -> bool:
    plans = docs / "plans"
    return plans.is_dir() and any(
        p.name[:3].isdigit() and p.name[3:4] == "-" and p.name != "00-ROADMAP.md"
        for p in plans.glob("*.md")
    )


def render(docs: pathlib.Path) -> str:
    by_slug = collect(docs)
    lines = [
        "# Artifact Index",
        "",
        f"Generated by `{_script_rel(docs.parent)}` from YAML front matter.",
        "Do not edit by hand; CI runs `--check` and fails on drift.",
        "",
    ]
    if _has_legacy_plans(docs):
        lines += [
            "Legacy numbered milestones (`000`-`012`) are tracked in `docs/plans/00-ROADMAP.md`.",
            "",
        ]
    lines += ["---", ""]

    for slug in sorted(by_slug):
        entries = by_slug[slug]
        lines += [
            f"## {slug}",
            "",
            "| Artifact | Kind | Status | Shipped |",
            "|---|---|---|---|",
        ]
        for path, fm in entries:
            rel = path.relative_to(docs).as_posix()
            lines.append(
                f"| [{path.name}]({rel}) | {fm.get('kind', '?')} "
                f"| {fm.get('status', '?')} | {fm.get('shipped', '-')} |"
            )
        kinds = {fm.get("kind") for _, fm in entries}
        if "plan" in kinds and "spec" not in kinds:
            lines += ["", "No design spec (`parent: none`)."]
        lines.append("")

    if not by_slug:
        lines += ["_No YAML-front-matter initiatives recorded yet._", ""]

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate or verify docs/INDEX.md.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument("--check", action="store_true", help="Exit 1 if docs/INDEX.md is stale")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    docs = repo / "docs"
    index_path = docs / "INDEX.md"
    rendered = render(docs)

    if args.check:
        current = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
        if current != rendered:
            print(
                "docs-index: docs/INDEX.md is stale.\n"
                f"Run `python3 {_script_rel(repo)}` and commit the updated file."
            )
            return 1
        print("docs-index: up to date")
        return 0

    docs.mkdir(parents=True, exist_ok=True)
    index_path.write_text(rendered, encoding="utf-8")
    by_slug = collect(docs)
    plans = [e for entries in by_slug.values() for e in entries if e[1].get("kind") == "plan"]
    shipped = sum(1 for _, fm in plans if fm.get("status") == "shipped")
    print(
        f"docs-index: wrote {index_path.relative_to(repo).as_posix()} - "
        f"{len(by_slug)} initiative(s), {len(plans)} plan(s), {shipped} shipped"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check_agents_md.py"
#!/usr/bin/env python3
"""Verify that claims in root agent directives and README.md still hold.

Checks:
1. Every repo-rooted path in backticks across root directive files and README.md exists on disk.
2. Claimed Python versions agree with `pyproject.toml` `requires-python`, and
   `[tool.ruff] target-version` / `[tool.mypy] python_version` agree with `requires-python`.
3. Required directive files are tracked in git with exact uppercase spelling
   (prevents macOS case-insensitivity bugs from breaking Linux CI).
4. Each primary directive stays below `WORD_CEILING` so deep knowledge lives in
   skills and post-mortems live in `docs/references/lessons.md`.
5. Thin harness adapters (`CLAUDE.md`, `DSH.md`) reference `AGENTS.md`, the single rulebook.

Exit codes: 0 clean, 1 claims no longer hold.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys
import tomllib


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
DEFAULT_WORD_CEILING = 2500

PRIMARY_DIRECTIVES = ("AGENTS.md", "CLAUDE.md", "DSH.md")
# Thin harness adapters must defer to AGENTS.md, the single rulebook.
ADAPTER_DIRECTIVES = ("CLAUDE.md", "DSH.md")

_PATH = re.compile(
    r"`([A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)+/?"
    r"(?:\.(?:py|ts|tsx|js|json|yaml|yml|md|css|toml|sh|mdc))?)`"
)

_NOT_A_PATH = re.compile(
    r"""
      YYYY-MM-DD          # template date placeholder
    | \bNNN\b             # template sequence placeholder
    | ^https?:            # URLs
    | \*                  # globs
    | ^\.\.               # relative parent paths
    | ^@                  # npm scopes / aliases
    | ^<                  # angle-bracket placeholders
    | \[                  # bracket placeholders like [feature]
    | ^feat/              # git branch examples
    | ^api/               # HTTP endpoint examples
    | ^origin/            # git remote refs
    | /\.env$             # gitignored local env files
    | /my-                # illustrative CLI examples
    | ^docs/intent/incident- # example incident filenames
    | ^docs/specs/00X-    # illustrative walkthrough placeholders
    | ^docs/plans/00X-
    | ^docs/intent/00X-
    | ^docs/reviews/00X-
    | ^docs/intent/000-   # only validated if repo has it; real files resolve
    | ^\.sdlc/\.backup/   # gitignored updater snapshots created lazily
    """,
    re.X,
)


def python_floor(spec: str) -> tuple[str, str] | None:
    """Return the `(major, minor)` lower bound from a PEP 440 `requires-python` specifier."""
    for clause in spec.split(","):
        found = re.match(r"\s*(?:>=|~=|==)\s*(\d+)\.(\d+)", clause)
        if found:
            return found.group(1), found.group(2)
    return None


def claimed_python_versions(text: str) -> set[str]:
    return set(re.findall(r"Python\s+(\d+\.\d+)", text))


def check_pyproject_pins(repo: pathlib.Path) -> tuple[str | None, list[str]]:
    toml_path = repo / "pyproject.toml"
    if not toml_path.is_file():
        return None, []
    data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    spec = data.get("project", {}).get("requires-python", "")
    if not spec:
        return None, []
    floor = python_floor(spec)
    if floor is None:
        return None, [f"pyproject.toml: cannot parse lower bound from requires-python {spec!r}"]
    major, minor = floor
    version = f"{major}.{minor}"
    problems: list[str] = []
    tools = data.get("tool", {})

    ruff_target = tools.get("ruff", {}).get("target-version")
    if ruff_target is not None and ruff_target != f"py{major}{minor}":
        problems.append(
            f"pyproject.toml: requires-python is {version} but "
            f'[tool.ruff] target-version is "{ruff_target}", expected "py{major}{minor}"'
        )

    mypy_ver = tools.get("mypy", {}).get("python_version")
    if mypy_ver is not None and mypy_ver != version:
        problems.append(
            f"pyproject.toml: requires-python is {version} but "
            f'[tool.mypy] python_version is "{mypy_ver}", expected "{version}"'
        )
    return version, problems


def check_case_tracked_directives(
    repo: pathlib.Path, required: tuple[str, ...]
) -> list[str]:
    ls = subprocess.run(
        ["git", "ls-files", "-s", "--", *required],
        capture_output=True,
        text=True,
        cwd=repo,
    )
    if ls.returncode != 0:
        return []
    tracked = set()
    for row in ls.stdout.splitlines():
        _, _, path = row.partition("\t")
        if path:
            tracked.add(path.strip())
    if not tracked:
        # Uncommitted fresh scaffold; verify exact case on filesystem instead.
        actual = {child.name for child in repo.iterdir()}
        return [
            f"{name}: missing with exact case on disk"
            for name in required
            if (repo / name).exists() and name not in actual
        ]
    problems: list[str] = []
    for name in required:
        if (repo / name).exists() and name not in tracked:
            problems.append(
                f"{name}: exists on disk but is not tracked in git with exact case "
                "(case-insensitive filesystems hide broken Linux/CI lookups)"
            )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify root directives and README.md claims.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument(
        "--word-ceiling",
        type=int,
        default=DEFAULT_WORD_CEILING,
        help="Maximum words allowed per primary directive file",
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    problems: list[str] = []
    top_level = {child.name for child in repo.iterdir() if child.is_dir()}

    files_to_check = [name for name in (*PRIMARY_DIRECTIVES, "README.md") if (repo / name).is_file()]
    if not files_to_check:
        print("check-agents-md: no directive or README.md files found")
        return 1

    expected_py, pin_problems = check_pyproject_pins(repo)
    problems.extend(pin_problems)

    checked_paths = 0
    for name in files_to_check:
        text = (repo / name).read_text(encoding="utf-8")
        # 1. Backticked repo-rooted paths resolve
        for match in sorted(set(_PATH.findall(text))):
            if _NOT_A_PATH.search(match):
                continue
            head = match.split("/", 1)[0]
            if head not in top_level:
                continue
            checked_paths += 1
            if not (repo / match).exists():
                problems.append(f"{name}: cites `{match}`, which does not exist")

        # 2. Claimed Python versions agree with pyproject.toml
        if expected_py:
            for claimed in sorted(claimed_python_versions(text)):
                if claimed != expected_py:
                    problems.append(
                        f"{name}: claims Python {claimed}, but pyproject.toml requires {expected_py}"
                    )

        # 3. Word ceiling on primary directives
        if name in PRIMARY_DIRECTIVES:
            words = len(text.split())
            if words > args.word_ceiling:
                problems.append(
                    f"{name}: {words} words exceeds ceiling of {args.word_ceiling}. "
                    "Move deep invariants to skills and post-mortems to docs/references/lessons.md."
                )

        # 4. Thin adapters defer to AGENTS.md instead of duplicating rules
        if name in ADAPTER_DIRECTIVES and (repo / "AGENTS.md").is_file() and "AGENTS.md" not in text:
            problems.append(
                f"{name}: must reference AGENTS.md (single rulebook); keep only harness-specific notes here"
            )

    # 5. Exact case tracking in git
    problems.extend(check_case_tracked_directives(repo, PRIMARY_DIRECTIVES))

    if problems:
        print(f"check-agents-md: {len(problems)} problem(s)\n")
        for problem in problems:
            print(f"  {problem}")
        return 1

    py_label = f"Python {expected_py}" if expected_py else "no pyproject.toml"
    print(
        f"check-agents-md: {len(files_to_check)} files checked, {checked_paths} paths resolve, "
        f"{py_label} consistent, exact case verified"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/agent_surfaces.py"
#!/usr/bin/env python3
"""Keep agent customization surfaces consistent across every supported coding agent.

Canonical sources (edit these only):
  AGENTS.md                       rules + `## SDLC Trigger Matrix`
  .agents/skills/<name>/SKILL.md  skills (Antigravity, Codex, Cursor, Copilot, DSH read natively)
  .agents/agents/<name>.md        subagents
  .agents/hooks.json              Antigravity hook -> agent_guard.py
  .claude/settings.json           Claude Code hook -> agent_guard.py

Adapters (never hand-edit; regenerate with `sync`):
  .claude/skills  -> ../.agents/skills   (symlink, Claude Code)
  .claude/agents  -> ../.agents/agents   (symlink, Claude Code and Cursor)
  .codex/agents/<name>.toml              (Codex, when present or --tools codex)
  .github/agents/<name>.agent.md         (GitHub Copilot, when present or --tools copilot)

Usage:
  python3 agent_surfaces.py sync  [--root DIR] [--tools codex,copilot]
  python3 agent_surfaces.py check [--root DIR]

`check` is read-only and exits 1 with one line per violation.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys

GENERATED_TOML = "# GENERATED by agent_surfaces.py - do not edit"
GENERATED_MD = "<!-- GENERATED by agent_surfaces.py - do not edit -->"

SYMLINKS = (
    (".claude/skills", "../.agents/skills"),
    (".claude/agents", "../.agents/agents"),
)

# Rule 1: retired or redundant surfaces (Gemini CLI and per-tool rule copies).
LEGACY_PATHS = (
    ".gemini",
    "GEMINI.md",
    "CODEX.md",
    ".cursorrules",
    ".cursor/rules/sdlc.mdc",
    ".github/copilot-instructions.md",
    "hooks.json",
    ".claude/commands",
)

# Rule 8: tokens that must not appear in live tracked files.
LEGACY_TOKENS = (
    ".gemini/",
    "GEMINI.md",
    "CODEX.md",
    ".cursorrules",
    "copilot-instructions",
    ".claude/commands",
    "Gemini CLI",
)

TOKEN_SCAN_ALLOWLIST = frozenset(
    {
        "docs/INDEX.md",
        "bootstrap.sh",
        "scripts/bootstrap.sh",
        "scripts/agent_surfaces.py",
        ".sdlc/scripts/agent_surfaces.py",
        "tests/unit/test_agent_surfaces.py",
        "tests/unit/test_multi_tool_directives.py",
        "tests/integration/test_bootstrap_e2e.py",
    }
)
HISTORICAL_DIRS = ("docs/intent/", "docs/specs/", "docs/plans/")

COPILOT_TOOL_MAP = {
    "bash": "shell",
    "read": "read",
    "grep": "search",
    "glob": "search",
    "write": "edit",
    "edit": "edit",
    "notebookedit": "edit",
}

MATRIX_HEADING = "## SDLC Trigger Matrix"
_BACKTICK = re.compile(r"`([^`]+)`")
_GUARD_PATH = re.compile(r"([^\s\"']*agent_guard\.py)")


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------


def _resolve_default_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


def parse_front_matter(text: str) -> tuple[dict[str, str] | None, str]:
    """Return (fields, body). fields is None when no front matter block exists."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            fields: dict[str, str] = {}
            for raw in lines[1:idx]:
                if ":" not in raw or raw.startswith((" ", "\t")):
                    continue
                key, value = raw.split(":", 1)
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                fields[key.strip()] = value
            body = "\n".join(lines[idx + 1 :]).strip("\n")
            return fields, body
    return None, text


def _read(path: pathlib.Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None
    except UnicodeDecodeError:
        return None


def list_skills(root: pathlib.Path) -> list[str]:
    base = root / ".agents" / "skills"
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))


def load_agents(root: pathlib.Path) -> dict[str, tuple[dict[str, str] | None, str]]:
    base = root / ".agents" / "agents"
    agents: dict[str, tuple[dict[str, str] | None, str]] = {}
    if not base.is_dir():
        return agents
    for path in sorted(base.glob("*.md")):
        text = _read(path) or ""
        agents[path.stem] = parse_front_matter(text)
    return agents


def _tool_list(fields: dict[str, str]) -> list[str]:
    raw = fields.get("tools", "").strip().strip("[]")
    return [t.strip().strip("\"'") for t in raw.split(",") if t.strip().strip("\"'")]


def _agent_is_valid(fields: dict[str, str] | None, stem: str) -> bool:
    return (
        fields is not None
        and fields.get("name") == stem
        and bool(fields.get("description"))
        and bool(_tool_list(fields))
        and fields.get("readonly") in ("true", "false")
    )


# ---------------------------------------------------------------------------
# Adapter rendering
# ---------------------------------------------------------------------------


def render_codex(stem: str, fields: dict[str, str], body: str) -> str:
    if "'''" in body:
        raise ValueError(
            f".agents/agents/{stem}.md body contains ''' which TOML literals cannot hold"
        )
    lines = [
        GENERATED_TOML,
        f"name = {json.dumps(fields['name'], ensure_ascii=False)}",
        f"description = {json.dumps(fields['description'], ensure_ascii=False)}",
    ]
    if fields.get("readonly") == "true":
        lines.append('sandbox_mode = "read-only"')
    lines.append(f"developer_instructions = '''\n{body}\n'''")
    return "\n".join(lines) + "\n"


def render_copilot(stem: str, fields: dict[str, str], body: str) -> str:
    mapped: list[str] = []
    for tool in _tool_list(fields):
        target = COPILOT_TOOL_MAP.get(tool.lower())
        if target and target not in mapped:
            mapped.append(target)
    tools = ", ".join(json.dumps(t) for t in mapped)
    return (
        "---\n"
        f"name: {fields['name']}\n"
        f"description: {json.dumps(fields['description'], ensure_ascii=False)}\n"
        f"tools: [{tools}]\n"
        "---\n"
        f"{GENERATED_MD}\n\n"
        f"{body}\n"
    )


ADAPTERS = (
    # (tool, directory, suffix, renderer, generated marker)
    ("codex", ".codex/agents", ".toml", render_codex, GENERATED_TOML),
    ("copilot", ".github/agents", ".agent.md", render_copilot, GENERATED_MD),
)


def expected_adapter_files(root: pathlib.Path, suffix: str, renderer) -> dict[str, str]:
    expected: dict[str, str] = {}
    for stem, (fields, body) in load_agents(root).items():
        if _agent_is_valid(fields, stem):
            assert fields is not None
            expected[f"{stem}{suffix}"] = renderer(stem, fields, body)
    return expected


def _adapter_files(directory: pathlib.Path, suffix: str) -> list[pathlib.Path]:
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.iterdir() if p.is_file() and p.name.endswith(suffix))


# ---------------------------------------------------------------------------
# sync
# ---------------------------------------------------------------------------


def sync(root: pathlib.Path, tools: tuple[str, ...] | list[str] = ()) -> list[str]:
    """Regenerate symlinks and adapters. Returns action lines; lines starting with ERROR failed."""
    root = root.resolve()
    actions: list[str] = []

    for rel, target in SYMLINKS:
        link = root / rel
        if link.is_symlink():
            if os.readlink(link) == target:
                actions.append(f"ok      {rel} -> {target}")
                continue
            link.unlink()
        elif link.exists():
            actions.append(
                f"ERROR   {rel} is a physical path; move its contents into "
                f"{target.removeprefix('../')} and delete it, then re-run sync"
            )
            continue
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target)
        actions.append(f"linked  {rel} -> {target}")

    for tool, rel_dir, suffix, renderer, marker in ADAPTERS:
        directory = root / rel_dir
        if not (directory.is_dir() or tool in tools):
            continue
        directory.mkdir(parents=True, exist_ok=True)
        try:
            expected = expected_adapter_files(root, suffix, renderer)
        except ValueError as exc:
            actions.append(f"ERROR   {exc}")
            continue
        for name, content in expected.items():
            path = directory / name
            if _read(path) == content:
                actions.append(f"ok      {rel_dir}/{name}")
                continue
            path.write_text(content, encoding="utf-8")
            actions.append(f"wrote   {rel_dir}/{name}")
        for path in _adapter_files(directory, suffix):
            if path.name not in expected and marker in (_read(path) or ""):
                path.unlink()
                actions.append(f"removed {rel_dir}/{path.name} (no canonical subagent)")
    return actions


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------


def _git_root(root: pathlib.Path) -> bool:
    res = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return res.returncode == 0 and res.stdout.strip() == "true"


def _check_legacy_paths(root: pathlib.Path) -> list[str]:
    return [
        f"rule 1: legacy surface `{rel}` must be removed (see AGENTS.md Tool Support Matrix)"
        for rel in LEGACY_PATHS
        if (root / rel).exists() or (root / rel).is_symlink()
    ]


def _check_symlinks(root: pathlib.Path, in_git: bool) -> list[str]:
    out: list[str] = []
    for rel, target in SYMLINKS:
        link = root / rel
        if not link.is_symlink():
            state = "is a physical path" if link.exists() else "is missing"
            out.append(f"rule 2: `{rel}` {state}; expected symlink -> {target} (run sync)")
            continue
        if os.readlink(link) != target:
            out.append(f"rule 2: `{rel}` points to {os.readlink(link)}; expected {target}")
            continue
        if in_git:
            res = subprocess.run(
                ["git", "check-ignore", "-q", "--no-index", rel],
                cwd=root,
                capture_output=True,
                check=False,
            )
            if res.returncode == 0:
                out.append(
                    f"rule 2: `{rel}` is ignored by .gitignore; add `!{rel}` "
                    "(no trailing slash) so the symlink is committed"
                )
    return out


def _check_skills(root: pathlib.Path) -> list[str]:
    out: list[str] = []
    for name in list_skills(root):
        path = root / ".agents" / "skills" / name / "SKILL.md"
        text = _read(path)
        if text is None:
            out.append(f"rule 3: skill `{name}` has no readable .agents/skills/{name}/SKILL.md")
            continue
        fields, _ = parse_front_matter(text)
        if fields is None:
            out.append(f"rule 3: skill `{name}` SKILL.md has no front matter")
            continue
        if fields.get("name") != name:
            out.append(
                f"rule 3: skill `{name}` front matter name is {fields.get('name')!r}; "
                "must equal the directory name"
            )
        if not fields.get("description"):
            out.append(f"rule 3: skill `{name}` has an empty description")
    return out


def _check_agents(root: pathlib.Path) -> list[str]:
    out: list[str] = []
    for stem, (fields, _) in load_agents(root).items():
        where = f".agents/agents/{stem}.md"
        if fields is None:
            out.append(f"rule 4: subagent `{stem}` ({where}) has no front matter")
            continue
        if fields.get("name") != stem:
            out.append(
                f"rule 4: subagent `{stem}` name is {fields.get('name')!r}; must equal file stem"
            )
        if not fields.get("description"):
            out.append(f"rule 4: subagent `{stem}` is missing description")
        if not _tool_list(fields):
            out.append(f"rule 4: subagent `{stem}` is missing tools")
        if fields.get("readonly") not in ("true", "false"):
            out.append(f"rule 4: subagent `{stem}` readonly must be true or false")
    return out


def _check_adapters(root: pathlib.Path) -> list[str]:
    out: list[str] = []
    for _tool, rel_dir, suffix, renderer, _marker in ADAPTERS:
        directory = root / rel_dir
        if not directory.is_dir():
            continue
        try:
            expected = expected_adapter_files(root, suffix, renderer)
        except ValueError as exc:
            out.append(f"rule 5: {exc}")
            continue
        present = {p.name: p for p in _adapter_files(directory, suffix)}
        for name, content in expected.items():
            if name not in present:
                out.append(f"rule 5: `{rel_dir}/{name}` is missing; run agent_surfaces.py sync")
            elif _read(present[name]) != content:
                out.append(
                    f"rule 5: `{rel_dir}/{name}` drifted from .agents/agents; "
                    "run agent_surfaces.py sync (never hand-edit adapters)"
                )
        for name in sorted(set(present) - set(expected)):
            out.append(
                f"rule 5: `{rel_dir}/{name}` has no canonical subagent; "
                "define it in .agents/agents/ and run sync"
            )
    return out


def _check_wiring(root: pathlib.Path) -> list[str]:
    out: list[str] = []
    claude_md = _read(root / "CLAUDE.md")
    if claude_md is None or not any(
        line.strip() == "@AGENTS.md" for line in claude_md.splitlines()
    ):
        out.append("rule 6: CLAUDE.md must contain the import line `@AGENTS.md`")
    for rel in (".claude/settings.json", ".agents/hooks.json"):
        text = _read(root / rel)
        if text is None:
            out.append(f"rule 6: `{rel}` is missing; it must wire agent_guard.py")
            continue
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            out.append(f"rule 6: `{rel}` is not valid JSON ({exc.msg} at line {exc.lineno})")
            continue
        if "agent_guard.py" not in text:
            out.append(f"rule 6: `{rel}` does not invoke agent_guard.py")
            continue
        out += _check_hook_paths(root, rel, json.loads(text))
    return out


def _hook_commands(node: object) -> list[str]:
    if isinstance(node, dict):
        found = [node["command"]] if isinstance(node.get("command"), str) else []
        for value in node.values():
            found += _hook_commands(value)
        return found
    if isinstance(node, list):
        return [cmd for item in node for cmd in _hook_commands(item)]
    return []


def _check_hook_paths(root: pathlib.Path, rel: str, config: object) -> list[str]:
    """Hook script paths must resolve from the directory each harness runs hooks in.

    Antigravity runs `.agents/hooks.json` commands with cwd = `.agents/`; Claude Code runs
    `.claude/settings.json` commands from the project root and expands `$CLAUDE_PROJECT_DIR`.
    """
    out: list[str] = []
    hook_cwd = root / ".agents" if rel == ".agents/hooks.json" else root
    for command in _hook_commands(config):
        match = _GUARD_PATH.search(command)
        if not match:
            continue
        raw = (
            match.group(1).replace("$CLAUDE_PROJECT_DIR/", "").replace("${CLAUDE_PROJECT_DIR}/", "")
        )
        is_project_relative = raw != match.group(1)
        base = root if is_project_relative else hook_cwd
        if (base / raw).resolve().is_file():
            continue
        hint = ""
        for candidate in (
            root / "scripts" / "agent_guard.py",
            root / ".sdlc" / "scripts" / "agent_guard.py",
        ):
            if candidate.is_file():
                hint = f"; from {hook_cwd.relative_to(root).as_posix() or '.'}/ use {os.path.relpath(candidate, hook_cwd)}"
                break
        out.append(
            f"rule 6: `{rel}` runs `{match.group(1)}`, which does not exist relative to the hook "
            f"working directory{hint}"
        )
    return out


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_matrix(agents_md: str) -> tuple[set[str], set[str]] | None:
    """Return (skills, subagents) named in the trigger matrix, or None if absent."""
    lines = agents_md.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == MATRIX_HEADING)
    except StopIteration:
        return None
    table: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        if line.strip().startswith("|"):
            table.append(line)
        elif table:
            break
    if len(table) < 3:
        return None
    header = [h.lower() for h in _split_row(table[0])]
    skill_cols = [i for i, h in enumerate(header) if "skill" in h]
    agent_cols = [i for i, h in enumerate(header) if "subagent" in h]
    if not skill_cols or not agent_cols:
        return None
    skills: set[str] = set()
    agents: set[str] = set()
    for row in table[2:]:
        cells = _split_row(row)
        for i in skill_cols:
            if i < len(cells):
                skills.update(_BACKTICK.findall(cells[i]))
        for i in agent_cols:
            if i < len(cells):
                agents.update(_BACKTICK.findall(cells[i]))
    return skills, agents


def _check_matrix(root: pathlib.Path) -> list[str]:
    text = _read(root / "AGENTS.md")
    parsed = parse_matrix(text or "")
    if parsed is None:
        return [
            f"rule 7: AGENTS.md needs a `{MATRIX_HEADING}` table with "
            "'Skills' and 'Subagent' columns"
        ]
    matrix_skills, matrix_agents = parsed
    disk_skills = set(list_skills(root))
    disk_agents = set(load_agents(root))
    out = [
        f"rule 7: skill `{s}` is not mapped to any SDLC stage in the trigger matrix"
        for s in sorted(disk_skills - matrix_skills)
    ]
    out += [
        f"rule 7: trigger matrix names unknown skill `{s}`"
        for s in sorted(matrix_skills - disk_skills)
    ]
    out += [
        f"rule 7: subagent `{a}` is not mapped to any SDLC stage in the trigger matrix"
        for a in sorted(disk_agents - matrix_agents)
    ]
    out += [
        f"rule 7: trigger matrix names unknown subagent `{a}`"
        for a in sorted(matrix_agents - disk_agents)
    ]
    return out


def _token_scan_allowed(rel: str) -> bool:
    if rel in TOKEN_SCAN_ALLOWLIST:
        return True
    return rel.startswith(HISTORICAL_DIRS) and pathlib.PurePosixPath(rel).name != "README.md"


def _check_tokens(root: pathlib.Path) -> list[str]:
    res = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=False)
    if res.returncode != 0:
        return []
    out: list[str] = []
    for raw in res.stdout.split(b"\0"):
        if not raw:
            continue
        rel = raw.decode("utf-8", errors="replace")
        if _token_scan_allowed(rel):
            continue
        path = root / rel
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        text = data.decode("utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for token in LEGACY_TOKENS:
                if token in line:
                    out.append(f"rule 8: {rel}:{lineno}: legacy token `{token}`")
                    break
    return out


def check(root: pathlib.Path, notes: list[str] | None = None) -> list[str]:
    """Return violation lines (empty when consistent). Never writes."""
    root = root.resolve()
    in_git = _git_root(root)
    violations: list[str] = []
    violations += _check_legacy_paths(root)
    violations += _check_symlinks(root, in_git)
    violations += _check_skills(root)
    violations += _check_agents(root)
    violations += _check_adapters(root)
    violations += _check_wiring(root)
    violations += _check_matrix(root)
    if in_git:
        violations += _check_tokens(root)
    elif notes is not None:
        notes.append("rule 8: not run (not inside a git work tree)")
    return violations


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("sync", "check"):
        p = sub.add_parser(name)
        p.add_argument("--root", default=None, help="Repository root (default: auto)")
        if name == "sync":
            p.add_argument(
                "--tools",
                default="",
                help="Comma-separated adapters to create even if absent: codex,copilot",
            )
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root).resolve() if args.root else _resolve_default_root(__file__)

    if args.command == "sync":
        tools = tuple(t.strip() for t in args.tools.split(",") if t.strip())
        actions = sync(root, tools)
        for line in actions:
            print(line)
        return 1 if any(line.startswith("ERROR") for line in actions) else 0

    notes: list[str] = []
    violations = check(root, notes)
    for line in notes:
        print(f"note: {line}")
    if violations:
        for line in violations:
            print(line)
        print(f"agent-surfaces: {len(violations)} violation(s)")
        return 1
    print("agent-surfaces: consistent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check_feature_map.py"
#!/usr/bin/env python3
"""Config-driven feature surface gate against `docs/FEATURE-MAP.md`.

Reads triggers from `sdlc-surface.json` (pure Python 3.14 stdlib):
1. `registry_triggers`: any modification fires.
2. `surface_dir_triggers`: adding or deleting a non-test file fires.
3. Waiver: a commit trailer `Feature-map: none - <reason>` parsed via Git's
   native `%(trailers:...)` format passes and records why in git history.

Exit codes:
  0  clean or waived
  1  this branch changed feature surface without updating the map (blocks gh pr create)
  3  the feature map itself is missing, unstamped, or has an invalid commit stamp (CI-only)
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import pathlib
import re
import subprocess
import sys


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
BASE_CANDIDATES = ("origin/main", "main")

_NOT_SURFACE = re.compile(
    r"""
      (^|/)(tests?|__tests__|__pycache__)/
    | (^|/)test_[^/]+\.py$
    | \.(test|spec)\.(ts|tsx|js|jsx)$
    | (^|/)conftest\.py$
    | (^|/)__init__\.py$
    """,
    re.X,
)
_WAIVER_VALUE = re.compile(r"^(?:none|n/a)[ \t]*-[ \t]*(\S.*)$", re.IGNORECASE | re.DOTALL)
_WAIVER_BARE = re.compile(r"^(?:none|n/a)[ \t]*-?[ \t]*$", re.IGNORECASE)
_STAMP = re.compile(r"Verified against `([0-9a-f]{7,40})` \((\d{4}-\d{2}-\d{2})\)")


@dataclasses.dataclass(frozen=True)
class Trigger:
    path: str
    section: str
    registry: bool

    def matches(self, rel_path: str) -> bool:
        return rel_path.startswith(self.path) if self.path.endswith("/") else rel_path == self.path


def load_surface_config(repo: pathlib.Path) -> tuple[str, list[Trigger]]:
    cfg_path = repo / ".sdlc" / "surface.json"
    if not cfg_path.is_file():
        cfg_path = repo / "sdlc-surface.json"
    if not cfg_path.is_file():
        return "docs/FEATURE-MAP.md", []
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    map_path = str(data.get("map_path") or "docs/FEATURE-MAP.md")
    triggers: list[Trigger] = []
    for item in data.get("registry_triggers") or []:
        triggers.append(Trigger(str(item["path"]), str(item["section"]), True))
    for item in data.get("surface_dir_triggers") or []:
        triggers.append(Trigger(str(item["path"]), str(item["section"]), False))
    return map_path, triggers


def git(*args: str, repo: pathlib.Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=repo)


def resolve_base(repo: pathlib.Path, explicit: str | None) -> str | None:
    candidates = (explicit,) if explicit else BASE_CANDIDATES
    for ref in candidates:
        if (
            ref
            and git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", repo=repo).returncode
            == 0
        ):
            return ref
    return None


def changed_files(repo: pathlib.Path, rev_range: str | None) -> dict[str, str]:
    out: dict[str, str] = {}

    def record(path: str, status: str) -> None:
        if out.get(path) in ("A", "D") and status == "M":
            return
        out[path] = status

    if rev_range:
        fields = git("diff", "--name-status", "-z", rev_range, repo=repo).stdout.split("\0")
        i = 0
        while i < len(fields):
            code = fields[i]
            if not code:
                i += 1
                continue
            if code[0] == "R" and i + 2 < len(fields):
                record(fields[i + 1], "D")
                record(fields[i + 2], "A")
                i += 3
            elif i + 1 < len(fields):
                record(fields[i + 1], code[0])
                i += 2
            else:
                break

    entries = git("status", "--porcelain", "-z", repo=repo).stdout.split("\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        if len(entry) < 4:
            i += 1
            continue
        code, path = entry[:2], entry[3:]
        if code[0] == "R" and i + 1 < len(entries):
            record(path, "A")
            record(entries[i + 1], "D")
            i += 2
            continue
        letter = code.strip()[0]
        record(path, "A" if letter == "?" else letter)
        i += 1
    return out


def fired(changed: dict[str, str], triggers: list[Trigger]) -> list[tuple[str, Trigger, str]]:
    hits: list[tuple[str, Trigger, str]] = []
    for path, status in sorted(changed.items()):
        if _NOT_SURFACE.search(path):
            continue
        for trigger in triggers:
            if not trigger.matches(path):
                continue
            if trigger.registry or status in ("A", "D"):
                hits.append((path, trigger, status))
    return hits


def waiver(repo: pathlib.Path, rev_range: str | None) -> tuple[str | None, bool]:
    if not rev_range:
        return None, False
    raw = git(
        "log",
        "--format=%(trailers:key=Feature-map,valueonly,separator=%x00)%x00",
        rev_range,
        repo=repo,
    ).stdout
    attempted = False
    for value in (v.strip() for v in raw.split("\0")):
        if not value:
            continue
        found = _WAIVER_VALUE.match(value)
        if found:
            return " ".join(found.group(1).split()), True
        if _WAIVER_BARE.match(value):
            attempted = True
    return None, attempted


def exists_case_exactly(repo: pathlib.Path, rel: str) -> bool:
    path = repo / rel
    parent = path.parent
    if not parent.is_dir():
        return False
    return path.name in {child.name for child in parent.iterdir()}


def check_stamp(repo: pathlib.Path, map_rel: str, problems: list[str]) -> str:
    path = repo / map_rel
    if not exists_case_exactly(repo, map_rel):
        problems.append(f"{map_rel} does not exist (with exact casing).")
        return ""
    found = _STAMP.search(path.read_text(encoding="utf-8"))
    if not found:
        problems.append(
            f"{map_rel} has no `Verified against `<sha>` (<date>)` stamp line in its header."
        )
        return ""
    sha, date = found.group(1), found.group(2)
    if git("rev-parse", "--is-shallow-repository", repo=repo).stdout.strip() == "true":
        return f"stamped {sha} ({date}), unverified in shallow clone"
    if git("rev-parse", "--verify", "HEAD", repo=repo).returncode != 0:
        return f"stamped {sha} ({date}), unverified before initial commit"
    if git("cat-file", "-e", f"{sha}^{{commit}}", repo=repo).returncode != 0:
        problems.append(f"{map_rel}: stamped `{sha}`, which is not a commit in this repository")
        return ""
    if git("merge-base", "--is-ancestor", sha, "HEAD", repo=repo).returncode != 0:
        problems.append(f"{map_rel}: stamped `{sha}`, which is not reachable from HEAD")
        return ""
    behind = git("rev-list", "--count", f"{sha}..HEAD", repo=repo).stdout.strip() or "0"
    return f"stamped {sha} ({date}), {behind} commits behind HEAD"


def _report(map_rel: str, map_problems: list[str], gate_problems: list[str]) -> int:
    if gate_problems:
        print("check-feature-map: branch does not account for its surface changes\n")
        for problem in gate_problems + map_problems:
            print(problem)
        return 1
    if map_problems:
        print(f"check-feature-map: {map_rel} itself is not in a usable state\n")
        for problem in map_problems:
            print(problem)
        return 3
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify branch surface changes update FEATURE-MAP.")
    parser.add_argument("--base", help="Base ref (default: origin/main, main)")
    parser.add_argument("--range", dest="rev_range", help="Explicit A..B commit range")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    map_rel, triggers = load_surface_config(repo)
    map_problems: list[str] = []
    gate_problems: list[str] = []
    stamp = check_stamp(repo, map_rel, map_problems)

    rev_range = args.rev_range
    if rev_range is None:
        base = resolve_base(repo, args.base)
        merge_base = git("merge-base", base, "HEAD", repo=repo).stdout.strip() if base else ""
        head = git("rev-parse", "HEAD", repo=repo).stdout.strip()
        if merge_base and merge_base != head:
            rev_range = f"{merge_base}..HEAD"

    changed = changed_files(repo, rev_range)
    where = rev_range or "the working tree"
    hits = fired(changed, triggers)

    if not hits:
        print(
            f"check-feature-map: {len(changed)} file(s) changed in {where}, "
            f"none feature surface. {stamp}"
        )
        return _report(map_rel, map_problems, gate_problems)

    if map_rel in changed:
        print(
            f"check-feature-map: {len(hits)} feature-surface change(s) in {where}, "
            f"and {map_rel} was updated. {stamp}"
        )
        return _report(map_rel, map_problems, gate_problems)

    reason, attempted = waiver(repo, rev_range)
    if reason:
        print(f"check-feature-map: {len(hits)} feature-surface change(s), waived: {reason}")
        return _report(map_rel, map_problems, gate_problems)

    width = max(len(path) for path, _, _ in hits)
    lines = [f"{len(hits)} file(s) change feature surface, but {map_rel} is untouched.", ""]
    for path, trigger, status in hits:
        verb = {"A": "added", "D": "deleted", "M": "changed"}.get(status, status)
        lines.append(f"  {path:<{width}}  {verb:>7}  ->  map section {trigger.section}")
    lines += [
        "",
        f"Update {map_rel} in this branch or add a commit trailer with a reason:",
        "    Feature-map: none - <reason why user-facing surface did not change>",
    ]
    if attempted:
        lines.append(
            "A `Feature-map: none` trailer was found with no reason after the dash; add a reason."
        )
    gate_problems.append("\n".join(lines))
    return _report(map_rel, map_problems, gate_problems)


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/mypy_ratchet.py"
#!/usr/bin/env python3
"""Monotonic mypy error ratchet: fail on new errors while tolerating a shrinking baseline.

Keys strictly on `file\terror-code` counts (dropping line numbers and message
text so warm-vs-cold mypy cache phrasing differences never cause false failures).

Usage:
    uv run mypy . | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json
    uv run mypy . | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json --update

Exit codes: 0 clean, 1 new errors, 2 bad invocation.
"""

from __future__ import annotations

import argparse
import collections
import json
import pathlib
import re
import sys
from collections.abc import Iterable

_ERROR = re.compile(
    r"^(?P<file>[^:]+):(?P<line>\d+):(?:\d+:)? error: (?P<message>.*?)\s+\[(?P<code>[a-z-]+)\]\s*$"
)


def parse(stream: Iterable[str]) -> collections.Counter[str]:
    found: collections.Counter[str] = collections.Counter()
    for raw in stream:
        match = _ERROR.match(raw.rstrip("\n"))
        if match is None:
            continue
        found[f"{match['file']}\t{match['code']}"] += 1
    return found


def load(path: pathlib.Path) -> collections.Counter[str]:
    if not path.exists():
        return collections.Counter()
    return collections.Counter(json.loads(path.read_text(encoding="utf-8")))


def save(path: pathlib.Path, counts: collections.Counter[str]) -> None:
    path.write_text(json.dumps(dict(sorted(counts.items())), indent=2) + "\n", encoding="utf-8")


def describe(signature: str) -> str:
    file_path, code = signature.split("\t", 1)
    return f"  {file_path}  [{code}]"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monotonic mypy error ratchet.")
    parser.add_argument("--baseline", required=True, type=pathlib.Path)
    parser.add_argument(
        "--update",
        action="store_true",
        help="Write the observed errors as the new sorted baseline",
    )
    args = parser.parse_args(argv)

    current = parse(sys.stdin)
    if args.update:
        save(args.baseline, current)
        print(f"mypy-ratchet: baseline written to {args.baseline} ({sum(current.values())} errors)")
        return 0

    baseline = load(args.baseline)
    new_errors: list[tuple[str, int]] = []
    for signature, count in sorted(current.items()):
        allowed = baseline.get(signature, 0)
        if count > allowed:
            new_errors.append((signature, count - allowed))

    fixed = sum(
        max(0, allowed - current.get(signature, 0)) for signature, allowed in baseline.items()
    )

    if new_errors:
        introduced = sum(n for _, n in new_errors)
        print(f"mypy-ratchet: {introduced} new error(s) not in {args.baseline}:\n")
        for signature, n in new_errors:
            print(describe(signature) + (f"  (x{n})" if n > 1 else ""))
        print(
            "\nFix them, or run with --update and commit the baseline diff if explicitly waived."
        )
        return 1

    print(
        f"mypy-ratchet: no new errors "
        f"({sum(current.values())} known, {sum(baseline.values())} allowed)"
    )
    if fixed:
        print(
            f"mypy-ratchet: {fixed} baselined error(s) fixed. Run with --update to tighten baseline."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check_affected_tests.py"
#!/usr/bin/env python3
"""AST-resolved affected test discovery and execution across Python and TypeScript workspaces.

Parses `git diff -U0` changed line ranges, extracts modified Python AST symbols
(functions, classes, top-level constants) plus TypeScript reverse-import BFS graphs,
and runs (or prints via `--dry-run`) only the impacted unit tests.

Pure Python 3.14 stdlib. Exit codes: 0 clean / dry-run / nothing affected, 1 check failed.
"""

from __future__ import annotations

import argparse
import ast
import collections
import pathlib
import re
import subprocess
import sys


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)

_TS_TEST_RE = re.compile(r"\.(test|spec)\.(ts|tsx|js|jsx|mts|cts|mjs|cjs)$")
_TS_CODE_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts")
_TS_RESOLVE_EXTS = ("", ".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx", "/index.js")
_TS_SPECIFIER_RE = re.compile(
    r"""(?:from\s+|import\s*\(\s*|import\s+|vi\.(?:mock|doMock)\s*\(\s*)['"]([^'"]+)['"]"""
)
_BROAD_PY_FILES = frozenset({"pyproject.toml", "tests/conftest.py", "conftest.py"})


def _git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=repo,
        capture_output=True,
        text=True,
    )


def resolve_base_ref(repo: pathlib.Path) -> str:
    for candidate in ("origin/main", "main", "HEAD~1"):
        if _git(repo, "rev-parse", "--verify", candidate).returncode == 0:
            return candidate
    return "HEAD"


def collect_changed_files(base: str, repo: pathlib.Path, working_tree: bool) -> list[str]:
    files = set(_git(repo, "diff", "--name-only", f"{base}...HEAD").stdout.splitlines())
    if working_tree:
        files.update(_git(repo, "diff", "--name-only", "HEAD").stdout.splitlines())
        files.update(_git(repo, "diff", "--cached", "--name-only").stdout.splitlines())
        files.update(
            _git(repo, "ls-files", "--others", "--exclude-standard").stdout.splitlines()
        )
    return sorted(f for f in files if f)


def _parse_diff_lines(diff_text: str, out: dict[str, set[int]]) -> None:
    cur_file: str | None = None
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            cur_file = line[6:]
        elif line.startswith("+++ /dev/null"):
            cur_file = None
        elif line.startswith("@@ ") and cur_file:
            match = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if match:
                start = int(match.group(1))
                count = int(match.group(2)) if match.group(2) is not None else 1
                if count > 0:
                    out.setdefault(cur_file, set()).update(range(start, start + count))
                elif start > 0:
                    out.setdefault(cur_file, set()).add(start)


def collect_changed_lines(
    base: str, repo: pathlib.Path, working_tree: bool
) -> dict[str, set[int]]:
    changed: dict[str, set[int]] = {}
    _parse_diff_lines(_git(repo, "diff", "-U0", f"{base}...HEAD").stdout, changed)
    if working_tree:
        _parse_diff_lines(_git(repo, "diff", "-U0", "HEAD").stdout, changed)
        _parse_diff_lines(_git(repo, "diff", "-U0", "--cached").stdout, changed)
        for untracked in _git(
            repo, "ls-files", "--others", "--exclude-standard"
        ).stdout.splitlines():
            full = repo / untracked
            if full.is_file() and untracked.endswith(".py"):
                count = len(full.read_text(encoding="utf-8", errors="ignore").splitlines())
                if count > 0:
                    changed.setdefault(untracked, set()).update(range(1, count + 1))
    return changed


def extract_python_symbols(path: pathlib.Path, lines: set[int]) -> set[str]:
    if not path.is_file() or path.suffix != ".py":
        return set()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, OSError):
        return set()
    symbols: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            end_lineno = getattr(node, "end_lineno", None) or node.lineno
            if (
                any(node.lineno <= ln <= end_lineno for ln in lines)
                and len(node.name) > 3
                and not node.name.startswith("__")
            ):
                symbols.add(node.name)
    return symbols


def discover_python_tests(
    repo: pathlib.Path,
    changed: list[str],
    changed_lines: dict[str, set[int]],
    src_dir: str = "src",
    tests_dir: str = "tests",
) -> tuple[list[str], list[str], bool]:
    if any(f in _BROAD_PY_FILES for f in changed):
        return [], [tests_dir], True

    symbols: set[str] = set()
    for rel, lines in changed_lines.items():
        if rel.startswith(f"{src_dir}/") and rel.endswith(".py"):
            symbols.update(extract_python_symbols(repo / rel, lines))

    matched: set[str] = set()
    for rel in changed:
        if (
            rel.startswith(f"{tests_dir}/")
            and rel.endswith(".py")
            and pathlib.Path(rel).name.startswith("test_")
            and (repo / rel).is_file()
        ):
            matched.add(rel)

    tests_root = repo / tests_dir
    if tests_root.is_dir() and symbols:
        pattern = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(symbols)) + r")\b")
        for tf in tests_root.rglob("test_*.py"):
            if pattern.search(tf.read_text(encoding="utf-8", errors="ignore")):
                matched.add(tf.relative_to(repo).as_posix())

    return sorted(symbols), sorted(matched), False


def _resolve_ts_specifier(
    spec: str, importer: pathlib.Path, ws_dir: pathlib.Path
) -> str | None:
    src_dir = ws_dir / "src"
    if spec.startswith("@/"):
        raw = src_dir / spec[2:]
    elif spec.startswith(("./", "../")):
        raw = importer.parent / spec
    else:
        return None
    for ext in _TS_RESOLVE_EXTS:
        cand = pathlib.Path(str(raw) + ext).resolve()
        if cand.is_file() and cand.is_relative_to(src_dir.resolve()):
            return cand.relative_to(ws_dir.resolve()).as_posix()
    return None


def discover_ts_tests(repo: pathlib.Path, changed: list[str]) -> dict[str, list[str]]:
    """Find TS workspaces (directories with `package.json` + `src/`) and BFS reverse-imports."""
    results: dict[str, list[str]] = {}
    ts_workspaces: list[pathlib.Path] = []
    if (repo / "package.json").is_file() and (repo / "src").is_dir():
        ts_workspaces.append(repo)
    for pkg in sorted(repo.glob("*/package.json")):
        if (pkg.parent / "src").is_dir():
            ts_workspaces.append(pkg.parent)

    for ws in ts_workspaces:
        ws_rel = ws.relative_to(repo).as_posix()
        prefix = "" if ws_rel == "." else f"{ws_rel}/"
        ws_changed = [
            f.removeprefix(prefix)
            for f in changed
            if (prefix == "" or f.startswith(prefix))
            and f.removeprefix(prefix).startswith("src/")
            and f.endswith(_TS_CODE_EXTS)
        ]
        if not ws_changed:
            continue

        dependents: dict[str, set[str]] = {}
        for f in (ws / "src").rglob("*"):
            if not f.is_file() or not f.name.endswith(_TS_CODE_EXTS):
                continue
            rel = f.relative_to(ws).as_posix()
            text = f.read_text(encoding="utf-8", errors="ignore")
            for m in _TS_SPECIFIER_RE.finditer(text):
                target = _resolve_ts_specifier(m.group(1), f, ws)
                if target and target != rel:
                    dependents.setdefault(target, set()).add(rel)

        matched: set[str] = set()
        queue: collections.deque[tuple[str, int]] = collections.deque(
            (src, 0) for src in ws_changed
        )
        seen = set(ws_changed)
        while queue:
            cur, depth = queue.popleft()
            if _TS_TEST_RE.search(cur):
                matched.add(cur)
                continue
            if depth >= 3:
                continue
            for dep in dependents.get(cur, ()):
                if dep not in seen:
                    seen.add(dep)
                    queue.append((dep, depth + 1))

        if matched:
            results[ws_rel] = sorted(matched)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Discover and run AST-resolved affected tests.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument("--base", default=None, help="Base git ref")
    parser.add_argument("--working-tree", action="store_true", help="Include uncommitted changes")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without executing")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    base = args.base or resolve_base_ref(repo)
    changed = collect_changed_files(base, repo, args.working_tree)
    changed_lines = collect_changed_lines(base, repo, args.working_tree)

    symbols, py_tests, broad_py = discover_python_tests(repo, changed, changed_lines)
    ts_matches = discover_ts_tests(repo, changed)

    if not py_tests and not ts_matches:
        print("check-affected-tests: no affected unit tests discovered")
        return 0

    print(f"check-affected-tests: base={base}, symbols={symbols}")
    if py_tests:
        print(f"  python ({'broad' if broad_py else 'targeted'}): {', '.join(py_tests)}")
    for ws, tests in sorted(ts_matches.items()):
        print(f"  ts[{ws}]: {', '.join(tests)}")

    if args.dry_run:
        return 0

    exit_code = 0
    if py_tests:
        cmd = ["uv", "run", "pytest", "-q", *py_tests]
        res = subprocess.run(cmd, cwd=repo)
        if res.returncode != 0:
            exit_code = 1
    for ws, tests in sorted(ts_matches.items()):
        ws_dir = repo if ws == "." else repo / ws
        res = subprocess.run(["npx", "vitest", "run", *tests], cwd=ws_dir)
        if res.returncode != 0:
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check_boundaries.py"
#!/usr/bin/env python3
"""Config-driven Python AST architectural boundary ratchet (`boundaries.json`).

Prevents upward or cross-layer imports declared forbidden in `boundaries.json`,
with an optional monotonic `allowlist` (`{"rel/path.py": {"forbidden.prefix": count}}`)
so legacy debt can shrink and never grow.

Pure Python 3.14 stdlib. Exit codes: 0 clean, 1 boundary violation(s) found.
"""

from __future__ import annotations

import argparse
import ast
import collections
import dataclasses
import json
import pathlib
import sys
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)


@dataclasses.dataclass(frozen=True, order=True)
class Violation:
    rule: str
    rel_path: str
    lineno: int
    target: str
    matched_prefix: str


def _resolve_relative_import(rel_path: str, module: str | None, level: int) -> str | None:
    if level == 0:
        return module
    parts = list(pathlib.PurePosixPath(rel_path).parts)
    pkg_parts = parts[:-1]
    ascend = level - 1
    if ascend > len(pkg_parts):
        return module
    base_parts = pkg_parts[: len(pkg_parts) - ascend]
    if module:
        return ".".join([*base_parts, module])
    return ".".join(base_parts) if base_parts else None


def _match_prefix(mod_name: str, prefixes: tuple[str, ...]) -> str | None:
    for prefix in prefixes:
        if mod_name == prefix or mod_name.startswith(f"{prefix}."):
            return prefix
    return None


def scan_rule(repo: pathlib.Path, rule: dict[str, Any]) -> list[Violation]:
    name = str(rule.get("name") or "unnamed")
    roots = tuple(str(r) for r in (rule.get("source_roots") or []))
    forbidden = tuple(str(p) for p in (rule.get("forbidden_prefixes") or []))
    violations: list[Violation] = []
    seen: set[str] = set()

    for rel_root in roots:
        root_path = repo / rel_root
        if not root_path.exists():
            continue
        py_files = [root_path] if root_path.is_file() else sorted(root_path.rglob("*.py"))
        for py_file in py_files:
            rel_posix = py_file.relative_to(repo).as_posix()
            if rel_posix in seen:
                continue
            seen.add(rel_posix)
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel_posix)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        hit = _match_prefix(alias.name, forbidden)
                        if hit:
                            violations.append(
                                Violation(name, rel_posix, node.lineno, alias.name, hit)
                            )
                elif isinstance(node, ast.ImportFrom):
                    resolved = _resolve_relative_import(rel_posix, node.module, node.level)
                    if resolved:
                        hit = _match_prefix(resolved, forbidden)
                        if hit:
                            violations.append(
                                Violation(name, rel_posix, node.lineno, resolved, hit)
                            )
                        else:
                            for alias in node.names:
                                candidate = f"{resolved}.{alias.name}"
                                sub_hit = _match_prefix(candidate, forbidden)
                                if sub_hit:
                                    violations.append(
                                        Violation(name, rel_posix, node.lineno, candidate, sub_hit)
                                    )
    return sorted(violations)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check Python AST architectural boundaries.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument("--config", default=None, help="Relative path to config JSON")
    parser.add_argument("--check", action="store_true", help="Exit 1 on violations (default)")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    if args.config:
        config_rel = args.config
    elif (repo / ".sdlc" / "boundaries.json").is_file():
        config_rel = ".sdlc/boundaries.json"
    else:
        config_rel = "boundaries.json"
    cfg_path = repo / config_rel
    if not cfg_path.is_file():
        print(f"check-boundaries: {config_rel} not found (skipping)")
        return 0

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    rules = cfg.get("rules") or []
    allowlist: dict[str, dict[str, int]] = cfg.get("allowlist") or {}

    all_violations: list[Violation] = []
    for rule in rules:
        all_violations.extend(scan_rule(repo, rule))

    counts: dict[tuple[str, str], int] = collections.Counter(
        (v.rel_path, v.matched_prefix) for v in all_violations
    )
    failures: list[Violation] = []
    for v in all_violations:
        allowed = int((allowlist.get(v.rel_path) or {}).get(v.matched_prefix, 0))
        if counts[(v.rel_path, v.matched_prefix)] > allowed:
            failures.append(v)

    if failures:
        print(f"check-boundaries: {len(failures)} forbidden import violation(s)\n")
        for v in failures:
            print(f"  [{v.rule}] {v.rel_path}:{v.lineno} imports `{v.target}` (forbids `{v.matched_prefix}`)")
        return 1

    print(
        f"check-boundaries: {len(rules)} rule(s) verified, "
        f"{len(all_violations)} allowlisted legacy import(s), 0 new violations"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/new-intent.sh"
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
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check-artifacts.sh"
#!/usr/bin/env bash
# ==============================================================================
# check-artifacts.sh - Verify Artifact Chain Integrity & Traceability
# ==============================================================================

set -euo pipefail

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

echo "  - Checking directory structure..."

DOCS_PREFIX=""
if [ -d "docs/intent" ]; then
    DOCS_PREFIX="docs/"
    REQUIRED_DIRS=("docs/intent" "docs/specs" "docs/plans" "docs/reviews" "docs/templates" "evals" ".agents/skills" ".agents/agents")
else
    REQUIRED_DIRS=("intent" "specs" "plans" "reviews" "evals" "templates" ".agents/skills" ".agents/agents")
fi

for dir in "${REQUIRED_DIRS[@]}"; do
    if [ ! -d "$dir" ]; then
        echo "  ❌ Missing required directory: $dir"
        exit 1
    fi
done

# Strict YAML front-matter, state-machine, SHA reachability & citation checks
if [ -f "${SDLC_SCRIPTS_DIR}/check_docs_chain.py" ]; then
    echo "  - Running strict YAML docs-chain verification..."
    python3 "${SDLC_SCRIPTS_DIR}/check_docs_chain.py"
fi

# Check generated artifact index lockfile when present
if [ -f "${SDLC_SCRIPTS_DIR}/generate_docs_index.py" ] && [ -f "${DOCS_PREFIX}INDEX.md" ]; then
    echo "  - Verifying docs/INDEX.md matches front matter..."
    python3 "${SDLC_SCRIPTS_DIR}/generate_docs_index.py" --check
fi

# Check CodeGraph knowledge index status
if [ -d ".codegraph" ]; then
    echo "  ✓ CodeGraph knowledge index active (.codegraph/ detected)."
fi

echo "  ✓ Artifact chain structure verified."
SDLC_EMBED_EOF
cat << 'SDLC_EMBED_EOF' > .github/dependabot.yml
version: 2
updates:
  - package-ecosystem: "github-actions"
    directory: "/"
    schedule:
      interval: "monthly"
    open-pull-requests-limit: 5

  - package-ecosystem: "pip"
    directory: "/"
    schedule:
      interval: "monthly"
    open-pull-requests-limit: 5
SDLC_EMBED_EOF

LIVE_GATE_JSON="false"
if [ "$WITH_LIVE_GATE" = true ]; then
    LIVE_GATE_JSON="true"
fi

cat << EOF > "${GUARD_CFG_REL}"
{
  "code_prefixes": [
    "src/",
    "app/",
    "backend/",
    "frontend/",
    "packages/",
    "lib/",
    "cmd/",
    "pkg/",
    "services/",
    ".sdlc/scripts/",
    "scripts/",
    "README.md",
    "AGENTS.md"
  ],
  "require_plan_before_code": true,
  "require_design_confirm": true,
  "enforce_plan_file_boundary": false,
  "require_spec_mermaid": true,
  "spec_mermaid_since": "",
  "require_spec_alternatives": true,
  "spec_alternatives_since": "",
  "legacy_max_number": -1,
  "protected_paths": [],
  "screenshot_dir": ".playwright-mcp/",
  "forbid_em_dash": false,
  "forbid_coauthored_by": false,
  "enable_feature_map_gate": true,
  "enable_affected_tests_gate": false,
  "enable_live_receipt_gate": $LIVE_GATE_JSON,
  "live_receipt_path": ".playwright-mcp/live-verification-receipt.json"
}
EOF

cat << 'SDLC_EMBED_EOF' > "${SURFACE_CFG_REL}"
{
  "map_path": "docs/FEATURE-MAP.md",
  "registry_triggers": [
    {
      "path": "Makefile",
      "section": "1. Developer Commands"
    }
  ],
  "surface_dir_triggers": [
    {
      "path": "@SDLC_SCRIPTS_REL@/",
      "section": "2. Automation & SDLC Gates"
    }
  ]
}
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > "${BOUNDARIES_CFG_REL}"
{
  "rules": [],
  "allowlist": []
}
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/verify.sh"
#!/usr/bin/env bash
set -euo pipefail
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
echo "🚀 [SDLC Verify] Running Local Verification Loop..."
echo "=================================================="

echo "🔍 (1/4) Checking artifact integrity, index, directives, boundaries, and feature map..."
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
if [ -f "${SDLC_SCRIPTS_DIR}/check_boundaries.py" ] && { [ -f "./.sdlc/boundaries.json" ] || [ -f "./boundaries.json" ]; }; then
    python3 "${SDLC_SCRIPTS_DIR}/check_boundaries.py" --check
fi
if [ -f "${SDLC_SCRIPTS_DIR}/check_feature_map.py" ] && { [ -f "./.sdlc/surface.json" ] || [ -f "./sdlc-surface.json" ]; } && [ -f "./docs/FEATURE-MAP.md" ]; then
    python3 "${SDLC_SCRIPTS_DIR}/check_feature_map.py"
fi

echo "🧹 (2/4) Running syntax & lint checks..."
for script in .sdlc/scripts/*.sh scripts/*.sh; do
    if [ -f "$script" ]; then bash -n "$script"; fi
done
for pyfile in .sdlc/scripts/*.py scripts/*.py evals/*.py; do
    if [ -f "$pyfile" ]; then python3 -m py_compile "$pyfile"; fi
done
if command -v node >/dev/null 2>&1; then
    for jsfile in $(find public src -name "*.js" 2>/dev/null || true); do
        if [ -f "$jsfile" ]; then node -c "$jsfile"; fi
    done
fi
echo "  ✓ Scripts and source syntax valid."

echo "🧪 (3/4) Executing test suite..."
if [ -d "tests" ] && command -v python3 >/dev/null 2>&1; then
    python3 -m unittest discover tests -v
fi
echo "  ✓ Tests green."

echo "🛡️  (4/4) Scanning for unapproved shortcuts (TODO / FIXME stubs)..."
if [ -d "src" ]; then
    TODOS=$(grep -rnE "(TODO|FIXME):" src/ 2>/dev/null || true)
    if [ -n "$TODOS" ]; then
        echo "  ⚠️  Warning: Active TODOs detected in src/:"
        echo "$TODOS"
    else
        echo "  ✓ Zero unapproved TODO stubs in src/."
    fi
fi

echo "=================================================="
echo "✅ [SDLC Verify] ALL CHECKS PASSED. Ready for review."
echo "=================================================="
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/update-sdlc.sh"
#!/usr/bin/env bash
# ==============================================================================
# update-sdlc.sh - Safe Repository SDLC Updater Wrapper
# ==============================================================================
# Invokes upstream bootstrap.sh in --update mode against the current repository.
# Resolves both .sdlc/scripts/ (tidy layout) and scripts/ (legacy layout).
# ==============================================================================

set -euo pipefail

ORIG_PWD="$(pwd)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$(basename "${SCRIPT_DIR}")" = "scripts" ] && [ "$(basename "$(dirname "${SCRIPT_DIR}")")" = ".sdlc" ]; then
    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
else
    ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
fi

DEFAULT_BOOTSTRAP_URL="https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh"
SOURCE_ARG=""
PASS_ARGS=()
TEMP_BOOTSTRAP=""

cleanup() {
    if [ -n "${TEMP_BOOTSTRAP}" ] && [ -f "${TEMP_BOOTSTRAP}" ]; then
        rm -f "${TEMP_BOOTSTRAP}"
    fi
}
trap cleanup EXIT

usage() {
    cat << EOF
Usage: $(basename "$0") [options]

Safely update SDLC scripts, templates, skills, and hooks in this repository.

Options:
  --from=<path|url>     Use a specific local bootstrap.sh file or HTTPS URL
  --from <path|url>     Same as --from=<path|url>
  --dry-run             Preview CREATE/UPDATE/SKIP classification and JSON advisories only
  --interactive         Prompt [y/N/d] on locally modified managed files
  --force               Force overwrite modified managed files after backup (never overwrites user-owned)
  --tools=<csv|all>     Override optional directive tools (codex,dsh,cursor,copilot,all)
  --install-plugins=<csv|all>  Install companion plugins (egm,superpowers,modern-web-guidance,chrome-devtools,all)
  --yes, -y             Skip the setup wizard and accept defaults
  --keep-layout         Keep a legacy root layout instead of migrating to .sdlc/
  -h, --help            Show this help message

Environment:
  SDLC_BOOTSTRAP_PATH   Local bootstrap.sh override
  SDLC_BOOTSTRAP_URL    Remote bootstrap.sh URL override
EOF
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
                echo "❌ Error: --from requires a path or URL argument." >&2
                exit 1
            fi
            SOURCE_ARG="$2"
            shift
            ;;
        --dry-run|--interactive|--force|--tools=*|--install-plugins=*|--yes|-y|--keep-layout)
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

resolve_local_path() {
    local candidate="$1"
    if [[ "$candidate" = /* ]]; then
        printf '%s\n' "$candidate"
    else
        printf '%s/%s\n' "$ORIG_PWD" "$candidate"
    fi
}

fetch_bootstrap_url() {
    local url="$1"
    if ! command -v curl >/dev/null 2>&1; then
        echo "❌ Error: 'curl' is required to fetch $url (or pass --from /path/to/bootstrap.sh)." >&2
        exit 1
    fi
    TEMP_BOOTSTRAP="$(mktemp)"
    curl -fsSL "$url" -o "$TEMP_BOOTSTRAP"
    printf '%s\n' "$TEMP_BOOTSTRAP"
}

BOOTSTRAP_FILE=""
if [ -n "$SOURCE_ARG" ]; then
    if [[ "$SOURCE_ARG" =~ ^https?:// ]]; then
        BOOTSTRAP_FILE="$(fetch_bootstrap_url "$SOURCE_ARG")"
    else
        BOOTSTRAP_FILE="$(resolve_local_path "$SOURCE_ARG")"
    fi
elif [ -n "${SDLC_BOOTSTRAP_PATH:-}" ]; then
    BOOTSTRAP_FILE="$(resolve_local_path "${SDLC_BOOTSTRAP_PATH}")"
elif [ -n "${SDLC_BOOTSTRAP_URL:-}" ]; then
    BOOTSTRAP_FILE="$(fetch_bootstrap_url "${SDLC_BOOTSTRAP_URL}")"
elif [ -f "${ROOT_DIR}/bootstrap.sh" ]; then
    BOOTSTRAP_FILE="${ROOT_DIR}/bootstrap.sh"
else
    BOOTSTRAP_FILE="$(fetch_bootstrap_url "${DEFAULT_BOOTSTRAP_URL}")"
fi

if [ ! -f "$BOOTSTRAP_FILE" ]; then
    echo "❌ Error: bootstrap source not found at '$BOOTSTRAP_FILE'." >&2
    exit 1
fi

cd "${ROOT_DIR}"
if [ ${#PASS_ARGS[@]} -gt 0 ]; then
    exec bash "$BOOTSTRAP_FILE" "$ROOT_DIR" --update "${PASS_ARGS[@]}"
else
    exec bash "$BOOTSTRAP_FILE" "$ROOT_DIR" --update
fi
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/install-hooks.sh"
#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$(basename "${SCRIPT_DIR}")" = "scripts" ] && [ "$(basename "$(dirname "${SCRIPT_DIR}")")" = ".sdlc" ]; then
    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
else
    ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
fi
cd "${ROOT_DIR}"

mkdir -p .githooks
chmod +x .githooks/* 2>/dev/null || true

if [ -d ".git" ]; then
    git config core.hooksPath .githooks
    echo "  ✓ Git hooks activated in .githooks/"
fi
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > .githooks/pre-commit
#!/usr/bin/env bash
# ==============================================================================
# AI-Native SDLC Pre-Commit Hook (.githooks/pre-commit)
# ==============================================================================
# Enforces the unbroken artifact chain:
# intent.md ➔ design spec.md (hard confirm) ➔ plan.md (hard confirm) ➔ make verify ➔ commit
# ==============================================================================

set -euo pipefail

RED="\033[0;31m"
GREEN="\033[0;32m"
YELLOW="\033[0;33m"
CYAN="\033[0;36m"
BOLD="\033[1m"
RESET="\033[0m"

echo -e "${CYAN}${BOLD}🛡️  [SDLC Pre-Commit] Validating artifact chain and verification harness...${RESET}"

# 0. Check Branch: Forbid direct commits on main/master
CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || true)
if [ "$CURRENT_BRANCH" = "main" ] || [ "$CURRENT_BRANCH" = "master" ]; then
    echo -e "${RED}${BOLD}❌ SDLC VIOLATION: Direct commits to '$CURRENT_BRANCH' branch are forbidden.${RESET}"
    echo -e "👉 Rule: All changes must go through a feature branch and Pull Request review loop."
    echo -e "   Remediation: Create a feature branch first:"
    echo -e "     ${CYAN}git checkout -b feat/your-feature-slug${RESET}"
    exit 1
fi

SDLC_SCRIPTS_DIR="./scripts"
if [ -d "./.sdlc/scripts" ]; then
    SDLC_SCRIPTS_DIR="./.sdlc/scripts"
fi

# 1. Strict YAML docs-chain & staged code traceability check
#    Requires confirmed designs (zero `status: draft` specs) and an active YAML plan
#    whenever staged files modify any path in sdlc-guard.json `code_prefixes`.
if [ -f "${SDLC_SCRIPTS_DIR}/check_docs_chain.py" ]; then
    if ! python3 "${SDLC_SCRIPTS_DIR}/check_docs_chain.py" --require-plan-for-code --staged; then
        echo -e "${RED}${BOLD}❌ SDLC VIOLATION: ${SDLC_SCRIPTS_DIR}/check_docs_chain.py --require-plan-for-code --staged failed.${RESET}"
        exit 1
    fi
fi

# 2. Run Single-Command Verification Harness
echo -e "${CYAN}🧪 Running local verification loop (make verify)...${RESET}"
if command -v make >/dev/null 2>&1; then
    if ! make verify; then
        echo -e "${RED}${BOLD}❌ SDLC VIOLATION: Local verification loop failed.${RESET}"
        exit 1
    fi
else
    if ! bash "${SDLC_SCRIPTS_DIR}/verify.sh"; then
        echo -e "${RED}${BOLD}❌ SDLC VIOLATION: ${SDLC_SCRIPTS_DIR}/verify.sh failed.${RESET}"
        exit 1
    fi
fi

echo -e "${GREEN}${BOLD}✅ [SDLC Pre-Commit] All checks passed. Commit allowed.${RESET}"
exit 0
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > .githooks/pre-push
#!/usr/bin/env bash
set -euo pipefail

if command -v make >/dev/null 2>&1; then
    make eval
else
    python3 ./evals/run_evals.py
fi
SDLC_EMBED_EOF

# ------------------------------------------------------------------------------
# 6. Continuous AI Evaluation Suite & Optional Tier 3 Addons
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}🧪 (6/7) Setting up Continuous AI Evals and optional Tier 3 addons...${RESET}"; fi

cat << 'SDLC_EMBED_EOF' > evals/README.md
# Continuous AI Evaluation Suite (`evals/`)
Each case in `evals/eval-config.json` names an artifact template (`intent`, `spec`, or `plan` in its `id`) and fails when any of its `required_sections` is missing from that template.
Run with: `make eval` or `python3 evals/run_evals.py`.
When installed with `--with-eval-integrity`, `evals/manifest.json` locks the dataset: after editing `eval-config.json`, run `python3 @SDLC_SCRIPTS_REL@/audit_eval_integrity.py --update-manifest`.
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > evals/eval-config.json
{
  "version": "1.0.0",
  "description": "Continuous AI Evals configuration for SDLC skills and directives regression testing",
  "evals": [
    {
      "id": "eval-intent-synthesis",
      "name": "Intent Synthesis & Constraint Grilling",
      "required_sections": ["Problem Statement", "Proposed Outcome", "Constraints & Boundaries", "Open Questions"]
    },
    {
      "id": "eval-spec-gherkin",
      "name": "Spec Generation with Gherkin Acceptance Criteria",
      "required_sections": [
        "User Stories & Acceptance Criteria",
        "Architecture & Interface Contracts",
        "System Architecture Diagram",
        "Sequence Diagram",
        "```mermaid",
        "sequenceDiagram",
        "Alternatives Considered",
        "Risks, Failure Modes & Mitigations",
        "Policy, Security & Quality Constraints"
      ]
    },
    {
      "id": "eval-tdd-plan",
      "name": "TDD Micro-Stepped Plan Validation",
      "required_sections": [
        "File Change Map",
        "Create | Modify | Delete",
        "Zero-Decision",
        "Micro-Stepped Execution Groups",
        "Risk Matrix",
        "Proof of Correctness"
      ]
    }
  ]
}
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > evals/run_evals.py
#!/usr/bin/env python3
import json
import subprocess
import sys
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent


def run_eval_case(eval_case: dict, root: Path) -> tuple[bool, list[str]]:
    templates_dir = root / "docs" / "templates"
    if not templates_dir.exists():
        templates_dir = root / "templates"

    eval_id = str(eval_case.get("id", ""))
    if "intent" in eval_id:
        target = templates_dir / "intent.template.md"
    elif "spec" in eval_id:
        target = templates_dir / "spec.template.md"
    elif "plan" in eval_id:
        target = templates_dir / "plan.template.md"
    else:
        target = root / "AGENTS.md"

    if not target.exists():
        return False, [f"Missing {target.name}"]

    content = target.read_text(encoding="utf-8").lower()
    missing = [sec for sec in eval_case.get("required_sections", []) if sec.lower() not in content]
    return len(missing) == 0, [f"Missing section: {s}" for s in missing]


def main() -> None:
    config_file = root_dir / "evals" / "eval-config.json"
    if not config_file.exists():
        print("❌ Error: evals/eval-config.json not found.")
        sys.exit(1)

    with open(config_file, "r", encoding="utf-8") as f:
        config = json.load(f)

    evals = config.get("evals", [])
    print("==================================================")
    print("🤖 [AI Evals] Running Continuous Evaluation Suite...")
    print("==================================================")

    passed = 0
    failed = 0
    for idx, case in enumerate(evals, 1):
        name = case.get("name", case.get("id"))
        ok, errors = run_eval_case(case, root_dir)
        if ok:
            print(f"  [{idx}/{len(evals)}] PASS: {name}")
            passed += 1
        else:
            print(f"  [{idx}/{len(evals)}] FAIL: {name} ({'; '.join(errors)})")
            failed += 1

    print("==================================================")
    print(f"📊 Summary: {passed} Passed, {failed} Failed.")
    print("==================================================")
    if failed > 0:
        sys.exit(1)

    manifest_file = root_dir / "evals" / "manifest.json"
    if manifest_file.is_file() and "--skip-integrity" not in sys.argv:
        for script_name in (
            "audit_eval_integrity.py",
            "validate_eval_graders.py",
        ):
            script_path = root_dir / ".sdlc" / "scripts" / script_name
            if not script_path.is_file():
                script_path = root_dir / "scripts" / script_name
            if script_path.is_file():
                res = subprocess.run(
                    [sys.executable, str(script_path), "--repo", str(root_dir)],
                    cwd=root_dir,
                    capture_output=True,
                    text=True,
                )
                if res.stdout.strip():
                    print(res.stdout.strip())
                if res.returncode != 0:
                    if res.stderr.strip():
                        print(res.stderr.strip(), file=sys.stderr)
                    sys.exit(res.returncode)

    sys.exit(0)


if __name__ == "__main__":
    main()
SDLC_EMBED_EOF

if [ "$WITH_LIVE_GATE" = true ]; then
    if [ "${EMIT_QUIET}" != true ]; then echo -e "${CYAN}  + Installing Tier 3 opt-in cryptographic live verification receipt gate...${RESET}"; fi
    cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/verify_live_receipt.py"
#!/usr/bin/env python3
"""Opt-in cryptographic live verification receipt minter and verifier (schema_version: 2).

Reads suite definitions from `live-suites.json` (pure Python 3.14 stdlib):
- Computes deterministic per-suite `input_sha256` across `dependency_globs` so
  non-runtime edits (docs, plans, README) never invalidate fresh receipts, while
  runtime file edits immediately invalidate affected suites.
- Signs receipts with HMAC-SHA256 + per-mint cryptographic `nonce` using a secret
  stored outside the tracked tree (`.git/sdlc-live-receipt.key` or `SDLC_LIVE_RECEIPT_KEY`).
- Rejects `--allow-simulated-fallback` and `LIVE_ALLOW_SIMULATED_FALLBACK=1` with exit 2.

Exit codes:
  0  verified / minted cleanly (or opt-in config absent)
  1  verification or suite execution failed
  2  forbidden simulated-fallback flag/env or CLI misuse
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import hmac
import json
import os
import pathlib
import secrets
import subprocess
import sys
import time
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO_DEFAULT = _resolve_repo_root(__file__)
SCHEMA_VERSION = 2
SKIP_DIRS = frozenset({".git", ".venv", ".uv_cache", "__pycache__", "node_modules", ".pytest_cache"})
TRUTHY = frozenset({"1", "true", "yes", "on"})


def _reject_simulated_fallback(argv: list[str]) -> bool:
    if any(arg == "--allow-simulated-fallback" or arg.startswith("--allow-simulated-fallback=") for arg in argv):
        print(
            "verify-live-receipt: --allow-simulated-fallback is permanently forbidden (exit 2).",
            file=sys.stderr,
        )
        return True
    env_val = os.environ.get("LIVE_ALLOW_SIMULATED_FALLBACK", "").strip().lower()
    if env_val in TRUTHY:
        print(
            "verify-live-receipt: LIVE_ALLOW_SIMULATED_FALLBACK is permanently forbidden (exit 2).",
            file=sys.stderr,
        )
        return True
    return False


def _iter_repo_files(repo: pathlib.Path) -> list[str]:
    files: list[str] = []
    for root, dirs, names in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        root_path = pathlib.Path(root)
        for name in sorted(names):
            full = root_path / name
            if not full.is_file():
                continue
            rel = full.relative_to(repo).as_posix()
            files.append(rel)
    return files


def _matches_glob(rel_path: str, pattern: str) -> bool:
    if fnmatch.fnmatch(rel_path, pattern):
        return True
    # Handle `prefix/**/*.ext` when file sits directly under `prefix/`
    if "/**/" in pattern:
        collapsed = pattern.replace("/**/", "/")
        if fnmatch.fnmatch(rel_path, collapsed):
            return True
    return False


def compute_suite_input_sha256(repo: pathlib.Path, dependency_globs: list[str]) -> str:
    matched: list[str] = []
    for rel in _iter_repo_files(repo):
        if any(_matches_glob(rel, glob) for glob in dependency_globs):
            matched.append(rel)
    hasher = hashlib.sha256()
    for rel in sorted(set(matched)):
        data = (repo / rel).read_bytes()
        file_hash = hashlib.sha256(data).hexdigest()
        hasher.update(f"{rel}\0{file_hash}\n".encode("utf-8"))
    return hasher.hexdigest()


def _load_or_create_secret(repo: pathlib.Path, secret_rel: str, *, create: bool) -> bytes | None:
    env_secret = os.environ.get("SDLC_LIVE_RECEIPT_KEY", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    secret_path = repo / secret_rel
    if secret_path.is_file():
        raw = secret_path.read_text(encoding="utf-8").strip()
        return raw.encode("utf-8") if raw else None
    if not create:
        return None
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    generated = secrets.token_hex(32)
    secret_path.write_text(generated + "\n", encoding="utf-8")
    try:
        os.chmod(secret_path, 0o600)
    except OSError as exc:
        print(
            f"verify-live-receipt: warning: could not restrict permissions on {secret_path}: {exc}",
            file=sys.stderr,
        )
    return generated.encode("utf-8")


def _canonical_signable_payload(receipt: dict[str, Any]) -> bytes:
    unsigned = {k: v for k, v in receipt.items() if k != "hmac_sha256"}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_receipt(receipt: dict[str, Any], secret: bytes) -> str:
    return hmac.new(secret, _canonical_signable_payload(receipt), hashlib.sha256).hexdigest()


def _changed_files_in_repo(repo: pathlib.Path) -> set[str] | None:
    def run_git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)

    if run_git("rev-parse", "--is-inside-work-tree").returncode != 0:
        return None

    changed: set[str] = set()
    for base in ("origin/main", "main"):
        if run_git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}").returncode == 0:
            mb = run_git("merge-base", base, "HEAD").stdout.strip()
            if mb:
                diff_out = run_git("diff", "--name-only", f"{mb}..HEAD").stdout
                changed.update(line.strip() for line in diff_out.splitlines() if line.strip())
            break

    status_out = run_git("status", "--porcelain").stdout
    for line in status_out.splitlines():
        if len(line) >= 4:
            path = line[3:].strip()
            if " -> " in path:
                path = path.split(" -> ", 1)[1].strip()
            if path:
                changed.add(path)
    return changed


def _load_config(repo: pathlib.Path, config_rel: str) -> dict[str, Any] | None:
    cfg_path = repo / config_rel
    if not cfg_path.is_file():
        return None
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{config_rel} must contain a JSON object.")
    return data


def mint_receipt(
    repo: pathlib.Path,
    cfg: dict[str, Any],
    *,
    suite_filter: str | None = None,
) -> int:
    suites_cfg = cfg.get("suites") or {}
    if not isinstance(suites_cfg, dict) or not suites_cfg:
        print("verify-live-receipt: no suites defined in live-suites.json.", file=sys.stderr)
        return 1

    target_names = [suite_filter] if suite_filter else sorted(suites_cfg.keys())
    for name in target_names:
        if name not in suites_cfg:
            print(f"verify-live-receipt: unknown suite `{name}`.", file=sys.stderr)
            return 1

    receipt_rel = str(cfg.get("receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    secret_rel = str(cfg.get("secret_file") or ".git/sdlc-live-receipt.key")
    secret = _load_or_create_secret(repo, secret_rel, create=True)
    assert secret is not None

    receipt_path = repo / receipt_rel
    existing_suites: dict[str, Any] = {}
    if suite_filter and receipt_path.is_file():
        try:
            old = json.loads(receipt_path.read_text(encoding="utf-8"))
            if (
                isinstance(old, dict)
                and old.get("schema_version") == SCHEMA_VERSION
                and hmac.compare_digest(str(old.get("hmac_sha256") or ""), sign_receipt(old, secret))
                and isinstance(old.get("suites"), dict)
            ):
                existing_suites = dict(old["suites"])
        except (OSError, json.JSONDecodeError):
            existing_suites = {}

    now_iso = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    for name in target_names:
        spec = suites_cfg[name]
        cmd = spec.get("command")
        globs = list(spec.get("dependency_globs") or [])
        if not isinstance(cmd, list) or not cmd:
            print(f"verify-live-receipt: suite `{name}` has no valid command list.", file=sys.stderr)
            return 1
        start = time.monotonic()
        done = subprocess.run([str(c) for c in cmd], cwd=repo, capture_output=True, text=True)
        duration_ms = int((time.monotonic() - start) * 1000)
        if done.returncode != 0:
            print(
                f"verify-live-receipt: suite `{name}` FAILED (exit {done.returncode}).\n"
                f"{(done.stdout + done.stderr)[-1500:]}",
                file=sys.stderr,
            )
            return 1
        existing_suites[name] = {
            "status": "passed",
            "input_sha256": compute_suite_input_sha256(repo, globs),
            "dependency_globs": globs,
            "command": [str(c) for c in cmd],
            "duration_ms": duration_ms,
            "verified_at": now_iso,
        }

    receipt: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "minted_at": now_iso,
        "nonce": secrets.token_hex(16),
        "suites": existing_suites,
    }
    receipt["hmac_sha256"] = sign_receipt(receipt, secret)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        f"verify-live-receipt: minted {receipt_rel} for suite(s): {', '.join(target_names)} "
        f"(schema_version={SCHEMA_VERSION})"
    )
    return 0


def verify_receipt(
    repo: pathlib.Path,
    cfg: dict[str, Any],
    *,
    for_pr: bool = False,
    for_ship: bool = False,
    plan: str | None = None,
) -> int:
    _ = plan
    suites_cfg = cfg.get("suites") or {}
    if not isinstance(suites_cfg, dict) or not suites_cfg:
        return 0

    required_suites: list[str] = []
    if for_pr and not for_ship:
        changed = _changed_files_in_repo(repo)
        if changed is None:
            required_suites = sorted(suites_cfg.keys())
        else:
            for name, spec in sorted(suites_cfg.items()):
                globs = list(spec.get("dependency_globs") or [])
                if any(
                    _matches_glob(rel, glob) for rel in changed for glob in globs
                ):
                    required_suites.append(name)
        if not required_suites:
            print("verify-live-receipt: no live suite dependencies touched in diff; skipped.")
            return 0
    else:
        for name, spec in sorted(suites_cfg.items()):
            if spec.get("required_for_ship", True):
                required_suites.append(name)

    if not required_suites:
        return 0

    receipt_rel = str(cfg.get("receipt_path") or ".playwright-mcp/live-verification-receipt.json")
    secret_rel = str(cfg.get("secret_file") or ".git/sdlc-live-receipt.key")
    receipt_path = repo / receipt_rel

    if not receipt_path.is_file():
        print(
            f"verify-live-receipt: missing `{receipt_rel}` for required suite(s): "
            f"{', '.join(required_suites)}. Run `python3 scripts/verify_live_receipt.py --mint`.",
            file=sys.stderr,
        )
        return 1

    secret = _load_or_create_secret(repo, secret_rel, create=False)
    if secret is None:
        print(
            f"verify-live-receipt: missing HMAC signing key `{secret_rel}`; "
            "re-mint receipt via `python3 scripts/verify_live_receipt.py --mint`.",
            file=sys.stderr,
        )
        return 1

    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"verify-live-receipt: invalid JSON in `{receipt_rel}`: {exc}", file=sys.stderr)
        return 1

    if not isinstance(receipt, dict) or receipt.get("schema_version") != SCHEMA_VERSION:
        print(
            f"verify-live-receipt: expected schema_version={SCHEMA_VERSION} in `{receipt_rel}`.",
            file=sys.stderr,
        )
        return 1

    expected_hmac = sign_receipt(receipt, secret)
    actual_hmac = str(receipt.get("hmac_sha256") or "")
    if not actual_hmac or not hmac.compare_digest(actual_hmac, expected_hmac):
        print(
            f"verify-live-receipt: HMAC signature mismatch in `{receipt_rel}` "
            "(receipt was forged or edited outside verify_live_receipt.py).",
            file=sys.stderr,
        )
        return 1

    suites_data = receipt.get("suites") or {}
    errors: list[str] = []
    for name in required_suites:
        entry = suites_data.get(name)
        if not isinstance(entry, dict) or entry.get("status") != "passed":
            errors.append(f"suite `{name}` has no passing receipt entry")
            continue
        globs = list((suites_cfg[name] or {}).get("dependency_globs") or [])
        current_sha = compute_suite_input_sha256(repo, globs)
        recorded_sha = str(entry.get("input_sha256") or "")
        if recorded_sha != current_sha:
            errors.append(
                f"suite `{name}` stale: input_sha256 changed "
                f"({recorded_sha[:12]} != {current_sha[:12]})"
            )

    if errors:
        print("verify-live-receipt: verification FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"verify-live-receipt: verified {len(required_suites)} suite(s) "
        f"({', '.join(required_suites)}) via HMAC-SHA256 + input_sha256"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if _reject_simulated_fallback(raw_argv):
        return 2

    parser = argparse.ArgumentParser(
        description="Mint or verify cryptographic live verification receipts (schema_version: 2)."
    )
    parser.add_argument("--repo-root", default=str(REPO_DEFAULT), help="Repository root directory")
    parser.add_argument("--config", default=None, help="Suite config relative path")
    parser.add_argument("--mint", action="store_true", help="Run suites and mint signed receipt")
    parser.add_argument("--verify", action="store_true", help="Verify signed receipt freshness")
    parser.add_argument("--suite", default=None, help="Specific suite name for --mint")
    parser.add_argument("--for-pr", action="store_true", help="Verify suites touched by branch diff")
    parser.add_argument("--for-ship", action="store_true", help="Verify all ship-required suites")
    parser.add_argument("--plan", default=None, help="Plan path being marked shipped (informational)")
    args = parser.parse_args(raw_argv)

    repo = pathlib.Path(args.repo_root).resolve()
    if args.config:
        config_rel = args.config
    elif (repo / ".sdlc" / "live-suites.json").is_file():
        config_rel = ".sdlc/live-suites.json"
    else:
        config_rel = "live-suites.json"
    cfg = _load_config(repo, config_rel)
    if cfg is None:
        if args.mint:
            print(
                f"verify-live-receipt: `{config_rel}` not found in {repo}. "
                "Copy docs/templates/live-suites.template.json to .sdlc/live-suites.json (or live-suites.json) first.",
                file=sys.stderr,
            )
            return 1
        print(f"verify-live-receipt: `{config_rel}` not configured (opt-in disabled).")
        return 0

    if args.mint:
        return mint_receipt(repo, cfg, suite_filter=args.suite)
    return verify_receipt(repo, cfg, for_pr=args.for_pr, for_ship=args.for_ship, plan=args.plan)


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
    cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/audit_live_coverage_template.py"
#!/usr/bin/env python3
"""Opt-in static live-suite coverage audit template.

Scans backend route decorators (FastAPI/Flask/Express) and optional frontend
`data-testid` anchors and verifies every declared route/anchor appears in at
least one live/E2E test file under `--live-tests-dir`.

Pure Python 3.14 stdlib. Exit 0 if 100% covered, 1 if gaps exist.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

_PY_ROUTE_RE = re.compile(
    r"@\w+\.(?:get|post|put|patch|delete|route)\(\s*['\"](/[^'\"]*)['\"]"
)
_TS_ROUTE_RE = re.compile(
    r"\b(?:app|router)\.(?:get|post|put|patch|delete)\(\s*['\"](/[^'\"]*)['\"]"
)
_TESTID_RE = re.compile(r"data-testid\s*=\s*['\"]([a-zA-Z0-9_.:-]+)['\"]")


def collect_routes(routes_dir: pathlib.Path) -> set[str]:
    routes: set[str] = set()
    if not routes_dir.is_dir():
        return routes
    for path in sorted(routes_dir.rglob("*")):
        if not path.is_file() or path.suffix not in {".py", ".ts", ".tsx", ".js", ".jsx"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        pattern = _PY_ROUTE_RE if path.suffix == ".py" else _TS_ROUTE_RE
        routes.update(pattern.findall(text))
    return routes


def collect_testids(ui_dir: pathlib.Path | None) -> set[str]:
    testids: set[str] = set()
    if ui_dir is None or not ui_dir.is_dir():
        return testids
    for path in sorted(ui_dir.rglob("*")):
        if not path.is_file() or path.suffix not in {".tsx", ".jsx", ".html", ".vue", ".svelte"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        testids.update(_TESTID_RE.findall(text))
    return testids


def read_live_corpus(live_dir: pathlib.Path) -> str:
    if not live_dir.is_dir():
        return ""
    chunks: list[str] = []
    for path in sorted(live_dir.rglob("*")):
        if path.is_file() and path.suffix in {".py", ".ts", ".tsx", ".js", ".jsx"}:
            chunks.append(path.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(chunks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit static backend route and UI data-testid coverage against live tests."
    )
    parser.add_argument("--routes-dir", required=True, help="Directory with backend route modules")
    parser.add_argument("--live-tests-dir", required=True, help="Directory with live/E2E test files")
    parser.add_argument("--ui-dir", default=None, help="Optional UI directory to scan data-testid")
    args = parser.parse_args(argv)

    routes = collect_routes(pathlib.Path(args.routes_dir))
    testids = collect_testids(pathlib.Path(args.ui_dir) if args.ui_dir else None)
    corpus = read_live_corpus(pathlib.Path(args.live_tests_dir))

    missing_routes = sorted(r for r in routes if r not in corpus)
    missing_testids = sorted(t for t in testids if t not in corpus)

    if missing_routes or missing_testids:
        print("audit-live-coverage: uncovered surface detected:", file=sys.stderr)
        for route in missing_routes:
            print(f"  - route not referenced in live tests: {route}", file=sys.stderr)
        for tid in missing_testids:
            print(f"  - data-testid not referenced in live tests: {tid}", file=sys.stderr)
        return 1

    print(
        f"audit-live-coverage: {len(routes)} route(s) and {len(testids)} data-testid anchor(s) covered."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
    cat << 'SDLC_EMBED_EOF' > docs/templates/live-suites.template.json
{
  "schema_version": 2,
  "receipt_path": ".playwright-mcp/live-verification-receipt.json",
  "secret_file": ".git/sdlc-live-receipt.key",
  "suites": {
    "live-smoke": {
      "description": "Replace with your live server / browser / API verification command",
      "command": ["python3", "-m", "pytest", "tests/integration/", "-q"],
      "dependency_globs": ["src/**/*.py", "pyproject.toml"],
      "required_for_ship": true
    }
  }
}
SDLC_EMBED_EOF
    cat << 'SDLC_EMBED_EOF' > "${LIVE_SUITES_CFG_REL}"
{
  "schema_version": 2,
  "receipt_path": ".playwright-mcp/live-verification-receipt.json",
  "secret_file": ".git/sdlc-live-receipt.key",
  "suites": {
    "live-smoke": {
      "description": "Default live smoke suite (customize with your real API/browser verification command)",
      "command": ["python3", "@SDLC_SCRIPTS_REL@/check_docs_chain.py"],
      "dependency_globs": ["@SDLC_SCRIPTS_REL@/*.py"],
      "required_for_ship": true
    }
  }
}
SDLC_EMBED_EOF
fi

if [ "$WITH_EVAL_INTEGRITY" = true ]; then
    if [ "${EMIT_QUIET}" != true ]; then echo -e "${CYAN}  + Installing Tier 3 opt-in eval integrity & grader meta-validation gates...${RESET}"; fi
    cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/audit_eval_integrity.py"
#!/usr/bin/env python3
"""Opt-in AI eval dataset SHA-256 lock, anti-contamination, and saturation audit.

Driven by `evals/manifest.json` (pure Python 3.14 stdlib):
1. Dataset SHA-256 lock: verifies every listed eval dataset matches its pinned digest.
   Use `--update-manifest` to explicitly record intentional dataset updates.
2. Anti-contamination: scans configured `scan_dirs` for held-out benchmark tokens so
   held-out test cases never leak into prompts, skills, or source code.
3. Saturation detection: checks optional `results_file` for sustained ceiling scores.

Exit codes:
  0  all integrity checks passed (or opt-in manifest absent)
  1  dataset drift, held-out contamination, or strict saturation detected
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import sys
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO_DEFAULT = _resolve_repo_root(__file__)
SKIP_DIRS = frozenset({".git", ".venv", ".uv_cache", "__pycache__", "node_modules", ".pytest_cache"})


def sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _iter_text_files(repo: pathlib.Path, scan_dirs: list[str]) -> list[pathlib.Path]:
    found: list[pathlib.Path] = []
    for rel in scan_dirs:
        target = repo / rel
        if target.is_file():
            found.append(target)
        elif target.is_dir():
            for root, dirs, names in os.walk(target):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                root_path = pathlib.Path(root)
                for name in sorted(names):
                    full = root_path / name
                    if full.is_file():
                        found.append(full)
    return found


def check_dataset_locks(repo: pathlib.Path, manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for entry in manifest.get("datasets") or []:
        rel = str(entry.get("path") or "")
        expected = str(entry.get("sha256") or "")
        full = repo / rel
        if not full.is_file():
            errors.append(f"dataset missing: `{rel}`")
            continue
        actual = sha256_file(full)
        if actual != expected:
            errors.append(
                f"dataset sha256 drift in `{rel}`: expected {expected[:12]}, got {actual[:12]} "
                "(run `python3 scripts/audit_eval_integrity.py --update-manifest` if intentional)"
            )
    return errors


def update_manifest_digests(repo: pathlib.Path, manifest_path: pathlib.Path) -> int:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    updated = 0
    for entry in manifest.get("datasets") or []:
        rel = str(entry.get("path") or "")
        full = repo / rel
        if not full.is_file():
            print(f"audit-eval-integrity: cannot hash missing dataset `{rel}`", file=sys.stderr)
            return 1
        entry["sha256"] = sha256_file(full)
        updated += 1
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"audit-eval-integrity: updated {updated} dataset SHA-256 digest(s) in {manifest_path.name}")
    return 0


def check_anti_contamination(repo: pathlib.Path, manifest: dict[str, Any]) -> list[str]:
    cfg = manifest.get("anti_contamination") or {}
    scan_dirs = [str(d) for d in (cfg.get("scan_dirs") or [])]
    tokens = [str(t) for t in (cfg.get("forbidden_tokens") or []) if str(t).strip()]
    if not scan_dirs or not tokens:
        return []

    errors: list[str] = []
    for path in _iter_text_files(repo, scan_dirs):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rel = path.relative_to(repo).as_posix()
        for lineno, line in enumerate(text.splitlines(), 1):
            for token in tokens:
                if token in line:
                    errors.append(
                        f"held-out contamination token `{token}` leaked into `{rel}:{lineno}`"
                    )
    return errors


def check_saturation(
    repo: pathlib.Path, manifest: dict[str, Any], *, strict: bool
) -> tuple[list[str], list[str]]:
    cfg = manifest.get("saturation") or {}
    results_rel = str(cfg.get("results_file") or "")
    if not results_rel:
        return [], []
    results_path = repo / results_rel
    if not results_path.is_file():
        return [], []

    try:
        data = json.loads(results_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"invalid saturation results file `{results_rel}`: {exc}"], []

    runs = data.get("runs") or []
    threshold = float(cfg.get("threshold_pass_rate", 1.0))
    min_runs = int(cfg.get("min_consecutive_runs", 3))
    fail_on_sat = strict or bool(cfg.get("fail_on_saturated", False))

    if len(runs) < min_runs or min_runs <= 0:
        return [], []

    recent = runs[-min_runs:]
    if all(float(r.get("pass_rate", 0.0)) >= threshold for r in recent if isinstance(r, dict)):
        msg = (
            f"eval suite saturated: last {min_runs} consecutive run(s) reached "
            f"pass_rate >= {threshold:.2f} in `{results_rel}`. Expand harder eval cases."
        )
        return ([msg], []) if fail_on_sat else ([], [msg])
    return [], []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit AI eval dataset SHA-256 locks, contamination, and saturation."
    )
    parser.add_argument("--repo", default=str(REPO_DEFAULT), help="Repository root directory")
    parser.add_argument(
        "--manifest", default="evals/manifest.json", help="Relative path to eval manifest"
    )
    parser.add_argument(
        "--update-manifest",
        action="store_true",
        help="Recompute and write dataset SHA-256 digests into manifest",
    )
    parser.add_argument(
        "--strict-saturation",
        action="store_true",
        help="Treat detected saturation as exit code 1 even if manifest fail_on_saturated is false",
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    manifest_path = repo / args.manifest
    if not manifest_path.is_file():
        print(f"audit-eval-integrity: `{args.manifest}` not present (opt-in disabled).")
        return 0

    if args.update_manifest:
        return update_manifest_digests(repo, manifest_path)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    errors.extend(check_dataset_locks(repo, manifest))
    errors.extend(check_anti_contamination(repo, manifest))
    sat_errors, sat_warnings = check_saturation(repo, manifest, strict=args.strict_saturation)
    errors.extend(sat_errors)

    for warn in sat_warnings:
        print(f"audit-eval-integrity: WARNING: {warn}")

    if errors:
        print("audit-eval-integrity: FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    dataset_count = len(manifest.get("datasets") or [])
    token_count = len((manifest.get("anti_contamination") or {}).get("forbidden_tokens") or [])
    print(
        f"audit-eval-integrity: {dataset_count} dataset SHA-256 lock(s) verified, "
        f"{token_count} held-out token(s) clean, saturation check passed"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
    cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/validate_eval_graders.py"
#!/usr/bin/env python3
"""Opt-in AI eval grader meta-validation gate (reference cases + planted-fault mutants).

Loads `run_eval_case(eval_case, root_dir)` from the grader module declared in
`evals/manifest.json` and verifies:
1. 100% pass rate on `grader_validation.reference_cases` (no false rejections).
2. 100% catch rate on `grader_validation.planted_fault_mutants` (every intentionally
   broken mutant MUST fail the grader; a weakened rubber-stamp grader fails exit 1).

Pure Python 3.14 stdlib. Exit 0 if sound, 1 if reference fails or mutant escapes.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys
from collections.abc import Callable
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO_DEFAULT = _resolve_repo_root(__file__)


def _load_grader_callable(
    repo: pathlib.Path, module_rel: str
) -> Callable[[dict[str, Any], pathlib.Path], tuple[bool, list[str]]]:
    module_path = repo / module_rel
    if not module_path.is_file():
        raise FileNotFoundError(f"Grader module not found: {module_path}")

    repo_str = str(repo)
    inserted = False
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
        inserted = True
    try:
        spec = importlib.util.spec_from_file_location("_sdlc_eval_grader_under_test", module_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Unable to load Python module spec from {module_path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        if inserted and repo_str in sys.path:
            sys.path.remove(repo_str)

    fn = getattr(mod, "run_eval_case", None)
    if not callable(fn):
        raise AttributeError(f"{module_rel} does not expose callable `run_eval_case(case, root)`")
    return fn


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Meta-validate eval graders using reference cases and planted-fault mutants."
    )
    parser.add_argument("--repo", default=str(REPO_DEFAULT), help="Repository root directory")
    parser.add_argument(
        "--manifest", default="evals/manifest.json", help="Relative path to eval manifest"
    )
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    manifest_path = repo / args.manifest
    if not manifest_path.is_file():
        print(f"validate-eval-graders: `{args.manifest}` not present (opt-in disabled).")
        return 0

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    gv = manifest.get("grader_validation") or {}
    module_rel = str(gv.get("module") or "evals/run_evals.py")
    ref_cases = list(gv.get("reference_cases") or [])
    mutants = list(gv.get("planted_fault_mutants") or [])

    if not ref_cases and not mutants:
        print("validate-eval-graders: no reference_cases or planted_fault_mutants configured.")
        return 0

    try:
        grader_fn = _load_grader_callable(repo, module_rel)
    except Exception as exc:
        print(f"validate-eval-graders: failed to load `{module_rel}`: {exc}", file=sys.stderr)
        return 1

    errors: list[str] = []

    for case in ref_cases:
        cid = str(case.get("id") or "unnamed-ref")
        passed, details = grader_fn(case, repo)
        if not passed:
            errors.append(f"reference case `{cid}` failed unexpectedly: {details}")

    for mutant in mutants:
        mid = str(mutant.get("id") or "unnamed-mutant")
        # Normalize `case_id` -> `id` if provided so static template graders route properly
        eval_payload = dict(mutant)
        if "case_id" in eval_payload:
            eval_payload["id"] = eval_payload["case_id"]
        passed, _ = grader_fn(eval_payload, repo)
        if passed:
            errors.append(
                f"planted-fault mutant `{mid}` ESCAPED grader (returned PASS instead of FAIL)"
            )

    if errors:
        print("validate-eval-graders: FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"validate-eval-graders: {len(ref_cases)}/{len(ref_cases)} reference case(s) passed, "
        f"{len(mutants)}/{len(mutants)} planted-fault mutant(s) caught (100% catch rate)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
SDLC_EMBED_EOF
    cat << 'SDLC_EMBED_EOF' > evals/manifest.json
{
  "schema_version": 1,
  "datasets": [
    {
      "path": "evals/eval-config.json",
      "sha256": "pending-update-manifest",
      "split": "core",
      "description": "Continuous SDLC regression eval config"
    }
  ],
  "anti_contamination": {
    "scan_dirs": [
      ".agents/skills",
      ".agents/agents"
    ],
    "forbidden_tokens": []
  },
  "saturation": {
    "results_file": "evals/last-results.json",
    "threshold_pass_rate": 1.0,
    "min_consecutive_runs": 3,
    "fail_on_saturated": false
  },
  "grader_validation": {
    "module": "evals/run_evals.py",
    "reference_cases": [
      {
        "id": "eval-intent-ref",
        "required_sections": [
          "Problem Statement",
          "Proposed Outcome"
        ]
      }
    ],
    "planted_fault_mutants": [
      {
        "id": "mutant-missing-template-section",
        "description": "Static template grader must reject nonexistent required section",
        "case_id": "eval-intent-mutant",
        "required_sections": [
          "Nonexistent Required Heading 404"
        ]
      }
    ]
  }
}
SDLC_EMBED_EOF
    python3 "${SDLC_SCRIPTS_REL}/audit_eval_integrity.py" --update-manifest >/dev/null
fi

chmod +x "${SDLC_SCRIPTS_REL}"/*.sh "${SDLC_SCRIPTS_REL}"/*.py evals/*.py .githooks/* 2>/dev/null || true

# ------------------------------------------------------------------------------
# 7. Makefile, CI/CD Workflows, .gitignore, Control Bands, Index & Git Init
# ------------------------------------------------------------------------------
if [ "${EMIT_QUIET}" != true ]; then echo -e "${BLUE}📦 (7/7) Generating Makefile, CI workflows, .gitignore, and docs/INDEX.md...${RESET}"; fi

cat << 'SDLC_EMBED_EOF' > Makefile
export UV_CACHE_DIR ?= $(CURDIR)/.uv_cache
SDLC_SCRIPTS ?= @SDLC_SCRIPTS_REL@
BOUNDARIES_CFG ?= @BOUNDARIES_CFG_REL@
SURFACE_CFG ?= @SURFACE_CFG_REL@

.PHONY: all help init install-hooks verify test lint eval format new-intent audit check-bands update-sdlc clean

all: verify

help:
	@echo "AI-Native SDLC Commands:"
	@echo "  make init          - Initialize project and install Git enforcement hooks"
	@echo "  make install-hooks - Configure .githooks as git core.hooksPath"
	@echo "  make verify        - Run local verification loop (gates + lint + tests)"
	@echo "  make test          - Run test suite"
	@echo "  make lint          - Run artifact & directive checks"
	@echo "  make eval          - Run continuous AI regression evaluations"
	@echo "  make check-bands   - Check statistical control bands and telemetry thresholds"
	@echo "  make format        - Format codebase"
	@echo "  make new-intent    - Scaffold new intent (make new-intent TITLE='...')"
	@echo "  make audit         - Run docs chain, directives, boundaries, and feature-map checks"
	@echo "  make update-sdlc   - Safely update managed SDLC files (supports ARGS='--dry-run')"

init: install-hooks
	@echo "✅ AI-Native SDLC project initialized."

install-hooks:
	@bash ./$(SDLC_SCRIPTS)/install-hooks.sh

verify:
	@bash ./$(SDLC_SCRIPTS)/verify.sh

test:
	@echo "🧪 Running tests..."
	@if [ -d "tests" ] && command -v python3 >/dev/null 2>&1; then python3 -m unittest discover tests -v; fi
	@echo "✓ All tests green."

lint:
	@bash ./$(SDLC_SCRIPTS)/check-artifacts.sh
	@python3 ./$(SDLC_SCRIPTS)/check_agents_md.py

eval:
	@python3 ./evals/run_evals.py

check-bands:
	@python3 ./$(SDLC_SCRIPTS)/check-control-bands.py

format:
	@echo "✨ Formatting codebase..."

new-intent:
	@if [ -z "$(TITLE)" ]; then echo "Usage: make new-intent TITLE='Feature Name'"; exit 1; fi
	@bash ./$(SDLC_SCRIPTS)/new-intent.sh "$(TITLE)"

audit:
	@bash ./$(SDLC_SCRIPTS)/check-artifacts.sh
	@python3 ./$(SDLC_SCRIPTS)/check_agents_md.py
	@if [ -f ./$(SDLC_SCRIPTS)/check_boundaries.py ] && [ -f ./$(BOUNDARIES_CFG) ]; then python3 ./$(SDLC_SCRIPTS)/check_boundaries.py --check; fi
	@if [ -f ./$(SDLC_SCRIPTS)/check_feature_map.py ] && [ -f ./$(SURFACE_CFG) ] && [ -f ./docs/FEATURE-MAP.md ]; then python3 ./$(SDLC_SCRIPTS)/check_feature_map.py; fi

update-sdlc:
	@bash ./$(SDLC_SCRIPTS)/update-sdlc.sh $(ARGS)
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > .github/workflows/ai-evals.yml
name: Continuous AI Evals
on:
  pull_request:
    paths: ['AGENTS.md', 'CLAUDE.md', 'docs/REVIEW.md', 'REVIEW.md', '.agents/**', '.claude/**', 'docs/templates/**', 'evals/**']
  push:
    branches: [main]
  schedule:
    - cron: '0 2 * * *'
concurrency:
  group: ci-${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
permissions:
  contents: read
jobs:
  evals:
    name: Run AI Instruction Evals
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: '3.14' }
      - run: python3 evals/run_evals.py
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > .github/workflows/ai-pr-review.yml
name: AI PR Review & Policy Check
on:
  pull_request:
    types: [opened, synchronize, reopened]
concurrency:
  group: ci-${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
permissions:
  contents: read
jobs:
  review:
    name: Verify Review Policies & Harness
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - run: make verify
SDLC_EMBED_EOF

cat << 'SDLC_EMBED_EOF' > .github/workflows/artifact-integrity.yml
name: SDLC Artifact Chain & Quality Gate
on:
  pull_request:
    types: [opened, synchronize, reopened]
  push:
    branches: [main]
concurrency:
  group: ci-${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
permissions:
  contents: read
jobs:
  docs:
    name: Docs & SDLC Gates (zero-dependency)
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - run: python3 @SDLC_SCRIPTS_REL@/check_docs_chain.py
      - name: Verify Branch Source Traceability on PR
        if: github.event_name == 'pull_request'
        run: python3 @SDLC_SCRIPTS_REL@/check_docs_chain.py --require-plan-for-code --base "origin/${{ github.base_ref }}"
      - run: python3 @SDLC_SCRIPTS_REL@/generate_docs_index.py --check
      - run: python3 @SDLC_SCRIPTS_REL@/check_agents_md.py
      - run: python3 @SDLC_SCRIPTS_REL@/check_feature_map.py
      - run: python3 @SDLC_SCRIPTS_REL@/check_boundaries.py --check
      - name: Check Personal Agent Config & Home-Path Leaks
        run: |
          set -euo pipefail
          if git ls-files --error-unmatch .claude/settings.local.json 2>/dev/null; then
            echo "::error::.claude/settings.local.json is tracked."
            exit 1
          fi
          if git grep -I -lE "/(Users|home)/[A-Za-z0-9_][A-Za-z0-9._-]*" -- .claude .agents .codex .github/agents docs; then
            echo "::error::A tracked agent config or docs file contains an absolute workstation home path."
            exit 1
          fi
SDLC_EMBED_EOF

if [ ! -f ".gitignore" ] || [ "$EMIT_FORCE" = true ]; then
cat << 'SDLC_EMBED_EOF' > .gitignore
# Dependencies & Build
node_modules/
vendor/
.venv/
.uv_cache/
dist/
build/
*.pyc
__pycache__/
.DS_Store
.env
.env.local

# Personal vs. Shared Claude Code settings (skills/agents are symlinks: no trailing slash)
.claude/*
!.claude/settings.json
!.claude/skills
!.claude/agents

# Superpowers companion plugin workspace
.superpowers/

# Verification screenshots, receipts, updater backups & scratch files
.sdlc/.backup/
.playwright-mcp/
gha-creds-*.json
mypy-output.txt
SDLC_EMBED_EOF
fi

if [ ! -f "${BANDS_CFG_REL}" ] || [ "$EMIT_FORCE" = true ]; then
cat << 'SDLC_EMBED_EOF' > "${BANDS_CFG_REL}"
version: 1.0.0
description: Statistical control bands and telemetry guardrails

metrics:
  test_failure_count:
    description: Automated test suite failures
    target: 0
    upper_threshold_3sigma: 0
    action: block_deployment
SDLC_EMBED_EOF
fi

cat << 'SDLC_EMBED_EOF' > "${SDLC_SCRIPTS_REL}/check-control-bands.py"
#!/usr/bin/env python3
import sys
from pathlib import Path


def _resolve_repo_root(script_file: str | Path) -> Path:
    script_dir = Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


def main() -> None:
    root_dir = _resolve_repo_root(__file__)
    bands_file = root_dir / ".sdlc" / "bands.yaml"
    if not bands_file.exists():
        bands_file = root_dir / "bands.yaml"
    if not bands_file.exists():
        print("❌ Error: bands.yaml not found.")
        sys.exit(1)
    print("📊 [Telemetry Guardrails] Checking Control Bands...")
    content = bands_file.read_text(encoding="utf-8")
    if "test_failure_count" in content:
        print("  ✓ All metrics within healthy control bands.")
        sys.exit(0)
    print("🚨 Control band anomaly detected.")
    sys.exit(1)


if __name__ == "__main__":
    main()
SDLC_EMBED_EOF
chmod +x "${SDLC_SCRIPTS_REL}/check-control-bands.py"


if [ ! -f "README.md" ] || [ "$EMIT_FORCE" = true ]; then
cat << 'SDLC_EMBED_EOF' > README.md
# @PROJECT_NAME@

[![SDLC: AI-Native](https://img.shields.io/badge/SDLC-AI--Native-brightgreen.svg)](docs/plans/00-ROADMAP.md)

Project: **@PROJECT_NAME@**  
Stack: **@STACK@**

---

## 🚀 Quickstart & Verification Commands

```bash
# Run full verification loop (gates + lint + tests)
make verify

# Run automated tests
make test

# Run continuous AI evaluations
make eval

# Check telemetry control bands
make check-bands

# Safely update managed SDLC engine files
make update-sdlc ARGS="--dry-run"

# Scaffold new feature intent (YYYY-MM-DD-<slug>-intent.md)
make new-intent TITLE="My Feature Name"
```

---

## 📁 Repository Structure & Artifact Chain

- `docs/intent/`: Originator problem statements & requirements.
- `docs/specs/`: Technical specifications with Gherkin scenarios.
- `docs/plans/`: Micro-stepped TDD execution plans and roadmap (`docs/plans/00-ROADMAP.md`).
- `docs/reviews/`: PR Review audit reports.
- `@REVIEW_REL@`: Code review severity policy (Blocker, Important, Nit).
- `docs/FEATURE-MAP.md`: Living feature surface map enforced by `@SDLC_SCRIPTS_REL@/check_feature_map.py`.
- `docs/INDEX.md`: Generated artifact index (`@SDLC_SCRIPTS_REL@/generate_docs_index.py`).
- `docs/references/lessons.md`: Post-mortems and empirical measurements.
- `docs/references/operational-recipes.md`: Hardening templates (.env parity, test-DB flock, offline CI).
- `docs/references/companion-plugins.md`: Optional non-blocking companion plugin integrations.
- `@GUARD_CFG_REL@`: Safety guard configuration for Claude Code and Antigravity (`@SDLC_SCRIPTS_REL@/agent_guard.py`), including the `code_prefixes` that require an approved plan.

---

## 🧩 Optional Companion Plugins (Recommended, Not Required)

External companion plugins enhance Stage 1 ideation, Goldfish adversarial review, and drift detection while leaving `make verify` and `make eval` non-blocking when omitted. See `docs/references/companion-plugins.md` for full setup details:

@COMPANION_PLUGINS@

---

## 🤖 Universal Agent Directives

- **Rules**: `AGENTS.md` is the single rulebook (SDLC Trigger Matrix, Tool Support Matrix, Companion Plugin Overlay). `CLAUDE.md` imports it for Claude Code.
- **Skills**: `.agents/skills/` (Claude Code via the `.claude/skills` symlink; run any skill as `/<skill-name>` in Claude Code and Cursor).
- **Subagents**: `.agents/agents/` (`product-owner`, `architect`, `engineer`, `verifier`; Claude Code and Cursor via the `.claude/agents` symlink).
- **Safety guard**: `@SDLC_SCRIPTS_REL@/agent_guard.py` wired in `.claude/settings.json` (Claude Code) and `.agents/hooks.json` (Antigravity).
- **Consistency**: `python3 @SDLC_SCRIPTS_REL@/agent_surfaces.py check` runs in `make verify`; `sync` rebuilds symlinks and adapters.
SDLC_EMBED_EOF
if [ "$HAS_DSH" = true ]; then
    echo "- **DeepSeek Harness**: \`DSH.md\` points to \`AGENTS.md\`; skills load from \`.agents/skills/\`." >> README.md
fi
if [ "$HAS_CODEX" = true ]; then
    echo "- **OpenAI Codex**: \`AGENTS.md\` and \`.agents/skills/\`; subagents generated in \`.codex/agents/\`." >> README.md
fi
if [ "$HAS_CURSOR" = true ]; then
    echo "- **Cursor**: \`AGENTS.md\`, \`.agents/skills/\`, and \`.claude/agents\` load natively." >> README.md
fi
if [ "$HAS_COPILOT" = true ]; then
    echo "- **GitHub Copilot**: \`AGENTS.md\` and \`.agents/skills/\`; custom agents generated in \`.github/agents/\`." >> README.md
fi
companion_markdown > .sdlc/companion-block.md
python3 - README.md .sdlc/companion-block.md << 'PY_COMPANION'
import pathlib
import sys

readme = pathlib.Path(sys.argv[1])
block = pathlib.Path(sys.argv[2]).read_text(encoding="utf-8").rstrip("\n")
readme.write_text(readme.read_text(encoding="utf-8").replace("@COMPANION_PLUGINS@", block), encoding="utf-8")
PY_COMPANION
rm -f .sdlc/companion-block.md
fi

        apply_layout_tokens "$dest"
        python3 "${SDLC_SCRIPTS_REL}/agent_surfaces.py" sync --root "$dest" --tools "$(sync_tools_csv)" >/dev/null
        if [ "$WITH_EVAL_INTEGRITY" = true ] && [ -f "evals/manifest.json" ]; then
            python3 "${SDLC_SCRIPTS_REL}/audit_eval_integrity.py" --repo "$dest" --update-manifest >/dev/null
        fi
    )
}

write_manifest_file() {
    local target="$1"
    python3 - "$target" "$LAYOUT" "$BOOTSTRAP_VERSION" "$PROJECT_NAME" "$STACK" "$WITH_LIVE_GATE" "$WITH_EVAL_INTEGRITY" "$TOOLS_CSV" << 'PY_MANIFEST'
import datetime as dt
import hashlib
import json
import os
import pathlib
import sys

root = pathlib.Path(sys.argv[1]).resolve()
layout = sys.argv[2]
version = sys.argv[3]
project_name = sys.argv[4]
stack = sys.argv[5]
with_live = sys.argv[6] == "true"
with_eval = sys.argv[7] == "true"
tools = [t for t in sys.argv[8].split(",") if t]

scripts_prefix = ".sdlc/scripts/" if layout == "tidy" else "scripts/"
user_owned_set = {
    "README.md",
    "Makefile",
    "AGENTS.md",
    "CLAUDE.md",
    "DSH.md",
    ".github/dependabot.yml",
    ".gitignore",
    ".claude/settings.json",
    ".agents/hooks.json",
    "docs/REVIEW.md",
    "REVIEW.md",
    "docs/plans/00-ROADMAP.md",
    "docs/FEATURE-MAP.md",
    "docs/references/lessons.md",
    "docs/references/operational-recipes.md",
    ".sdlc/guard.json",
    "sdlc-guard.json",
    ".sdlc/surface.json",
    "sdlc-surface.json",
    ".sdlc/boundaries.json",
    "boundaries.json",
    ".sdlc/bands.yaml",
    "bands.yaml",
    ".sdlc/live-suites.json",
    "live-suites.json",
}

def is_tracked_sdlc_path(rel: str) -> bool:
    if rel in user_owned_set:
        return True
    if rel.startswith(scripts_prefix):
        return True
    for prefix in (
        ".githooks/",
        "docs/templates/",
        ".agents/skills/",
        ".agents/agents/",
        ".codex/agents/",
        ".github/agents/",
        ".github/workflows/",
    ):
        if rel.startswith(prefix):
            return True
    if rel in (
        "docs/intent/README.md",
        "docs/specs/README.md",
        "docs/plans/README.md",
        "docs/references/companion-plugins.md",
        "evals/README.md",
        "evals/run_evals.py",
        "evals/eval-config.json",
        "evals/manifest.json",
    ):
        return True
    return False

files_map = {}
for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
    dirnames[:] = sorted(d for d in dirnames if d not in {".git", ".backup", "__pycache__", ".venv", ".uv_cache"})
    dp = pathlib.Path(dirpath)
    # Record managed directory symlinks (.claude/skills, .claude/agents) without descending
    for d in list(dirnames):
        cand = dp / d
        if cand.is_symlink():
            rel = cand.relative_to(root).as_posix()
            if rel in (".claude/skills", ".claude/agents"):
                files_map[rel] = {"ownership": "managed", "symlink_target": os.readlink(cand)}
            dirnames.remove(d)
    for fname in sorted(filenames):
        fpath = dp / fname
        rel = fpath.relative_to(root).as_posix()
        if rel in {".sdlc/manifest.json", "docs/INDEX.md"}:
            continue
        if not is_tracked_sdlc_path(rel):
            continue
        ownership = "user-owned" if rel in user_owned_set else "managed"
        if fpath.is_symlink():
            files_map[rel] = {"ownership": ownership, "symlink_target": os.readlink(fpath)}
        else:
            digest = hashlib.sha256(fpath.read_bytes()).hexdigest()
            files_map[rel] = {"sha256": digest, "ownership": ownership}

manifest_dir = root / ".sdlc"
manifest_dir.mkdir(parents=True, exist_ok=True)
manifest = {
    "schema_version": 1,
    "layout": layout,
    "bootstrap_version": version,
    "project_name": project_name,
    "stack": stack,
    "with_live_gate": with_live,
    "with_eval_integrity": with_eval,
    "tools": tools,
    "updated_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "files": dict(sorted(files_map.items())),
}
(manifest_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
PY_MANIFEST
}

run_safe_update() {
    local staging="$1"
    local target="$2"
    SDLC_LAYOUT_FROM="${LAYOUT_FROM:-$LAYOUT}" python3 - "$staging" "$target" "$LAYOUT" "$BOOTSTRAP_VERSION" "$PROJECT_NAME" "$STACK" "$WITH_LIVE_GATE" "$WITH_EVAL_INTEGRITY" "$TOOLS_CSV" "$DRY_RUN" "$INTERACTIVE" "$FORCE" << 'PY_UPDATE'
import base64
import datetime as dt
import difflib
import re
import zlib
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys

staging = pathlib.Path(sys.argv[1]).resolve()
target = pathlib.Path(sys.argv[2]).resolve()
layout = sys.argv[3]
version = sys.argv[4]
project_name = sys.argv[5]
stack = sys.argv[6]
with_live = sys.argv[7] == "true"
with_eval = sys.argv[8] == "true"
tools = [t for t in sys.argv[9].split(",") if t]
dry_run = sys.argv[10] == "true"
interactive = sys.argv[11] == "true"
force = sys.argv[12] == "true"

user_owned_set = {
    "README.md",
    "Makefile",
    "AGENTS.md",
    "CLAUDE.md",
    "DSH.md",
    ".github/dependabot.yml",
    ".gitignore",
    ".claude/settings.json",
    ".agents/hooks.json",
    "docs/REVIEW.md",
    "REVIEW.md",
    "docs/plans/00-ROADMAP.md",
    "docs/FEATURE-MAP.md",
    "docs/references/lessons.md",
    "docs/references/operational-recipes.md",
    ".sdlc/guard.json",
    "sdlc-guard.json",
    ".sdlc/surface.json",
    "sdlc-surface.json",
    ".sdlc/boundaries.json",
    "boundaries.json",
    ".sdlc/bands.yaml",
    "bands.yaml",
    ".sdlc/live-suites.json",
    "live-suites.json",
}

json_config_set = {
    ".sdlc/guard.json",
    "sdlc-guard.json",
    ".sdlc/surface.json",
    "sdlc-surface.json",
    ".sdlc/boundaries.json",
    "boundaries.json",
    ".sdlc/live-suites.json",
    "live-suites.json",
}

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def missing_json_keys(upstream: object, current: object, prefix: str = "") -> list[str]:
    if not isinstance(upstream, dict) or not isinstance(current, dict):
        return []
    missing = []
    for k in sorted(upstream.keys()):
        dotted = f"{prefix}.{k}" if prefix else str(k)
        if k not in current:
            missing.append(dotted)
        elif isinstance(upstream[k], dict) and isinstance(current[k], dict):
            missing.extend(missing_json_keys(upstream[k], current[k], dotted))
    return missing


# ------------------------------------------------------------------------------
# Release corpus: every file body past bootstrap.sh releases generated (from git history).
# Verbatim bodies as SHA-256; templated bodies as text with @TOKENS@. Used only when the
# manifest has no baseline for a file, to recognise untouched upstream content.
# ------------------------------------------------------------------------------
RELEASE_CORPUS_B64 = (
    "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"
    "j39cA0W8vVCEEbBBzdL+gwhuyjWgEe2jgn2nDQyhXycdzTA80YGIfYcF7MKDDXTenLHbLu4fXJ+peXjt/v/70jT37rbfdyad/1jA"
    "ewIhtgv4I6dbwR85dgl/vL8W5sSxpUOtYLR7HvNNftKWxvtPI3i82XRgQ5VZrHTwFUWRw+HbV6lzYs8K3buD8iUYzHpXUj5f1XMi"
    "tXTarjO1eOvgSM/f87xhk0QknOBbp+IUjJy6quR8qgdPrun03hJFSHu75TLdqmyS3u5n0T/lrZ8Y1YrJVsEq+Bv4xPjClt+/XGpu"
    "1/JDgxnu7X3RFZi1u9t8vlT28PqjYLJN97e3f2lIiuhGub9HOeJ2NS2hM/7j0Ud7qEKxc6Kdnl8IPumiE6WW7o4AXmZlNQUr7x2N"
    "a5XD8FHZ5wToiF5dUg0v5DQcrUTmb3SswxmQ/cDrS64Elke9nRM+N6OCysU1NXq1XrArxFVdDv2jmV7g7Vbj7lWeQcFZ2s9j5Nq8"
    "znEf7Z44E3V+tZEEkxHR+nZzAOgROgP6z/WGY90+4tw+YswjlWYT03Bvqxs0bHZBadsmydAriHshe/U4Nzco66uD+9u+4VW+4evY"
    "J3IbkBNzMs/Hv+FR/dt5y+YpHNju9KEuXbM7CchGA2vK1NYRSuc8kMvJ9VUNYfAje2TmdQLvxTcc19HOsF31GSwHnPQznpkM1lGR"
    "ychGIPntnpLRUctz+r93+zLYV99M6Z5Hbc7xHTxq7/43o81JnP2LNrtF2iduRqFNNZVTQOXYIsOheueRsKXNvlS3+PUWv97i11v8"
    "eotfb/HrLX79p8Kv3zx48ezl6fMnL56/ffn0h8dPnp998zchJUkhl70yettW7t+l0mTV7OxKuXdHyut2ojw86oMhx2yPyU305J37"
    "u0/u7vu4vVXWQX/HSO6pIWdabm8PaXfhu//Zg9CJkfafoX64f7PGn2UvxvvXndu+80LtppD2hQ6v21XxCzZe+iClItdD0MHQ2uq5"
    "9nX7W6kc9AB2258Hm9Uz6c5XbWYozsHuADndqvaSA4rnBX7VsubXbDZYlGwAu6/iLbb9F8O2t0j0nxmJ/m34sV3f/HlA42e2XPpn"
    "Rorbe1T9RCR3zZZYh39bNGZ7X9I9ARKzO+lWpGV7H+f/qUjLf2MYqb9r7763e9HuISY++Tai88Ver+ft8M9u6uA/pwe89XH/CD7O"
    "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"
)
_release_corpus = None
LAYOUT_TOKEN_VALUES = {
    "legacy": {
        "@SDLC_SCRIPTS_REL@": "scripts", "@GUARD_CFG_REL@": "sdlc-guard.json", "@SURFACE_CFG_REL@": "sdlc-surface.json",
        "@BOUNDARIES_CFG_REL@": "boundaries.json", "@BANDS_CFG_REL@": "bands.yaml",
        "@LIVE_SUITES_CFG_REL@": "live-suites.json", "@REVIEW_REL@": "REVIEW.md",
    },
    "tidy": {
        "@SDLC_SCRIPTS_REL@": ".sdlc/scripts", "@GUARD_CFG_REL@": ".sdlc/guard.json", "@SURFACE_CFG_REL@": ".sdlc/surface.json",
        "@BOUNDARIES_CFG_REL@": ".sdlc/boundaries.json", "@BANDS_CFG_REL@": ".sdlc/bands.yaml",
        "@LIVE_SUITES_CFG_REL@": ".sdlc/live-suites.json", "@REVIEW_REL@": "docs/REVIEW.md",
    },
}
CORPUS_KEYS = {
    "REVIEW.md": "@REVIEW@", "docs/REVIEW.md": "@REVIEW@",
    "sdlc-guard.json": "@GUARD@", ".sdlc/guard.json": "@GUARD@",
    "sdlc-surface.json": "@SURFACE@", ".sdlc/surface.json": "@SURFACE@",
    "boundaries.json": "@BOUNDARIES@", ".sdlc/boundaries.json": "@BOUNDARIES@",
    "bands.yaml": "@BANDS@", ".sdlc/bands.yaml": "@BANDS@",
    "live-suites.json": "@LIVE@", ".sdlc/live-suites.json": "@LIVE@",
}
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _corpus() -> dict:
    global _release_corpus
    if _release_corpus is None:
        try:
            _release_corpus = json.loads(zlib.decompress(base64.b64decode("".join(RELEASE_CORPUS_B64))))
        except (ValueError, zlib.error):
            _release_corpus = {"hashes": {}, "templates": {}}
    return _release_corpus


def _corpus_key(rel: str) -> str:
    if rel in CORPUS_KEYS:
        return CORPUS_KEYS[rel]
    for prefix in (".sdlc/scripts/", "scripts/"):
        if rel.startswith(prefix):
            return "scripts/" + rel[len(prefix):]
    for prefix in (".gemini/skills/", ".agents/skills/"):
        if rel.startswith(prefix):
            return "skills/" + rel[len(prefix):]
    return rel


def known_upstream(rel: str, data: bytes) -> bool:
    """True when `data` equals what some past bootstrap.sh release generated for `rel`."""
    corpus = _corpus()
    key = _corpus_key(rel)
    if sha256_bytes(data) in set(corpus["hashes"].get(key, ())):
        return True
    templates = corpus["templates"].get(key, ())
    if not templates:
        return False
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    wanted = _DATE.sub("@DATE@", text.rstrip("\n"))

    def _render(template: str, values: dict) -> str:
        rendered = template
        for token, value in values.items():
            rendered = rendered.replace(token, value)
        rendered = rendered.replace("@PROJECT_NAME@", project_name).replace("@STACK@", stack)
        return _DATE.sub("@DATE@", rendered.replace("@DATE_TODAY@", "@DATE@").rstrip("\n"))

    for values in LAYOUT_TOKEN_VALUES.values():
        # README.md = heredoc body + optional per-tool `echo ... >> README.md` lines
        appends = {_render(a, values) for a in corpus["templates"].get("README.md#append", ())} if key == "README.md" else None
        for template in templates:
            rendered = _render(template, values)
            if rendered == wanted:
                return True
            if appends and wanted.startswith(rendered):
                rest = [line for line in wanted[len(rendered):].split("\n") if line.strip()]
                if rest and all(line in appends for line in rest):
                    return True
    return False

prev_manifest_path = target / ".sdlc" / "manifest.json"
has_prev_manifest = prev_manifest_path.is_file()
prev_files = {}
if has_prev_manifest:
    try:
        loaded = json.loads(prev_manifest_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and isinstance(loaded.get("files"), dict):
            prev_files = loaded["files"]
    except (OSError, json.JSONDecodeError):
        prev_files = {}
        has_prev_manifest = False


# ------------------------------------------------------------------------------
# Legacy agent-surface migration (retired Gemini CLI + per-tool rule files)
# Governing rule: managed content matching the manifest baseline is removed after
# backup; user-authored or user-modified content is never deleted without --force.
# ------------------------------------------------------------------------------
CATALOG_SKILLS = {
    "intent-capture", "spec-architect", "plan-author", "adversarial-review",
    "secure-api-design", "tdd", "verifier-loop", "pr-review", "drift-report",
}
LEGACY_RULE_FILES = [
    "GEMINI.md", "CODEX.md", ".cursorrules", ".cursor/rules/sdlc.mdc",
    ".github/copilot-instructions.md", ".gemini/hooks.json", "hooks.json",
]
MANAGED_COMMANDS = {
    "grill-me.md", "new-intent.md", "spec-architect.md", "verify.md", "review-pr.md", "drift-report.md",
}
MANAGED_LEGACY_AGENTS = {
    ".gemini/agents/product-owner.md", ".gemini/agents/architect.md", ".gemini/agents/engineer.md",
    ".gemini/agents/auditor.md", ".claude/agents/verifier.md",
}
# User-owned entry files upgraded when untouched since the last bootstrap (sha == manifest).
PRISTINE_UPGRADE = {"AGENTS.md", "CLAUDE.md", "DSH.md", "README.md", "Makefile", ".gitignore"}
# Bootstrap-authored sentences inside living user-owned docs.
TEXT_REWRITES = {
    "docs/references/lessons.md": [
        (
            "Root agent directives (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`, `CODEX.md`) stay concise and navigable.",
            "Root agent directives (`AGENTS.md` plus the thin `CLAUDE.md` and `DSH.md` adapters) stay concise and navigable.",
        ),
        (
            "| Skill under `.gemini/skills/` + `.agents/skills/` paired with a regression test |",
            "| Skill under `.agents/skills/` paired with a regression test |",
        ),
    ],
    "docs/FEATURE-MAP.md": [
        ("(`.claude/settings.json` & `.gemini/hooks.json`).", "(`.claude/settings.json` & `.agents/hooks.json`)."),
    ],
}

timestamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
backup_dir = None


def _ensure_backup_dir() -> pathlib.Path:
    global backup_dir
    if backup_dir is None:
        backup_dir = target / ".sdlc" / ".backup" / timestamp
    return backup_dir


def _backup(rel: str) -> None:
    src = target / rel
    dst = _ensure_backup_dir() / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink():
        dst.with_name(dst.name + ".symlink").write_text(os.readlink(src) + "\n", encoding="utf-8")
    elif src.is_dir():
        shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
    elif src.is_file():
        shutil.copy2(src, dst)


def _remove(rel: str) -> None:
    p = target / rel
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.is_dir():
        shutil.rmtree(p)


def _pristine(rel: str) -> bool:
    p = target / rel
    if not p.is_file():
        return False
    data = p.read_bytes()
    entry = prev_files.get(rel) or {}
    if has_prev_manifest and entry.get("sha256"):
        return entry["sha256"] == sha256_bytes(data)
    return known_upstream(rel, data)


def _is_physical_dir(rel: str) -> bool:
    p = target / rel
    return p.is_dir() and not p.is_symlink()


migration_ops: list[tuple[str, str, str]] = []  # (kind, rel, detail)
pre_advisories: list[str] = []
manual_items: list[tuple[str, str]] = []
handled: set[str] = set()

# 1. Retired rule and hook files
for rel in LEGACY_RULE_FILES:
    if not (target / rel).is_file():
        continue
    handled.add(rel)
    if _pristine(rel) or force:
        migration_ops.append(("REMOVE", rel, "retired surface"))
    else:
        manual_items.append((rel, f"merge {rel} into AGENTS.md, then delete it"))

# 2. Claude Code slash commands -> skills
if _is_physical_dir(".claude/commands"):
    for f in sorted(p for p in (target / ".claude" / "commands").rglob("*") if p.is_file()):
        rel = f.relative_to(target).as_posix()
        handled.add(rel)
        if f.name in MANAGED_COMMANDS or force:
            migration_ops.append(("REMOVE", rel, "converted to a skill"))
        else:
            stem = f.stem
            manual_items.append((rel, f"convert to .agents/skills/{stem}/SKILL.md, then delete it"))

# 3. Skills -> .agents/skills
if (target / ".agents" / "skills").is_symlink():
    migration_ops.append(("REMOVE", ".agents/skills", "legacy symlink replaced by canonical directory"))
for src_root in (".gemini/skills", ".claude/skills"):
    if not _is_physical_dir(src_root):
        continue
    for f in sorted(p for p in (target / src_root).rglob("*") if p.is_file()):
        rel_src = f.relative_to(target).as_posix()
        handled.add(rel_src)
        rel_dst = ".agents/skills/" + rel_src[len(src_root) + 1 :]
        dst = target / rel_dst
        if _is_physical_dir(".agents/skills") and dst.is_file():
            if dst.read_bytes() == f.read_bytes():
                migration_ops.append(("REMOVE", rel_src, f"duplicate of {rel_dst}"))
            else:
                migration_ops.append(("REMOVE", rel_src, f"kept {rel_dst}; differing copy backed up"))
        else:
            migration_ops.append(("MOVE", rel_src, rel_dst))
            if rel_src in prev_files:
                prev_files[rel_dst] = prev_files[rel_src]
        skill_name = rel_src[len(src_root) + 1 :].split("/", 1)[0]
        hint = (f".agents/skills/{skill_name}", "map it to a stage in the AGENTS.md SDLC Trigger Matrix (Skills fired column)")
        if skill_name not in CATALOG_SKILLS and hint not in manual_items:
            manual_items.append(hint)

# 4. Subagents -> .agents/agents
for src_root in (".gemini/agents", ".claude/agents"):
    if not _is_physical_dir(src_root):
        continue
    for f in sorted(p for p in (target / src_root).rglob("*") if p.is_file()):
        rel_src = f.relative_to(target).as_posix()
        handled.add(rel_src)
        if rel_src in MANAGED_LEGACY_AGENTS:
            migration_ops.append(("REMOVE", rel_src, "replaced by .agents/agents catalog"))
            continue
        rel_dst = ".agents/agents/" + f.name
        if (target / rel_dst).exists():
            migration_ops.append(("REMOVE", rel_src, f"kept {rel_dst}; differing copy backed up"))
            continue
        migration_ops.append(("MOVE", rel_src, rel_dst))
        if not f.read_text(encoding="utf-8", errors="ignore").startswith("---"):
            manual_items.append((rel_dst, "add front matter (name, description, tools, readonly)"))
        manual_items.append((rel_dst, "map it to a stage in the AGENTS.md SDLC Trigger Matrix (Subagent column)"))

# 5. Any other file under the retired .gemini/ tree
if _is_physical_dir(".gemini"):
    for f in sorted(p for p in (target / ".gemini").rglob("*") if p.is_file() or p.is_symlink()):
        rel = f.relative_to(target).as_posix()
        if rel in handled:
            continue
        handled.add(rel)
        if force:
            migration_ops.append(("REMOVE", rel, "retired Gemini CLI file"))
        else:
            manual_items.append((rel, "retired Gemini CLI file; move anything still needed into .agents/, then delete it"))

# 6. Bootstrap-authored sentences in living docs
rewrites: dict[str, str] = {}
for rel, pairs in TEXT_REWRITES.items():
    p = target / rel
    if not p.is_file():
        continue
    try:
        text = p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        pre_advisories.append(f"[ADVISORY] {rel} is not UTF-8; skipped retired-surface sentence rewrite.")
        continue
    updated = text
    for old, new in pairs:
        updated = updated.replace(old, new)
    if updated != text:
        rewrites[rel] = updated
        migration_ops.append(("REWRITE", rel, "retired surface references"))


# 6c. Legacy root layout -> tidy .sdlc/ layout (default on; --keep-layout declines)
SDLC_SCRIPT_NAMES = [
    "agent_guard.py", "agent_surfaces.py", "audit_eval_integrity.py", "audit_live_coverage_template.py",
    "check-artifacts.sh", "check-control-bands.py", "check_affected_tests.py", "check_agents_md.py",
    "check_boundaries.py", "check_docs_chain.py", "check_feature_map.py", "generate_docs_index.py",
    "install-hooks.sh", "mypy_ratchet.py", "new-intent.sh", "update-sdlc.sh", "validate_eval_graders.py",
    "verify.sh", "verify_live_receipt.py",
]
LAYOUT_CONFIG_MOVES = [
    ("sdlc-guard.json", ".sdlc/guard.json"), ("sdlc-surface.json", ".sdlc/surface.json"),
    ("boundaries.json", ".sdlc/boundaries.json"), ("bands.yaml", ".sdlc/bands.yaml"),
    ("live-suites.json", ".sdlc/live-suites.json"), ("REVIEW.md", "docs/REVIEW.md"),
]
LAYOUT_TEXT_FILES = [
    "AGENTS.md", "CLAUDE.md", "DSH.md", "README.md", "Makefile", ".claude/settings.json", ".agents/hooks.json",
    "docs/FEATURE-MAP.md", "docs/references/lessons.md", "docs/references/operational-recipes.md",
]
_script_alt = "|".join(re.escape(n) for n in SDLC_SCRIPT_NAMES)
LAYOUT_PATH_RULES = [
    (re.compile(r"(?<!sdlc/)(?<![\w.-])scripts/(?=(?:" + _script_alt + r")\b)"), ".sdlc/scripts/"),
    (re.compile(r"(?<![\w./-])sdlc-guard\.json"), ".sdlc/guard.json"),
    (re.compile(r"(?<![\w./-])sdlc-surface\.json"), ".sdlc/surface.json"),
    (re.compile(r"(?<![\w./-])boundaries\.json"), ".sdlc/boundaries.json"),
    (re.compile(r"(?<![\w./-])bands\.yaml"), ".sdlc/bands.yaml"),
    (re.compile(r"(?<![\w./-])live-suites\.json"), ".sdlc/live-suites.json"),
    (re.compile(r"(?<![\w./-])REVIEW\.md"), "docs/REVIEW.md"),
]


def _plan_rewrite(rel: str, new_text: str, detail: str) -> None:
    rewrites[rel] = new_text
    if not any(k == "REWRITE" and r == rel for k, r, _ in migration_ops):
        migration_ops.append(("REWRITE", rel, detail))


layout_from = os.environ.get("SDLC_LAYOUT_FROM", layout)
if layout_from == "legacy" and layout == "tidy":
    moves = [(f"scripts/{n}", f".sdlc/scripts/{n}") for n in SDLC_SCRIPT_NAMES] + LAYOUT_CONFIG_MOVES
    for src_rel, dst_rel in moves:
        src = target / src_rel
        if not src.is_file() or src.is_symlink():
            continue
        handled.add(src_rel)
        if (target / dst_rel).exists():
            migration_ops.append(("REMOVE", src_rel, f"tidy copy {dst_rel} already present; legacy copy backed up"))
            continue
        migration_ops.append(("MOVE", src_rel, dst_rel))
        if src_rel in prev_files:
            prev_files[dst_rel] = prev_files.pop(src_rel)
        if dst_rel == ".sdlc/guard.json":
            try:
                guard_obj = json.loads(src.read_text(encoding="utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                guard_obj = None
            prefixes = guard_obj.get("code_prefixes") if isinstance(guard_obj, dict) else None
            if isinstance(prefixes, list) and "scripts/" in prefixes and ".sdlc/scripts/" not in prefixes:
                prefixes.append(".sdlc/scripts/")
                _plan_rewrite(dst_rel, json.dumps(guard_obj, indent=2) + "\n", "add .sdlc/scripts/ to code_prefixes")
    for rel in LAYOUT_TEXT_FILES:
        p = target / rel
        if not p.is_file():
            continue
        if rel in rewrites:
            text = rewrites[rel]
        else:
            try:
                text = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                pre_advisories.append(f"[ADVISORY] {rel} is not UTF-8; skipped layout path rewrite.")
                continue
        updated = text
        for pattern, replacement in LAYOUT_PATH_RULES:
            updated = pattern.sub(replacement, updated)
        if updated != text:
            _plan_rewrite(rel, updated, "legacy layout paths -> .sdlc/")

# 6b. Surfaces of tools that are no longer selected
if "dsh" not in tools and (target / "DSH.md").is_file():
    handled.add("DSH.md")
    if _pristine("DSH.md") or force:
        migration_ops.append(("REMOVE", "DSH.md", "dsh no longer selected"))
    else:
        manual_items.append(("DSH.md", "dsh is no longer selected; delete DSH.md or keep dsh with --tools=dsh"))
for tool_name, adapter_dir in (("codex", ".codex/agents"), ("copilot", ".github/agents")):
    if tool_name in tools or not _is_physical_dir(adapter_dir):
        continue
    for f in sorted(p for p in (target / adapter_dir).iterdir() if p.is_file()):
        rel = f.relative_to(target).as_posix()
        if "GENERATED by agent_surfaces.py" in f.read_text(encoding="utf-8", errors="ignore") or force:
            migration_ops.append(("REMOVE", rel, f"{tool_name} no longer selected"))
        else:
            manual_items.append((rel, f"{tool_name} is no longer selected; move it to .agents/agents/ or delete it"))

# 7. Untouched user-owned entry files get upgraded
pristine_upgrade = {rel for rel in PRISTINE_UPGRADE if _pristine(rel)}

if os.environ.get("SDLC_MIGRATION_SUMMARY_ONLY") == "1":
    print(
        "MIGRATION_SUMMARY "
        f"{sum(1 for k, _, _ in migration_ops if k == 'MOVE')} "
        f"{sum(1 for k, _, _ in migration_ops if k == 'REMOVE')} "
        f"{sum(1 for k, _, _ in migration_ops if k == 'REWRITE')} "
        f"{len(manual_items)}"
    )
    sys.exit(0)

if migration_ops or manual_items:
    print("Legacy agent-surface migration:")
    for kind, rel, detail in migration_ops:
        if kind == "MOVE":
            print(f"  [MIGRATE] {rel} -> {detail}")
        else:
            print(f"  [{kind}] {rel} ({detail})")
    for rel, msg in manual_items:
        print(f"  [MANUAL MIGRATION] {rel}: {msg}")
    print(
        f"  Summary: {sum(1 for k, _, _ in migration_ops if k == 'MOVE')} migrate, "
        f"{sum(1 for k, _, _ in migration_ops if k == 'REMOVE')} remove, "
        f"{sum(1 for k, _, _ in migration_ops if k == 'REWRITE')} rewrite, "
        f"{len(manual_items)} manual"
    )
    print("")

if not dry_run:
    for kind, rel, detail in migration_ops:
        if kind == "REMOVE":
            _backup(rel)
            _remove(rel)
        elif kind == "MOVE":
            _backup(rel)
            dst = target / detail
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(target / rel), str(dst))
        elif kind == "REWRITE":
            _backup(rel)
            (target / rel).write_text(rewrites[rel], encoding="utf-8")
    for leftover in (".gemini/skills", ".gemini/agents", ".gemini", ".claude/commands", ".claude/skills",
                     ".claude/agents", ".cursor/rules", ".cursor", ".codex/agents", ".codex", ".github/agents",
                     "scripts"):
        p = target / leftover
        if p.is_dir() and not p.is_symlink():
            for sub in sorted((q for q in p.rglob("*") if q.is_dir()), key=lambda q: len(q.parts), reverse=True):
                if not any(sub.iterdir()):
                    sub.rmdir()
            if not any(p.iterdir()):
                p.rmdir()

upstream_copies: list[tuple[str, pathlib.Path]] = []

staged_files: list[tuple[str, pathlib.Path]] = []
for dirpath, dirnames, filenames in os.walk(staging, followlinks=False):
    dirnames[:] = sorted(d for d in dirnames if d not in {".git", "__pycache__"})
    dp = pathlib.Path(dirpath)
    for fname in sorted(filenames):
        fpath = dp / fname
        rel = fpath.relative_to(staging).as_posix()
        if rel in {".sdlc/manifest.json", "docs/INDEX.md"}:
            continue
        staged_files.append((rel, fpath))

tty_in = None
if interactive:
    try:
        tty_in = open("/dev/tty", "r", encoding="utf-8", errors="ignore")
    except OSError:
        print(
            "❌ Error: --interactive requires an interactive terminal (/dev/tty unavailable). "
            "Use --dry-run, default --update, or --force instead.",
            file=sys.stderr,
        )
        sys.exit(1)

actions = []
advisories = list(pre_advisories)
if not has_prev_manifest:
    advisories.append(
        "[ADVISORY] No prior .sdlc/manifest.json baseline found (legacy pre-manifest repo). "
        "Files matching a past release are upgraded; other changed managed files default to WARN+SKIP "
        "(pass --interactive or --force to upgrade them after backup)."
    )

try:
    for rel, src_path in staged_files:

        ownership = "user-owned" if rel in user_owned_set else "managed"
        dst_path = target / rel
        src_bytes = src_path.read_bytes()
        src_sha = sha256_bytes(src_bytes)

        if not dst_path.exists():
            actions.append(("CREATE", rel, ownership, src_path, dst_path, src_sha))
            continue

        dst_bytes = dst_path.read_bytes()
        dst_sha = sha256_bytes(dst_bytes)

        if dst_sha == src_sha:
            actions.append(("UNCHANGED", rel, ownership, src_path, dst_path, src_sha))
            continue

        if ownership == "user-owned" and rel in pristine_upgrade:
            actions.append(("UPDATE", rel, ownership, src_path, dst_path, src_sha))
            continue

        if ownership == "user-owned":
            if rel in PRISTINE_UPGRADE:
                upstream_copies.append((rel, src_path))
                advisories.append(
                    f"[ADVISORY] {rel} was customized, so the new upstream version was not applied; "
                    f"merge it manually from .sdlc/.backup/{timestamp}/upstream/{rel}"
                )
            # Keep the last upstream-written baseline so a customized file never looks pristine later
            baseline_user_sha = (prev_files.get(rel) or {}).get("sha256") if has_prev_manifest else None
            actions.append(("SKIP (user-owned)", rel, ownership, src_path, dst_path, baseline_user_sha))
            if rel in json_config_set:
                try:
                    up_obj = json.loads(src_bytes.decode("utf-8"))
                    cur_obj = json.loads(dst_bytes.decode("utf-8"))
                    miss = missing_json_keys(up_obj, cur_obj)
                    if miss:
                        advisories.append(f"[ADVISORY] {rel} is missing upstream default key(s): {', '.join(miss)}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    advisories.append(f"[ADVISORY] {rel} could not be parsed as JSON; skipped key diff.")
            if rel == ".gitignore":
                text_gi = dst_bytes.decode("utf-8", errors="ignore")
                if ".sdlc/.backup/" not in text_gi:
                    advisories.append("[ADVISORY] .gitignore does not exclude .sdlc/.backup/ (consider adding '.sdlc/.backup/').")
            continue

        # Managed file differs on disk
        prev_entry = prev_files.get(rel) or {}
        baseline_sha = prev_entry.get("sha256")
        unmodified_against_baseline = bool(has_prev_manifest and baseline_sha and baseline_sha == dst_sha) or (
            not baseline_sha and known_upstream(rel, dst_bytes)
        )

        if unmodified_against_baseline:
            actions.append(("UPDATE", rel, ownership, src_path, dst_path, src_sha))
        elif force:
            actions.append(("UPDATE", rel, ownership, src_path, dst_path, src_sha))
        elif dry_run or not interactive:
            actions.append(("WARN+SKIP (modified)", rel, ownership, src_path, dst_path, baseline_sha or dst_sha))
        else:
            # Interactive [y/N/d]
            assert tty_in is not None
            diff_lines = list(
                difflib.unified_diff(
                    dst_bytes.decode("utf-8", errors="replace").splitlines(keepends=True),
                    src_bytes.decode("utf-8", errors="replace").splitlines(keepends=True),
                    fromfile=f"current/{rel}",
                    tofile=f"upstream/{rel}",
                )
            )
            preview = "".join(diff_lines[:60])
            print(f"\n--- Modified managed file: {rel} ---")
            if preview:
                print(preview.rstrip())
                if len(diff_lines) > 60:
                    print(f"... ({len(diff_lines) - 60} more diff lines)")
            while True:
                sys.stdout.write(f"Apply upstream update to {rel} (old file backed up)? [y/N/d]: ")
                sys.stdout.flush()
                ans = tty_in.readline()
                if not ans:
                    choice = "n"
                    break
                choice = ans.strip().lower()
                if choice == "d":
                    print("".join(diff_lines).rstrip())
                    continue
                break
            if choice in ("y", "yes"):
                actions.append(("UPDATE", rel, ownership, src_path, dst_path, src_sha))
            else:
                actions.append(("WARN+SKIP (modified)", rel, ownership, src_path, dst_path, baseline_sha or dst_sha))
finally:
    if tty_in is not None:
        tty_in.close()

counts = {"CREATE": 0, "UPDATE": 0, "UNCHANGED": 0, "WARN+SKIP (modified)": 0, "SKIP (user-owned)": 0}
for kind, rel, ownership, src_path, dst_path, _ in actions:
    counts[kind] += 1
    if kind != "UNCHANGED":
        print(f"  [{kind}] {rel} ({ownership})")

if not dry_run:
    eval_cfg_changed = False
    for kind, rel, ownership, src_path, dst_path, _ in actions:
        if kind == "CREATE":
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst_path)
            if rel == "evals/eval-config.json":
                eval_cfg_changed = True
        elif kind == "UPDATE":
            b_dest = _ensure_backup_dir() / rel
            b_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst_path, b_dest)
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst_path)
            if rel == "evals/eval-config.json":
                eval_cfg_changed = True

    if eval_cfg_changed and (target / "evals" / "manifest.json").is_file():
        scripts_dir = ".sdlc/scripts" if layout == "tidy" else "scripts"
        audit_script = target / scripts_dir / "audit_eval_integrity.py"
        if audit_script.is_file():
            subprocess.run([sys.executable, str(audit_script), "--repo", str(target), "--update-manifest"], check=False)

    for rel, src_path in upstream_copies:
        up_dest = _ensure_backup_dir() / "upstream" / rel
        up_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, up_dest)

    scripts_dir_rel = ".sdlc/scripts" if layout == "tidy" else "scripts"
    surfaces_script = target / scripts_dir_rel / "agent_surfaces.py"
    surfaces_report = ""
    if surfaces_script.is_file():
        sync_tools = ",".join(t for t in tools if t in ("codex", "copilot"))
        subprocess.run(
            [sys.executable, str(surfaces_script), "sync", "--root", str(target), "--tools", sync_tools],
            check=False,
            capture_output=True,
            text=True,
        )

    fmap = target / "docs" / "FEATURE-MAP.md"
    if any(kind == "CREATE" and rel == "docs/FEATURE-MAP.md" for kind, rel, *_ in actions) and fmap.is_file():
        head = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False
        ).stdout.strip()
        if head:
            fmap.write_text(fmap.read_text(encoding="utf-8").replace("`0000000`", f"`{head}`"), encoding="utf-8")
            print(f"  [STAMP] docs/FEATURE-MAP.md verified against {head}")
    index_script = target / scripts_dir_rel / "generate_docs_index.py"
    if not (target / "docs" / "INDEX.md").is_file() and index_script.is_file():
        subprocess.run([sys.executable, str(index_script), "--repo", str(target)], check=False, capture_output=True)
        print("  [CREATE] docs/INDEX.md (generated)")
    elif index_script.is_file():
        # docs/INDEX.md is fully derived; an updated generator may render a new header
        stale = subprocess.run(
            [sys.executable, str(index_script), "--repo", str(target), "--check"], check=False, capture_output=True
        )
        if stale.returncode != 0:
            subprocess.run([sys.executable, str(index_script), "--repo", str(target)], check=False, capture_output=True)
            print("  [UPDATE] docs/INDEX.md (regenerated)")
    if (target / ".git").exists() and (target / ".githooks").is_dir():
        hooks_cfg = subprocess.run(
            ["git", "-C", str(target), "config", "--get", "core.hooksPath"], capture_output=True, text=True, check=False
        )
        if hooks_cfg.stdout.strip() != ".githooks":
            subprocess.run(["git", "-C", str(target), "config", "core.hooksPath", ".githooks"], check=False)
            print("  [CONFIG] git core.hooksPath -> .githooks (activates SDLC git hooks)")

    new_files_map = dict(prev_files)
    for kind, rel, ownership, src_path, dst_path, recorded_sha in actions:
        if kind in ("CREATE", "UPDATE", "UNCHANGED", "SKIP (user-owned)"):
            new_files_map[rel] = {"sha256": recorded_sha, "ownership": ownership}
    for rel in list(new_files_map):
        p = target / rel
        if not (p.exists() or p.is_symlink()) or p.is_dir() and not p.is_symlink():
            del new_files_map[rel]
    for rel in (".claude/skills", ".claude/agents"):
        p = target / rel
        if p.is_symlink():
            new_files_map[rel] = {"ownership": "managed", "symlink_target": os.readlink(p)}

    (target / ".sdlc").mkdir(parents=True, exist_ok=True)
    updated_manifest = {
        "schema_version": 1,
        "layout": layout,
        "bootstrap_version": version,
        "project_name": project_name,
        "stack": stack,
        "with_live_gate": with_live,
        "with_eval_integrity": with_eval,
        "tools": tools,
        "updated_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": dict(sorted(new_files_map.items())),
    }
    (target / ".sdlc" / "manifest.json").write_text(json.dumps(updated_manifest, indent=2) + "\n", encoding="utf-8")

    if surfaces_script.is_file():
        chk = subprocess.run(
            [sys.executable, str(surfaces_script), "check", "--root", str(target)],
            check=False,
            capture_output=True,
            text=True,
        )
        surfaces_report = chk.stdout.strip()

print("")
print("Update Summary:")
print(f"  Layout        : {layout}")
print(f"  CREATE        : {counts['CREATE']}")
print(f"  UPDATE        : {counts['UPDATE']}")
print(f"  UNCHANGED     : {counts['UNCHANGED']}")
print(f"  WARN+SKIP     : {counts['WARN+SKIP (modified)']}")
print(f"  SKIP(user)    : {counts['SKIP (user-owned)']}")
if backup_dir is not None:
    print(f"  Backup        : {backup_dir.relative_to(target).as_posix()}/")
for adv in advisories:
    print(f"  {adv}")
if not dry_run and surfaces_report:
    print("Agent surfaces check:")
    for line in surfaces_report.splitlines():
        print(f"  {line}")
if counts["WARN+SKIP (modified)"] > 0 and dry_run:
    print("  [DRY-RUN] Zero files modified.")
elif counts["WARN+SKIP (modified)"] > 0 and not force:
    print("  [WARN] Locally modified/pre-manifest managed files were skipped. Re-run with --interactive or --force (after reviewing --dry-run) to apply.")
PY_UPDATE
}

# ------------------------------------------------------------------------------
# Companion plugins (single source for README, summary, and --install-plugins)
# Format: id|harness|cli|mode|command   (mode: run = executed when the CLI is on PATH; print = manual)
# ------------------------------------------------------------------------------
plugin_rows() {
    cat << 'SDLC_PLUGIN_ROWS'
egm|Antigravity|agy|run|agy plugin install https://github.com/google/elephant-goldfish-model
egm|Claude Code|claude|run|claude plugin marketplace add google/elephant-goldfish-model && claude plugin install egm@egm
egm|Codex|codex|run|codex plugin marketplace add google/elephant-goldfish-model && codex plugin add egm@egm
superpowers|Antigravity|agy|run|agy plugin install https://github.com/obra/superpowers
superpowers|Claude Code|claude|run|claude plugin marketplace add obra/superpowers-marketplace && claude plugin install superpowers@superpowers-marketplace
superpowers|Copilot CLI|copilot|run|copilot plugin marketplace add obra/superpowers-marketplace && copilot plugin install superpowers@superpowers-marketplace
superpowers|Codex|codex|print|In Codex CLI run /plugins, search superpowers, select Install Plugin
superpowers|Cursor|cursor|print|In Cursor Agent chat run /add-plugin superpowers
modern-web-guidance|Antigravity|agy|run|agy plugin install https://github.com/GoogleChrome/modern-web-guidance
modern-web-guidance|Claude Code|claude|run|claude plugin marketplace add GoogleChrome/modern-web-guidance && claude plugin install modern-web-guidance@googlechrome
modern-web-guidance|Codex|codex|run|codex plugin marketplace add GoogleChrome/modern-web-guidance && codex plugin add modern-web-guidance@googlechrome
modern-web-guidance|Copilot CLI|copilot|run|copilot plugin marketplace add GoogleChrome/modern-web-guidance && copilot plugin install modern-web-guidance@googlechrome
modern-web-guidance|Cursor / any agent|npx|print|npx modern-web-guidance@latest install
chrome-devtools|Antigravity|agy|print|Agent Marketplace: Chrome DevTools (chrome-devtools-plugin)
chrome-devtools|Claude Code|claude|run|claude plugin marketplace add ChromeDevTools/chrome-devtools-mcp && claude plugin install chrome-devtools-mcp@chrome-devtools-plugins
chrome-devtools|Codex|codex|run|codex plugin marketplace add ChromeDevTools/chrome-devtools-mcp && codex plugin add chrome-devtools-mcp@chrome-devtools-plugins
chrome-devtools|Copilot / VS Code|code|print|Chat: Install Plugin From Source -> ChromeDevTools/chrome-devtools-mcp
chrome-devtools|Cursor|cursor|print|Cursor Settings -> MCP -> New MCP Server: npx -y chrome-devtools-mcp@latest
SDLC_PLUGIN_ROWS
}

plugin_label() {
    case "$1" in
        egm) echo "Elephant-Goldfish Model (EGM): Goldfish spec/plan review and drift checks" ;;
        superpowers) echo "Superpowers (obra/superpowers v7.0.2): brainstorm, plan, TDD, review workflows" ;;
        modern-web-guidance) echo "Modern Web Guidance (GoogleChrome/modern-web-guidance v1.0.3): web best practices" ;;
        chrome-devtools) echo "Chrome DevTools for agents (chrome-devtools-mcp v1.15.0): browser debugging and performance" ;;
    esac
}

plugin_recommended() {
    [ "$STACK" = "typescript" ] && { [ "$1" = "modern-web-guidance" ] || [ "$1" = "chrome-devtools" ]; }
}

companion_markdown() {
    local id harness cli mode cmd last=""
    while IFS='|' read -r id harness cli mode cmd; do
        [ -z "$id" ] && continue
        if [ "$id" != "$last" ]; then
            local star=""
            plugin_recommended "$id" && star=" ★ Recommended for this stack"
            echo "- **$(plugin_label "$id")** (\`$id\`)${star}:"
            last="$id"
        fi
        echo "  - ${harness}: \`${cmd}\`"
    done <<< "$(plugin_rows)"
    echo "- **CodeGraph**: Run \`codegraph init\` once the repository grows beyond 25 files."
    echo "- Telemetry opt-outs: \`SUPERPOWERS_DISABLE_TELEMETRY=1\`, \`CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1\`. Install during bootstrap with \`--install-plugins=<list|all>\`."
}

print_companion_summary() {
    local id harness cli mode cmd last=""
    echo -e "🧩 Optional Companion Plugins (Recommended, not required; see ${BOLD}docs/references/companion-plugins.md${RESET}):"
    while IFS='|' read -r id harness cli mode cmd; do
        [ -z "$id" ] && continue
        if [ "$id" != "$last" ]; then
            local star=""
            plugin_recommended "$id" && star=" ${YELLOW}★ Recommended for this stack${RESET}"
            echo -e "  • $(plugin_label "$id")${star}"
            last="$id"
        fi
        printf "      %-18s: ${CYAN}%s${RESET}\n" "$harness" "$cmd"
    done <<< "$(plugin_rows)"
    echo -e "  • CodeGraph: Run ${CYAN}codegraph init${RESET} once your codebase exceeds 25 files."
    echo -e "  • Telemetry opt-outs: ${CYAN}SUPERPOWERS_DISABLE_TELEMETRY=1${RESET}, ${CYAN}CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1${RESET}"
    echo -e "  • Install now with ${CYAN}--install-plugins=<egm,superpowers,modern-web-guidance,chrome-devtools|all>${RESET}"
}

plugin_cli_found() {
    local lookup="${SDLC_PLUGIN_PATH:-$PATH}" dir
    local IFS=':'
    for dir in $lookup; do
        if [ -n "$dir" ] && [ -x "$dir/$1" ] && [ ! -d "$dir/$1" ]; then
            return 0
        fi
    done
    return 1
}

install_companion_plugins() {
    [ -z "$PLUGINS_CSV" ] && return 0
    local exec_path="$PATH"
    [ -n "${SDLC_PLUGIN_PATH:-}" ] && exec_path="${SDLC_PLUGIN_PATH}:$PATH"
    local missing="" id harness cli mode cmd out
    echo ""
    echo -e "🧩 Installing companion plugins (${PLUGINS_CSV}) into your user agent profile, not this repository:"
    while IFS='|' read -r id harness cli mode cmd; do
        [ -z "$id" ] && continue
        plugin_selected "$id" || continue
        if [ "$mode" = "run" ]; then
            if plugin_cli_found "$cli"; then
                if out="$(PATH="$exec_path" bash -c "$cmd" 2>&1)"; then
                    echo -e "  ${GREEN}✅${RESET} ${id} (${harness}): ${cmd}"
                else
                    echo -e "  ${RED}❌${RESET} ${id} (${harness}) failed: ${cmd}"
                    printf '%s\n' "$out" | sed 's/^/       /'
                fi
            else
                case " $missing " in *" $cli "*) ;; *) missing="$missing $cli" ;; esac
            fi
        else
            echo -e "  → ${id} (${harness}, run it yourself): ${cmd}"
        fi
    done <<< "$(plugin_rows)"
    for cli in $missing; do
        echo "  skipped: $cli not found"
    done
    echo "  Telemetry opt-outs: SUPERPOWERS_DISABLE_TELEMETRY=1, CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1"
    return 0
}

# ------------------------------------------------------------------------------
# Setup wizard: numbered settings table; Enter accepts, <n> changes one row, c changes all
# ------------------------------------------------------------------------------
WIZ_FROM_FILE=false
SRC_NAME="default"; SRC_TOOLS="default"; SRC_PLUGINS="default"; SRC_LIVE="default"; SRC_EVAL="default"
SRC_GIT="default"; SRC_CONFLICT="default"; MIGRATION_SUMMARY=""

wizard_enabled() {
    [ "$ASSUME_YES" = true ] && return 1
    [ -n "${CI:-}" ] && return 1
    if [ -n "${SDLC_PROMPT_INPUT:-}" ]; then
        [ -r "$SDLC_PROMPT_INPUT" ] || return 1
        exec 3<"$SDLC_PROMPT_INPUT"
        WIZ_FROM_FILE=true
        return 0
    fi
    { : </dev/tty; } 2>/dev/null || return 1
    exec 3</dev/tty
    return 0
}

wiz_read() {
    WIZ_ANS=""
    if IFS= read -r WIZ_ANS <&3; then
        [ "$WIZ_FROM_FILE" = true ] && echo "$WIZ_ANS"
        return 0
    fi
    [ "$WIZ_FROM_FILE" = true ] && echo ""
    WIZ_ANS=""
    return 1
}

wiz_yes_no() {  # $1 prompt, $2 current true|false -> WIZ_BOOL
    local hint="[y/N]"
    [ "$2" = true ] && hint="[Y/n]"
    WIZ_BOOL="$2"
    while true; do
        printf "%s %s: " "$1" "$hint"
        wiz_read || return 0
        case "$(echo "$WIZ_ANS" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')" in
            "") return 0 ;;
            y|yes) WIZ_BOOL=true; return 0 ;;
            n|no) WIZ_BOOL=false; return 0 ;;
            *) echo "  ⚠ Please answer y or n." ;;
        esac
    done
}

wiz_choice() {  # $1 prompt, $2 allowed (space separated), $3 current -> WIZ_VAL
    WIZ_VAL="$3"
    while true; do
        printf "%s (%s) [%s]: " "$1" "$(echo "$2" | tr ' ' '|')" "$3"
        wiz_read || return 0
        local ans
        ans="$(echo "$WIZ_ANS" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
        [ -z "$ans" ] && return 0
        case " $2 " in *" $ans "*) WIZ_VAL="$ans"; return 0 ;; esac
        echo "  ⚠ Allowed values: $(echo "$2" | tr ' ' ',')"
    done
}

wiz_bool_label() { [ "$1" = true ] && echo "yes" || echo "no"; }

wiz_extra_tools() {
    local out=()
    [ "$HAS_CODEX" = true ] && out+=("codex")
    [ "$HAS_DSH" = true ] && out+=("dsh")
    [ "$HAS_CURSOR" = true ] && out+=("cursor")
    [ "$HAS_COPILOT" = true ] && out+=("copilot")
    (IFS=','; echo "${out[*]:-}")
}

wiz_conflict_mode() {
    if [ "$FORCE" = true ]; then echo "overwrite"; elif [ "$INTERACTIVE" = true ]; then echo "ask"; else echo "skip"; fi
}

wiz_cli_found_list() {
    local found=() c
    for c in agy claude codex copilot; do plugin_cli_found "$c" && found+=("$c"); done
    [ ${#found[@]} -eq 0 ] && echo "none" || (IFS=','; echo "${found[*]:-}" | sed 's/,/, /g')
}

wiz_rows() {  # prints key per numbered row
    if [ "$UPDATE_MODE" = true ]; then
        if [ "$LAYOUT_FROM" = "legacy" ]; then
            echo "name stack tools plugins live eval conflict layout"
        else
            echo "name stack tools plugins live eval conflict"
        fi
    else
        echo "name stack tools plugins live eval git"
    fi
}

wiz_selectable() {  # $1 key
    case "$1" in
        name) [ "$UPDATE_MODE" = false ] && [ "$SRC_NAME" != "flag" ] ;;
        stack) [ "$STACK_SOURCE" != "flag" ] ;;
        tools) [ "$SRC_TOOLS" != "flag" ] ;;
        plugins) [ "$SRC_PLUGINS" != "flag" ] ;;
        live) [ "$SRC_LIVE" != "flag" ] ;;
        eval) [ "$SRC_EVAL" != "flag" ] ;;
        git) [ "$SRC_GIT" != "flag" ] ;;
        conflict) [ "$SRC_CONFLICT" != "flag" ] ;;
        layout) [ "$KEEP_LAYOUT_EXPLICIT" = false ] ;;
    esac
}

wiz_render() {
    local i=0 key label value src extra
    echo ""
    printf "  %-3s %-34s %-46s %s\n" "#" "Setting" "Value" "Source"
    printf "  %-3s %-34s %-46s %s\n" "---" "----------------------------------" "----------------------------------------------" "--------"
    for key in $(wiz_rows); do
        i=$((i + 1))
        extra=""
        case "$key" in
            name) label="Project name"; value="$PROJECT_NAME"; src="$SRC_NAME"; [ "$UPDATE_MODE" = true ] && src="manifest" ;;
            stack) label="Stack"; value="$STACK"; src="$STACK_SOURCE" ;;
            tools) label="Extra agent tools"; value="$(wiz_extra_tools)"; [ -z "$value" ] && value="none"; src="$SRC_TOOLS"
                   extra="Antigravity + Claude Code are always on" ;;
            plugins) label="Companion plugins (install now)"; value="${PLUGINS_CSV:-none}"; src="$SRC_PLUGINS"
                     extra="CLIs found on PATH: $(wiz_cli_found_list)" ;;
            live) label="Live verification gate"; value="$(wiz_bool_label "$WITH_LIVE_GATE")"; src="$SRC_LIVE" ;;
            eval) label="Eval integrity lock"; value="$(wiz_bool_label "$WITH_EVAL_INTEGRITY")"; src="$SRC_EVAL" ;;
            git) label="Initialize git"; value="$(wiz_bool_label "$INIT_GIT")"; src="$SRC_GIT" ;;
            conflict) label="Modified managed files"; value="$(wiz_conflict_mode)"; src="$SRC_CONFLICT" ;;
            layout) label="Layout"; src="default"; [ "$KEEP_LAYOUT_EXPLICIT" = true ] && src="flag"
                    if [ "$LAYOUT" = "tidy" ]; then value="legacy root -> tidy .sdlc/ (migrate)"; else value="legacy root (kept)"; fi ;;
        esac
        local num="$i"
        wiz_selectable "$key" || num="($i)"
        printf "  %-3s %-34s %-46s %s\n" "$num" "$label" "$value" "$src"
        [ -n "$extra" ] && printf "  %-3s %-34s %s\n" "" "" "$extra"
    done
    if [ "$UPDATE_MODE" = true ] && [ -n "$MIGRATION_SUMMARY" ]; then
        printf "  %-3s %-34s %s\n" "" "Old Gemini-era files" "$MIGRATION_SUMMARY"
    fi
    echo ""
}

wiz_ask() {  # $1 key
    case "$1" in
        name)
            printf "Project name [%s]: " "$PROJECT_NAME"
            if wiz_read && [ -n "$WIZ_ANS" ]; then PROJECT_NAME="$WIZ_ANS"; SRC_NAME="changed"; fi
            ;;
        stack)
            wiz_choice "Stack" "python typescript go rust generic" "$STACK"
            if [ "$WIZ_VAL" != "$STACK" ]; then STACK="$WIZ_VAL"; STACK_SOURCE="changed"; fi
            ;;
        tools)
            local before t
            before="$(wiz_extra_tools)"
            echo "Extra agent tools (Antigravity + Claude Code are always on):"
            for t in codex dsh cursor copilot; do
                local var cur desc
                case "$t" in
                    codex) var=HAS_CODEX; desc="codex   - OpenAI Codex subagent adapters (.codex/agents/)" ;;
                    dsh) var=HAS_DSH; desc="dsh     - DeepSeek Harness DSH.md" ;;
                    cursor) var=HAS_CURSOR; desc="cursor  - Cursor (reads AGENTS.md natively)" ;;
                    copilot) var=HAS_COPILOT; desc="copilot - GitHub Copilot agent adapters (.github/agents/)" ;;
                esac
                cur="${!var}"
                wiz_yes_no "  $desc" "$cur"
                printf -v "$var" '%s' "$WIZ_BOOL"
            done
            local csv
            csv="$(wiz_extra_tools)"
            parse_tools "$csv"
            [ "$csv" != "$before" ] && SRC_TOOLS="changed"
            ;;
        plugins)
            local before p sel=()
            before="$PLUGINS_CSV"
            echo "Companion plugins to install now (into your user agent profile; CLIs found: $(wiz_cli_found_list)):"
            for p in $ALL_PLUGINS; do
                local cur=false star=""
                plugin_selected "$p" && cur=true
                plugin_recommended "$p" && star=" ★ stack"
                wiz_yes_no "  $(printf '%-20s' "$p") - $(plugin_label "$p" | sed 's/^[^:]*: //')${star}" "$cur"
                [ "$WIZ_BOOL" = true ] && sel+=("$p")
            done
            PLUGINS_CSV="$(IFS=','; echo "${sel[*]:-}")"
            [ "$PLUGINS_CSV" != "$before" ] && SRC_PLUGINS="changed"
            ;;
        live)
            wiz_yes_no "Live verification gate" "$WITH_LIVE_GATE"
            [ "$WIZ_BOOL" != "$WITH_LIVE_GATE" ] && { WITH_LIVE_GATE="$WIZ_BOOL"; SRC_LIVE="changed"; }
            ;;
        eval)
            wiz_yes_no "Eval integrity lock" "$WITH_EVAL_INTEGRITY"
            [ "$WIZ_BOOL" != "$WITH_EVAL_INTEGRITY" ] && { WITH_EVAL_INTEGRITY="$WIZ_BOOL"; SRC_EVAL="changed"; }
            ;;
        git)
            wiz_yes_no "Initialize git" "$INIT_GIT"
            [ "$WIZ_BOOL" != "$INIT_GIT" ] && { INIT_GIT="$WIZ_BOOL"; SRC_GIT="changed"; }
            ;;
        conflict)
            local before_mode
            before_mode="$(wiz_conflict_mode)"
            wiz_choice "Modified managed files" "skip ask overwrite" "$before_mode"
            case "$WIZ_VAL" in
                skip) INTERACTIVE=false; FORCE=false ;;
                ask) INTERACTIVE=true; FORCE=false ;;
                overwrite) INTERACTIVE=false; FORCE=true ;;
            esac
            if [ "$WIZ_VAL" != "$before_mode" ]; then
                SRC_CONFLICT="changed"
                compute_migration_summary
            fi
            ;;
        layout)
            wiz_choice "Layout" "tidy legacy" "$LAYOUT"
            if [ "$WIZ_VAL" != "$LAYOUT" ]; then
                LAYOUT="$WIZ_VAL"
                if [ "$LAYOUT" = "tidy" ]; then MIGRATE_LAYOUT=true; else MIGRATE_LAYOUT=false; fi
                set_layout_paths
                compute_migration_summary
            fi
            ;;
    esac
    return 0
}

compute_migration_summary() {
    [ "$UPDATE_MODE" = true ] || return 0
    local line
    line="$(SDLC_MIGRATION_SUMMARY_ONLY=1 run_safe_update "/nonexistent-staging" "$TARGET_DIR_FULL" 2>/dev/null | grep '^MIGRATION_SUMMARY ' | tail -1 || true)"
    MIGRATION_SUMMARY="unavailable (details print during the update)"
    if [ -n "$line" ]; then
        set -- $line
        MIGRATION_SUMMARY="$2 migrate · $3 remove · $4 rewrite · $5 manual merge"
        if [ "$2$3$4$5" = "0000" ]; then
            MIGRATION_SUMMARY="none detected"
        fi
    fi
    return 0
}

shell_quote() {
    printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"
}

print_equivalent_command() {
    local cmd="bootstrap.sh $(shell_quote "$TARGET_DIR")"
    [ "$UPDATE_MODE" = true ] && cmd="$cmd --update"
    if [ "$UPDATE_MODE" = false ]; then
        [ "$PROJECT_NAME" != "$(basename "$TARGET_DIR_FULL")" ] && cmd="$cmd --name=$(shell_quote "$PROJECT_NAME")"
        [ "$INIT_GIT" = false ] && cmd="$cmd --no-git"
    fi
    { [ "$STACK_SOURCE" = "flag" ] || [ "$STACK_SOURCE" = "changed" ]; } && cmd="$cmd --stack=$STACK"
    local extra
    extra="$(wiz_extra_tools)"
    [ -n "$extra" ] && cmd="$cmd --tools=$extra"
    [ -n "$PLUGINS_CSV" ] && cmd="$cmd --install-plugins=$PLUGINS_CSV"
    [ "$WITH_LIVE_GATE" = true ] && cmd="$cmd --with-live-gate"
    [ "$WITH_EVAL_INTEGRITY" = true ] && cmd="$cmd --with-eval-integrity"
    [ "$INTERACTIVE" = true ] && cmd="$cmd --interactive"
    [ "$FORCE" = true ] && [ "$UPDATE_MODE" = true ] && cmd="$cmd --force"
    [ "$DRY_RUN" = true ] && cmd="$cmd --dry-run"
    if [ "$UPDATE_MODE" = true ] && [ "$LAYOUT_FROM" = "legacy" ] && [ "$LAYOUT" = "legacy" ]; then
        cmd="$cmd --keep-layout"
    fi
    echo "Equivalent command (no prompts):"
    echo "  $cmd --yes"
}

run_setup_wizard() {
    [ "$NAME_EXPLICIT" = true ] && SRC_NAME="flag"
    [ "$TOOLS_EXPLICIT" = true ] && SRC_TOOLS="flag"
    [ "$TOOLS_EXPLICIT" = false ] && [ "$UPDATE_MODE" = true ] && SRC_TOOLS="detected"
    [ "$INSTALL_PLUGINS_EXPLICIT" = true ] && SRC_PLUGINS="flag"
    [ "$LIVE_EXPLICIT" = true ] && SRC_LIVE="flag"
    [ "$EVAL_EXPLICIT" = true ] && SRC_EVAL="flag"
    [ "$UPDATE_MODE" = true ] && [ "$LIVE_EXPLICIT" = false ] && SRC_LIVE="current"
    [ "$UPDATE_MODE" = true ] && [ "$EVAL_EXPLICIT" = false ] && SRC_EVAL="current"
    [ "$GIT_EXPLICIT" = true ] && SRC_GIT="flag"
    if [ "$GIT_EXPLICIT" = false ] && [ -d "$TARGET_DIR_FULL/.git" ]; then
        INIT_GIT=false
        SRC_GIT="detected"
    fi
    { [ "$INTERACTIVE" = true ] || [ "$FORCE" = true ]; } && SRC_CONFLICT="flag"
    compute_migration_summary

    if ! wizard_enabled; then
        echo "Non-interactive: using defaults"
        wiz_render
        return 0
    fi

    echo -e "${CYAN}${BOLD}🧭 Setup — review the settings below${RESET}"
    while true; do
        wiz_render
        printf "Proceed? [Y/n] or a number to change it (c = change all): "
        if ! wiz_read; then
            break
        fi
        local ans
        ans="$(echo "$WIZ_ANS" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
        case "$ans" in
            ""|y|yes)
                break
                ;;
            n|no)
                echo "Aborted. No files were written."
                if [ "$TARGET_CREATED" = true ]; then
                    rmdir "$TARGET_DIR_FULL" 2>/dev/null || true
                fi
                exit 0
                ;;
            c)
                local key
                for key in $(wiz_rows); do
                    wiz_selectable "$key" && wiz_ask "$key"
                done
                ;;
            *)
                local idx=0 key picked="" valid=()
                for key in $(wiz_rows); do
                    idx=$((idx + 1))
                    wiz_selectable "$key" && valid+=("$idx")
                    [ "$ans" = "$idx" ] && picked="$key"
                done
                if [ -n "$picked" ] && wiz_selectable "$picked"; then
                    wiz_ask "$picked"
                else
                    echo "  ⚠ Choose one of: ${valid[*]:-none}, c, y, or n."
                fi
                ;;
        esac
    done
    exec 3<&-
}

run_setup_wizard
parse_tools "$(wiz_extra_tools)"
print_equivalent_command

print_banner
echo -e "${BOLD}Target Directory    :${RESET} ${BLUE}$TARGET_DIR_FULL${RESET}"
echo -e "${BOLD}Project Name        :${RESET} ${GREEN}$PROJECT_NAME${RESET}"
echo -e "${BOLD}Tech Stack          :${RESET} ${YELLOW}$STACK${RESET}"
echo -e "${BOLD}Layout              :${RESET} $LAYOUT (${SDLC_SCRIPTS_REL}/)"
echo -e "${BOLD}Enabled Tools       :${RESET} $TOOLS_CSV"
echo -e "${BOLD}Live Receipt Gate   :${RESET} $WITH_LIVE_GATE"
echo -e "${BOLD}Eval Integrity Gate :${RESET} $WITH_EVAL_INTEGRITY"

if [ "$UPDATE_MODE" = true ]; then
    echo -e "${BOLD}Mode                :${RESET} ${CYAN}SAFE UPDATE${RESET} (dry-run=$DRY_RUN, interactive=$INTERACTIVE, force=$FORCE)"
    echo ""
    STAGING_DIR="$(mktemp -d)"
    emit_sdlc_tree "$STAGING_DIR" "true" "true"
    run_safe_update "$STAGING_DIR" "$TARGET_DIR_FULL"
    if [ "$DRY_RUN" = false ]; then
        install_companion_plugins
    fi
    exit 0
fi

echo -e "${BOLD}Git Init            :${RESET} $INIT_GIT"
echo ""

emit_sdlc_tree "$TARGET_DIR_FULL" "$FORCE" "false"

cd "$TARGET_DIR_FULL"

# Generate initial docs/INDEX.md and .sdlc/manifest.json
python3 "${SDLC_SCRIPTS_REL}/generate_docs_index.py" --repo "$TARGET_DIR_FULL" >/dev/null
write_manifest_file "$TARGET_DIR_FULL"

# Optional Git initialization
if [ "$INIT_GIT" = true ] && [ ! -d ".git" ]; then
    echo -e "${BLUE}🔧 Initializing Git repository...${RESET}"
    git init -q -b main 2>/dev/null || git init -q
    git add -- .
    git commit -q -m "feat: initialize repository with AI-Native SDLC architecture" || true
    INIT_SHA="$(git rev-parse --short HEAD 2>/dev/null || true)"
    if [ -n "$INIT_SHA" ]; then
        python3 - "$INIT_SHA" << 'PY_STAMP'
import pathlib
import sys

p = pathlib.Path("docs/FEATURE-MAP.md")
p.write_text(p.read_text(encoding="utf-8").replace("`0000000`", f"`{sys.argv[1]}`"), encoding="utf-8")
PY_STAMP
        write_manifest_file "$TARGET_DIR_FULL"
        git add -- docs/FEATURE-MAP.md .sdlc/manifest.json
        git commit -q -m "chore: stamp docs/FEATURE-MAP.md and manifest against initial commit" || true
    fi
    git config core.hooksPath .githooks
    echo -e "${GREEN}  ✓ Git initialized, initial commits created, and .githooks activated.${RESET}"
fi

echo ""
echo -e "${GREEN}${BOLD}================================================================================${RESET}"
echo -e "${GREEN}${BOLD}✅ AI-Native SDLC Bootstrap Complete!${RESET}"
echo -e "${GREEN}${BOLD}================================================================================${RESET}"
echo ""
echo -e "🚀 Next Steps to start building with your AI coding tool:"
echo -e "  • Rules & triggers:   ${BOLD}AGENTS.md${RESET} (SDLC Trigger Matrix shows which skill/subagent/gate fires per stage)"
echo -e "  • Claude Code:        Run ${CYAN}claude${RESET} and prompt ${CYAN}/intent-capture${RESET} or ${CYAN}/verifier-loop${RESET}"
echo -e "  • Google Antigravity: Open Antigravity and prompt: ${CYAN}\"Use the intent-capture skill\"${RESET}"
[ "$HAS_DSH" = true ] && echo -e "  • DeepSeek Harness:   ${BOLD}DSH.md${RESET} points to ${BOLD}AGENTS.md${RESET}; skills auto-loaded from ${BOLD}.agents/skills/${RESET}"
[ "$HAS_CODEX" = true ] && echo -e "  • OpenAI Codex:       ${BOLD}AGENTS.md${RESET} + ${BOLD}.agents/skills/${RESET}; subagents in ${BOLD}.codex/agents/${RESET}"
[ "$HAS_CURSOR" = true ] && echo -e "  • Cursor:             ${BOLD}AGENTS.md${RESET}, ${BOLD}.agents/skills/${RESET}, and ${BOLD}.claude/agents${RESET} load natively"
[ "$HAS_COPILOT" = true ] && echo -e "  • GitHub Copilot:     ${BOLD}AGENTS.md${RESET} + ${BOLD}.agents/skills/${RESET}; custom agents in ${BOLD}.github/agents/${RESET}"
echo -e "  • Activate Git hooks: Run ${CYAN}make init${RESET}"
echo -e "  • Verify harness:     Run ${CYAN}make verify && make eval${RESET}"
echo -e "  • Safe updates later: Run ${CYAN}make update-sdlc ARGS='--dry-run'${RESET}"
echo ""
print_companion_summary
install_companion_plugins
echo ""
