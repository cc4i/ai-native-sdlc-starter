.DEFAULT_GOAL := help

# Enforce project-local UV cache to avoid touching external environment or ~/.cache
export UV_CACHE_DIR ?= $(CURDIR)/.uv_cache

.PHONY: default all help init install-hooks verify verify-fast build-bootstrap test lint typecheck eval check-bands format doctor new-intent drift review-pr release release-push release-remote audit clean

default: help

all: verify

help:
	@echo "AI-Native SDLC Lifecycle Commands:"
	@echo "  make help           - Display this command reference"
	@echo "  make init           - Initialize a fresh project environment & install git hooks"
	@echo "  make install-hooks  - Configure .githooks as git core.hooksPath"
	@echo "  make verify         - Run full local feedback verification (test + lint + artifacts)"
	@echo "  make verify-fast    - Run verification without the bootstrap E2E suite (pre-commit)"
	@echo "  make build-bootstrap - Regenerate bootstrap.sh from scripts/bootstrap/ and packed sources"
	@echo "  make test           - Run unit & integration test suite"
	@echo "  make lint           - Run syntax & code style linters"
	@echo "  make typecheck      - Run mypy static type ratchet against src and scripts"
	@echo "  make eval           - Run continuous AI regression evaluation suite"
	@echo "  make check-bands    - Evaluate Stage 6 statistical control bands (bands.yaml)"
	@echo "  make format         - Format codebase according to project standards"
	@echo "  make doctor         - Run read-only workspace health diagnostics (supports ARGS='--json --strict')"
	@echo "  make new-intent     - Scaffold a new Stage 1 intent artifact (Usage: make new-intent TITLE='...')"
	@echo "  make drift          - Run deterministic Stage 6 spec-vs-code drift audit"
	@echo "  make review-pr      - Run AI code review on current branch diff against main"
	@echo "  make release        - Cut and tag a new release locally (Usage: make release VERSION=v1.X.X)"
	@echo "  make release-push   - Cut, tag, and push release tag (Usage: make release-push VERSION=v1.X.X)"
	@echo "  make release-remote - Trigger GitHub Actions release workflow (Usage: make release-remote VERSION=v1.X.X)"
	@echo "  make audit          - Check artifact chain linkages and anti-shortcuts"
	@echo "  make clean          - Remove temporary build, test, lint, and type caches (preserves .venv)"

init: install-hooks
	@echo "🚀 Initializing AI-Native SDLC project repository..."
	@mkdir -p docs/intent docs/specs docs/plans docs/reviews docs/templates evals .agents/skills .agents/agents scripts .githooks
	@chmod +x scripts/*.sh evals/*.py .githooks/* 2>/dev/null || true
	@echo "✅ Initialization complete. Review AGENTS.md (rules), then run python3 scripts/agent_surfaces.py sync."

install-hooks:
	@bash ./scripts/install-hooks.sh

verify:
	@bash ./scripts/verify.sh

verify-fast:
	@bash ./scripts/verify.sh --fast

build-bootstrap:
	@python3 ./scripts/build_bootstrap.py build

test:
	@echo "🧪 Running tests..."
	@if command -v uv >/dev/null 2>&1; then \
		uv run pytest tests/ -n auto --dist load -v; \
	else \
		python3 -m unittest discover tests -v; \
	fi
	@echo "✓ All tests green."

lint:
	@echo "🧹 Running linter..."
	@if command -v uv >/dev/null 2>&1; then \
		uv run ruff check .; \
	fi
	@bash ./scripts/check-artifacts.sh
	@echo "✓ Lint passed."

typecheck:
	@echo "🔎 Running mypy ratchet against src and scripts..."
	@if [ ! -f "mypy-baseline.json" ]; then \
		echo "❌ Error: mypy-baseline.json missing at repository root." >&2; \
		exit 1; \
	fi
	@MYPY_RC=0; \
	if command -v uv >/dev/null 2>&1; then \
		MYPY_OUT="$$(uv run mypy src scripts 2>&1)" || MYPY_RC=$$?; \
	elif [ -x ".venv/bin/mypy" ]; then \
		MYPY_OUT="$$(.venv/bin/mypy src scripts 2>&1)" || MYPY_RC=$$?; \
	elif command -v mypy >/dev/null 2>&1; then \
		MYPY_OUT="$$(mypy src scripts 2>&1)" || MYPY_RC=$$?; \
	else \
		echo "❌ Error: mypy missing (run 'uv sync --dev')." >&2; \
		exit 1; \
	fi; \
	if [ "$$MYPY_RC" -ge 2 ]; then \
		printf '%s\n' "$$MYPY_OUT"; \
		exit "$$MYPY_RC"; \
	fi; \
	printf '%s\n' "$$MYPY_OUT" | python3 ./scripts/mypy_ratchet.py --baseline mypy-baseline.json

doctor:
	@python3 ./scripts/sdlc_doctor.py $(ARGS)

eval:
	@python3 ./evals/run_evals.py

check-bands:
	@PYTHONPATH="$${PYTHONPATH:+$${PYTHONPATH}:}src" python3 ./scripts/check-control-bands.py

format:
	@echo "✨ Formatting codebase..."
	@if command -v uv >/dev/null 2>&1; then \
		uv run ruff format .; \
	fi
	@echo "✓ Formatting complete."

new-intent:
	@if [ -z "$(TITLE)" ]; then \
		echo "Usage: make new-intent TITLE='Feature Name'"; \
		exit 1; \
	fi
	@bash ./scripts/new-intent.sh "$(TITLE)"

drift:
	@PYTHONPATH="$${PYTHONPATH:+$${PYTHONPATH}:}src" python3 -m ai_sdlc.cli drift

review-pr:
	@PYTHONPATH="$${PYTHONPATH:+$${PYTHONPATH}:}src" python3 -m ai_sdlc.cli review-pr --base origin/main

release:
	@if [ -z "$(VERSION)" ]; then \
		echo "Usage: make release VERSION=v1.X.X"; \
		exit 1; \
	fi
	@bash ./scripts/release.sh "$(VERSION)"

release-push:
	@if [ -z "$(VERSION)" ]; then \
		echo "Usage: make release-push VERSION=v1.X.X"; \
		exit 1; \
	fi
	@bash ./scripts/release.sh "$(VERSION)" --push

release-remote:
	@if [ -z "$(VERSION)" ]; then \
		echo "Usage: make release-remote VERSION=v1.X.X"; \
		exit 1; \
	fi
	@echo "🚀 Triggering remote GitHub Release workflow for $(VERSION)..."
	@gh workflow run release.yml -f tag="$(VERSION)"
	@echo "✓ Workflow triggered. Track status with: gh run list --workflow=release.yml"

audit:
	@bash ./scripts/check-artifacts.sh
	@python3 ./scripts/check_agents_md.py
	@if [ -f ./scripts/check_boundaries.py ] && [ -f ./boundaries.json ]; then python3 ./scripts/check_boundaries.py --check; fi
	@if [ -f ./scripts/check_feature_map.py ] && [ -f ./sdlc-surface.json ] && [ -f ./docs/FEATURE-MAP.md ]; then python3 ./scripts/check_feature_map.py; fi

clean:
	@echo "🧹 Cleaning temporary build, test, lint, and type caches..."
	@rm -rf .pytest_cache .mypy_cache .ruff_cache .uv_cache .coverage htmlcov build dist *.egg-info
	@find . -path './.venv' -prune -o -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
	@find . -path './.venv' -prune -o -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete 2>/dev/null || true
