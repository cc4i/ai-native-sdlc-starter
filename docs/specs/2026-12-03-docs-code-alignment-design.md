---
slug: docs-code-alignment
kind: spec
status: approved
---

# Spec: Align Live Documentation with Current Code and Fix Audit-Found Bugs

**Linked Intent**: [`2026-12-03-docs-code-alignment-intent.md`](../intent/2026-12-03-docs-code-alignment-intent.md)  
**Author**: Architect Agent  
**Date**: 2026-12-03  
**Status**: Approved  

---

## 1. Overview & Scope

- **Summary**: Correct every verified finding of the docs audit (artifact `docs-audit-report.md`, themes 1–5) in live docs and in the markdown `bootstrap.sh` generates, and fix the six code defects with regression tests. Rule: when a doc describes something the code does not do, change the doc.
- **In Scope (files)**: `README.md`, `ONBOARDING.md`, `AGENTS.md`, `CLAUDE.md`, `DSH.md`, `REVIEW.md`, `.agents/skills/*`, `.agents/agents/*` (+ regenerated adapters), `docs/templates/*`, `docs/{intent,specs,plans,reviews}/README.md`, `docs/plans/00-ROADMAP.md`, `docs/FEATURE-MAP.md`, `docs/RELEASES.md`, `docs/references/{operational-recipes,companion-plugins}.md`, `docs/architecture/SCALING_AND_CODEGRAPH.md`, `evals/README.md`, `scripts/new-intent.sh`, `scripts/agent_guard.py`, `scripts/check_docs_chain.py`, `scripts/generate_docs_index.py`, `bootstrap.sh`, `scripts/bootstrap.sh`, tests.
- **Out of Scope**: building the features the docs over-claimed; historical records; license choice.

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: Code defects fixed

#### Scenario 1.1: Title with special characters
```gherkin
Given a repository with docs/templates/intent.template.md
When `scripts/new-intent.sh "Login A/B test & more"` runs
Then it exits 0 and docs/intent/YYYY-MM-DD-login-a-b-test-more-intent.md contains the title "Login A/B test & more"
And when sed fails for any reason no partial or empty intent file is left behind
And the script's next-step hint names `/intent-capture`, not `/grill-me`
```

#### Scenario 1.2: Short merge flags blocked
```gherkin
When the guard evaluates `gh pr merge 7 -s`, `gh pr merge 7 -r`, or `gh pr merge 7 --squash`
Then each is denied with the merge-commit message
And `gh pr merge 7 --merge` and `gh pr merge 7 -m` remain allowed
```

#### Scenario 1.3: Review reports validated and indexed
```gherkin
Given docs/reviews/2026-12-03-x-review.md with `kind: report` front matter
When check_docs_chain.py and generate_docs_index.py run
Then the report is validated (front matter keys, status vocabulary) and listed in docs/INDEX.md
And docs/reviews/README.md and legacy NNN review files without front matter are skipped as before
```

#### Scenario 1.4: Unfilled spec template fails the Alternatives gate
```gherkin
Given a new spec copied from docs/templates/spec.template.md with section 4 left as the template placeholder
When check_docs_chain.py runs with require_spec_alternatives enabled
Then it reports the Alternatives section as empty
```

#### Scenario 1.5: Claude NotebookEdit guarded
```gherkin
Given no approved plan exists
When the guard receives a Claude `NotebookEdit` payload with `notebook_path` under a code prefix
Then it denies the edit
```

#### Scenario 1.6: product-owner can scaffold
```gherkin
Then .agents/agents/product-owner.md lists Bash in tools and the generated adapters are regenerated
```

### Story 2: Docs match code

#### Scenario 2.1: No retired names in live docs
```gherkin
When the live docs (In Scope list, excluding historical records) are scanned
Then none contains `spec-validator`, `plan-validator`, `implementation-validator`, an `auditor` subagent, `/grill-me` as a repository command, `SPEC_VALIDATED`, `@agent fix`, or `review-file`
And intent/spec/plan file names are written as `YYYY-MM-DD-<slug>-intent.md`, `-design.md`, `-plan.md`
And stages are named 1 Intent, 2a Spec, 2b Plan, 3 Build, 4 Test, 5 Deploy, 6 Maintain
```
(Enforced by a new unit test over the live doc list.)

#### Scenario 2.2: Process instructions are executable
```gherkin
Then pr-review and AGENTS.md say the plan is stamped `status: shipped` + `shipped: <sha>` on the feat/ branch before merging with `--merge`
And engineer says to stamp shipped after the final checkbox
And intent-capture and spec-architect include regenerating docs/INDEX.md
And AGENTS.md states the guard covers `code_prefixes`, a non-`none` parent must be approved, and Codex/Cursor/Copilot/DSH rely on commit-time hooks plus CI only
```

#### Scenario 2.3: Generated-project docs describe the generated project
```gherkin
Given `bootstrap.sh <target> --stack=python`
Then the generated AGENTS.md, verifier-loop, and pr-review make no claim of ruff, pytest, a mandatory eval integrity lock, a `make review-pr` target, or ReviewAgent passes that the generated project lacks
And the embed parity test still passes
```

#### Scenario 2.4: Roadmap complete
```gherkin
Then docs/plans/00-ROADMAP.md lists every plan marked shipped in docs/INDEX.md with its shipped SHA
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    Audit["Docs audit findings"] --> Docs["Live docs + templates + skills"]
    Audit --> Code["new-intent.sh, agent_guard.py, check_docs_chain.py, generate_docs_index.py"]
    Docs --> Boot["bootstrap.sh embeds"]
    Code --> Boot
    Boot --> Gen["Generated project docs"]
    Lint["test_docs_alignment.py (retired-name scan)"] -.-> Docs
    Parity["test_bootstrap_embed_parity.py"] -.-> Boot
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

N/A: single-hop flow covered by Section 3.1 (edits plus regression tests; no runtime orchestration).

### 3.3 Decisions

| Topic | Decision |
| :--- | :--- |
| Over-claimed features | Docs describe actual behaviour: `make review-pr` = secret + AST scan; `--spec` adds spec compliance; `--semantic`/`--provider` (+ API key) adds LLM review; CI uses `--use-gemini` with `GEMINI_API_KEY`. `check-control-bands.py` evaluates a demo metric and prints; incident intents are drafted manually from the template. `@agent fix` and CodeGraph-aware review claims removed. Evals README describes template-section and verdict checks and the manifest refresh step. |
| Generated docs | Shared skills use wording true in both repos: "`make verify` (lint/syntax checks and the test suite)"; `pr-review` uses `make review-pr` "when the Makefile defines it", otherwise `adversarial-review` diff pass + `verifier` + CI. Generated AGENTS.md drops ruff/pytest specifics, marks the integrity lock as "when enabled", and describes `lint`/`format` as configured. |
| Template status lines | Remove bold `**Status**` lines; YAML `status:` is the source of truth. |
| Template links | Use `../intent/…`, `../specs/…`, `../plans/…` relative paths with dated names. |
| Dinosaur walkthrough | Keep as an illustrative case study; label it, fix file names, fix anchors. |
| License badge | Remove until a LICENSE file exists. |
| Roadmap | Add egm (`835c75b`), tidy layout (`2219d1b`), bounded validation (`d444c40`), unify agent surfaces (`56a547c`); mark 011/012 shipped as recorded in their plans or annotate. |
| Retired-name guard | New `tests/unit/test_docs_alignment.py` scans the live doc list for the retired terms in Scenario 2.1. |

---

## 4. Alternatives Considered & Trade-Offs

1. **Implement the over-claimed features instead (multi-provider default review, auto incident drafting, `@agent fix`)**: makes the docs true by building.
   - *Rejected by author*: large unrelated scope with new external dependencies and costs; the audit's goal is accuracy. Each can come back as its own intent.
2. **Fix docs only, leave the six code defects for later**: smaller change.
   - *Rejected by author*: two are user-facing failures (corrupt empty intent file, unblocked squash merges) found by this audit; fixing them with tests is cheap and keeps docs and behaviour aligned.

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| Widened merge-flag regex blocks a legitimate command (e.g. `-m` for merge) | Agents cannot merge | Tests assert `--merge` and `-m` stay allowed |
| Scanning `docs/reviews/` fails on existing legacy review files without front matter | `make verify` breaks | Legacy NNN files and README stay exempt; tests cover both |
| Bulk doc edits introduce new broken paths | Misleading docs | `check_agents_md.py` path checks, agent_surfaces rule 8, new retired-name test, link check of edited relative links |
| Generated-doc wording drifts from repo skills | Parity failure | Embed parity test; bootstrap e2e |

---

## 6. Policy, Security & Quality Constraints

- [ ] **Guard**: only additive denials.
- [ ] **Quality**: `make verify`, `make eval`, bootstrap e2e green.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: based on the four-auditor docs audit (2026-12-03); no separate review pass yet.
- **Sign-off**: [x] Maintainer approval on 2026-12-03
- **Ready for Stage 2b (Plan)**: `docs/plans/2026-12-03-docs-code-alignment-plan.md`
