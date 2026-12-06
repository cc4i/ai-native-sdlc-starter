---
slug: installable-review-engine
kind: spec
status: approved
approved_by: Maintainer
approved_on: 2026-12-05
date: 2026-12-05
owner: architect
parent: docs/intent/2026-12-05-installable-review-engine-intent.md
---

# Specification: Installable Review Engine & Hardened Release/CI Pipeline

## 1. Overview & Goals

Phase 5 converts the `ai-native-sdlc` codebase from an unbuilt `src.*` checkout script collection into an installable `hatchling` Python package (`ai_sdlc`) with a single authoritative release version (`1.1.0`), hunk-scoped deterministic security/AST scanning across changed repository files, a unified semantic reviewer hierarchy (supporting Gemini, Claude, OpenAI, and optional local Ollama) with diff chunking and explicit error-exit control, diff-wide specification compliance checks, and automated multi-provider CI PR reviews with head-commit anchoring and superseded bot review dismissal.

### 1.1 Empirical Premise Verification (`feat/stack-native-scaffolds-and-dx` @ `b3568f6`)

Every scope item was verified directly against `b3568f6` before locking contracts:

| Scope | Verified State on `b3568f6` | Concrete Findings & Design Impact |
| :--- | :--- | :--- |
| **(a) `hatchling` & `src/ai_sdlc/`** | Verified gap; callers audited | `pyproject.toml` lacks `[build-system]`, binds `ai-sdlc = "src.cli:main"`, and sets `mypy_path = "."`; `uv.lock` and `.venv` lack `hatchling`. `mypy_path = ["src", "."]` with `explicit_package_bases = true` is required so `src/ai_sdlc/...` resolves as `ai_sdlc.*` rather than colliding as both `src.ai_sdlc.*` and `ai_sdlc.*`, while `"."` preserves `scripts.*`. `scripts/check_boundaries.py` resolves `from ..cli import x` inside `src/ai_sdlc/tools/` to `src.ai_sdlc.cli`, so `boundaries.json` must forbid both `ai_sdlc.<layer>` and `src.ai_sdlc.<layer>`. Bare-Python CI entrypoints (`evals/run_evals.py`, `scripts/check-control-bands.py`) lack an editable install in non-`uv` steps and must prepend `REPO_ROOT / "src"` to `sys.path`. Clean cutover chosen (zero `src/` compatibility shims). |
| **(b) Version SSOT & `release.sh`** | Verified 3-way drift & script bugs | Three incompatible versions exist: `pyproject.toml` (`1.1.0`), `src/__init__.py` (`1.0.0`), and `scripts/bootstrap/template.sh` / `bootstrap.sh` (`BOOTSTRAP_VERSION="2.0.0"`), plus `.github/workflows/release.yml` default (`v1.1.0`). `scripts/release.sh` ignores untracked files (`git diff` only), assumes `$1` is always `<version>` (breaking on `./scripts/release.sh --dry-run v1.1.0`), uses `git rev-parse "$VERSION"` instead of `refs/tags/${VERSION}`, and omits SSOT parity, `build_bootstrap.py --check`, and `SHA256SUMS`. `tests/unit/test_release_script.py` forbids `git commit` inside `release.sh` and tests `--dry-run` cleanly against the real repo; `tests/integration/test_bootstrap_e2e.py:456` asserts JSON key `"bootstrap_version" == "2.0.0"`; `scripts/update-sdlc.sh` parses `SHA256SUMS` expecting `^[0-9A-Fa-f]{64}[[:space:]]+\*?bootstrap\.sh$`. |
| **(c) Hunk scanning & expanded rules** | Verified gap; 0 baseline FPs | `src/cli.py` `review-pr` filters diff paths to `src/` + `.py/.ts/.js/.go` (excluding `tests/` and non-code files) and reads full files on disk. Scanning all repo Python files (`src/`, `scripts/`, `tests/`) against proposed `AST-005..AST-008` and `SEC-005..SEC-010` yields 0 matches, while `tests/` and `docs/` contain intentional mock keys/examples that would fail `review-pr` unless `tests/` and `docs/` are excluded by default in diff mode. `bootstrap.sh` (`RELEASE_CORPUS_B64`), `scripts/bootstrap/corpus.json`, `uv.lock`, and `evals/manifest.json` (`sha256` digests) contain high-entropy blocks requiring path/format exclusions for `SEC-011`. Existing `src/tools/ast_checker.py` owns `AST-000` (`SyntaxError`), `AST-001` (`eval`), `AST-002` (`exec`), `AST-003` (`subprocess shell=True`), and `AST-004` (`except: pass`). |
| **(d) Unified Semantic Reviewer & Models** | Verified `mypy` errors & stale defaults | `GeminiReviewer` does not subclass `BaseSemanticReviewer`, producing 7 of the 15 baseline `uv run mypy src scripts` errors (`6` in `semantic_reviewer.py`, `1` in `review_agent.py`), duplicating prompt/JSON parsing, and isolating `_redact_error`. `DEFAULT_GEMINI_MODEL` is `gemini-3.7-flash`; `DEFAULT_CLAUDE_MODEL` pins a deprecated Claude 3.7 Sonnet snapshot; `DEFAULT_OPENAI_MODEL` pins a legacy OpenAI 4o snapshot; Ollama support, diff chunking, and `--fail-on-semantic-error` do not exist. `tests/unit/test_semantic_reviewer.py:155` requires `get_semantic_reviewer("auto")` with empty env to return `None`, and existing provider precedence is `ANTHROPIC -> OPENAI -> GEMINI`. |
| **(e) Diff-wide Spec & CI `ai-review`** | Verified fragmentation & SHA trap | `ReviewAgent.review_files` invokes `SpecComplianceTool.scan` inside a per-file loop. `.github/workflows/ci.yml` `ai-review` hardcodes `--use-gemini`, passes no `--spec` or `--commit-id` (whereas PR `$GITHUB_SHA` is the synthetic merge commit rather than `github.event.pull_request.head.sha`), runs a separate `actions/github-script@v9` review publisher step (`tests/unit/test_workflows.py:135-150`), and never dismisses/outdates superseded bot reviews. `github_publisher.py` currently emits `"event": "COMMENT"`, `# PR Review Audit Report`, and `### 🚨 Blocker:` headers asserted by `tests/unit/test_github_publisher.py` and `tests/integration/test_pr_review.py`. |

### 1.2 In Scope

- **(a)** Build-system declaration (`hatchling`), package relocation from `src/{agent,models,tools,cli.py}` to `src/ai_sdlc/`, updated `ai-sdlc` CLI target (`ai_sdlc.cli:main`), `mypy_path = ["src", "."]`, `uv.lock` regeneration, complete caller/config/test/doc cutover, and `boundaries.json` + `sdlc-surface.json` + `mypy-baseline.json` updates.
- **(b)** Single version Source of Truth (`1.1.0`) across `pyproject.toml`, `ai_sdlc.__version__`, `scripts/bootstrap/template.sh` (`SDLC_VERSION`), and `bootstrap.sh`; hardened two-mode `scripts/release.sh` (`--sync-version` prep mode + strict tag-cut mode with `--dry-run`, `--skip-verify`, clean untracked tree check, SSOT parity, `build_bootstrap.py --check`, `dist/SHA256SUMS` verification, `mktemp -d` + `trap` cleanup, and annotated tag verification); aligned `.github/workflows/release.yml`, `docs/RELEASES.md`, and `tests/unit/test_workflows.py`.
- **(c)** Hunk-only line scanning across changed non-binary, non-deleted code/config/script/workflow files across the repository in diff mode (excluding `tests/` and `docs/` by default, while `--files` preserves full-file scanning on explicit paths), expanded `SecretScannerTool` (`SEC-005..SEC-011` with per-pattern case flags, targeted redaction, and gated high-entropy detection), and expanded `AstSecurityCheckerTool` (`AST-005..AST-008` preserving `AST-000..AST-004` with hunk-range intersection and `# nosec` support).
- **(d)** Shared `BaseSemanticReviewer` base module (`src/ai_sdlc/agent/base_reviewer.py`) eliminating circular imports and all 7 `src/agent/` mypy errors, `GeminiReviewer(BaseSemanticReviewer)`, updated model defaults (`gemini-3.8-flash`, `claude-sonnet-5`, `gpt-5`), optional stdlib `OllamaReviewer` (`qwen2.5-coder:7b`) appended as 4th `auto` fallback (`OLLAMA_HOST`/`OLLAMA_MODEL`), deterministic diff chunking + cross-chunk deduplication + global 5-Nit cap + `Verdict.BLOCKED` preservation, retryable-only backoff, and `--fail-on-semantic-error` (`exit 2`).
- **(e)** Diff-wide `SpecComplianceTool.scan_diff(...)` executed once per review across aggregated PR changes, `discover_branch_spec(...)` in `src/ai_sdlc/tools/spec_matcher.py` wired to CLI `--spec auto`, `<!-- ai-sdlc-review -->` bot marker preserving existing `github_publisher.py` payload/markdown contracts + `commit_id` anchoring, `GitHubReviewPublisher.dismiss_stale_reviews` (REST `dismissals`, GraphQL `minimizeComment(OUTDATED)` + `PUT` fallback, `>100` pagination, graceful HTTP `403`), and consolidated `.github/workflows/ci.yml` `ai-review` job removing the duplicate `github-script` step.

### 1.3 Out of Scope

- Publishing to PyPI or pushing tags/branches to `origin` during implementation.
- Adding mandatory external SDK dependencies (`google-genai`, `anthropic`, `openai`, `ollama`); all providers use Python stdlib `urllib.request`.
- Multi-language AST parsers beyond `.py`; non-Python diff hunks use `SecretScannerTool` + `SpecComplianceTool`.
- Adding `git commit` inside `scripts/release.sh`.
- Fixing pre-existing 8 `mypy` errors outside `src/agent/` (`2` in `scripts/check_agents_md.py`, `6` in `scripts/agent_guard.py`); `mypy-baseline.json` retains non-agent entries and drops the 7 eliminated `src/agent/` entries.

---

## 2. User Stories & Acceptance Criteria (Gherkin)

### 2.1 Packaging & CLI Cutover (a)

```gherkin
Feature: Installable ai_sdlc package and ai-sdlc CLI entrypoint

  Scenario: Wheel and editable install expose the ai-sdlc CLI and pass mypy
    Given pyproject.toml defines hatchling as build-backend, ai-sdlc = "ai_sdlc.cli:main", and mypy_path = ["src", "."]
    When the package is built with uv build and installed into a clean environment
    Then ai-sdlc --version prints "ai-sdlc 1.1.0" matching ai_sdlc.__version__
    And python3 -m ai_sdlc.cli --help exits 0
    And uv run mypy src scripts passes with zero module-collision errors

  Scenario: Layer boundaries prevent reverse imports under both absolute and package-relative forms
    Given boundaries.json configures rules for src/ai_sdlc/models, src/ai_sdlc/tools, and src/ai_sdlc/agent
    When a file in src/ai_sdlc/tools imports ai_sdlc.agent.review_agent or src.ai_sdlc.agent.review_agent
    Then python3 scripts/check_boundaries.py --check exits non-zero reporting the forbidden prefix

  Scenario: Bare python3 invocations in standalone scripts succeed without editable install
    Given PYTHONPATH is unset and the virtual environment is not activated
    When python3 scripts/check-control-bands.py or python3 evals/run_evals.py --skip-integrity is invoked
    Then each script resolves ai_sdlc from REPO_ROOT/src via sys.path bootstrap and exits without ImportError
```

### 2.2 Unified Version SSOT & Hardened Release Script (b)

```gherkin
Feature: Single Version Source of Truth and Hardened Release Script

  Scenario: Sync-version updates all four SSOT targets without committing
    Given a clean or active feature branch
    When ./scripts/release.sh --sync-version 1.2.0 is executed
    Then pyproject.toml version, src/ai_sdlc/__init__.py __version__, scripts/bootstrap/template.sh SDLC_VERSION, and bootstrap.sh SDLC_VERSION are all set to "1.2.0"
    And .sdlc/manifest.json generated by bootstrap.sh retains key "bootstrap_version" equal to "1.2.0"
    And python3 scripts/build_bootstrap.py --check exits 0
    And release.sh executes zero git commit commands

  Scenario: Release fails on untracked files, invalid semver, or version drift
    Given an untracked file exists OR pyproject.toml differs from SDLC_VERSION in bootstrap.sh OR version is "1.2"
    When ./scripts/release.sh v1.2.0 is executed without --dry-run
    Then the command exits non-zero before creating any git tag
    And invalid semver prints an error containing "Invalid version"

  Scenario: Flag ordering flexibility and strictly read-only dry-run
    Given all four SSOT targets match "1.1.0" and build_bootstrap.py --check passes
    When ./scripts/release.sh --dry-run v1.1.0 is executed
    Then the command prints "Dry run" along with the validated target tag and preview checksums computed inside a temporary directory cleaned on exit
    And even if working tree has local edits, --dry-run warns without mutating dist/ or creating git tags

  Scenario: Release cuts annotated tag and generates verified basename SHA256SUMS
    Given clean tree and matching SSOT version "1.1.0"
    When ./scripts/release.sh v1.1.0 is executed
    Then dist/ contains wheel, sdist, and dist/SHA256SUMS matching bootstrap.sh, wheel, and sdist basenames (with zero "../" prefix)
    And git rev-parse -q --verify refs/tags/v1.1.0 succeeds as an annotated tag
```

### 2.3 Hunk-Only Scanning & Expanded Scanners (c)

```gherkin
Feature: Hunk-scoped scanning across changed repository files and expanded deterministic rules

  Scenario: Diff mode scans added lines across changed workflow/config files while skipping untouched lines, tests/, and docs/
    Given a PR diff adds an exposed Slack token in .github/workflows/deploy.yml, adds a test token fixture in tests/unit/test_fixtures.py, and adds a comment in legacy.py
    And legacy.py already contains an untouched eval(user_input) call on line 10
    When ai-sdlc review-pr --base origin/main runs
    Then SEC-008 is reported on the added hunk line in .github/workflows/deploy.yml
    And line 10 in legacy.py produces zero findings because it is outside added diff hunks
    And tests/unit/test_fixtures.py produces zero diff-mode findings because tests/ and docs/ are excluded by default in diff mode

  Scenario: Deleted and binary files in diff do not crash hunk scanning
    Given a PR diff deletes old_config.yaml and adds logo.png (binary)
    When ai-sdlc review-pr --base origin/main runs
    Then deleted and binary files are skipped cleanly with zero FileNotFoundError or UnicodeDecodeError

  Scenario: Explicit --files mode preserves full-file deterministic scanning on any passed path
    Given a file app.py (or tests/sample.py) explicitly passed via --files contains os.system("ls") and pickle.loads(data) without git diff context
    When ai-sdlc review app.py runs
    Then AST-005 (os.system) and AST-006 (pickle.loads) are reported across the entire file

  Scenario: Expanded secret rules enforce exact token case, mask DSN passwords/SEC-011 values, and gate high entropy
    Given diff hunks contain synthetic Anthropic (sk-ant-...), GCP (AIza...), GitHub (ghp_...), Slack (xoxb-...), Stripe (sk_live_...), a non-placeholder DB DSN URL, and an api_secret assignment with a 36-char random token
    And another hunk adds lowercase "aiza" + 35 random chars or uses a "<password>" placeholder DSN or modifies uv.lock, bootstrap.sh, or SHA-256 hex digests
    Then SEC-005 through SEC-010 trigger BLOCKER findings with masked secrets (SEC-010 masks password only, keeping scheme/user/host visible)
    And SEC-011 triggers IMPORTANT only on the unexempted high-entropy assignment with masked secret value
    And lowercase "aiza...", "<password>" placeholder DSNs, uv.lock, bootstrap.sh, and SHA-256 hex digests produce zero findings

  Scenario: Expanded AST rules flag unsafe YAML, SSL verification bypass, pickle, and os.system with line-span nosec support
    Given diff hunks modify Python lines containing os.system(cmd), pickle.load(f), yaml.load(raw), and requests.get(u, verify=False)
    And changed lines include yaml.load(raw, Loader=yaml.SafeLoader), yaml.safe_load(raw), and an expression with trailing "# nosec" comment inside the AST node line span
    Then AST-005, AST-006, AST-007, and AST-008 emit BLOCKER findings for the four unsafe constructs (and preserve AST-000..AST-004 IDs)
    And safe yaml loading and "# nosec"-annotated nodes emit zero findings
```

### 2.4 Unified Semantic Reviewer, Models, Chunking & Error Control (d)

```gherkin
Feature: Unified semantic reviewer hierarchy, chunking, Ollama support, and error exit gate

  Scenario: GeminiReviewer inherits BaseSemanticReviewer and uses current defaults
    Given GeminiReviewer is instantiated with no explicit model argument
    Then isinstance(GeminiReviewer(api_key="k"), BaseSemanticReviewer) is True
    And default models are gemini-3.8-flash (Gemini), claude-sonnet-5 (Claude), gpt-5 (OpenAI), and qwen2.5-coder:7b (Ollama)

  Scenario: Auto-detection preserves Anthropic -> OpenAI -> Gemini order and appends Ollama as 4th fallback
    Given no GEMINI_API_KEY, ANTHROPIC_API_KEY, OPENAI_API_KEY, OLLAMA_HOST, or OLLAMA_MODEL are set
    When get_semantic_reviewer("auto") is called
    Then it returns None (preserving soft skip)
    When ANTHROPIC_API_KEY, OPENAI_API_KEY, and GEMINI_API_KEY are all set
    Then get_semantic_reviewer("auto") returns ClaudeReviewer first
    When only OLLAMA_HOST="http://127.0.0.1:11434" is set
    Then get_semantic_reviewer("auto") returns OllamaReviewer

  Scenario: Large PR diffs split deterministically into chunks, deduplicate findings, and compute Verdict.BLOCKED
    Given a unified diff exceeds max_chunk_chars (24000 chars) across multiple files and hunks
    When review_diff executes semantic review and returns a BLOCKER finding across chunks
    Then chunks split only on file or hunk boundaries without splitting inside a single line
    And identical findings returned across chunks are deduplicated cleanly
    And total Nit comments are capped at 5 across the merged report
    And aggregate semantic Verdict is Verdict.BLOCKED (matching models/review.py)

  Scenario: Semantic provider failure obeys --fail-on-semantic-error contract
    Given the selected semantic provider returns HTTP 503 after retry or malformed JSON
    When ai-sdlc review-pr runs WITHOUT --fail-on-semantic-error
    Then a redacted warning is logged to stderr and exit code reflects deterministic/compliance verdict only
    When ai-sdlc review-pr runs WITH --fail-on-semantic-error (or passes explicit --provider <name> with missing credentials)
    Then the command exits with code 2 after printing the redacted error summary
    When ai-sdlc review-pr --provider auto --fail-on-semantic-error runs with zero credentials configured
    Then semantic review is cleanly skipped with exit code 0 (assuming zero deterministic blockers)
```

### 2.5 Diff-Wide SpecComplianceTool & Upgraded CI `ai-review` (e)

```gherkin
Feature: Diff-wide specification compliance and CI PR review lifecycle

  Scenario: Spec compliance evaluates full diff set once rather than per file
    Given a spec contains Gherkin acceptance tokens "authorize request" and "return 404"
    And File A in the diff implements "authorize request" while File B implements "return 404"
    When ReviewAgent evaluates the PR diff against the spec
    Then SpecComplianceTool.scan_diff evaluates aggregated diff contents once and emits zero false-positive SPEC-002 missing-behavior findings

  Scenario: Auto spec discovery resolves branch plan parent while ignoring 00-ROADMAP.md and parent none
    Given docs/plans/00-ROADMAP.md and a bugfix plan with parent: none exist alongside a branch plan with parent: docs/specs/YYYY-MM-DD-feature-design.md
    When discover_branch_spec runs for --spec auto
    Then docs/specs/YYYY-MM-DD-feature-design.md is selected automatically
    When no qualifying plan or spec exists for the current branch
    Then discover_branch_spec returns None without failing the deterministic security gate

  Scenario: CI ai-review preserves COMMENT event contract, anchors to head SHA, and handles stale cleanup defensively
    Given an earlier push created a bot review containing "<!-- ai-sdlc-review -->" on commit_A
    And a new commit commit_B is pushed to the PR
    When GitHubReviewPublisher.dismiss_stale_reviews runs across paginated reviews (>100 supported)
    Then bot-marked CHANGES_REQUESTED/APPROVED reviews with commit_id != commit_B are dismissed via REST dismissals
    And bot-marked COMMENTED reviews with commit_id != commit_B are minimized as OUTDATED via GraphQL (falling back to PUT body update if GraphQL returns errors)
    And the newly published payload includes "commit_id": commit_B, "event": "COMMENT", "# PR Review Audit Report", and "<!-- ai-sdlc-review -->"
    And human reviews lacking "<!-- ai-sdlc-review -->" are never modified
    And HTTP 403 responses on fork PRs emit a warning to stderr without failing the workflow step
```

---

## 3. Architecture & Detailed Design

### 3.1 System Context & Architecture

```mermaid
flowchart TD
    CLI["ai-sdlc CLI (src/ai_sdlc/cli.py)"] -->|"--base / --diff"| DP["DiffParser (added_lines + file_hunks + file status)"]
    CLI -->|"--spec auto"| SD["spec_matcher.discover_branch_spec()"]
    CLI -->|"--base / --files"| RA["ReviewAgent (src/ai_sdlc/agent/review_agent.py)"]

    DP --> RA
    SD --> RA

    RA -->|"added hunk lines (non-binary, excl tests/ & docs/)"| SEC["SecretScannerTool (SEC-001..SEC-011)"]
    RA -->|".py AST intersecting added_lines"| AST["AstSecurityCheckerTool (AST-000..AST-008)"]
    RA -->|"aggregated PR diff once"| SPEC["SpecComplianceTool.scan_diff()"]

    RA -->|"base_reviewer.py"| BSR["BaseSemanticReviewer (chunking, retries, redaction, 5-Nit cap)"]
    BSR --> CLD["ClaudeReviewer (claude-sonnet-5)"]
    BSR --> OAI["OpenAIReviewer (gpt-5)"]
    BSR --> GEM["GeminiReviewer (gemini-3.8-flash)"]
    BSR --> OLL["OllamaReviewer (stdlib HTTP, optional 4th)"]

    RA -->|"--publish + --commit-id head.sha"| GHP["GitHubReviewPublisher"]
    GHP -->|"paginated REST / GraphQL OUTDATED / PUT fallback"| GH["GitHub PR API"]
```

### 3.2 Execution & Control Flow

```mermaid
sequenceDiagram
    participant CI as GitHub Actions (ai-review)
    participant CLI as ai-sdlc review-pr
    participant DP as DiffParser
    participant RA as ReviewAgent
    participant SR as BaseSemanticReviewer
    participant GH as GitHub PR API

    CI->>CLI: review-pr --base origin/base --provider auto --spec auto --commit-id head.sha --publish
    CLI->>DP: parse(git diff base...HEAD) + drop deleted/binary + exclude tests/ and docs/
    CLI->>CLI: spec_matcher.discover_branch_spec()
    CLI->>RA: review_diff(diff_parser, changed_files_text, spec_text)
    loop Non-binary scannable changed files
        RA->>RA: SecretScannerTool.scan(text, added_lines=dp.added_lines[path])
        opt Python file (.py)
            RA->>RA: AstSecurityCheckerTool.scan(text, added_lines=dp.added_lines[path])
        end
    end
    opt Spec discovered or provided
        RA->>RA: SpecComplianceTool.scan_diff(changed_files_text, spec_text, diff_text)
    end
    opt Semantic provider active
        RA->>SR: review_diff_chunked(diff_text, max_chunk_chars=24000)
        alt Provider error on chunk(s)
            SR-->>CLI: SemanticReviewError / last_error (redacted)
            alt --fail-on-semantic-error set
                CLI-->>CI: exit 2 (redacted stderr)
            else default soft-fail
                CLI->>CLI: warn to stderr, continue deterministic verdict
            end
        else Semantic findings parsed
            SR-->>CLI: deduplicated Findings (5-Nit cap, Verdict.BLOCKED on Blocker)
        end
    end
    opt --publish
        CLI->>GH: dismiss_stale_reviews(owner, repo, pr, head_sha, marker)
        GH-->>CLI: paginated stale bot reviews dismissed/minimized (403 -> warn & continue)
        CLI->>GH: POST /pulls/{pr}/reviews (commit_id=head_sha, event=COMMENT, body with marker)
    end
```

### 3.3 Data Models & Schemas

#### 3.3.1 Semantic Review & Provider Response Schema (`JSON`)

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "SemanticReviewResult",
  "type": "object",
  "additionalProperties": false,
  "required": ["verdict", "summary", "findings"],
  "properties": {
    "verdict": { "type": "string", "enum": ["PASS", "CHANGES_REQUESTED", "BLOCKED"] },
    "summary": { "type": "string", "maxLength": 2000 },
    "findings": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["severity", "title", "message"],
        "properties": {
          "severity": { "type": "string", "enum": ["Blocker", "Important", "Nit"] },
          "title": { "type": "string", "minLength": 1, "maxLength": 200 },
          "message": { "type": "string", "minLength": 1 },
          "file_path": { "type": "string", "default": "" },
          "line_number": { "type": ["integer", "null"], "minimum": 1 },
          "rule_id": { "type": "string", "default": "SEM-001" },
          "suggestion": { "type": ["string", "null"], "default": null }
        }
      }
    }
  }
}
```

#### 3.3.2 GitHub PR Review Payload & Marker Schema (Contract-Locked)

```json
{
  "commit_id": "<40-char PR head SHA>",
  "event": "COMMENT",
  "body": "<!-- ai-sdlc-review -->\n# PR Review Audit Report\n...",
  "comments": [
    {
      "path": "src/ai_sdlc/cli.py",
      "line": 142,
      "side": "RIGHT",
      "body": "<preserved existing inline finding badge format from GitHubReviewPublisher>"
    }
  ]
}
```

`GitHubReviewPublisher.build_review_payload` and `render_markdown` MUST preserve `"event": "COMMENT"`, `# PR Review Audit Report`, `### 🚨 Blocker:` / `### ⚠️ Important:` / `### 💡 Nit:` section headings, and existing inline comment formatting (`test_github_publisher.py`), prepending `<!-- ai-sdlc-review -->` cleanly on line 1 of `body`.

#### 3.3.3 Unified Version SSOT Matrix

| Target File | Key / Field | Synchronized Value (`v1.1.0` baseline) |
| :--- | :--- | :--- |
| `pyproject.toml` | `[project].version` | `"1.1.0"` |
| `src/ai_sdlc/__init__.py` | `__version__` | `"1.1.0"` (explicit string synced with `pyproject.toml` so uninstalled checkout and built wheel stay identical) |
| `scripts/bootstrap/template.sh` | `SDLC_VERSION` | `"1.1.0"` (manifest key `.sdlc/manifest.json["bootstrap_version"]` stays `"bootstrap_version"` set to `"$SDLC_VERSION"` for downstream compatibility) |
| `bootstrap.sh` | `SDLC_VERSION` | Regenerated from `scripts/bootstrap/template.sh` via `python3 scripts/build_bootstrap.py build` |

### 3.4 Interface Contracts & Zero-Decision Implementation Spec

#### 3.4.a Installable `hatchling` Package (`src/ai_sdlc/`) & Clean Cutover

1. **Clean Cutover (Zero `src/` Shims)**: Relocate `src/{agent,models,tools,cli.py}` via `git mv` into `src/ai_sdlc/`, delete `src/__init__.py`, and rewrite internal imports to `ai_sdlc.*`. Zero `src/` compatibility shims are kept.
2. **`pyproject.toml` Exact Configuration**:
   - Add:
     ```toml
     [build-system]
     requires = ["hatchling>=1.25.0"]
     build-backend = "hatchling.build"

     [tool.hatch.build.targets.wheel]
     packages = ["src/ai_sdlc"]
     ```
   - Update `[project.scripts]`: `ai-sdlc = "ai_sdlc.cli:main"`.
   - Update `[tool.mypy]`: `mypy_path = ["src", "."]` (keeping `explicit_package_bases = true`). Because `src` is an explicit package base, mypy stops crawling upward at `src/` and resolves `src/ai_sdlc/...` unambiguously as `ai_sdlc.*`, while `"."` continues resolving `scripts.*`.
   - Regenerate `uv.lock` (`uv lock`) and sync editable install (`uv sync`) so `hatchling` and `ai-sdlc` CLI are installed in `.venv`.
3. **Complete Verified Caller & Config Migration Table (Folded into Track 0 for Green Verification Boundary)**:

| File | Exact Change |
| :--- | :--- |
| `src/ai_sdlc/__init__.py` | Create defining `__version__ = "1.1.0"` and `__all__ = ["__version__"]`. |
| `src/__init__.py` | Delete. |
| `src/ai_sdlc/**/*.py` | Rewrite imports from `src.models.*` / `src.tools.*` / `src.agent.*` to `ai_sdlc.*`. |
| `boundaries.json` | Update `"source_roots"` to `["src/ai_sdlc/models"]`, `["src/ai_sdlc/tools"]`, `["src/ai_sdlc/agent"]`. Set `"forbidden_prefixes"` to list **both** `ai_sdlc.<layer>` and `src.ai_sdlc.<layer>` (catching relative imports resolved via `scripts/check_boundaries.py`). |
| `sdlc-surface.json` | Update tracked entries: `src/ai_sdlc/cli.py`, `src/ai_sdlc/tools/`, `src/ai_sdlc/agent/`. |
| `mypy-baseline.json` | Migrate keys only if needed and remove the 7 fixed `src/agent/` error counts (`review_agent.py\thas-type`, `semantic_reviewer.py\targ-type/return-value/union-attr`) once Track 2 completes (or zero out when moved cleanly), retaining non-agent baselines (`scripts/agent_guard.py`, `scripts/check_agents_md.py`). |
| `Makefile` | Update `review-pr` to `PYTHONPATH="$${PYTHONPATH:+$${PYTHONPATH}:}src" $(PYTHON) -m ai_sdlc.cli review-pr --base origin/main`. |
| `evals/run_evals.py` & `scripts/check-control-bands.py` | Prepend `str(REPO_ROOT / "src")` to `sys.path` if not already present before importing `ai_sdlc.*` (works in bare `python3` CI steps without editable install). Note `evals/manifest.json` `"src"` remains valid as an overarching tree root. |
| `.github/workflows/ci.yml` | Update `python3 -m src.cli` to `PYTHONPATH=src python3 -m ai_sdlc.cli` in Track 0; Track 3 upgrades `ai-review` flags and removes duplicate publisher. |
| `tests/unit/` & `tests/integration/` (Mechanical Cutover) | Update imports (`src.*` -> `ai_sdlc.*`) in `test_agent.py`, `test_tools.py`, `test_gemini_reviewer.py`, `test_semantic_reviewer.py`, `test_diff_parser.py`, `test_github_publisher.py`, `test_band_detector.py`, `test_sdlc_doctor.py`, `test_cli_pr.py`, `tests/integration/test_cli.py`, `tests/integration/test_pr_review.py`. Update literal real-repo paths (`"src/cli.py"`, `"src/models/review.py"`) in `test_severity_taxonomy.py:38,88`, `test_cli_pr.py`, `test_pr_review.py`, `test_sdlc_layout_resolution.py:143` (`REPO_ROOT / "src" / "ai_sdlc" / "tools" / "band_detector.py"`), and `test_packaging.py:37` (`ai-sdlc == "ai_sdlc.cli:main"` + `__version__` check). Preserve synthetic temp-repo `repo / "src"` fixtures in `test_agent_guard.py`, `test_check_*.py`, `test_sdlc_doctor.py`, and `test_sdlc_layout_resolution.py`. |
| Documentation & Skill Callers (Track 4) | Update `AGENTS.md`, `ONBOARDING.md` (`:136, 140, 153, 179`), `SECURITY.md`, `README.md` (`:78`), `evals/README.md` (`:10`), `docs/FEATURE-MAP.md`, `docs/architecture/SCALING_AND_CODEGRAPH.md`, `docs/RELEASES.md`, and `.agents/skills/pr-review/SKILL.md` (`ai-sdlc review-pr --base origin/main` / `python3 -m ai_sdlc.cli review-pr`). Leave illustrative user snippet `from src.config import Settings` inside `docs/references/operational-recipes.md` and `scripts/bootstrap/templates/operational-recipes.md` unchanged. |

#### 3.4.b Unified Version SSOT & Hardened `scripts/release.sh`

1. **`scripts/bootstrap/template.sh` & `bootstrap.sh`**:
   - Rename `BOOTSTRAP_VERSION="2.0.0"` -> `SDLC_VERSION="1.1.0"` and update banner text to `v${SDLC_VERSION}`.
   - Preserve `.sdlc/manifest.json` field `"bootstrap_version"` set from `"$SDLC_VERSION"` for downstream compatibility.
   - Update `tests/integration/test_bootstrap_e2e.py:456` to parse expected version from `pyproject.toml` instead of hardcoding `"2.0.0"`.
2. **`scripts/release.sh` Two-Mode Contract**:
   - Parse arguments in any order via `while [[ $# -gt 0 ]]`:
     - `--sync-version <VER>`: prep mode (requires explicit SemVer argument `<VER>`; strips optional leading `v` for file fields).
     - `--dry-run`: strictly read-only simulation; prints `"Dry run: ..."` with validated tag and temp-staged preview checksums without mutating `dist/`, repo files, git tags, or remotes.
     - `--push`: pushes created tag `refs/tags/${VERSION}` to `origin` in tag-cut mode.
     - `--skip-verify`: skips running `./scripts/verify.sh` in tag-cut mode (intended for fast isolated test harnesses; default runs `./scripts/verify.sh`).
     - `<VERSION>`: tag-cut version (`vX.Y.Z`, rejecting missing `v` or invalid SemVer with exit code `1` and message containing `"Invalid version"`).
   - **Prohibition**: `scripts/release.sh` MUST NEVER execute `git commit` (`tests/unit/test_release_script.py`).
   - Install `trap cleanup EXIT INT TERM` cleaning a dedicated `mktemp -d` temporary staging directory so aborted/dry runs leave zero untracked debris.
   - Use portable SHA-256 helper: `sha256sum` if available, else `shasum -a 256`.
   - **Prep Mode (`--sync-version <VER>`)**:
     1. Validate `<VER>` against strict SemVer regex (`^v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$`); strip optional leading `v` -> `PKG_VER`.
     2. In `--dry-run`: print `"Dry run: would synchronize version ${PKG_VER} across pyproject.toml, src/ai_sdlc/__init__.py, scripts/bootstrap/template.sh, and bootstrap.sh"`.
     3. In live mode: update `pyproject.toml` `[project].version`, `src/ai_sdlc/__init__.py` `__version__`, and `scripts/bootstrap/template.sh` `SDLC_VERSION` to `"${PKG_VER}"`, then run `python3 scripts/build_bootstrap.py build` to regenerate `bootstrap.sh`.
   - **Tag-Cut Mode (`<VERSION>`)**:
     1. Validate `<VERSION>` against strict SemVer regex requiring leading `v` (`^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$`). Derive `PKG_VER="${VERSION#v}"`.
     2. Check tag non-existence with `git rev-parse -q --verify "refs/tags/${VERSION}"`.
     3. Verify clean working tree including untracked files (`test -z "$(git status --porcelain)"`): hard-fail in live mode; log warning in `--dry-run`.
     4. Verify all 4 SSOT targets equal `"${PKG_VER}"`: `pyproject.toml`, `src/ai_sdlc/__init__.py`, `scripts/bootstrap/template.sh`, and `bootstrap.sh`.
     5. Run `python3 scripts/build_bootstrap.py --check`.
     6. Run `./scripts/verify.sh` unless `--skip-verify` is specified.
     7. Build wheel and sdist via `uv build --out-dir <out_dir>` (`<tmp_dir>` in `--dry-run`, `$ROOT_DIR/dist` in live mode). Fail clearly if `uv` is unavailable.
     8. Generate `SHA256SUMS` with basename-only entries (so `scripts/update-sdlc.sh` regex `^[0-9A-Fa-f]{64}[[:space:]]+\*?bootstrap\.sh$` AND flat `sha256sum -c SHA256SUMS` against GitHub Release assets both pass): hash `bootstrap.sh` from `$ROOT_DIR` (`(cd "$ROOT_DIR" && sha256_cmd bootstrap.sh)`), hash wheel/sdist from `<out_dir>` (`(cd "$out_dir" && sha256_cmd *.whl *.tar.gz)`), write combined `<out_dir>/SHA256SUMS`, and verify checksums inside a temp staging dir copying/linking assets cleanly. Note `$ROOT_DIR/dist/` is `.gitignore`d so `git status --porcelain` remains clean.
     9. In live mode: create annotated tag `git tag -a "$VERSION" -m "Release $VERSION"`, verify `git rev-parse -q --verify "refs/tags/${VERSION}"`, and if `--push`, run `git push origin "refs/tags/${VERSION}"`. Update `tests/unit/test_release_script.py:33` to read expected version from `pyproject.toml`.
3. **`.github/workflows/release.yml`, `tests/unit/test_workflows.py` & `docs/RELEASES.md`**:
   - `.github/workflows/release.yml` validates SSOT equality across all 4 targets against tag without `v`, runs `python3 scripts/build_bootstrap.py --check`, runs `uv build`, generates `dist/SHA256SUMS` using the exact same basename format from `$ROOT_DIR` (`bootstrap.sh`) + `dist/` (`*.whl`, `*.tar.gz`), verifies `SHA256SUMS`, and uploads assets literally named `bootstrap.sh`, `dist/*.whl`, `dist/*.tar.gz`, and `SHA256SUMS`.
   - Update `tests/unit/test_workflows.py:157-174` (`test_release_publishes_checksums`) and `docs/RELEASES.md:81` to cover `SHA256SUMS` + Python package artifacts cleanly.

#### 3.4.c Hunk-Only Scanning & Expanded Deterministic Scanners

1. **`DiffParser` Distinction Between `added_lines` and `file_hunks` (`src/ai_sdlc/tools/diff_parser.py`)**:
   - Preserve `self.file_hunks: Dict[str, Set[int]]` containing **both** `+` added lines AND `' '` context lines (required for inline GitHub review comment anchoring and `tests/unit/test_diff_parser.py`).
   - Add **`self.added_lines: Dict[str, Set[int]]`** populated **strictly from `+` added lines inside `@@` hunks** (excluding `' '` context lines!), exposed via `get_added_lines(file_path: str) -> Optional[Set[int]]`.
   - Track `self.deleted_files: Set[str]` (`+++ /dev/null`) and `self.binary_files: Set[str]` (`GIT binary patch` or `Binary files ... differ`).
   - Expose `changed_files() -> List[str]` returning ordered paths that are neither deleted nor binary and have non-empty `added_lines`.
2. **CLI & `ReviewAgent` Diff Hunk Wiring (`src/ai_sdlc/cli.py`, `src/ai_sdlc/agent/review_agent.py`)**:
   - In `review-pr`:
     - Replace `src/` and `.py/.ts/.js/.go` filter with **all changed non-binary, non-deleted files** (`git diff --name-only --diff-filter=ACMRTUXB <base>...HEAD`, intersected with `diff_parser.changed_files()`), **excluding `tests/` and `docs/` prefixes by default** (`_DIFF_EXCLUDED_PREFIXES = ("tests/", "docs/")`). (Explicit `review <path>` / `--files` calls continue scanning whatever paths are passed across full file content.)
     - Read file bytes defensively; skip files containing `b"\x00"` null bytes or decoding errors cleanly.
     - Add `ReviewAgent.review_diff(self, diff_parser: DiffParser, files_content: Mapping[str, str], spec_content: Optional[str] = None, ...) -> ReviewReport`:
       - Calls `SecretScannerTool.scan(content, file_path, added_lines=diff_parser.get_added_lines(file_path))` on every scannable changed file (line-restricted to `added_lines`).
       - Calls `AstSecurityCheckerTool.scan(content, file_path, added_lines=diff_parser.get_added_lines(file_path))` on `.py` files only: parses full valid Python file AST and emits findings whose span `[node.lineno, getattr(node, "end_lineno", node.lineno)]` intersects `added_lines`, setting `finding.line_number = min(l for l in range(lineno, end_lineno + 1) if l in added_lines)` so multi-line AST expressions are never dropped by `DiffParser.partition_findings`. For `AST-000` (`SyntaxError`), emit only if `(err.lineno or 1) in added_lines`.
3. **Expanded `SecretScannerTool` (`src/ai_sdlc/tools/secret_scanner.py`)**:
   - Keep `SEC-001..SEC-004` (`BLOCKER`, `re.IGNORECASE`).
   - Refactor `SECRET_PATTERNS` to store `(rule_id, title, regex_pattern, re_flags)` so case-sensitive token prefixes do not match lowercase strings (`re.IGNORECASE` removed where prefix case is significant):
     - `SEC-005` (`BLOCKER`, flags `0`): **Anthropic API Key** — `r"\bsk-ant-(?:api\d{2}-)?[A-Za-z0-9_-]{20,}\b"`
     - `SEC-006` (`BLOCKER`, flags `0`): **Google / GCP API Key** — `r"\bAIza[0-9A-Za-z_-]{35}\b"`
     - `SEC-007` (`BLOCKER`, flags `0`): **GitHub Token** — `r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,255}\b|\bgithub_pat_[A-Za-z0-9_]{22,255}\b"`
     - `SEC-008` (`BLOCKER`, flags `0`): **Slack Token** — `r"\bxox[baprs]-[0-9A-Za-z-]{20,}\b"`
     - `SEC-009` (`BLOCKER`, flags `0`): **Stripe Live Key** — `r"\b(?:sk|rk)_live_[0-9A-Za-z]{20,}\b"`
     - `SEC-010` (`BLOCKER`, flags `re.IGNORECASE`): **Credential-Bearing DSN** — `r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqps?)://([^/\s:@\"']+):([^@\s\"']{3,})@([^\s\"']+)"` (skips line match when captured password fails `_is_placeholder_secret(pw)` — rejecting `<...>`, `${...}`, `{{...}}`, `password`, `secretpass`, `changeme`, `placeholder`, `example`, `dummy`, `test`, `sample`, `xxx`, `***` case-insensitively).
   - Add **Gated High-Entropy Heuristic (`SEC-011`, severity `IMPORTANT`)**:
     - Exempt files by path/extension: `uv.lock`, `*.lock`, `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `Cargo.lock`, `poetry.lock`, `bootstrap.sh`, `scripts/bootstrap/corpus.json`, `scripts/bootstrap/embeds.json`, `evals/manifest.json`, `*.min.js`, `*.min.css`, `*.svg`, `*.png`, `*.jpg`, `*.woff2`.
     - Context gate: trigger ONLY on lines matching assignment/auth context `(?i)(?:secret|token|password|passwd|pwd|api[_-]?key|auth[_-]?key|access[_-]?key|private[_-]?key|signing[_-]?key|client[_-]?secret|bearer)` with a quoted/assigned value length `>= 20` and Shannon entropy `>= 4.2` bits/char.
     - Exclusion filters on candidate token: pure hex `^[0-9a-fA-F]{20,}$`, UUID `^[0-9a-fA-F-]{36}$`, SRI `^sha(?:256|384|512)-`, URL `^https?://`, path with `/` lacking base64 key prefix, env/template placeholders (`${...}`, `{{...}}`, `<...>`, `$VAR`), or placeholder substrings (`EXAMPLE`, `DUMMY`, `SAMPLE`, `TEST_ONLY`, `changeme`, `placeholder`).
   - Upgrade `_redact_line(line, rule_id, match)`:
     - `SEC-010`: preserve scheme, username, and host while masking password only -> `scheme://user:[REDACTED]@host...`.
     - `SEC-011`: replace captured high-entropy literal with `[REDACTED_SECRET]` inside `_redact_line`; never echo raw candidate in `Finding.message` or `Finding.suggestion`.
     - `SEC-001..SEC-009`: continue existing redaction.
     - Respect quote-aware `# pragma: allowlist secret` and `# nosec` on all rules (`SEC-001..SEC-011`), and update unit tests / `test_semantic_reviewer.py` fixtures in Track 2/Track 1 as needed if synthetic literals conflict.
4. **Expanded `AstSecurityCheckerTool` (`src/ai_sdlc/tools/ast_checker.py`)**:
   - Preserve exact existing rule IDs and severities untouched:
     - `AST-000` (`BLOCKER`): `SyntaxError`
     - `AST-001` (`BLOCKER`): `eval()`
     - `AST-002` (`BLOCKER`): `exec()`
     - `AST-003` (`BLOCKER`): `subprocess.*(..., shell=True)`
     - `AST-004` (`IMPORTANT`): bare/swallowing `except: pass` / `except Exception: pass`
   - Add new rules (all `BLOCKER`):
     - `AST-005`: `os.system(...)` (tracks `import os` + `os.system(...)`, `from os import system` + `system(...)`, aliased imports).
     - `AST-006`: `pickle.load(...)` / `pickle.loads(...)` (tracks `pickle`, `_pickle`, `cPickle`, `from pickle import load, loads`).
     - `AST-007`: unsafe `yaml.load(...)` (when `yaml.load` / `yaml.load_all` / direct `load` from `yaml` omits `Loader` keyword or `Loader` does not reference `SafeLoader` / `CSafeLoader`; `yaml.safe_load` / `yaml.safe_load_all` emit 0 findings).
     - `AST-008`: TLS verification bypass via keyword `verify=False` (`isinstance(kw.value, ast.Constant) and kw.value.value is False` and `kw.arg == "verify"`).
   - Multi-line `# nosec` suppression: an AST finding spanning `[node.lineno, end_lineno]` is suppressed when any source line in `range(node.lineno, end_lineno + 1)` contains a real trailing `# nosec` comment (verified via `tokenize` or quote-aware comment check so strings like `"foo # nosec"` never bypass checks).

#### 3.4.d Unified Semantic Reviewer Hierarchy, Models, Chunking & `--fail-on-semantic-error`

1. **Cycle-Free Hierarchy (`src/ai_sdlc/agent/`)**:
   - Extract `BaseSemanticReviewer`, `SemanticReviewError`, `SEMANTIC_REVIEW_SYSTEM_PROMPT`, `_extract_json_block`, `_parse_findings_report`, `_redact_error`, `chunk_diff`, and `dedupe_findings` into **`src/ai_sdlc/agent/base_reviewer.py`**.
   - `src/ai_sdlc/agent/gemini_reviewer.py` makes `GeminiReviewer(BaseSemanticReviewer)` using `DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"` and keeps `GEMINI_REVIEW_SYSTEM_PROMPT` as an alias for `SEMANTIC_REVIEW_SYSTEM_PROMPT`. Shared retry, HTTP transport, key redaction (`x-goog-api-key` masked), chunking, and JSON parsing come from `BaseSemanticReviewer`.
   - `src/ai_sdlc/agent/semantic_reviewer.py` re-exports `BaseSemanticReviewer`, `SemanticReviewError`, `_extract_json_block`, `_parse_findings_report`, and `_redact_error`; updates `ClaudeReviewer` (`DEFAULT_CLAUDE_MODEL = "claude-sonnet-5"`) and `OpenAIReviewer` (`DEFAULT_OPENAI_MODEL = "gpt-5"`); and adds **`OllamaReviewer`** (`DEFAULT_OLLAMA_MODEL = "qwen2.5-coder:7b"`, `DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"`). Update hardcoded model assertions in `tests/unit/test_gemini_reviewer.py:15,179` and `tests/unit/test_semantic_reviewer.py:22,29,89`.
2. **`OllamaReviewer` & `get_semantic_reviewer("auto")` Precedence**:
   - `OllamaReviewer` resolves `host = host or os.environ.get("OLLAMA_HOST") or DEFAULT_OLLAMA_HOST` and validates URL scheme is strictly `http` or `https` (raising `ValueError` otherwise). Calls `POST {host.rstrip('/')}/api/chat` with `{"model": self.model, "stream": False, "format": "json", "messages": [...]}` via stdlib `urllib.request`.
   - `get_semantic_reviewer("auto")` **preserves** existing order (`ANTHROPIC_API_KEY` -> `OPENAI_API_KEY` -> `GEMINI_API_KEY`) and appends `OllamaReviewer` as the **4th fallback** strictly when `OLLAMA_HOST` or `OLLAMA_MODEL` env var is non-empty. When none of the 4 env configurations exist, `get_semantic_reviewer("auto")` returns `None` (`tests/unit/test_semantic_reviewer.py:155`). Explicit `get_semantic_reviewer("ollama")` always returns `OllamaReviewer` using defaults.
3. **Chunking, Retry Isolation, Deduplication & Verdict**:
   - `chunk_diff(diff_text: str, max_chunk_chars: int = 24_000, max_total_chars: int = 240_000) -> List[str]` splits cleanly on `diff --git ` file boundaries, then `@@ ` hunk boundaries with repeated file headers if a single file exceeds `max_chunk_chars`, then newline boundary with `[... diff truncated at 24000 chars ...]` if a single hunk exceeds `max_chunk_chars`. Caps cumulative scanned diff size at `max_total_chars`.
   - Bounded retry backoff (`2` attempts, mockable `_sleep` hook) executes **strictly on retryable transport/transient failures** (`TimeoutError`, `urllib.error.URLError`, or `urllib.error.HTTPError` with `code in {429, 500, 502, 503, 504}`). Non-retryable `4xx` or generic mock exceptions raise/fail immediately with zero sleep overhead.
   - `BaseSemanticReviewer.review_diff` merges chunk findings, deduplicates by `(normalized_file_path, line_number, rule_id or title.strip().lower())` keeping highest severity, enforces a single global `5`-`Nit` cap across all chunks, and computes aggregate `Verdict` as **`Verdict.BLOCKED` if any finding has `Severity.BLOCKER`, else `Verdict.PASS`** (and `cli.py` `merge_semantic_report` escalates `IMPORTANT` to `Verdict.CHANGES_REQUESTED` only when `--strict-semantic-important` is passed).
4. **`--fail-on-semantic-error` (`exit 2`)**:
   - Add `--fail-on-semantic-error` (`action="store_true"`, default `False`) to `review-pr`.
   - If a configured semantic provider fails (HTTP/timeout/JSON parse error) OR an **explicit non-`auto` `--provider <name>`** is passed without required credentials (`GEMINI_API_KEY` / `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`):
     - With `--fail-on-semantic-error`: write `_redact_error(...)` summary to `stderr` and exit `2`.
     - Without `--fail-on-semantic-error` (default): write redacted warning to `stderr` and exit based on deterministic/compliance verdict only.
   - With `--provider auto` and zero configured providers (`get_semantic_reviewer("auto") is None`): soft-skip cleanly without semantic error even if `--fail-on-semantic-error` is enabled.

#### 3.4.e Diff-Wide `SpecComplianceTool`, Auto Spec Discovery & Upgraded CI `ai-review`

1. **`SpecComplianceTool.scan_diff` & `discover_branch_spec` (`src/ai_sdlc/tools/spec_matcher.py`)**:
   - Add `SpecComplianceTool.scan_diff(self, files_content: Mapping[str, str], spec_content: str, diff_text: str = "") -> List[Finding]` evaluating aggregated changed file contents plus `diff_text` ONCE against `_extract_acceptance_scope(spec_content)` rather than repeating per file. Keep `scan(code_content, spec_content, file_path="")` for single-file `--files` reviews and `test_tools.py`. Update `ReviewAgent.review_files` and `ReviewAgent.review_diff` to call `scan_diff` once per review run.
   - Implement `discover_branch_spec(repo_root: Path, changed_files: Sequence[str] = (), branch_name: str = "") -> Optional[Path]` in `src/ai_sdlc/tools/spec_matcher.py`:
     1. Skip `docs/plans/00-ROADMAP.md` and any plan whose YAML `parent:` is `none` or empty.
     2. Validate every resolved spec path strictly resides under `repo_root.resolve() / "docs" / "specs"` and exists.
     3. Check precedence: (i) changed `docs/plans/*-plan.md` pointing via `parent:` to an existing spec; (ii) changed `docs/specs/*-design.md` directly; (iii) active (`status: in-progress` or `approved`) plan matching normalized `branch_name` (stripping `feat/`, `fix/`, `bugfix/`, `chore/`) whose `parent:` points to an existing spec; (iv) most recent dated active (`in-progress` or `approved`) plan with a valid spec `parent:`; return `None` if no match exists.
   - CLI `--spec auto` invokes `discover_branch_spec`.
2. **`GitHubReviewPublisher` (`src/ai_sdlc/tools/github_publisher.py`)**:
   - Keep `AI_REVIEW_MARKER = "<!-- ai-sdlc-review -->"` prepended to `build_review_payload(...)["body"]` while preserving `"event": "COMMENT"`, `# PR Review Audit Report`, `### 🚨 Blocker:` / `### ⚠️ Important:` / `### 💡 Nit:` headers, and existing inline comment formatting (`test_github_publisher.py`, `test_pr_review.py`).
   - Implement `dismiss_stale_reviews(self, owner: str, repo: str, pr_number: int, current_commit_id: str, token: str, *, api_base: str = "https://api.github.com") -> int`:
     - Paginates `GET {api_base}/repos/{owner}/{repo}/pulls/{pr_number}/reviews?per_page=100&page={p}` across all pages (`len(batch) == 100`) so `>100` review PRs are handled completely.
     - Filters strictly to reviews with `AI_REVIEW_MARKER in (review.get("body") or "")` AND `review.get("commit_id") != current_commit_id`. Human reviews lacking the marker are never touched.
     - `CHANGES_REQUESTED` / `APPROVED` -> `PUT /repos/{owner}/{repo}/pulls/{pr_number}/reviews/{id}/dismissals` (`{"message": f"Superseded by commit {current_commit_id[:12]}"}`).
     - `COMMENTED` with `node_id` -> GraphQL `POST /graphql` (`mutation($id: ID!) { minimizeComment(input: {subjectId: $id, classifier: OUTDATED}) { minimizedComment { isMinimized } } }`). Inspects HTTP status AND GraphQL top-level `"errors"` key; if GraphQL returns errors or fails, falls back cleanly to `PUT /repos/{owner}/{repo}/pulls/{pr_number}/reviews/{id}` setting `{"body": f"[Outdated — superseded by commit {current_commit_id[:12]}]\n\n{existing_body}"}`.
     - Handles HTTP `403` (e.g. fork PRs with read-only `GITHUB_TOKEN`), `404`, and `422` defensively on both `dismiss_stale_reviews` and `--publish` review creation by logging a concise token-free warning to `stderr` and continuing cleanly with `0` crash.
3. **Upgraded `.github/workflows/ci.yml` `ai-review` Job**:
   - Remove the duplicate `actions/github-script@v9` review publisher step from `ai-review` (`ci.yml`), consolidating publishing solely into `ai-sdlc review-pr --publish`.
   - Run single-step review command:
     ```yaml
     PYTHONPATH=src python3 -m ai_sdlc.cli review-pr \
       --base "origin/${{ github.event.pull_request.base.ref }}" \
       --provider auto \
       --spec auto \
       --commit-id "${{ github.event.pull_request.head.sha }}" \
       --publish
     ```
     passing optional provider env keys (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OLLAMA_HOST`, `OLLAMA_MODEL`), `GITHUB_TOKEN`, `GITHUB_REPOSITORY`, and `PR_NUMBER`. Update `tests/unit/test_workflows.py` in Track 3 to assert this upgraded single-step contract.

#### 3.4.f File-Disjoint Parallel Track Split & Integration Order (Stage 3 Execution Plan)

| Track | Execution Phase | Owned Files (Strictly File-Disjoint) | Verification Boundary |
| :--- | :--- | :--- | :--- |
| **Track 0 (Prereq — Complete Cutover)** | Sequential First | `pyproject.toml` (`hatchling`, `ai-sdlc = "ai_sdlc.cli:main"`, `mypy_path = ["src", "."]`), `uv.lock`, `uv sync`, `src/ai_sdlc/__init__.py` (`"1.1.0"`), `git mv` `src/{agent,models,tools,cli.py}` -> `src/ai_sdlc/`, delete `src/__init__.py`, rewrite `ai_sdlc.*` imports, `boundaries.json` (both `ai_sdlc.*` & `src.ai_sdlc.*`), `sdlc-surface.json`, `mypy-baseline.json` (key remapping if needed), `Makefile`, `evals/run_evals.py`, `scripts/check-control-bands.py`, `.github/workflows/ci.yml` (`src.cli` -> `ai_sdlc.cli` only), and mechanical test/path migrations across `tests/unit/{test_agent,test_tools,test_gemini_reviewer,test_semantic_reviewer,test_diff_parser,test_github_publisher,test_band_detector,test_sdlc_doctor,test_cli_pr,test_severity_taxonomy,test_sdlc_layout_resolution,test_packaging}.py` + `tests/integration/{test_cli,test_pr_review}.py` | **Track 0 exits 100% green on `make verify && make eval`** (`enable_stop_gate` stays `true`). |
| **Track 1 (Core Scanners & Spec Matcher)** | Parallel after Track 0 | `src/ai_sdlc/tools/{diff_parser,secret_scanner,ast_checker,spec_matcher}.py`, `src/ai_sdlc/agent/review_agent.py`, `tests/unit/{test_diff_parser,test_tools,test_agent}.py` | Unit tests for Track 1 + `mypy` + `ruff`. |
| **Track 2 (Unified Semantic Reviewers)** | Parallel after Track 0 | `src/ai_sdlc/agent/{base_reviewer,gemini_reviewer,semantic_reviewer}.py`, `tests/unit/{test_gemini_reviewer,test_semantic_reviewer}.py` (including updated model defaults + clean test secret fixtures) | Unit tests for Track 2 + `mypy` (`0` errors left in `src/ai_sdlc/agent/`) + `ruff`. |
| **Track 3 (Version SSOT, Release & Workflows)** | Parallel after Track 0 | `scripts/release.sh`, `scripts/bootstrap/template.sh`, `.github/workflows/{ci.yml,release.yml}`, `docs/RELEASES.md`, `tests/unit/{test_release_script,test_workflows}.py`, `tests/integration/test_bootstrap_e2e.py` (version assert only). **Do NOT rebuild `bootstrap.sh` yet.** | `bash -n scripts/release.sh`, `test_release_script.py`, `test_workflows.py` (defer `build_bootstrap` to Track 5). |
| **Track 4 (Docs & Skill References)** | Parallel after Track 0 | `AGENTS.md`, `ONBOARDING.md`, `SECURITY.md`, `README.md`, `evals/README.md`, `docs/FEATURE-MAP.md`, `docs/architecture/SCALING_AND_CODEGRAPH.md`, `.agents/skills/pr-review/SKILL.md`. **Do NOT rebuild `corpus.json`/`bootstrap.sh` yet.** | `check_agents_md.py`, `check_feature_map.py`, `check_docs_chain.py`. |
| **Track 5 (Integration & Final Gates)** | Sequential Last | `src/ai_sdlc/cli.py`, `src/ai_sdlc/tools/github_publisher.py`, `mypy-baseline.json` (drop the 7 cleared `src/agent/` errors), `tests/unit/{test_cli_pr,test_github_publisher}.py`, `tests/integration/{test_cli,test_pr_review}.py`. Restore `enable_stop_gate: true` in `sdlc-guard.json` (`0` net diff), then run: `python3 scripts/build_bootstrap.py refresh-corpus && python3 scripts/build_bootstrap.py build && python3 scripts/agent_surfaces.py sync && python3 scripts/generate_docs_index.py && make verify && make eval && uv build` | Full repo green (`make verify`, `make eval`, `uv build`, `test_bootstrap_e2e.py`, Stop gate green). |

**Coordinator Stop-Gate Coordination Protocol (`enable_stop_gate: true`)**: Because Tracks 3 (`scripts/bootstrap/template.sh`) and 4 (`.agents/skills/pr-review/SKILL.md`) edit packed bootstrap assets while Tracks 1–4 execute concurrently, `sdlc-guard.json` `enable_stop_gate` may transiently be set `false` strictly while Parallel Tracks 1–4 run in `share` workspaces, and MUST be restored to `true` (`0` net diff on `sdlc-guard.json`) at the start of Track 5 before running `build_bootstrap.py refresh-corpus && build_bootstrap.py build`.

---

## 4. Alternatives Considered & Trade-Offs

| Decision Point | Chosen Design | Alternative Considered | Reason Rejected |
| :--- | :--- | :--- | :--- |
| **Package Migration (`a`)** | Clean cutover to `src/ai_sdlc/` (delete `src/__init__.py`) + `mypy_path = ["src", "."]` | Retain thin `src/` deprecation shim modules re-exporting `ai_sdlc.*` and keep `mypy_path = "."` | Violates PEP 517 `src/` layout, triggers dual-module mypy collisions under editable installs, and bypasses `boundaries.json` containment. Folding mechanical cutover into Track 0 keeps every boundary green. |
| **Diff Hunk AST Filtering (`c`)** | Parse complete `.py` file on disk and filter AST nodes whose `[lineno, end_lineno]` intersects `added_lines` | Extract only `+` lines from diff hunks and run `ast.parse(hunk_snippet)` | Indented method/block hunks fail `ast.parse` with spurious `IndentationError` (`AST-000`), and module-level alias imports (`from pickle import loads`) would be lost. |
| **`tests/` & `docs/` in Diff Mode (`c`)** | Exclude `tests/` and `docs/` by default in `review-pr` diff mode while keeping explicit `--files` full-scan | Scan every test fixture and documentation file with `SecretScannerTool` during PR diffs | Causes immediate `BLOCKER` failures on legitimate synthetic unit test strings (`test_semantic_reviewer.py`, `test_tools.py`) and spec examples. |
| **`release.sh` SSOT Sync (`b`)** | Separate `--sync-version <ver>` prep mode from strictly read-only `--dry-run` / clean-tree tag-cut mode, zero `git commit` calls | Auto-update versions and `git commit` inside `./scripts/release.sh v1.1.0` | Violates `main` branch protection policy and breaks `tests/unit/test_release_script.py` invariant. |
| **Stale `COMMENTED` Review Cleanup (`e`)** | REST `dismissals` on `CHANGES_REQUESTED`/`APPROVED` + GraphQL `minimizeComment(OUTDATED)` with `PUT /pulls/{pr}/reviews/{id}` fallback on `COMMENTED`, scoped strictly to `<!-- ai-sdlc-review -->` | Call REST `dismissals` unconditionally on all stale reviews | GitHub API returns HTTP `422` when dismissing `COMMENTED` reviews, and fork PR tokens return `403`; layered dismissal + GraphQL error fallback + graceful `403` handles every PR topology. |

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Severity | Mitigation |
| :--- | :--- | :--- |
| **`mypy_path = "."` dual-module crash under editable install** | High | Set `mypy_path = ["src", "."]` in `pyproject.toml` during Track 0 and verify `uv run mypy src scripts`. |
| **GitHub PR `merge` commit SHA mismatch (`422` error)** | High | Pass `${{ github.event.pull_request.head.sha }}` rather than `$GITHUB_SHA` to `--commit-id`. |
| **Fork PR read-only `GITHUB_TOKEN` (`403`) or GraphQL non-minimizable `PullRequestReview`** | High | Implement HTTP `403` soft-warning handling in both `dismiss_stale_reviews` and `--publish`, paginate `per_page=100` across `>100` reviews, and fall back to `PUT /pulls/{pr}/reviews/{id}` when GraphQL returns `"errors"`. |
| **Multi-line AST call / multi-line `# nosec` miss** | Medium | Compute intersection across `[node.lineno, end_lineno]` in `added_lines` and verify quote-aware `# nosec` comments across all lines in `range(node.lineno, end_lineno + 1)`. |
| **Hardcoded `2.0.0` assertion in `test_bootstrap_e2e.py` or `bootstrap.sh` basename regex in `update-sdlc.sh`** | Medium | Preserve `"bootstrap_version"` JSON key while pointing `test_bootstrap_e2e.py` to `pyproject.toml`, and emit flat asset basenames (`bootstrap.sh` hashed from `$ROOT_DIR`) inside `dist/SHA256SUMS`. |
| **Unconfigured `auto` semantic mode broken by Ollama or sleep delays in tests** | High | Trigger `OllamaReviewer` in `auto` ONLY as 4th fallback when `OLLAMA_HOST` or `OLLAMA_MODEL` is explicitly set; confine retry sleep strictly to `429`/`5xx`/`URLError`/timeout with a mockable `_sleep` hook. |

---

## 6. Policy, Security & Quality Constraints

### 6.1 Secure API & Application Design Checklist (`SEC-01`–`SEC-24`)

Every item from `.agents/skills/secure-api-design/checklist.md` is evaluated explicitly:

| ID | Rule | Applicability & Design Verification |
| :--- | :--- | :--- |
| `SEC-01` | Password hashing (`argon2`/`bcrypt`) | **N/A** — CLI/library stores zero user accounts or passwords; `SEC-010` masks credential-bearing DSN passwords before logging/output. |
| `SEC-02` | JWT claims & signature validation | **N/A** — Tool does not issue or parse JWTs; `GITHUB_TOKEN` stays scoped in process memory and HTTP Authorization headers. |
| `SEC-03` | Rate limiting on auth/mutation endpoints | Bounded diff chunking (`max_total_chars = 240_000`) and single-pass `dismiss_stale_reviews` pagination (`per_page=100`) bound outbound requests; `2`-attempt backoff applies strictly to retryable `429`/`5xx`/`URLError`/timeout responses via mockable `_sleep`. |
| `SEC-04` | Secret-free startup & config | Provider keys and `GITHUB_TOKEN` load exclusively from environment variables; zero credentials committed in `pyproject.toml`, `uv.lock`, docs, or `bootstrap.sh`. |
| `SEC-05` | HTTPS & TLS enforced | `OllamaReviewer` allows `http://` strictly when explicitly configured (`http://127.0.0.1:11434` default loopback); all remote LLM/GitHub adapters enforce `https://`; `AST-008` rejects `verify=False`. |
| `SEC-06` | Server-owned authorization fields | **N/A** — Stateless CLI review engine; CI job uses least-privilege `pull-requests: write`, `contents: read`. |
| `SEC-07` | Resource ownership checks | `dismiss_stale_reviews` strictly checks `<!-- ai-sdlc-review -->` HTML marker and `commit_id != current_commit_id` before dismissing/minimizing reviews so human PR reviews can never be touched. |
| `SEC-08` | Fail-closed auth middleware | **N/A** — CLI/CI tool; missing keys under `--provider auto` soft-skip cleanly (`None`), while explicit `--provider <name>` or runtime errors with `--fail-on-semantic-error` fail closed (`exit 2`). |
| `SEC-09` | Token expiry & rotation | Stateless per-run `GITHUB_TOKEN` / provider keys via env vars; CI jobs inherit ephemeral Actions tokens. |
| `SEC-10` | Input validation at boundaries | Strict SemVer regex and flag validation in `scripts/release.sh`; URL scheme validation (`http`/`https` only) in `OllamaReviewer`; strict JSON response schema parsing (`parse_severity`) across semantic chunks. |
| `SEC-11` | Parameterized queries / no raw SQL | **N/A** — Zero SQL databases used; GraphQL mutation binds `$id: ID!` variables cleanly rather than string-interpolating IDs. |
| `SEC-12` | No `eval`/`exec`/`shell=True` | Enforced across changed Python hunks by `AST-001`, `AST-002`, `AST-003`, `AST-005` (`os.system`), `AST-006` (`pickle.load(s)`), `AST-007` (unsafe `yaml.load`); `scripts/release.sh` avoids `eval` and quotes all expansions (`"$VAR"`). |
| `SEC-13` | File path traversal containment | `DiffParser.resolve_diff_path` and `discover_branch_spec` enforce `REPO_ROOT.resolve()` containment (`docs/specs/` for discovered specs) and guard null bytes / binary files on disk reads. |
| `SEC-14` | PII & secret masking in logs | `_redact_error` shared across all `BaseSemanticReviewer` subclasses (`GeminiReviewer`, `ClaudeReviewer`, `OpenAIReviewer`, `OllamaReviewer`) strips API keys, bearer tokens, and auth parameters; `SecretScannerTool._redact_line` masks DSN passwords (`SEC-010`) and high-entropy secret values (`SEC-011`) before stdout/stderr/PR output. |
| `SEC-15` | Generic client error responses | Provider HTTP failures surface redacted status summaries without raw headers or credentials. |
| `SEC-16` | Sensitive field rejection | `Finding` messages and PR review bodies exclude unredacted secret substrings (`SEC-001..SEC-011`). |
| `SEC-17` | Encryption at rest | **N/A** — Ephemeral stateless analysis; no credential persistence on disk. |
| `SEC-18` | Data retention / cleanup | `scripts/release.sh` cleans temporary staging directories via `trap cleanup EXIT INT TERM` (`--dry-run` leaves zero `dist/` writes). |
| `SEC-19` | Strict CORS | **N/A** — CLI / GitHub Action hosting zero HTTP endpoints. |
| `SEC-20` | Security response headers | **N/A** — Zero HTTP servers hosted by `ai_sdlc`. |
| `SEC-21` | Audit logging on state changes | `scripts/release.sh` logs tag verification and checksum validation; `dismiss_stale_reviews` logs count of dismissed/minimized bot reviews without credentials. |
| `SEC-22` | Dependency & lockfile hygiene | Zero new mandatory third-party PyPI runtime dependencies; `uv.lock` pins build backend `hatchling` cleanly. |
| `SEC-23` | Ephemeral environment separation | Secrets passed strictly via CI/local env; `--dry-run` isolates checks to `mktemp -d` with zero tag/remote side effects. |
| `SEC-24` | Negative & boundary security test suite | Stage 3 unit/integration tests cover untouched human review preservation, `403` fork PR tolerance, `>100` pagination, GraphQL error fallback, invalid SemVer & dirty tree rejection in `release.sh`, non-HTTP Ollama scheme rejection, lowercase `aiza` rejection, DSN password masking, key redaction on HTTP errors, and zero-FP `SEC-011` lockfile/corpus gating. |

### 6.2 Verification & Quality Gates

- Track 0 exits 100% green on `make verify && make eval` before Tracks 1–4 fan out.
- Track 5 exits 100% green on `make verify && make eval`, `uv build`, `python3 scripts/build_bootstrap.py --check`, `python3 scripts/agent_surfaces.py check`, and `enable_stop_gate: true` (`0` net diff on `sdlc-guard.json`), with `mypy` error baseline strictly lower (`7` `src/agent/` errors eliminated).

---

## 7. Adversarial Review & Sign-Off

- [x] **Spec Adversarial Review Pass** — `adversarial-review` (Stage 2a) completed cleanly with `0` Blocker/Important unresolved findings (`reviewer: verifier`, Pass 1 `#158`, Pass 2 `#162` `VERDICT: pass`, `date: 2026-12-05`).
- [x] **Human Approval Gate** — Specification reviewed and promoted (`status: approved`, `approved_by: Maintainer`, `approved_on: 2026-12-05`) on explicit human chat instruction ("approved", 2026-12-05) prior to Stage 2b (`docs/plans/YYYY-MM-DD-installable-review-engine-plan.md`).
