---
slug: bounded-validation-loops
kind: spec
status: approved
---

# Spec: Bounded Validation Loops & Claim-Minimality Across Repository Gates (V1, V2, V5, V6)

**Linked Intent**: [`2026-12-03-bounded-validation-loops-intent.md`](../intent/2026-12-03-bounded-validation-loops-intent.md)  
**Author**: Architect Agent  
**Date**: 2026-12-03  
**Status**: Approved  

---

## 1. Overview & Scope

- **Summary**: Eliminate unbounded fix-validate loops and claim-expansion feedback cycles across four repository-owned validation mechanisms in `project-start` (**V1**, **V2**, **V5**, **V6**) while keeping all deterministic safety, security, and artifact-chain gates intact and synchronizing changes into `bootstrap.sh` / `scripts/bootstrap.sh`.
- **Target Users**: Repository maintainers, contributors responding to automated PR reviews, and AI agents executing Stage 2-5 workflows across Antigravity, Claude Code, DSH, Codex, and Cursor.
- **In Scope**:
  1. **V1 (Bounded CI AI PR Review)**: Update `src/cli.py` (`--strict-semantic-consider`, default `False`), `src/agent/semantic_reviewer.py`, `src/agent/gemini_reviewer.py`, and `.github/workflows/ai-pr-review.yml` (plus embedded workflow in `bootstrap.sh`) so semantic Pass 2 `Consider` findings publish as non-blocking advisory feedback unless `--strict-semantic-consider` is supplied or Pass 2 reports `Severity.BLOCKER`, and add claim-minimality instructions to reviewer prompts.
  2. **V2 (Bounded Convergence & Clean Native Validator References)**: Update `.gemini/skills/adversarial-review/SKILL.md`, `.gemini/agents/auditor.md`, `.claude/agents/verifier.md`, `docs/references/operational-recipes.md`, `docs/specs/README.md`, `docs/plans/README.md`, `docs/templates/spec.template.md`, and `REVIEW.md` to enforce a `max 2` validation pass cap, persistent `CONTEST`/`DECLINE` settled-findings lock, forward claim-minimality & Churn Halt, caller-side EGM bounds (`max 1 re-audit`, read-only advisory drift), and replacement of removed `spec-validator`/`plan-validator`/`implementation-validator` names with native `adversarial-review`/`auditor`/`verifier`.
  3. **V5 (Branch-Shipped Follow-Up Fix Support)**: Update `scripts/agent_guard.py` and `scripts/check_docs_chain.py` so a feature branch whose plan was newly stamped `status: shipped` on that branch (with valid commit SHA reachable from `HEAD` and not an ancestor of `merge-base`, zero `draft` specs/plans, `approved` parent spec) permits follow-up PR fix edits and `--staged` commits cleanly.
  4. **V6 (Scoped Citation & Gherkin Matchers)**: Update `scripts/check_docs_chain.py:check_citations` to skip test files and `docs/reviews/` logs, and update `src/tools/spec_matcher.py:SpecComplianceTool` to scan only `## 2. User Stories & Acceptance Criteria` / `gherkin` blocks rather than `Out of Scope` or `Alternatives Considered`.
  5. **Bootstrap Parity, Feature Map & TDD Coverage**: Synchronize all updated templates, skills, agents, docs, workflows, and gate scripts into `bootstrap.sh` / `scripts/bootstrap.sh` (`cmp -s`), update `docs/FEATURE-MAP.md` and `evals/manifest.json` if needed, and add unit + E2E integration tests.
- **Out of Scope**:
  - Modifying user-global configs or external plugins outside this repository (`egm` plugin files remain untouched).
  - Weakening deterministic Pass 1 checks (`SecretScannerTool`, `AstSecurityCheckerTool`) or disabling `ai-pr-review.yml`.
  - Changing default `false` state of opt-in Tier 3 gates (`V7`).

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1 (V1): Non-Blocking Semantic `Consider` & Claim-Minimal Prompts
**As a** PR author receiving automated AI PR review feedback  
**I want** arguable LLM `"Consider"` suggestions to appear as non-blocking PR comments by default while deterministic blockers and semantic `Blocker` defects still fail CI  
**So that** addressing a subjective suggestion never triggers an infinite `synchronize` re-review loop.

#### Scenario 1.1: Semantic Pass 2 `Consider` findings publish without failing `review-pr` by default
```gherkin
Given a feature branch has clean deterministic Pass 1 results ("ReviewAgent.review_files" returns Verdict.PASS)
When Pass 2 semantic review returns findings with JSON severity "Consider" (mapped to Severity.IMPORTANT) and verdict "CHANGES_REQUESTED"
And "python3 -m src.cli review-pr" runs without "--strict-semantic-consider"
Then the Markdown report and "--inline-json" payload include those advisory findings
And "review-pr" reports Verdict.PASS and exits with code 0
When "python3 -m src.cli review-pr --strict-semantic-consider" is invoked on the same input
Then "review-pr" escalates Verdict to CHANGES_REQUESTED and exits with code 1
```

#### Scenario 1.2: Deterministic Pass 1 defects and Semantic `Blocker` findings still block
```gherkin
Given a modified source file triggers deterministic Pass 1 "AstSecurityCheckerTool" (Severity.IMPORTANT for silent exception swallow) or "SecretScannerTool" (Severity.BLOCKER)
Or Pass 2 semantic review reports an item with JSON severity "Important" or "Blocker" (Severity.BLOCKER)
When "python3 -m src.cli review-pr" runs without "--strict-semantic-consider"
Then "review-pr" fails with Verdict.CHANGES_REQUESTED or Verdict.BLOCKED and exits with code 1
```

#### Scenario 1.3: Reviewer prompts enforce claim-minimality across cumulative diffs
```gherkin
Given "SEMANTIC_REVIEW_SYSTEM_PROMPT" in "src/agent/semantic_reviewer.py" and "GEMINI_REVIEW_SYSTEM_PROMPT" in "src/agent/gemini_reviewer.py"
When inspecting both system prompts
Then each instructs the model to report concrete defects introduced by the diff and avoid requesting speculative defensive prose or non-blocking expansions
```

---

### Story 2 (V2): Bounded Convergence Controls & Clean Native Reviewer References
**As a** developer or agent running spec, plan, and code audits  
**I want** hard pass caps, settled-findings locking, claim-minimality, churn detection, and accurate native reviewer references  
**So that** stateless Goldfish audits converge within two passes instead of expanding claims endlessly or pointing at removed global validators.

#### Scenario 2.1: Native adversarial review, auditor, and verifier enforce 2-pass convergence bounds
```gherkin
Given ".gemini/skills/adversarial-review/SKILL.md", ".gemini/agents/auditor.md", and ".claude/agents/verifier.md"
When inspecting review convergence rules
Then they require a hard cap of at most 2 validation passes (1 full pass plus at most 1 diff-only re-check of applied edits)
And a persistent settled-findings lock prevents subsequent rounds from reopening "CONTEST" or "DECLINE" findings backed by file:line evidence
And a forward claim-minimality plus Churn Halt rule instructs agents to narrow ambiguous wording rather than add new claims and halt to escalate when re-check attacks text added by a fix
```

#### Scenario 2.2: Caller caps for EGM and removal of stale global validator names
```gherkin
Given "docs/specs/README.md", "docs/plans/README.md", "docs/templates/spec.template.md", "REVIEW.md", and "docs/references/operational-recipes.md"
When inspecting adversarial review and EGM workflow guidance
Then stale references to removed global "spec-validator", "plan-validator", and "implementation-validator" packs are replaced with native "adversarial-review", "auditor", and "verifier" references
And Recipe 4 enforces caller-side bounds for optional EGM ("max 1 re-audit", diff-only re-check, read-only advisory drift output)
```

---

### Story 3 (V5): Branch-Shipped Follow-Up Fix Support Without Un-Shipping
**As a** contributor responding to PR review comments after stamping a branch plan `status: shipped`  
**I want** `scripts/agent_guard.py` and `scripts/check_docs_chain.py` to recognize a plan newly stamped `shipped` on the current feature branch  
**So that** follow-up PR fix commits do not force a manual un-ship, untick, re-stamp, and CI-retrigger cycle.

#### Scenario 3.1: Valid branch-shipped plan authorizes follow-up edits and `--staged` commits
```gherkin
Given the repo is on feature branch "feat/example" branched off "main"
And there are zero "status: draft" specs and zero "status: draft" plans
And a plan added or modified on "feat/example" has "status: shipped", an "approved" parent spec (or "parent: none"), and a valid commit SHA "shipped: <sha>" reachable from HEAD that is NOT an ancestor of merge-base(main, HEAD)
When an agent edits a file in "code_prefixes" or stages a fix commit running "check_docs_chain.py --require-plan-for-code --staged"
Then "agent_guard.py" allows the edit (still checking "enforce_plan_file_boundary" if enabled) and "check_docs_chain.py" exits 0
```

#### Scenario 3.2: Historical `shipped` plans and `main` remain strictly fail-closed
```gherkin
Given the repo is on "main" or on a feature branch whose only "status: shipped" plans have "shipped: <sha>" already reachable in merge-base(main, HEAD) (or missing "shipped: <sha>")
When an agent attempts to edit a file in "code_prefixes" or commit staged code changes
Then "agent_guard.py" returns "deny" (exit 2 on Claude hook) and "check_docs_chain.py --require-plan-for-code --staged" fails with exit 1
```

---

### Story 4 (V6): Scoped Citation & Gherkin Matchers
**As a** test author and spec writer  
**I want** `check_citations` to ignore illustrative dated paths in test suites and review logs, and `SpecComplianceTool` to ignore `Out of Scope` and `Alternatives Considered` prose  
**So that** synthetic test examples and rejected-option descriptions do not cause false validation failures.

#### Scenario 4.1: `check_citations` skips tests and review logs while catching broken citations in docs and source
```gherkin
Given a tracked test file under "tests/" or a review report under "docs/reviews/" contains a synthetic dated string matching "docs/(specs|plans|intent)/YYYY-MM-DD-example-design.md" that does not exist on disk
When running "python3 scripts/check_docs_chain.py"
Then "check_citations" skips those paths and exits 0
Given a non-test tracked file such as "notes.py", "src/", "scripts/", or "docs/specs/" cites a missing dated artifact path
When running "python3 scripts/check_docs_chain.py"
Then "check_citations" fails with exit 1 reporting the missing citation
```

#### Scenario 4.2: `SpecComplianceTool` inspects acceptance criteria rather than non-goals or declined options
```gherkin
Given a spec document mentions "404" or "auth" exclusively inside "## 1. Overview & Scope" Out of Scope bullets or "## 4. Alternatives Considered & Trade-Offs"
And "## 2. User Stories & Acceptance Criteria" defines only a math calculation scenario without "404" or "auth"
When "SpecComplianceTool.scan" evaluates clean math code against that spec
Then it returns zero "SPEC-001" or "SPEC-002" findings
When "## 2. User Stories & Acceptance Criteria" explicitly specifies "404" or "auth"
Then "SpecComplianceTool.scan" still reports missing scenarios as before
```

---

### Story 5: Bootstrap Synchronization & End-to-End Verification
**As a** maintainer of bootstrapped starter repositories  
**I want** `bootstrap.sh` and `scripts/bootstrap.sh` synchronized with all V1, V2, V5, V6 improvements  
**So that** newly scaffolded and upgraded repositories inherit identical loop-bounded validation rules.

#### Scenario 5.1: Byte-identical bootstrap scripts emit bounded checks and pass `make verify`
```gherkin
Given "bootstrap.sh" and "scripts/bootstrap.sh" are synchronized after V1, V2, V5, and V6 edits
When running "cmp -s bootstrap.sh scripts/bootstrap.sh", "bash -n bootstrap.sh", "make verify", and "make eval"
Then all checks exit 0 with zero regressions
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    subgraph V2["V2: Native Review & Convergence Controls"]
        Skill["adversarial-review + auditor + verifier<br/>(Max 2 Passes, Settled Lock, Churn Halt)"]
        Recipe["Operational Recipes + READMEs<br/>(EGM Max 1 Re-Audit, Native Reviewer Names)"]
    end

    subgraph V5["V5 & V6: Deterministic Chain & Guard"]
        Guard["scripts/agent_guard.py<br/>(_has_branch_shipped_plan Ancestry Check)"]
        Chain["scripts/check_docs_chain.py<br/>(Shared Branch-Shipped Check + Scoped Citations)"]
    end

    subgraph V1V6["V1 & V6: PR Review CLI & Spec Matcher"]
        Matcher["src/tools/spec_matcher.py<br/>(Section 2 Gherkin Scope Only)"]
        Pass1["ReviewAgent Pass 1<br/>(Deterministic Blocker/Important)"]
        Pass2["Semantic Reviewers Pass 2<br/>(Claim-Minimal Prompts; Non-Blocking Consider)"]
        CLI["src/cli.py review-pr<br/>(--strict-semantic-consider Opt-In)"]
    end

    Skill --> Guard
    Chain --> Guard
    Pass1 --> CLI
    Pass2 --> CLI
    Matcher --> Pass1
    V2 --> Boot["bootstrap.sh & scripts/bootstrap.sh"]
    V5 --> Boot
    CLI --> CI[".github/workflows/ai-pr-review.yml"]
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor Author as "PR Author"
    participant Guard as "agent_guard.py"
    participant Chain as "check_docs_chain.py"
    participant CI as "src.cli review-pr"
    participant Sem as "Pass 2 Semantic LLM"

    Author->>Guard: Edit src/ fix on branch with branch-shipped plan
    Guard->>Guard: Verify branch != main, 0 drafts, shipped SHA reachable & not in merge-base
    Guard-->>Author: Allow edit (enforcing File Change Map if enabled)
    Author->>Chain: git commit -> check_docs_chain.py --require-plan-for-code --staged
    Chain-->>Author: Exit 0 (branch-shipped plan verified against merge-base)
    Author->>CI: Push commit (synchronize PR)
    CI->>CI: Run Pass 1 deterministic scanners + Gherkin-scoped SpecComplianceTool
    CI->>Sem: Run claim-minimal review on diff
    alt Pass 2 returns "Consider" (Severity.IMPORTANT) without --strict-semantic-consider
        Sem-->>CI: Advisory findings
        CI-->>Author: Publish PR comment; Verdict PASS (exit 0) - no ping-pong loop
    else Pass 1 fails OR Pass 2 returns BLOCKER
        Sem-->>CI: Blocking finding
        CI-->>Author: Fail check (exit 1); resolve within bounded max 2 passes
    end
```

### 3.3 Core Component Contracts

1. **`src/cli.py` (`V1`)**:
   - Add CLI flag `--strict-semantic-consider` (`action="store_true"`, default `False`) on `review-pr`.
   - Pass 1 verdict stays computed purely from `agent.review_files(...)` (`BLOCKED` or `CHANGES_REQUESTED` fails with exit `1`).
   - When merging `semantic_report.findings`:
     - Always append all `semantic_report.findings` (keeping 5-nit cap) so `render_markdown` and `GitHubReviewPublisher.build_review_payload` surface them clearly.
     - Always escalate `report.verdict = Verdict.BLOCKED` if any semantic finding has `Severity.BLOCKER`.
     - Escalate `report.verdict = Verdict.CHANGES_REQUESTED` from semantic `Severity.IMPORTANT` **only** when `args.strict_semantic_consider` is `True`.
     - If `report.verdict == Verdict.PASS` and semantic `Severity.IMPORTANT` items exist, update `report.summary` to state advisory count (`e.g., "Review PASSED with N non-blocking advisory suggestion(s)."`).
2. **`src/agent/semantic_reviewer.py` & `src/agent/gemini_reviewer.py` (`V1`)**:
   - Preserve existing `Consider -> Severity.IMPORTANT` mapping so downstream models and existing unit assertions remain backward-compatible.
   - Add a `Claim-Minimality` rule to both `SEMANTIC_REVIEW_SYSTEM_PROMPT` and `GEMINI_REVIEW_SYSTEM_PROMPT`: flag only concrete defects introduced by the diff; do not request speculative defensive prose, boilerplate docs, or repeated challenges to settled trade-offs.
3. **`scripts/agent_guard.py` (`V5`)**:
   - Add `_resolve_base_ref(repo_root)` (checking `origin/main`, `main`) and `_branch_shipped_plan_allowed(plan_text, fields, rel, repo_root, cfg)`:
     1. Branch check: `_current_branch(repo_root) not in (None, "main", "master")`.
     2. Parent check: parent spec (if not `"none"`) exists and has `status: approved`.
     3. Field check: `fields.get("shipped")` matches full hex `_SHA = re.compile(r"[0-9a-f]{7,40}")`.
     4. Git ancestry check: `HEAD` resolves, `shipped_sha^{commit}` resolves, `merge-base <base> HEAD` succeeds, `merge-base --is-ancestor <shipped_sha> <merge_base>` returns non-zero (not historical on base), and `merge-base --is-ancestor <shipped_sha> HEAD` returns `0` (reachable on branch).
     5. Boundary check: when `enforce_plan_file_boundary: true`, still check `_extract_file_change_map_patterns` on qualifying branch-shipped plans.
   - Zero `status: draft` specs and zero `status: draft` plans remain mandatory preconditions.
4. **`scripts/check_docs_chain.py` (`V5`, `V6`)**:
   - **V5**: Compute `merge_base` from `_resolve_base(repo, base)` in `check_code_changes_have_plan` even when `staged=True`, and compute `branch_or_tree_changed` (`merge_base..HEAD` + status porcelain) alongside `staged` diff so `--require-plan-for-code --staged` recognizes a branch-shipped plan whose `shipped` SHA post-dates `merge_base` and is reachable from `HEAD` (while continuing to reject historical `main` `shipped` plans and direct `main` commits).
   - **V6**: Define `_CITATION_SKIP = re.compile(r"(?:^|/)(?:tests?|__tests__)/|(?:^|/)test_[^/]+\.py$|\.(?:test|spec)\.(?:ts|tsx|js|jsx)$|^docs/reviews/")` and skip matching paths inside `check_citations()`. Keep all non-test source, script, `notes.py`, and non-review `docs/` paths strictly checked.
5. **`src/tools/spec_matcher.py` (`V6`)**:
   - Extract `_extract_acceptance_scope(spec_content: str) -> str`:
     - Prefer text under Markdown headings matching `user stories`, `acceptance criteria`, or `gherkin`, plus any fenced ````gherkin ... ```` code blocks, excluding `out of scope`, `alternatives considered`, and `risks, failure modes`.
     - If no heading or `gherkin` fence matches (e.g., plain prose test fixture), strip any `alternatives considered` / `risks` / `out of scope` sections before scanning so backward compatibility holds cleanly.

---

## 4. Alternatives Considered & Trade-Offs

1. **Disable Pass 2 Semantic LLM Review in `.github/workflows/ai-pr-review.yml` Entirely (`--semantic` Removal)**:
   - *Rejected by author*: Removes useful advisory LLM catches on logic/concurrency mistakes; making `Consider` non-blocking while retaining `Severity.BLOCKER` preserves genuine bug/security signal with zero infinite CI loop risk.
2. **Allow Any `status: shipped` Plan Without Checking `merge-base` Ancestry for V5**:
   - *Rejected by author*: Would allow stale historical `shipped` plans inherited from `main` to authorize arbitrary unplanned code edits on new branches, reintroducing the exact bypass closed in PR #20 (`check_code_changes_have_plan`) and breaking `test_agent_guard.py` / `test_check_docs_chain.py` fail-closed tests.
3. **Remove `check_citations` From `scripts/check_docs_chain.py` Altogether for V6**:
   - *Rejected by author*: Dead links across specs, plans, intent docs, and scripts still indicate broken traceability; excluding only test fixtures and point-in-time `docs/reviews/` logs removes false positives while keeping production/spec citation checks strict.

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| Genuine LLM catch labeled `"Consider"` no longer fails CI automatically | Author might merge without reading advisory note | Keep `Consider` visible in PR Markdown + inline JSON summary and expose `--strict-semantic-consider` for high-scrutiny runs |
| Permissive `status: shipped` check accidentally unlocks `main` or legacy plans | Weakens Hard Pause enforcement | Gate V5 strictly on non-`main` branch, zero `draft` artifacts, `approved` parent spec, and `shipped_sha` reachable from `HEAD` but NOT ancestor of `merge-base` |
| Shallow git clone hides `merge-base` history during V5 check | False denial on shallow CI clone | Only unlock branch-shipped plans when `merge-base` is non-empty and `shipped_sha` proves non-ancestry; fail closed otherwise |
| Existing unit tests expect `Severity.IMPORTANT` or `Verdict.CHANGES_REQUESTED` on reviewer classes | Test suite regression in `test_gemini_reviewer.py` or `test_semantic_reviewer.py` | Preserve internal `Severity.IMPORTANT` mapping inside reviewer adapters and implement V1 gating cleanly in `src/cli.py` |
| Bootstrap heredocs drift from repo skills/docs/scripts | E2E bootstrap failure or stale downstream installs | Mirror all modified skills, agents, docs, scripts, and workflow updates into `bootstrap.sh` & `scripts/bootstrap.sh` and verify via `test_bootstrap_e2e.py` |

---

## 6. Policy, Security & Quality Constraints

- [x] **Deterministic Blocker Integrity**: Pass 1 `SecretScannerTool` / `AstSecurityCheckerTool` findings and Pass 2 `Severity.BLOCKER` findings continue failing CI (`exit 1`).
- [x] **Fail-Closed Branch Safety**: Direct `main` edits/commits and historical `shipped` plans remain strictly blocked.
- [x] **Zero Em-Dash & Home-Path Hygiene**: No `U+2014` em-dashes and no raw workstation home-directory paths introduced in tracked files.
- [x] **AST & Lint Cleanliness**: Zero `ruff check .` issues and zero `AST-001..004` findings across `scripts/` and `src/`.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [x] Approved by User at Hard Confirm gate (`yes` on 2026-12-03)
- **Sign-off**: [x] Maintainer approval (`status: draft` -> `status: approved`) on 2026-12-03
- **Ready for Stage 3 (Build)**: [`docs/plans/2026-12-03-bounded-validation-loops-plan.md`](../plans/2026-12-03-bounded-validation-loops-plan.md)
