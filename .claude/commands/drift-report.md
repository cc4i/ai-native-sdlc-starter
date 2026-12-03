---
description: Audit checked-in docs/specs/ against src/ and scripts/ for spec-to-code semantic drift
---

Follow `.gemini/skills/drift-report/SKILL.md` to audit active specifications under `docs/specs/` against current implementation files in `src/`, `scripts/`, and `tests/`.

Report findings categorized into:
1. **Missing Features**
2. **Incomplete Models**
3. **Logic Shortcuts**
4. **Architectural Divergence**

Cite exact `spec_path` sections and `code_path:line` evidence for every finding, or state `CLEAN` per audited spec when implementation matches all contracts.
