---
slug: brownfield-adopt-and-updater-safety
kind: spec
status: approved
approved_by: Maintainer
approved_on: 2026-12-07
---

# Spec: Brownfield Adopt, Updater Safety & Modular Bootstrap Engine

**Linked Intent**: [`2026-12-06-brownfield-adopt-and-updater-safety-intent.md`](../intent/2026-12-06-brownfield-adopt-and-updater-safety-intent.md)  
**Author**: Architect Agent  
**Date**: 2026-12-06  

---

## 1. Overview & Scope

- **Summary**: Refactor `bootstrap.sh` from a 20,577-line inline-Python shell monolith into a modular Python 3.9+ standard-library engine packed as a deterministic base64 zipapp behind a thin Bash shim, fix all five updater safety and gate configurability defects that break brownfield repositories on `--update`, and add first-class brownfield onboarding via `bootstrap.sh --adopt` (with `--audit --json`, polyglot detection, auto-baselined forward-only gates, non-overlapping `--components`, and the `adopt-sdlc` skill).
- **Target Users**: Maintainers onboarding existing brownfield, polyglot, or custom-SDLC repositories onto AI-Native SDLC; `project-start` maintainers evolving `bootstrap.sh`; developers running local git hooks, `make verify`, and PR CI; coding agents running `/adopt-sdlc`.
- **In Scope**:
  1. **Workstream 1 — Modular Python Engine & Zipapp Packer**:
     - Create `scripts/bootstrap/engine/` (`__init__.py`, `__main__.py`, `constants.py`, `corpus.py`, `inspect_repo.py`, `emit.py`, `manifest.py`, `update.py`, `adopt.py`, `plugins.py`, `wizard.py`, `cli.py`) in pure Python 3.9+ stdlib, covered by `ruff`, `mypy`, and fast unit tests.
     - Replace the monolith in `scripts/bootstrap/template.sh` with a thin POSIX/Bash 3.2+ shim preserving `SDLC_VERSION="1.1.0"` SSOT parity with `scripts/release.sh` and `.github/workflows/release.yml`, supporting `--help` / zero-arg usage without requiring `python3`, enforcing `python3 >= 3.9`, decoding `SDLC_PYZ_B64` via Python stdlib (zero BSD/GNU `base64` flag variance), and cleaning temporary files on `EXIT INT TERM`.
     - Update `scripts/build_bootstrap.py` (`build`, semantic `--check` comparing zipapp member names/bytes without dumping raw base64, and dual-format `refresh-corpus` harvesting both legacy heredoc commits and zipapp `SDLC_PYZ_B64` commits) and **Create** `.gitattributes` (`bootstrap.sh -diff`).
     - Update `src/ai_sdlc/tools/secret_scanner.py` (skip `SDLC_PYZ_B64` heredoc blocks in `bootstrap.sh`) and unit suites: `tests/unit/test_build_bootstrap.py`, `tests/unit/test_bootstrap_embed_parity.py`, `tests/unit/test_py39_compat.py`, `tests/unit/test_release_script.py`, `tests/unit/test_tools.py`, `tests/unit/test_workflows.py`, `tests/unit/test_multi_tool_directives.py`, and `tests/unit/test_bootstrap_cli.py`.
  2. **Workstream 2 — Updater Safety & Forward-Only Ratcheted Gates**:
     - Provenance gate in `--update` rejecting `foreign-sdlc`, `brownfield`, and `greenfield` repositories with exit `2` and `--adopt --audit` remediation (checking `foreign-sdlc` before `REVIEW.md`-only legacy fallback).
     - `.gitignore` `.agents/` protection via `ensure_agents_unignored` (matching active `.agents` ignore rules, normalizing to `.agents/*` + 3 negations, normalizing `.claude/*` trailing-slash negations `!.claude/skills`/`!.claude/agents`, and re-verifying with `git check-ignore -q` before moving tracked files).
     - `_pristine()` check before removing `MANAGED_LEGACY_AGENTS` (`.claude/agents/verifier.md`, `.gemini/agents/*.md`), preserving customized verifiers into `.agents/agents/`.
     - macOS APFS case-sensitivity & symlink protection (`_exact_regular_file` and non-symlink/case-collision write guards across Phase A, Phase B, and Phase C), `if moved_sdlc_scripts:` guard on Phase C script-path rewrites, and exact-case directive inspection in `scripts/check_agents_md.py` (`repo.iterdir()` before reading `PRIMARY_DIRECTIVES`).
     - Conditional `core.hooksPath` activation across `init`, `--update`, and `--adopt` (honoring `--activate-hooks` and `--no-hooks`, activating on `--update`/`--adopt` only when `check_docs_chain.py` passes or `--activate-hooks`/`--force` is set, and never overriding non-empty custom hook paths unless `--force`).
     - Ratcheted guard config knobs in `.sdlc/guard.json` / `sdlc-guard.json`: `allow_inherited_root_stamps`, `feature_map_rule_from`, `agents_md_word_ceiling`, and `docs_index_unspeced`, enforced in `scripts/check_docs_chain.py`, `scripts/check_agents_md.py`, and `scripts/generate_docs_index.py`.
     - PR-diff-scoped NUL-safe `docs/` home-path leak check with empty-list guard in all `scripts/bootstrap/templates/sdlc-ci.*.yml` templates.
  3. **Workstream 3 — Brownfield `--adopt`, Polyglot Scaffolds & `adopt-sdlc` Skill**:
     - `bootstrap.sh --adopt` (`--audit`, `--json` emitting `sdlc-adopt-audit/v1`, `--components=<baseline|surfaces|gates|ci|all>`, `--dry-run`, `--activate-hooks`, `--no-hooks`), persistent `"components"` tracking in `.sdlc/manifest.json`, and flag forwarding + `--help` updates in `scripts/update-sdlc.sh`.
     - Multi-stack `polyglot` detection, Python 3.9 TOML multi-line array parsing in `engine/inspect_repo.py`, `--stack=polyglot` acceptance across CLI/wizard/updater/`sdlc_doctor.py`, and scaffolds (`scripts/bootstrap/templates/Makefile.polyglot`, `scripts/bootstrap/templates/verify.polyglot.sh`, `scripts/bootstrap/templates/sdlc-ci.polyglot.yml`).
     - Auto-baselined `.sdlc/guard.json` generator (tomorrow cutoff dates, allowlisted `code_prefixes` discovery including `agents.md` when exact-case present, `legacy_max_number`, `allow_inherited_root_stamps`, headroom-padded `agents_md_word_ceiling`, and AST/`INDEX.md`-parsed `docs_index_unspeced`).
     - `.agents/skills/adopt-sdlc/SKILL.md` (`tokenized` embed in `scripts/bootstrap/embeds.json`, added to `CATALOG_SKILLS`, and wired into `6. Maintain` in `## SDLC Trigger Matrix` in `AGENTS.md` and `scripts/bootstrap/templates/AGENTS.md`).
     - Unit and E2E integration tests modeling a CodaHive-shaped polyglot, brownfield, custom-SDLC, gitignored-`.agents/`, case-insensitive repository.
- **Out of Scope**:
  - Standalone regex auto-merger reconciling arbitrary custom guards, custom CI pipelines, or forked SDLC scripts without human review.
  - Exposing `init`, `update`, or `adopt` subcommands on `src/ai_sdlc/cli.py`.
  - Replacing tracked `bootstrap.sh` on `main` with a network-fetching stub.
  - Directly modifying external repositories outside `project-start`.
  - Rewriting historical shipped plans or reports in target repositories.

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: Modular Python Engine & Deterministic Zipapp Packer

**As a** `project-start` maintainer and downstream user  
**I want to** maintain all bootstrap, update, and adopt logic as typed Python 3.9+ modules packed into a deterministic self-extracting `bootstrap.sh` shim  
**So that** changes are linted, typechecked, and unit-tested cleanly while preserving single-file distribution and `curl | bash` compatibility.

#### Scenario 1.1: Deterministic zipapp build, stdin streaming, SSOT parity, and `py39` check
```gherkin
Given clean source files under "scripts/bootstrap/engine/", "scripts/bootstrap/template.sh", "scripts/bootstrap/embeds.json", and "scripts/bootstrap/corpus.json"
When "python3 scripts/build_bootstrap.py build" runs
Then "bootstrap.sh" is generated atomically with mode 0755, passes "bash -n", and embeds a deterministic ZIP_DEFLATED archive as "SDLC_PYZ_B64"
And running "build" a second time produces zero byte changes ("already up to date")
And "scripts/bootstrap/template.sh" and "bootstrap.sh" both declare top-level SDLC_VERSION matching "pyproject.toml" and "src/ai_sdlc/__init__.py"
And streaming "cat bootstrap.sh | bash -s -- /tmp/demo --name=Demo --stack=python --yes" initializes "/tmp/demo" cleanly without consuming stdin for Python payload execution and cleans TMP_DIR on EXIT INT TERM
And all files in "scripts/bootstrap/engine/*.py" and inside the decoded zipapp pass "test_py39_compat.py" and "ruff" / "mypy" checks
```

#### Scenario 1.2: Semantic `--check` diagnostics and parity verification
```gherkin
Given an up-to-date "bootstrap.sh" built from "scripts/bootstrap/"
When one tracked embed source (e.g. "scripts/agent_guard.py") or engine module ("scripts/bootstrap/engine/cli.py") changes without rebuilding
Then "python3 scripts/build_bootstrap.py --check" exits 1 without printing raw base64 lines and reports the exact drifted embed id or engine relative path
And when the archive in "bootstrap.sh" has identical sorted member names and decoded member bytes under a different zlib compression level or ZipInfo timestamp, "--check" exits 0 and "build" keeps the file untouched
And "tests/unit/test_bootstrap_embed_parity.py" decodes "SDLC_PYZ_B64" and verifies 38 verbatim + 14 tokenized = 52 parity entries against "payload/embeds.json" and "payload/files/<id>"
```

#### Scenario 1.3: Dual-format `refresh-corpus` across heredoc and zipapp commits
```gherkin
Given a git repository whose history contains both legacy heredoc "bootstrap.sh" commits (including "README.md#append" echo lines) and newer zipapp "SDLC_PYZ_B64" commits
When "python3 scripts/build_bootstrap.py refresh-corpus" runs
Then it harvests hashes and templates deterministically from both formats into "scripts/bootstrap/corpus.json" (preserving quote/dedup rules and "TOKEN_RE.search(body)")
And running "refresh-corpus" on a shallow clone exits 2 with "refresh-corpus requires full git history (shallow clone detected)"
```

---

### Story 2: Updater Safety & Provenance Protection

**As a** maintainer running `bootstrap.sh --update` on an existing repository  
**I want to** block unmanaged repositories from `--update`, protect gitignored `.agents/`, preserve customized agents, avoid macOS case/symlink corruption, and prevent broken local git commits  
**So that** running `--update` never breaks custom tooling or traps developers.

#### Scenario 2.1: Provenance refusal on unmanaged or foreign-SDLC repositories
```gherkin
Given a target repository classified as "foreign-sdlc", "brownfield", or "greenfield" (including a repository containing an unrelated "REVIEW.md" with no "scripts/check-artifacts.sh" or "docs/templates/intent.template.md", or with foreign-sdlc markers)
When "bootstrap.sh <target> --update --yes" (or with "--force") runs
Then it exits 2 before creating ".sdlc/", writing any files, or modifying git config
And stderr identifies the detected repository classification ("foreign-sdlc", "brownfield", or "greenfield") and directs the user to run "bootstrap.sh <target> --adopt --audit"
```

#### Scenario 2.2: Gitignored `.agents/` safe rewrite and fail-safe guard
```gherkin
Given an existing repository whose ".gitignore" contains ".agents/" (or "/.agents/", ".agents/**", ".agents/*") plus trailing-slash Claude negations ("!.claude/skills/", "!.claude/agents/") and whose ".claude/skills/custom/SKILL.md" is git-tracked
When "--update" or "--adopt" prepares to install or migrate files under ".agents/"
Then ".gitignore" is backed up and rewritten so the ".agents" ignore rule becomes ".agents/*" followed by "!.agents/skills/", "!.agents/agents/", and "!.agents/hooks.json", and trailing-slash Claude negations normalize to "!.claude/skills" and "!.claude/agents"
And "git check-ignore -q .agents/skills" and "git check-ignore -q .agents/agents" are re-verified after the rewrite
And if an external ignore rule (e.g. global gitignore or ".git/info/exclude") still ignores ".agents/skills", the tool aborts moving tracked skills into ".agents/" and emits a "[MANUAL MIGRATION]" item
```

#### Scenario 2.3: Customized legacy verifier preservation
```gherkin
Given an SDLC repository with a locally customized ".claude/agents/verifier.md" that does not match any hash in "corpus.json"
When "bootstrap.sh <target> --update --yes" runs without "--force"
Then ".claude/agents/verifier.md" is backed up and moved to ".agents/agents/verifier.md" rather than deleted
And the upstream ".agents/agents/verifier.md" reference snapshot is written under ".sdlc/.backup/<UTC>/upstream/.agents/agents/verifier.md" with a merge advisory
```

#### Scenario 2.4: macOS APFS case-sensitivity, symlink protection, and scoped script rewrites
```gherkin
Given a repository on a case-insensitive filesystem where lowercase "agents.md" is tracked in git, "CLAUDE.md" and "GEMINI.md" are symlinks to "agents.md", and "scripts/" contains custom unmoved scripts ("scripts/check_docs_chain.py", "scripts/check_agents_md.py")
When Phase A, Phase B, or Phase C inspects or writes root directives or patches "docs/FEATURE-MAP.md"
Then Phase A, Phase B, and Phase C apply "_exact_regular_file" and non-symlink/case-collision write guards, never deleting or writing through symlinked "CLAUDE.md" or "GEMINI.md" and never overwriting lowercase "agents.md"
And Phase C builds "SCRIPT_LAYOUT_RULE" only when "moved_sdlc_scripts" is non-empty, skipping script-path rewrites completely when "moved_sdlc_scripts" is empty
```

#### Scenario 2.5: Conditional `core.hooksPath` activation across `init`, `--update`, and `--adopt`
```gherkin
Given a repository where "git config core.hooksPath" is unset
When "--update" or "--adopt" installs ".githooks/" without "--no-hooks" and "check_docs_chain.py" exits non-zero
Then "core.hooksPath" remains unset unless "--activate-hooks" or "--force" was passed
And an advisory prints the failing docs-chain summary and the command to activate hooks manually after resolving findings
And passing "--no-hooks" suppresses "core.hooksPath" changes across "init", "--update", and "--adopt"
And if "core.hooksPath" was already set to a custom non-empty value (e.g. ".husky"), it is preserved unless "--force" is passed
```

---

### Story 3: Forward-Only Ratcheted Validation Gates

**As a** team adopting SDLC gates on a repository with months of existing specs, plans, and docs  
**I want to** exempt pre-existing inherited commit stamps, historical pre-feature-map plans, higher baseline directive word counts, custom unspeced index entries, and pre-existing docs home-path mentions  
**So that** Day-1 commits and PR CI enforce rules on all new changes while staying green on legacy history.

#### Scenario 3.1: Root-commit inherited `shipped:` exemption (`allow_inherited_root_stamps`)
```gherkin
Given ".sdlc/guard.json" sets "allow_inherited_root_stamps": true
And a shipped plan "<docs/plans/YYYY-MM-DD-legacy-phase-1.md>" has a valid hex SHA in "shipped:", arrived in a single git root commit ("--max-parents=0"), has zero uncommitted/staged changes ("git status --porcelain -- <rel>" is empty), and carries a "shipped:" SHA from an upstream import repo
When "python3 scripts/check_docs_chain.py" runs on a full-history clone
Then it exempts that plan and exits 0 while printing the count of exempted root-import stamps
And if a subsequent commit or uncommitted edit modifies that plan without updating "shipped:" to a valid reachable commit, or if "shipped:" is not a valid hex SHA, "check_docs_chain.py" fails with exit 1
```

#### Scenario 3.2: Forward-only `feature_map_rule_from` cutoff & `spec_mermaid_since` consistency
```gherkin
Given "docs/FEATURE-MAP.md" exists and ".sdlc/guard.json" sets "feature_map_rule_from": "2026-12-07"
And "<docs/plans/YYYY-MM-DD-old-plan.md>" (dated before "2026-12-07") or an undated YAML plan is "status: shipped" without mentioning "docs/FEATURE-MAP.md"
When "python3 scripts/check_docs_chain.py" runs
Then that plan is skipped by the feature-map accounting check and exit code is 0
And any shipped plan dated "2026-12-07" or later without "docs/FEATURE-MAP.md" accounting fails with exit 1
And when "spec_mermaid_since" is non-empty, undated specs are skipped identically to "check_spec_alternatives"
And malformed non-YYYY-MM-DD values for "feature_map_rule_from", "spec_mermaid_since", or "spec_alternatives_since" fail with exit 1
```

#### Scenario 3.3: Configurable directive word ceiling (`agents_md_word_ceiling`) & APFS exact case
```gherkin
Given ".sdlc/guard.json" sets "agents_md_word_ceiling": 4500 and "AGENTS.md" contains 3800 words
When "python3 scripts/check_agents_md.py" runs without "--word-ceiling"
Then it enforces ceiling 4500 and exits 0
And passing "--word-ceiling 2500" overrides the guard config and fails exit 1
And setting "agents_md_word_ceiling" to 0, a boolean, or a non-int in "guard.json" fails exit 1 with a config validation error
And when only lowercase "agents.md" exists on APFS without exact-case "AGENTS.md", "check_agents_md.py" checks "repo.iterdir()" exact names before reading "PRIMARY_DIRECTIVES" and reports "AGENTS.md missing with exact case (found 'agents.md')" cleanly
```

#### Scenario 3.4: PR-diff-scoped `docs/` home-path leak check & `docs_index_unspeced` parity
```gherkin
Given a repository with historical workstation home-path strings in an untouched older file "<docs/plans/YYYY-MM-DD-old.md>" and optional "docs_index_unspeced" entries in ".sdlc/guard.json"
When a PR modifies only "src/app.py" and runs ".github/workflows/sdlc-ci.yml"
Then the home-path check scans all tracked files under ".claude", ".agents", ".codex", and ".github/agents", builds a NUL-safe "docs_files" array from PR/push changed files under "docs", and skips "git grep" over "docs" when "docs_files" is empty
And the PR CI job passes while a PR introducing a new "<home>/<user>" path inside "docs/specs/new-spec.md" fails exit 1
And "python3 scripts/generate_docs_index.py" appends the "## Shipped without any artifact" table when "docs_index_unspeced" is non-empty and leaves output byte-identical when empty or omitted
```

---

### Story 4: Brownfield `--adopt`, Polyglot Scaffolds & `adopt-sdlc` Skill

**As a** maintainer onboarding a brownfield or polyglot custom-SDLC repository  
**I want to** inspect conflicts read-only with `--adopt --audit`, detect all stacks cleanly, auto-baseline forward-only gates, select non-overlapping components, and follow the `adopt-sdlc` skill  
**So that** onboarding completes cleanly in one PR without duplicate toolchains or broken builds.

#### Scenario 4.1: Zero-write `--adopt --audit --json` preflight report
```gherkin
Given a brownfield or foreign-SDLC repository (clean or dirty git state)
When "bootstrap.sh <target> --adopt --audit --json" runs
Then it exits 0, writes zero files, directories, backups, or git config entries, and emits valid JSON matching schema "sdlc-adopt-audit/v1"
And the JSON includes "classification", "detected_stacks", "recommended_stack", "recommended_components", "gitignored_agents", "case_mismatches", "symlinked_directives", "custom_scripts", "custom_skills", "custom_agents", "existing_ci_workflows", "historical_stats" ("unbaselined_docs_chain_errors" and "post_baseline_docs_chain_errors"), "auto_baseline_guard", and "conflicts"
```

#### Scenario 4.2: Polyglot stack detection & existing-CI preservation
```gherkin
Given a repository containing both root "package.json" and root "pyproject.toml", plus an existing ".github/workflows/ci.yml" and no "Makefile"
When "bootstrap.sh <target> --adopt --yes" runs without "--stack" or "--with-ci"
Then "inspect_repo" detects "detected_stacks: [\"python\", \"typescript\"]" and selects stack "polyglot" (also accepted via "--stack=polyglot")
And CI generation defaults to "with_ci: false" so existing ".github/workflows/ci.yml" is untouched and no colliding ".github/workflows/sdlc-ci.yml" is emitted
And "Makefile.polyglot" is emitted to "<repo>/Makefile" (only when missing or "--force") and "verify.polyglot.sh" is emitted to ".sdlc/scripts/verify.sh"
And "python3 .sdlc/scripts/sdlc_doctor.py --json" returns "ok": true and "checks[id==\"toolchain\"].status == \"pass\"" for recognized "polyglot" stack toolchains
```

#### Scenario 4.3: Non-overlapping component adoption on a foreign-SDLC repository
```gherkin
Given a CodaHive-shaped repository with lowercase "agents.md", symlinks "CLAUDE.md -> agents.md" and "GEMINI.md -> agents.md", gitignored ".agents/" plus trailing-slash ".claude/*" negations, custom "scripts/" ("check_docs_chain.py", "check_agents_md.py", "generate_docs_index.py" with "UNSPECED"), custom ".claude/hooks/guard.py", custom ".claude/skills/", custom ".claude/agents/verifier.md", inherited root-commit shipped plans, and 4482 words in "agents.md"
When "bootstrap.sh <target> --adopt --yes" runs
Then classification is "foreign-sdlc", default components resolve to ["baseline", "surfaces"], and ".sdlc/manifest.json" records "components": ["baseline", "surfaces"]
And ".sdlc/guard.json" is generated with auto-baselined tomorrow cutoff dates, "allow_inherited_root_stamps": true, discovered allowlisted "code_prefixes" including "agents.md", "docs_index_unspeced" from "UNSPECED" / "docs/INDEX.md", and "agents_md_word_ceiling": 5000
And no duplicate ".sdlc/scripts/", "docs/INDEX.md", "Makefile", or "sdlc-ci.yml" is written (and a subsequent "--update" skips absent "gates"/"ci" components)
And ".agents/hooks.json" is written pointing to "../.claude/hooks/guard.py" with upstream ".agents/hooks.json" saved under ".sdlc/.backup/<UTC>/upstream/"
And ".gitignore" un-ignores ".agents/skills/", ".agents/agents/", and ".agents/hooks.json" and normalizes "!.claude/skills" / "!.claude/agents" cleanly
And lowercase "agents.md", symlinks "CLAUDE.md" and "GEMINI.md", and custom "scripts/*" remain intact and are recorded in "conflicts"
```

#### Scenario 4.4: `adopt-sdlc` skill validation & CLI flag error paths
```gherkin
Given ".agents/skills/adopt-sdlc/SKILL.md" is installed in "project-start", listed in "CATALOG_SKILLS", wired under "6. Maintain" in "AGENTS.md" and "scripts/bootstrap/templates/AGENTS.md", and registered as mode "tokenized" in "scripts/bootstrap/embeds.json"
When "python3 scripts/agent_surfaces.py check" and "pytest tests/unit/test_multi_tool_directives.py" run
Then "adopt-sdlc" passes all Rule 1-11 checks (<= 600 words, <= 1024-char description, "## Do NOT use when" and "## Output checklist" with "- " bullets, zero "LEGACY_TOKENS") across all 11 catalog skills
When "--adopt --dry-run" runs
Then it previews adoption actions cleanly with zero writes and exit 0
When invalid flag combinations "--adopt --update", "--audit" without "--adopt", "--audit --interactive", "--audit --force", "--json" without "--audit", "--activate-hooks --no-hooks", or "--components=unknown" are passed to "bootstrap.sh"
Then "bootstrap.sh" exits 2 before creating or mutating any target file and prints an actionable single-line error to stderr
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    subgraph Sources["Packer Sources"]
        Eng["scripts/bootstrap/engine/*.py\n(Python 3.9+ stdlib)"]
        Shim["scripts/bootstrap/template.sh\n(Thin Bash Shim)"]
        Emb["scripts/bootstrap/embeds.json\n+ Repo Files & Templates"]
        Corp["scripts/bootstrap/corpus.json"]
    end

    Packer["scripts/build_bootstrap.py\n(build | --check | refresh-corpus)"]
    Boot["bootstrap.sh\n(Shim + Base64 Zipapp SDLC_PYZ_B64)"]

    subgraph Runtime["Extracted Zipapp Runtime"]
        CLI["cli.py + wizard.py"]
        Insp["inspect_repo.py\n(Provenance, Polyglot, TOML, Gitignore, Case)"]
        Upd["update.py\n(Provenance + Component + APFS/Symlink Guards)"]
        Adp["adopt.py\n(--audit JSON + Auto-Baseline + Components)"]
        Emit["emit.py + corpus.py + manifest.py"]
    end

    Repo[("Target Repository\n.sdlc/, .agents/, docs/, hooks")]
    Skill[".agents/skills/adopt-sdlc/SKILL.md"]

    Eng & Shim & Emb & Corp --> Packer --> Boot
    Boot --> CLI --> Insp
    Insp --> Upd & Adp
    Upd & Adp --> Emit --> Repo
    Adp -. "Audit Report (sdlc-adopt-audit/v1)" .-> Skill
    Skill -. "Guided PR Convergence" .-> Repo
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor Dev as "Maintainer / Agent"
    participant Shim as "bootstrap.sh (Bash Shim)"
    participant CLI as "engine.cli & inspect_repo"
    participant Mode as "update.py / adopt.py"
    participant Repo as "Target Repo & Git"

    Dev->>Shim: Run bootstrap.sh [target] [--update | --adopt --audit]
    alt Zero args or -h / --help
        Shim-->>Dev: Print usage and exit 0 (works even without python3)
    else Execution requested
        Shim->>Shim: Verify python3 >= 3.9 before decoding payload
        Shim->>Shim: Decode SDLC_PYZ_B64 to TMP_DIR/sdlc.pyz (EXIT INT TERM traps armed)
        Shim->>CLI: Invoke python3 sdlc.pyz "$@"
        CLI->>CLI: Parse CLI flags & enforce starter-repo self-overwrite guard
        CLI->>Repo: Run inspect_repo (provenance, stacks, .gitignore, case, docs stats)
        alt --update on unmanaged repo (foreign-sdlc / brownfield / greenfield)
            CLI-->>Dev: Exit 2 with remediation "bootstrap.sh <target> --adopt --audit"
        else --adopt --audit [--json]
            Mode-->>Dev: Emit sdlc-adopt-audit/v1 JSON or text report (zero writes)
        else --adopt apply (or --dry-run)
            Mode->>Repo: ensure_agents_unignored (.gitignore + .claude/* negations + git check-ignore)
            Mode->>Repo: Write auto-baselined .sdlc/guard.json + selected components + manifest.components
            Mode->>Repo: Run check_docs_chain.py when gates active
            alt Docs-chain passes or --activate-hooks / --force (and not --no-hooks)
                Mode->>Repo: Set core.hooksPath .githooks (preserving custom paths unless --force)
            else Docs-chain fails or --no-hooks
                Mode-->>Dev: Leave core.hooksPath unchanged & print remediation advisory
            end
            Mode-->>Dev: Print summary & /adopt-sdlc guidance
        else --update on valid sdlc-tidy / sdlc-legacy repo
            Mode->>Repo: Phase A/B/C (component-filtered, APFS/symlink guards, moved_sdlc_scripts) + conditional hooks
            Mode-->>Dev: Print Update Summary & exit 0
        end
        Shim->>Shim: Trap deletes TMP_DIR
    end
```

### 3.3 Data Models & Schemas

#### 1. `sdlc-adopt-audit/v1` JSON Report (`--adopt --audit --json`)
- `target` is normalized to `str(repo.resolve())` (POSIX path).
- `historical_stats.unbaselined_docs_chain_errors` is computed read-only using the packed upstream `check_docs_chain.py` against default/unbaselined settings (without mutating the repo).
- `historical_stats.post_baseline_docs_chain_errors` is computed read-only using the packed upstream `check_docs_chain.py` with `auto_baseline_guard` applied in memory/temp config so teams see Day-1 gate parity upfront.

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "SdlcAdoptAuditReport",
  "type": "object",
  "properties": {
    "schema_version": { "type": "string", "const": "sdlc-adopt-audit/v1" },
    "target": { "type": "string" },
    "classification": {
      "type": "string",
      "enum": ["sdlc-tidy", "sdlc-legacy", "foreign-sdlc", "brownfield", "greenfield"]
    },
    "detected_stacks": {
      "type": "array",
      "items": { "type": "string", "enum": ["python", "typescript", "go", "rust"] }
    },
    "recommended_stack": {
      "type": "string",
      "enum": ["python", "typescript", "go", "rust", "polyglot", "generic"]
    },
    "recommended_components": {
      "type": "array",
      "items": { "type": "string", "enum": ["baseline", "surfaces", "gates", "ci"] }
    },
    "recommended_with_ci": { "type": "boolean" },
    "gitignored_agents": { "type": "boolean" },
    "case_mismatches": { "type": "array", "items": { "type": "string" } },
    "symlinked_directives": { "type": "object", "additionalProperties": { "type": "string" } },
    "custom_scripts": { "type": "array", "items": { "type": "string" } },
    "custom_skills": { "type": "array", "items": { "type": "string" } },
    "custom_agents": { "type": "array", "items": { "type": "string" } },
    "existing_ci_workflows": { "type": "array", "items": { "type": "string" } },
    "existing_makefile": { "type": "boolean" },
    "existing_hooks_path": { "type": "string" },
    "historical_stats": {
      "type": "object",
      "properties": {
        "legacy_max_number": { "type": "integer", "minimum": -1 },
        "inherited_root_stamps": { "type": "integer", "minimum": 0 },
        "unbaselined_docs_chain_errors": { "type": "integer", "minimum": 0 },
        "post_baseline_docs_chain_errors": { "type": "integer", "minimum": 0 },
        "agents_md_words": { "type": "integer", "minimum": 0 },
        "home_path_hits_in_docs": { "type": "integer", "minimum": 0 }
      },
      "required": [
        "legacy_max_number",
        "inherited_root_stamps",
        "unbaselined_docs_chain_errors",
        "post_baseline_docs_chain_errors",
        "agents_md_words",
        "home_path_hits_in_docs"
      ],
      "additionalProperties": false
    },
    "auto_baseline_guard": { "type": "object" },
    "conflicts": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "code": { "type": "string" },
          "severity": { "type": "string", "enum": ["blocker", "warning", "info"] },
          "path": { "type": "string" },
          "message": { "type": "string" },
          "resolution": { "type": "string" }
        },
        "required": ["code", "severity", "path", "message", "resolution"],
        "additionalProperties": false
      }
    }
  },
  "required": [
    "schema_version",
    "target",
    "classification",
    "detected_stacks",
    "recommended_stack",
    "recommended_components",
    "recommended_with_ci",
    "gitignored_agents",
    "case_mismatches",
    "symlinked_directives",
    "custom_scripts",
    "custom_skills",
    "custom_agents",
    "existing_ci_workflows",
    "existing_makefile",
    "existing_hooks_path",
    "historical_stats",
    "auto_baseline_guard",
    "conflicts"
  ],
  "additionalProperties": false
}
```

#### 2. Extended `.sdlc/guard.json` / `sdlc-guard.json` Keys & `auto_baseline_guard` Defaults
- `allow_inherited_root_stamps` (boolean, default `false`): exempts unmodified root-commit (`--max-parents=0`) shipped plans whose valid hex `shipped:` SHA is absent from local git object storage.
- `feature_map_rule_from` (string, default `""`, must be `""` or valid `YYYY-MM-DD`): shipped plans dated `< feature_map_rule_from` or undated plans are exempt from `docs/FEATURE-MAP.md` accounting when `feature_map_rule_from` is non-empty; invalid dates fail `check_docs_chain.py` with exit `1`.
- `agents_md_word_ceiling` (optional positive integer, default omitted -> `2500`): overrides default directive word ceiling in `check_agents_md.py`; CLI `--word-ceiling` still takes precedence. Booleans (`true`/`false`), strings, and integers `<= 0` fail with exit `1`.
- `docs_index_unspeced` (optional array of `{"name": string, "path": string}`, default `[]`): when non-empty, `scripts/generate_docs_index.py` appends the `## Shipped without any artifact` table mapping each initiative `name` to `` `<path>` ``; when omitted or empty, output is unchanged. Invalid non-list entries or entries missing non-empty `"name"`/`"path"` fail `generate_docs_index.py` and `sdlc_doctor.py` with exit `1`.
- **`auto_baseline_guard` canonical fields** (written in full when creating `.sdlc/guard.json` during `--adopt`, and emitted in `sdlc-adopt-audit/v1`; when `.sdlc/guard.json` already exists without `--force`, user values are preserved and missing keys trigger `[ADVISORY]`):
  - `code_prefixes`: allowlist-discovered existing paths (see §3.4.9)
  - `require_plan_before_code`: `true`
  - `require_design_confirm`: `true`
  - `block_self_promotion`: `true`
  - `require_approval_stamp`: `true`
  - `approval_stamp_since`: `tomorrow` (`(dt.date.today() + dt.timedelta(days=1)).isoformat()`)
  - `enable_stop_gate`: `true`
  - `enforce_plan_file_boundary`: `false`
  - `require_spec_mermaid`: `true`
  - `spec_mermaid_since`: `tomorrow`
  - `require_spec_alternatives`: `true`
  - `spec_alternatives_since`: `tomorrow`
  - `feature_map_rule_from`: `tomorrow`
  - `allow_inherited_root_stamps`: `true` if `inherited_root_stamps > 0` else `false`
  - `legacy_max_number`: max `NNN-*.md` number without YAML front matter under `docs/{intent,specs,plans,reviews,reports}/`, else `-1` when none exist
  - `agents_md_word_ceiling`: `max(2500, ((words + 200 + 499) // 500) * 500)` when `words > 2500` else `2500` (giving at least 200 words of headroom rounded up to the next 500-word step)
  - `docs_index_unspeced`: parsed from existing `scripts/generate_docs_index.py` `UNSPECED` (via `ast.parse`) or existing `docs/INDEX.md` `## Shipped without any artifact` rows, else `[]`
  - `protected_paths`: `[]`
  - `screenshot_dir`: `".playwright-mcp/"`
  - `forbid_em_dash`: `false`
  - `forbid_coauthored_by`: `false`
  - `enable_feature_map_gate`: `true`
  - `enable_affected_tests_gate`: `false`
  - `enable_live_receipt_gate`: `true` if `--with-live-gate` else `false`
  - `live_receipt_path`: `".playwright-mcp/live-verification-receipt.json"`
  - `live_receipt_max_age_hours`: `24`

#### 3. Deterministic `.pyz` Zipapp Archive Layout & `.sdlc/manifest.json` Extension
- Zip entries written in sorted path order using `zipfile.ZipFile(..., compression=zipfile.ZIP_DEFLATED, compresslevel=9)` with fixed `ZipInfo.date_time = (2026, 1, 1, 0, 0, 0)`, `create_system = 3`, `external_attr = 0o644 << 16`:
  - `__main__.py`
  - `engine/__init__.py`, `engine/__main__.py`, `engine/adopt.py`, `engine/cli.py`, `engine/constants.py`, `engine/corpus.py`, `engine/emit.py`, `engine/inspect_repo.py`, `engine/manifest.py`, `engine/plugins.py`, `engine/update.py`, `engine/wizard.py`
  - `payload/embeds.json` (array of `{id, mode, target, tokens}` entries from `scripts/bootstrap/embeds.json`)
  - `payload/corpus.json` (canonical corpus object from `scripts/bootstrap/corpus.json`)
  - `payload/files/<entry_id>` (pre-tokenized payload bytes matching `body_for(repo, entry)`)
- `.sdlc/manifest.json` (`schema_version: 1`) extensions:
  - Optional `"detected_stacks"`: e.g. `["python", "typescript"]` when `stack == "polyglot"` (or matching `[stack]` for single-stack backward compatibility).
  - `"components"`: ordered array of active component names from `["baseline", "surfaces", "gates", "ci"]` (e.g. `["baseline", "surfaces"]` on `foreign-sdlc`). When an older `.sdlc/manifest.json` lacks `"components"`, `update.py` defaults to `["baseline", "surfaces", "gates", "ci"]` if `with_ci` is not `false`, else `["baseline", "surfaces", "gates"]`. `update.py` skips staging/creating any file whose component is absent from `manifest["components"]`.

#### 4. Component-to-File Matrix (90 Total `embeds.json` Entries + Generated Files)

| Component | Target Repo Files & Directories | Embed IDs (`scripts/bootstrap/embeds.json`) | `--adopt` Conflict / Preservation Rule |
| :--- | :--- | :--- | :--- |
| **`baseline`** | `.sdlc/guard.json` (or `sdlc-guard.json`), `.sdlc/manifest.json`, `.gitignore`, `.editorconfig`, `README.md`, `docs/templates/{intent,spec,plan,review,incident-intent}.template.md`, `docs/{intent,specs,plans}/README.md`, `docs/plans/00-ROADMAP.md`, `docs/FEATURE-MAP.md`, `<REVIEW_REL>`, `docs/references/{lessons,operational-recipes,companion-plugins}.md`, required empty dirs (`docs/{intent,specs,plans,reviews,templates,references}`, `.sdlc`) | `intent-template`, `spec-template`, `plan-template`, `review-template`, `incident-intent-template`, `plans-readme`, `lessons`, `operational-recipes`, `companion-plugins`, `intent-readme`, `specs-readme`, `roadmap`, `feature-map`, `review-md`, `gitignore`, `editorconfig`, `readme` (17) | Existing `README.md`, `.editorconfig`, `docs/*`, `REVIEW.md`, and `.sdlc/guard.json` preserved unless `--force`; `.gitignore` applies `ensure_agents_unignored` + backup/eval ignores only; `.sdlc/guard.json` created with `auto_baseline_guard` when missing. |
| **`surfaces`** | `.agents/skills/<11 skills>/*`, `.agents/agents/<4 agents>.md`, `AGENTS.md`, `CLAUDE.md`, `DSH.md` (when `dsh` in `tools`), `.claude/settings.json`, `.agents/hooks.json`, runtime-synced `.claude/{skills,agents}` symlinks, `.codex/agents/*.toml` (when `codex`), `.github/agents/*.agent.md` (when `copilot`) | `skill-adversarial-review`, `skill-adopt-sdlc`, `skill-bug-fix`, `skill-drift-report`, `skill-intent-capture`, `skill-plan-author`, `skill-pr-review`, `skill-secure-api-design`, `skill-secure-api-design-checklist`, `skill-spec-architect`, `skill-tdd`, `skill-tdd-mocking`, `skill-tdd-tests`, `skill-verifier-loop`, `agent-architect`, `agent-engineer`, `agent-product-owner`, `agent-verifier`, `claude-settings`, `agents-hooks`, `agents-md`, `claude-md`, `dsh-md` (23) | Existing custom skills/agents/directives, lowercase `agents.md`, physical `.claude/{skills,agents}`, and symlinks `CLAUDE.md -> agents.md` / `GEMINI.md -> agents.md` preserved unless `--force` (and recorded in `conflicts`); see §3.4.4 for hook config behavior when `gates` is excluded. |
| **`gates`** | `<scripts_dir_rel>/{agent_guard.py,check_docs_chain.py,generate_docs_index.py,check_agents_md.py,agent_surfaces.py,check_feature_map.py,mypy_ratchet.py,check_affected_tests.py,check_boundaries.py,check_todos.py,sdlc_doctor.py,new-intent.sh,check-artifacts.sh,update-sdlc.sh,install-hooks.sh,check-control-bands.py,verify.sh}`, `<SURFACE_CFG_REL>`, `<BOUNDARIES_CFG_REL>`, `<BANDS_CFG_REL>`, `.githooks/{pre-commit,pre-push}`, `evals/{README.md,eval-config.json,run_evals.py}`, generated `docs/INDEX.md`, `Makefile` (if missing or `--force`), plus Tier 3 `--with-live-gate` (`verify_live_receipt.py`, `audit_live_coverage_template.py`, `docs/templates/live-suites.template.json`, `<LIVE_SUITES_CFG_REL>`) & `--with-eval-integrity` (`audit_eval_integrity.py`, `validate_eval_graders.py`, `evals/manifest.json`) | `agent-guard`, `check-docs-chain`, `generate-docs-index`, `check-agents-md`, `agent-surfaces`, `check-feature-map`, `mypy-ratchet`, `check-affected-tests`, `check-boundaries`, `check-todos`, `sdlc-doctor`, `new-intent`, `check-artifacts`, `update-sdlc`, `install-hooks`, `check-control-bands`, `surface-json`, `boundaries-json`, `bands-yaml`, `verify-python`, `verify-typescript`, `verify-go`, `verify-rust`, `verify-generic`, `verify-polyglot`, `pre-commit`, `pre-push`, `evals-readme`, `eval-config`, `run-evals`, `verify-live-receipt`, `audit-live-coverage`, `live-suites-template`, `live-suites-json`, `audit-eval-integrity`, `validate-eval-graders`, `eval-manifest`, `makefile-python`, `makefile-typescript`, `makefile-go`, `makefile-rust`, `makefile-generic`, `makefile-polyglot` (43) | Never staged/installed when `gates` is omitted (so `docs/INDEX.md` and `scripts/generate_docs_index.py` are untouched under `baseline,surfaces`). When `gates` is enabled under `--adopt`, existing `Makefile`, custom `scripts/*`, and gate configs are never overwritten unless `--force`. |
| **`ci`** | `.github/workflows/sdlc-ci.yml`, `.github/dependabot.yml` | `dependabot`, `sdlc-ci-python`, `sdlc-ci-typescript`, `sdlc-ci-go`, `sdlc-ci-rust`, `sdlc-ci-generic`, `sdlc-ci-polyglot` (7) | Never staged/installed when `ci` is omitted or `--no-ci` is active; never overwrites existing `.github/workflows/*.yml` unless `--force`. |

### 3.4 Interface & Module Contracts (Zero-Decision Rules)

1. **Thin Bash Shim (`scripts/bootstrap/template.sh`) & Packer (`scripts/build_bootstrap.py`)**:
   - Line 1 `#!/usr/bin/env bash`; line 2 inserted by `build_bootstrap.py` (`HEADER`); top-level `SDLC_VERSION="1.1.0"` preserved verbatim for `scripts/release.sh` and `.github/workflows/release.yml` regex parity.
   - Zero-argument, `-h`, and `--help` handling runs in pure Bash before checking `python3` or decoding `.pyz`, keeping exit `0` when `python3` is missing or `< 3.9` (`test_refuses_missing_python3`, `test_refuses_python_older_than_3_9`).
   - Execution checks `command -v python3` and `python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'` before creating temp dir or writing target directories.
   - Normalizes `PROG_NAME="$(basename "$0")"`; if `PROG_NAME` is `bash`, `-bash`, or `sh` (e.g. `curl | bash`), sets `PROG_NAME="bootstrap.sh"`.
   - Creates `TMP_DIR="$(mktemp -d)"` armed with `cleanup()` and `trap cleanup EXIT; trap 'exit 130' INT; trap 'exit 143' TERM` (Bash 3.2 safe), decodes `# @@SDLC_PYZ_B64@@` using `python3 -c 'import base64,pathlib,sys; pathlib.Path(sys.argv[1]).write_bytes(base64.b64decode(sys.stdin.read()))' "${TMP_DIR}/sdlc.pyz" << 'SDLC_PYZ_B64'`, and runs `SDLC_BOOTSTRAP_VERSION="$SDLC_VERSION" SDLC_BOOTSTRAP_PROG="$PROG_NAME" python3 "${TMP_DIR}/sdlc.pyz" "$@"` (without `exec`, so traps run).
   - `wizard.py` and `--interactive` never rely on `sys.stdin` (which is EOF under `curl | bash`); they read `SDLC_PROMPT_INPUT` if set, otherwise open `/dev/tty` explicitly (falling back to non-interactive defaults in wizard if `/dev/tty` is unavailable, or exiting `1` for `--interactive`).
   - **Packer Semantic `--check` & Dual-Format `refresh-corpus` (`scripts/build_bootstrap.py`)**:
     - `--check` compares outer shim text outside `# @@SDLC_PYZ_B64@@` plus **sorted zip member names and decoded member bytes** (`{info.filename: zf.read(info.filename)}`) against freshly assembled `.pyz` (ignoring zlib compression level and zip metadata). Mismatches report exact drifted `embed` IDs, `engine/*.py` relative paths, `corpus.json` drift, or wrapper drift without printing raw base64 lines. `build` preserves an existing semantically equal `SDLC_PYZ_B64` block unchanged.
     - `refresh-corpus` handles both commit formats: (a) historical commits without `SDLC_PYZ_B64` keep the existing `HEREDOC_RE` + `APPEND_RE` (`README.md#append`) parser with `TOKEN_RE.search(body)`, quote/dedup preservation, and `normalize_eval_manifest`; (b) zipapp commits with `SDLC_PYZ_B64` decode the `.pyz` archive, read `payload/embeds.json`, harvest `payload/files/<id>` via `target_key(entry["target"])` + `TOKEN_RE.search(body)` (`templates` vs `hashes` + `evals/manifest.json` normalization), and union `payload/corpus.json`'s `templates["README.md#append"]` so append bullets never regress.
   - **Create `.gitattributes`** at repo root containing `bootstrap.sh -diff`.

2. **CLI & Exit Code Contract (`engine/cli.py`)**:
   - **Exit `0`**: `--help`/`-h`/zero-args, `--adopt --audit [--json]`, `--adopt --dry-run`, `--update --dry-run`, and clean `init`/`--update`/`--adopt`.
   - **Exit `1`** (preserved for legacy CLI test compatibility): unsupported/empty/missing-value `--stack` (`--stack=ruby`, `--stack --yes`, `--stack=`), unknown `--tools` or `--install-plugins` token, `--no-ci` + `--with-ci`, `--interactive` + `--force`, `--dry-run` without (`--update` or `--adopt`), `--interactive` without `--update`, missing target directory on `--update` or `--adopt`, starter-repo self-overwrite guard (blocks `init` unless `--force`, and blocks `--update` and `--adopt` unconditionally even with `--force`), missing `python3` or `< 3.9`, and unavailable `/dev/tty` with `--interactive`.
   - **Exit `2`** (adoption & provenance validation):
     - `--adopt` + `--update` (mutually exclusive)
     - `--audit` without `--adopt`, or `--audit` combined with `--interactive` or `--force`
     - `--json` without `--audit`
     - `--components=<csv>` without `--adopt`, empty `--components=`, or unknown component outside `baseline,surfaces,gates,ci,all`
     - `--components` including `ci` combined with `--no-ci`, or explicit `--components` omitting `ci` combined with `--with-ci`
     - `--activate-hooks` + `--no-hooks` (mutually exclusive)
     - `--update` invoked on a repo classified as `foreign-sdlc`, `brownfield`, or `greenfield` (cannot be bypassed by `--force`).
   - **Flag Coverage**:
     - `--stack=<val>` and space-separated `--stack <val>` accept `python`, `typescript`, `go`, `rust`, `polyglot`, and `generic`.
     - `--activate-hooks` and `--no-hooks` are valid across `init`, `--update`, and `--adopt`.
     - `--dry-run` is valid with both `--update` and `--adopt` (zero filesystem or git config writes).
     - Target path under `--adopt` defaults to `.` when omitted and must already exist.

3. **Provenance Classification, Polyglot TOML Parser & Component Filtering (`engine/inspect_repo.py`, `engine/update.py`)**:
   - Classification priority (deterministic):
     1. **`sdlc-tidy`**: `.sdlc/manifest.json`, `.sdlc/guard.json`, or `.sdlc/scripts/agent_guard.py` exists.
     2. **`sdlc-legacy`**: `sdlc-guard.json` or `scripts/agent_guard.py` exists, OR (exact-case `REVIEW.md` exists AND (`scripts/check-artifacts.sh` or `docs/templates/intent.template.md` exists) AND zero `foreign-sdlc` markers exist).
     3. **`foreign-sdlc`**: neither `sdlc-tidy` nor `sdlc-legacy`, AND at least one of `.claude/hooks/*.py`, `.claude/skills/`, `_agents/`, `scripts/check_docs_chain.py`, `scripts/check_agents_md.py`, `scripts/generate_docs_index.py`, or exact-case `agents.md` exists.
     4. **`brownfield`**: none of the above, AND non-empty repo containing project manifests (`package.json`, `tsconfig.json`, `pyproject.toml`, `requirements.txt`, `Pipfile`, `go.mod`, `Cargo.toml`) or project directories/files (`src/`, `app/`, `backend/`, `frontend/`, `packages/`, `lib/`, `Makefile`, `.github/workflows/`).
     5. **`greenfield`**: empty or minimal non-SDLC directory.
   - `inspect_repo.py` implements a Python 3.9+ stdlib TOML subset parser (using `tomllib` when available on 3.11+ and a pure-Python fallback on 3.9–3.10) supporting `[table.path]` dotted headers and multi-line string arrays (such as `[tool.uv.workspace]\nmembers = [\n ...\n]`) while ignoring comments outside strings.
   - `update.py` reads `manifest["components"]` (defaulting when absent to `["baseline", "surfaces", "gates", "ci"]` minus `"ci"` if `with_ci` is `false`; `--with-ci` adds `"ci"`, `--no-ci` removes `"ci"`) and stages/creates only files whose component is in active `components`.

4. **`.gitignore` `.agents/` Protection, `surfaces`-Without-`gates` Hooks & Directive Preservation**:
   - `ensure_agents_unignored(repo, dry_run=...)` (called by both `update.py` and `adopt.py` whenever `surfaces` or `.agents/` operations run):
     - Matches any active `.agents` ignore rule in `.gitignore`: `^\s*/?\.agents(?:/(?:\*{1,2})?)?\s*(?:#.*)?$`.
     - If matched (or `.agents/*` lacks any of the 3 negations), backs up `.gitignore` to `.sdlc/.backup/<UTC>/.gitignore` and replaces that rule in place with `.agents/*`, `!.agents/skills/`, `!.agents/agents/`, `!.agents/hooks.json` (deduplicated).
     - Also normalizes `.claude/*` trailing-slash negations (`!.claude/skills/` -> `!.claude/skills`, `!.claude/agents/` -> `!.claude/agents`) so `.claude/{skills,agents}` symlinks remain tracked cleanly.
     - Re-runs `git check-ignore -q .agents/skills` and `git check-ignore -q .agents/agents` (on live apply when `.git` exists; `--dry-run` warns if external ignore rules still match). If either path is still ignored on live apply, aborts all moves/writes into `.agents/` and emits `[MANUAL MIGRATION]`.
   - **`surfaces` without `gates` Hook Handling** (when `gates` is excluded and no `<scripts_dir_rel>/agent_guard.py` or `scripts/agent_guard.py` exists):
     - Preserve existing `.claude/settings.json` and `.agents/hooks.json` if present (unless `--force`).
     - If `.claude/hooks/guard.py` exists and `.agents/hooks.json` is absent, write `.agents/hooks.json` pointing to `../.claude/hooks/guard.py` (Antigravity cwd-relative) and save the upstream `.agents/hooks.json` snapshot under `.sdlc/.backup/<UTC>/upstream/.agents/hooks.json`.
     - If neither `agent_guard.py` nor `.claude/hooks/guard.py` exists, defer writing missing hook configs and emit `[ADVISORY]` rather than emitting broken `agent_guard.py` commands.
   - **`foreign-sdlc` Directive & Symlink Preservation**:
     - Under `--adopt` on `foreign-sdlc` (`baseline,surfaces`), preserve lowercase `agents.md`, symlinked `CLAUDE.md -> agents.md` and `GEMINI.md -> agents.md`, custom `.claude/skills/`, and custom `.claude/agents/verifier.md` untouched (never overwrite or delete without `--force`; always `unlink()` before replacing any symlink when `--force` is passed), and record each conflict in `sdlc-adopt-audit/v1` `conflicts` + `[MANUAL MIGRATION]` guidance for `/adopt-sdlc`.
   - In `update.py` Phase A, every file in `MANAGED_LEGACY_AGENTS` is checked via `_pristine()` before removal; un-pristine `.claude/agents/verifier.md` moves to `.agents/agents/verifier.md` with upstream saved under `.sdlc/.backup/<UTC>/upstream/`.

5. **APFS Case-Sensitivity, Symlink Guard, `moved_sdlc_scripts`, & `check_agents_md.py`**:
   - `_exact_regular_file(repo, rel)`: returns `False` if any path component does not match `os.listdir(parent)` verbatim, if `(repo / rel).is_symlink()`, or if `.git` exists and a tracked case variant differs in `git ls-files`.
   - Apply `_exact_regular_file`, symlink checks, and APFS case-collision checks across **all three phases**:
     - **Phase A**: `LEGACY_RULE_FILES` removal, `DSH.md`, `LEGACY_WORKFLOWS`, `sdlc-ci.yml`, and config/script moves require `_exact_regular_file`.
     - **Phase B**: `_read_effective_bytes(rel)` and `_pristine_effective(rel)` require `_exact_regular_file`; before any `CREATE`/`UPDATE` write (`shutil.copy2` / `write_bytes` / `write_text`), abort write and record `WARN+SKIP` + `[MANUAL MIGRATION]` if `dst_path.is_symlink()` or if a different-case entry exists in `os.listdir(dst_path.parent)` without `--force` (and when `--force` replaces a symlink, `unlink()` before write).
     - **Phase C**: `_is_preserved` and `_read_preserved_text` require `_exact_regular_file`, and `_commit_phase_c` refuses symlink/case-mismatched targets.
   - `moved_sdlc_scripts`: exact `set[str]` of script basenames actually moved from `scripts/` to `.sdlc/scripts/` in Phase A, recorded under `.sdlc/scripts/` in `.sdlc/manifest.json`, or newly created in `.sdlc/scripts/` during Phase B. Guard `if moved_sdlc_scripts:` before building `SCRIPT_LAYOUT_RULE`; when empty, skip `SCRIPT_LAYOUT_RULE` and script-path rewrites completely.
   - `scripts/check_agents_md.py`:
     - Check `actual = {child.name for child in repo.iterdir()}` exact names before reading `PRIMARY_DIRECTIVES` (`AGENTS.md`, `CLAUDE.md`, `DSH.md`) on APFS. When `AGENTS.md` is missing with exact case and `"agents.md" in actual`, report `"AGENTS.md missing with exact case (found 'agents.md')"` cleanly without treating `agents.md` (or symlinked `CLAUDE.md -> agents.md`) as `AGENTS.md`.
     - Load `.sdlc/guard.json` or `sdlc-guard.json`, validate optional `agents_md_word_ceiling` (`isinstance(v, int) and not isinstance(v, bool) and v > 0`), and resolve `--word-ceiling` CLI > `guard.json` > `DEFAULT_WORD_CEILING` (`2500`).

6. **`check_docs_chain.py` & `generate_docs_index.py` Extensions**:
   - `scripts/check_docs_chain.py`:
     - Reads `allow_inherited_root_stamps` (bool), `feature_map_rule_from` (`YYYY-MM-DD` or `""`), `spec_mermaid_since`, and `spec_alternatives_since` from `_load_guard_config(repo)`; validates all three date strings identically to `approval_stamp_since` (`YYYY-MM-DD` or `""`, else exit `1`).
     - `check_shipped_commits(..., allow_inherited_root_stamps=False)`: always validates `_SHA.fullmatch(sha)` first; when a valid hex SHA is absent locally (`cat-file -e` fails) and `allow_inherited_root_stamps` is `True`, exempts the plan iff `git log --follow --format=%H -- <rel>` returns strictly `[root_sha]` where `root_sha in _root_commits(repo)` AND `git status --porcelain -- <rel>` is empty; prints exempted stamp count when `> 0`.
     - `check_spec_mermaid_diagrams(..., spec_mermaid_since=...)`: skips undated specs (`not _DATED_PREFIX.match(art.name)`) and pre-cutoff specs when `spec_mermaid_since` is non-empty, matching `check_spec_alternatives`.
     - `check_plans_account_for_feature_map(..., feature_map_rule_from="")`: skips shipped plans whose `_DATED_PREFIX` is missing (undated / legacy-numbered YAML plans) or `< feature_map_rule_from` when `feature_map_rule_from` is non-empty.
   - `scripts/generate_docs_index.py`:
     - Reads optional `docs_index_unspeced` (`[{"name": str, "path": str}]`, default `[]`) from `.sdlc/guard.json` / `sdlc-guard.json`.
     - Validates `docs_index_unspeced` (exits `1` if invalid) and appends `## Shipped without any artifact` (`| Initiative | Entry point |`) when non-empty; produces unchanged byte output when empty or omitted.
     - During `--adopt` when `gates` is excluded (`baseline,surfaces`), never overwrites `docs/INDEX.md` or `scripts/generate_docs_index.py`.

7. **PR-Scoped Home-Path Check in CI Templates**:
   - Across all 6 `sdlc-ci.{python,typescript,go,rust,generic,polyglot}.yml` templates, keep `git grep -I -lE "/(Users|home)/[A-Za-z0-9_][A-Za-z0-9._-]*" -- .claude .agents .codex .github/agents` full-tree, and scope `docs/` with NUL-safe array capture and an empty-array guard:
     - Pass `GITHUB_BASE_REF: ${{ github.base_ref }}` and `GITHUB_EVENT_BEFORE: ${{ github.event.before }}` via `env:`.
     - On `pull_request`: `mapfile -d '' docs_files < <(git diff -z --name-only --diff-filter=ACMRT "origin/${GITHUB_BASE_REF}...HEAD" -- docs)`.
     - On `push` (when `GITHUB_EVENT_BEFORE` is non-zero and `git cat-file -e "${GITHUB_EVENT_BEFORE}^{commit}"` succeeds): `mapfile -d '' docs_files < <(git diff -z --name-only --diff-filter=ACMRT "${GITHUB_EVENT_BEFORE}..${GITHUB_SHA}" -- docs)`.
     - Guard `if [ "${#docs_files[@]}" -gt 0 ]; then git grep -I -lE "/(Users|home)/[A-Za-z0-9_][A-Za-z0-9._-]*" -- "${docs_files[@]}" ...; fi`.

8. **Polyglot Stack Detection, Scaffolds & `sdlc_doctor.py`**:
   - `inspect_repo.detect_stacks(repo)` scans root manifests in fixed order (`python`, `typescript`, `go`, `rust`). Two or more -> `stack="polyglot"` with `detected_stacks=[...]`.
   - **Exact Emit Paths**:
     - `Makefile.polyglot` (`makefile-polyglot`) -> `<repo>/Makefile` (under `--adopt`, written only if `<repo>/Makefile` is missing or `--force`).
     - `verify.polyglot.sh` (`verify-polyglot`) -> `<scripts_dir_rel>/verify.sh` (when `gates` is active).
     - `sdlc-ci.polyglot.yml` (`sdlc-ci-polyglot`) -> `.github/workflows/sdlc-ci.yml` (when `ci` is active).
   - **`verify.polyglot.sh` Contract**:
     - Stage 1: identical to `verify.{python,typescript,go,rust}.sh` (`core.hooksPath`, `check-artifacts.sh`, `check_agents_md.py`, `agent_surfaces.py check`, `check_boundaries.py`, `check_feature_map.py`).
     - Stage 2: `bash -n` on `.sdlc/scripts/*.sh` and `scripts/*.sh`; Python `py_compile` + `ruff` (and `mypy` ratchet if `mypy-baseline.json` exists) when root `pyproject.toml` (or `ruff.toml`/`.ruff.toml`) exists; TypeScript `tsc --noEmit` if root `tsconfig.json` exists, and `"$PM" run lint` ONLY if root `package.json` defines `scripts.lint` (else `./node_modules/.bin/eslint .` if executable); Go `gofmt -l .` + `go vet ./...` if root `go.mod` exists; Rust `cargo fmt --check` + `cargo check --tests` if root `Cargo.toml` exists.
     - Stage 3: `MODE == "fast"` uses `check_affected_tests.py --run`; else if `SDLC_VERIFY_CMD` is non-empty, executes `bash -c "$SDLC_VERIFY_CMD"` exclusively; else TypeScript runs `test:run`, else `test:ci`, else `test` (skipping interactive `vitest`/`jest` watch mode unless `CI=true` or `--watch=false`/`--watchAll=false`/`run` is present); Python runs `pytest` ONLY if root `tests/` directory exists (`[ -d "tests" ]`, preventing monorepo `backend/` vs `e2e/` lock collisions); Go runs `go test ./...`; Rust runs `cargo test`.
     - Stage 4: `check_todos.py` (`--staged` in fast mode if staged changes exist, else full repo).
   - **`--stack=polyglot` Coverage**: accepted across `engine/cli.py`, `engine/inspect_repo.py`, `engine/emit.py`, `engine/update.py`, `engine/wizard.py` (`wiz_choice`), `scripts/update-sdlc.sh` (`--help` & forwarding), and `scripts/sdlc_doctor.py` (`SUPPORTED_STACKS`).
   - **`scripts/sdlc_doctor.py`**: add `"polyglot"` to `SUPPORTED_STACKS`, add `"allow_inherited_root_stamps"` to `KNOWN_GUARD_BOOL_FLAGS`, validate optional `docs_index_unspeced`, resolve `detected_stacks` from `manifest.json` or root manifests, validate all active stack toolchains under `polyglot`, and keep JSON output schema (`ok: bool`, `checks` with `id == "toolchain"`).

9. **Brownfield `--adopt`, `auto_baseline_guard`, `adopt-sdlc` Skill, & Test Updates**:
   - **Default Component Selection**: `foreign-sdlc` defaults `--components=baseline,surfaces`; `brownfield` and `greenfield` default `--components=baseline,surfaces,gates` (+ `ci` iff zero non-SDLC workflows exist in `.github/workflows/` and `--no-ci` is not set).
   - **Allowlisted `code_prefixes` Discovery**: checks fixed dir allowlist present as non-gitignored real dirs (`src/`, `app/`, `backend/`, `frontend/`, `admin-frontend/`, `packages/`, `lib/`, `cmd/`, `pkg/`, `services/`, `e2e/`, `deployment/`, `.sdlc/scripts/`, `scripts/`) + non-glob workspace paths from `package.json` (`workspaces` / `workspaces.packages`) and `pyproject.toml` (`[tool.uv.workspace].members` etc.) when existing non-gitignored real dirs inside repo + exact-case root files present on disk (`README.md`, `AGENTS.md`, `agents.md`), deduplicated in deterministic order (falling back to `DEFAULT_CODE_PREFIXES` on empty repos).
   - **Existing `UNSPECED` Parsing**: parses `scripts/generate_docs_index.py` `UNSPECED` tuples via `ast.parse` (fallback: `docs/INDEX.md` `## Shipped without any artifact` markdown rows) into `auto_baseline_guard.docs_index_unspeced`.
   - **`.agents/skills/adopt-sdlc/SKILL.md`**:
     - `mode: "tokenized"` in `scripts/bootstrap/embeds.json` with `"tokens": [["scripts/", "@SDLC_SCRIPTS_REL@/"], ["\`sdlc-guard.json\`", "\`@GUARD_CFG_REL@\`"]]` (both source strings must appear in `SKILL.md`).
     - Added to `CATALOG_SKILLS` in `scripts/agent_surfaces.py` and `engine/constants.py`, and to `SKILLS` (11 skills) in `tests/unit/test_multi_tool_directives.py`.
     - Wired as `` `adopt-sdlc` `` into **`6. Maintain`** in `## SDLC Trigger Matrix` in both `AGENTS.md` and `scripts/bootstrap/templates/AGENTS.md`.
     - Enforces `<= 600` words, `<= 1024`-char `description`, `## Do NOT use when` + `## Output checklist` (each with `>= 1` `- ` bullet), and zero `LEGACY_TOKENS` (`agent_surfaces.py:61-69`).
   - **`scripts/update-sdlc.sh`**: documents in `usage()` (`--help`) and forwards `--adopt`, `--audit`, `--json`, `--components=*`, `--activate-hooks`, `--no-hooks`, and `--stack=polyglot`; invokes `bootstrap.sh "$ROOT_DIR" --adopt ...` when `--adopt` is present and `--update` otherwise.
   - **Updated Unit & Integration Test Contracts**:
     - `tests/unit/test_bootstrap_embed_parity.py`: asserts `verbatim == 38` and `tokenized == 14` (52 parity entries), decodes `SDLC_PYZ_B64` zipapp from `bootstrap.sh`, and compares `payload/embeds.json` + `payload/files/<id>` against repository sources (after token substitution and reverse legacy substitution).
     - `tests/unit/test_py39_compat.py`: scans `scripts/bootstrap/engine/*.py` AND every `.py` member (`__main__.py`, `engine/*.py`) inside the decoded `SDLC_PYZ_B64` zipapp in `bootstrap.sh`.
     - `tests/unit/test_release_script.py`: verifies `SDLC_VERSION="<ver>"` in `template.sh` and `bootstrap.sh` AND decodes `SDLC_PYZ_B64` to assert `'"bootstrap_version": version'` inside packed `engine/manifest.py`.
     - `tests/unit/test_build_bootstrap.py`: updates marker tests (`# @@SDLC_PYZ_B64@@` instead of `: SDLC_EMBED`), semantic zip `--check` drift tests, pack error exit-2 tests, and dual-format `refresh-corpus` tests across legacy heredoc and `SDLC_PYZ_B64` zipapp commits.
     - `tests/unit/test_tools.py` & `src/ai_sdlc/tools/secret_scanner.py`: skips `SDLC_PYZ_B64` heredoc blocks in `bootstrap.sh` (alongside `RELEASE_CORPUS_B64`) and verifies `bootstrap.sh` scans with 0 secret findings.
     - `tests/unit/test_workflows.py`: keeps `COMPAT_COMMANDS` synchronized with `.github/workflows/ci.yml` `compat-py39` and asserts `release.yml` checks `template.sh`, `bootstrap.sh`, and `build_bootstrap.py --check`.
     - `tests/unit/test_multi_tool_directives.py`: expands `SKILLS` to 11 skills including `"adopt-sdlc"`.

---

## 4. Alternatives Considered & Trade-Offs

1. **Pure `uvx` / PyPI Package CLI (`ai-sdlc`) Plus a 20-Line Network-Only Stub**: Replace `bootstrap.sh` with a tiny script invoking `uvx ai-sdlc` or downloading a release `.pyz` at runtime.
   - *Rejected by author*: Breaks offline/air-gapped single-file `bootstrap.sh` execution, breaks `update-sdlc.sh --from=<local-path>`, forces a network dependency on `curl | bash` even when pinning a single `bootstrap.sh`, and conflicts with `pyproject.toml` `requires-python = ">=3.14"` for package builds while target repos run stock Python 3.9+.
2. **Extract Python Modules While Keeping Plain-Text 20K-Line Heredoc Packer**: Move `PY_*` blocks into files that `build_bootstrap.py` injects back as plain heredocs in `bootstrap.sh`.
   - *Rejected by author*: Leaves 1,469 lines of Bash 3.2 CLI, wizard, and plugin logic outside Python linting/typechecking/unit tests and keeps `bootstrap.sh` above 20,500 lines (850+ KB) with huge plain-text diffs on every template change.
3. **Append Raw Binary Zipapp After `exit 0` (`cat shim.sh payload.pyz > bootstrap.sh`)**: Standard self-extracting binary zipapp technique.
   - *Rejected by author*: Fails when executed via `curl -fsSL .../bootstrap.sh | bash -s --` because Bash reads commands from stdin and cannot safely seek or read trailing binary zip bytes when `$0` is `bash` rather than a file path. Base64 heredoc inside the shim streams cleanly over stdin pipes and files alike.
4. **Standalone Regex Auto-Merger for Arbitrary Foreign-SDLC Repositories**: Automatically rewrite custom `guard.py`, custom `ci.yml`, and forked Python scripts in place with heuristic regexes.
   - *Rejected by author*: Regex patching across arbitrary bespoke Python hooks and custom CI workflows is fragile and breaks custom invariants (as seen on CodaHive's `check_foundation_boundaries.py` and `check_agents_md.py`). Deterministic `--adopt` baseline/surface installation plus agent-guided convergence via `adopt-sdlc` keeps human review over semantic merges.

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| `curl \| bash` stdin streaming breaks `/dev/tty` wizard or script `$0` detection | Interactive wizard fails or `--help` prints `Usage: bash` | Keep base64 decode via explicit heredoc to temp file, open `/dev/tty` explicitly in `wizard.py` (never `sys.stdin`), normalize `bash`/`sh` `$0` to `bootstrap.sh`, and clean temp files via `EXIT INT TERM` traps. |
| BSD (`base64 -D`) vs GNU (`base64 -d`) flag incompatibility across macOS and Linux | Payload decode crashes on macOS or minimal Linux | Decode `SDLC_PYZ_B64` exclusively via `python3 -c` using stdlib `base64.b64decode` (`python3 >= 3.9` already verified upstream of decode). |
| Base64 zipapp blob makes `git diff` opaque in PR review or trips secret scanner | Reviewers cannot inspect `bootstrap.sh` diffs or `test_tools.py` flags random base64 substrings | Create `.gitattributes` (`bootstrap.sh -diff`), enforce `scripts/build_bootstrap.py --check` semantic zip diff reporting, skip `SDLC_PYZ_B64` blocks in `secret_scanner.py`, and review `scripts/bootstrap/engine/*.py` directly. |
| `refresh-corpus` breaks across legacy heredoc-to-zipapp commit boundary | Historical release hashes lost or corrupt on future corpus refreshes | Implement dual-format harvesting in `build_bootstrap.py`: inspect zipapp `payload/` + `README.md#append` on `SDLC_PYZ_B64` commits and keep existing heredoc parser for earlier commits. |
| Release SSOT parity or `test_release_script.py` breaks after removing inline `PY_MANIFEST` | `release.sh` or `.github/workflows/release.yml` rejects release tags | Keep top-level `SDLC_VERSION="<ver>"` line in `template.sh` and `bootstrap.sh`, and update `test_release_script.py` to verify `"bootstrap_version"` inside the packed `.pyz`. |
| External/global gitignore (outside repo `.gitignore`) still ignores `.agents/` | Tracked skills moved into `.agents/` still become untracked | Re-run `git check-ignore -q` after rewriting repo `.gitignore` (and normalizing `.claude/*` trailing-slash negations); if still ignored, abort skill moves into `.agents/` and report `[MANUAL MIGRATION]`. |
| Shallow git clone hides root-commit history for `allow_inherited_root_stamps` | `check_docs_chain.py` falsely flags inherited plans on `--depth=1` | `check_shipped_commits` exits early cleanly when `--is-shallow-repository` is `true`, and `sdlc-ci.*.yml` uses `fetch-depth: 0`. |
| Accidental Python 3.10+ syntax in `engine/*.py` breaks stock Python 3.9 hosts | `compat-py39` CI job fails on `bootstrap.sh` execution or TOML workspace parsing | Enforce `per-file-target-version = { "scripts/**/*.py" = "py39" }` in `pyproject.toml`, implement pure-Python 3.9 multi-line TOML array parsing in `inspect_repo.py`, extend `test_py39_compat.py` to scan `engine/*.py` and packed `.pyz`, and keep `compat-py39` CI passing. |

---

## 6. Policy, Security & Quality Constraints

- [ ] **Zero Network & Zero Workstation Path Leaks**: No network calls inside `bootstrap.sh` or `engine/`; zero workstation home-directory paths in tracked templates, docs, or skills; CI home-path gate remains enforced on PR/push diffs under `docs/` (NUL-safe with empty-list guard) and full tree under agent directories.
- [ ] **Read-Only Audit & Dry-Run Guarantee**: `--adopt --audit` and `--adopt`/`--update --dry-run` perform zero writes to target files, backups, or git config.
- [ ] **Backup-Before-Mutation & Syntax Guardrails**: Every overwritten, rewritten, or deleted file is backed up under `.sdlc/.backup/<UTC>/` before write; patched `.sh`/`.py`/`.json` files remain syntax-validated (`bash -n`, `ast.parse`, `json.loads`).
- [ ] **Input & Path Traversal Validation**: `build_bootstrap.py` and `emit.py` reject `..` or absolute target paths; `check_docs_chain.py`, `generate_docs_index.py`, and `check_agents_md.py` reject malformed dates, invalid `docs_index_unspeced`, and non-positive integers with exit `1`.
- [ ] **Python 3.9+ Compatibility & Zero Baseline Regressions**: `engine/*.py` and packed zipapp pass `test_py39_compat.py`, `ruff`, `mypy`, `compat-py39`, and `make verify` with zero weakened assertions.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [x] PASSED by `adversarial-review` (stateless Goldfish Pass 1 #4/#5 + Pass 2 #9; bounded 2 passes, 0 open findings)
- **Sign-off**: [x] Approved by Maintainer on 2026-12-07 (mirrors front matter)
- **Ready for Stage 2b (Plan)**: `docs/plans/2026-12-07-brownfield-adopt-and-updater-safety-plan.md`
