---
slug: [feature-slug]
kind: plan
status: draft
# approved_by: <human name>  (set with status: approved, only on explicit human instruction)
# approved_on: YYYY-MM-DD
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

### Execution Group 4: Ship (Stage 5, `pr-review` only)
- [ ] **Ship**: `pr-review` ticks this box and, in the same edit, sets `status: shipped` and `shipped: <sha>` (the implementation commit) on the feature branch before the merge. The engineer never ticks it.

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
