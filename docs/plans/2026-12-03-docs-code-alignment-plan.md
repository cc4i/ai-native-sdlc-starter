---
slug: docs-code-alignment
kind: plan
status: shipped
shipped: 07befb0
parent: docs/specs/2026-12-03-docs-code-alignment-design.md
---

# Plan: Align Live Documentation with Current Code and Fix Audit-Found Bugs

**Linked Spec**: [`docs/specs/2026-12-03-docs-code-alignment-design.md`](../specs/2026-12-03-docs-code-alignment-design.md)  
**Author**: Architect / Engineer Agent  
**Date**: 2026-12-03  

---

## 1. Scope & Strategy

- **Objective**: Fix the six audit-found defects with regression tests, then correct every verified documentation finding in live docs and in `bootstrap.sh`-generated docs, guarded by a new retired-name test.
- **Strategy**: TDD for code (Groups 1–2), then docs (Groups 3–4), then bootstrap sync (Group 5), then verification and ship (Group 6).
- **Estimated Execution Groups**: 6 sequential groups.
- **Fixed decisions (Zero-Decision)**:
  - `new-intent.sh`: escape `\`, `/`, `&` in the title for sed replacement; render to `mktemp` in the intent dir and `mv` on success; hint text `Next: refine it with the intent-capture skill (/intent-capture).`
  - Guard merge regex: deny `--squash`, `--rebase`, `-s`, `-r` (also inside combined short flags such as `-sd`); keep `--merge`/`-m` allowed.
  - Guard Claude `NotebookEdit`: path from `notebook_path` (fallback `file_path`), content from `new_source`.
  - `KIND_OF_DIR["reviews"] = "report"` in `check_docs_chain.py`; `generate_docs_index.py` scans `reviews` too; files without front matter under `docs/reviews/` remain grandfathered only if legacy-numbered (`000`–`012`) or `README.md`.
  - Spec template Alternatives placeholder: `1. **[Rejected Option Name]**: [Brief summary of the alternative].` / `   - [Rejected by author: concrete trade-off or failure risk].`
  - Retired-name test: `tests/unit/test_docs_alignment.py` with the live-doc list from spec §1 and terms from Scenario 2.1.

---

## 2. File Change Map

| Path | Change Type | Purpose / Description |
| :--- | :--- | :--- |
| `docs/plans/2026-12-03-docs-code-alignment-plan.md` | Create | This plan |
| `scripts/new-intent.sh` | Modify | Escape title, atomic write, hint text |
| `scripts/agent_guard.py` | Modify | Short merge flags; Claude NotebookEdit path |
| `scripts/check_docs_chain.py` | Modify | Validate `docs/reviews/` reports |
| `scripts/generate_docs_index.py` | Modify | Index `docs/reviews/` reports; INDEX header names the resolved script path and omits the legacy line when no numbered plans exist |
| `tests/unit/test_agent_guard.py` | Modify | Short-flag and NotebookEdit cases |
| `tests/unit/test_check_docs_chain.py` | Modify | Reviews validation; unfilled spec template fails Alternatives |
| `tests/unit/test_generate_docs_index.py` | Modify | Reviews indexed |
| `tests/unit/test_new_intent.py` | Create | Special-character title, no partial file, hint text |
| `tests/unit/test_docs_alignment.py` | Create | Retired-name and naming scan over live docs |
| `docs/templates/{intent,spec,plan,review,incident-intent}.template.md` | Modify | Drop bold Status lines, fix links/stages/paths, Alternatives placeholder, FEATURE-MAP task + `shipped:` hint, `CHANGES_REQUESTED` |
| `README.md`, `ONBOARDING.md` | Modify | Spec §3.3 decisions; naming; stages; review/CI/bands claims; badges; anchors; walkthrough label |
| `AGENTS.md`, `CLAUDE.md`, `DSH.md`, `REVIEW.md` | Modify | Guard/hook scope, ship-on-branch, Stage 6 product-owner, blast-radius location, `@agent fix` removal |
| `.agents/skills/{pr-review,intent-capture,spec-architect,drift-report,verifier-loop,plan-author}/SKILL.md` | Modify | Executable instructions, INDEX step, stage labels, generic verify wording |
| `.agents/agents/{product-owner,engineer}.md` | Modify | `Bash` tool; ship stamp after final checkbox |
| `.codex/agents/*.toml`, `.github/agents/*.agent.md` | Modify (generated) | `agent_surfaces.py sync` |
| `docs/{intent,specs,plans,reviews}/README.md` | Modify | Naming, stages, links, roles |
| `docs/plans/00-ROADMAP.md` | Modify | Shipped rows, status machine, backlog |
| `docs/FEATURE-MAP.md`, `docs/RELEASES.md` | Modify | `review` command, release targets, shipped wording |
| `docs/references/{operational-recipes,companion-plugins}.md`, `docs/architecture/SCALING_AND_CODEGRAPH.md`, `evals/README.md` | Modify | Stages, claims, thresholds, eval semantics |
| `bootstrap.sh`, `scripts/bootstrap.sh` | Modify | Re-embed changed surfaces/templates/scripts; generated AGENTS/README/docs READMEs per spec §3.3 |
| `docs/INDEX.md` | Modify | Regenerated |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Script Defects (TDD)
- [x] **Step 1.1 (Red)**: Add failing tests: `test_new_intent.py` (Scenario 1.1), short-flag and NotebookEdit cases in `test_agent_guard.py` (1.2, 1.5), reviews validation + unfilled-template Alternatives in `test_check_docs_chain.py` (1.3, 1.4), reviews indexed in `test_generate_docs_index.py` (1.3).
- [x] **Step 1.2 (Green)**: Fix `new-intent.sh`, `agent_guard.py`, `check_docs_chain.py`, `generate_docs_index.py`, spec template Alternatives placeholder.
- [x] **Step 1.3 (Verify)**: `uv run pytest tests/unit -q`; `uv run ruff check scripts tests`.

### Execution Group 2: Retired-Name Guard (TDD)
- [x] **Step 2.1 (Red)**: Create `tests/unit/test_docs_alignment.py`; it fails on current docs.

### Execution Group 3: Agent Surfaces and Rules
- [x] **Step 3.1**: Edit `AGENTS.md`, `CLAUDE.md`, `DSH.md`, `REVIEW.md`, skills, subagents per spec §2 Story 2 and §3.3; `python3 scripts/agent_surfaces.py sync`.

### Execution Group 4: Live Docs and Templates
- [x] **Step 4.1**: Edit templates, README, ONBOARDING, docs READMEs, ROADMAP, FEATURE-MAP, RELEASES, references, SCALING, evals README.
- [x] **Step 4.2 (Green)**: `test_docs_alignment.py` passes; `check_agents_md.py`, `agent_surfaces.py check`, `check_docs_chain.py` exit 0.

### Execution Group 5: Bootstrap Sync
- [x] **Step 5.1**: Re-embed changed skills/agents/templates/scripts; update generated AGENTS.md, README, docs READMEs (Scenario 2.3); `cp bootstrap.sh scripts/bootstrap.sh`.
- [x] **Step 5.2 (Verify)**: `bash -n`, `cmp -s`, embed parity test, bootstrap e2e; generate a project and grep for retired claims.

### Execution Group 6: Verification and Ship
- [x] **Step 6.1**: `make verify`, `make eval`, `check_docs_chain.py --require-plan-for-code --base origin/main`.
- [x] **Step 6.2**: Commit with explicit paths; stamp `status: shipped` + `shipped: <sha>` on the branch; update `docs/FEATURE-MAP.md` stamp and `docs/INDEX.md`; push and open the PR on maintainer request.

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Short-flag regex catches allowed commands | Medium | Tests for `--merge`, `-m`, `--auto --merge` |
| Reviews scan breaks on legacy files | Medium | Grandfathering via `legacy_max_number`; tests |
| Bulk doc edits introduce broken paths | Medium | `check_agents_md.py`, rule 8, retired-name test |
| Generated docs diverge from repo skills | Medium | Embed parity test, bootstrap e2e |

---

## 5. Proof of Correctness & Harness

- [x] **Command**: `make verify` exits 0.
- [x] **Eval**: `make eval` exits 0.
- [x] **Unit Tests**: new tests in `test_new_intent.py`, `test_docs_alignment.py`, and the modified guard/chain/index tests pass.
- [x] **Integration Tests**: bootstrap e2e passes.
- [x] **Traceability**: `python3 scripts/check_docs_chain.py --require-plan-for-code --base origin/main` exits 0.
- [x] **Update docs/FEATURE-MAP.md**: stamp refreshed.
- [x] **Zero Anti-Shortcuts**: no `TODO`, `FIXME`, or stubs.
