# AI-Native SDLC Starter Feature Map

**Verified against `10e955f` (2026-12-02).**

Current user-facing and developer-facing surface of `project-start`. `scripts/check_feature_map.py` enforces that branches modifying surface paths defined in `sdlc-surface.json` update this file (or supply a `Feature-map: none - <reason>` git commit trailer).

---

## 1. CLI Commands & Review Engine

- `ai-sdlc` (`src/cli.py`):
  - `review-file <path>`: Run deterministic security + AST review via `ReviewAgent` (`src/agent/review_agent.py`).
  - `review-pr --base <ref>`: Run diff-aware review (`src/tools/diff_parser.py`, `src/tools/secret_scanner.py`, `src/tools/ast_checker.py`, `src/tools/spec_matcher.py`, optional semantic review via `src/agent/semantic_reviewer.py` / `src/agent/gemini_reviewer.py`, and GitHub publishing via `src/tools/github_publisher.py`).
- Stage 6 Control Band Detector (`src/tools/band_detector.py`, `bands.yaml`, `scripts/check-control-bands.py`).

## 2. Developer Lifecycle Commands (`Makefile`)

| Command | Action |
|---|---|
| `make init` / `make install-hooks` | Initialize SDLC folders and configure `.githooks` |
| `make verify` | Run `scripts/verify.sh` (docs chain, index, directives, boundaries, lint, tests, anti-shortcut scan) |
| `make test` / `make lint` / `make format` | Run `pytest`, `ruff`, and SDLC checks |
| `make eval` | Run continuous AI regression evals (`evals/run_evals.py`) |
| `make audit` | Run docs-chain, index, directive, feature-map, and boundary gates |
| `make new-intent TITLE="..."` | Scaffold `docs/intent/YYYY-MM-DD-<slug>-intent.md` with YAML front matter |
| `make review-pr` | Run autonomous branch PR review |
| `make release VERSION=vX.Y.Z` | Cut semantic release tag (`scripts/release.sh`) |

## 3. Standalone Project Bootstrapper (`bootstrap.sh` / `scripts/bootstrap.sh`)

- Bootstraps new or existing Python, TypeScript, Go, Rust, or generic repositories with Tiers 1–2 controls by default (`--name`, `--stack`, `--no-git`, `--force`) and opt-in Tier 3 addons via `--with-live-gate` and `--with-eval-integrity`. Includes Mermaid architecture and sequence diagram sections in `docs/templates/spec.template.md` and enables day-1 `require_spec_mermaid` enforcement (`spec_mermaid_since: ""`). Both copies remain byte-identical.

## 4. Enforcement Gates & Hooks

- **Dual-Harness PreToolUse Guard**: `scripts/agent_guard.py` + `sdlc-guard.json` wired into `.claude/settings.json` (Claude Code) and `.gemini/hooks.json` (Antigravity). Enforces explicit staging, `--no-verify` / `-n` blocking, Hard Confirm for Design (`docs/specs/` `draft -> approved`), Hard Confirm for Plan (`docs/plans/` `draft -> approved/in-progress`, fail-closed on cold start with zero YAML plans, shell-write protection across `code_prefixes`), branch-first commits/pushes, merge-commit preservation, protected paths, and screenshot containment.
- **Git Hooks**: `.githooks/pre-commit` (branch check, `check_docs_chain.py --require-plan-for-code --staged`, `make verify` with local `core.hooksPath` verification) and `.githooks/pre-push` (`make eval`); auto-activated in `bootstrap.sh`.
- **Docs & Directives Gates**: `scripts/check_docs_chain.py` (bounded legacy grandfathering via `legacy_max_number`, Hard Confirm for Design, Mermaid architecture diagram and complex-flow `sequenceDiagram` or `N/A` enforcement via `require_spec_mermaid` / `spec_mermaid_since`, branch-delta `--require-plan-for-code`), `scripts/generate_docs_index.py` (`docs/INDEX.md`), `scripts/check_agents_md.py`, `docs/references/lessons.md`, `docs/references/operational-recipes.md`.
- **Configurable Tier 2 Gates**:
  - `scripts/check_feature_map.py` (`sdlc-surface.json` -> `docs/FEATURE-MAP.md`)
  - `scripts/mypy_ratchet.py` (monotonic `file\terror-code` typing ratchet)
  - `scripts/check_affected_tests.py` (Python AST + TypeScript reverse-import affected test discovery)
  - `scripts/check_boundaries.py` (`boundaries.json` Python AST layer ratchet)
- **Opt-In Tier 3 Addons**:
  - `scripts/verify_live_receipt.py` + `docs/templates/live-suites.template.json` + `scripts/audit_live_coverage_template.py` (`schema_version: 2` HMAC/nonce live verification receipt verifier; rejects `--allow-simulated-fallback` / `LIVE_ALLOW_SIMULATED_FALLBACK=1` with exit `2`)
  - `scripts/audit_eval_integrity.py` + `scripts/validate_eval_graders.py` + `evals/manifest.json` (SHA-256 dataset lock, held-out contamination scanner, saturation check, and reference + planted-fault mutant grader meta-validation integrated into `evals/run_evals.py`)
- **Agents & Skills**: `.claude/agents/verifier.md`, `.gemini/agents/{product-owner,architect,engineer,auditor}.md`, `.gemini/skills/{intent-capture,spec-architect,secure-api-design,verifier-loop,adversarial-review,tdd}/` (mirrored at `.agents/skills/`).
