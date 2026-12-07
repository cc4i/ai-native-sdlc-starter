---
slug: adopt-foreign-sdlc-polish
kind: spec
status: approved
approved_by: Maintainer
approved_on: 2026-12-07
---

# Spec: Foreign-SDLC Adoption Polish and Surface Consolidation

**Linked Intent**: [`2026-12-07-adopt-foreign-sdlc-polish-intent.md`](../intent/2026-12-07-adopt-foreign-sdlc-polish-intent.md)  
**Author**: Architect Agent  
**Date**: 2026-12-07  

---

## 1. Overview & Scope

- **Summary**: Close four post-audit compatibility, hook-deduplication, surface-consolidation, and guard-parity gaps discovered when running `bootstrap.sh --adopt` (particularly `--components=baseline,surfaces` without `gates`) against foreign-SDLC repositories maintaining custom `scripts/check_docs_chain.py`, `_agents/`, physical `.claude/{skills,agents}/`, and `.claude/hooks/guard.py`, building on [`2026-12-06-brownfield-adopt-and-updater-safety-design.md`](2026-12-06-brownfield-adopt-and-updater-safety-design.md).
- **Target Users**: Maintainers onboarding foreign-SDLC repositories onto `project-start` surfaces; developers using Claude Code and Antigravity/Jetski against consolidated `.agents/` and `.claude/` symlinks; coding agents running `bootstrap.sh --adopt --audit --json` and `/adopt-sdlc`.
- **In Scope**:
  1. **`00-ROADMAP.md` Skip & Bare Citation Hygiene**: Static `custom_docs_chain_exempts_roadmap(repo)` check in `scripts/bootstrap/engine/inspect_repo.py`; conditional skip (when `not force`) + upstream snapshot + advisory + audit conflict (`roadmap-incompatible-docs-chain`) in `scripts/bootstrap/engine/adopt.py` and `scripts/bootstrap/engine/update.py` when `gates` is excluded; bare `00-ROADMAP.md (when present)` citations in `.agents/agents/product-owner.md` (with synced `.codex/agents/product-owner.toml` and `.github/agents/product-owner.agent.md`), `scripts/bootstrap/templates/AGENTS.md` (line 100), and `scripts/bootstrap/templates/README.md` (line 3 badge link to `docs/plans/README.md`, line 38 `` `00-ROADMAP.md` when present ``).
  2. **Hook Deduplication & Cwd-Safe `PreToolUse`-Only Command**: `_handle_surfaces_without_gates_hooks` and `_render_hooks_for_claude_guard` updates in `scripts/bootstrap/engine/update.py` (shared by `adopt.py`) to skip `.agents/hooks.json` when `_agents/hooks.json` exists (`existing-antigravity-hooks`), or emit deterministic 2-space JSON wiring `PreToolUse` only (dropping `"Stop"`) with a cwd-safe `.claude/hooks/guard.py` command.
  3. **Unified `.claude/` -> `.agents/` Surface Consolidation & Replacement/Retention Policy**: `RETIRED_SDLC_AGENTS` and `SDLC_AGENT_HINT_KEYWORDS` in `scripts/bootstrap/engine/constants.py`; automatic `--adopt` consolidation of physical `.claude/skills/` and `.claude/agents/` into `.agents/` + symlinks `../.agents/skills` and `../.agents/agents` (backing up and replacing `CATALOG_SKILLS`/`CATALOG_AGENTS`, backing up and removing `RETIRED_SDLC_AGENTS`, preserving bespoke skills/agents and `_agents/rules/*`, flagging `custom-agent-sdlc-check`, pruning/retiring redundant `_agents/{skills,agents}.json` entries, and preserving `abort_agents` fail-safe); `.agents/skills/adopt-sdlc/SKILL.md` guidance update; explicit retention of existing `--update` `MANAGED_LEGACY_AGENTS` safety semantics.
  4. **AST-Inherited, Non-Dormant `.sdlc/guard.json`**: Read-only `inspect_claude_guard(repo)` using `ast.parse` in `inspect_repo.py` (zero code execution, zero `AST-004` silent swallows) feeding `build_auto_baseline_guard` (`protected_paths`, `forbid_em_dash`, `forbid_coauthored_by`, `enable_live_receipt_gate`, `live_receipt_path`); deferring dormant `.sdlc/guard.json` to `.sdlc/.backup/<UTC>/upstream/.sdlc/guard.json` when `gates` is excluded and `.claude/hooks/guard.py` is active (`dormant-guard-config-deferred`), plus matching `update.py` skip when `gates` is absent from `manifest["components"]`.
  5. **Packer & Test Suite Updates**: Rebuilding `bootstrap.sh` via `scripts/build_bootstrap.py build` (keeping `scripts/bootstrap/embeds.json` counts at `38` verbatim / `14` tokenized / `38` template = `90` unchanged) and updating/adding unit and integration coverage in `tests/unit/test_{multi_tool_directives,bootstrap_engine,bootstrap_adopt_and_update,bootstrap_embed_parity}.py` and `tests/integration/test_bootstrap_e2e.py`.
- **Out of Scope**:
  - Modifying, migrating, or deleting `_agents/rules/*` files, custom CI workflows, or non-SDLC repository scripts.
  - Rewriting Python logic inside `.claude/hooks/guard.py` or migrating a custom `guard.py` into `agent_guard.py`.
  - Pruning `_agents/skills.json` or `_agents/agents.json` entries whose normalized `path` targets directories outside `{".claude/skills", ".agents/skills"}` or `{".claude/agents", ".agents/agents"}`.
  - Creating `.claude/{skills,agents}` symlinks or moving/replacing `.claude/` items when `ensure_agents_unignored` returns `abort_agents=True`.
  - Altering `--update` legacy-to-tidy `MANAGED_LEGACY_AGENTS` `_pristine()` preservation rules or auto-deleting `RETIRED_SDLC_AGENTS` during `--update`.
  - Directly mutating external repositories outside `project-start`.

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: `00-ROADMAP.md` Compatibility and Bare Citation Hygiene

**As a** maintainer adopting `project-start` surfaces into a repository with a custom `scripts/check_docs_chain.py`  
**I want to** avoid emitting an un-exempted `docs/plans/00-ROADMAP.md` and avoid full-path `docs/plans/00-ROADMAP.md` citations across emitted surfaces (`product-owner.md`, `AGENTS.md`, `README.md`)  
**So that** custom docs-chain, `check_agents_md.py`, and `_CITATION` checks pass cleanly right after `--adopt` without breaking `project-start` verification.

#### Scenario 1.1: Skip `00-ROADMAP.md` when `gates` is excluded and custom `check_docs_chain.py` does not exempt it
```gherkin
Given a target repository containing a regular non-symlink "scripts/check_docs_chain.py" whose text does not contain "00-ROADMAP.md"
And "docs/plans/00-ROADMAP.md" does not exist in the target repository
When "bootstrap.sh <target> --adopt --audit --json" runs
Then "custom_docs_chain_exempts_roadmap(repo)" returns false
And "conflicts" includes an item with code "roadmap-incompatible-docs-chain", severity "warning", and path "docs/plans/00-ROADMAP.md"
When "bootstrap.sh <target> --adopt --yes" runs with "gates" excluded and without "--force"
Then "docs/plans/00-ROADMAP.md" is NOT created at the repository path and is omitted from ".sdlc/manifest.json" "files"
And the upstream snapshot is written under ".sdlc/.backup/<UTC>/upstream/docs/plans/00-ROADMAP.md"
And stdout emits an "[ADVISORY]" line referencing ".sdlc/.backup/<UTC>/upstream/docs/plans/00-ROADMAP.md"
```

#### Scenario 1.2: Emit `00-ROADMAP.md` normally when exempted, pre-existing, forced, or `gates` is active
```gherkin
Given a target repository where "scripts/check_docs_chain.py" is absent, or contains "00-ROADMAP.md", or "gates" is included in "--components", or "--force" is passed
When "bootstrap.sh <target> --adopt --yes" runs
Then "custom_docs_chain_exempts_roadmap(repo)" returns true (whenever "scripts/check_docs_chain.py" is absent or contains "00-ROADMAP.md")
And "docs/plans/00-ROADMAP.md" is emitted normally (or preserved via WARN+SKIP if it already existed on disk without "--force")
And "conflicts" does not emit "roadmap-incompatible-docs-chain" when "gates" is included or exempted
```

#### Scenario 1.3: Bare `00-ROADMAP.md` citation across `product-owner.md`, `templates/AGENTS.md`, `templates/README.md`, and starter-repo parity
```gherkin
Given ".agents/agents/product-owner.md" lines 3, 14, and 21 cite bare "00-ROADMAP.md (when present)" instead of "docs/plans/00-ROADMAP.md"
And "scripts/bootstrap/templates/AGENTS.md" line 100 cites bare "00-ROADMAP.md (when present)" instead of "docs/plans/00-ROADMAP.md"
And "scripts/bootstrap/templates/README.md" line 3 links to "(docs/plans/README.md)" and line 38 cites "`00-ROADMAP.md` when present"
When "python3 scripts/agent_surfaces.py sync" and "python3 scripts/build_bootstrap.py build" run
Then ".codex/agents/product-owner.toml", ".github/agents/product-owner.agent.md", and packed "bootstrap.sh" match the updated sources with "38/14/38 = 90" embed counts unchanged
And scanning all 40 emitted "baseline"+"surfaces" embeds (excluding skipped "00-ROADMAP.md") produces zero matches for "_CITATION" ("docs/(?:specs|plans|intent)/[0-9][0-9A-Za-z._-]*\\.md") and zero broken backticked "docs/plans/00-ROADMAP.md" paths in emitted "AGENTS.md" / "README.md"
And "python3 scripts/agent_surfaces.py check", "python3 scripts/check_docs_chain.py", "tests/unit/test_multi_tool_directives.py", "tests/unit/test_readme_cleanliness.py", and "tests/unit/test_docs_alignment.py" all pass in "project-start"
```

#### Scenario 1.4: Re-run idempotency across `--adopt` and subsequent `--update` without `gates`
```gherkin
Given a foreign-SDLC repository previously adopted with "--components=baseline,surfaces" where "docs/plans/00-ROADMAP.md" was skipped
When "bootstrap.sh <target> --adopt --yes" or "bootstrap.sh <target> --update --yes" runs again without "gates"
Then "docs/plans/00-ROADMAP.md" remains absent from the repository root and omitted from ".sdlc/manifest.json" "files"
And under "--dry-run", zero files or backup directories are written
```

---

### Story 2: Antigravity Hook Deduplication and Cwd-Safe `PreToolUse`-Only Command

**As a** maintainer of a repository using `_agents/hooks.json` or a custom `.claude/hooks/guard.py`  
**I want to** avoid generating duplicate `.agents/hooks.json` when `_agents/hooks.json` exists and generate a cwd-safe `PreToolUse`-only `.agents/hooks.json` otherwise  
**So that** Antigravity/Jetski never double-fires hooks or fails on cwd-dependent paths or unsupported `Stop` invocations.

#### Scenario 2.1: Skip `.agents/hooks.json` when `_agents/hooks.json` already exists (`gates` excluded)
```gherkin
Given a target repository containing a regular non-symlink "_agents/hooks.json" and no "agent_guard.py"
When "bootstrap.sh <target> --adopt --audit --json" runs
Then "conflicts" includes code "existing-antigravity-hooks", severity "info", and path "_agents/hooks.json"
When "bootstrap.sh <target> --adopt --yes" (or subsequent "--update --yes") runs with "gates" excluded and without "--force"
Then ".agents/hooks.json" is NOT written to the target repository even if absent on disk
And upstream ".agents/hooks.json" is saved under ".sdlc/.backup/<UTC>/upstream/.agents/hooks.json"
And stdout emits an "[ADVISORY]" message pointing to ".sdlc/.backup/<UTC>/upstream/.agents/hooks.json"
```

#### Scenario 2.2: Generate deterministic `PreToolUse`-only cwd-safe `.agents/hooks.json` and preserve idempotency across `--adopt` and `--update`
```gherkin
Given a target repository without "_agents/hooks.json" and without "agent_guard.py", containing a regular non-symlink ".claude/hooks/guard.py"
When "bootstrap.sh <target> --adopt --yes" runs
Then ".agents/hooks.json" is parsed from upstream JSON and formatted as deterministic 2-space indented JSON ending with a trailing newline
And "sdlc-safety-guard" contains "PreToolUse" and does NOT contain a "Stop" key
And every hook command under "PreToolUse" equals "if [ -f .claude/hooks/guard.py ]; then python3 .claude/hooks/guard.py; else python3 ../.claude/hooks/guard.py; fi"
And running "sh -c <command>" succeeds whether cwd is the repository root or ".agents/"
And upstream ".agents/hooks.json" is saved under ".sdlc/.backup/<UTC>/upstream/.agents/hooks.json"
When "bootstrap.sh <target> --adopt --yes" or "bootstrap.sh <target> --update --yes" (with "gates" excluded) runs again without edits
Then ".agents/hooks.json" matches the rewritten bytes ("on_disk == rewritten") and is reported as UNCHANGED with zero "WARN+SKIP", zero duplicate upstream backups, and zero reversion to "agent_guard.py"
When "bootstrap.sh <target> --update --yes" runs against a manifest-tracked repository whose pristine ".agents/hooks.json" carries an older "guard.py" hook config ("on_disk != rewritten" and in "pristine_upgrade")
Then ".agents/hooks.json" is upgraded cleanly ("UPDATE") to the cwd-safe PreToolUse-only config without passing unrewritten "agent_guard.py" upstream bytes through
```

#### Scenario 2.3: Preserve customized `.agents/hooks.json` and respect `--force`
```gherkin
Given a target repository where a user-customized ".agents/hooks.json" already exists on disk (not matching "rewritten" and not a pristine manifest-tracked upgrade, or "--force" is passed alongside "_agents/hooks.json")
When "--adopt" or "--update" runs with "gates" excluded
Then without "--force", the existing ".agents/hooks.json" is preserved intact ("WARN+SKIP" on "--adopt", "SKIP (user-owned)" on "--update") and unrewritten "agent_guard.py" upstream bytes are never applied
And with "--force" and ".claude/hooks/guard.py" present, ".agents/hooks.json" is backed up and rewritten to the cwd-safe PreToolUse-only config
```

---

### Story 3: Unified `.claude/` -> `.agents/` Consolidation and Replacement/Retention Policy

**As a** maintainer onboarding a foreign-SDLC repository with physical `.claude/skills/`, physical `.claude/agents/`, `_agents/rules/`, and `_agents/*.json` manifests  
**I want to** consolidate `.claude/` into `.agents/` symlinks with deterministic replacement of catalog items, removal of retired SDLC-pipeline agents, retention of bespoke domain assets, and pruning of redundant `_agents/*.json` pointers  
**So that** Claude Code and Antigravity/Jetski share one non-duplicated surface without manual cleanup or data loss.

#### Scenario 3.1: Catalog-named skills and agents replaced directly after backup
```gherkin
Given a target repository with physical ".claude/skills/tdd/SKILL.md" (custom or older content) and physical ".claude/agents/verifier.md" (matching CATALOG_SKILLS and CATALOG_AGENTS)
When "bootstrap.sh <target> --adopt --yes" runs with "surfaces" active and "abort_agents" false
Then ".claude/skills/tdd" is backed up to ".sdlc/.backup/<UTC>/.claude/skills/tdd" and replaced directly by upstream ".agents/skills/tdd/" without a manual merge prompt
And ".claude/agents/verifier.md" is backed up to ".sdlc/.backup/<UTC>/.claude/agents/verifier.md" and replaced directly by upstream ".agents/agents/verifier.md"
```

#### Scenario 3.2: Retired SDLC-pipeline agents removed cleanly after backup
```gherkin
Given a target repository with physical ".claude/agents/code-reviewer.md" and ".claude/agents/spec-architect.md" (stems in RETIRED_SDLC_AGENTS)
When "bootstrap.sh <target> --adopt --audit --json" runs
Then "conflicts" classifies each retired stem with code "retired-sdlc-agent" and severity "warning" (without also emitting "custom-agent")
When "bootstrap.sh <target> --adopt --yes" runs with "surfaces" active and "abort_agents" false
Then each retired file is backed up under ".sdlc/.backup/<UTC>/.claude/agents/<stem>.md" and removed with a "[REMOVE]" log line
And no retired file is copied into ".agents/agents/"
```

#### Scenario 3.3: Bespoke skills, bespoke agents, SDLC-overlap warning, `_agents/rules/*` preservation, `.DS_Store` safety, and symlinks
```gherkin
Given a target repository with physical ".claude/skills/voice-pipeline/SKILL.md", physical ".claude/agents/voice-coach.md" (domain only), physical ".claude/agents/delivery-audit.md" (body mentioning "pr review" / "docs chain"), ".claude/skills/.DS_Store", and "_agents/rules/modular-foundation-boundaries.md"
When "bootstrap.sh <target> --adopt --audit --json" runs
Then "conflicts" includes "custom-skill" ("info") for ".claude/skills/voice-pipeline", "custom-agent" ("info") for ".claude/agents/voice-coach.md", and "custom-agent-sdlc-check" ("warning") for ".claude/agents/delivery-audit.md"
And ".DS_Store" does not appear in "conflicts"
When "bootstrap.sh <target> --adopt --yes" runs with "surfaces" active and "abort_agents" false
Then ".claude/skills/voice-pipeline", ".claude/agents/voice-coach.md", and ".claude/agents/delivery-audit.md" are backed up under ".sdlc/.backup/<UTC>/" and moved intact into ".agents/skills/voice-pipeline/" and ".agents/agents/" (after "check_write_safety" checks on both ".agents/skills/" and ".agents/agents/")
And any stray ".DS_Store" inside consolidated physical ".claude/{skills,agents}/" is backed up and removed without blocking "rmdir" or leaking into ".agents/"
And physical ".claude/skills" and ".claude/agents" directories are removed and replaced with symlinks ".claude/skills -> ../.agents/skills" and ".claude/agents -> ../.agents/agents"
And ".sdlc/manifest.json" records ".claude/skills" and ".claude/agents" symlinks and omits bespoke moved items from "files"
And "_agents/rules/modular-foundation-boundaries.md" remains 100% untouched
```

#### Scenario 3.4: Redundant `_agents/skills.json` and `_agents/agents.json` pruning after symlink consolidation
```gherkin
Given symlink consolidation has succeeded for ".claude/skills -> ../.agents/skills" and ".claude/agents -> ../.agents/agents"
And "_agents/skills.json" contains {"entries": [{"path": "./.claude/skills/"}, {"path": ".agents/skills"}]}
And "_agents/agents.json" contains {"entries": [{"path": ".claude/agents"}, {"path": "team/custom-agents"}]}
When "--adopt" completes pointer cleanup
Then both "_agents/skills.json" and "_agents/agents.json" are backed up under ".sdlc/.backup/<UTC>/_agents/" before mutation
And "_agents/skills.json" is deleted because 0 entries remain after pruning ".claude/skills" and ".agents/skills"
And "_agents/agents.json" is rewritten retaining {"entries": [{"path": "team/custom-agents"}]}
And if either file contains invalid JSON or lacks a list "entries" field, it is left untouched on disk and stdout emits an "[ADVISORY]"
```

#### Scenario 3.5: Fail-safe abort when `abort_agents` is true, dry-run zero-write, and `--update` boundary
```gherkin
Given a target repository with physical ".claude/skills/", physical ".claude/agents/", "_agents/skills.json", and an external gitignore rule ("core.excludesFile") ignoring ".agents/"
When "bootstrap.sh <target> --adopt --yes" runs
Then "ensure_agents_unignored" sets "abort_agents=true"
And physical ".claude/skills/", physical ".claude/agents/", symlinks, and "_agents/skills.json" remain 100% untouched
And stdout emits "[MANUAL MIGRATION]" guidance
When "bootstrap.sh <target> --adopt --dry-run --yes" runs on an un-ignored repo
Then zero files, symlinks, backups, or "_agents/*.json" edits occur and planned operations are logged
When "bootstrap.sh <target> --update --yes" runs on an existing "sdlc-legacy" or "sdlc-tidy" repository
Then existing "MANAGED_LEGACY_AGENTS" "_pristine()" preservation semantics remain unchanged
```

#### Scenario 3.6: Updated `adopt-sdlc` skill compliance
```gherkin
Given ".agents/skills/adopt-sdlc/SKILL.md" documents automatic ".claude/" consolidation, retired-agent vs bespoke-agent triage, "_agents/*.json" pruning, "00-ROADMAP.md" skip, hook deduplication, and deferred "`sdlc-guard.json`"
When "python3 scripts/agent_surfaces.py check" and "pytest tests/unit/test_multi_tool_directives.py" run
Then ".agents/skills/adopt-sdlc/SKILL.md" is <= 600 words, carries a <= 1024-char description, includes "## Do NOT use when" and "## Output checklist" with "- " bullets, contains zero "LEGACY_TOKENS", avoids Rule 10 unknown "`<name>` subagent" / "`<name>` skill" phrases, retains literal "scripts/" and "`sdlc-guard.json`" tokens, and contains zero literal ".sdlc/scripts/", ".sdlc/guard.json", "@SDLC_SCRIPTS_REL@", or "@GUARD_CFG_REL@" strings
```

---

### Story 4: AST-Inherited, Non-Dormant `.sdlc/guard.json`

**As a** maintainer of a repository enforced by `.claude/hooks/guard.py`  
**I want to** reflect `.claude/hooks/guard.py` rules accurately in `auto_baseline_guard` via static AST inspection and avoid writing a dormant `.sdlc/guard.json` at repo root while `gates` is excluded  
**So that** `--adopt --audit --json` captures true guard parity and maintainers are never misled by an unused config file.

#### Scenario 4.1: Static AST inheritance into `auto_baseline_guard`
```gherkin
Given ".claude/hooks/guard.py" defines static literal values for:
  | Symbol | Example Value |
  | PROTECTED or PROTECTED_PATHS | ["docs/contracts/", "migrations/"] |
  | EM_DASH | "\u2014" |
  | _COAUTHOR or COAUTHOR | re.compile(r"co-authored-by\s*:", re.IGNORECASE) |
  | LIVE_RECEIPT_REL (and/or def check_live_receipt*) | ".tmp/live-receipt.json" |
When "bootstrap.sh <target> --adopt --audit --json" runs
Then "inspect_claude_guard(repo)" parses ".claude/hooks/guard.py" solely with "ast.parse" without importing or executing target repository code
And "auto_baseline_guard" keeps exactly 26 keys and populates:
  | Key | Expected Value |
  | protected_paths | ["docs/contracts/", "migrations/"] |
  | forbid_em_dash | true |
  | forbid_coauthored_by | true |
  | enable_live_receipt_gate | true |
  | live_receipt_path | ".tmp/live-receipt.json" |
And passing "--with-live-gate" forces "enable_live_receipt_gate" to true even when absent in "guard.py"
```

#### Scenario 4.2: Dynamic AST values and unparseable guard fail cleanly without silent swallow
```gherkin
Given ".claude/hooks/guard.py" assigns "PROTECTED = os.environ.get('PROT', '').split(',')" or contains a Python SyntaxError
When "inspect_claude_guard(repo)" and "bootstrap.sh <target> --adopt --audit --json" run
Then no code is executed and no exception is raised or silently swallowed
And "auto_baseline_guard" falls back safely to defaults for the dynamic/unparsed field(s)
And "conflicts" emits an item with code "guard-ast-dynamic", severity "info", and path ".claude/hooks/guard.py" naming the fallback reason
```

#### Scenario 4.3: Defer dormant `.sdlc/guard.json` when `gates` is excluded and `.claude/hooks/guard.py` is active
```gherkin
Given a repository with active ".claude/hooks/guard.py" and no ".sdlc/guard.json" on disk
When "bootstrap.sh <target> --adopt --audit --json" runs
Then "auto_baseline_guard" in the JSON output still contains all 26 AST-inherited baseline fields
And "conflicts" includes code "dormant-guard-config-deferred", severity "info", and path ".sdlc/guard.json"
When "bootstrap.sh <target> --adopt --yes" runs with "gates" excluded and without "--force"
Then ".sdlc/guard.json" is NOT written at repository root and is omitted from ".sdlc/manifest.json" "files"
And the generated guard JSON is saved under ".sdlc/.backup/<UTC>/upstream/.sdlc/guard.json"
And stdout emits an "[ADVISORY]" referencing ".sdlc/.backup/<UTC>/upstream/.sdlc/guard.json"
When "bootstrap.sh <target> --update --yes" runs subsequently without "gates" in "manifest[\"components\"]"
Then "update.py" also skips creating ".sdlc/guard.json" while ".claude/hooks/guard.py" remains active
When "bootstrap.sh <target> --adopt --components=baseline,surfaces,gates --yes" (or "--force") runs, or ".claude/hooks/guard.py" is absent
Then ".sdlc/guard.json" IS written at repository root normally
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    subgraph Inspect["Read-Only Inspection (inspect_repo.py)"]
        RMap["custom_docs_chain_exempts_roadmap(repo)"]
        CG["inspect_claude_guard(repo)\n(ast.parse only; zero exec)"]
        Sur["Custom Skills / Agents / _agents/*.json\n+ gitignore + case/symlinks"]
    end

    Const["constants.py\nRETIRED_SDLC_AGENTS (23)\nSDLC_AGENT_HINT_KEYWORDS"]

    subgraph Adopt["adopt.py (--audit & Apply)"]
        Audit["build_audit_report()\n19-key sdlc-adopt-audit/v1\n+ conflicts[]"]
        Cons["Consolidate .claude/{skills,agents}\n-> .agents/ + symlinks\n+ prune _agents/{skills,agents}.json"]
        Filt["Filter Emits When gates Excluded\n- Skip 00-ROADMAP.md if unexempted\n- Skip/Adapt .agents/hooks.json\n- Defer dormant .sdlc/guard.json"]
    end

    subgraph Update["update.py (Shared Hook/Gate Helpers)"]
        Hooks["_handle_surfaces_without_gates_hooks()\n_render_hooks_for_claude_guard()\n(PreToolUse only, cwd-safe JSON)"]
        UpdFilt["Preserve sdlc-legacy/tidy semantics\n+ skip dormant guard & unexempted roadmap\nwhen gates absent"]
    end

    Repo[("Target Repository\n.agents/, .claude/ symlinks,\n_agents/rules/*, .sdlc/.backup/<UTC>/upstream/")]
    Assets["Upstream Surfaces\n.agents/agents/product-owner.md (+ adapters)\ntemplates/{AGENTS,README}.md\n.agents/skills/adopt-sdlc/SKILL.md\nbootstrap.sh zipapp"]

    Const --> Inspect & Adopt
    RMap & CG & Sur --> Audit & Cons & Filt
    Hooks --> Filt & UpdFilt
    Assets --> Adopt & Update
    Cons & Filt & UpdFilt --> Repo
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor User as "Maintainer / Agent"
    participant CLI as "engine.cli"
    participant Insp as "inspect_repo"
    participant Adp as "adopt.py"
    participant Upd as "update.py (shared helpers)"
    participant Repo as "Target Repo & .sdlc/.backup"

    User->>CLI: bootstrap.sh <target> --adopt [--audit --json | --yes]
    CLI->>Insp: inspect_repo(target) (read-only)
    Insp->>Insp: custom_docs_chain_exempts_roadmap() + inspect_claude_guard() (ast.parse)
    Insp-->>CLI: RepoInspection
    alt --adopt --audit [--json]
        CLI->>Adp: build_audit_report()
        Adp-->>User: Emit 19-key sdlc-adopt-audit/v1 (zero writes)
    else --adopt apply (or --dry-run)
        Adp->>Repo: ensure_agents_unignored() (.gitignore + git check-ignore -q)
        alt abort_agents is True
            Adp-->>User: Leave .claude/{skills,agents}/, symlinks, _agents/*.json untouched + [MANUAL MIGRATION]
        else abort_agents is False
            Adp->>Repo: Consolidate .claude/skills -> backup & replace CATALOG_SKILLS, move bespoke -> .agents/skills, symlink ../.agents/skills
            Adp->>Repo: Consolidate .claude/agents -> backup & replace CATALOG_AGENTS, remove RETIRED_SDLC_AGENTS, move bespoke (flag SDLC hints), symlink ../.agents/agents
            Adp->>Repo: After symlink success, backup & prune/retire _agents/{skills,agents}.json (keep _agents/rules/* untouched)
            Adp->>Upd: _handle_surfaces_without_gates_hooks() when gates excluded
            alt _agents/hooks.json exists (no --force)
                Upd->>Adp: Skip .agents/hooks.json + queue upstream snapshot + [ADVISORY]
            else .claude/hooks/guard.py exists
                Upd->>Adp: Always render PreToolUse-only JSON; write on create/force, silent UNCHANGED/preserve/pristine-upgrade if on disk
            end
            Adp->>Repo: Skip unexempted 00-ROADMAP.md & dormant .sdlc/guard.json -> save under .sdlc/.backup/<UTC>/upstream/
            Adp->>Repo: Write .sdlc/manifest.json (omitting skipped/deferred/bespoke paths)
            Adp-->>User: Print Adopt Summary & /adopt-sdlc next steps
        end
    end
```

### 3.3 Data Models & Schemas

#### 1. `sdlc-adopt-audit/v1` Top-Level Contract (19 Keys Preserved)
- `build_audit_report` MUST preserve all 19 existing top-level keys (`schema_version`, `target`, `classification`, `detected_stacks`, `recommended_stack`, `recommended_components`, `recommended_with_ci`, `gitignored_agents`, `case_mismatches`, `symlinked_directives`, `custom_scripts`, `custom_skills`, `custom_agents`, `existing_ci_workflows`, `existing_makefile`, `existing_hooks_path`, `historical_stats`, `auto_baseline_guard`, `conflicts`) with `additionalProperties: false` per [`2026-12-06-brownfield-adopt-and-updater-safety-design.md`](2026-12-06-brownfield-adopt-and-updater-safety-design.md).
- `auto_baseline_guard` MUST preserve the exact 26 canonical keys (`len(auto_baseline_guard) == 26`): AST extraction populates existing keys (`protected_paths`, `forbid_em_dash`, `forbid_coauthored_by`, `enable_live_receipt_gate`, `live_receipt_path`) without adding or removing any key.

#### 2. `conflicts[]` Item Schema & Canonical Codes
Every item in `conflicts` conforms strictly to `{"code": str, "severity": "blocker"|"warning"|"info", "path": str, "message": str, "resolution": str}` with non-empty strings for all five keys:

| Code | Severity | Path | Trigger Condition |
| :--- | :--- | :--- | :--- |
| `roadmap-incompatible-docs-chain` | `warning` | `docs/plans/00-ROADMAP.md` | `"gates"` excluded from recommended components, `docs/plans/00-ROADMAP.md` absent on disk, and `custom_docs_chain_exempts_roadmap(repo)` is `False`. |
| `existing-antigravity-hooks` | `info` | `_agents/hooks.json` | `"gates"` excluded from recommended components and `exact_regular_file(repo, "_agents/hooks.json")` is `True`. |
| `dormant-guard-config-deferred` | `info` | `.sdlc/guard.json` | `"gates"` excluded from recommended components, `exact_regular_file(repo, ".claude/hooks/guard.py")` is `True`, and `.sdlc/guard.json` does not exist on disk. |
| `guard-ast-dynamic` | `info` | `.claude/hooks/guard.py` | `inspect_claude_guard(repo)` encounters dynamic non-literal assignments on tracked guard constants or read/decode/syntax `parse_error`. |
| `catalog-skill-replace` | `info` | `.claude/skills/<name>` | Physical `.claude/skills/<name>` where `<name> in CATALOG_SKILLS`. |
| `custom-skill` | `info` | `<skill_rel>` | Non-catalog skill under `.claude/skills/`, `_agents/skills/`, or `.agents/skills/` (or modified catalog skill under `.agents/skills/`). |
| `catalog-agent-replace` | `info` | `.claude/agents/<stem>.md` | Physical `.claude/agents/<stem>.md` where `<stem> in CATALOG_AGENTS`. |
| `retired-sdlc-agent` | `warning` | `.claude/agents/<stem>.md` | Physical `.claude/agents/<stem>.md` where `<stem> in RETIRED_SDLC_AGENTS`. |
| `custom-agent-sdlc-check` | `warning` | `<agent_rel>` | Non-catalog, non-retired agent file whose text/front-matter matches `SDLC_AGENT_HINT_KEYWORDS` (case-insensitive). |
| `custom-agent` | `info` | `<agent_rel>` | Non-catalog, non-retired agent file matching zero `SDLC_AGENT_HINT_KEYWORDS`. |
| `redundant-agents-pointer` | `info` | `_agents/skills.json` or `_agents/agents.json` | Valid JSON `entries` list containing at least one entry with normalized `path` in `{".claude/skills", ".agents/skills"}` (for `skills.json`) or `{".claude/agents", ".agents/agents"}` (for `agents.json`). |
| `invalid-agents-pointer` | `warning` | `_agents/skills.json` or `_agents/agents.json` | File exists as regular non-symlink file, but JSON decode fails or top-level object lacks a `list` `"entries"` key. |

**`_collect_conflicts` Signature, Gating & Mutual Exclusion (`adopt.py`)**:
- Exact signature: `def _collect_conflicts(inspection: RepoInspection, recommended_components: Sequence[str] | None = None) -> list[dict[str, str]]:` (computing `recommend_components(inspection)` when `recommended_components is None`; `build_audit_report` passes `rec_components`).
- The three `gates`-excluded conflict codes (`roadmap-incompatible-docs-chain`, `existing-antigravity-hooks`, `dormant-guard-config-deferred`) emit ONLY when `"gates" not in rec_set` AND their path/guard preconditions hold.
- Keep `inspect_repo._detect_custom_skills` and `inspect_repo._detect_custom_agents` untouched so `RepoInspection.custom_skills` and `RepoInspection.custom_agents` remain backward-compatible; enforce mutually exclusive conflict codes inside `_collect_conflicts`:
  - **Skills**: iterate `inspection.custom_skills`; `.claude/skills/<name>` emits `catalog-skill-replace` (`info`) when `<name> in CATALOG_SKILLS` and `custom-skill` (`info`) ONLY when `<name> not in CATALOG_SKILLS` (never double-emitting both); `_agents/skills/...` and `.agents/skills/...` emit `custom-skill` (`info`).
  - **Agents**: first scan ALL regular non-symlink `.md` files directly inside physical `.claude/agents/` (when not `.agent-surfaces-copy`, ignoring `.DS_Store` and non-`.md` entries) **regardless of `known_upstream`**, recording each path in `seen_agent_rels`: `<stem> in CATALOG_AGENTS` -> `catalog-agent-replace` (`info`); `elif <stem> in RETIRED_SDLC_AGENTS` -> `retired-sdlc-agent` (`warning`); `else` -> `custom-agent-sdlc-check` (`warning`) if `SDLC_AGENT_HINT_KEYWORDS` matches text (case-insensitive) else `custom-agent` (`info`). Then iterate `inspection.custom_agents` skipping any `rel in seen_agent_rels` and emitting `custom-agent-sdlc-check` (`warning`) or `custom-agent` (`info`).

#### 3. Internal Python 3.9+ Inspection Dataclasses (`inspect_repo.py`)
```python
@dataclasses.dataclass(frozen=True)
class ClaudeGuardInspection:
    present: bool = False
    protected_paths: tuple[str, ...] = ()
    forbid_em_dash: bool = False
    forbid_coauthored_by: bool = False
    enable_live_receipt_gate: bool = False
    live_receipt_path: str | None = None
    dynamic_flags: tuple[str, ...] = ()
    parse_error: str | None = None
```
`RepoInspection` adds default-safe inspected fields at the end of the dataclass (preserving compatibility with any direct `RepoInspection(...)` unit-test constructors):
- `roadmap_exempted: bool = True` (populated by `inspect_repo` via `custom_docs_chain_exempts_roadmap(resolved)`)
- `has_antigravity_hooks: bool = False` (populated via `exact_regular_file(resolved, "_agents/hooks.json", git_tracked=tracked)`)
- `has_claude_guard: bool = False` (populated via `exact_regular_file(resolved, ".claude/hooks/guard.py", git_tracked=tracked)`)
- `claude_guard: ClaudeGuardInspection = dataclasses.field(default_factory=ClaudeGuardInspection)` (populated via `inspect_claude_guard(resolved, git_tracked=tracked)`)

`recommend_components(inspection)` reads `inspection.has_claude_guard or exact_regular_file(inspection.target, ".claude/hooks/guard.py")` when deciding whether to omit `"gates"`.

#### 4. `.sdlc/manifest.json` Recording Rules
- `.claude/skills` -> `{"ownership": "managed", "symlink_target": "../.agents/skills"}` and `.claude/agents` -> `{"ownership": "managed", "symlink_target": "../.agents/agents"}` are recorded when symlinks are present after consolidation.
- Omitted files (`docs/plans/00-ROADMAP.md` when skipped, `.sdlc/guard.json` when deferred, `.agents/hooks.json` when skipped due to `_agents/hooks.json`) MUST NOT appear in `manifest["files"]`.
- Bespoke moved items (`.agents/skills/<bespoke>/...` and `.agents/agents/<bespoke>.md`) are omitted from `manifest["files"]` so routine `--update` runs never overwrite or delete them.

---

### 3.4 Interface & Module Contracts (Zero-Decision Rules)

#### 1. `00-ROADMAP.md` Skip & Bare Citation (`inspect_repo.py`, `adopt.py`, `update.py`, `.agents/agents/product-owner.md`, `templates/AGENTS.md`, `templates/README.md`)
- **`custom_docs_chain_exempts_roadmap(repo: pathlib.Path) -> bool`** in `scripts/bootstrap/engine/inspect_repo.py`:
  - Returns `True` if `not exact_regular_file(repo, "scripts/check_docs_chain.py")`.
  - When `exact_regular_file(repo, "scripts/check_docs_chain.py")` is `True`, reads its UTF-8 text (`errors="ignore"`; on `OSError`, returns `False` instead of silently assuming exemption) and returns `"00-ROADMAP.md" in text`.
- **`adopt.py` (`run_adopt`) and `update.py` (`_execute_update`)**:
  - When `"gates" not in active_set`, `not force`, `not custom_docs_chain_exempts_roadmap(resolved)`, and `(resolved / "docs" / "plans" / "00-ROADMAP.md")` neither exists nor is a symlink:
    - Do NOT write `docs/plans/00-ROADMAP.md` to `resolved` (and omit from `files_map` / `new_files_map`).
    - Append `("docs/plans/00-ROADMAP.md", src_path, src_sha)` to `upstream_copies` so live runs save `.sdlc/.backup/<UTC>/upstream/docs/plans/00-ROADMAP.md` (and `--dry-run` performs zero writes).
    - Append `[ADVISORY]` pointing to `__UPSTREAM_REF__:docs/plans/00-ROADMAP.md`.
  - When `"gates" in active_set`, OR `force` is `True`, OR `custom_docs_chain_exempts_roadmap(resolved)` is `True`, OR `docs/plans/00-ROADMAP.md` already exists on disk: preserve existing `adopt.py` / `update.py` emission and preservation rules unchanged.
- **Bare `00-ROADMAP.md` Citations & Emitted Surface Templates**:
  - `.agents/agents/product-owner.md` lines 3, 14, and 21:
    - Line 3 (`description`): `"Stage 1 (Intent) and Stage 6 incidents. Interviews the requester, captures problem, outcome, constraints, and non-goals into docs/intent/, and maintains 00-ROADMAP.md (when present). Never designs implementation or writes code."`
    - Line 14: `- Keep \`00-ROADMAP.md\` (when present) current when priorities change.`
    - Line 21: `- Write only under \`docs/intent/\` and \`00-ROADMAP.md\` (when present).`
    - Regenerate `.codex/agents/product-owner.toml` and `.github/agents/product-owner.agent.md` via `python3 scripts/agent_surfaces.py sync` during Stage 3 Build so `agent_surfaces.py check` Rule 5 passes.
  - `scripts/bootstrap/templates/AGENTS.md` line 100:
    - Replace ``; milestones in `docs/plans/00-ROADMAP.md`.`` with ``; milestones in `00-ROADMAP.md` (when present).``
  - `scripts/bootstrap/templates/README.md` lines 3 and 38:
    - Line 3 badge target: change `(docs/plans/00-ROADMAP.md)` to `(docs/plans/README.md)` (which is always emitted by `baseline`).
    - Line 38: change `` (`docs/plans/00-ROADMAP.md`). `` to `` (`00-ROADMAP.md` when present). ``
  - Verified across all 40 `baseline` + `surfaces` embeds in `scripts/bootstrap/embeds.json`: `scripts/bootstrap/templates/plans-README.md` line 18 already cites bare `` `00-ROADMAP.md` ``, and no other `baseline` + `surfaces` template or surface triggers CodaHive's `_CITATION` (`docs/(?:specs|plans|intent)/[0-9][0-9A-Za-z._-]*\.md`). `scripts/bootstrap/embeds.json` counts (`38` verbatim / `14` tokenized / `38` template = `90` total) stay unchanged and are rebuilt into `bootstrap.sh` during Stage 3.

#### 2. Hook Deduplication & Cwd-Safe `PreToolUse`-Only Command (`update.py`, `adopt.py`)
- **`_render_hooks_for_claude_guard`** in `scripts/bootstrap/engine/update.py`:
  - Loads upstream `"agents-hooks"` bytes, renders tokens, and parses as JSON (`json.loads`). If parsing fails or top-level is not a `dict`, return `(None, upstream)` without silent fallback to broken substring replacement.
  - Defines exact cwd-safe shell command constant:
    `CLAUDE_GUARD_HOOK_CMD = "if [ -f .claude/hooks/guard.py ]; then python3 .claude/hooks/guard.py; else python3 ../.claude/hooks/guard.py; fi"`
  - For each `section_obj` in the parsed top-level `dict` where `isinstance(section_obj, dict)`:
    - Remove `"Stop"` via `section_obj.pop("Stop", None)`.
    - Under `section_obj.get("PreToolUse")` (when `list`), replace `"command"` on every hook entry dict containing `"command"` inside `matcher_block.get("hooks")` with `CLAUDE_GUARD_HOOK_CMD`.
  - Return `((json.dumps(data, indent=2) + "\n").encode("utf-8"), upstream)`.
- **`_handle_surfaces_without_gates_hooks`** in `scripts/bootstrap/engine/update.py`:
  - Runs when `"surfaces" in active_set`, `"gates" not in active_set`, and neither `<scripts_dir_rel>/agent_guard.py` nor `scripts/agent_guard.py` exists.
  - For `rel == ".agents/hooks.json"`:
    1. If `exact_regular_file(target, "_agents/hooks.json")` is `True` and `not force`:
       - Skip writing `.agents/hooks.json` (do NOT append `(rel, src_path)` to `out`).
       - Write `src_path` bytes into `upstream_hooks.json` inside `hooks_tmp_dir` (OS temp dir, cleaned in `finally`), append `(rel, upstream_file, upstream_sha)` to `upstream_copies` (so live runs write `.sdlc/.backup/<UTC>/upstream/.agents/hooks.json`), and emit `"[ADVISORY] Skipped .agents/hooks.json because _agents/hooks.json already exists; merge upstream hook rules from __UPSTREAM_REF__:.agents/hooks.json"`.
    2. Else if `has_claude_guard` (`exact_regular_file(target, ".claude/hooks/guard.py")` is `True`):
       - Always call `_render_hooks_for_claude_guard(...)` to obtain `(rewritten, upstream)`. If `rewritten is None or upstream is None`, omit `(rel, src_path)` from `out` and emit deferred `[ADVISORY]` (NEVER pass unrewritten `agent_guard.py` upstream `src_path` through).
       - Write `rewritten` to `hooks.json` (`rewritten_file`) inside `hooks_tmp_dir` (OS temp dir, cleaned in `finally`).
       - If `not exists_on_disk or force`:
         - Write `upstream` to `upstream_hooks.json` (`upstream_file`) in `hooks_tmp_dir`, append `(rel, rewritten_file)` to `out`, append `(rel, upstream_file, upstream_sha)` to `upstream_copies`, and emit `"[ADVISORY] .agents/hooks.json points to .claude/hooks/guard.py (PreToolUse only, cwd-safe); merge upstream hook rules from __UPSTREAM_REF__:.agents/hooks.json"`.
       - Else (`exists_on_disk and not force`):
         - Safely read existing regular file bytes when `exact_regular_file(target, rel)` is `True` (`on_disk = (target / rel).read_bytes()`, else `None`).
         - Append `(rel, rewritten_file)` to `out` silently (do NOT append to `upstream_copies` or emit the `"points to"` `[ADVISORY]` here), and NEVER pass unrewritten `agent_guard.py` `src_path` through:
           - When `on_disk == rewritten`: `adopt.py` (`existing_bytes == src_bytes`) and `update.py` (`dst_sha == src_sha`) both classify `.agents/hooks.json` as `UNCHANGED` silently without duplicate upstream backups or `WARN+SKIP`.
           - When `on_disk != rewritten` and `".agents/hooks.json"` is in `pristine_upgrade` during `--update` (unmodified manifest-tracked older `guard.py` hook config): `update.py` upgrades `.agents/hooks.json` cleanly (`UPDATE`) to the cwd-safe `PreToolUse`-only `rewritten` bytes.
           - When `on_disk != rewritten` and customized (or symlink): `adopt.py` preserves the customized file (`WARN+SKIP`), and `update.py` preserves customized files (`SKIP (user-owned)`) and symlinks (`WARN+SKIP (modified)`), storing `rewritten_file` (never broken `agent_guard.py`) as the upstream merge reference.
    3. Else if `exists_on_disk and not force` (`has_claude_guard` is `False`):
       - Pass `(rel, src_path)` through to `out` so existing `.agents/hooks.json` preservation (`WARN+SKIP` / `SKIP (user-owned)`) applies.
    4. Else (`has_claude_guard` is `False` and `(not exists_on_disk or force)`):
       - Omit `(rel, src_path)` from `out` and emit existing deferred `[ADVISORY]`.
  - For `rel == ".claude/settings.json"`: retain existing behavior (pass `(rel, src_path)` through if `exists_on_disk and not force`, else defer with `[ADVISORY]`).

#### 3. Unified `.claude/` -> `.agents/` Consolidation, Replacement/Retention & Pointer Pruning (`constants.py`, `inspect_repo.py`, `adopt.py`, `adopt-sdlc/SKILL.md`)
- **`constants.py` additions**:
  - `RETIRED_SDLC_AGENTS: frozenset[str]` containing exact 23 stems:
    `{"code-reviewer", "code_reviewer", "pr-reviewer", "pr_reviewer", "reviewer", "security-reviewer", "security_reviewer", "planner", "plan-author", "spec-writer", "spec_writer", "spec-architect", "qa-engineer", "qa_engineer", "test-engineer", "test_engineer", "implementer", "docs-auditor", "docs_auditor", "drift-auditor", "drift_auditor", "release-manager", "release_manager"}`
  - `SDLC_AGENT_HINT_KEYWORDS: tuple[str, ...]` (case-insensitive substring patterns checked on custom non-catalog, non-retired agent file text):
    `("code review", "pr review", "pull request", "spec review", "plan review", "implementation plan", "sdlc", "docs chain", "docs-chain", "drift report", "drift-report", "adversarial review", "release manager", "roadmap", "00-roadmap", "check_docs_chain", "agent_guard")`
- **`adopt.py` consolidation execution** (runs unconditionally under `--adopt` whenever `"surfaces" in active_set` and `abort_agents` is `False`, BEFORE the `staged_files` copy loop and `staged_symlinks` loop; requires no extra CLI flag):
  - **Fail-safe guard & `abort_agents` `.agents/hooks.json` `[MANUAL MIGRATION]` guard**: If `abort_agents` is `True`, skip all `.claude/` consolidation, symlink creation, and `_agents/{skills,agents}.json` pruning; leave physical `.claude/{skills,agents}/`, symlinks, and `_agents/*.json` untouched. Guard the `abort_agents` `.agents/hooks.json` `[MANUAL MIGRATION]` check in `adopt.py` (`rel == ".agents/hooks.json" and "gates" not in active_set and exact_regular_file(resolved, ".claude/hooks/guard.py")`) with `and not exact_regular_file(resolved, "_agents/hooks.json")` so no false migration warning fires when `_agents/hooks.json` already exists.
  - **`_agents/rules/*` invariant**: Never read-mutate, move, rename, or delete any file under `_agents/rules/`.
  - **`.DS_Store` ignore invariant**: Ignore `.DS_Store` when scanning/iterating physical `.claude/skills/`, physical `.claude/agents/`, and when comparing duplicated skill directory trees so macOS Finder metadata never leaks into `.agents/` or triggers a false differing collision.
  - **Physical `.claude/skills/`** (when `is_physical_dir(resolved, ".claude/skills")` and not `(resolved / ".claude/skills/.agent-surfaces-copy").is_file()`):
    - Iterate `sorted((resolved / ".claude" / "skills").iterdir())`:
      - Skip `entry.name == ".DS_Store"`.
      - For physical directory `<name>` where `entry.is_dir() and not entry.is_symlink()` and `<name> in CATALOG_SKILLS`:
        - On live apply (`not dry_run`): back up `.claude/skills/<name>` to `.sdlc/.backup/<UTC>/.claude/skills/<name>` via `backup_file`, then remove `.claude/skills/<name>` (`shutil.rmtree`) and set `mutated = True` so `staged_files` writes upstream `.agents/skills/<name>/` directly (no manual merge). (If `.agents/skills/<name>` already existed independently on disk, preserve pre-existing `.agents/skills/<name>` unless `--force`, matching `sdlc-tidy` idempotency.)
        - Log `  [BACKUP+REPLACE] .claude/skills/<name> -> .agents/skills/<name>/ (upstream catalog)`.
      - For physical directory `<name>` where `entry.is_dir() and not entry.is_symlink()` and `<name> not in CATALOG_SKILLS` (bespoke skill):
        - Run `check_write_safety(resolved, f".agents/skills/{name}", force=force)`. If `not safety.safe`, record `[MANUAL MIGRATION]` (`safety.detail`), mark `skills_consolidated = False`, and leave `.claude/skills/<name>` untouched without backup.
        - Else if `.agents/skills/<name>` does not exist (`not exists() and not is_symlink()`): on live apply (`not dry_run`), back up `.claude/skills/<name>` to `.sdlc/.backup/<UTC>/.claude/skills/<name>`, ensure `.agents/skills` parent exists, move intact (`shutil.move`) to `.agents/skills/<name>/`, and set `mutated = True`. Log `  [MOVE] .claude/skills/<name> -> .agents/skills/<name>/`.
        - Else (`.agents/skills/<name>` already exists): compare directory trees ignoring `.DS_Store`; if identical, on `not dry_run` back up and remove `.claude/skills/<name>` (`shutil.rmtree`, `mutated = True`) and log `[REMOVE] duplicate`; else on `not dry_run` back up `.claude/skills/<name>` (never write backups under `--dry-run`), leave both intact, record `[MANUAL MIGRATION]` for `.claude/skills/<name>`, and mark `skills_consolidated = False`.
      - For any stray entry inside `.claude/skills/` (regular non-symlink file or symlink, including symlink-to-dir; never pass symlinks to `shutil.rmtree`):
        - If `entry.is_file() and not entry.is_symlink()`, check `check_write_safety(resolved, f".agents/skills/{entry.name}", force=force)` and absence of `.agents/skills/<entry.name>`; if safe and non-colliding, on `not dry_run` back up and move (`mutated = True`); else record `[MANUAL MIGRATION]` and mark `skills_consolidated = False` (backing up differing collisions only when `not dry_run`).
        - If `entry.is_symlink()`: record `[MANUAL MIGRATION]` and mark `skills_consolidated = False`.
    - Once all items are processed and `.claude/skills/` has no unresolved non-`.DS_Store` items (`skills_consolidated == True`): on live apply (`not dry_run`), if a stray regular `.DS_Store` remains inside physical `.claude/skills/`, back it up via `backup_file` and unlink it (only when zero non-`.DS_Store` entries remain), then `rmdir()` physical `.claude/skills/`, create symlink `.claude/skills -> ../.agents/skills`, set `mutated = True`, record `files_map[".claude/skills"] = {"ownership": "managed", "symlink_target": "../.agents/skills"}`, and log `  [CONSOLIDATE] .claude/skills -> ../.agents/skills`.
  - **Physical `.claude/agents/`** (when `is_physical_dir(resolved, ".claude/agents")` and not `(resolved / ".claude/agents/.agent-surfaces-copy").is_file()`):
    - Iterate `sorted((resolved / ".claude" / "agents").iterdir())`:
      - Skip `entry.name == ".DS_Store"`.
      - For regular non-symlink `.md` file `<stem>.md` (`entry.is_file() and not entry.is_symlink() and entry.suffix == ".md"`):
        - If `stem in CATALOG_AGENTS`: on live apply (`not dry_run`), back up `.claude/agents/<stem>.md` to `.sdlc/.backup/<UTC>/.claude/agents/<stem>.md`, unlink `.claude/agents/<stem>.md`, and set `mutated = True` so `staged_files` writes upstream `.agents/agents/<stem>.md` directly (`[BACKUP+REPLACE]`).
        - Else if `stem in RETIRED_SDLC_AGENTS`: on live apply (`not dry_run`), back up `.claude/agents/<stem>.md` to `.sdlc/.backup/<UTC>/.claude/agents/<stem>.md`, unlink `.claude/agents/<stem>.md`, and set `mutated = True` (`[REMOVE] .claude/agents/<stem>.md (retired SDLC agent)`).
        - Else (bespoke/non-catalog agent): run `check_write_safety(resolved, f".agents/agents/{entry.name}", force=force)`. If `not safety.safe`, record `[MANUAL MIGRATION]` (`safety.detail`), mark `agents_consolidated = False`, and leave `.claude/agents/<entry.name>` untouched. Else if `.agents/agents/<entry.name>` does not exist: on `not dry_run`, back up `.claude/agents/<entry.name>` and move intact to `.agents/agents/<entry.name>` (`mutated = True`, `[MOVE]`). Else if `.agents/agents/<entry.name>` bytes match identically: on `not dry_run`, back up and unlink `.claude/agents/<entry.name>` (`mutated = True`, `[REMOVE] duplicate`). Else (differing collision): on `not dry_run` back up `.claude/agents/<entry.name>` (strictly zero writes under `--dry-run`), leave both intact, record `[MANUAL MIGRATION]`, and mark `agents_consolidated = False`. When file text (case-insensitive) contains any keyword in `SDLC_AGENT_HINT_KEYWORDS`, emit `[ADVISORY]` flagging `.agents/agents/<stem>.md` for SDLC-overlap check during `/adopt-sdlc`.
      - For any non-`.md` regular file, symlink, or subdirectory inside `.claude/agents/`:
        - If `entry.is_file() and not entry.is_symlink()`, check `check_write_safety(resolved, f".agents/agents/{entry.name}", force=force)` and move only when non-colliding (`not dry_run` backup + move, `mutated = True`); else record `[MANUAL MIGRATION]` and mark `agents_consolidated = False` (with `if not dry_run:` on any differing-collision backup). Symlinks and subdirectories record `[MANUAL MIGRATION]` and mark `agents_consolidated = False`.
    - Once empty of non-`.DS_Store` items (`agents_consolidated == True`): on live apply (`not dry_run`), if a stray regular `.DS_Store` remains inside physical `.claude/agents/`, back it up via `backup_file` and unlink it (only when zero non-`.DS_Store` entries remain), then `rmdir()` physical `.claude/agents/`, create symlink `.claude/agents -> ../.agents/agents`, set `mutated = True`, record `files_map[".claude/agents"] = {"ownership": "managed", "symlink_target": "../.agents/agents"}`, and log `  [CONSOLIDATE] .claude/agents -> ../.agents/agents`.
  - **Symlink creation fallback & `gates`-excluded note**:
    - If `os.symlink` raises `(OSError, NotImplementedError)`, restore/keep safe state and record `[MANUAL MIGRATION]` without leaving dangling or empty directories, and do NOT prune `_agents/*.json`.
    - Existing `staged_symlinks` behavior (`adopt.py` + `emit.py`) remains unchanged: because `emit.py` skips running `agent_surfaces.py sync` when `"gates"` is excluded, without `"gates"`, `.claude/{skills,agents}` symlinks are created during `--adopt` whenever physical `.claude/{skills,agents}` directories were consolidated on disk (and preserved if already symlinks), while repos lacking physical `.claude/{skills,agents}` under `--components=baseline,surfaces` do not receive empty `.claude/` symlinks unless `"gates"` is enabled.
  - **`_agents/skills.json` and `_agents/agents.json` pruning** (runs strictly after corresponding symlink consolidation succeeds, meaning `.claude/skills` is symlink `../.agents/skills` for `_agents/skills.json` and `.claude/agents` is symlink `../.agents/agents` for `_agents/agents.json`, or would succeed under `--dry-run`):
    - Path normalization helper: replace `"\\"` with `"/"`, strip whitespace, strip leading `"./"`, strip trailing `"/"`.
    - Redundant path sets:
      - `_agents/skills.json`: `{".claude/skills", ".agents/skills"}`
      - `_agents/agents.json`: `{".claude/agents", ".agents/agents"}`
    - When `exact_regular_file(resolved, ptr_rel)` is `True`:
      - Parse JSON. If `OSError`, `UnicodeDecodeError`, `json.JSONDecodeError`, `not isinstance(data, dict)`, or `not isinstance(data.get("entries"), list)`: leave file untouched and emit `f"[ADVISORY] {ptr_rel} is invalid JSON or missing an 'entries' list; left untouched."`.
      - Filter `entries` keeping items that are NOT dicts whose normalized `"path"` string belongs to the redundant set.
      - If kept count == original count: do nothing (no backup, no mutation).
      - Else: on live apply (`not dry_run`), back up `ptr_rel` to `.sdlc/.backup/<UTC>/{ptr_rel}` BEFORE mutating (`mutated = True`):
        - If `len(kept) == 0`: unlink `resolved / ptr_rel`, log `  [REMOVE] {ptr_rel} (all redundant pointers retired; backed up)`.
        - If `len(kept) >= 1`: set `data["entries"] = kept`, write `json.dumps(data, indent=2) + "\n"`, log `  [REWRITE] {ptr_rel} (pruned redundant .claude/.agents entries; retained {len(kept)})`.
  - **`adopt.py` Next Steps when `.sdlc/guard.json` was deferred**:
    - When `.sdlc/guard.json` was deferred to `.sdlc/.backup/<UTC>/upstream/.sdlc/guard.json` (not written at repo root), print `"  1. Review preserved .claude/hooks/guard.py (upstream reference in <resolved_upstream_path>)."` instead of `"  1. Review .sdlc/guard.json baseline fields and preserved files."`.
  - **`--update` vs `--adopt` boundary**: `update.py` keeps its existing `sdlc-legacy`/`sdlc-tidy` Phase A safety rules (`MANAGED_LEGACY_AGENTS` `_pristine()` preservation, no auto-removal of `RETIRED_SDLC_AGENTS`, no `_agents/*.json` pruning).
- **`.agents/skills/adopt-sdlc/SKILL.md`**:
  - Update steps 2–4 and checklist to reflect:
    - Automatic `.claude/` -> `.agents/` consolidation (`CATALOG_SKILLS`/`CATALOG_AGENTS` replaced directly; retired SDLC agents backed up & removed; bespoke items kept in `.agents/` and `_agents/rules/*` untouched; `_agents/{skills,agents}.json` pruned).
    - Reviewing `custom-agent-sdlc-check` warning items and mapping bespoke skills/agents in `AGENTS.md`.
    - `00-ROADMAP.md` compatibility skip (`roadmap-incompatible-docs-chain`), hook deduplication (`existing-antigravity-hooks` vs cwd-safe `PreToolUse`-only `.agents/hooks.json`), and deferred `` `sdlc-guard.json` `` (`dormant-guard-config-deferred`) with AST-inherited parity.
  - Token, Rule 10 & budget constraints enforced by `agent_surfaces.py check` and `test_multi_tool_directives.py`: word count `<= 600`, description `<= 1024` chars, zero `LEGACY_TOKENS`, retain literal `"scripts/"` and `` "`sdlc-guard.json`" `` (for `embeds.json` `skill-adopt-sdlc` tokenization), NEVER include literal `".sdlc/scripts/"`, `".sdlc/guard.json"`, `"@SDLC_SCRIPTS_REL@"`, or `"@GUARD_CFG_REL@"`, and NEVER use Rule 10 trigger/placeholder phrases such as `` `<stem>` subagent `` or `` `<name>` skill `` (which trigger `scripts/agent_surfaces.py check` Rule 10 unknown-skill/unknown-subagent errors; cite file paths like `.agents/agents/<stem>.md` instead).

#### 4. Non-Dormant, AST-Inherited `.sdlc/guard.json` (`inspect_repo.py`, `adopt.py`, `update.py`)
- **`inspect_claude_guard(repo: pathlib.Path, *, git_tracked: set[str] | None = None) -> ClaudeGuardInspection`** in `inspect_repo.py`:
  - Uses `exact_regular_file(repo, ".claude/hooks/guard.py", git_tracked=git_tracked)`; if `False`, returns empty `ClaudeGuardInspection(present=False, ...)`.
  - Reads UTF-8 text and runs `ast.parse(text)` inside `try ... except (OSError, UnicodeDecodeError, SyntaxError) as exc:`; on failure, returns `ClaudeGuardInspection(present=True, ..., dynamic_flags=("parse_error",), parse_error=f"{type(exc).__name__}: {exc}")` (zero `AST-004` silent swallow).
  - Walks `ast.walk(tree)` read-only (evaluating `ast.Assign` and `ast.AnnAssign` targets matching constant names, plus `ast.FunctionDef` / `ast.AsyncFunctionDef` names):
    - `PROTECTED` / `PROTECTED_PATHS`: statically evaluate literals via `ast.literal_eval` (and 1-arg `frozenset`/`set`/`tuple`/`list` wrapper calls over literal iterables). Non-literal/dynamic expressions append `"protected_paths"` to `dynamic_flags`. Deduplicate valid non-empty strings preserving order.
    - `EM_DASH`: statically evaluate via `ast.literal_eval`; `val == "\u2014"` sets `forbid_em_dash = True`; non-literal appends `"forbid_em_dash"` to `dynamic_flags`.
    - `_COAUTHOR` / `COAUTHOR`: static string literal OR `re.compile(<const_str>, ...)` sets `forbid_coauthored_by = True`; `None`/`False` keeps `False`; other non-literal expression appends `"forbid_coauthored_by"` to `dynamic_flags`.
    - `LIVE_RECEIPT_REL`: static non-empty `str` sets `live_receipt_path = val.strip()` and `enable_live_receipt_gate = True`; `None`/`""` keeps `None` and `False`; non-literal appends `"live_receipt_path"` to `dynamic_flags`.
    - `def check_live_receipt*`: any `ast.FunctionDef` or `ast.AsyncFunctionDef` in `ast.walk(tree)` whose `name.startswith("check_live_receipt")` sets `enable_live_receipt_gate = True`.
- **`build_auto_baseline_guard(inspection, *, with_live_gate=False)`** in `adopt.py`:
  - Sets `protected_paths` from `list(inspection.claude_guard.protected_paths)`.
  - Sets `forbid_em_dash` from `inspection.claude_guard.forbid_em_dash`.
  - Sets `forbid_coauthored_by` from `inspection.claude_guard.forbid_coauthored_by`.
  - Sets `enable_live_receipt_gate` to `bool(with_live_gate or inspection.claude_guard.enable_live_receipt_gate)`.
  - Sets `live_receipt_path` to `inspection.claude_guard.live_receipt_path or ".playwright-mcp/live-verification-receipt.json"`.
  - Keeps total guard config key count at exactly `26`.
- **Deferring dormant `.sdlc/guard.json`**:
  - In `adopt.py` (`run_adopt`): when `"gates" not in active_set`, `exact_regular_file(resolved, ".claude/hooks/guard.py")` is `True`, `(resolved / ".sdlc" / "guard.json")` does not exist (nor symlink), and `not force`:
    - Skip writing `.sdlc/guard.json` to `resolved` (and omit from `files_map` / `manifest["files"]`).
    - Queue `(".sdlc/guard.json", src_path, src_sha)` in `upstream_copies` so live runs write `.sdlc/.backup/<UTC>/upstream/.sdlc/guard.json` containing the complete AST-inherited `auto_guard` JSON.
    - Emit `"[ADVISORY] Omitted dormant .sdlc/guard.json because 'gates' is excluded and .claude/hooks/guard.py is active; reference baseline saved in __UPSTREAM_REF__:.sdlc/guard.json"`.
  - In `update.py` (`_execute_update`): when `"gates" not in active_set`, `exact_regular_file(target, ".claude/hooks/guard.py", git_tracked=tracked)` is `True`, `not force`, `rel in (".sdlc/guard.json", "sdlc-guard.json")`, and `dst_bytes is None`:
    - Skip creating `rel` at `target`, queue `(rel, src_path, src_sha)` in `upstream_copies`, and emit `[ADVISORY]` pointing to `__UPSTREAM_REF__:{rel}`.

#### 5. Test Assertion Impact & Regression Matrix
Audit of existing tests across the target suites (`tests/unit/test_{multi_tool_directives,bootstrap_engine,bootstrap_adopt_and_update,bootstrap_embed_parity,readme_cleanliness,docs_alignment}.py` and `tests/integration/test_bootstrap_e2e.py`) confirms `tests/unit/test_readme_cleanliness.py` and `tests/unit/test_docs_alignment.py` remain untouched (zero existing tests assert `docs/plans/00-ROADMAP.md` inside `scripts/bootstrap/templates/{AGENTS,README}.md`) and specifies exact Stage 3 additions/updates:

| Test File | Preserved Existing Assertions | Required New / Updated Coverage in Stage 3 |
| :--- | :--- | :--- |
| `tests/unit/test_multi_tool_directives.py` | `test_agent_surfaces_check_passes`, `test_subagent_catalog_and_claude_symlinks` (front matter keys), `test_every_skill_has_guardrail_sections` (<= 600 words), `test_layout_token_sources_present` (bare `00-ROADMAP.md (when present)` passes `product-owner.md` verbatim check), `test_guard_wired_for_hook_capable_harnesses`, `test_adopt_sdlc_skill_contract` (`templates/AGENTS.md` checks) | Update/extend `test_adopt_sdlc_skill_contract` to verify updated `.claude/` consolidation and deferred guard/roadmap instructions while keeping `scripts/`, `` `sdlc-guard.json` ``, <= 600 words, zero `LEGACY_TOKENS`, zero Rule 10 unknown skill/subagent phrasing, and zero forbidden `.sdlc/*` literals; verify bare `00-ROADMAP.md` in `templates/{AGENTS,README}.md`. |
| `tests/unit/test_bootstrap_engine.py` | `TestConstants`, `TestCorpus`, `TestInspectRepo`, `TestEmit` (direct `emit_sdlc_tree` without `.claude/hooks/guard.py` still writes `.sdlc/guard.json`), `TestManifestPluginsWizard`, `TestBuildBootstrapZipapp` | Add unit assertions for `RETIRED_SDLC_AGENTS` (23 stems, disjoint from `CATALOG_AGENTS`), `SDLC_AGENT_HINT_KEYWORDS`, `custom_docs_chain_exempts_roadmap`, `RepoInspection` direct-constructor backward-compatible defaults, and `inspect_claude_guard` (static literals + dynamic AST fallback + syntax error without silent swallow). |
| `tests/unit/test_bootstrap_adopt_and_update.py` | `TestCliExitContract`, `test_audit_json_is_zero_write_and_matches_schema_with_docs_chain_counts` (19 keys, 26 guard keys, conflict schema), `test_adopt_foreign_sdlc_non_overlapping_components_and_hooks` (`../.claude/hooks/guard.py` substring still matches, `manifest["components"] == ["baseline", "surfaces"]`), `test_adopt_surfaces_without_gates_no_guard_defers_hooks_and_advises`, `test_adopt_runs_ensure_agents_unignored_before_writes_and_aborts_on_external_ignore_without_gitignore`, `TestUpdateEngineSafety` | Update/add assertions in `TestAdoptEngine` & `TestUpdateEngineSafety` verifying: `00-ROADMAP.md` skipped (`not force`) + saved to `upstream/docs/plans/00-ROADMAP.md` + `roadmap-incompatible-docs-chain` conflict; `_agents/hooks.json` deduplication (`existing-antigravity-hooks` + `abort_agents` suppression); cwd-safe `PreToolUse`-only `.agents/hooks.json` without `"Stop"` + repeat `--adopt --yes` `UNCHANGED` idempotency + `--update --yes` upgrade of pristine older `guard.py` hook + `SKIP (user-owned)` preservation of customized `.agents/hooks.json` (never emitting `agent_guard.py`); mutually exclusive `conflicts[]` (`catalog-skill-replace`, `catalog-agent-replace` on pristine `.claude/agents/verifier.md`, `retired-sdlc-agent` `warning`, `custom-agent-sdlc-check`); `.claude/{skills,agents}` consolidation (incl. `.DS_Store`, symlink-to-dir safety, `.claude/agents/` `check_write_safety`, `--dry-run` differing-collision zero-write, `_agents/{skills,agents}.json` pruning/retirement, `abort_agents=True` fail-safe); dormant `.sdlc/guard.json` deferred to `upstream/.sdlc/guard.json` + adjusted Next Steps line + AST-inherited `auto_baseline_guard` + `--with-live-gate` override + `--update` skip when `gates` absent. |
| `tests/unit/test_bootstrap_embed_parity.py` | `test_parity_set_counts` (90 total: 38 verbatim, 14 tokenized, 38 template), `test_every_surface_file_is_embedded_identically`, `test_build_bootstrap_check_passes`, `test_no_legacy_surface_heredocs_remain` | Preserved unchanged (`38/14/38 = 90`); requires rebuilding `bootstrap.sh` via `scripts/build_bootstrap.py build` in Stage 3 after editing `product-owner.md`, `templates/{AGENTS,README}.md`, `adopt-sdlc/SKILL.md`, and `scripts/bootstrap/engine/*.py`, and verifying zero `_CITATION` `docs/(?:specs|plans|intent)/[0-9]...\.md` hits across all 40 `baseline`+`surfaces` embeds. |
| `tests/integration/test_bootstrap_e2e.py` | All greenfield `init`, `--update`, legacy-to-tidy, `--keep-layout`, `--no-ci`, `--with-eval-integrity`, `--with-live-gate`, and `test_adopt_polyglot_brownfield_and_doctor_json` tests; `test_adopt_codahive_shaped_polyglot_foreign_sdlc_audit_and_apply` existing checks (`len(report) == 19`, `manifest["components"]`, `../.claude/hooks/guard.py` substring, subsequent `--update --yes`) | Extend `test_adopt_codahive_shaped_polyglot_foreign_sdlc_audit_and_apply` (and add foreign-SDLC polish E2E assertions) covering skipped `00-ROADMAP.md`, zero `_CITATION`/`check_agents_md` `00-ROADMAP.md` errors on emitted `AGENTS.md`/`README.md`, deferred `.sdlc/guard.json`, `PreToolUse`-only cwd-safe `.agents/hooks.json` tested from both repo root and `.agents/` plus repeat `--adopt` & `--update` non-corruption, `_agents/hooks.json` deduplication, `.claude/{skills,agents}` symlink consolidation + `RETIRED_SDLC_AGENTS` removal + `.DS_Store` safety + `_agents/{skills,agents}.json` pruning, `_agents/rules/*` preservation, and `abort_agents=True` protection. |

---

## 4. Alternatives Considered & Trade-Offs

1. **Dynamic Import or Subprocess Evaluation of `.claude/hooks/guard.py` and `scripts/check_docs_chain.py`**: Import target scripts with `importlib` or execute `--help`/inspection snippets in a subprocess to resolve `PROTECTED`, `EM_DASH`, and `00-ROADMAP.md` exemptions at runtime.
   - *Rejected by author*: Executes untrusted target repository Python code during a supposedly read-only `--audit`, violates the zero-execution constraint, and fails if the custom guard imports project-local or non-installed third-party packages. Static `ast.parse` plus deterministic text checks keep `--audit` fast, pure-stdlib, and safe on arbitrary untrusted trees while flagging dynamic constants via `guard-ast-dynamic`.

2. **Heuristic Keyword Deletion of Custom `.claude/agents/*.md` During Consolidation**: Delete any non-catalog `.claude/agents/*.md` whose text mentions review, planning, testing, or release keywords without human confirmation.
   - *Rejected by author*: Risk of destroying a bespoke domain agent (for example, an audio or data-audit agent) due to a broad keyword match. Restricting automatic removal (after `.sdlc/.backup/<UTC>/` backup) to the explicit 23-stem `RETIRED_SDLC_AGENTS` allowlist while keeping all other non-catalog agents in `.agents/agents/` and surfacing `custom-agent-sdlc-check` (`warning`) guarantees zero accidental loss of bespoke domain logic.

3. **Writing `.sdlc/guard.json` at Repo Root with a `"dormant": true` Marker or Deleting `00-ROADMAP.md` From `product-owner.md`**: Keep `.sdlc/guard.json` on disk marked dormant when `gates` is excluded, and strip `00-ROADMAP.md` mentions from `product-owner.md` entirely.
   - *Rejected by author*: A `.sdlc/guard.json` file at repo root misleads maintainers into editing it assuming it affects `.claude/hooks/guard.py`, and scripts like `sdlc_doctor.py` or maintainers reading the tree expect root `.sdlc/guard.json` to represent active gate configuration. Saving the AST-inherited baseline JSON under `.sdlc/.backup/<UTC>/upstream/.sdlc/guard.json` preserves full reference value without creating a misleading root config. Similarly, referencing bare `00-ROADMAP.md (when present)` in `product-owner.md` avoids custom `_CITATION` false positives while preserving `project-start` Product Owner roadmap duties when a roadmap file is used.

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| Accidental loss of bespoke skill or domain agent during `.claude/` consolidation | Custom team workflow deleted | Back up every replaced, moved, or removed file/dir under `.sdlc/.backup/<UTC>/` prior to mutation; remove only `RETIRED_SDLC_AGENTS` stems automatically; retain all other non-catalog agents and flag SDLC overlap via `custom-agent-sdlc-check`. |
| Pre-existing colliding directory/file in `.agents/` blocks clean move from physical `.claude/` | Partial move or overwritten `.agents/` customization | Skip overwrite on non-identical collisions, log `[MANUAL MIGRATION]`, leave physical `.claude/{skills,agents}/` intact without creating the symlink, and skip `_agents/{skills,agents}.json` pruning for that directory. |
| External/global gitignore (`core.excludesFile` or `.git/info/exclude`) ignores `.agents/` | Tracked skills/agents moved into `.agents/` become untracked | Run `ensure_agents_unignored` first; if `abort_agents` is `True`, skip all `.claude/` consolidation, symlinks, `.agents/` writes, and `_agents/*.json` pruning and emit `[MANUAL MIGRATION]`. |
| Malformed JSON or unexpected schema in `_agents/skills.json` or `_agents/agents.json` | Exception crashes `--adopt` or corrupts custom config | Validate top-level `dict` and `list` `"entries"` before pruning; on invalid JSON/schema, leave file untouched and emit `[ADVISORY]` + audit conflict `invalid-agents-pointer`. |
| Dynamic constants or syntax errors in `.claude/hooks/guard.py` | Crash during `--audit` or silently ignored rules (`AST-004`) | Catch `(OSError, UnicodeDecodeError, SyntaxError)` explicitly and record `parse_error`; surface `guard-ast-dynamic` (`info`) with concrete reason and fall back cleanly to defaults. |
| Subsequent `--update` after `--adopt --components=baseline,surfaces` emits omitted files | Dormant `.sdlc/guard.json` or unexempted `00-ROADMAP.md` reappears on update | Apply identical `gates`-excluded skip guards for `00-ROADMAP.md` and `.sdlc/guard.json` inside `update.py` Phase B. |
| `product-owner.md`, `templates/{AGENTS,README}.md`, or `adopt-sdlc/SKILL.md` edit causes surface/adapter/parity drift | `agent_surfaces.py check`, `test_multi_tool_directives.py`, or `test_bootstrap_embed_parity.py` fails | Run `agent_surfaces.py sync` to update `.codex/agents/product-owner.toml` and `.github/agents/product-owner.agent.md`, keep `adopt-sdlc/SKILL.md` `<= 600` words with required tokens and zero Rule 10 unknown refs, and rebuild `bootstrap.sh`. |
| Python 3.10+ syntax introduced in `inspect_repo.py`, `adopt.py`, or `update.py` | `test_py39_compat.py` and stock Python 3.9 hosts fail | Include `from __future__ import annotations`, avoid Python 3.10+ runtime union syntax (`isinstance(..., X | Y)`) and `datetime.UTC`, and verify with `test_py39_compat.py`. |

---

## 6. Policy, Security & Quality Constraints

- [ ] **Read-Only Static Inspection & Zero Execution**: `custom_docs_chain_exempts_roadmap` and `inspect_claude_guard` inspect target files read-only via `ast.parse` and string checks with zero imports/executions of target code and zero silent `AST-004` exception swallows.
- [ ] **Zero-Write Audit & Dry-Run Guarantee**: `bootstrap.sh --adopt --audit [--json]` and `--dry-run` perform zero writes to target files, symlinks, `.sdlc/.backup/`, `_agents/*.json`, or git config.
- [ ] **Backup-Before-Mutation & `_agents/rules/*` Isolation**: Every replaced, moved, removed, or pruned file under `.claude/` or `_agents/{skills,agents}.json` is backed up under `.sdlc/.backup/<UTC>/` before mutation; `_agents/rules/*` remains 100% untouched.
- [ ] **Schema, Adapter & Parity Invariance**: Preserve all 19 `sdlc-adopt-audit/v1` top-level keys, all 26 `auto_baseline_guard` keys, all 90 `embeds.json` counts (`38` verbatim / `14` tokenized / `38` template), synchronized Codex/Copilot `product-owner` adapters, and `adopt-sdlc/SKILL.md` `<= 600`-word / token contracts.
- [ ] **Python 3.9+ Compatibility & Zero Workstation Leaks**: All `scripts/bootstrap/engine/*.py` changes pass `test_py39_compat.py`, `ruff`, `mypy`, `make verify`, and `make eval`, with zero workstation home paths or dead `docs/` citations.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [x] PASSED by `adversarial-review` (stateless Goldfish Pass 1 #58 + Pass 2 #62; bounded 2 passes, 0 open Blocker/Important findings)
- **Sign-off**: [x] Approved by Maintainer on 2026-12-07 (mirrors front matter)
- **Ready for Stage 2b (Plan)**: `docs/plans/2026-12-07-adopt-foreign-sdlc-polish-plan.md`
