---
name: adversarial-review
description: "Stages 2a, 2b, 5 (Spec, Plan, PR). Conduct stateless Goldfish adversarial review on specs, plans, and diffs with Paraphrase-First comprehension, Zero-Decision checks, explicit not-run accounting, and 4-way finding resolution."
---

# Adversarial Review Skill

Use this skill when auditing specs, plans, or code diffs before human confirmation or commit sign-off.

## 🎯 Review Posture: Stateless Goldfish Isolation
- Invoke reviewers in fresh, read-only contexts with **no shared author narrative** ("Goldfish isolation") so unstated assumptions surface immediately.
- Never extrapolate from failed or timed-out reviewers: record any incomplete review explicitly as `not run` (never report as `0 findings`).

## 🔍 Review Passes

1. **Paraphrase-First & Spec/Intent Fidelity Pass**:
   - Restate the spec's end-to-end architecture and acceptance guarantees in plain language BEFORE checking line-level defects to expose comprehension gaps against `docs/intent/`.
   - Confirm rejected options in `## 4. Alternatives Considered & Trade-Offs` and failure modes in `## 5. Risks, Failure Modes & Mitigations` are substantive and uncontradicted.
2. **Zero-Decision & Non-Existent Reference Pass (Plans & Diffs)**:
   - On `docs/plans/`, verify zero unresolved design choices remain ("Zero-Decision Rule"), `## 2. File Change Map` uses explicit `Create | Modify | Delete` scope, and every cited path, symbol, or endpoint exists or is explicitly marked `Create`.
3. **Security, Boundary & Anti-Shortcut Pass**:
   - Hunt auth bypasses, unvalidated inputs, hardcoded secrets, silent exception swallows, hidden `TODO` stubs, fake mocks, or weakened tests.

## ⚖️ 4-Way Finding Resolution & Output Format
Triage every reported finding explicitly using one of four dispositions:
- **`PROPOSE FIX`**: Real defect; propose the exact spec, plan, or code patch for human sign-off.
- **`CONTEST`**: Finding is factually incorrect; cite exact `file:line` counter-evidence.
- **`ESCALATE`**: Valid ambiguity or trade-off requiring an explicit human product/architecture choice.
- **`DECLINE`**: Intentional non-goal or acceptable trade-off documented with rationale.

## 🔁 Bounded Convergence & Claim-Minimality
- **Hard Cap (`max 2` passes)**: Execute 1 full audit pass (`Pass 1`) plus at most 1 diff-only re-check (`Pass 2`) scoped strictly to applied fixes. Never launch a third pass.
- **Settled-Findings Lock**: Record every `CONTEST` (with `file:line` counter-evidence) and `DECLINE` finding as settled; fresh stateless rounds MUST NOT reopen settled findings.
- **Forward Claim-Minimality & Churn Halt**: Fixes must narrow or delete ambiguous claims rather than adding speculative guarantees, counts, or redundant caveats. If `Pass 2` flags text newly added by a `Pass 1` fix, trigger **Churn Halt**: stop immediately and escalate to the human.

Format audit reports adhering strictly to `docs/templates/review.template.md` (`Blocker`, `Important`, `Nit`).

## Do NOT use when
- You authored the artifact in this context (→ spawn a fresh reviewer).
- A third pass would be needed (→ stop at 2 and escalate).
- The task is to apply fixes (→ the author).
- Routine verification (→ `verifier-loop`).

## Output checklist
- [ ] Paraphrase recorded first.
- [ ] Every finding has a severity (`Blocker`, `Important`, `Nit`) and a disposition (`PROPOSE FIX`, `CONTEST`, `ESCALATE`, `DECLINE`).
- [ ] Incomplete reviewers listed as `not run`.
- [ ] At most 2 passes.
- [ ] Settled findings not reopened.
- [ ] Report follows `docs/templates/review.template.md`.
