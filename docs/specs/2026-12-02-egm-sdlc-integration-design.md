---
slug: egm-sdlc-integration
kind: spec
status: approved
---

# Spec: Elephant-Goldfish Model (EGM) 3-Layer Hybrid SDLC Integration

**Linked Intent**: [`2026-12-02-egm-sdlc-integration-intent.md`](../intent/2026-12-02-egm-sdlc-integration-intent.md)  
**Author**: Architect Agent  
**Date**: 2026-12-02  
**Status**: Approved  

---

## 1. Overview & Scope

- **Summary**: Integrate the upstream ideation, stateless Goldfish comprehension and readiness verification, rejected-alternatives accountability, 4-way finding resolution, semantic drift auditing, and strict plan write-boundary enforcement of the Elephant-Goldfish Model (EGM `v0.1.1`) into `project-start` via a 3-layer hybrid architecture:
  - **Layer 1 (Optional Companion Plugin Composition)**: Document clean workflow composition for teams running the external EGM plugin alongside `project-start` without vendoring plugin source code.
  - **Layer 2 (Native Lightweight Primitives)**: Embed EGM's highest-leverage spec, plan, review, resolution, and drift disciplines directly into `project-start` templates, skills, commands, agent prompts, and AI regression evals.
  - **Layer 3 (Deterministic Mechanical Gates & Bootstrap Parity)**: Implement opt-in plan file-boundary enforcement (`enforce_plan_file_boundary`) in `scripts/agent_guard.py` and bounded `Alternatives Considered` verification (`require_spec_alternatives`, `spec_alternatives_since`) in `scripts/check_docs_chain.py`, synchronized into byte-identical `bootstrap.sh` / `scripts/bootstrap.sh`.
- **Target Users**: Human reviewers approving Stage 2 designs and Stage 3 plans at Hard Confirm gates, plus AI coding agents across Antigravity, Claude Code, DeepSeek Harness (DSH), Codex, and Cursor.
- **In Scope**:
  - **Wave A (Layers 1 + 2: Companion Recipe, Templates, Native Skills/Prompts, Evals, Repo Enablement)**:
    1. `docs/references/operational-recipes.md` (add Recipe 4 mapping EGM plugin commands onto Stages 1-6 plus hands-on verification walkthrough for `project-start`)
    2. `docs/templates/spec.template.md` (add `Alternatives Considered` and `Risks, Failure Modes & Mitigations`)
    3. `docs/templates/plan.template.md` (add `Target Scope & File Boundary` `Create`/`Modify`/`Delete` discipline and Zero-Decision Rule)
    4. `.gemini/skills/adversarial-review/SKILL.md` (mirrored via `.agents/skills` symlink: stateless Goldfish isolation, Paraphrase-First check, Zero-Decision & Non-Existent Reference audit, `not run` accounting, 4-way finding resolution)
    5. `.gemini/skills/spec-architect/SKILL.md` & `.claude/commands/spec-architect.md` (Intent Reconciliation, Author Decides Architecture up to 3 options, `Alternatives Considered` & failure modes)
    6. `.gemini/skills/drift-report/SKILL.md` (New, mirrored via `.agents/skills`) & `.claude/commands/drift-report.md` (New: semantic spec-to-code drift audit)
    7. `.gemini/agents/auditor.md` & `.claude/agents/verifier.md` (`not run` vs verified pass accounting, Zero-Decision / Non-Existent Reference checks)
    8. `README.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md` (surface `/drift-report` / `drift-report` cleanly under word ceiling AND enable active EGM companion workflow commands `/egm:egm-brainstorm`, `/egm:egm-review`, `/egm:egm-resolve`, `/egm:egm-drift-report` for `project-start` test-driving)
    9. `docs/specs/README.md`, `docs/plans/README.md` & `docs/references/companion-plugins.md` (document Alternatives Rule, File Change Map boundary hygiene, and mark EGM active for `project-start`)
    10. `evals/eval-config.json` & `evals/manifest.json` (lock new spec/plan template checks with SHA-256 refresh)
  - **Wave B (Layer 3: Deterministic Gates, Bootstrap Sync & Tests)**:
    11. `sdlc-guard.json` (`enforce_plan_file_boundary`, `require_spec_alternatives`, `spec_alternatives_since`)
    12. `scripts/agent_guard.py` (parse active plan `## 2. File Change Map` paths/globs and gate `code_prefixes` writes when `enforce_plan_file_boundary: true`)
    13. `scripts/check_docs_chain.py` (implement `check_spec_alternatives` with `spec_alternatives_since` cutoff)
    14. `bootstrap.sh` & `scripts/bootstrap.sh` (byte-identical sync of Layer 1-3 assets with `spec_alternatives_since: ""`)
    15. `docs/FEATURE-MAP.md` & `tests/unit/{test_agent_guard,test_check_docs_chain,test_multi_tool_directives}.py` + `tests/integration/test_bootstrap_e2e.py`
- **Out of Scope**:
  - Vendoring EGM's 7 skills, 10 agents, or 5 standard files into `bootstrap.sh`.
  - Replacing `docs/{intent,specs,plans}/` with single-file `docs/designs/FEATURE.md`.
  - Retrofitting pre-`2026-12-03` specs in `docs/specs/`.
  - Modifying files under `~/.gemini/config/plugins/egm`.

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: Layer 1 Plugin Composition & Layer 2 Template/Skill Graduation
**As a** tech lead or autonomous coding agent  
**I want** structured Alternatives/Risks sections in templates, Paraphrase-First & Zero-Decision review disciplines natively in `project-start`, and an optional EGM plugin composition guide  
**So that** design specs and implementation plans expose trade-offs, comprehension gaps, and code drift even without external plugins.

#### Scenario 1.1: Layer 1 EGM companion plugin recipe documented without vendoring
```gherkin
Given an engineer installs the external EGM companion plugin alongside "project-start"
When reading "docs/references/operational-recipes.md"
Then Recipe 4 maps "/egm:egm-brainstorm" to "docs/intent/", "/egm:egm-review" presets ("Feature spec only" and "Implementation plan only") plus "/egm:egm-resolve" to "docs/specs/" and "docs/plans/", and "/egm:egm-drift-report" to Stage 6 hygiene
And zero upstream EGM plugin binaries or 10-agent hierarchies are vendored into "bootstrap.sh"
```

#### Scenario 1.2: Spec and plan templates encode Alternatives Rule and Zero-Decision File Boundary
```gherkin
Given a developer or agent reads "docs/templates/spec.template.md" and "docs/templates/plan.template.md"
When inspecting the spec template
Then "Alternatives Considered" and "Risks, Failure Modes & Mitigations" sections exist alongside Sections 1-3 and preserve all pre-existing eval headings
When inspecting the plan template
Then "File Change Map" explicitly specifies "Create | Modify | Delete" target scope and Zero-Decision readiness rules
And "make eval" passes with refreshed SHA-256 lock in "evals/manifest.json"
```

#### Scenario 1.3: Native skills, commands, and agents enforce Goldfish review, resolution, and drift detection
```gherkin
Given an agent runs "adversarial-review", "spec-architect", "drift-report", "auditor", or "verifier"
When reviewing a spec or plan
Then "adversarial-review" requires isolated read-only subagents, Paraphrase-First verification on specs, Zero-Decision and Non-Existent Reference verification on plans, "not run" reporting for failed reviewers, and 4-way finding resolution ("PROPOSE FIX", "CONTEST", "ESCALATE", "DECLINE")
And "spec-architect" requires Intent Reconciliation and up to 3 balanced architectural options without hiding trade-offs
And "drift-report" audits checked-in "docs/specs/*.md" against "src/" for Missing Features, Incomplete Models, Logic Shortcuts, and Architectural Divergence
```

#### Scenario 1.3b: EGM companion workflow actively enabled in `project-start` for hands-on SDLC testing
```gherkin
Given a developer works inside the "project-start" repository with the EGM plugin installed locally
When reading "README.md", "CLAUDE.md", "GEMINI.md", or "docs/references/operational-recipes.md"
Then active EGM invocation guidance documents how to run "/egm:egm-brainstorm", "/egm:egm-review", "/egm:egm-resolve", and "/egm:egm-drift-report" on this repository's SDLC stages
And a hands-on verification walkthrough enables immediate testing on "project-start" while remaining non-blocking and optional for downstream repos without EGM installed
```

### Story 2: Layer 3 Deterministic Mechanical Gates & Bootstrap Parity
**As a** repository maintainer  
**I want** opt-in plan file-boundary write protection in `scripts/agent_guard.py` and bounded `Alternatives Considered` verification in `scripts/check_docs_chain.py`  
**So that** honor-system discipline from EGM becomes mechanically enforceable across both `project-start` and freshly bootstrapped repositories.

#### Scenario 1.4: Opt-in plan file-boundary allowlist in `agent_guard.py` prevents Weeds Syndrome
```gherkin
Given "sdlc-guard.json" sets "enforce_plan_file_boundary": true and an active plan in "docs/plans/" lists `src/billing/invoice.py` and `tests/unit/` in "## 2. File Change Map"
When an agent attempts to write or redirect shell output into `src/billing/invoice.py`
Then "scripts/agent_guard.py" allows the write
When an agent attempts to write or redirect shell output into an unlisted `code_prefixes` path such as `src/auth/tokens.py`
Then "scripts/agent_guard.py" returns exit code 2 ("deny") citing the active plan's File Change Map boundary
When "sdlc-guard.json" leaves "enforce_plan_file_boundary": false (default)
Then existing active-plan write behavior remains unchanged for all "code_prefixes" paths
```

#### Scenario 1.5: Bounded `Alternatives Considered` validation in `scripts/check_docs_chain.py`
```gherkin
Given "sdlc-guard.json" sets "require_spec_alternatives": true and "spec_alternatives_since": "2026-12-03" (or "" in bootstrapped repos)
When running "python3 scripts/check_docs_chain.py" on an active spec dated on or after "spec_alternatives_since"
Then validation fails with exit code 1 if the spec lacks an "Alternatives Considered" heading or leaves only empty placeholder text
And pre-cutoff specs, "superseded" specs, and repos with "require_spec_alternatives": false pass cleanly
```

#### Scenario 1.6: Byte-identical bootstrapper installs Layer 1-3 assets cleanly
```gherkin
Given "bootstrap.sh" and "scripts/bootstrap.sh" are synchronized after Layers 1-3 implementation
When scaffolding a fresh repository with "bootstrap.sh"
Then both scripts are byte-identical ("cmp -s") and valid bash ("bash -n")
And the scaffolded repo includes updated templates, recipes, "drift-report" skill/command, updated "agent_guard.py" and "check_docs_chain.py", and "sdlc-guard.json" with "require_spec_alternatives": true and "spec_alternatives_since": ""
And "make verify" and "make eval" pass in the scaffolded repo
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    subgraph Optional["Layer 1: Optional EGM Plugin (~/.gemini/config/plugins/egm)"]
        EgmBrainstorm["egm-brainstorm / egm-review / egm-drift-report"]
    end

    EgmBrainstorm -.->|"Preset Mapping (Recipe 4)"| Intent["docs/intent/*.md"]

    subgraph Native["Layer 2: Native Templates, Skills & Evals"]
        SpecTpl["spec.template.md<br/>(Mermaid + Alternatives + Risks)"]
        PlanTpl["plan.template.md<br/>(File Boundary + Zero-Decision)"]
        Skills["spec-architect + adversarial-review + drift-report"]
        Evals["evals/eval-config.json + manifest.json"]
    end

    Intent --> Skills --> SpecTpl --> Evals

    subgraph Gates["Layer 3: Deterministic Guards & Bootstrap"]
        ChainGate["scripts/check_docs_chain.py<br/>(Mermaid + Alternatives Gate)"]
        Guard["scripts/agent_guard.py<br/>(Opt-In File Change Map Allowlist)"]
        Boot["bootstrap.sh & scripts/bootstrap.sh"]
    end

    SpecTpl --> ChainGate
    PlanTpl --> Guard
    Native --> Boot
    Gates --> Boot
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor Human as "Human Reviewer"
    participant Agent as "Spec / Architect Agent"
    participant Reviewer as "Isolated Reviewer / Goldfish"
    participant Guard as "agent_guard.py"
    participant Chain as "check_docs_chain.py"

    Agent->>Agent: Reconcile docs/intent/ & draft spec (Mermaid + Alternatives + Risks)
    Agent->>Reviewer: Run stateless audit (Paraphrase-First + Critic)
    alt Reviewer times out or errors
        Reviewer-->>Agent: Record status: not run (never treat as 0 findings)
    else Findings reported
        Reviewer-->>Agent: Return severity-ranked findings
        Agent-->>Human: Classify PROPOSE FIX / CONTEST / ESCALATE / DECLINE
        Human-->>Agent: Approve fixes & confirm design (status: approved)
    end

    Agent->>Chain: Run check_docs_chain.py
    Chain-->>Agent: Validate YAML, Mermaid, Alternatives, citations
    Agent->>Agent: Create plan with explicit File Change Map & promote to in-progress
    Agent->>Guard: Write/Edit target code path

    alt enforce_plan_file_boundary=true AND path not in File Change Map
        Guard-->>Agent: Deny (exit 2) - outside approved plan scope
    else enforce_plan_file_boundary=false OR path in File Change Map
        Guard-->>Agent: Allow write
    end
```

### 3.3 Data Models & Guard Configuration Contracts

#### 1. `sdlc-guard.json` Schema Additions
```json
{
  "enforce_plan_file_boundary": false,
  "require_spec_alternatives": true,
  "spec_alternatives_since": "2026-12-03"
}
```
- **In `project-start`**: `spec_alternatives_since` is `"2026-12-03"` so `2026-12-02-spec-template-mermaid-diagrams-design.md` (already merged prior to this feature) stays valid while all new specs from `2026-12-03` onward require `Alternatives Considered` (`2026-12-02-egm-sdlc-integration-design.md` already satisfies it proactively).
- **In `bootstrap.sh` / `scripts/bootstrap.sh`**: `spec_alternatives_since` is `""` (day-1 enforcement on all YAML specs) and `enforce_plan_file_boundary` defaults to `false` (confirmed default opt-in toggle per decision A5).

#### 2. `## 2. File Change Map` Boundary Contract (`scripts/agent_guard.py`)
When `cfg.get("enforce_plan_file_boundary")` is `True` and a write/shell-redirect targets a `code_prefixes` path:
1. Extract the `## 2. File Change Map` (or `## File Change Map`) Markdown section across all active plans (`status in ("approved", "in-progress")`).
2. Parse table rows (`| <Col 1> | ... |`) skipping header/separator rows, extracting backticked or plain repo-relative path tokens from column 1 (normalized via POSIX `/`, stripped of leading `./`).
3. If active plan(s) declare at least one File Change Map entry, compute the union of allowed patterns across active plans and deny writes to any `code_prefixes` path not matching via exact equality, directory prefix (`entry.endswith("/")`), or `fnmatch` glob (`*`, `?`, `[`).
4. If no active plan declares any path in `## 2. File Change Map`, deny with explicit remediation instructions to declare target paths in `## 2. File Change Map`.
5. Exempt non-code SDLC governance files already exempt before `_code_edit_block_reason` (`docs/`, `.claude/`, `.gemini/`, `.agents/`), while keeping `scripts/`, `README.md`, `AGENTS.md`, `src/`, etc. subject to `code_prefixes` + `File Change Map` matching when listed in `code_prefixes`.

#### 3. `check_spec_alternatives` Contract (`scripts/check_docs_chain.py`)
When `require_spec_alternatives` is `True`:
1. Inspect active specs (`kind == "spec"`, `status not in (None, "superseded")`) whose `YYYY-MM-DD-` filename prefix satisfies `date >= spec_alternatives_since` (or all active specs when `spec_alternatives_since == ""`).
2. Match heading `^#{2,4}\s+[^\n]*alternatives\s+considered[^\n]*$` (`re.IGNORECASE | re.MULTILINE`) and capture section body up to the next heading or EOF.
3. Strip Markdown comments, horizontal rules, and pure bracket template placeholders; fail with exit `1` if the heading is missing or body has zero substantive lines.

### 3.4 File Synchronization Contract

- **Repo & Bootstrap Parity**: Every template (`spec.template.md`, `plan.template.md`), doc rule (`docs/specs/README.md`, `docs/plans/README.md`), hardening recipe (`docs/references/operational-recipes.md`), native skill/command/agent (`adversarial-review`, `spec-architect`, `drift-report`, `auditor.md`, `verifier.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`), `evals/eval-config.json`, `sdlc-guard.json`, `scripts/agent_guard.py`, and `scripts/check_docs_chain.py` updated in Stage 3 is synchronized into `bootstrap.sh` and `scripts/bootstrap.sh` (`cmp -s` clean).
- **Eval Manifest Lock**: Refresh `evals/manifest.json` via `python3 scripts/audit_eval_integrity.py --update-manifest` after modifying `evals/eval-config.json`.
- **Feature Surface Documentation**: Update `docs/FEATURE-MAP.md` for all new surface gates and skills.

---

## 4. Alternatives Considered & Trade-Offs

1. **Vendor Full EGM Plugin (`7` Skills + `10` Agents + `5` Standards) Directly into `bootstrap.sh`**:
   - *Rejected by author*: More than doubles `bootstrap.sh` size, creates continuous synchronization drift against upstream `google/elephant-goldfish-model` (Apache 2.0), and duplicates capabilities better installed via Antigravity/Claude/Codex plugin managers.
2. **Replace `docs/{intent,specs,plans}/` with EGM's Single-File `docs/designs/FEATURE.md` Split (`FeatureRange`/`DetailedRange`)**:
   - *Rejected by author*: Breaks `project-start`'s explicit Hard Confirm for Design (`docs/specs/` `draft -> approved`) vs. Hard Confirm for Plan (`docs/plans/` `draft -> in-progress -> shipped`) gates, `shipped: <sha>` verification, and `scripts/check_docs_chain.py` state-machine checks.
3. **Enable `enforce_plan_file_boundary: true` Unconditionally by Default**:
   - *Rejected by author*: Existing repositories or broad refactoring plans would hit unexpected write blocks before teams maintain exact `File Change Map` tables; making it an opt-in `sdlc-guard.json` toggle (`false` default) avoids breaking existing workflows while allowing strict enforcement per repository.

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| Retroactive failure on `2026-12-02-spec-template-mermaid-diagrams-design.md` under Alternatives check | Blocks `make verify` / CI on existing `main` history | Set `spec_alternatives_since: "2026-12-03"` in repo `sdlc-guard.json` and `""` in `bootstrap.sh` |
| `File Change Map` Markdown formatting variance (extra backticks, relative `./`, globs) causes false denials | Blocks valid implementation edits when opt-in boundary enabled | Normalize `./` prefixes, strip backticks, support dir prefixes & `fnmatch` globs, and test edge cases in `tests/unit/test_agent_guard.py` |
| Updating `evals/eval-config.json` invalidates SHA-256 dataset lock | Causes `make eval` exit 1 | Run `python3 scripts/audit_eval_integrity.py --update-manifest` and verify `make eval` |
| Adding `/drift-report` breaks multi-tool directive consistency tests or exceeds word ceiling | Fails `test_multi_tool_directives.py` or `check_agents_md.py` | Keep directive additions concise (well below `2500` words) and update `test_multi_tool_directives.py` + `CLAUDE.md` / `GEMINI.md` / `DSH.md` together |

---

## 6. Policy, Security & Quality Constraints

- [x] **Zero Em-Dash Compatibility**: New template sections contain zero `U+2014` characters so `forbid_em_dash: true` repos pass cleanly.
- [x] **Zero Raw Workstation Paths or Secrets**: All examples and tests use repo-relative paths and synthetic test fixtures.
- [x] **Deterministic Fail-Closed Gates Without Silent Swallows**: New Python helpers in `agent_guard.py` and `check_docs_chain.py` follow clean exception handling with zero `AST-004` findings.
- [x] **Backward Compatibility**: All existing 130 unit/integration tests and 5 AI regression evals stay green.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [x] Approved by User at Hard Confirm gate
- **Sign-off**: [x] Approved by User (`status: draft` -> `status: approved`) on 2026-12-03
- **Ready for Stage 3 (Build)**: [`docs/plans/2026-12-03-egm-sdlc-integration-plan.md`](../plans/2026-12-03-egm-sdlc-integration-plan.md)
