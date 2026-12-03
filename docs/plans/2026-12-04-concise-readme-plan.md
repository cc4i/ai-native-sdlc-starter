---
slug: concise-readme
kind: plan
status: shipped
shipped: f80cb91
parent: none
---

# Plan: Concise, Attention-Grabbing README

**Linked Intent**: [`2026-12-04-concise-readme-intent.md`](../intent/2026-12-04-concise-readme-intent.md)
**Author**: Antigravity
**Date**: 2026-12-04

---

## 1. Scope & Strategy

- **Objective**: Rewrite `README.md` into about 90–110 lines: value first, Quick Start within the first 40 lines, stages described once, detail linked.
- **Strategy**: Documentation-only rewrite (no design spec, `parent: none`). Content removed from the README must already exist in `ONBOARDING.md` or `AGENTS.md`; verified by the checks in Group 2.
- **Blast radius**: no file links to a `README.md#anchor`; `scripts/check_agents_md.py` validates README backtick paths; `tests/unit/test_docs_alignment.py` scans README for retired names. The `bootstrap.sh`-generated README is a separate template and is not touched.
- **Estimated Execution Groups**: 2 sequential groups.
- **Fixed decisions (Zero-Decision)**:
  - Section order: (1) title, one-line tagline, 4 badges (CI, Python 3.14+, uv, agents incl. Copilot; `tests/unit/test_readme_cleanliness.py` requires uv and CodeGraph mentions), onboarding pointer; (2) `## Why` with 3 bullets: approved plan before code, test-first with one-command verification, humans approve at gates; (3) `## Quick Start` with the curl one-liner (`--name`, `--stack`), the `--with-live-gate --with-eval-integrity` variant as one comment line, the clone option (`make init && make verify && make eval`), and one sentence on the setup wizard and `--yes`; (4) `## How It Works` with one Mermaid `flowchart LR` (Intent → Spec → Plan → Build → Test → Deploy → Maintain → back to Intent, human gates marked on Intent, Spec, Plan, Deploy) and one table `Stage | Run | Artifact | Gate` with 7 rows (1, 2a, 2b, 3, 4, 5, 6); (5) `## Works With Your Agent`: the existing 6-tool table (Rules, Skills, Subagents, Safety guard) plus one line pointing to the Trigger Matrix; (6) `## Built-In Guardrails`: 5 bullets (agent guard on `code_prefixes`, git pre-commit/pre-push hooks, `make verify`, PR review via `make review-pr` and CI, evals with integrity lock); (7) `## Learn More`: one table linking `ONBOARDING.md`, the AGENTS.md Trigger Matrix, the Dinosaur walkthrough (ONBOARDING §4), `docs/references/companion-plugins.md`, `docs/architecture/SCALING_AND_CODEGRAPH.md`, `docs/FEATURE-MAP.md`, `docs/INDEX.md`, `docs/references/operational-recipes.md`, `docs/references/lessons.md`, `docs/RELEASES.md`, `REVIEW.md`, and the GitHub admin setup (ONBOARDING §3.4).
  - Removed from README (already present elsewhere): the ASCII diagram, the "6 Stages at a Glance" comparison table, the 7-part Step-by-Step Walkthrough (ONBOARDING §3), the One-Time GitHub Configuration block (ONBOARDING §3.4), the `make verify`/`make eval` internals (AGENTS.md Essential Commands), the generic Overview prose, and the CodeGraph and SDLC badges (CodeGraph stays mentioned in Learn More; EGM commands stay mentioned in the plugins row, as `tests/unit/test_multi_tool_directives.py` requires).
  - Badge anchors updated to the new headings (`#works-with-your-agent`).

---

## 2. File Change Map

| Path | Change Type | Purpose / Description |
| :--- | :--- | :--- |
| `docs/intent/2026-12-04-concise-readme-intent.md` | Create | Accepted intent |
| `docs/plans/2026-12-04-concise-readme-plan.md` | Create | This plan |
| `README.md` | Modify | Concise rewrite per Section 1 |
| `docs/INDEX.md` | Modify | Regenerated |
| `docs/plans/00-ROADMAP.md` | Modify | Shipped row |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Rewrite
- [x] **Step 1.1**: Rewrite `README.md` per Section 1 fixed decisions.

### Execution Group 2: Verify & Ship
- [x] **Step 2.1**: `uv run pytest tests/unit/test_docs_alignment.py -q`; `python3 scripts/check_agents_md.py`; every relative link and anchor in `README.md` resolves (scripted check); README is 90–110 lines with Quick Start starting before line 40.
- [x] **Step 2.2**: `make verify`; commit with explicit paths; stamp `status: shipped` + `shipped: <sha>` on the branch, add the ROADMAP row, regenerate `docs/INDEX.md`, commit.
- [x] Update docs/FEATURE-MAP.md - N/A (README wording only; no command, endpoint, or entry point changes)

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Detail lost from the repository | Medium | Each removed section is listed in Section 1 with its existing home; links added in Learn More |
| Broken links or anchors | Medium | Scripted link and anchor check in Step 2.1; `check_agents_md.py` |
| Mermaid fails to render on GitHub | Low | Use only `flowchart LR` with quoted labels |
| Claims drift from code again | Medium | Retired-name test; reuse wording already verified in the docs-code-alignment change |

---

## 5. Proof of Correctness & Harness

- [x] **Command**: `make verify` exits 0.
- [x] **Docs checks**: `test_docs_alignment.py`, `check_agents_md.py`, link/anchor check pass.
- [x] **Size**: README 90–110 lines; Quick Start before line 40.
- [x] **Zero Anti-Shortcuts**: no placeholder text left in README.
