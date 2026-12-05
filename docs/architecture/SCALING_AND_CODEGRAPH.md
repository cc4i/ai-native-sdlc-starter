# Codebase Intelligence & Scalability: Integrating CodeGraph

> How to scale autonomous AI engineering beyond single files to large, multi-module repositories using [`colbymchenry/codegraph`](https://github.com/colbymchenry/codegraph).

---

## 1. The Context Scaling Challenge in AI Coding

In early-stage projects, AI coding agents easily discover code by searching filenames or running basic `grep`.

As repositories grow (this template's `make verify` advises CodeGraph above **25 tracked files or 2,500 lines** under `src/`, `scripts/`, and `tests/`), agents face three failure modes:

1. **Context Blindness & Broken Callers**: An agent modifies a function signature in `src/ai_sdlc/models/` without knowing that five callers across `src/ai_sdlc/cli.py`, `src/ai_sdlc/agent/`, and external consumers depend on the old signature.
2. **Token Bloat & Discovery Drag**: The agent spends much of its token budget on repetitive `grep` and `find` calls, re-reading entire files to reconstruct dependency paths from scratch.
3. **Slow Regression Testing**: Running full test suites on every micro-step degrades developer velocity.

---

## 2. The Solution: Pre-Indexed Knowledge Graphs

Instead of having the AI re-discover code structure from scratch on every turn, we integrate **[CodeGraph (colbymchenry/codegraph)](https://github.com/colbymchenry/codegraph)** — a local code knowledge graph exposed to agents over MCP.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                 AI coding agent (Antigravity / Claude Code / Cursor)                   │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │ MCP Tool Query (codegraph_explore)
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│               colbymchenry/codegraph (100% Local, Auto-Syncing Daemon)                 │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  • Blast Radius Analysis       • Cross-File Call Paths      • Symbol Relationships     │
│  • Framework Routes (URLs)     • 20+ Languages Indexed      • Sub-Second File Watcher  │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### Expected Benefits
- **Fewer tool calls**: agents answer from graph symbols instead of crawling directory trees.
- **Fewer tokens**: symbol-level context replaces dumping full files into the context window.
- **Fresh index**: the CodeGraph file watcher updates the graph as files change.

See the CodeGraph project for its own published benchmarks; this template does not measure them.

---

## 3. Quickstart: 3-Step Setup

### Step 1: Install the CodeGraph CLI
```bash
# macOS / Linux (no Node.js required, bundles self-contained binary)
curl -fsSL https://raw.githubusercontent.com/colbymchenry/codegraph/main/install.sh | sh

# Or via npm
npm i -g @colbymchenry/codegraph
```

### Step 2: Wire Up Your AI Agents (Antigravity, Claude Code, Cursor)
In a fresh terminal, auto-configure the MCP server into your local agent environments:
```bash
codegraph install
```
This automatically registers the CodeGraph MCP server into **Antigravity IDE**, **Claude Code**, and **Cursor**.

### Step 3: Initialize Your Project Index
In your project root:
```bash
codegraph init
```
This creates `.codegraph/` and generates the cross-file symbol index. The native file watcher auto-syncs subsequent edits in the background.

---

## 4. How AI Agents Leverage CodeGraph Across the SDLC

### Stage 2b (Plan) & Stage 3 (Build): Blast Radius Sizing
When writing `docs/plans/YYYY-MM-DD-<slug>-plan.md`, the `architect` and `engineer` agents query `codegraph_explore` and record the callers and blast radius in `## 1. Scope & Strategy`:
> *"What calls `ReviewAgent.review_files` and what are all dependent types?"*

CodeGraph returns the exact symbol hierarchy, callers, and test files. This prevents unexpected regressions before a single line of code is written.

### Stage 4 (Test): Test Impact Analysis (TIA)
Instead of executing long integration test runs on minor edits, the agent queries which test suites cover the modified symbols, keeping the inner feedback loop under 1 second.

### Stage 5 (Deploy): Context-Aware PR Reviews
During review, ask the coding agent (or the `verifier` subagent) to query `codegraph_explore` for callers of every changed signature to catch breaking interface changes. `ReviewAgent` (`make review-pr`) does not read `.codegraph/`.

---

## 5. Repository Scalability Growth Triggers

Our verification harness ([`scripts/verify.sh`](../../scripts/verify.sh)) counts git-tracked files and lines under `src/`, `scripts/`, and `tests/`.

When there are more than **25 files or 2,500 lines** and `.codegraph/` is not present, `make verify` surfaces an advisory notice:
```
💡 [SDLC Scalability Tip]: Codebase has grown to 32 files (3,400 LOC).
   AI agents may burn excess tokens or encounter context blindness grepping flat files.
   Recommended: Run 'codegraph init' to enable instant symbol indexing & blast radius detection.
   Powered by: https://github.com/colbymchenry/codegraph (colbymchenry/codegraph)
```

Initializing CodeGraph immediately suppresses the advisory.
