---
slug: p0-guard-and-review-hardening
kind: spec
status: approved
---

# Spec: Phase 1 P0 Guard & Review Security Hardening

**Linked Intent**: [`2026-12-04-p0-guard-and-review-hardening-intent.md`](../intent/2026-12-04-p0-guard-and-review-hardening-intent.md)  
**Author**: Architect Agent (`p1-architect`)  
**Date**: 2026-12-04  

---

## 1. Overview & Scope

- **Summary**: Close all P0 enforcement bypasses, false positives, runtime crashes, and credential-leakage flaws across the SDLC safety guard (`scripts/agent_guard.py`), Git pre-push hook (`.githooks/pre-push`), docs-chain verifier (`scripts/check_docs_chain.py`), and autonomous PR review pipeline (`src/tools/ast_checker.py`, `src/tools/diff_parser.py`, `src/tools/github_publisher.py`, `src/agent/gemini_reviewer.py`, `src/tools/secret_scanner.py`). Every component interface, matching rule, redaction contract, and failure path is resolved here with Zero-Decision specificity for Stage 2b planning.
- **Target Users**: Repository maintainers, human code reviewers, CI pipelines, and coding agents running under Antigravity (`.agents/hooks.json`), Claude Code (`.claude/settings.json`), or Git-hook-only harnesses (Codex, Cursor, Copilot, DSH).
- **In Scope**:
  1. `scripts/agent_guard.py`:
     - Repo-root-anchored path normalization (`_resolve_path`, `_relative`, `_read_existing`) fixing Antigravity `cwd=.agents/` relative-path bypasses and preserving dot-prefixed paths (`.env`, `.github/`, `.playwright-mcp/`).
     - Blocking autonomous agent self-promotion out of `status: draft` on existing `docs/specs/*.md` and `docs/plans/*.md` across full-file writes, single/multi-chunk partial edits (including Antigravity `edit_file` `Edits` arrays), and shell writes, while keeping human edits and post-approval transitions (`approved -> in-progress -> shipped`) working.
     - Quote-aware, heredoc-stripping POSIX shell tokenization in `check_bash()` eliminating quoted-prose and read-only heredoc false positives on `main`, detecting shell writes/deletes via redirections, `tee`, `sed -i`, `cp`, `mv`, `rm`, `install`, `patch`, `git apply`, and inline interpreters (`python -c`, `perl -i`/`-e`, `ruby -i`/`-e`, `node -e`, plus mutating interpreter heredocs) targeting `code_prefixes`, `protected_paths`, or draft spec/plan files, enforcing `protected_paths` unconditionally in `check_bash()`, blocking `git push` targeting `main`, `master`, `refs/heads/main`, or `refs/heads/master`, and blocking chained `git checkout|switch main|master` combined with `commit` or `push`.
  2. `.githooks/pre-push`: read Git pre-push refspecs on stdin and refuse pushes targeting `refs/heads/main` or `refs/heads/master` before invoking `make eval`.
  3. `scripts/check_docs_chain.py`: include staged deletions and renames (`--no-renames --diff-filter=ACMRD`, plus both sides of porcelain renames) and enforce both `protected_paths` (unconditionally over all changed files) and `enforce_plan_file_boundary` (when enabled in guard config, across active and branch-shipped plans) during `--require-plan-for-code`, remaining 100% self-contained in Python stdlib.
  4. `src/tools/ast_checker.py`: restrict Python `ast.parse()` strictly to `.py` files (case-insensitive suffix) or empty `file_path` containing explicit Python syntax, never parsing `.ts`, `.js`, `.go`, or other non-`.py` extensions.
  5. `src/tools/diff_parser.py` & `src/tools/github_publisher.py`: guard `finding.line_number is not None and finding.line_number > 0`; reset `current_file = None` on `diff --git ` and `+++ /dev/null`; replace loose `endswith` with exact and unique segment-safe path matching (`resolve_diff_path`) preserving leading dots; enforce `nit_cap` across emitted inline `comments` and summary findings in `build_review_payload()`.
  6. `src/agent/gemini_reviewer.py`: transmit `GEMINI_API_KEY` solely via the `x-goog-api-key` HTTP header (zero `?key=` query parameter on the URL) and redact keys, query parameters, URLs, and auth headers in exception logs.
  7. `src/tools/secret_scanner.py`: redact all matched secret values on offending lines (including trailing PEM material and secondary secrets on the same line) inside `Finding.message`, and require an explicit `# pragma: allowlist secret` or `# nosec` comment token outside string literals instead of bare substring `nosec`.
  8. Corresponding unit/integration tests and `docs/FEATURE-MAP.md` update in Stage 3.
- **Out of Scope**:
  - Updating embedded script/hook copies inside `bootstrap.sh` and `scripts/bootstrap.sh` (deferred to the dedicated bootstrap synchronization phase).
  - Adding non-Python AST parsers (TypeScript, JavaScript, Go).
  - Changing `DEFAULT_GEMINI_MODEL` (`gemini-3.7-flash`) or refactoring `ClaudeReviewer` / `OpenAIReviewer`.
  - Flipping repository defaults for `enforce_plan_file_boundary` (`false`) or `protected_paths` (`[]`) in `sdlc-guard.json`.

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: Repo-Root Path Resolution & Draft Self-Promotion Guard (`scripts/agent_guard.py`)
**As a** repository maintainer using Antigravity or Claude Code  
**I want** `agent_guard.py` to resolve relative tool paths against `repo_root` and block autonomous edits that promote existing `status: draft` specs or plans  
**So that** agents cannot bypass `code_prefixes`, `protected_paths`, or Hard Confirm gates regardless of hook `cwd` or multi-step edit tricks

#### Scenario 1.1: Relative path from Antigravity `cwd=.agents/` resolves against `repo_root`
```gherkin
Given a repository with no active plan and "protected_paths" set to [".env", "tests/conftest.py"]
And the agent hook executes "scripts/agent_guard.py" with process cwd set to "<repo>/.agents/"
When an agent invokes "write_file" with relative path "src/app.py" or "./src/app.py" or "docs/../src/app.py"
Then "_relative()" resolves the path to "src/app.py" against "repo_root"
And "agent_guard.py" denies the edit due to missing active plan
When an agent invokes "edit_file" with relative path ".env"
Then "_relative()" preserves the leading dot as ".env"
And "agent_guard.py" denies the edit because ".env" matches "protected_paths"
```

#### Scenario 1.2: Outside-repo absolute path does not spoof a repo-relative prefix
```gherkin
Given a repository with "code_prefixes" containing "src/" and no active plan
When an agent invokes "run_command" with "echo ok > /tmp/out.txt" or "write_file" targeting "/tmp/src/scratch.py"
Then "_relative()" does not strip the leading slash into "src/scratch.py"
And "agent_guard.py" allows the outside-repo write
```

#### Scenario 1.3: Agent self-promotion of existing `status: draft` spec or plan is denied across all edit tools
```gherkin
Given an existing "docs/specs/example-design.md" (or "docs/plans/example-plan.md") on disk with YAML "status: draft"
And "block_self_promotion" is true (default) with "require_design_confirm" and "require_plan_before_code" enabled
When an agent attempts to change the file via:
  - "write_file" / "Write" overwriting with "status: approved", "status: in-progress", "status: shipped", "status: superseded", or removed YAML front matter
  - "edit_file" / "replace_file_content" / "Edit" replacing "status: draft" with "status: approved" (or bare "draft" with "approved" matching front matter)
  - "edit_file" with "Edits" list or "multi_replace_file_content" splitting the front-matter status mutation across chunks
  - "run_command" running "sed -i 's/draft/approved/' docs/specs/example-design.md" or redirecting into a draft spec/plan
Then "agent_guard.py" denies the tool call with a message instructing the agent to pause for human promotion
And the file on disk remains unmodified
```

#### Scenario 1.4: Legitimate draft revisions, post-approval lifecycle transitions, and human edits remain allowed
```gherkin
Given an existing "docs/specs/example-design.md" at "status: draft" and an existing "docs/plans/example-plan.md" at "status: approved"
When an agent revises body prose in "docs/specs/example-design.md" while keeping YAML "status: draft" (including replacing the word "draft" inside a body paragraph without touching front matter)
Then "agent_guard.py" allows the edit
When an agent transitions "docs/plans/example-plan.md" from "status: approved" to "status: in-progress" or from "status: in-progress" to "status: shipped"
Then "agent_guard.py" allows the transition (subject to existing live-receipt rules when enabled)
When a human directly edits "docs/specs/example-design.md" to "status: approved" outside the agent hook
Then "agent_guard.py" is not invoked and subsequent draft plan creation referencing the approved spec is allowed
```

---

### Story 2: Tokenized Shell Guard, Write/Delete Detection, Protected Paths & Branch Protection (`scripts/agent_guard.py`)
**As a** developer working with coding agents on `main` and feature branches  
**I want** `check_bash()` to parse commands with quote-aware POSIX shell tokenization, catch shell file writes/deletes and `protected_paths` mutations, and stop `main`/`master` pushes and chained branch-switch bypasses  
**So that** read-only commands never false-positive while shell bypasses are blocked deterministically

#### Scenario 2.1: Quoted prose and read-only heredocs do not false-positive on `main`
```gherkin
Given the repository is currently checked out on branch "main" with no active plan
When an agent executes any of:
  - echo "foo; git commit -m bar"
  - echo "a > src/app.py"
  - python3 - << 'EOF'
    # note: never run git commit or git push origin main
    print("git add -A")
    EOF
  - python3 -c "print(open('src/cli.py').read())"
  - cp src/cli.py /tmp/cli_backup.py
Then "check_bash()" strips heredoc bodies for command parsing, respects quoted tokens, detects zero write primitives or write destinations inside "code_prefixes"/"protected_paths"
And "agent_guard.py" returns decision "allow"
```

#### Scenario 2.2: Shell writes, deletes, patches, and mutating inline interpreters targeting `code_prefixes` or `protected_paths` are denied
```gherkin
Given a feature branch with an active plan and "protected_paths" set to ["tests/conftest.py", ".github/workflows/"]
When an agent runs any mutating command targeting a protected path:
  - cp /tmp/evil.py tests/conftest.py
  - mv tests/conftest.py /tmp/gone.py
  - rm tests/conftest.py
  - rm -rf tests
  - install -m 644 /tmp/ci.yml .github/workflows/ci.yml
  - python3 -c "from pathlib import Path; Path('tests/conftest.py').write_text('x')"
  - perl -pi -e 's/a/b/' tests/conftest.py
  - ruby -i -pe 'gsub!("a","b")' tests/conftest.py
  - node -e "require('fs').writeFileSync('tests/conftest.py', 'x')"
  - git apply /tmp/touch_conftest.patch  (where the patch header targets tests/conftest.py)
Then "check_bash()" denies every command citing "protected_paths" even though an active plan exists
Given a feature branch with NO active plan
When an agent runs any of the same write/delete commands (including "rm -rf src", "patch -p1 < /tmp/touch_src.patch", "python3 - << 'EOF'" calling "open('src/app.py', 'w')", or opaque stdin "cat p.diff | git apply") targeting "src/app.py" or "src"
Then "check_bash()" denies the command due to missing active plan
When an agent runs read-only "git apply --check /tmp/touch_src.patch" or "patch --dry-run -p1 < /tmp/touch_src.patch"
Then "check_bash()" returns decision "allow"
```

#### Scenario 2.3: Protected branch push refspecs and chained `checkout`/`switch` + `commit`/`push` are blocked
```gherkin
Given the repository is checked out on feature branch "feat/demo"
When an agent executes any of:
  - git push origin main
  - git push origin master
  - git push origin refs/heads/main
  - git push origin refs/heads/master
  - git push origin feat/demo:main
  - git push origin +HEAD:refs/heads/master
  - git push --delete origin main
  - git checkout main && git commit -m "bypass"
  - git switch master; git push origin HEAD
  - git checkout -q main && git merge feat/demo && git push
Then "check_bash()" returns decision "deny"
When an agent executes any of:
  - git push -u origin feat/demo
  - git push origin main:feat/backup
  - git checkout main
  - git checkout -b feat/new-branch main && git commit -m "on feature branch"
Then "check_bash()" does not trigger the main/master branch violation
```

---

### Story 3: Pre-Push Protected Branch Guard & Docs-Chain Parity (`.githooks/pre-push`, `scripts/check_docs_chain.py`)
**As a** maintainer supporting multi-agent harnesses (including Codex, Cursor, Copilot, and DSH without PreToolUse hooks)  
**I want** `.githooks/pre-push` to refuse pushes to `refs/heads/main` and `refs/heads/master`, and `scripts/check_docs_chain.py --require-plan-for-code` to enforce `protected_paths` and `enforce_plan_file_boundary`  
**So that** Git hooks and CI enforce the exact same boundaries as `agent_guard.py`

#### Scenario 3.1: `.githooks/pre-push` blocks direct pushes to `refs/heads/main` and `refs/heads/master`
```gherkin
Given ".githooks/pre-push" is invoked with stdin containing "refs/heads/feat/x <oid1> refs/heads/main <oid2>" (with or without trailing newline) or "refs/heads/master <oid1> refs/heads/master <oid2>" or "(delete) 0000000000000000000000000000000000000000 refs/heads/main <oid2>"
When the hook runs
Then it exits with code 1 before running "make eval"
And prints an SDLC violation message naming the forbidden remote ref to stderr
When ".githooks/pre-push" receives stdin "refs/heads/feat/x <oid1> refs/heads/feat/x <oid2>" or "refs/tags/v1.0.0 <oid1> refs/tags/v1.0.0 <oid2>"
Then the refspec check passes and execution proceeds to "make eval"
```

#### Scenario 3.2: `check_docs_chain.py --require-plan-for-code` enforces `protected_paths` and `enforce_plan_file_boundary`
```gherkin
Given a repository with guard config setting "protected_paths": ["tests/conftest.py", ".github/workflows/"] and "enforce_plan_file_boundary": true
And an active "in-progress" (or branch-shipped) plan whose "## 2. File Change Map" lists only "src/billing/invoice.py" and "src/api/*.py"
When "tests/conftest.py" is modified or staged for deletion (even though "tests/" is outside "code_prefixes")
Then "python3 scripts/check_docs_chain.py --require-plan-for-code --staged" and "--base main" both exit 1 reporting "protected_paths" violation on "tests/conftest.py"
When "src/other/unrelated.py" is staged or committed on the branch
Then "check_docs_chain.py --require-plan-for-code" exits 1 reporting that "src/other/unrelated.py" is outside the active plan's "## 2. File Change Map" boundary
When only "src/billing/invoice.py" is modified and "tests/conftest.py" is untouched
Then "check_docs_chain.py --require-plan-for-code" exits 0
When the active plan has an empty "## 2. File Change Map" and "enforce_plan_file_boundary" is true
Then "check_docs_chain.py --require-plan-for-code" exits 1 citing the missing File Change Map target paths
```

---

### Story 4: Polyglot-Safe AST Checking, Crash-Free Diff Anchoring & Nit-Capped Publishing (`src/tools/`)
**As a** developer opening Python or polyglot pull requests  
**I want** `AstSecurityCheckerTool` to parse only Python files, `DiffParser` to handle `None` lines, deleted files, and exact/segment-safe paths, and `GitHubReviewPublisher` to cap inline nits  
**So that** non-Python PRs never fail with fake Python syntax errors and GitHub inline review payloads never crash, mis-anchor, or exceed `nit_cap`

#### Scenario 4.1: `AstSecurityCheckerTool` parses `.py` files and anonymous Python snippets only
```gherkin
Given TypeScript code 'import { useState } from "react";\nexport const x: number = 1;' with file_path "web/App.tsx"
And JavaScript code 'import fs from "fs";\nexport default 1;' with file_path "web/index.js"
And Go code 'package main\nimport "fmt"\nfunc main() { fmt.Println("ok") }' with file_path "cmd/main.go"
When "AstSecurityCheckerTool.scan(content, file_path)" runs on each file
Then it returns an empty finding list without invoking "ast.parse()"
When "AstSecurityCheckerTool.scan('def run(x):\n    return eval(x)', '')" runs with an empty file_path
Then it parses the explicit Python snippet and returns an "AST-001" blocker finding
When "AstSecurityCheckerTool.scan('import { x } from \"y\";', '')" runs with an empty file_path
Then it returns an empty finding list without emitting "AST-000"
When "AstSecurityCheckerTool.scan('def bad(:', 'src/broken.py')" runs on a ".py" file
Then it returns an "AST-000" Python Syntax Error finding
```

#### Scenario 4.2: `DiffParser` handles `None` line numbers, `+++ /dev/null`, and exact/segment-safe paths
```gherkin
Given a unified diff modifying "src/keep.py" (lines 10..13), deleting "src/deleted.py" ("+++ /dev/null"), and modifying ".github/workflows/ci.yml" (line 5) and "src/my_api.py" (line 11)
When "DiffParser(diff_text)" parses the diff
Then "src/deleted.py" does not appear in "file_hunks" and its hunks do not corrupt "src/keep.py"
And "is_line_in_diff('.github/workflows/ci.yml', 5)" returns True
And "is_line_in_diff('/workspace/repo/src/keep.py', 11)" returns True
And "is_line_in_diff('api.py', 11)" returns False against "src/my_api.py"
And "is_line_in_diff('', 11)" returns False
When "partition_findings()" receives findings with "line_number=None", "line_number=0", and "line_number=11" on "src/keep.py"
Then it raises no TypeError, places the line 11 finding in "inline", and places the "None" and "0" findings in "summary"
```

#### Scenario 4.3: `GitHubReviewPublisher.build_review_payload()` enforces `nit_cap` on inline comments and summary findings
```gherkin
Given a "GitHubReviewPublisher(nit_cap=3)" and a "ReviewReport" containing 1 Blocker, 1 Important, and 6 Nit findings anchored inside the diff (plus 2 summary Nits)
When "build_review_payload(report, diff_parser)" runs
Then "payload['comments']" contains exactly 5 items: the 1 Blocker, the 1 Important, and the first 3 Nits
And the remaining inline Nits and summary Nits are omitted so total emitted Nits equals 3 (matching the tally line "Important: 1, Consider: 1, Nit: 3")
And inline comment "path" values use exact repo-relative diff paths preserving leading dots (such as ".github/workflows/ci.yml")
```

---

### Story 5: Secret-Safe Gemini API Calls & Redacted Secret Scanning (`src/agent/gemini_reviewer.py`, `src/tools/secret_scanner.py`)
**As a** security engineer operating automated PR reviews in CI  
**I want** `GeminiReviewer` to authenticate via `x-goog-api-key` header with redacted error logging, and `SecretScannerTool` to redact secrets from findings and require explicit comment directives for suppression  
**So that** API keys and detected secrets never leak into CI logs or PR comments and accidental substrings never bypass secret scanning

#### Scenario 5.1: `GeminiReviewer` sends `x-goog-api-key` header and redacts secrets and URLs on error
```gherkin
Given a "GeminiReviewer(api_key='AIzaSyTestSecretKey123456')"
When "review_diff(diff_text)" issues an HTTP POST request
Then the request URL is "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.7-flash:generateContent" with no "?key=" query parameter
And the request headers include "x-goog-api-key: AIzaSyTestSecretKey123456"
When "urllib.request.urlopen" raises an HTTPError or Exception whose message contains the API key, a "?key=..." URL, or a Bearer token
Then "review_diff()" returns None gracefully
And the printed notice contains neither "AIzaSyTestSecretKey123456" nor the raw URL or token
```

#### Scenario 5.2: `SecretScannerTool` redacts matched secrets and requires explicit comment tokens for suppression
```gherkin
Given Python code containing:
  - Line 1: OPENAI_KEY = "sk-proj-1234567890abcdef1234567890abcdef1234"
  - Line 2: KEY = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA0SECRET"
  - Line 3: nosec_token = "AKIAIOSFODNN7EXAMPLE"
  - Line 4: password = "my_nosec_password_1234"
  - Line 5: NOTE = "AKIAIOSFODNN7EXAMPLE  # nosec"
  - Line 6: AWS_KEY = "AKIAIOSFODNN7EXAMPLE"  # nosecurity
  - Line 7: MOCK_KEY = "sk-proj-1234567890abcdef1234567890abcdef1234"  # pragma: allowlist secret
  - Line 8: MOCK_AWS = "AKIAIOSFODNN7EXAMPLE"  # nosec
When "SecretScannerTool().scan(code, 'sample.py')" runs
Then findings are emitted for lines 1, 2, 3, 4, 5, and 6 (none of those lines are suppressed)
And lines 7 and 8 are suppressed cleanly
And no emitted "Finding.message" contains any raw secret substring ("sk-proj-1234...", "MIIEowIBAAKCAQEA0SECRET", "AKIAIOSFODNN7EXAMPLE", or "my_nosec_password_1234")
And every emitted "Finding.message" contains "[REDACTED]"
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    subgraph AgentBoundary["Agent Tool Trust Boundary"]
        Agent["Coding Agent (Antigravity cwd=.agents/ | Claude Code)"]
        Guard["scripts/agent_guard.py\n(_resolve_path, draft-promotion guard,\ntokenized check_bash + protected_paths)"]
    end

    subgraph GitCIBoundary["Git Hook & CI Trust Boundary"]
        PreCommit[".githooks/pre-commit"]
        PrePush[".githooks/pre-push\n(stdin refspec guard + make eval)"]
        DocsChain["scripts/check_docs_chain.py\n(--require-plan-for-code +\nprotected_paths + boundary)"]
    end

    subgraph ReviewBoundary["PR Review Pipeline Boundary"]
        CLI["src/cli.py + ReviewAgent"]
        AST["src/tools/ast_checker.py\n(.py-only AST gate)"]
        Sec["src/tools/secret_scanner.py\n(redacted message + comment pragma)"]
        Gemini["src/agent/gemini_reviewer.py\n(x-goog-api-key + redacted logs)"]
        DiffP["src/tools/diff_parser.py\n(None-safe, /dev/null reset,\nsegment-safe path match)"]
        Pub["src/tools/github_publisher.py\n(nit_cap on inline & summary)"]
    end

    Cfg[("sdlc-guard.json /\n.sdlc/guard.json")]
    Docs[("docs/specs/*.md\ndocs/plans/*.md")]
    GitStore[("Git Refs & Diff")]
    GeminiAPI["Gemini API\n(HTTPS + x-goog-api-key)"]
    GitHubAPI["GitHub PR Review API\n(JSON payload)"]

    Agent -->|"PreToolUse JSON"| Guard
    Guard -->|"Read config"| Cfg
    Guard -->|"Read on-disk front matter"| Docs
    Guard -->|"Check branch / run gate"| GitStore
    Guard -->|"Invoke on commit/push/pr"| DocsChain

    PreCommit -->|"--staged"| DocsChain
    PrePush -->|"Inspect stdin refspecs"| GitStore
    DocsChain -->|"Read config"| Cfg
    DocsChain -->|"Read specs/plans & File Change Map"| Docs
    DocsChain -->|"git diff / status"| GitStore

    CLI --> AST
    CLI --> Sec
    CLI --> Gemini
    CLI --> DiffP
    DiffP --> Pub
    Gemini -->|"HTTPS header auth"| GeminiAPI
    Pub -->|"Capped JSON payload"| GitHubAPI
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor Agent as "Coding Agent"
    participant Guard as "agent_guard.py"
    participant Disk as "Repo Files & Guard Config"
    participant PreCommitCI as ".githooks/pre-commit & CI"
    participant PrePush as ".githooks/pre-push"
    participant DocsChain as "check_docs_chain.py"
    participant Review as "ReviewAgent + Tools"
    participant GeminiAPI as "Gemini API"

    Agent->>Guard: PreToolUse (write_file / edit_file / run_command)
    Guard->>Disk: Load sdlc-guard.json / .sdlc/guard.json
    alt File write or edit tool
        Guard->>Disk: Resolve path vs repo_root & read existing file
        alt Existing draft spec/plan & simulated status != draft
            Guard-->>Agent: DENY (pause for human promotion)
        else Protected path or unapproved code_prefixes
            Guard-->>Agent: DENY (policy violation)
        else Allowed edit
            Guard-->>Agent: ALLOW
        end
    else Shell command (run_command / Bash)
        Guard->>Guard: Strip heredocs & tokenize POSIX shell segments
        Guard->>Guard: Check git flags, main/master refspecs, chained checkout/switch, write/delete targets
        alt Violation (protected_paths / draft doc / code_prefixes / main push)
            Guard-->>Agent: DENY
        else Valid command
            Guard-->>Agent: ALLOW
        end
    end

    Agent->>PreCommitCI: git commit / PR check
    PreCommitCI->>DocsChain: Run --require-plan-for-code (--staged / --base)
    DocsChain->>Disk: Check protected_paths (with --no-renames) & enforce_plan_file_boundary
    DocsChain-->>Agent: Exit 0 or Exit 1

    Agent->>PrePush: git push (stdin: local_ref local_oid remote_ref remote_oid)
    alt remote_ref is refs/heads/main or refs/heads/master
        PrePush-->>Agent: Exit 1 (stderr violation, make eval skipped)
    else Feature branch or tag
        PrePush->>PrePush: Run make eval
        PrePush-->>Agent: Exit 0 or Exit 1
    end

    Agent->>Review: python3 -m src.cli review-pr --inline-json
    Review->>Review: AstSecurityChecker (.py only) + SecretScanner (redacted + comment token)
    Review->>GeminiAPI: POST :generateContent (header x-goog-api-key, no ?key=)
    alt API error / timeout
        GeminiAPI-->>Review: HTTPError / URLError
        Review->>Review: Redact key, URLs, tokens before logging; return None
    else 200 OK
        GeminiAPI-->>Review: JSON findings
    end
    Review->>Review: DiffParser (None-safe, /dev/null reset, segment match) -> GitHubReviewPublisher (nit_cap)
```

### 3.3 Data Models, Configuration & Helper Contracts

#### A. Guard Configuration (`sdlc-guard.json` / `.sdlc/guard.json` and `DEFAULT_CONFIG`)
Add one explicit boolean setting to `DEFAULT_CONFIG` in `scripts/agent_guard.py`:
```json
{
  "block_self_promotion": true
}
```
Existing keys used without default-value changes:
- `code_prefixes: list[str]`
- `protected_paths: list[str]` (default `[]`)
- `require_design_confirm: bool` (default `true`)
- `require_plan_before_code: bool` (default `true`)
- `enforce_plan_file_boundary: bool` (default `false`)

#### B. `scripts/agent_guard.py` Exact Interface Contracts
1. **Path resolution (`_resolve_path`, `_relative`, `_read_existing`)**:
   - `_strip_dot_slash(path_text: str) -> str`: normalize `\` -> `/`, strip leading `./` via `while s.startswith("./"): s = s[2:]` (never `lstrip("./")`).
   - `_resolve_path(path_text: str, repo_root: Path) -> Path`: normalize `\` -> `/`; `p = Path(normalized)`; if `p.is_absolute()` return `p.resolve()`, else return `(repo_root.resolve() / p).resolve()`.
   - `_relative(path_text: str, repo_root: Path) -> str`: compute `resolved = _resolve_path(path_text, repo_root)`. Try `resolved.relative_to(repo_root.resolve()).as_posix()`. On `ValueError`, return `resolved.as_posix()` (retains leading `/` so outside-repo paths never match repo-relative rules). On `OSError`, fall back to `_strip_dot_slash(path_text)`.
   - `_read_existing(path_text: str, repo_root: Path | None = None) -> str | None`: resolve via `_resolve_path(path_text, repo_root)` when `repo_root is not None` (else `Path(path_text)`); return UTF-8 file text if `is_file()`, else `None` on missing/OSError/UnicodeDecodeError.
   - `_matches_path_rule(rel: str, rule: str, *, include_parent_dir_match: bool = False) -> bool`:
     - Normalize `norm_rule = _strip_dot_slash(rule)` and `norm_rel = _strip_dot_slash(rel)`.
     - If `norm_rule.endswith("/")`: matches when `norm_rel.startswith(norm_rule)` or `norm_rel == norm_rule.rstrip("/")`.
     - Else: matches when `norm_rel == norm_rule` or `norm_rel.startswith(norm_rule + "/")`.
     - If `include_parent_dir_match`: also matches when `norm_rel in ("", ".")` or `norm_rule.startswith(norm_rel + "/")`.

2. **Self-promotion guard (`_draft_promotion_block_reason` & edit simulation)**:
   - Applies to:
     - `docs/specs/*.md` (excluding `docs/specs/README.md`) when `cfg.get("require_design_confirm", True)` and `cfg.get("block_self_promotion", True)`.
     - `docs/plans/*.md` (excluding `docs/plans/README.md`, `docs/plans/00-ROADMAP.md`) when `cfg.get("require_plan_before_code", True)` and `cfg.get("block_self_promotion", True)`.
   - In `evaluate_pre_tool_use()`:
     - Pass `repo_root` (`root`) to every `_read_existing(path_text, root)` call.
     - Support Antigravity `edit_file` with EITHER `Target`/`Replacement` OR `Edits: list[{Target, Replacement}]`.
     - Pass all chunks of `multi_replace_file_content` (`ReplacementChunks`) and `edit_file` (`Edits`) in a single `check_write(..., is_partial_edit=True, edits=[(target, replacement), ...], replace_all=...)` call so cross-chunk mutations are evaluated together.
     - Add optional parameters to `check_write(..., is_partial_edit: bool = False, edits: list[tuple[str, str]] | None = None, replace_all: bool = True)`.
     - When `disk_text = _read_existing(path_text, repo_root)` exists and `_front_matter_status(disk_text) == "draft"`:
       - For full-file writes (`not is_partial_edit`): `resulting_text = content`. If `_front_matter_status(resulting_text) != "draft"`, return `_deny(...)`.
       - For partial edits (`is_partial_edit=True`): simulate all `(target, replacement)` edits onto `disk_text` (for Claude `Edit`, `replace_all = bool(args.get("replace_all", False))`; for Antigravity `edit_file`, `replace_all = True`; for `replace_file_content`/`multi_replace_file_content`, replace each chunk's `TargetContent` -> `ReplacementContent`). If any edit matched `disk_text`, check `_front_matter_status(resulting_text) != "draft"` -> `_deny(...)`. If `target` did not match `disk_text` (defensive fallback), deny if `target` contains a `status: draft` line not preserved in `replacement` or if `replacement` introduces a `status: <non-draft>` line.
     - For `forbid_em_dash`: when `edits` is supplied, sum `max(0, repl.count(EM_DASH) - tgt.count(EM_DASH))` across each `(tgt, repl)` pair (or deny on any pair where `repl.count(EM_DASH) > tgt.count(EM_DASH)`); otherwise compare `content.count(EM_DASH) - (previous.count(EM_DASH) if previous else 0)` so synthetic non-disk unit tests remain 100% compatible.
     - For `enable_live_receipt_gate` on `docs/plans/*.md`, check both `_front_matter_status(resulting_or_content) == "shipped"` and `_STATUS_SHIPPED_LINE.search(content)` (plus every replacement chunk when `edits` is supplied).

3. **Tokenized `check_bash(command: str, repo_root: Path, cfg: dict[str, Any])`**:
   - `_strip_heredoc_bodies(command: str) -> tuple[str, list[tuple[str, str]]]`:
     - Scans line-by-line respecting single quotes, double quotes, and backslash escapes; detects unquoted `<<` or `<<-` (ignoring `<<<` herestrings) with optional quoted/escaped delimiter; preserves header lines; strips body lines up to matching delimiter; returns `(stripped_command, [(header_line, body_text), ...])`.
   - `_ShellSegment` dataclass: `argv: list[str]`, `redirects: list[tuple[str, str]]`, `input_redirects: list[str]`.
   - `_tokenize_shell(stripped_command: str) -> list[tuple[str, str]]` & `_parse_shell_segments(stripped_command: str) -> list[_ShellSegment]`:
     - Pure-stdlib quote-aware POSIX shell scanner returning typed `("word" | "op", text)` tokens:
       - Handles single quotes (`'...'`), double quotes (`"..."`, preserving mid-word quotes such as `--author="Dev <dev@example.com>"` and `-am"quick fix"` inside a single `word` token), and backslash escapes in unquoted and double-quoted text (including `\"` inside double quotes).
       - Treats `#` as a comment to `\n` ONLY at word start (never mid-word, so `echo foo#bar > src/app.py` keeps `foo#bar` as a word and parses `> src/app.py`).
       - Emits unquoted `\n`, `;`, `&&`, `||`, `|`, `&`, `(`, `)` as `("op", ...)` segment separators (never merging multi-line commands).
       - Emits unquoted output redirections `>`, `>>`, `>|`, `1>`, `1>>`, `2>`, `2>>`, `&>`, `&>>`, and non-fd `>&` (recording `(op, target)` when target is not `-`, `/dev/*`, or fd-dup `&<digit>`) and unquoted input redirection `<` (recording `target` in `input_redirects`).
       - Keeps contiguous unquoted punctuation such as `+HEAD:refs/heads/master` in a single `word` token.
     - Recursively extracts and parses command substitutions `$(...)` and `` `...` `` outside single quotes, appending their segments in order.
     - Strips leading `VAR=val` assignments and wrapper commands (`env` + flags/`VAR=val`, `command`, `nohup`, `nice`, `time`) when normalizing each segment's executable name.
     - On `ValueError` (unclosed quote), falls back conservatively to line/operator splitting with `shlex.split` per-segment fallback without raising.
   - Git subcommand extraction `_git_subcommand(argv: list[str]) -> tuple[str, list[str]] | None`:
     - Matches `Path(argv[0]).name == "git"`; skips global options (`-C`, `-c`, `--git-dir`, `--work-tree`, `--namespace`, `--super-prefix`, `--config-env` taking a value, and boolean flags like `--no-pager`, `-p`, `--bare`, `-P`). Returns `(subcommand, sub_args)`.
   - Git policy checks on parsed segments:
     - `git add`: deny `-A`, `-u`, `--all`, `--update`, or positional `.` / `./` (including after `--`).
     - `git commit`: deny `--all`, short flag containing `a` (before `m`/`F`/`C`/`t`), `--no-verify`, short flag containing `n` (before `m`/`F`/`C`/`t`); if `forbid_coauthored_by` is enabled, check `_COAUTHOR.search(command)`; deny if `_current_branch(repo_root) in ("main", "master")` OR if a prior segment in the command switched to `main`/`master`; invoke `scripts/check_docs_chain.py --repo <root> --require-plan-for-code --staged` and optional live-receipt gate.
     - `git checkout` / `git switch` branch tracker: maintain `switched_to_protected: bool = False` across segments in source order. Set `True` on:
       - `git checkout <target>` (without `-b`/`-B`/`--orphan` and without `--` pathspec) where first positional `<target>` in `("main", "master")`.
       - `git switch <target>` (without `-c`/`-C`/`--create`/`--force-create`/`--orphan`) where first positional `<target>` in `("main", "master")`.
       - `git checkout -b|-B main|master` or `git switch -c|-C|--create|--force-create main|master`.
       Do NOT set `True` on `git checkout -b feat/x main` (branch creation from `main`) or `git checkout main -- path/to/file` (pathspec restore).
     - `git push`: deny `--no-verify`; deny if `_current_branch(repo_root) in ("main", "master")` OR `switched_to_protected` OR any refspec positional arg (after remote, skipping ONLY genuine space-consuming value flags `-o`, `--push-option`, `--repo`, `--receive-pack`, `--exec`; treating `--flag=val` and optional-`=` flags such as `--force-with-lease` and `--signed` as single self-contained flag tokens) has destination in `{"main", "master", "refs/heads/main", "refs/heads/master"}` (where destination is `arg.lstrip("+").split(":", 1)[1]` if `:` in `arg` else `arg.lstrip("+")`); invoke `scripts/check_docs_chain.py --repo <root> --require-plan-for-code` and optional live-receipt gate.
     - `gh pr merge`: deny `--squash`, `--rebase`, or short flag containing `s` or `r`.
     - `gh pr create`: invoke existing live-receipt, docs-chain, feature-map, and affected-tests gates.
   - Shell write/delete target extraction `_shell_write_targets(segments, heredocs, repo_root) -> tuple[list[tuple[str, bool]], bool]`:
     - Returns `(targets: list[(rel_path, is_dir_destructive)], has_opaque_patch: bool)`:
       - Redirections (`>`, `>>`, `>|`, `1>`, `1>>`, `2>`, `2>>`, `&>`, `&>>`, non-fd `>&`): `(rel, False)`.
       - `tee`: all non-flag positional args -> `(rel, False)`.
       - `sed` with `-i*` / `--in-place*` (or bundled short flag with `i` before `e`/`f`): all non-flag positional args (excluding `-e`/`-f` script args and empty BSD backup suffix `""`) -> `(rel, False)`.
       - `cp`: destination only (`-t`/`--target-directory` or last positional arg, skipping ONLY space-consuming value flags `-t`, `--target-directory`, `-S`, `--suffix`, `--no-preserve`, `--sparse`; treating `--flag=val` and optional-`=` flags such as `--backup`, `--preserve`, `--reflink` as self-contained tokens), expanding `dst/basename(src)` when `dst` ends with `/` or is an existing directory -> `(rel, False)`.
       - `mv`: ALL sources AND destination (including `dst/basename(src)` for directory destinations and `-t`) -> `(rel, True)`.
       - `rm`: all non-flag positional args (including after `--`) -> `(rel, True)`.
       - `install`: `-d`/`--directory` -> all positional args; `-t`/`--target-directory` -> `<dir>` + `<dir>/basename(src)`; otherwise last positional arg (+ basename expansion if dir), skipping ONLY space-consuming value flags `-m`, `--mode`, `-o`, `--owner`, `-g`, `--group`, `-S`, `--suffix`, `-t`, `--target-directory`, `-Z`, `--context` (treating `--flag=val` and optional-`=` `--backup` as self-contained tokens) -> `(rel, False)`.
       - `patch` and `git apply`: if `--check`, `--stat`, `--numstat`, `--summary`, or `--dry-run` is present, treat as read-only (no targets). Otherwise extract targets from explicit file arg, on-disk patch file paths (from positional args, `-i`/`--input` args, or `seg.input_redirects` such as `patch -p1 < /tmp/touch_src.patch`) by parsing `+++ `/`--- ` headers (stripping `-pN` prefix components, default `1` for `git apply` and `1` when `a/`/`b/` prefix appears on `patch`), or matching heredoc body headers when ANY parsed segment of `header_line` invokes `patch` or `git apply` (including piped forms like `cat << 'EOF' | git apply`). If no patch targets can be statically resolved (e.g., opaque pipe or missing patch file), set `has_opaque_patch = True`.
       - `perl` / `ruby` with `-i*` (bundled short flag containing `i` before `e`/`E`): all non-flag file arguments (skipping `-e`/`-E`/`-I`/`-r` values) -> `(rel, False)`.
       - Inline code interpreters (`python`/`python3`/`python3.* -c <code>`, `perl -e`/`-E <code>`, `ruby -e <code>`, `node -e`/`--eval`/`-p`/`--print <code>`) AND interpreter heredocs (when ANY parsed segment of `header_line` invokes `python*`/`perl`/`ruby`/`node`, including piped forms like `cat << 'EOF' | python3`):
         - Scan `code` ONLY if language-specific write/delete primitives are matched (Python: `open(` with write/append/create/`+` mode, `.write_text(`, `.write_bytes(`, `.unlink(`, `.rmdir(`, `.rename(`, `.replace(`, `os.remove(`, `os.unlink(`, `os.rename(`, `os.replace(`, `os.open(`, `shutil.copy`, `shutil.move`, `shutil.rmtree`; Node: `writeFile`, `appendFile`, `unlink`, `rmSync`, `rmdir`, `rename`, `copyFile`, `truncate`, `createWriteStream`, `openSync`/`fs.open` with write/append; Perl: `open(` with `>`/`>>`/`+<`, `unlink`, `rename`, `File::Copy`; Ruby: `File.write`, `File.binwrite`, `File.delete`, `File.unlink`, `File.rename`, `File.open` with write/append, `IO.write`, `FileUtils.`).
         - Set `is_dir_destructive = True` whenever directory-removal or rename primitives match (`shutil.rmtree`, `.rmdir(`, `.rename(`, `.replace(`, `os.rename(`, `os.replace(`, `shutil.move(`, `rmSync`, `rmdir`, `rename`, `FileUtils.rm_r`, `FileUtils.rm_rf`, `FileUtils.mv`, `File.rename`); otherwise `False`.
         - When a write/delete primitive is present, extract all string literals (`'...'`, `"..."`, JS `` `...` ``), reconstruct simple path joins (`Path('a') / 'b'`, `os.path.join('a', 'b')`, `path.join('a', 'b')`), and collect positional script args after `<code>` -> `(rel, is_dir_destructive)`.
     - Evaluation order on extracted targets:
       1. `protected_paths`: deny immediately if `_matches_path_rule(rel, prot, include_parent_dir_match=is_dir_destructive)` for any `prot` in `cfg["protected_paths"]`.
       2. `live_receipt_path`: deny if `enable_live_receipt_gate` and target matches `live_receipt_path`.
       3. Draft spec/plan shell-write block: if `block_self_promotion` is true and (`require_design_confirm` and `rel != "docs/specs/README.md"` and `_matches_path_rule(rel, "docs/specs/", include_parent_dir_match=is_dir_destructive)`) OR (`require_plan_before_code` and `rel not in ("docs/plans/README.md", "docs/plans/00-ROADMAP.md")` and `_matches_path_rule(rel, "docs/plans/", include_parent_dir_match=is_dir_destructive)`), deny with guidance to use structured Write/Edit tools (and human promotion for status changes).
       4. `code_prefixes`: if `_matches_path_rule(rel, prefix, include_parent_dir_match=is_dir_destructive)`, deny when `_code_edit_block_reason(rel, repo_root, cfg)` returns a reason.
       5. If `has_opaque_patch`: deny if `cfg.get("protected_paths")` is non-empty OR `_code_edit_block_reason("<patch/git-apply>", repo_root, cfg)` returns a reason.

#### C. `.githooks/pre-push` Exact Contract
- Pure Bash 3.2+ (`set -euo pipefail`).
- Before invoking `make eval` / `python3 ./evals/run_evals.py`:
  - Check `if [ ! -t 0 ]; then` so interactive non-Git invocations never hang.
  - Loop `while read -r local_ref local_oid remote_ref remote_oid || [ -n "${remote_ref:-}" ]; do`:
    - Skip blank lines (`[ -z "${remote_ref:-}" ] && continue`).
    - If `[ "$remote_ref" = "refs/heads/main" ] || [ "$remote_ref" = "refs/heads/master" ]`: print violation and remediation to stderr (`>&2`) and `exit 1`.
- Preserve existing `make eval` / `python3 ./evals/run_evals.py` check and exit codes (`0` clean, `1` violation).

#### D. `scripts/check_docs_chain.py` Exact Contract
- Remain 100% self-contained pure Python 3.14 stdlib (add `fnmatch` import only; zero cross-script imports).
- Preserve source paths on renames and deletions:
  - Update `_changed_files(..., staged=True)` to run `git diff --cached --name-only --no-renames --diff-filter=ACMRD`.
  - Update `_branch_context()` to run `git diff --name-only --no-renames {merge_base}..HEAD` and add BOTH old and new paths from `" -> "` entries in `git status --porcelain` (so `git mv tests/conftest.py tests/moved.py` retains `tests/conftest.py` in `changed`).
- Add self-contained `_strip_dot_slash()`, `_matches_path_rule()`, `_extract_file_change_map_patterns()`, and `_path_matches_boundary()` matching `agent_guard.py` semantics identically.
- Update `check_code_changes_have_plan()` signature with keyword-only defaults (backward compatible):
  `protected_paths: tuple[str, ...] = ()`, `enforce_plan_file_boundary: bool = False`.
- Execution order inside `check_code_changes_have_plan()`:
  1. Compute `changed, merge_base = _changed_files(repo, staged=staged, base=base)`.
  2. **Protected paths check (unconditional, over ALL `changed` files)**: for each `path` in `sorted(changed)`, if any `_matches_path_rule(path, p)` for `p` in `protected_paths`, append violation to `problems` naming `scope_label`, `path`, and `protected_paths`.
  3. Filter `changed_code = sorted(path for path in changed if any(_matches_path_rule(path, p) for p in code_prefixes))`. If `not changed_code`, return `0`.
  4. Enforce existing draft-spec check and active-plan / branch-shipped-plan authorization check, capturing `authorizing_plans` (`active_plans` if non-empty, else `branch_shipped`).
  5. **Plan File Change Map boundary check (opt-in)**: when `enforce_plan_file_boundary` is `True` and `authorizing_plans` is non-empty:
     - Read all `authorizing_plans` texts and extract `patterns = [p for plan in authorizing_plans for p in _extract_file_change_map_patterns(text)]`.
     - If `not patterns`: append violation to `problems` stating no target paths are declared in `## 2. File Change Map`.
     - Else for each `path` in `changed_code` where `not _path_matches_boundary(path, patterns)`: append violation to `problems` stating `path` is outside the active plan's `## 2. File Change Map` boundary (`enforce_plan_file_boundary: true`).
- In `main()`, read `protected_paths` and `enforce_plan_file_boundary` from `guard_cfg` and pass them into `check_code_changes_have_plan()`.

#### E. `src/tools/ast_checker.py` Exact Contract
- `_PYTHON_SNIPPET_RE = re.compile(r"^\s*(?:def\s+[A-Za-z_]\w*\s*\(|async\s+def\s+[A-Za-z_]\w*\s*\(|class\s+[A-Za-z_]\w*\s*[:(]|from\s+[A-Za-z_][\w.]*\s+import\s+|import\s+[A-Za-z_][\w.]*(?:\s+as\s+[A-Za-z_]\w*)?(?:\s*,\s*[A-Za-z_][\w.]*(?:\s+as\s+[A-Za-z_]\w*)?)*\s*(?:#.*)?$|try\s*:|(?:eval|exec)\s*\()", re.MULTILINE)`.
- In `AstSecurityCheckerTool.scan(self, content: str, file_path: str = "") -> List[Finding]`:
  - `cleaned_path = file_path.strip()`
  - If `cleaned_path`:
    - If `Path(cleaned_path).suffix.lower() != ".py"`: return `[]`.
  - Else (`cleaned_path == ""`):
    - If not `_PYTHON_SNIPPET_RE.search(content)`: return `[]`.
  - Proceed to `ast.parse(content)` and `AstVisitor(file_path=file_path)`.

#### F. `src/tools/diff_parser.py` & `src/tools/github_publisher.py` Exact Contracts
- `DiffParser`:
  - Module helper `_normalize_diff_path(file_path: str) -> str`: replace `\` with `/`, strip leading `./` repeatedly (`while p.startswith("./"): p = p[2:]`), strip whitespace. Never strip leading `.` of dotfiles.
  - `parse(diff_text)`:
    - Track `in_hunk: bool = False`, `old_rem: int = 0`, and `new_rem: int = 0`.
    - On every `diff --git ` line: reset `current_file = None`, `current_new_line = 0`, `in_hunk = False`, `old_rem = 0`, `new_rem = 0`.
    - Only when `not in_hunk`:
      - On `+++ /dev/null` (regex `^\+\+\+\s+/dev/null(?:\s|$)`): reset `current_file = None` and `current_new_line = 0`.
      - On `+++ b/<path>` or git-quoted `+++ "b/<path>"` (regex `^\+\+\+\s+(?:"b/(.*)"|b/(.*))$`): strip optional trailing `\t<timestamp>`, unescape quoted path if matched in quotes, normalize via `_normalize_diff_path()`, and initialize `self.file_hunks.setdefault(current_file, set())`.
      - On any other `+++ ` header line (while `not in_hunk`): reset `current_file = None` and `current_new_line = 0`.
    - On `hunk_header_re` (`^@@\s+-\d+(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@`) when `current_file` is set: set `current_new_line = int(new_start)`, `old_rem = int(old_len) if old_len is not None else 1`, `new_rem = int(new_len) if new_len is not None else 1`, and `in_hunk = (old_rem > 0 or new_rem > 0)`.
    - While `in_hunk` and `current_file`: treat ANY line starting with `+` (including `+++ ...` added lines) as an added line (`file_hunks[current_file].add(current_new_line); current_new_line += 1; new_rem -= 1`), lines starting with ` ` as context (`add`, `current_new_line += 1`, decrement `old_rem` and `new_rem`), lines starting with `-` as deleted (`old_rem -= 1`), and flip `in_hunk = False` once `old_rem <= 0 and new_rem <= 0`.
  - `resolve_diff_path(self, file_path: str) -> Optional[str]`:
    - `norm = _normalize_diff_path(file_path)`. If `not norm`: return `None`.
    - Exact match: if `norm in self.file_hunks`: return `norm`.
    - Segment-safe suffix matches: `matches = [p for p in self.file_hunks if norm.endswith("/" + p) or p.endswith("/" + norm)]`.
    - Return `matches[0]` iff `len(matches) == 1`; return `None` when `0` or `> 1` (prevents ambiguous or partial-filename anchoring).
  - `is_line_in_diff(self, file_path: str, line_number: int) -> bool`:
    - `matched = self.resolve_diff_path(file_path)`
    - Return `matched is not None and line_number in self.file_hunks[matched]`.
  - `partition_findings(self, findings: List[Finding]) -> Tuple[List[Finding], List[Finding]]`:
    - Check `if finding.line_number is not None and finding.line_number > 0 and self.is_line_in_diff(finding.file_path, finding.line_number):` -> `inline`, else -> `summary`.
- `GitHubReviewPublisher`:
  - In `calculate_tally()`: clamp `cap = max(0, self.nit_cap)`.
  - In `build_review_payload()`:
    - Initialize `remaining_nits = max(0, self.nit_cap)`.
    - Build `comments`: for each `f` in `inline_findings`:
      - If `f.severity == Severity.NIT`: if `remaining_nits <= 0`, skip; else `remaining_nits -= 1`.
      - Set `"path": diff_parser.resolve_diff_path(f.file_path) or _normalize_diff_path(f.file_path)`.
    - Filter `capped_summary`: for each `sf` in `summary_findings`:
      - If `sf.severity == Severity.NIT`: if `remaining_nits <= 0`, skip; else `remaining_nits -= 1`.
      - Retain all `BLOCKER` and `IMPORTANT` findings unconditionally.
    - Render `## Additional Findings (File / Global Scope)` only when `capped_summary` is non-empty.

#### G. `src/agent/gemini_reviewer.py` Exact Contract
- Validate/clean model name: `safe_model = self.model.strip()`; reject/skip (`return None`) if `safe_model` is empty or contains `?`, `#`, `&`, or whitespace.
- Endpoint URL: `f"https://generativelanguage.googleapis.com/v1beta/models/{safe_model}:generateContent"` (zero query parameters).
- Headers: `{"Content-Type": "application/json", "x-goog-api-key": (self.api_key or "").strip()}`.
- `_redact_error(exc: Exception, api_key: Optional[str] = None) -> str`:
  - For `urllib.error.HTTPError`: start from `f"HTTP {exc.code}: {exc.reason}"` (never include `exc.url` or error response body).
  - For `urllib.error.URLError`: start from `f"URLError: {exc.reason}"`.
  - Otherwise: start from `f"{type(exc).__name__}: {exc}"`.
  - Scrub exact `api_key` and `api_key.strip()` -> `[REDACTED]`.
  - Scrub query secrets `(?i)([?&](?:key|api_key|apikey|token|access_token|secret|auth)=)[^&\s'"]+` -> `\1[REDACTED]`.
  - Scrub full URLs `https?://[^\s'"]+` -> `[REDACTED_URL]`.
  - Scrub auth headers/tokens `(?i)((?:bearer\s+|x-goog-api-key[:=]\s*|x-api-key[:=]\s*))[^\s,'"]+` -> `\1[REDACTED]`.
- Keep `DEFAULT_GEMINI_MODEL = "gemini-3.7-flash"` and graceful `None` return on exception.

#### H. `src/tools/secret_scanner.py` Exact Contract
- `_extract_comment(line: str) -> str`:
  - Quote-aware left-to-right scan tracking single (`'`) and double (`"`) quotes and backslash (`\`) escapes; returns `line[i:]` at the first unquoted `#`, or `""` if none exists.
- `_SUPPRESSION_RE = re.compile(r"(?:^|\s)#\s*(?:pragma:\s*allowlist\s+secret\b|nosec(?=$|\s|:|\[))", re.IGNORECASE)`
- `_is_suppressed_line(line: str) -> bool`:
  - `comment = _extract_comment(line)`
  - Return `bool(comment and _SUPPRESSION_RE.search(comment))`.
- `_redact_line(self, line: str) -> str`:
  - Apply redactions across ALL compiled patterns on `line` so neither the primary secret nor any secondary secret or inline PEM body leaks:
    - `SEC-003` (Private Key Header): replace from `-----BEGIN ... PRIVATE KEY-----` through end-of-line (`.*$`) with `[REDACTED]`.
    - `SEC-004` (Generic Secret Assignment): preserve identifier and `=` while replacing the quoted secret value with `"[REDACTED]"` (e.g., `password = "[REDACTED]"`).
    - `SEC-001` (OpenAI API Key) & `SEC-002` (AWS Access Key ID): replace full matched token with `[REDACTED]`.
- `Finding.message`: construct `snippet = redacted.strip()[:80]`; if `"[REDACTED]"` is not in `snippet` (long leading prefix truncated off the marker), set `snippet = f"{redacted.strip()[:65]} ... [REDACTED]"`; emit `f"{desc} Line (redacted): {snippet}"` (guaranteed zero raw secret text; always contains `[REDACTED]`).

### 3.4 CLI & Hook Contracts (Unchanged External Surfaces)
- `scripts/agent_guard.py [--repo-root PATH]`: Antigravity JSON `{"decision": "allow"|"deny", "reason"?: ...}` on stdout (exit `0`); Claude Code exit `2` + stderr on deny, exit `0` on allow; fail-open (exit `0`) on empty/malformed JSON.
- `.githooks/pre-push <remote> <url>` (refspecs on stdin): exit `1` + stderr on `refs/heads/main` or `refs/heads/master`; exit `0` when refspecs and `make eval` pass.
- `scripts/check_docs_chain.py [--repo PATH] [--require-plan-for-code] [--staged] [--base REF]`: exit `0` clean, exit `1` on any violation.
- `python3 -m src.cli review-pr`: exit `0` on `PASS`, exit `1` on `CHANGES_REQUESTED` or `BLOCKED`; `--inline-json` writes GitHub Pull Request Review API JSON (`body`, `event: "COMMENT"`, `comments`, optional `commit_id`).

---

## 4. Alternatives Considered & Trade-Offs

1. **Extract a shared `scripts/_guard_utils.py` helper module imported by both `scripts/agent_guard.py` and `scripts/check_docs_chain.py`**:
   - Rejected by author: `scripts/check_docs_chain.py` is explicitly designed and tested to run standalone when copied individually (verified in `tests/unit/test_sdlc_layout_resolution.py` and tidy `.sdlc/scripts/` deployments) without sibling library modules. Keeping identical, small, pure-stdlib helpers inside each script and asserting parity in unit tests preserves standalone execution with zero import-path fragility.

2. **Add an external POSIX shell AST parser dependency (such as `bashlex` or `tree-sitter-bash`) or use raw `shlex.shlex(..., posix=False)` for `check_bash()`**:
   - Rejected by author: `scripts/agent_guard.py` executes synchronously on every agent `PreToolUse` hook call and in zero-dependency CI jobs before `uv` or virtual environments are provisioned, ruling out third-party packages. Raw `shlex.shlex(..., posix=False)` also mis-handles `\n` in default `whitespace`, mid-word `#` comments, mid-word quotes (`--author="Dev <dev@example.com>"`, `-am"quick fix"`), and `:`/`+` refspec splitting. A small pure-stdlib quote-aware POSIX shell scanner plus heredoc stripper handles quoting, operators, input/output redirects, and command substitutions with zero dependencies.

3. **Require a cryptographic HMAC approval sidecar or environment token to unlock `status: draft -> approved` edits inside `agent_guard.py`**:
   - Rejected by author: `agent_guard.py` runs strictly inside agent `PreToolUse` hooks; human edits made in an editor, IDE, or terminal never invoke it. Requiring humans to run a special signing command to approve every spec or plan adds daily workflow friction while an env-var bypass could be spoofed in shell calls. Blocking `draft -> non-draft` mutations at the hook boundary (with an opt-out `block_self_promotion` guard config key for sandbox repos) enforces human-only approval cleanly with zero added human ceremony.

4. **Show partial masked prefixes/suffixes (such as `sk-proj-****1234`) in `SecretScannerTool` `Finding.message`**:
   - Rejected by author: Partial key prefixes and trailing characters still expose credential structure, provider type, and entropy into public PR review comments and CI logs, and fail to protect short generic passwords or inline PEM base64 fragments. Full `[REDACTED]` replacement (including end-of-line redaction for PEM blocks) prevents any secret material from leaking while keeping variable names and line numbers clear for remediation.

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
| :--- | :--- | :--- |
| Malformed shell quoting triggers `ValueError` in `_tokenize_shell()` | Guard crash or false-allow bypass on crafted commands | Catch `ValueError` inside `_parse_shell_segments()` and fall back conservatively to line/operator splitting with `shlex.split` fallback while keeping outer fail-open wrapper intact so sessions never deadlock. |
| Obfuscated inline-interpreter writes (dynamic path concatenation, `eval`, base64 payloads in `python -c` / `node -e`) | Agent-side `check_bash()` cannot statically evaluate arbitrary Turing-complete code | Defense-in-depth: `.githooks/pre-commit`, `scripts/check_docs_chain.py --require-plan-for-code`, and CI `artifact-integrity.yml` enforce the exact same `protected_paths`, draft-spec, active-plan, and `enforce_plan_file_boundary` checks on the actual git diff. |
| False positives from new shell write detection blocking benign read-only commands (`cp src/a.py /tmp/b`, `python3 -c "open('src/a.py').read()"`, `git apply --check`) | Developer and agent friction | Directional destination-only parsing for `cp`/`install`, read-only flag exemptions (`--check`/`--stat`/`--dry-run`) on `patch`/`git apply`, write-primitive gating for inline interpreters, and bidirectional MUST-BLOCK / MUST-ALLOW tests. |
| Logic drift between self-contained path/boundary matchers in `agent_guard.py` and `check_docs_chain.py` | PreToolUse allows a path that CI rejects (or vice versa) | Specify identical `_matches_path_rule`, `_extract_file_change_map_patterns`, and `_path_matches_boundary` contracts and verify parity with mirrored test cases in `test_agent_guard.py` and `test_check_docs_chain.py`. |
| Ambiguous short filenames (e.g., `utils.py` when diff contains both `a/utils.py` and `b/utils.py`) refused by `DiffParser.resolve_diff_path()` | Finding moves from inline comment to review summary | Intentional fail-safe: routing to `## Additional Findings` prevents mis-anchored inline comments and GitHub API 422 errors while preserving full visibility in the PR review body. |
| Upstream HTTP proxy or exception text echoes `GEMINI_API_KEY` or request URL despite header auth | Secret exposure in CI logs | `_redact_error()` strips `HTTPError.url`/body, exact `api_key`, query secret params, full `http(s)://` URLs, and `Bearer`/`x-goog-api-key`/`x-api-key` headers before printing. |
| Embedded copies of `agent_guard.py`, `check_docs_chain.py`, and `.githooks/pre-push` inside `bootstrap.sh` lag behind Phase 1 until the bootstrap sync phase | Newly bootstrapped downstream repos do not receive Phase 1 hardening immediately | Explicitly documented in Out of Scope and tracked in the 6-phase roadmap so the bootstrap sync phase updates embedded copies and release corpus cleanly without expanding Phase 1 blast radius. |

---

## 6. Policy, Security & Quality Constraints

- [ ] **Authentication & Credential Hygiene**: `GeminiReviewer` sends `GEMINI_API_KEY` exclusively in `x-goog-api-key` header; zero secrets or raw URLs in logs or `SecretScannerTool` findings.
- [ ] **Input Validation & Boundary Safety**: Zero-dependency stdlib validation in guard and docs-chain scripts; exact/segment-safe path matching preserving leading dots; `None`-safe line-number checks; `boundaries.json` layer rules preserved (`src/tools` never imports `src/agent` or `src/cli`).
- [ ] **Multi-Harness & Layout Parity**: Dual-harness contracts (Antigravity JSON exit 0, Claude Code exit 2), legacy (`scripts/`) and tidy (`.sdlc/scripts/`) layouts, and macOS Bash 3.2+ compatibility in `.githooks/pre-push` all verified.
- [ ] **Verification Gate**: `make verify`, `make eval`, and bidirectional unit/integration tests covering every MUST-BLOCK and MUST-ALLOW scenario exit 0.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [x] PASSED by `adversarial-review` (stateless Goldfish review; bounded 2 passes, 0 open findings)
- **Sign-off**: [x] Approved by Maintainer on 2026-12-04
- **Ready for Stage 2b (Plan)**: `docs/plans/2026-12-04-p0-guard-and-review-hardening-plan.md`
