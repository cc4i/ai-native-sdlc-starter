---
slug: spec-template-mermaid-diagrams
kind: plan
status: shipped
parent: docs/specs/2026-12-02-spec-template-mermaid-diagrams-design.md
shipped: 10e955f
---

# Plan: Add Mermaid Architecture & Sequence Diagrams to Spec Template and Docs-Chain Gate (Options A + B)

**Linked Spec**: [`2026-12-02-spec-template-mermaid-diagrams-design.md`](../specs/2026-12-02-spec-template-mermaid-diagrams-design.md)  
**Author**: Architect Agent  
**Date**: 2026-12-02  
**Status**: Completed  

---

## 1. Scope & Strategy

- **Objective**: Implement Options A + B from the approved specification so every design spec template (`docs/templates/spec.template.md`), authoring prompt/skill/rule, continuous AI eval (`evals/eval-config.json` + SHA-256 `evals/manifest.json`), `scripts/check_docs_chain.py` gate (`sdlc-guard.json` `require_spec_mermaid` / `spec_mermaid_since`), `docs/FEATURE-MAP.md`, and byte-identical `bootstrap.sh` / `scripts/bootstrap.sh` require and validate Mermaid architecture and complex-flow sequence diagrams.
- **Strategy**: Strict TDD Red -> Green -> Verify across 4 execution groups: failing unit/E2E tests first, Option A authoring & eval updates, Option B `check_docs_chain.py` + `sdlc-guard.json` gate, then byte-identical `bootstrap.sh` / `scripts/bootstrap.sh` sync, full verification (`make verify`, `make eval`, `review-pr`), implementation commit, and shipped stamp.
- **Estimated Execution Groups**: 4 sequential groups.

---

## 2. File Change Map

| Path | Change Type | Purpose / Description |
| :--- | :--- | :--- |
| `tests/unit/test_check_docs_chain.py` | Modify | TDD unit tests for `check_spec_mermaid_diagrams` cutoff, N/A rule, superseded exemption, and opt-out flag |
| `tests/unit/test_multi_tool_directives.py` | Modify | TDD assertions verifying Mermaid architecture & sequence diagram sections in template, rules, skills, commands, and architect agent |
| `tests/integration/test_bootstrap_e2e.py` | Modify | E2E assertions verifying bootstrapped `sdlc-guard.json`, Mermaid spec template, and day-1 `check_docs_chain.py` failure on Mermaid-less specs |
| `docs/templates/spec.template.md` | Modify | Add Section `3.1 System Architecture Diagram (Mermaid)` (`flowchart`) and Section `3.2 Sequence Diagram for Complex Flows (Mermaid)` (`sequenceDiagram` + `N/A` rule), shifting `3.3`/`3.4` |
| `docs/specs/README.md` | Modify | Add Rule 4 documenting Mermaid architecture & sequence diagram requirements and `check_docs_chain.py` gate |
| `.gemini/skills/spec-architect/SKILL.md` | Modify | Instruct spec authoring agents to populate Mermaid `flowchart` + `sequenceDiagram` (mirrored via `.agents/skills` symlink) |
| `.claude/commands/spec-architect.md` | Modify | Align Claude `/spec-architect` slash command with Mermaid diagram rules |
| `.gemini/agents/architect.md` | Modify | Align Architect subagent prompt with Mermaid diagram rules |
| `evals/eval-config.json` | Modify | Require Mermaid architecture & sequence diagram markers in `eval-spec-gherkin` |
| `evals/manifest.json` | Modify | Refresh SHA-256 lock via `scripts/audit_eval_integrity.py --update-manifest` |
| `sdlc-guard.json` | Modify | Enable `require_spec_mermaid: true` and set `spec_mermaid_since: "2026-12-02"` |
| `scripts/check_docs_chain.py` | Modify | Implement `check_spec_mermaid_diagrams` enforcing Mermaid architecture + sequence diagram (or explicit `N/A`) |
| `bootstrap.sh` | Modify | Sync embedded spec template, spec rules, skills, commands, `check_docs_chain.py`, `sdlc-guard.json` (`spec_mermaid_since: ""`), and `eval-config.json` |
| `scripts/bootstrap.sh` | Modify | Byte-identical copy of `bootstrap.sh` |
| `docs/FEATURE-MAP.md` | Modify | Document Mermaid spec template defaults and `check_docs_chain.py` Option B gate |
| `docs/plans/00-ROADMAP.md` | Modify | Record milestone completion row at ship stamp |
| `docs/INDEX.md` | Modify | Auto-regenerate index via `scripts/generate_docs_index.py` |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Safety Harness & TDD Red Tests
- [x] **Step 1.1 (Red)**: Add `test_spec_mermaid_diagram_gate_enforced_from_cutoff_and_configurable` to `tests/unit/test_check_docs_chain.py`.
- [x] **Step 1.2 (Red)**: Add `test_spec_template_and_authoring_guides_require_mermaid_diagrams` to `tests/unit/test_multi_tool_directives.py`.
- [x] **Step 1.3 (Red)**: Expand `tests/integration/test_bootstrap_e2e.py` to assert `require_spec_mermaid: true`, `spec_mermaid_since: ""`, Mermaid template sections, and day-1 `check_docs_chain.py` enforcement.
- [x] **Step 1.4 (Red Verify)**: Run `pytest tests/unit/test_check_docs_chain.py tests/unit/test_multi_tool_directives.py` and confirm only the new tests fail.

### Execution Group 2: Option A (Spec Template, Rules, Multi-Harness Prompts & Evals)
- [x] **Step 2.1 (Green)**: Expand `docs/templates/spec.template.md` Section 3 with `3.1 System Architecture Diagram (Mermaid)` (`flowchart LR`), `3.2 Sequence Diagram for Complex Flows (Mermaid)` (`sequenceDiagram` + `N/A` guidance), `3.3 Data Models & Schemas`, and `3.4 API Contracts (REST / gRPC / Events)`.
- [x] **Step 2.2 (Green)**: Update `docs/specs/README.md`, `.gemini/skills/spec-architect/SKILL.md`, `.claude/commands/spec-architect.md`, and `.gemini/agents/architect.md` with Mermaid architecture and sequence diagram rules.
- [x] **Step 2.3 (Green)**: Update `evals/eval-config.json` (`eval-spec-gherkin.required_sections`) and refresh `evals/manifest.json` via `python3 scripts/audit_eval_integrity.py --update-manifest`.

### Execution Group 3: Option B (`sdlc-guard.json` & `scripts/check_docs_chain.py`)
- [x] **Step 3.1 (Green)**: Add `require_spec_mermaid: true` and `spec_mermaid_since: "2026-12-02"` to `sdlc-guard.json`.
- [x] **Step 3.2 (Green)**: Implement `check_spec_mermaid_diagrams` in `scripts/check_docs_chain.py` with clean error reporting, zero silent exceptions (`AST-004`), and unit tests passing (`test_check_docs_chain.py`, `test_tools.py`).

### Execution Group 4: Bootstrap Sync, Feature Map, Verification & Shipped Stamp
- [x] **Step 4.1 (Green)**: Sync `bootstrap.sh` embedded heredocs (`spec.template.md`, `docs/specs/README.md`, `spec-architect` skill/command/agent, `scripts/check_docs_chain.py`, `sdlc-guard.json` with `spec_mermaid_since: ""`, and `evals/eval-config.json`), copy to `scripts/bootstrap.sh`, and verify `cmp -s` and `bash -n`.
- [x] **Step 4.2**: Update `docs/FEATURE-MAP.md` covering Mermaid spec template support and `scripts/check_docs_chain.py` Option B enforcement.
- [x] **Step 4.3**: Run `make verify`, `make eval`, `python3 scripts/check_docs_chain.py --require-plan-for-code --base main`, `python3 scripts/check_feature_map.py`, and `review-pr --base main`, then commit implementation cleanly.
- [x] **Step 4.4**: Stamp plan `status: shipped` with `shipped: <sha>`, update `docs/FEATURE-MAP.md` & `docs/plans/00-ROADMAP.md`, regenerate `docs/INDEX.md`, and commit the shipped stamp.

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Historical specs pre-`2026-12-02` lack Mermaid blocks | High | Bounded cutoff `spec_mermaid_since: "2026-12-02"` in repo `sdlc-guard.json` while new repos bootstrapped from `bootstrap.sh` use `""` for day-1 enforcement |
| Updating `evals/eval-config.json` breaks SHA-256 lock | Medium | Re-lock via `python3 scripts/audit_eval_integrity.py --update-manifest` and verify via `make eval` |
| `bootstrap.sh` & `scripts/bootstrap.sh` drift out of sync | High | Overwrite `scripts/bootstrap.sh` from `bootstrap.sh`, assert `cmp -s`, and run `tests/integration/test_bootstrap_e2e.py` via `make verify` |
| Trivial CRUD specs fail sequence diagram check | Medium | Allow explicit `N/A` marker inside `Sequence Diagram` section heading block |

---

## 5. Proof of Correctness & Harness

- [x] **Command**: `make verify` exits code 0 (`ruff`, `check_docs_chain.py`, `check_feature_map.py`, `check_boundaries.py`, `check_agents_md.py`, unit + E2E bootstrap tests).
- [x] **Evals**: `make eval` exits code 0 (5/5 evals, SHA-256 lock verified, 4/4 ref & 3/3 mutants caught).
- [x] **PR Review Gate**: `python3 -m src.cli review-pr --base main` reports `Verdict: PASS` with 0 findings.
- [x] **Docs Traceability**: `python3 scripts/check_docs_chain.py --require-plan-for-code --base main` exits code 0 cleanly on shipped branch.
