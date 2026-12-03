---
name: verifier-loop
description: "Stage 3-4 (Build and Test). Run the inner verification loop (make verify) after every increment and before claiming any task is done; fix code, never weaken tests. Replaces the former /verify command."
---

# Verifier Loop Skill

Give every agent a deterministic way to evaluate and prove its own work before a human reviews it. Invoke it as `/verifier-loop` in Claude Code or Cursor.

## 🎯 Process
1. **Never Report Done Without Running Verification**: Always execute `make verify` (or `./scripts/verify.sh`). It runs the docs chain, index, directive, agent-surface, boundary, and feature-map checks, `ruff check`, and the full pytest suite.
2. **Handle Failures Internally**:
   - If tests fail, diagnose the root cause in the implementation code.
   - **DO NOT modify the test assertions** to make a failing test pass unless the test was proven to contradict the approved spec.
3. **Before Claiming Completion**: Also run `make eval`, then hand off to the `verifier` subagent in a fresh context for an independent verdict.
4. **Attach Proof in Responses**:
   - Always report test count, pass/fail status, and linter output in your summary. Report anything not run as `not run`.
