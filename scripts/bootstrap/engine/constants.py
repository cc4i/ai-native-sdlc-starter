"""Shared constants, layout mappings, and runtime version/program resolvers."""

from __future__ import annotations

import os

SDLC_VERSION = "1.1.0"

SUPPORTED_STACKS: tuple[str, ...] = (
    "python",
    "typescript",
    "go",
    "rust",
    "polyglot",
    "generic",
)
DETECTED_STACK_ORDER: tuple[str, ...] = ("python", "typescript", "go", "rust")

ALWAYS_ON_TOOLS: tuple[str, ...] = ("antigravity", "claude")
OPTIONAL_TOOLS: tuple[str, ...] = ("codex", "dsh", "cursor", "copilot")
SUPPORTED_TOOLS: tuple[str, ...] = (*ALWAYS_ON_TOOLS, *OPTIONAL_TOOLS)

ALL_PLUGINS: tuple[str, ...] = (
    "egm",
    "superpowers",
    "modern-web-guidance",
    "chrome-devtools",
)

VALID_COMPONENTS: tuple[str, ...] = ("baseline", "surfaces", "gates", "ci")

CATALOG_SKILLS: frozenset[str] = frozenset(
    {
        "adopt-sdlc",
        "adversarial-review",
        "bug-fix",
        "drift-report",
        "intent-capture",
        "plan-author",
        "pr-review",
        "secure-api-design",
        "spec-architect",
        "tdd",
        "verifier-loop",
    }
)
CATALOG_AGENTS: frozenset[str] = frozenset(
    {"product-owner", "architect", "engineer", "verifier"}
)
RETIRED_SDLC_AGENTS: frozenset[str] = frozenset(
    {
        "code-reviewer",
        "code_reviewer",
        "pr-reviewer",
        "pr_reviewer",
        "reviewer",
        "security-reviewer",
        "security_reviewer",
        "planner",
        "plan-author",
        "spec-writer",
        "spec_writer",
        "spec-architect",
        "qa-engineer",
        "qa_engineer",
        "test-engineer",
        "test_engineer",
        "implementer",
        "docs-auditor",
        "docs_auditor",
        "drift-auditor",
        "drift_auditor",
        "release-manager",
        "release_manager",
    }
)
SDLC_AGENT_HINT_KEYWORDS: tuple[str, ...] = (
    "code review",
    "pr review",
    "pull request",
    "spec review",
    "plan review",
    "implementation plan",
    "sdlc",
    "docs chain",
    "docs-chain",
    "drift report",
    "drift-report",
    "adversarial review",
    "release manager",
    "roadmap",
    "00-roadmap",
    "check_docs_chain",
    "agent_guard",
)
CLAUDE_GUARD_HOOK_CMD = (
    "if [ -f .claude/hooks/guard.py ]; then python3 .claude/hooks/guard.py;"
    " else python3 ../.claude/hooks/guard.py; fi"
)

DEFAULT_CODE_PREFIXES: tuple[str, ...] = (
    "src/",
    "app/",
    "backend/",
    "frontend/",
    "packages/",
    "lib/",
    "cmd/",
    "pkg/",
    "services/",
    ".sdlc/scripts/",
    "scripts/",
    "README.md",
    "AGENTS.md",
)

DISCOVERY_CODE_PREFIX_DIRS: tuple[str, ...] = (
    "src/",
    "app/",
    "backend/",
    "frontend/",
    "admin-frontend/",
    "packages/",
    "lib/",
    "cmd/",
    "pkg/",
    "services/",
    "e2e/",
    "deployment/",
    ".sdlc/scripts/",
    "scripts/",
)
DISCOVERY_CODE_PREFIX_FILES: tuple[str, ...] = ("README.md", "AGENTS.md", "agents.md")

LAYOUT_PATHS: dict[str, dict[str, str]] = {
    "legacy": {
        "scripts_dir": "scripts",
        "guard": "sdlc-guard.json",
        "surface": "sdlc-surface.json",
        "boundaries": "boundaries.json",
        "bands": "bands.yaml",
        "live_suites": "live-suites.json",
        "review": "REVIEW.md",
    },
    "tidy": {
        "scripts_dir": ".sdlc/scripts",
        "guard": ".sdlc/guard.json",
        "surface": ".sdlc/surface.json",
        "boundaries": ".sdlc/boundaries.json",
        "bands": ".sdlc/bands.yaml",
        "live_suites": ".sdlc/live-suites.json",
        "review": "docs/REVIEW.md",
    },
}

LAYOUT_TOKEN_VALUES: dict[str, dict[str, str]] = {
    "legacy": {
        "@SDLC_SCRIPTS_REL@": "scripts",
        "@GUARD_CFG_REL@": "sdlc-guard.json",
        "@SURFACE_CFG_REL@": "sdlc-surface.json",
        "@BOUNDARIES_CFG_REL@": "boundaries.json",
        "@BANDS_CFG_REL@": "bands.yaml",
        "@LIVE_SUITES_CFG_REL@": "live-suites.json",
        "@REVIEW_REL@": "REVIEW.md",
    },
    "tidy": {
        "@SDLC_SCRIPTS_REL@": ".sdlc/scripts",
        "@GUARD_CFG_REL@": ".sdlc/guard.json",
        "@SURFACE_CFG_REL@": ".sdlc/surface.json",
        "@BOUNDARIES_CFG_REL@": ".sdlc/boundaries.json",
        "@BANDS_CFG_REL@": ".sdlc/bands.yaml",
        "@LIVE_SUITES_CFG_REL@": ".sdlc/live-suites.json",
        "@REVIEW_REL@": "docs/REVIEW.md",
    },
}

CORPUS_KEYS: dict[str, str] = {
    "REVIEW.md": "@REVIEW@",
    "docs/REVIEW.md": "@REVIEW@",
    "sdlc-guard.json": "@GUARD@",
    ".sdlc/guard.json": "@GUARD@",
    "sdlc-surface.json": "@SURFACE@",
    ".sdlc/surface.json": "@SURFACE@",
    "boundaries.json": "@BOUNDARIES@",
    ".sdlc/boundaries.json": "@BOUNDARIES@",
    "bands.yaml": "@BANDS@",
    ".sdlc/bands.yaml": "@BANDS@",
    "live-suites.json": "@LIVE@",
    ".sdlc/live-suites.json": "@LIVE@",
}

USER_OWNED_SET: frozenset[str] = frozenset(
    {
        "README.md",
        "Makefile",
        "AGENTS.md",
        "CLAUDE.md",
        "DSH.md",
        ".github/dependabot.yml",
        ".gitignore",
        ".editorconfig",
        ".claude/settings.json",
        ".agents/hooks.json",
        "docs/REVIEW.md",
        "REVIEW.md",
        "docs/plans/00-ROADMAP.md",
        "docs/FEATURE-MAP.md",
        "docs/references/lessons.md",
        "docs/references/operational-recipes.md",
        ".sdlc/guard.json",
        "sdlc-guard.json",
        ".sdlc/surface.json",
        "sdlc-surface.json",
        ".sdlc/boundaries.json",
        "boundaries.json",
        ".sdlc/bands.yaml",
        "bands.yaml",
        ".sdlc/live-suites.json",
        "live-suites.json",
    }
)

JSON_CONFIG_SET: frozenset[str] = frozenset(
    {
        ".sdlc/guard.json",
        "sdlc-guard.json",
        ".sdlc/surface.json",
        "sdlc-surface.json",
        ".sdlc/boundaries.json",
        "boundaries.json",
        ".sdlc/live-suites.json",
        "live-suites.json",
    }
)

PRISTINE_UPGRADE: frozenset[str] = frozenset(
    {
        "AGENTS.md",
        "CLAUDE.md",
        "DSH.md",
        "README.md",
        "Makefile",
        ".gitignore",
        ".editorconfig",
        ".claude/settings.json",
        ".agents/hooks.json",
    }
)

LEGACY_RULE_FILES: tuple[str, ...] = (
    "GEMINI.md",
    "CODEX.md",
    ".cursorrules",
    ".cursor/rules/sdlc.mdc",
    ".github/copilot-instructions.md",
    ".gemini/hooks.json",
    "hooks.json",
)

LEGACY_PATHS: tuple[str, ...] = (
    ".gemini",
    "GEMINI.md",
    "CODEX.md",
    ".cursorrules",
    ".cursor/rules/sdlc.mdc",
    ".github/copilot-instructions.md",
    "hooks.json",
    ".claude/commands",
)

LEGACY_WORKFLOWS: tuple[str, ...] = (
    ".github/workflows/artifact-integrity.yml",
    ".github/workflows/ai-evals.yml",
    ".github/workflows/ai-pr-review.yml",
)

MANAGED_COMMANDS: frozenset[str] = frozenset(
    {
        "grill-me.md",
        "new-intent.md",
        "spec-architect.md",
        "verify.md",
        "review-pr.md",
        "drift-report.md",
    }
)

MANAGED_LEGACY_AGENTS: frozenset[str] = frozenset(
    {
        ".gemini/agents/product-owner.md",
        ".gemini/agents/architect.md",
        ".gemini/agents/engineer.md",
        ".gemini/agents/auditor.md",
        ".claude/agents/verifier.md",
    }
)

SDLC_SCRIPT_NAMES: tuple[str, ...] = (
    "agent_guard.py",
    "agent_surfaces.py",
    "audit_eval_integrity.py",
    "audit_live_coverage_template.py",
    "check-artifacts.sh",
    "check-control-bands.py",
    "check_affected_tests.py",
    "check_agents_md.py",
    "check_boundaries.py",
    "check_docs_chain.py",
    "check_feature_map.py",
    "check_todos.py",
    "generate_docs_index.py",
    "install-hooks.sh",
    "mypy_ratchet.py",
    "new-intent.sh",
    "sdlc_doctor.py",
    "update-sdlc.sh",
    "validate_eval_graders.py",
    "verify.sh",
    "verify_live_receipt.py",
)

LAYOUT_CONFIG_MOVES: tuple[tuple[str, str], ...] = (
    ("sdlc-guard.json", ".sdlc/guard.json"),
    ("sdlc-surface.json", ".sdlc/surface.json"),
    ("boundaries.json", ".sdlc/boundaries.json"),
    ("bands.yaml", ".sdlc/bands.yaml"),
    ("live-suites.json", ".sdlc/live-suites.json"),
    ("REVIEW.md", "docs/REVIEW.md"),
)

TEXT_REWRITES: dict[str, tuple[tuple[str, str], ...]] = {
    "docs/references/lessons.md": (
        (
            "Root agent directives (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`, `CODEX.md`) stay concise and navigable.",
            "Root agent directives (`AGENTS.md` plus the thin `CLAUDE.md` and `DSH.md` adapters) stay concise and navigable.",
        ),
        (
            "| Skill under `.gemini/skills/` + `.agents/skills/` paired with a regression test |",
            "| Skill under `.agents/skills/` paired with a regression test |",
        ),
    ),
    "docs/FEATURE-MAP.md": (
        (
            "(`.claude/settings.json` & `.gemini/hooks.json`).",
            "(`.claude/settings.json` & `.agents/hooks.json`).",
        ),
    ),
}

DIRECTIVE_AND_LIVING_DOCS: tuple[str, ...] = (
    "AGENTS.md",
    "CLAUDE.md",
    "DSH.md",
    "README.md",
    "docs/FEATURE-MAP.md",
    "docs/REVIEW.md",
    "REVIEW.md",
    "docs/plans/00-ROADMAP.md",
    "docs/references/lessons.md",
    "docs/references/operational-recipes.md",
)

FOREIGN_SDLC_SCRIPTS: tuple[str, ...] = (
    "check_docs_chain.py",
    "check_agents_md.py",
    "generate_docs_index.py",
)

BROWNFIELD_MANIFESTS: tuple[str, ...] = (
    "package.json",
    "tsconfig.json",
    "pyproject.toml",
    "requirements.txt",
    "Pipfile",
    "go.mod",
    "Cargo.toml",
)

BROWNFIELD_DIRS: tuple[str, ...] = (
    "src",
    "app",
    "backend",
    "frontend",
    "packages",
    "lib",
    ".github/workflows",
)
BROWNFIELD_FILES: tuple[str, ...] = ("Makefile",)

EMBED_COMPONENT: dict[str, str] = {
    # baseline (17)
    "intent-template": "baseline",
    "spec-template": "baseline",
    "plan-template": "baseline",
    "review-template": "baseline",
    "incident-intent-template": "baseline",
    "plans-readme": "baseline",
    "lessons": "baseline",
    "operational-recipes": "baseline",
    "companion-plugins": "baseline",
    "intent-readme": "baseline",
    "specs-readme": "baseline",
    "roadmap": "baseline",
    "feature-map": "baseline",
    "review-md": "baseline",
    "gitignore": "baseline",
    "editorconfig": "baseline",
    "readme": "baseline",
    # surfaces (23)
    "skill-adversarial-review": "surfaces",
    "skill-adopt-sdlc": "surfaces",
    "skill-bug-fix": "surfaces",
    "skill-drift-report": "surfaces",
    "skill-intent-capture": "surfaces",
    "skill-plan-author": "surfaces",
    "skill-pr-review": "surfaces",
    "skill-secure-api-design": "surfaces",
    "skill-secure-api-design-checklist": "surfaces",
    "skill-spec-architect": "surfaces",
    "skill-tdd": "surfaces",
    "skill-tdd-mocking": "surfaces",
    "skill-tdd-tests": "surfaces",
    "skill-verifier-loop": "surfaces",
    "agent-architect": "surfaces",
    "agent-engineer": "surfaces",
    "agent-product-owner": "surfaces",
    "agent-verifier": "surfaces",
    "claude-settings": "surfaces",
    "agents-hooks": "surfaces",
    "agents-md": "surfaces",
    "claude-md": "surfaces",
    "dsh-md": "surfaces",
    # gates (43)
    "agent-guard": "gates",
    "check-docs-chain": "gates",
    "generate-docs-index": "gates",
    "check-agents-md": "gates",
    "agent-surfaces": "gates",
    "check-feature-map": "gates",
    "mypy-ratchet": "gates",
    "check-affected-tests": "gates",
    "check-boundaries": "gates",
    "check-todos": "gates",
    "sdlc-doctor": "gates",
    "new-intent": "gates",
    "check-artifacts": "gates",
    "update-sdlc": "gates",
    "install-hooks": "gates",
    "check-control-bands": "gates",
    "surface-json": "gates",
    "boundaries-json": "gates",
    "bands-yaml": "gates",
    "verify-python": "gates",
    "verify-typescript": "gates",
    "verify-go": "gates",
    "verify-rust": "gates",
    "verify-generic": "gates",
    "verify-polyglot": "gates",
    "pre-commit": "gates",
    "pre-push": "gates",
    "evals-readme": "gates",
    "eval-config": "gates",
    "run-evals": "gates",
    "verify-live-receipt": "gates",
    "audit-live-coverage": "gates",
    "live-suites-template": "gates",
    "live-suites-json": "gates",
    "audit-eval-integrity": "gates",
    "validate-eval-graders": "gates",
    "eval-manifest": "gates",
    "makefile-python": "gates",
    "makefile-typescript": "gates",
    "makefile-go": "gates",
    "makefile-rust": "gates",
    "makefile-generic": "gates",
    "makefile-polyglot": "gates",
    # ci (7)
    "dependabot": "ci",
    "sdlc-ci-python": "ci",
    "sdlc-ci-typescript": "ci",
    "sdlc-ci-go": "ci",
    "sdlc-ci-rust": "ci",
    "sdlc-ci-generic": "ci",
    "sdlc-ci-polyglot": "ci",
}


def resolve_bootstrap_version() -> str:
    """Return runtime SDLC bootstrap version, honoring SDLC_BOOTSTRAP_VERSION."""
    env_ver = os.environ.get("SDLC_BOOTSTRAP_VERSION", "").strip()
    return env_ver or SDLC_VERSION


def resolve_bootstrap_prog() -> str:
    """Return bootstrap program name for usage/hints, honoring SDLC_BOOTSTRAP_PROG."""
    env_prog = os.environ.get("SDLC_BOOTSTRAP_PROG", "").strip()
    return env_prog or "bootstrap.sh"
