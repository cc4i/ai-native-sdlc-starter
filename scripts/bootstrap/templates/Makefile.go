SDLC_SCRIPTS ?= @SDLC_SCRIPTS_REL@
BOUNDARIES_CFG ?= @BOUNDARIES_CFG_REL@
SURFACE_CFG ?= @SURFACE_CFG_REL@

.PHONY: all help init install-hooks verify verify-fast test lint format eval new-intent audit check-bands doctor update-sdlc clean

all: verify

help:
	@echo "AI-Native SDLC Commands (@STACK@):"
	@echo "  make init          - Initialize project and install Git enforcement hooks"
	@echo "  make install-hooks - Configure .githooks as git core.hooksPath"
	@echo "  make verify        - Run full local verification loop (gates + lint + tests + TODO gate)"
	@echo "  make verify-fast   - Run fast verification loop (staged/affected checks)"
	@echo "  make test          - Run Go test suite (go test ./...)"
	@echo "  make lint          - Run artifact, directive, go vet, and golangci-lint checks"
	@echo "  make format        - Format Go codebase with gofmt"
	@echo "  make eval          - Run continuous AI regression evaluations"
	@echo "  make check-bands   - Check statistical control bands and telemetry thresholds"
	@echo "  make doctor        - Run read-only workspace health diagnostics (supports ARGS='--json --strict')"
	@echo "  make new-intent    - Scaffold new intent (make new-intent TITLE='...')"
	@echo "  make audit         - Run docs chain, directives, boundaries, and feature-map checks"
	@echo "  make update-sdlc   - Safely update managed SDLC files (supports ARGS='--dry-run')"
	@echo "  make clean         - Clean Go test/build caches and coverage outputs"

init: install-hooks
	@echo "✅ AI-Native SDLC project initialized."

install-hooks:
	@bash ./$(SDLC_SCRIPTS)/install-hooks.sh

verify:
	@bash ./$(SDLC_SCRIPTS)/verify.sh

verify-fast:
	@bash ./$(SDLC_SCRIPTS)/verify.sh --fast

test:
	@echo "🧪 Running Go tests..."
	@if [ ! -f "go.mod" ]; then \
		echo "[skip] No go.mod yet"; \
	elif ! command -v go >/dev/null 2>&1; then \
		echo "❌ Error: go.mod exists but 'go' was not found on PATH." >&2; \
		exit 1; \
	else \
		go test ./...; \
	fi
	@echo "✓ All tests green."

lint:
	@bash ./$(SDLC_SCRIPTS)/check-artifacts.sh
	@python3 ./$(SDLC_SCRIPTS)/check_agents_md.py
	@if [ ! -f "go.mod" ]; then \
		echo "[skip] No go.mod yet"; \
	elif ! command -v go >/dev/null 2>&1; then \
		echo "❌ Error: go.mod exists but 'go' was not found on PATH." >&2; \
		exit 1; \
	else \
		go vet ./...; \
		if command -v golangci-lint >/dev/null 2>&1; then \
			golangci-lint run; \
		fi; \
	fi

format:
	@echo "✨ Formatting Go codebase..."
	@if [ -f "go.mod" ] && command -v gofmt >/dev/null 2>&1; then \
		gofmt -w .; \
	else \
		echo "[skip] No go.mod yet or gofmt not found"; \
	fi

eval:
	@python3 ./evals/run_evals.py

check-bands:
	@python3 ./$(SDLC_SCRIPTS)/check-control-bands.py

doctor:
	@python3 ./$(SDLC_SCRIPTS)/sdlc_doctor.py $(ARGS)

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

clean:
	@echo "🧹 Cleaning Go caches and build outputs..."
	@if [ -f "go.mod" ] && command -v go >/dev/null 2>&1; then \
		go clean -cache -testcache; \
	fi
	@rm -rf bin coverage.out coverage.html
