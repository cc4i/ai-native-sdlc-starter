# Continuous AI Evaluation Suite (`evals/`)

This directory contains regression evaluations that guard the artifact templates and the review engine that agents rely on.

## 🎯 What the Evals Check
`evals/run_evals.py` reads `evals/eval-config.json` and runs two kinds of cases:
- **Static cases** (default `type`): pick a target file from the case `id` (`intent` → `docs/templates/intent.template.md`, `spec` → `spec.template.md`, `plan` → `plan.template.md`, otherwise `AGENTS.md`) and fail when any entry in `required_sections` is missing (case-insensitive substring match).
- **Functional cases** (`"type": "functional"`): run `ReviewAgent.review_code` on `input_snippet` and fail unless the verdict equals `expected_verdict` (for example `BLOCKED` for a hardcoded secret, `PASS` for clean code).

Run the suite whenever you change the templates, `AGENTS.md`, `REVIEW.md`, or the review engine in `src/ai_sdlc/`.

## 🔒 Integrity Lock
When `evals/manifest.json` exists, `make eval` first runs `scripts/audit_eval_integrity.py` (SHA-256 lock on the eval dataset) and `scripts/validate_eval_graders.py` (planted-mutant grader validation). Pass `--skip-integrity` to `run_evals.py` to skip them.

## 🏃 Running Evals
```bash
make eval
# Or directly:
python3 evals/run_evals.py
```

## ➕ Adding New Eval Cases
1. Edit `evals/eval-config.json`: add a static case with `id` and `required_sections`, or a functional case with `"type": "functional"`, `input_snippet`, and `expected_verdict`.
2. Record the intentional dataset change: `python3 scripts/audit_eval_integrity.py --update-manifest`. Without this step `make eval` fails the integrity lock.
3. Run `make eval`.

When a production bug occurs (Stage 6) in the review engine, add a functional case that reproduces it.
