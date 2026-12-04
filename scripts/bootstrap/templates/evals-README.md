# Continuous AI Evaluation Suite (`evals/`)
Each case in `evals/eval-config.json` names an artifact template (`intent`, `spec`, or `plan` in its `id`) and fails when any of its `required_sections` is missing from that template.
Run with: `make eval` or `python3 evals/run_evals.py`.
When installed with `--with-eval-integrity`, `evals/manifest.json` locks the dataset: after editing `eval-config.json`, run `python3 @SDLC_SCRIPTS_REL@/audit_eval_integrity.py --update-manifest`.
