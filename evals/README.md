# Continuous AI Evaluation Suite (`evals/`)

This directory contains regression evaluations that guard the artifact templates, enforcement harnesses, and review engine that agents rely on.

## 🎯 What the Evals Check
`evals/run_evals.py` reads `evals/eval-config.json` (or `--config <path>`) and runs three kinds of cases:
- **Static cases** (`"type": "static"`, or `"mode": "check_file"`): resolve an explicit `target` file (or infer from `id`: `intent` → `docs/templates/intent.template.md`, `spec` → `spec.template.md`, `plan` → `plan.template.md`, otherwise `AGENTS.md`) and enforce `required_sections` (case-insensitive), `must_contain`, and `must_not_contain` (exact substring by default, or case-insensitive when `"case_sensitive": false`).
- **Functional cases** (`"type": "functional"`): run `ReviewAgent.review_code` on `input_snippet` and fail unless the verdict equals `expected_verdict` (`BLOCKED` or `PASS`).
- **Behavioral cases** (`"type": "behavioral"`, or `"mode": "check_behavior"`): run isolated Python 3.9+ stdlib fixtures in temporary directories against real repository harnesses (`guard_blocking`, `control_bands_breach`, `live_receipt_ttl_and_key`, `drift_detector_audit`).

Run the suite whenever you change templates, `AGENTS.md`, `REVIEW.md`, enforcement scripts, or `src/ai_sdlc/`.

## 📊 Run History Persistence
Each run atomically appends a summary record (retaining the trailing 50 runs) to gitignored `evals/last-results.json` (`--results-file <path>` to override, `--no-write-results` to disable) before running integrity checks.

## 🔒 Integrity Lock
When `evals/manifest.json` exists, `make eval` persists `evals/last-results.json`, then runs `scripts/audit_eval_integrity.py` (SHA-256 dataset lock, anti-contamination canary tokens, and saturation check) and `scripts/validate_eval_graders.py` (reference + planted-mutant grader validation). Pass `--skip-integrity` to skip them.

## 🏃 Running Evals
```bash
make eval
# Or directly:
python3 evals/run_evals.py
```

## ➕ Adding New Eval Cases
1. Edit `evals/eval-config.json`: add a static case (`required_sections`, `must_contain`, `must_not_contain`), a behavioral case (`"type": "behavioral"`, `"behavior": "..."`), or a functional case (`"type": "functional"`, `input_snippet`, `expected_verdict`).
2. Record the intentional dataset change: `python3 scripts/audit_eval_integrity.py --update-manifest`. Without this step `make eval` fails the integrity lock.
3. Run `make eval`.
