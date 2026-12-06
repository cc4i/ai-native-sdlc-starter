# Team & Developer Onboarding Guide: The AI-Native SDLC

> **Welcome to the AI-Native Software Development Life Cycle (SDLC) Starter Template.**  
> This guide is designed for developers, product managers, architects, and engineering leads who want to bootstrap new projects or adapt existing codebases to the AI-native workflow using **DeepSeek Harness**, **Anthropic Claude Code**, **Google Antigravity**, **OpenAI Codex**, **Cursor**, or **GitHub Copilot**.

---

## 📖 Table of Contents

1. [The AI-Native Philosophy](#1-the-ai-native-philosophy)
2. [5-Minute Quickstart](#2-5-minute-quickstart)
3. [Role-by-Role Practical Workflow](#3-role-by-role-practical-workflow)
   - [Product Managers / Business Originators](#31-product-managers--domain-originators)
   - [Software Architects & Tech Leads](#32-software-architects--tech-leads)
   - [Software Engineers / Builders](#33-software-engineers--builders)
   - [Reviewers & QA Gatekeepers](#34-reviewers--qa-gatekeepers)
   - [SRE & On-Call Engineers](#35-sre--on-call-engineers)
4. [Illustrative Walkthrough: The Dinosaur Runner Case Study](#4-illustrative-walkthrough-the-dinosaur-runner-case-study)
   - [Action 1: Greenfield MVP Build](#41-action-1-greenfield-mvp-build)
   - [Action 2: New Feature Flow](#42-action-2-new-feature-flow-pause--audio-mute)
   - [Action 3: Strict Bug-Fix Flow](#43-action-3-strict-bug-fix-flow-reproducing-test-first)
   - [Action 4: SRE Anomaly Remediation Flow](#44-action-4-sre-anomaly-remediation-flow-stage-6-maintain)
   - [Action 5: Quality Guardrails & Zero Error Swallowing](#45-action-5-quality-guardrails--zero-error-swallowing)
5. [Prompt Recipes & Slash Command Cheat Sheet](#5-prompt-recipes--slash-command-cheat-sheet)
6. [Governance, Guardrails & The "Two-Strike Rule"](#6-governance-guardrails--the-two-strike-rule)
7. [Repository Anatomy & Traceability Map](#7-repository-anatomy--traceability-map)

---

## 1. The AI-Native Philosophy

### Why Traditional SDLC Fails with AI Coding
In traditional software engineering, **writing code was the most expensive and time-consuming phase**. Elaborate estimation rituals, multi-week PRD workshops, and manual code review queues were built around the assumption of human typing speed.

When AI coding assistants can generate hundreds of lines of code in seconds, **the bottleneck shifts to the stages to the left and right of code generation**:
- 🛑 **Ambiguous intent** (building the wrong thing fast).
- 🛑 **Unvalidated design assumptions** (reworking code after building).
- 🛑 **Overwhelmed review queues** (PRs sitting unreviewed for days).
- 🛑 **Flaky / missing tests** (agents hallucinating passing behavior).

### The Core Paradigm: The Asynchronous Artifact Chain
Instead of passing tickets through slow human handoffs, every phase produces a **version-controlled, human-readable, and machine-actionable Markdown artifact**.

```
  ┌───────────────┐     ┌───────────────┐     ┌───────────────┐     ┌───────────────┐
  │    intent     │ ──► │  design spec  │ ──► │     plan      │ ──► │  make verify  │
  └───────────────┘     └───────────────┘     └───────────────┘     └───────────────┘
  (Problem & Scope)     (Gherkin & APIs)      (TDD Micro-steps)     (Zero Regressions)
          ▲                                                                 │
          │                                                                 ▼
  ┌───────────────┐                                                 ┌───────────────┐
  │   incident    │ ◄────────────────────────────────────────────── │   REVIEW.md   │
  └───────────────┘                                                 └───────────────┘
  (Closed-Loop SRE)                                                 (Adversarial PR)
```

Human judgment is concentrated at **governance gates** (approving intent, signing off specs, authorizing production deployments) rather than typing syntax.

---

## 2. 5-Minute Quickstart

### Option A: Zero-Clone Bootstrap (Recommended)
You do **not** even need to clone this repository. Run the self-contained `bootstrap.sh` script to set up any new or existing project folder (Tiers 1–2 enabled by default; Tier 3 opt-in via `--with-live-gate` and `--with-eval-integrity`):

```bash
# 1. Run bootstrap (Tiers 1-2 default)
curl -fsSL https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh | bash -s -- /path/to/my-new-project --name="Payment Service" --stack=python

# 1b. Optional: include Tier 3 cryptographic live receipt gate and eval integrity/grader validation
curl -fsSL https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh | bash -s -- /path/to/my-new-project --name="AI Service" --stack=python --with-live-gate --with-eval-integrity

# 2. Enter your project and verify
cd /path/to/my-new-project
make verify && make eval
```

**Setup wizard**: in a terminal, `bootstrap.sh` (and `make update-sdlc` inside a bootstrapped project) first shows every option in a numbered table with its default and source (`default`, `detected`, `flag`). Press **Enter** to accept all, type a **row number** to change just that setting, **`c`** to walk every setting, or **`n`** to abort without writing anything. It then prints the equivalent one-line command with `--yes`. Runs with `--yes`/`-y`, `CI` set, or no terminal skip the prompts and use the defaults.

```bash
# Accept defaults without prompts and install companion plugins for agent CLIs found on PATH:
curl -fsSL https://raw.githubusercontent.com/cc4i/ai-native-sdlc-starter/main/bootstrap.sh | bash -s -- /path/to/my-web-app --stack=typescript --tools=codex,copilot --install-plugins=superpowers,modern-web-guidance,chrome-devtools --yes
```

### Option B: Clone this Template
```bash
# 1. Clone into your new project directory
git clone https://github.com/cc4i/ai-native-sdlc-starter.git /path/to/my-new-project
cd /path/to/my-new-project

# 2. Activate Git enforcement hooks & verify health
make init && make verify && make eval
```

---

## 3. Role-by-Role Practical Workflow

### 3.1 Product Managers / Domain Originators
* **Your Goal**: Turn user pain points, feature ideas, and customer requests into clean, structured intent proto-specs.
* **Workflow**:
  1. **Scaffold Intent**: Run `make new-intent TITLE="My Feature Name"` (or `./scripts/new-intent.sh`).
  2. **Brainstorm with your agent**: Use the `intent-capture` skill (`/intent-capture` in Claude Code or Cursor) or invoke the `product-owner` subagent:
     > *"I want to add self-service invoice downloads for billing customers. Grill me on requirements, constraints, security, and edge cases."*
  3. **Refine & Commit**: The agent populates `docs/intent/YYYY-MM-DD-<slug>-intent.md` using [`docs/templates/intent.template.md`](docs/templates/intent.template.md) and regenerates `docs/INDEX.md`.
  4. **Sign-off**: Review the artifact, set `status: accepted`, and commit it on a feature branch.

---

### 3.2 Software Architects & Tech Leads
* **Your Goal**: Convert approved intent into a robust, secure, testable specification with Gherkin acceptance criteria.
* **Workflow**:
  1. **Generate Spec**: Ask your agent (or run `/spec-architect`):
     > *"Read `docs/intent/YYYY-MM-DD-<slug>-intent.md` and generate `docs/specs/YYYY-MM-DD-<slug>-design.md` using our `spec-architect` and `secure-api-design` skills."*
  2. **Adversarial Spec Review**: Run the `adversarial-review` skill (spec pass) or the `verifier` subagent to hunt for ambiguities, missing status codes, and security flaws:
     > *"Run adversarial-review on `docs/specs/YYYY-MM-DD-<slug>-design.md`. Poke holes in these requirements before we plan."*
  3. **Approve**: A human changes the spec's YAML front matter from `status: draft` to `status: approved`. Plans and code edits stay blocked while any spec is `draft`.

---

### 3.3 Software Engineers / Builders
* **Your Goal**: Plan the implementation, write failing tests first (TDD), and implement code in atomic micro-steps.
* **Workflow**:
  1. **Plan First**: Use the `plan-author` skill or the `architect` subagent:
     > *"Read `docs/specs/YYYY-MM-DD-<slug>-design.md` and create `docs/plans/YYYY-MM-DD-<slug>-plan.md`. Break work into sequential TDD execution groups."*
  2. **Adversarial Plan Review**: Run the `adversarial-review` skill (plan pass) to ensure all file paths, dependencies, and assumptions match reality, then a human sets the plan to `status: approved`.
  3. **Strict TDD Implementation**: Dispatch the `engineer` subagent:
     > *"Implement Execution Group 1 from `docs/plans/YYYY-MM-DD-<slug>-plan.md` using strict Test-Driven Development (Red ➔ Green ➔ Refactor)."*
  4. **Continuous Local Proof**: Run `make verify` after each micro-step. **Never modify test assertions to fix a failing test!**

---

### 3.4 Reviewers & QA Gatekeepers
* **Your Goal**: Ensure all pull requests satisfy acceptance criteria, pass security policies, and contain zero anti-shortcuts.
* **Workflow**:
  1. **Local Review**: Run `make review-pr` (deterministic hunk-scoped secret and AST scan across changed repository files; add `--spec auto` or `--spec <spec>` via `ai-sdlc review-pr` / `python3 -m ai_sdlc.cli review-pr` for diff-wide spec compliance, and `--semantic` or `--provider <gemini|claude|openai|ollama|auto>` for an LLM review), run the `pr-review` skill, or invoke the `verifier` subagent:
     > *"Review this branch against `docs/specs/YYYY-MM-DD-<slug>-design.md` and `REVIEW.md`. Classify findings into Blocker, Important, Nit."*
  2. **PR Comment & Inline Diff Review Automation**: When a PR is opened or updated, the `ai-review` job in `.github/workflows/ci.yml` runs `ai-sdlc review-pr` (`ReviewAgent`) automatically:
     - **Tier 1 (Fast Deterministic)**: Hunk-scoped AST security analyzer (`AST-000`–`AST-008`), secret scanner (`SEC-001`–`SEC-011`), and diff-wide spec compliance (`--spec auto`) execute in `<0.2s`.
     - **Tier 2 (Optional Semantic Review, when `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, or `OLLAMA_HOST`/`OLLAMA_MODEL` is set)**: Multi-provider semantic review (`--provider auto`) with hunk-safe diff chunking (`Correctness`, `Security`, `Plan Compliance`).
     - **Inline Diff Comments & Stale Cleanup**: Findings inside active diff hunks are published on the PR head commit (`--commit-id`) as native GitHub line comments with 1-click ` ```suggestion ` replacement blocks, while superseded bot reviews (`<!-- ai-sdlc-review -->`) are dismissed or marked outdated.
     - **Tally & 5-Nit Cap**: Outputs standardized `Blocker: n, Important: n, Nit: n` and caps low-severity nits at 5.
  3. **Fix Loop**: The author or a coding agent fixes findings on the same branch and re-runs the review (at most 2 passes). No bot applies fixes automatically.
  4. **Human Approval**: The designated Code Owner reviews findings, verifies `make verify` and `make eval` are green and the plan is stamped `status: shipped` on the branch, and merges with `gh pr merge --merge`.

#### 🔧 One-Time GitHub Configuration for Repository Admins

To enable the autonomous review engine and enforce merge gates on your repository:

##### Option A: Using GitHub CLI (`gh`) (Fastest)
```bash
# Step 1: Add at least one semantic review provider API key (optional; Gemini, Anthropic, or OpenAI)
gh secret set GEMINI_API_KEY --body "YOUR_GEMINI_API_KEY"
# Or: gh secret set ANTHROPIC_API_KEY --body "YOUR_ANTHROPIC_API_KEY"
# Or: gh secret set OPENAI_API_KEY --body "YOUR_OPENAI_API_KEY"

# Step 2: Grant workflow write access to publish PR review comments
gh api --method PUT /repos/:owner/:repo/actions/permissions/workflow \
  -f default_workflow_permissions=write \
  -F can_approve_pull_request_reviews=true

# Step 3: Require AI Review & Artifact Integrity checks before merging to main
gh api --method PUT /repos/:owner/:repo/branches/main/protection \
  --input - << 'EOF'
{
  "required_status_checks": {
    "strict": false,
    "contexts": [
      "Autonomous AI Code Review & Policy Gate",
      "Verify Unbroken Artifact Chain & Quality Gates"
    ]
  },
  "enforce_admins": false,
  "required_pull_request_reviews": null,
  "restrictions": null
}
EOF
```

##### Option B: Using GitHub Web UI
1. **API Key Secret**: Go to **Settings** ➔ **Secrets and variables** ➔ **Actions** ➔ **New repository secret** ➔ Add one of `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `OPENAI_API_KEY` (or configure `OLLAMA_HOST` / `OLLAMA_MODEL`), Value: `<your-key>`.
2. **Workflow Permissions**: Go to **Settings** ➔ **Actions** ➔ **General** ➔ Under **Workflow permissions**, select **Read and write permissions** and check **"Allow GitHub Actions to create and approve pull requests"**.
3. **Branch Protection**: Go to **Settings** ➔ **Branches** ➔ Edit rule for `main` ➔ Check **"Require status checks to pass before merging"** ➔ Select `Autonomous AI Code Review & Policy Gate` and `Verify Unbroken Artifact Chain & Quality Gates`.

---

### 3.5 SRE & On-Call Engineers
* **Your Goal**: Close the loop by converting production anomalies and metric breaches into actionable intent artifacts.
* **Workflow**:
  1. [`bands.yaml`](bands.yaml) defines statistical control bands ($\sigma$ tiers) for your metrics.
  2. Run `python3 scripts/check-control-bands.py` (`make check-bands` in bootstrapped projects). It evaluates a sample metric and prints the tier, z-score, and recommended action; it writes no files. Connect it to your own metric source for real monitoring.
  3. For a critical breach ($\ge 3\sigma$), draft an incident intent by hand from [`incident-intent.template.md`](docs/templates/incident-intent.template.md) as `docs/intent/YYYY-MM-DD-incident-<slug>-intent.md`.
  4. On-call engineer triages the incident into Stage 2a (Spec) or dismisses it.
  5. When the bug is fixed, a regression test is permanently added to [`evals/eval-config.json`](evals/eval-config.json).

---

## 4. Illustrative Walkthrough: The Dinosaur Runner Case Study

> [!NOTE]
> This walkthrough is illustrative. The game code it describes is not part of this repository, and the dates in file names are placeholders.

To understand how the AI-Native SDLC operates in practice across real development scenarios, this section walks through the complete lifecycle of building, expanding, fixing, and maintaining an offline **HTML5 Canvas Dinosaur Endless Runner Game** (inspired by Chromium's T-Rex runner).

Every action follows the non-negotiable chain: **Intent ➔ Spec (2a) ➔ Plan (2b) ➔ TDD (Red/Green/Refactor) ➔ Verification ➔ Review**.

```
┌────────────────────────────────────────────────────────────────────────┐
│                        AI-NATIVE SDLC LIFECYCLE                        │
│ Intent (docs/intent/) ──► Spec (docs/specs/) ──► Plan (docs/plans/)    │
│           ▲                                            │               │
│           │                                            ▼               │
│ Maintain (bands.yaml) ◄── Review (docs/reviews/) ◄── TDD & make verify │
└────────────────────────────────────────────────────────────────────────┘
```

---

### 4.1 Action 1: Greenfield MVP Build

* **Objective**: Build a responsive offline 2D canvas runner with jumping, ducking, procedural cacti and pterodactyl obstacles, score progression, and zero external image/audio assets.

#### Stage 1: Capture Intent
1. Scaffold intent:
   ```bash
   make new-intent TITLE="Dinosaur Runner Game"
   ```
2. Conduct the Socratic "Grill Loop" with the agent (using the `intent-capture` skill, `/intent-capture` in Claude Code or Cursor):
   - **Problem**: Users need an offline, ad-free retro arcade runner.
   - **Constraints**: Pure HTML5/Canvas/CSS + Python standard library; zero external CDNs; procedural 8-bit sound synthesis via Web Audio API (`AudioContext`).
3. Output: `docs/intent/YYYY-MM-DD-dinosaur-runner-game-intent.md`. Human Product Owner sets `status: accepted`.

#### Stage 2a: Technical Specification & Gherkin
1. Dispatch `spec-architect` to convert intent into formal requirements and testable acceptance criteria.
2. Define Gherkin scenarios:
   ```gherkin
   Scenario: Jumping and gravity curve
     Given a dinosaur running on the ground baseline (y = 0)
     When the player presses Space, Up arrow, or taps the screen
     Then a vertical upward impulse is applied (-vy)
     And gravity gradually pulls the dinosaur back to the ground baseline (y = 0)
     And the dinosaur cannot jump again while mid-air

   Scenario: Axis-Aligned Bounding Box (AABB) Collision
     Given a dinosaur at position (x, y) with hitbox D
     And an obstacle at position (ox, oy) with hitbox O
     When D intersects with O
     Then a collision is detected and game state transitions to GAMEOVER
   ```
3. Output: `docs/specs/YYYY-MM-DD-dinosaur-runner-game-design.md` at `status: draft`; a human approves it after review.

#### Stage 2b: Micro-Stepped TDD Plan
1. Dispatch `architect` to design execution groups and safety harness.
2. Record the milestone in `docs/plans/00-ROADMAP.md`.
3. Output: `docs/plans/YYYY-MM-DD-dinosaur-runner-game-plan.md` with 3 sequential groups:
   - Group 1: Core physics & AABB collision engine.
   - Group 2: Canvas renderer, sprites, and Web Audio API synthesizer.
   - Group 3: Built-in Python static server and verification.

#### Stage 3: Strict TDD Implementation
1. **Red**: Write unit tests first in `tests/test_game_engine.py` asserting jump trajectory, gravity clamp, ducking hitbox reduction, and AABB intersection. Run `make test` ➔ **Fails** (`ModuleNotFoundError: No module named 'src'`).
2. **Green**: Implement minimal code in `src/engine/physics.py` satisfying all assertions. Run `make test` ➔ **7/7 tests pass**.
3. **Frontend & Server**: Implement `public/index.html`, `public/game.js`, `public/style.css`, and `src/server.py`.
4. **Single-Command Verification**: Run `make verify` ➔ exits 0 with zero warnings.

---

### 4.2 Action 2: New Feature Flow (Pause & Audio Mute)

* **Objective**: Add pause/resume controls (<kbd>P</kbd> or HUD button) and audio mute toggles (<kbd>M</kbd> or HUD icon) persisted in `localStorage`.

1. **Scaffold Intent**:
   ```bash
   make new-intent TITLE="Pause and Audio Mute Controls"
   ```
   Author problem statement and constraints in `docs/intent/YYYY-MM-DD-pause-and-audio-mute-controls-intent.md`.
2. **Author Spec**:
   Define `docs/specs/YYYY-MM-DD-pause-and-audio-mute-controls-design.md` with Gherkin criteria:
   ```gherkin
   Scenario: Pausing freezes game updates
     Given a running game with score S and dinosaur velocity VY
     When the player presses "P" or clicks the pause button
     Then the game transitions to PAUSED state
     And advancing time (dt) does not change score S, dinosaur y, or obstacle positions
   ```
3. **Create Plan**:
   Write `docs/plans/YYYY-MM-DD-pause-and-audio-mute-controls-plan.md`; after approval set its front matter to `status: in-progress`.
4. **TDD Build**:
   - **Red**: Add `test_session_pause_freezes_state` and `test_session_mute_toggle` in `tests/test_game_engine.py`. Run test ➔ **Fails** (`ImportError: cannot import name 'GameSession'`).
   - **Green**: Implement `GameSession` in `src/engine/physics.py` and wire `togglePause()` / `toggleMute()` in `public/game.js`. Run test ➔ **9/9 tests pass**.
5. **PR Review & Audit**:
   Run `make review-pr` and save the report to `docs/reviews/YYYY-MM-DD-pause-and-audio-mute-controls-review.md`. Stamp the plan `status: shipped` with `shipped: <sha>` on the branch, then merge.

---

### 4.3 Action 3: Strict Bug-Fix Flow (Reproducing Test First!)

* **Objective**: Fix a physics state-machine glitch where pressing jump while ducking resulted in a squashed dinosaur flying through mid-air (`is_jumping=True` AND `is_ducking=True`).

> ⚠️ **The Non-Negotiable Bug-Fix Rule**:  
> Always write a reproducing test that fails first. Fix the code to make it pass. **Never modify or weaken test assertions to force a pass.**

1. **Capture Bug Intent**:
   Document root cause in `docs/intent/YYYY-MM-DD-fix-duck-jump-glitch-intent.md`: `jump()` fails to clear `is_ducking`.
2. **Draft Spec**:
   `docs/specs/YYYY-MM-DD-fix-duck-jump-glitch-design.md` defines state mutual exclusion: `jump()` cancels ducking; airborne ducking initiates fast-drop.
3. **Plan**:
   `docs/plans/YYYY-MM-DD-fix-duck-jump-glitch-plan.md`.
4. **Reproducing Test (Red)**:
   Add reproducing assertion in `tests/test_game_engine.py`:
   ```python
   def test_jumping_cancels_ducking_state(self):
       self.dino.duck(True)
       self.dino.jump()
       self.assertTrue(self.dino.is_jumping)
       self.assertFalse(self.dino.is_ducking, "Dinosaur must not be ducking while jumping")
   ```
   Run `make test` ➔ **FAILS**:
   ```
   AssertionError: True is not false : Dinosaur must not be ducking while jumping
   ```
5. **Fix Implementation (Green)**:
   Update `Dinosaur.jump()` in `src/engine/physics.py` and `public/game.js` to set `self.is_ducking = False`.
   Run `make test` ➔ **PASSED cleanly without touching the test assertion!**
6. **Verification**: Run `make verify` (all 10 tests green). Record the review in `docs/reviews/YYYY-MM-DD-fix-duck-jump-glitch-review.md`.

---

### 4.4 Action 4: SRE Anomaly Remediation Flow (Stage 6 Maintain)

* **Objective**: Detect and remediate telemetry breaches using statistical control bands.

1. **Telemetry & Control Bands (`bands.yaml`)**:
   Define metric thresholds:
   ```yaml
   metrics:
     obstacle_min_spacing:
       description: Minimum distance in pixels between consecutive obstacles
       target: 140.0
       lower_threshold_3sigma: 95.0
       action: escalate_to_intent
   ```
2. **Metric Breach Detected (`INC-001`)**:
   At high scroll speeds, random interval generation allowed obstacles to spawn within ~60px of each other (< 95px lower 3σ threshold), creating impossible-to-jump clusters.
3. **Triage & Incident Intent**:
   The on-call engineer drafts `docs/intent/YYYY-MM-DD-incident-obstacle-spacing-intent.md` from `docs/templates/incident-intent.template.md`.
4. **Spec & Plan**:
   `docs/specs/YYYY-MM-DD-obstacle-spacing-clamping-design.md` specifies `calculate_min_safe_gap(speed) >= 140.0px`.
5. **TDD Remediation**:
   - Red: Author `test_min_safe_obstacle_spacing` across speed tiers (200 to 680 px/s). Fails.
   - Green: Implement `calculate_min_safe_gap` in `src/engine/physics.py` and clamp in `public/game.js`.
6. **Operational Proof**:
   ```bash
   make check-bands  # Reports: ALL CONTROL BANDS NORMAL
   make verify       # Exits 0 with all checks green
   ```

---

### 4.5 Action 5: Quality Guardrails & Zero Error Swallowing

A critical engineering standard in the AI-Native SDLC is **foolproof verification**:

1. **Zero Error Swallowing (No `|| true`)**:
   Never append `|| true` or `2>/dev/null` to test runners in verification scripts or Makefiles. Any failed assertion or unhandled exception must immediately halt execution with exit code `1`.
2. **Web Asset & JavaScript Syntax Compilation**:
   Python unit tests alone cannot detect frontend runtime errors. All web projects must enforce syntax checking:
   ```bash
   # Validate JavaScript syntax during make verify:
   if command -v node >/dev/null 2>&1; then
       for jsfile in $(find public src -name "*.js" 2>/dev/null); do
           node -c "$jsfile"
       done
   fi
   ```
3. **Automated Server & Asset Integration Tests (`tests/test_web_assets.py`)**:
   Automated tests spin up an ephemeral HTTP server, fetch `GET /` and `GET /game.js`, and verify HTTP 200 responses and valid MIME types.

---

### 4.6 Case Study Summary & Command Matrix

| Scenario | Command to Trigger | Primary Artifact | Verification Gate |
| :--- | :--- | :--- | :--- |
| **New Feature** | `make new-intent TITLE="..."` | `docs/intent/*-intent.md` ➔ `docs/specs/*-design.md` ➔ `docs/plans/*-plan.md` | `make verify` (Red ➔ Green) |
| **Bug Fix** | Author bug intent & reproducing test | `docs/intent/*-fix-*-intent.md` + `tests/test_*.py` | Reproducing test fails ➔ code fix ➔ green |
| **SRE Anomaly** | `make check-bands` | `bands.yaml` ➔ `docs/intent/*-incident-*-intent.md` (drafted by hand) | Telemetry threshold restored |
| **PR Audit** | `make review-pr` | `docs/reviews/*-review.md` | ReviewAgent verdict `PASS` |
| **Play Game** | `make run` (in game project) | `http://127.0.0.1:8080/` | Interactive browser canvas |

---

## 5. Prompt Recipes & Slash Command Cheat Sheet

### ⚡ Skills as Slash Commands (Claude Code & Cursor)

Every skill in `.agents/skills/` runs as `/<skill-name>` in Claude Code (via the `.claude/skills` symlink) and Cursor. Other agents trigger the same skills from their descriptions or when asked by name. The full stage mapping is the SDLC Trigger Matrix in [`AGENTS.md`](AGENTS.md).

| Command | Lifecycle Stage | Action Performed |
| :--- | :--- | :--- |
| **`/intent-capture`** | Stage 1: Intent | Scaffolds a dated intent and runs the Socratic grill loop into `docs/intent/` |
| **`/spec-architect`** | Stage 2a: Spec | Transforms an accepted intent into a draft Gherkin-compliant spec in `docs/specs/` |
| **`/plan-author`** | Stage 2b: Plan | Turns an approved spec into a draft Zero-Decision plan in `docs/plans/` |
| **`/verifier-loop`** | Stage 4: Test | Runs single-command quality verification (`make verify`) |
| **`/pr-review`** | Stage 5: Deploy | Reviews the branch diff, stamps the plan shipped, and opens and merges the PR |
| **`/drift-report`** | Stage 6: Maintain | Audits approved specs against implementation drift |

### 🎯 Google Antigravity

Antigravity reads `AGENTS.md` and the skills in `.agents/skills/`; ask for a skill by name, for example *"Use the intent-capture skill to capture this idea"*. For Stage 1 and Stage 2b use the repository skills (`intent-capture`, `plan-author`) instead of Antigravity's built-in interview and planning commands, so artifacts land in `docs/` with the repository templates and YAML front matter. Built-in commands that fit alongside the SDLC:

| Command | When to Use | Example |
| :--- | :--- | :--- |
| **`/goal`** | Long-running, autonomous multi-step execution | `"/goal Implement all execution groups in docs/plans/YYYY-MM-DD-<slug>-plan.md until make verify is green"` |
| **`/schedule`** | One-time reminders or recurring background tasks | `"/schedule @hourly run evals and check test status"` |
| **`/learn`** | Persist a correction as a rule | `"/learn Always use Decimal for currency calculations in this repo"` |

### 🤖 OpenAI Codex, Cursor & GitHub Copilot Workflows

- **OpenAI Codex CLI**: Loads [`AGENTS.md`](AGENTS.md) and skills from `.agents/skills/`; subagents come from generated `.codex/agents/*.toml`. Prompt directly: `"Read docs/plans/YYYY-MM-DD-<slug>-plan.md and implement it following strict TDD."`
- **Cursor IDE**: Loads [`AGENTS.md`](AGENTS.md), skills from `.agents/skills/`, and subagents from `.claude/agents`. Use Agent mode.
- **GitHub Copilot**: Loads [`AGENTS.md`](AGENTS.md) and skills from `.agents/skills/`; custom agents come from generated `.github/agents/*.agent.md`.

---

### 💡 Golden Prompt Recipes

#### Recipe 1: Stage 1 (Intent Elicitation)
```
Act as the Product Owner. I have an idea: [describe idea in 2 sentences].
Interview me using the intent-capture skill until all edge cases, user personas, success metrics, and constraints are clear.
Then write the result to docs/intent/YYYY-MM-DD-[feature-slug]-intent.md using docs/templates/intent.template.md.
```

#### Recipe 2: Stage 2a (Spec Generation with Standards)
```
Read docs/intent/YYYY-MM-DD-[feature-slug]-intent.md.
Apply our `spec-architect` and `secure-api-design` skills to generate docs/specs/YYYY-MM-DD-[feature-slug]-design.md at status: draft.
Include Gherkin acceptance scenarios for happy path, unauthorized access, invalid input, and timeout failure.
Flag any conflicting policies or open architectural questions.
```

#### Recipe 3: Stage 3 (TDD Implementation)
```
Read docs/plans/YYYY-MM-DD-[feature-slug]-plan.md.
Implement Execution Group [N] following strict Test-Driven Development:
1. Write the failing unit test in tests/unit/ and run it to verify failure.
2. Implement minimum code in src/ to make it pass.
3. Refactor for clarity and run `make verify`.
Update the plan checkboxes as you complete each step.
```

#### Recipe 4: Stage 5 (Adversarial Code Review)
```
Act as the reviewer. Review our current git diff against docs/specs/YYYY-MM-DD-[feature-slug]-design.md and REVIEW.md:
`make review-pr`
Classify all findings into:
- 🚨 Blocker (functional defect, security leak, gutted test)
- ⚠️ Important (unhandled edge case, plan deviation)
- 💡 Nit (readability suggestion)
Output the review report to docs/reviews/YYYY-MM-DD-[feature-slug]-review.md.
```

---

## 6. Governance, Guardrails & The "Two-Strike Rule"

To maintain velocity while preserving high code quality, enforce these 4 golden rules:

### 1. The Plan-First Rule
**Never write non-trivial code without an approved plan in `docs/plans/`.**  
If an agent starts editing code before a plan exists, immediately stop and require a plan first.

### 2. The Test Assertion Integrity Rule
**Never gut, weaken, disable, or skip a failing test.**  
When a test fails, fix the implementation in `src/`, not the test assertion in `tests/`.

### 3. Single-Command Verification Gate
**Every agent session must end with a green `make verify`.**  
A task is never complete until `make verify` exits with code `0` and attaches proof in the summary.

### 4. The Two-Strike Rule for `AGENTS.md`
**When the AI agent makes the same mistake twice, add a concise single-bullet directive to [`AGENTS.md`](AGENTS.md)** (or a skill under `.agents/skills/` when it is stage-specific).  
Keep `AGENTS.md` under its word ceiling so that it acts as high-signal working memory rather than bloated context.

---

## 7. Repository Anatomy & Traceability Map

| Directory / File | Lifecycle Stage | Description | Single Source of Truth |
| :--- | :--- | :--- | :--- |
| [`AGENTS.md`](AGENTS.md) | Universal | Single rulebook: SDLC rules, SDLC Trigger Matrix, Tool Support Matrix, Companion Plugin Overlay | Rules SSOT |
| [`CLAUDE.md`](CLAUDE.md) | Universal | Thin Claude Code adapter (`@AGENTS.md` import + Claude-only notes) | Claude Code Adapter |
| [`DSH.md`](DSH.md) | Universal | Thin DeepSeek Harness adapter (DSH-native tool mapping) | DSH Adapter |
| [`.agents/skills/`](.agents/skills) | Knowledge | 9 canonical skills read by every agent (`.claude/skills` symlinks here) | Skills SSOT |
| [`.agents/agents/`](.agents/agents) | Swarm | 4 canonical subagents (`product-owner`, `architect`, `engineer`, `verifier`); `.claude/agents` symlinks here; Codex/Copilot adapters generated | Subagents SSOT |
| [`.agents/hooks.json`](.agents/hooks.json) | Enforcement | Antigravity wiring for `scripts/agent_guard.py` | Hook Wiring |
| [`REVIEW.md`](REVIEW.md) | Stage 5: Deploy | Review policies, severity tiers, approval rules | Code Review Standard |
| [`bands.yaml`](bands.yaml) | Stage 6: Maintain | Statistical control bands configuration ($\sigma$ tiers) | Anomaly Thresholds |
| [`pyproject.toml`](pyproject.toml) | Packaging | PEP 621 metadata, Python >=3.14, `uv` dependency management | Dependency Specification |
| [`docs/architecture/`](docs/architecture) | Architecture | Codebase scaling guide & CodeGraph (`colbymchenry/codegraph`) integration | Scalability Architecture |
| [`docs/RELEASES.md`](docs/RELEASES.md) | Governance | Semantic versioning policy, release checklist, and automation | Release Governance |
| [`docs/intent/`](docs/intent) | Stage 1: Intent | Raw problem statements & originator requirements | Problem Definition |
| [`docs/specs/`](docs/specs) | Stage 2a: Spec | Gherkin acceptance criteria, API contracts | Functional & Technical Contract |
| [`docs/plans/`](docs/plans) | Stage 2b: Plan | Micro-stepped TDD execution groups & roadmap (with shipped SHAs) | Implementation Strategy |
| [`docs/reviews/`](docs/reviews) | Stage 5: Deploy | PR Review audit reports & sign-offs | Governance Records |
| [`docs/templates/`](docs/templates) | Templates | Standard markdown templates with YAML front matter + `live-suites.template.json` | Artifact Schemas |
| [`docs/FEATURE-MAP.md`](docs/FEATURE-MAP.md) | Governance | Living feature surface map enforced by `scripts/check_feature_map.py` | Product Surface SSOT |
| [`docs/INDEX.md`](docs/INDEX.md) | Governance | Generated YAML initiative index (`scripts/generate_docs_index.py`) | Artifact Navigation |
| [`docs/references/`](docs/references) | Knowledge | `lessons.md` post-mortems and `operational-recipes.md` hardening patterns | Institutional Memory |
| [`sdlc-guard.json`](sdlc-guard.json) | Enforcement | Config for the Claude Code and Antigravity safety guard (`scripts/agent_guard.py`), including `code_prefixes` | Hook Policy Config |
| [`sdlc-surface.json`](sdlc-surface.json) | Enforcement | Feature-surface trigger config for `scripts/check_feature_map.py` | Surface Trigger Config |
| [`boundaries.json`](boundaries.json) | Enforcement | Python AST layer boundary rules for `scripts/check_boundaries.py` | Layer Boundary Config |
| [`src/ai_sdlc/`](src/ai_sdlc) | Stage 3: Build | Installable `ai_sdlc` package & autonomous review engine | Production Implementation |
| [`tests/`](tests) | Stage 4: Test | Automated unit, integration, and contract tests | Behavioral Verification |
| [`evals/`](evals) | Stage 4: Test | Continuous AI evaluation suite + `manifest.json` SHA-256 lock & grader mutants | Agent Instruction Testing |
| [`scripts/`](scripts) | Developer Tooling | `verify.sh`, `agent_guard.py`, `check_docs_chain.py`, `generate_docs_index.py`, `check_agents_md.py`, `check_feature_map.py`, `mypy_ratchet.py`, `check_affected_tests.py`, `check_boundaries.py`, plus opt-in Tier 3 gates | Local Toolchain |
| [`.claude/settings.json`](.claude/settings.json) | Enforcement | Claude Code wiring for `scripts/agent_guard.py` | Hook Wiring |
| [`scripts/agent_surfaces.py`](scripts/agent_surfaces.py) | Enforcement | `sync` symlinks/adapters and `check` cross-tool consistency (runs in `make verify`) | Surface Consistency |

---

## 🚀 Ready to Build?

1. Scaffold your first feature: `make new-intent TITLE="My First Feature"`
2. Launch your coding agent of choice:
   - **DeepSeek Harness (DSH)**: Open project in DSH, load `intent-capture` skill to brainstorm!
   - **Claude Code / Cursor**: Type `/intent-capture let's brainstorm this feature!`
   - **Google Antigravity**: Prompt `Use the intent-capture skill to brainstorm this feature`
   - **OpenAI Codex / GitHub Copilot**: Ask the agent to run the intent-capture skill; it follows `AGENTS.md`.
3. Happy building in the AI-Native SDLC!
