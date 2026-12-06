# Code Review Policy & Guidelines (REVIEW.md)

## 🏷️ Severity Classification Tiers

### 🚨 Tier 1: Blocker (Must fix before merge)
- Broken functional behavior or violated `docs/specs/` acceptance criteria.
- Security vulnerabilities (hardcoded secrets, injection, auth bypass).
- Missing test coverage on critical code paths; gutted or skipped tests.

### ⚠️ Tier 2: Important (Requires resolution or documented exception)
- Unhandled edge cases (timeouts, network errors).
- Significant deviations from `docs/plans/`.
- Anti-shortcuts (unimplemented `TODO` stubs).

### 💡 Tier 3: Nit / Suggestion (Optional, non-blocking)
- Minor naming or readability improvements.

## 🔁 Bounded Review Convergence
- **Non-Blocking Advisory Semantic `Important` (Default)**: Semantic Pass 2 `Important` findings publish as advisory PR feedback unless strict blocking is opted in; deterministic Blockers and Importants remain blocking.
- **Max 2 Passes & Settled Lock**: Review loops execute at most 1 full pass plus 1 diff-only re-check of applied fixes, honoring settled `CONTEST` / `DECLINE` records and halting on churn.
