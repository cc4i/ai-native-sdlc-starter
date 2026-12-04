# Stage 5: PR Review Reports (`reviews/`)

This directory houses version-controlled, evidence-based **Stage 5 PR review reports** written by the `pr-review` skill, the `verifier` subagent, `ReviewAgent` (`python3 -m src.cli review-pr`), and human code owners.

---

## 📋 Schema & Structure

Each review report follows [`../templates/review.template.md`](../templates/review.template.md) and carries YAML front matter (`slug`, `kind: report`, `status: final`); `scripts/check_docs_chain.py` validates it and `scripts/generate_docs_index.py` lists it in `docs/INDEX.md`.
- **Linked Plan & Spec**: Full traceability to `docs/plans/YYYY-MM-DD-<slug>-plan.md` and `docs/specs/YYYY-MM-DD-<slug>-design.md`.
- **Verdict**: `PASS`, `CHANGES_REQUESTED`, or `BLOCKED`.
- **Findings by Severity Tier**:
  - 🚨 **Tier 1: Blocker**: Broken functional behavior, security/secret leaks, gutted tests.
  - ⚠️ **Tier 2: Important**: Unhandled edge cases, plan deviations, anti-shortcut `TODO` stubs.
  - 💡 **Tier 3: Nit**: Readability and styling suggestions.
- **Plan Fidelity Matrix**: Evidence mapping each task step to `file:line`.
- **Governance Sign-off**: Automated verification status & Human Code Owner approval.

## 📄 File Naming Convention
- `YYYY-MM-DD-<slug>-review.md`
- Legacy numbered reports (`000`–`012`) predate YAML front matter and are grandfathered.

---

## 🤖 Generating a Review Report

```bash
# Review a single file:
python3 -m src.cli review <file_path> [--spec <spec_file>] [--output <out.md>]

# Review a full branch diff against base (deterministic secret + AST scan;
# --spec adds spec compliance, --semantic or --provider adds an LLM review):
python3 -m src.cli review-pr [--base origin/main] [--spec <spec_file>] [--output docs/reviews/YYYY-MM-DD-<slug>-review.md]
```
