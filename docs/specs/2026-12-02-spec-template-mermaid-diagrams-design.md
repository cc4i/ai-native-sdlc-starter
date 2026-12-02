---
slug: spec-template-mermaid-diagrams
kind: spec
status: approved
---

# Spec: Add Mermaid Architecture and Sequence Diagrams to Design Spec Template

**Linked Intent**: [`2026-12-02-spec-template-mermaid-diagrams-intent.md`](../intent/2026-12-02-spec-template-mermaid-diagrams-intent.md)  
**Author**: Architect Agent  
**Date**: 2026-12-02  
**Status**: Approved  

---

## 1. Overview & Scope

- **Summary**: Enhance [`docs/templates/spec.template.md`](../templates/spec.template.md) so Section 3 (`Architecture & Interface Contracts`) opens with a mandatory Mermaid System Architecture Diagram (`flowchart`) and includes a Mermaid Sequence Diagram (`sequenceDiagram`) subsection for complicated flows (with explicit `N/A` guidance for trivial single-hop CRUD). Enforce Mermaid requirements in `scripts/check_docs_chain.py` (configured via `sdlc-guard.json` `require_spec_mermaid` and `spec_mermaid_since`), and synchronize spec authoring rules, skills, commands, agent definitions, continuous AI regression evals, feature map documentation, byte-identical standalone bootstrappers, and automated tests (Options A + B).
- **Target Users**:
  - Human tech leads, reviewers, and architects reviewing Stage 2 designs at Hard Confirm for Design.
  - Coding agents operating across Antigravity (`.gemini/`), Claude Code (`.claude/`), DeepSeek Harness (`.agents/`), Codex (`CODEX.md`), and Cursor.
- **In Scope (15 Files Planned for Stage 3 Synchronization)**:
  1. `docs/templates/spec.template.md`
  2. `docs/specs/README.md`
  3. `.gemini/skills/spec-architect/SKILL.md` (mirrored automatically via `.agents/skills` symlink)
  4. `.claude/commands/spec-architect.md`
  5. `.gemini/agents/architect.md`
  6. `evals/eval-config.json`
  7. `evals/manifest.json` (SHA-256 refreshed for `evals/eval-config.json`)
  8. `sdlc-guard.json`
  9. `scripts/check_docs_chain.py`
  10. `tests/unit/test_check_docs_chain.py`
  11. `bootstrap.sh`
  12. `scripts/bootstrap.sh` (byte-identical copy of `bootstrap.sh`)
  13. `docs/FEATURE-MAP.md`
  14. `tests/integration/test_bootstrap_e2e.py`
  15. `tests/unit/test_multi_tool_directives.py`
- **Out of Scope**:
  - Retrofitting historical specifications (`000-*` through `2026-11-30-*` prior to `spec_mermaid_since: "2026-12-02"`) under `docs/specs/`.

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: Standardized Visual Architecture & Sequence Diagrams in Specs
**As a** technical reviewer or coding agent  
**I want** every design specification template to include a Mermaid System Architecture Diagram and a Mermaid Sequence Diagram subsection for complex flows  
**So that** component boundaries, data flow direction, and multi-step failure paths are explicit before Hard Confirm for Design approval.

#### Scenario 1.1: Spec template includes valid Mermaid architecture diagram
```gherkin
Given a developer or agent reads "docs/templates/spec.template.md"
When inspecting Section "3. Architecture & Interface Contracts"
Then Subsection "3.1 System Architecture Diagram (Mermaid)" exists before Data Models and API Contracts
And it contains a fenced "mermaid" block defining a valid "flowchart" with quoted node labels
```

#### Scenario 1.2: Spec template includes Mermaid sequence diagram with complex-flow and N/A rules
```gherkin
Given a developer or agent reads "docs/templates/spec.template.md"
When inspecting Subsection "3.2 Sequence Diagram for Complex Flows (Mermaid)"
Then guidance specifies when a sequence diagram is required (multi-step orchestration, async/webhooks, cross-service calls, branching auth/error handling)
And guidance specifies an explicit "N/A: single-hop flow covered by Section 3.1" marker for trivial single-hop CRUD
And the example fenced "mermaid" block defines a valid "sequenceDiagram" with "autonumber" and "alt/else" error branching
And Sections "3.3 Data Models & Schemas" and "3.4 API Contracts (REST / gRPC / Events)" preserve all existing contract details
```

#### Scenario 1.3: Continuous AI Evals enforce diagram sections and SHA-256 lock
```gherkin
Given "evals/eval-config.json" updates "eval-spec-gherkin.required_sections" with "System Architecture Diagram", "Sequence Diagram", "```mermaid", and "sequenceDiagram"
And "evals/manifest.json" records the updated SHA-256 checksum for "evals/eval-config.json"
When running "make eval"
Then all existing eval checks pass alongside the updated spec template checks
And removing either Mermaid subsection from "docs/templates/spec.template.md" causes "make eval" to fail
```

#### Scenario 1.4: Multi-harness instructions and byte-identical bootstrapper stay synchronized
```gherkin
Given "docs/specs/README.md", ".gemini/skills/spec-architect/SKILL.md", ".claude/commands/spec-architect.md", and ".gemini/agents/architect.md" are updated with Mermaid diagram rules
When bootstrapping a fresh repository with "bootstrap.sh" or "scripts/bootstrap.sh"
Then both bootstrap scripts are byte-identical
And the scaffolded repository's "docs/templates/spec.template.md", spec rules, skills, commands, architect prompt, and "evals/eval-config.json" include the Mermaid architecture and sequence diagram sections
And "make verify" and "make eval" exit 0 in both the main repository and the bootstrapped repository
```

#### Scenario 1.5: Hard docs-chain enforcement for design spec Mermaid diagrams (Option B)
```gherkin
Given "sdlc-guard.json" sets "require_spec_mermaid": true and "spec_mermaid_since": "2026-12-02" (or "" in newly bootstrapped repositories)
When running "python3 scripts/check_docs_chain.py" on an active spec dated on or after "spec_mermaid_since"
Then validation fails with exit code 1 if the spec lacks a fenced "mermaid" architecture diagram ("flowchart", "graph", "architecture-beta", "block-beta", or C4)
And validation fails with exit code 1 if the spec lacks a fenced "mermaid" "sequenceDiagram" block and has no explicit "N/A" marker in its Sequence Diagram section
And historical specs dated before "spec_mermaid_since", "superseded" specs, and repositories setting "require_spec_mermaid": false pass cleanly
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    Template["docs/templates/spec.template.md<br/>(3.1 Flowchart + 3.2 Sequence)"] --> Rules["docs/specs/README.md<br/>(Stage 2 Spec Rules)"]
    Template --> Prompts["Multi-Harness Prompts<br/>.gemini/skills/spec-architect<br/>.claude/commands/spec-architect<br/>.gemini/agents/architect"]
    Template --> Evals["evals/eval-config.json<br/>+ evals/manifest.json (SHA-256)"]
    Evals --> Runner["evals/run_evals.py<br/>(make eval Gate)"]
    Template --> Bootstrap["bootstrap.sh &<br/>scripts/bootstrap.sh"]
    Rules --> Bootstrap
    Prompts --> Bootstrap
    Evals --> Bootstrap
    Bootstrap --> E2E["tests/integration/<br/>test_bootstrap_e2e.py"]
    Prompts --> Unit["tests/unit/<br/>test_multi_tool_directives.py"]
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor Human as "Human Reviewer"
    participant Agent as "Spec / Architect Agent"
    participant Template as "spec.template.md"
    participant Guard as "scripts/agent_guard.py"
    participant Verifier as "make verify & make eval"

    Agent->>Template: Read Sections 3.1 Flowchart + 3.2 Sequence
    Agent->>Agent: Draft spec with Mermaid diagrams (status: draft)
    Agent->>Guard: Write docs/specs/YYYY-MM-DD-slug-design.md
    Guard-->>Agent: Allow draft spec (block plan/code while draft)
    Agent-->>Human: Request Hard Confirm for Design

    alt Design rejected or needs revision
        Human-->>Agent: Request diagram or contract changes
        Agent->>Agent: Update spec while status remains draft
    else Design approved
        Human-->>Agent: Confirm design
        Agent->>Guard: Promote status: approved & create plan
        Guard-->>Agent: Allow Stage 3 plan and implementation
        Agent->>Verifier: Run make verify + make eval
        Verifier-->>Human: All unit, E2E bootstrap, and SHA-256 checks pass
    end
```

### 3.3 Proposed Section 3 Layout for `docs/templates/spec.template.md`

The template will keep Section 1 (`Overview & Scope`), Section 2 (`User Stories & Acceptance Criteria (Gherkin Scenarios)`), Section 4 (`Policy, Security & Quality Constraints`), and Section 5 (`Adversarial Review & Sign-Off`), and expand Section 3 cleanly without em-dashes as shown below:

````markdown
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
````

### 3.4 Eval, Skills, Docs-Chain Gate, Agent & Bootstrap Synchronization Contract

- **`docs/specs/README.md`**: Add Rule 4 (`Mermaid Architecture & Sequence Diagrams`) requiring a Mermaid `flowchart` (`3.1 System Architecture Diagram`) in every spec and a Mermaid `sequenceDiagram` (`3.2 Sequence Diagram for Complex Flows`) for multi-step/async/cross-service/branching flows (or explicit `N/A` for single-hop CRUD), enforced by `scripts/check_docs_chain.py` via `require_spec_mermaid` and `spec_mermaid_since` in `sdlc-guard.json`, renumbering subsequent rules cleanly.
- **`.gemini/skills/spec-architect/SKILL.md`** (symlinked at `.agents/skills/spec-architect/SKILL.md`), **`.claude/commands/spec-architect.md`**, **`.gemini/agents/architect.md`**: Explicitly instruct agents authoring specs to populate Section 3.1 with a Mermaid `flowchart` and Section 3.2 with a Mermaid `sequenceDiagram` for complex flows (or explicit `N/A` rationale for trivial single-hop CRUD) following `docs/templates/spec.template.md`.
- **`evals/eval-config.json` & `evals/manifest.json`**:
  - Extend `eval-spec-gherkin.required_sections` with `"System Architecture Diagram"`, `"Sequence Diagram"`, `"```mermaid"`, and `"sequenceDiagram"` alongside the existing sections (`"User Stories & Acceptance Criteria"`, `"Architecture & Interface Contracts"`, `"Policy, Security & Quality Constraints"`).
  - Run `python3 scripts/audit_eval_integrity.py --update-manifest` after updating `evals/eval-config.json` so `evals/manifest.json` stays SHA-256 locked.
- **`sdlc-guard.json`, `scripts/check_docs_chain.py` & `tests/unit/test_check_docs_chain.py` (Option B)**:
  - Add `"require_spec_mermaid": true` and `"spec_mermaid_since": "2026-12-02"` to `sdlc-guard.json`.
  - Implement `check_spec_mermaid_diagrams` in `scripts/check_docs_chain.py` to enforce a fenced Mermaid architecture block and either a fenced `sequenceDiagram` block or explicit `N/A` inside the Sequence Diagram section for active YAML specs dated `>= spec_mermaid_since` (ignoring `superseded` specs and honoring `"require_spec_mermaid": false`).
  - Add unit tests in `tests/unit/test_check_docs_chain.py` covering missing architecture block, sequence-only spec, architecture-only without `N/A`, explicit `N/A`, full `flowchart` + `sequenceDiagram`, cutoff date grandfathering vs empty `spec_mermaid_since`, `superseded` exemption, and opt-out flag.
- **`bootstrap.sh` & `scripts/bootstrap.sh`**:
  - Update the embedded heredocs for `docs/templates/spec.template.md`, `docs/specs/README.md`, `.gemini/skills/spec-architect/SKILL.md`, `.claude/commands/spec-architect.md`, `.gemini/agents/architect.md`, `scripts/check_docs_chain.py`, `sdlc-guard.json` (with `"require_spec_mermaid": true` and `"spec_mermaid_since": ""` for day-1 enforcement on fresh repos), and `evals/eval-config.json`, keeping `bootstrap.sh` and `scripts/bootstrap.sh` byte-identical.
- **`docs/FEATURE-MAP.md` & Directive/E2E Tests**:
  - Update `docs/FEATURE-MAP.md` (required by `sdlc-surface.json` when modifying `bootstrap.sh` / `scripts/`).
  - Add assertions in `tests/unit/test_multi_tool_directives.py` verifying spec template + skill/command Mermaid guidance, and in `tests/integration/test_bootstrap_e2e.py` verifying bootstrapped repos contain Mermaid architecture & sequence diagram sections in `docs/templates/spec.template.md` and enforce Option B in `scripts/check_docs_chain.py`.

---

## 4. Policy, Security & Quality Constraints

- [x] **Mermaid Syntax Safety**: Quote node labels and participant aliases containing parentheses, slashes, or colons so GitHub/Mermaid parsers render cleanly.
- [x] **Backward Compatibility**: All pre-existing `eval-config.json` required section strings (`User Stories & Acceptance Criteria`, `Architecture & Interface Contracts`, `Policy, Security & Quality Constraints`) remain verbatim.
- [x] **Zero Em-Dash Compatibility**: Template and scaffold additions contain zero em-dashes (`U+2014`) so downstream projects with `forbid_em_dash: true` never hit false positives.
- [x] **No Workstation Paths or Secrets**: Template diagrams and tests use generic placeholders (`Client Application`, `API Gateway`, `Claims Service`, JWT scope strings) with zero PII or local paths.

---

## 5. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [x] Confirmed by User (A+B) on 2026-12-02
- **Sign-off**: [x] Approved by User (`status: draft` -> `status: approved`) on 2026-12-02
- **Ready for Stage 3 (Build)**: [`2026-12-02-spec-template-mermaid-diagrams-plan.md`](../plans/2026-12-02-spec-template-mermaid-diagrams-plan.md)
