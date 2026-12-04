# AI-Native SDLC Starter Feature Map

**Verified against `bcc931c` (2026-12-04).**

Current user-facing and developer-facing surface of `project-start`. `scripts/check_feature_map.py` enforces that branches modifying surface paths defined in `sdlc-surface.json` update this file (or supply a `Feature-map: none - <reason>` git commit trailer).

---

## 1. CLI Commands & Review Engine

- `ai-sdlc` (`src/cli.py`):
  - `review <path> [--spec <spec>] [--output <report>]`: Run deterministic security + AST review of a file or diff via `ReviewAgent` (`src/agent/review_agent.py`).
  - `review-pr --base <ref> [--spec <spec>] [--semantic | --provider <gemini|claude|openai|auto> | --use-gemini] [--strict-semantic-consider]`: Run diff-aware review (deterministic by default) (`src/tools/diff_parser.py`, `src/tools/secret_scanner.py`, `src/tools/ast_checker.py`, Gherkin-scoped `src/tools/spec_matcher.py`, claim-minimal semantic review via `src/agent/semantic_reviewer.py` / `src/agent/gemini_reviewer.py` publishing `"Consider"` as advisory by default unless `--strict-semantic-consider` is passed, and GitHub publishing via `src/tools/github_publisher.py`).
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
| `make review-pr` | Run deterministic secret + AST review of the branch diff (`src.cli review-pr --base origin/main`) |
| `make release VERSION=vX.Y.Z` | Cut semantic release tag (`scripts/release.sh`) |
| `make release-push VERSION=vX.Y.Z` | Cut and push the release tag (`scripts/release.sh --push`) |
| `make release-remote VERSION=vX.Y.Z` | Trigger the remote GitHub `release.yml` workflow |

## 3. Standalone Project Bootstrapper (`bootstrap.sh` / `scripts/bootstrap.sh`)

- Bootstraps new or existing Python, TypeScript, Go, Rust, or generic repositories with a tidy `.sdlc/` layout (visible root files `README.md`, `Makefile`, `AGENTS.md`, `CLAUDE.md`, `docs/REVIEW.md`, empty root `scripts/`), unified agent surfaces (canonical `.agents/skills/` (9 skills), `.agents/agents/` (4 subagents), `.agents/hooks.json`, `.claude/skills` + `.claude/agents` symlinks, generated `.codex/agents/` and `.github/agents/` adapters via `agent_surfaces.py sync`), a numbered setup wizard (Enter accepts defaults, a row number changes one option, `c` changes all; `--yes`/`CI`/no TTY skip prompts), Tiers 1-2 controls by default (`--name`, `--stack`, `--tools=<codex,dsh,cursor,copilot|all>`, `--install-plugins=<egm,superpowers,modern-web-guidance,chrome-devtools|all>`, `--yes`, `--no-git`, `--force`), opt-in Tier 3 addons (`--with-live-gate`, `--with-eval-integrity`), Optional Companion Plugins registry (`docs/references/companion-plugins.md`) and reminders, EGM 3-layer templates/skills (`drift-report`, `/drift-report`, Recipe 4 with bounded EGM convergence rules, `Alternatives Considered` & `Risks, Failure Modes & Mitigations`, `Create | Modify | Delete` + Zero-Decision plans, bounded `max 2` pass `adversarial-review` / `verifier`, day-1 `spec_alternatives_since: ""` and `enforce_plan_file_boundary: false`), V5/V6 gate scripts, and safe non-destructive 3-phase upgrades (`--update`, `--dry-run` with virtual path-map parity, `--interactive`, `--force` managed-only, `--keep-layout`, `scripts/update-sdlc.sh` / bootstrapped `make update-sdlc`, `.sdlc/manifest.json`, idempotent `.sdlc/.backup/<timestamp>/` + `upstream/` snapshots, pre-manifest untouched optional-tool pruning, syntax-verified depth/path/surface migration and tidy self-healing for customized scripts, hooks, workflows, evals, `.gitignore`, and configs, structural `evals/manifest.json` lock matching, pre-YAML `legacy_max_number` auto-detection, non-destructive `core.hooksPath`, and strict second-run idempotency). Both copies remain byte-identical.

## 4. Enforcement Gates & Hooks

- **Dual-Harness PreToolUse Guard**: `scripts/agent_guard.py` + `sdlc-guard.json` (`.sdlc/guard.json` in tidy repos) wired into `.claude/settings.json` (Claude Code) and `.agents/hooks.json` (Antigravity). Enforces explicit staging, `--no-verify` / `-n` blocking, Hard Confirm for Design (`docs/specs/` `draft -> approved`), Hard Confirm for Plan (`docs/plans/` `draft -> approved/in-progress` plus branch-shipped follow-up fix support verified via `merge-base` non-ancestry proof, fail-closed on cold start/main/historical plans, shell-write protection across `code_prefixes`), optional `## 2. File Change Map` write boundary allowlist (`enforce_plan_file_boundary`, `false` by default per A5), branch-first commits/pushes, merge-commit preservation, protected paths, and screenshot containment, with dual-layout `.sdlc/` -> root config & `.sdlc/scripts/` -> `scripts/` resolution.
- **Git Hooks**: `.githooks/pre-commit` (branch check, `check_docs_chain.py --require-plan-for-code --staged`, `make verify` with local `core.hooksPath` verification) and `.githooks/pre-push` (`make eval`); resolves both `.sdlc/scripts/` and `scripts/` cleanly.
- **Docs & Directives Gates**: `scripts/check_docs_chain.py` (dual-layout guard lookup, bounded legacy grandfathering via `legacy_max_number`, Hard Confirm for Design, Mermaid architecture diagram and complex-flow `sequenceDiagram` or `N/A` enforcement via `require_spec_mermaid` / `spec_mermaid_since`, non-empty `Alternatives Considered` enforcement via `require_spec_alternatives` / `spec_alternatives_since`, review reports in `docs/reviews/` validated and indexed, scoped citation checks excluding tests/`docs/reviews/`, branch-delta & `--staged` branch-shipped `--require-plan-for-code`), `scripts/generate_docs_index.py` (`docs/INDEX.md`), `scripts/check_agents_md.py`, `scripts/agent_surfaces.py` (`sync` symlinks/adapters; `check` rules 1-8: retired surfaces, symlinks, skill/subagent front matter, adapter drift, guard wiring, SDLC Trigger Matrix coverage, legacy-token scan), `docs/specs/README.md` (Rule 6 bounded `adversarial-review`, Rule 7 Optional Companion Plugins Convention, Rule 8 Alternatives Considered & Risk Accountability), `docs/plans/README.md` (Rule 8 bounded `adversarial-review`/`verifier`, Rule 10 File Change Map Scope & Zero-Decision Rule), `docs/references/lessons.md`, `docs/references/operational-recipes.md` (including Recipe 4 active EGM test-drive walkthrough and caller convergence bounds in `project-start`), `docs/references/companion-plugins.md` (EGM active in `project-start` for SDLC testing; `superpowers`, `modern-web-guidance`, `chrome-devtools` registered with verified tags and telemetry opt-outs).
- **Configurable Tier 2 Gates** (dual-layout `.sdlc/` -> root config fallback):
  - `scripts/check_feature_map.py` (`.sdlc/surface.json` / `sdlc-surface.json` -> `docs/FEATURE-MAP.md`)
  - `scripts/mypy_ratchet.py` (monotonic `file\terror-code` typing ratchet)
  - `scripts/check_affected_tests.py` (Python AST + TypeScript reverse-import affected test discovery)
  - `scripts/check_boundaries.py` (`.sdlc/boundaries.json` / `boundaries.json` Python AST layer ratchet)
- **Opt-In Tier 3 Addons** (dual-layout `.sdlc/` -> root fallback):
  - `scripts/verify_live_receipt.py` + `docs/templates/live-suites.template.json` + `scripts/audit_live_coverage_template.py` (`schema_version: 2` HMAC/nonce live verification receipt verifier; rejects `--allow-simulated-fallback` / `LIVE_ALLOW_SIMULATED_FALLBACK=1` with exit `2`)
  - `scripts/audit_eval_integrity.py` + `scripts/validate_eval_graders.py` + `evals/manifest.json` (SHA-256 dataset lock, held-out contamination scanner, saturation check, and reference + planted-fault mutant grader meta-validation integrated into `evals/run_evals.py`)
- **Safe Updater Wrapper**: `scripts/update-sdlc.sh` (`.sdlc/scripts/update-sdlc.sh` in tidy repos) wrapping `bootstrap.sh --update` (forwarding `--dry-run`, `--interactive`, `--force`, `--tools=*`, `--install-plugins=*`, `--with-live-gate`, `--with-eval-integrity`, `--stack=*`, `--name=*`, `--yes`, `--keep-layout`).
- **Agents & Skills**: `AGENTS.md` (SDLC Trigger Matrix, Tool Support Matrix, Companion Plugin Overlay), `.agents/agents/{product-owner,architect,engineer,verifier}.md`, `.agents/skills/{intent-capture,spec-architect,plan-author,adversarial-review,secure-api-design,tdd,verifier-loop,pr-review,drift-report}/`, thin `CLAUDE.md` (`@AGENTS.md`) and `DSH.md` adapters.
