---
slug: streamlined-chat-approval
kind: spec
status: approved
approved_by: Maintainer
approved_on: 2026-12-09
---

# Spec: Streamlined Chat-Based Approval Without Mandatory Stamp Wording

**Linked Intent**: [`2026-12-09-streamlined-chat-approval-intent.md`](../intent/2026-12-09-streamlined-chat-approval-intent.md)  
**Author**: Architect Agent  
**Date**: 2026-12-09  

---

## 1. Overview & Scope

- **Summary**: Relax Stage 1, Stage 2a, and Stage 2b approval rules so any clear affirmative chat reply (`"yes"`, `"y"`, `"ok"`, `"looks good"`, `"lgtm"`, `"go ahead"`, `"proceed"`, `"sure"`, `"approve"`, and equivalent affirmations) approves intents, specs, and plans; remove mandatory `approved_by`/`approved_on` front-matter and spec §7 approval-wording requirements by default; and default `block_self_promotion: false` and `require_approval_stamp: false` across this repository and `bootstrap.sh` (`init`, `--adopt`, `--update` `CREATE`). On approval, the agent flips only YAML `status` (`proposed` -> `accepted` for intents; `draft` -> `approved` for specs and plans) so deterministic `PreToolUse` hooks, `.githooks/pre-commit`, and CI draft-blocking remain intact. Supersedes the default values and Rule 2 wording from `docs/specs/2026-12-04-skills-agents-and-taxonomy-v2-design.md` §3.3.J while preserving all opt-in strict enforcement code.
- **Target Users**: Maintainers and developers reviewing intents, specs, and plans across Antigravity/Jetski, Claude Code, Codex, Cursor, GitHub Copilot, and DSH; teams initializing new repositories or adopting brownfield repositories via `bootstrap.sh`.
- **In Scope**:
  - `AGENTS.md` and `scripts/bootstrap/templates/AGENTS.md` Rule 2 and `## SDLC Trigger Matrix`.
  - Default guard settings in `sdlc-guard.json`, `scripts/bootstrap/engine/emit.py`, `scripts/bootstrap/engine/adopt.py`, and `scripts/bootstrap/engine/update.py`.
  - Canonical subagents (`.agents/agents/product-owner.md`, `.agents/agents/architect.md`), synced adapters (`.codex/agents/*.toml`, `.github/agents/*.agent.md`), and skills (`.agents/skills/{intent-capture,spec-architect,plan-author}/SKILL.md`).
  - Templates and docs (`docs/templates/{intent,spec,plan}.template.md`, `docs/specs/README.md`, `docs/plans/README.md`, `scripts/bootstrap/templates/{specs,plans}-README.md`, `docs/FEATURE-MAP.md`).
  - Rebuilt `bootstrap.sh` and updated unit/integration tests.
- **Out of Scope**:
  - Leaving files permanently at `status: draft` on approval (which would disable deterministic draft-blocking across hooks, pre-commit, and CI because those gates cannot read chat transcripts).
  - Removing `block_self_promotion` or `require_approval_stamp` enforcement logic from `scripts/agent_guard.py` or `scripts/check_docs_chain.py`.
  - Flipping `DEFAULT_CONFIG["block_self_promotion"]` to `False` in `scripts/agent_guard.py` when guard config is missing or unreadable.
  - Stripping existing `approved_by` / `approved_on` stamps from historical artifacts in `docs/`.

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: Affirmative chat approval with status-only edit
**As a** maintainer  
**I want** replies such as `"yes"`, `"ok"`, `"looks good"`, or `"go ahead"` to approve intents, specs, and plans without writing `approved_by` / `approved_on` wording  
**So that** approvals take one short reply and touch only the machine-readable YAML `status` field

#### Scenario 1.1: Clear affirmative reply triggers status-only promotion
```gherkin
Given a proposed intent, a draft spec, or a draft plan under docs/
When the human replies with a clear affirmative message ("yes", "y", "ok", "looks good", "lgtm", "go ahead", "proceed", "sure", "approve", or equivalent affirmation)
Then the agent promotes only the YAML status field ("proposed" to "accepted" for intents; "draft" to "approved" for specs and plans)
And the agent does not add approved_by, approved_on, or spec Section 7 approval wording when require_approval_stamp is false
```

#### Scenario 1.2: Non-affirmative replies and silence do not promote
```gherkin
Given a proposed intent, a draft spec, or a draft plan under docs/
When the human sends a clarifying question, requests changes, or leaves the thread unanswered
Then the agent leaves the artifact at status "proposed" or "draft"
And code edits under code_prefixes remain blocked
```

### Story 2: Default guard configuration across this repository and bootstrap.sh
**As a** maintainer  
**I want** this repository and `bootstrap.sh` defaults to allow agent status-only promotion without stamps while keeping draft-blocking active  
**So that** neither local sessions nor newly initialized/adopted repos force manual file edits or stamp wording

#### Scenario 2.1: Repository guard allows unstamped promotion
```gherkin
Given sdlc-guard.json sets "block_self_promotion": false and "require_approval_stamp": false
When an agent edits a draft spec or draft plan to "status: approved" without approved_by or approved_on
Then scripts/agent_guard.py returns allow
And scripts/check_docs_chain.py exits 0
```

#### Scenario 2.2: Fresh bootstrap init defaults
```gherkin
Given a freshly bootstrapped project via bootstrap.sh
When .sdlc/guard.json is inspected
Then "block_self_promotion" is false
And "require_approval_stamp" is false
And "approval_stamp_since" is ""
And "enable_stop_gate" is true
```

#### Scenario 2.3: Brownfield adopt defaults
```gherkin
Given a repository inspected or adopted via bootstrap.sh --adopt
When auto_baseline_guard is emitted
Then "block_self_promotion" is false
And "require_approval_stamp" is false
And "approval_stamp_since" is tomorrow's YYYY-MM-DD date
```

#### Scenario 2.4: Deterministic draft-blocking stays active
```gherkin
Given "require_design_confirm": true and "require_plan_before_code": true
When a spec or plan sits at "status: draft" and an agent attempts to edit a path under code_prefixes
Then scripts/agent_guard.py denies the edit
And scripts/check_docs_chain.py --require-plan-for-code exits 1
```

### Story 3: Opt-in strict modes, fail-strict fallback, and updater safety
**As a** team with stricter compliance needs  
**I want** explicit `block_self_promotion: true`, explicit `require_approval_stamp: true`, fail-strict missing-config fallback, and safe `--update` behavior preserved  
**So that** relaxing the default introduces zero regressions or security gaps

#### Scenario 3.1: Explicit block_self_promotion: true still denies agent promotion
```gherkin
Given a guard config setting "block_self_promotion": true
When an agent attempts to promote a draft spec or draft plan via write, edit, or shell tools
Then scripts/agent_guard.py denies the tool call
```

#### Scenario 3.2: Missing or corrupt guard config stays fail-strict
```gherkin
Given a repository whose sdlc-guard.json / .sdlc/guard.json is absent or malformed JSON
When scripts/agent_guard.py loads configuration
Then DEFAULT_CONFIG["block_self_promotion"] is True
And DEFAULT_CONFIG["require_approval_stamp"] is False
```

#### Scenario 3.3: Opt-in require_approval_stamp: true and optional R2 validation
```gherkin
Given a guard config setting "require_approval_stamp": true
When an agent promotes a draft spec or plan without valid approved_by and approved_on
Then scripts/agent_guard.py denies the edit and scripts/check_docs_chain.py exits 1
When "require_approval_stamp" is false and an artifact carries historical or explicit approved_by / approved_on fields
Then scripts/check_docs_chain.py still validates any stamp fields that are present (R2) and exits 0 on valid stamps
```

#### Scenario 3.4: Bootstrap --update preserves user guard configs and cutoffs on CREATE
```gherkin
Given an existing bootstrapped project with a customized user-owned guard config
When bootstrap.sh --update runs
Then the existing guard config is preserved untouched
Given an existing bootstrapped project whose guard config was deleted before --update
When bootstrap.sh --update recreates the guard config
Then "block_self_promotion" is false and "require_approval_stamp" is false
And "approval_stamp_since" is set to tomorrow's YYYY-MM-DD date so future opt-in never fails existing artifacts
```

### Story 4: Directives, skills, agents, templates, READMEs, and packed bootstrap parity
**As a** coding agent across supported harnesses  
**I want** directives, skills, subagents, adapters, templates, and `bootstrap.sh` to share one consistent rule  
**So that** no prompt or gate contradicts the streamlined chat-approval workflow

#### Scenario 4.1: Multi-tool surfaces and packed bootstrap stay synchronized
```gherkin
Given updated AGENTS.md, skills, subagents, templates, READMEs, and bootstrap engine
When agent_surfaces.py sync, build_bootstrap.py build, check_agents_md.py, agent_surfaces.py check, and build_bootstrap.py --check run
Then all commands exit 0 with zero drift and zero layout-token leaks
```

#### Scenario 4.2: Clean templates without mandatory stamp comments
```gherkin
Given docs/templates/intent.template.md, spec.template.md, and plan.template.md
Then spec.template.md and plan.template.md contain no "# approved_by:" or "# approved_on:" comment lines
And spec.template.md Section 7 states approval is controlled by YAML front matter "status: approved"
And intent.template.md Section 6 states acceptance is controlled by YAML front matter "status: accepted"
And plan.template.md retains its single-box Stage 5 Ship execution group
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    Human["Human Reviewer in Chat"] -->|"yes / ok / looks good / go ahead"| Agent["Coding Agent"]
    Agent -->|"Flip YAML status only (draft -> approved)"| Artifact["docs/{intent,specs,plans}/*.md"]
    Cfg["sdlc-guard.json / .sdlc/guard.json\nblock_self_promotion: false\nrequire_approval_stamp: false\nrequire_design_confirm: true\nrequire_plan_before_code: true"] --> PreHook["agent_guard.py (PreToolUse & Stop)"]
    Cfg --> Chain["check_docs_chain.py"]
    Artifact --> PreHook
    Artifact --> Chain
    PreHook -->|"Allow code edits only when 0 draft specs & active plan"| Code["code_prefixes Edits"]
    Chain -->|"Enforced by .githooks/pre-commit & CI"| Merge["PR & CI Verification"]
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor Human as "Human Reviewer"
    participant Agent as "Coding Agent"
    participant Artifact as "Spec / Plan File"
    participant Guard as "agent_guard.py"
    participant Chain as "check_docs_chain.py (Pre-Commit / CI)"

    Agent->>Artifact: Write draft (status: draft)
    Agent-->>Human: Ask for approval
    alt Non-affirmative reply or question
        Human-->>Agent: Question or requested change
        Agent->>Artifact: Revise content (stays status: draft)
        Agent->>Guard: Attempt edit under code_prefixes
        Guard-->>Agent: Deny (artifact sits at status: draft)
    else Clear affirmative reply ("yes", "ok", "looks good", etc.)
        Human-->>Agent: Affirmative approval
        Agent->>Artifact: Flip status: draft -> status: approved (no stamp wording)
        Guard-->>Agent: Allow (block_self_promotion: false, require_approval_stamp: false)
        Agent->>Guard: Attempt edit under code_prefixes
        Guard-->>Agent: Allow (0 draft specs, active approved plan)
        Agent->>Chain: Commit / PR check
        Chain-->>Agent: Exit 0 (valid chain)
    end
```

### 3.3 Exact Specification of Changes

#### A. Root and Template Directives (`AGENTS.md` and `scripts/bootstrap/templates/AGENTS.md`)

1. **`AGENTS.md` Rule 2** (verbatim):
   > 2. **Hard Confirm Gates**: new specs and plans start at `status: draft`, and only a human decides approval. An agent may set `status: approved` (or `status: accepted` for an intent) after a clear affirmative reply from the human in the conversation (such as "yes", "y", "ok", "looks good", "lgtm", "go ahead", "proceed", "sure", or "approve"). Silence, questions, or non-affirmative feedback are not approval. Flip only the `status` field; `approved_by` / `approved_on` stamp wording is not required unless `require_approval_stamp: true` is enabled in `sdlc-guard.json`. While any spec is `draft`, plans and code edits are blocked. With `block_self_promotion: true` in `sdlc-guard.json`, the guard denies agent promotions and the human edits `status` manually.

   `scripts/bootstrap/templates/AGENTS.md` Rule 2 uses the identical text with `` `@GUARD_CFG_REL@` `` in place of `` `sdlc-guard.json` ``.

2. **`## SDLC Trigger Matrix` rows** in both `AGENTS.md` and `scripts/bootstrap/templates/AGENTS.md`:
   - **Stage 1 (`1. Intent`)**:
     - `Exit / human gate`: `Human accepts in chat ("yes", "ok", "looks good", etc.); agent sets \`status: accepted\``
   - **Stage 2a (`2a. Spec`)**:
     - `Deterministic gates`: `Guard: new spec must be \`draft\`; any draft spec blocks plans and code edits; \`check_docs_chain.py\` enforces chain (and stamps if \`require_approval_stamp: true\`)`
     - `Exit / human gate`: `Human approves in chat ("yes", "ok", "looks good", etc.); agent flips \`status: approved\` (human edits when \`block_self_promotion: true\`)`
   - **Stage 2b (`2b. Plan`)**:
     - `Deterministic gates`: `Guard: a plan whose \`parent\` is not \`none\` needs that spec \`approved\`; new plan starts \`draft\`; restorative bug fix: \`parent: none\`; \`check_docs_chain.py\` enforces chain (and stamps if \`require_approval_stamp: true\`)`
     - `Exit / human gate`: `Human approves in chat ("yes", "ok", "looks good", etc.); agent flips \`status: approved\` (human edits when \`block_self_promotion: true\`)`

#### B. Guard Configs and Bootstrap Engine

1. **`sdlc-guard.json`**: set `"require_approval_stamp": false` (keep `"block_self_promotion": false` and `"approval_stamp_since": "2026-12-05"`).
2. **`scripts/bootstrap/engine/emit.py` (`_default_guard_dict`)**: set `"block_self_promotion": False` and `"require_approval_stamp": False` (keep `"approval_stamp_since": ""` and `"enable_stop_gate": True`).
3. **`scripts/bootstrap/engine/adopt.py` (`build_auto_baseline_guard`)**: set `"block_self_promotion": False` and `"require_approval_stamp": False` (keep `"approval_stamp_since": tomorrow` and all 26 canonical guard keys).
4. **`scripts/bootstrap/engine/update.py` (`CREATE` branch)**: change the condition `if guard_obj.get("require_approval_stamp") is True and guard_obj.get("approval_stamp_since") == "":` to `if guard_obj.get("approval_stamp_since") == "":` so guard configs newly created during `--update` inherit `"block_self_promotion": False` and `"require_approval_stamp": False` while still populating `"approval_stamp_since": tomorrow` for forward-only safety if a maintainer later enables `require_approval_stamp`.
5. **`scripts/agent_guard.py` and `scripts/check_docs_chain.py`**: preserve `DEFAULT_CONFIG["block_self_promotion"] = True`, `DEFAULT_CONFIG["require_approval_stamp"] = False`, `_approval_stamp_problems`, `_approval_stamp_block_reason`, and `check_approval_stamps` unchanged. Opt-in strict repositories and R2 validation of any stamps already present on disk remain fully enforced.

#### C. Canonical Subagents, Skills, and Adapters

Respecting `scripts/bootstrap/embeds.json` tokenization rules (`agent-product-owner` is `verbatim`; `skill-intent-capture`, `skill-spec-architect`, `skill-plan-author`, and `agent-architect` tokenize only `scripts/` or `bands.yaml`, never `sdlc-guard.json`), none of these files introduce literal `sdlc-guard.json`:

1. **`.agents/agents/product-owner.md`**:
   - Line 20 becomes: `- Mark an intent \`accepted\` after a clear affirmative human reply in chat (AGENTS.md rule 2).`
2. **`.agents/agents/architect.md`**:
   - Line 19 becomes: `- Never edit \`src/\` or other production code. Promote a spec or plan to \`status: approved\` only after a clear affirmative human reply in chat (AGENTS.md rule 2), flipping only \`status\` unless \`require_approval_stamp: true\`.`
3. **`.agents/skills/intent-capture/SKILL.md`**:
   - Step 5 becomes: `5. **Handoff**: Ask the human to review and accept the intent. On any clear affirmative reply ("yes", "ok", "looks good", etc.), set \`status: accepted\` (AGENTS.md rule 2) and move to Stage 2a (\`spec-architect\`).`
4. **`.agents/skills/spec-architect/SKILL.md`**:
   - Step 5 becomes: `5. **Review & Hard Confirm**: Run the \`adversarial-review\` skill (or the \`verifier\` subagent) on the draft, apply fixes, regenerate \`docs/INDEX.md\` with \`python3 scripts/generate_docs_index.py\`, then ask the human to approve. On any clear affirmative reply ("yes", "ok", "looks good", etc.), flip \`status: draft\` to \`status: approved\` (AGENTS.md rule 2; add \`approved_by\`/\`approved_on\` only if \`require_approval_stamp: true\`). Plans and code edits stay blocked while any spec is \`draft\`.`
5. **`.agents/skills/plan-author/SKILL.md`**:
   - Step 7 becomes: `7. **Review & Hard Confirm**: run the \`adversarial-review\` skill (plan pass), apply fixes, regenerate \`docs/INDEX.md\` with \`python3 scripts/generate_docs_index.py\`, then ask the human to approve. On any clear affirmative reply ("yes", "ok", "looks good", etc.), flip \`status: draft\` to \`status: approved\` (AGENTS.md rule 2; add \`approved_by\`/\`approved_on\` only if \`require_approval_stamp: true\`).`
6. **Generated adapters**: run `python3 scripts/agent_surfaces.py sync` to regenerate `.codex/agents/*.toml` and `.github/agents/*.agent.md`.

#### D. Templates, Docs READMEs, and Feature Map

1. **`docs/templates/spec.template.md`**:
   - Remove the two comment lines `# approved_by: ...` and `# approved_on: YYYY-MM-DD` from YAML front matter.
   - Change §7 Sign-off line from `- **Sign-off**: [ ] Approved by <approved_by> on <approved_on> (mirrors front matter)` to `- **Approval**: Controlled by YAML front matter \`status: approved\` (AGENTS.md rule 2)`.
2. **`docs/templates/plan.template.md`**:
   - Remove the two comment lines `# approved_by: ...` and `# approved_on: YYYY-MM-DD` from YAML front matter (retain `### Execution Group 4: Ship (Stage 5, \`pr-review\` only)` unchanged).
3. **`docs/templates/intent.template.md`**:
   - Change §6 `- **Product Owner Review**: [ ] Approved by @username on YYYY-MM-DD` to `- **Acceptance**: Controlled by YAML front matter \`status: accepted\` (AGENTS.md rule 2)`.
4. **`docs/specs/README.md` rule 2** and **`scripts/bootstrap/templates/specs-README.md` rule 2**:
   - Replace the final sentence (`On approval, the front matter gains ...`) with: `On any clear affirmative human reply in chat ("yes", "ok", "looks good", etc.), the agent flips \`status: draft\` to \`status: approved\` (AGENTS.md rule 2); \`approved_by\` and \`approved_on\` stamps are optional unless \`require_approval_stamp: true\` is enabled.`
5. **`docs/plans/README.md` rule 2** and **`scripts/bootstrap/templates/plans-README.md` rule 2**:
   - Update rule 2 to: `A newly written plan stops at \`status: draft\` until the user approves it in chat ("yes", "ok", "looks good", etc.) and the agent flips \`status: approved\` (or \`status: in-progress\`). Never write code in the same turn that drafts the plan. Stamps (\`approved_by\`, \`approved_on\`) are optional unless \`require_approval_stamp: true\` is enabled (AGENTS.md rule 2).`
6. **`docs/FEATURE-MAP.md`**:
   - Update Sections 3 and 4 descriptions to reflect the new defaults (`block_self_promotion: false`, `require_approval_stamp: false`) and Rule 2 affirmative chat approval with status-only promotion.

#### E. Bootstrap Packing and Tests

1. **Pack `bootstrap.sh`**: run `python3 scripts/build_bootstrap.py build` and verify `python3 scripts/build_bootstrap.py --check` exits 0 with 90 embeds (38 verbatim, 14 tokenized, 38 template).
2. **Test updates and additions**:
   - `tests/unit/test_multi_tool_directives.py`:
     - Update `test_rule2_human_instructed_approval_text` to assert `"looks good"` is accepted as affirmative approval, status-only flipping (`Flip only the \`status\` field`), and opt-in `require_approval_stamp: true` / `block_self_promotion: true`.
     - Update `test_plan_template_has_ship_group_and_stamp_comments` (or rename clearly while preserving Ship-group checks) to assert `# approved_by:` and `# approved_on:` are NOT in `plan.template.md` and the single-box Ship group remains intact.
     - Update `test_spec_template_sign_off_mirrors_front_matter` to assert `# approved_by:` and `# approved_on:` are NOT in `spec.template.md` and §7 contains `- **Approval**: Controlled by YAML front matter \`status: approved\` (AGENTS.md rule 2)`.
   - `tests/integration/test_bootstrap_e2e.py`:
     - `test_bootstrapped_guard_config_keys`: assert `guard_cfg.get("block_self_promotion")` is `False` and `guard_cfg.get("require_approval_stamp")` is `False` (keeping `approval_stamp_since == ""` and `enable_stop_gate is True`).
     - `test_update_created_guard_config_sets_approval_stamp_since`: assert `guard_cfg.get("block_self_promotion")` is `False`, `guard_cfg.get("require_approval_stamp")` is `False`, and `guard_cfg.get("approval_stamp_since") == tomorrow_str`.
   - `tests/unit/test_bootstrap_adopt_and_update.py`:
     - Assert `guard["block_self_promotion"] is False`, `guard["require_approval_stamp"] is False`, and `guard["approval_stamp_since"] == tomorrow`.
   - `tests/unit/test_agent_guard.py`:
     - Add test verifying that with `block_self_promotion: false` and `require_approval_stamp: false`, promoting a `draft` spec or plan to `status: approved` without `approved_by`/`approved_on` is allowed across full write and partial edit tools, while editing `src/` against a still-draft spec or plan remains denied.

### 3.4 Interface Contracts

| Surface | Contract |
|---|---|
| `AGENTS.md` Rule 2 | Clear affirmative replies (`yes`, `y`, `ok`, `looks good`, `lgtm`, `go ahead`, `proceed`, `sure`, `approve`) authorize agent `status` flip; non-affirmative/silence does not; stamps optional unless `require_approval_stamp: true` |
| `sdlc-guard.json` (repo) | `block_self_promotion: false`, `require_approval_stamp: false`, `approval_stamp_since: "2026-12-05"`, `require_design_confirm: true`, `require_plan_before_code: true` |
| `bootstrap.sh` init (`.sdlc/guard.json`) | `block_self_promotion: false`, `require_approval_stamp: false`, `approval_stamp_since: ""`, `enable_stop_gate: true` |
| `bootstrap.sh --adopt` (`auto_baseline_guard`) | `block_self_promotion: false`, `require_approval_stamp: false`, `approval_stamp_since: <tomorrow>`, 26 canonical keys preserved |
| `bootstrap.sh --update` (`CREATE` guard) | Emits new defaults (`false`/`false`) and sets `approval_stamp_since: <tomorrow>` whenever `approval_stamp_since == ""`; preserves existing user-owned guard configs |
| `agent_guard.py` (`DEFAULT_CONFIG`) | Missing/unreadable config stays fail-strict (`block_self_promotion: True`, `require_approval_stamp: False`) |
| `docs/templates/{intent,spec,plan}.template.md` | Status-only front matter without default `# approved_by:`/`# approved_on:` comments; zero em-dashes; Ship group preserved |

---

## 4. Alternatives Considered & Trade-Offs

1. **Allow zero file edits on approval and disable draft-blocking in hooks and CI.**
   - Rejected by author: `agent_guard.py`, `.githooks/pre-commit`, and CI cannot inspect chat transcripts. Leaving specs or plans at `status: draft` permanently disables mechanical draft-blocking across all harnesses, converting Stage 2a/2b gates into unverified prompt instructions.
2. **Keep `require_approval_stamp: true` and ask the agent to auto-fill `approved_by: Maintainer` / `approved_on: <today>`.**
   - Rejected by author: Directly contradicts the user's requirement to stop adding redundant approval wording inside files when chat confirmation already occurred, and introduces synthetic `Maintainer` strings that `approved_by` validation cannot verify against actual chat identity anyway.
3. **Flip `DEFAULT_CONFIG["block_self_promotion"]` to `False` in `scripts/agent_guard.py`.**
   - Rejected by author: `DEFAULT_CONFIG` applies when a repository has no guard config or has corrupt JSON. Keeping missing-config fallback fail-strict (`True`) ensures a broken config never silently lowers enforcement in unattended or strict repositories.
4. **Delete `block_self_promotion` and `require_approval_stamp` logic from `agent_guard.py` and `check_docs_chain.py`.**
   - Rejected by author: Breaks backward compatibility for downstream repositories that explicitly opt into strict compliance (`block_self_promotion: true` or `require_approval_stamp: true`), and requires invasive edits to working, tested gate logic when config defaults alone achieve the desired UX.

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
|---|---|---|
| Agent misinterprets ambiguous or conditional human comment as approval | Premature `status: approved` flip | Rule 2 explicitly restricts approval to clear affirmative replies (`yes`, `ok`, `looks good`, `go ahead`, etc.) and excludes questions, silence, or change requests |
| Unintended autonomous promotion when `block_self_promotion: false` | Agent promotes draft without human reply | `AGENTS.md` Rule 2 and all Stage 1/2a/2b skills require pausing for a human reply before editing `status`; strict teams can opt back into `block_self_promotion: true` |
| Downstream repo later enables `require_approval_stamp: true` after `--update` | Unstamped historical specs fail `check_docs_chain.py` | `update.py` sets `approval_stamp_since: <tomorrow>` on `CREATE` whenever `approval_stamp_since == ""`, and `adopt.py` sets `approval_stamp_since: <tomorrow>` |
| Literal `sdlc-guard.json` leaks into non-tokenized embeds in `.agents/` | Broken layout validation in tidy `.sdlc/` downstream repos | Exact skill/agent wording in §3.3.C omits `sdlc-guard.json` and is verified by `test_bootstrap_embed_parity.py` and `test_bootstrap_e2e.py` |
| Existing user-owned guard config overwritten during `--update` | Unexpected policy change in downstream repos | `update.py` keeps existing guard configs `user-owned` and untouched |

---

## 6. Policy, Security & Quality Constraints

- [ ] **Authentication & Access Control**: Deterministic draft-blocking (`require_design_confirm`, `require_plan_before_code`) remains active across `agent_guard.py`, `.githooks/pre-commit`, and CI; opt-in `block_self_promotion: true` and `require_approval_stamp: true` remain intact.
- [ ] **Input Validation**: `check_docs_chain.py` R2 continues validating any `approved_by` / `approved_on` / `approval_ref` fields present on disk; `agent_guard.py` fail-strict fallback (`DEFAULT_CONFIG["block_self_promotion"] = True`) stays intact.
- [ ] **PII & Logging**: Zero workstation home paths (`/Users/...`, `/home/...`) in tracked docs, templates, or agent configs.
- [ ] **Portability**: All Python modules remain stdlib-only on `python3` >= 3.9; `bootstrap.sh` parity (`90` embeds) stays clean.
- [ ] **No weakened tests**: Existing tests updated only where the contract explicitly changed by this spec, plus new regression tests covering the new default config behavior.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [x] PASSED by `adversarial-review` (stateless Goldfish review; Pass 1, 0 findings)
- **Sign-off**: [x] Approved by Maintainer on 2026-12-09 (mirrors front matter)
- **Ready for Stage 2b (Plan)**: `docs/plans/2026-12-09-streamlined-chat-approval-plan.md`
