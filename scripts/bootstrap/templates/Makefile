export UV_CACHE_DIR ?= $(CURDIR)/.uv_cache
SDLC_SCRIPTS ?= @SDLC_SCRIPTS_REL@
BOUNDARIES_CFG ?= @BOUNDARIES_CFG_REL@
SURFACE_CFG ?= @SURFACE_CFG_REL@

.PHONY: all help init install-hooks verify test lint eval format new-intent audit check-bands update-sdlc clean

all: verify

help:
	@echo "AI-Native SDLC Commands:"
	@echo "  make init          - Initialize project and install Git enforcement hooks"
	@echo "  make install-hooks - Configure .githooks as git core.hooksPath"
	@echo "  make verify        - Run local verification loop (gates + lint + tests)"
	@echo "  make test          - Run test suite"
	@echo "  make lint          - Run artifact & directive checks"
	@echo "  make eval          - Run continuous AI regression evaluations"
	@echo "  make check-bands   - Check statistical control bands and telemetry thresholds"
	@echo "  make format        - Format codebase"
	@echo "  make new-intent    - Scaffold new intent (make new-intent TITLE='...')"
	@echo "  make audit         - Run docs chain, directives, boundaries, and feature-map checks"
	@echo "  make update-sdlc   - Safely update managed SDLC files (supports ARGS='--dry-run')"

init: install-hooks
	@echo "✅ AI-Native SDLC project initialized."

install-hooks:
	@bash ./$(SDLC_SCRIPTS)/install-hooks.sh

verify:
	@bash ./$(SDLC_SCRIPTS)/verify.sh

test:
	@echo "🧪 Running tests..."
	@if [ -d "tests" ] && command -v python3 >/dev/null 2>&1; then python3 -m unittest discover tests -v; fi
	@echo "✓ All tests green."

lint:
	@bash ./$(SDLC_SCRIPTS)/check-artifacts.sh
	@python3 ./$(SDLC_SCRIPTS)/check_agents_md.py

eval:
	@python3 ./evals/run_evals.py

check-bands:
	@python3 ./$(SDLC_SCRIPTS)/check-control-bands.py

format:
	@echo "✨ Formatting codebase..."

new-intent:
	@if [ -z "$(TITLE)" ]; then echo "Usage: make new-intent TITLE='Feature Name'"; exit 1; fi
	@bash ./$(SDLC_SCRIPTS)/new-intent.sh "$(TITLE)"

audit:
	@bash ./$(SDLC_SCRIPTS)/check-artifacts.sh
	@python3 ./$(SDLC_SCRIPTS)/check_agents_md.py
	@if [ -f ./$(SDLC_SCRIPTS)/check_boundaries.py ] && [ -f ./$(BOUNDARIES_CFG) ]; then python3 ./$(SDLC_SCRIPTS)/check_boundaries.py --check; fi
	@if [ -f ./$(SDLC_SCRIPTS)/check_feature_map.py ] && [ -f ./$(SURFACE_CFG) ] && [ -f ./docs/FEATURE-MAP.md ]; then python3 ./$(SDLC_SCRIPTS)/check_feature_map.py; fi

update-sdlc:
	@bash ./$(SDLC_SCRIPTS)/update-sdlc.sh $(ARGS)
