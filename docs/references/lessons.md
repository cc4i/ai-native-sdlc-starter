# Lessons

Post-mortems and empirical measurements worth preserving across sessions.

Root agent directives (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `DSH.md`, `CODEX.md`) stay concise and navigable. Route knowledge to the container that fits its lifecycle:

| Knowledge Kind | Where It Belongs |
|---|---|
| Must always hold, mechanically decidable | Blocking `PreToolUse` hook (`scripts/agent_guard.py`) or CI gate |
| Recurring judgment or domain invariant | Skill under `.gemini/skills/` + `.agents/skills/` paired with a regression test |
| Historical post-mortems, failure forensics, and measured timings | This file (`docs/references/lessons.md`) |

Order entries newest first. Add new post-mortems at the top with date, root cause, reproduction, and the permanent guard/test added.

---

## Template Entry

**YYYY-MM-DD.** One-sentence summary of what failed and why it escaped earlier checks.

- **Root cause:** Concrete mechanism (library default, race condition, env mismatch).
- **Why tests missed it:** Explain the gap between test doubles and real behavior.
- **Permanent guard:** Link to the regression test, hook rule, or CI gate that prevents recurrence.
