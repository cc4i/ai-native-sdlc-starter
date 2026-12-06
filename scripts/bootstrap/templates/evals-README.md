# Continuous AI Evaluation Suite (`evals/`)

Each case in `evals/eval-config.json` executes one of two modes (or functional cases when `ai_sdlc` is installed):
- **Static template/directive checks** (default `"type": "static"`): enforce `required_sections`, `must_contain`, and `must_not_contain` against `target` (or `intent`/`spec`/`plan` template or `AGENTS.md`).
- **Behavioral checks** (`"type": "behavioral"`): run isolated fixtures for `guard_blocking` and `control_bands_breach` (plus `live_receipt_ttl_and_key` when enabled).

Run summaries (trailing 50 runs) are persisted atomically to gitignored `evals/last-results.json` prior to integrity verification.
Run with: `make eval` or `python3 evals/run_evals.py`.
When installed with `--with-eval-integrity`, `evals/manifest.json` locks the dataset: after editing `eval-config.json`, run `python3 @SDLC_SCRIPTS_REL@/audit_eval_integrity.py --update-manifest`.
