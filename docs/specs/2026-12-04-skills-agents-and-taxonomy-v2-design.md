---
slug: skills-agents-and-taxonomy-v2
kind: spec
status: approved
approved_by: Maintainer
approved_on: 2026-12-04
---

# Spec: Phase 3 Skills, Agents, Severity Taxonomy & Guard v2

**Linked Intent**: [`2026-12-04-skills-agents-and-taxonomy-v2-intent.md`](../intent/2026-12-04-skills-agents-and-taxonomy-v2-intent.md)  
**Author**: Architect Agent (`p3-architect`)  
**Date**: 2026-12-04  

---

## 1. Overview & Scope

- **Summary**: Unify review severities to `Blocker / Important / Nit`. Give `status: shipped` to Stage 5 alone. Tokenize layout paths in shipped skills. Add negative triggers and output checklists to every skill, a deeper `secure-api-design` with a checklist, and a native `bug-fix` skill. Activate a loop-safe Stop gate. Upgrade `agent_surfaces.py check` (links, cross-references, budgets, required sections, Windows copy fallback). Replace four front-matter parsers with one canonical parser. Let agents promote specs and plans on explicit human instruction, with an `approved_by` / `approved_on` stamp that the docs gate validates. Fix the guard's `str.replace` false positive and close the stdin and wrapper bypasses.
- **Target Users**: starter maintainers, coding agents, PR reviewers, downstream teams (bootstrap and `--update`), Windows contributors.
- **In Scope (11 pillars, premises verified on `acfd5f3`)**:

| # | Pillar | Premise check on `acfd5f3` | Verdict |
|---|---|---|---|
| a | Severity taxonomy (§3.3.A) | `src/tools/github_publisher.py:22-54` and `src/agent/review_agent.py:190-191` print `BLOCKER` as "Important" and `IMPORTANT` as "Consider". The prompts in `src/agent/semantic_reviewer.py:27-42` and `src/agent/gemini_reviewer.py:52-67` request `Important \| Consider \| Nit` and map the model's "Important" to `BLOCKER`. `REVIEW.md`, `review.template.md`, the skills, and the `verifier` already use `Blocker / Important / Nit`. `evals/eval-config.json` and `evals/run_evals.py` hold no severity labels. | Confirmed for docs and `src/`. **Narrowed**: eval graders are out of scope; a static scan test guards instead |
| b | `status: shipped` ownership (§3.3.B) | `.agents/agents/engineer.md:21` stamps `shipped`. `scripts/check_docs_chain.py:583-597` fails a fully ticked, non-shipped plan, so removing the stamp alone would break the engineer's `make verify` | Confirmed; resolved with a Stage 5 Ship box |
| c | Layout tokens (§3.3.C) | `intent-capture/SKILL.md:11` names `bands.yaml`. `drift-report/SKILL.md:3,8` hardcodes `src/` and `scripts/`; it never mentions `code_prefixes` | Confirmed. **Narrowed**: drift-report gets a tokenized reference to the guard config instead of a token inside a `code_prefixes` list |
| d | Skill guardrails (§3.3.D) | 0 of 9 skills have a negative-trigger section or an output checklist | Confirmed |
| e | `secure-api-design` (§3.3.E) | 151 words, 4 rules, no `checklist.md` | Confirmed |
| f | `bug-fix` skill (§3.3.F) | No such skill. The `tdd` description says "or fixing bugs". The Trigger Matrix has no bug route | Confirmed |
| g | Stop gate (§3.3.G) | `scripts/agent_guard.py:2732-2734` returns `allow`. `.agents/hooks.json` wires `Stop`. `.claude/settings.json` has no `Stop` | Confirmed |
| h | `agent_surfaces.py` (§3.3.H) | Rules 1–8 only. `sync` returns `ERROR` for a physical `.claude/skills` and has no copy fallback. A live scan finds 0 broken links and 27 valid cross-references today | Confirmed |
| i | Front-matter parsers (§3.3.I) | 4 parsers. Probes: `_front_matter_status("---\r\nstatus: draft\r\n---\r\n")` returns `None`, and `status: "draft"` returns `'"draft"'`. A CRLF draft spec therefore does not block code edits | Confirmed |
| j | Human-instructed approval (§3.3.J) | `AGENTS.md:10` "Only a human promotes them". `sdlc-guard.json` has `block_self_promotion: false`. `DEFAULT_CONFIG` has `True`. No artifact carries a machine-readable approval stamp; the §7 sign-off lines use 6 different phrasings | Confirmed |
| k | Guard FP and bypasses (§3.3.K) | In a temp repository (draft spec, default config) 4 inline-Python `str.replace(…, ".")` forms are denied as writes to `.`. 18 bypass forms are allowed: `bash <<EOF`, `cat <<EOF \| sh`, `echo … \| sh`/`bash`, `bash -s <<EOF`, `sudo`, `sudo -u`, `timeout`, `timeout -k`, `timeout … bash -c`, `exec`, `exec -a`, `xargs sh -c`, `xargs rm`, `xargs sed -i`, `find -exec sh -c`, `find -exec rm`, `find -delete` | Confirmed |

- **Out of Scope**:
  - Eval grader or `evals/eval-config.json` changes (premise false).
  - Analysis of shell code from files, `curl`, or other programs piped to a shell. Such code stays as unanalyzed as `bash script.sh`; see §5.
  - A `check_docs_chain.py` rule that requires the plan Ship box.
  - New bootstrap wizard rows, Claude Code `SubagentStop`, `ruff format --check` in `make verify`, signing, Phases 4–6.
  - Rewriting historical intents, specs, plans, or reviews.

---

## 2. User Stories & Acceptance Criteria (Gherkin Scenarios)

### Story 1: One severity vocabulary
**As a** reviewer  
**I want** every report, PR comment, prompt, and policy to use `Blocker / Important / Nit`  
**So that** a finding means the same thing wherever I read it

#### Scenario 1.1: Deterministic report and PR payload labels
```gherkin
Given a ReviewReport with 1 BLOCKER, 2 IMPORTANT and 7 NIT findings
When GitHubReviewPublisher(nit_cap=5).build_review_payload runs
Then the body contains "Blocker: 1, Important: 2, Nit: 5"
And inline comment headings start with "### 🚨 Blocker:", "### ⚠️ Important:" or "### 💡 Nit:"
And calculate_tally returns {"blocker": 1, "important": 2, "nit": 5}
And ReviewAgent.render_markdown contains "**Severity Tally**: `Blocker: 1, Important: 2, Nit: 5`"
And no output contains "Consider"
```

#### Scenario 1.2: Semantic prompt and parser
```gherkin
Given SEMANTIC_REVIEW_SYSTEM_PROMPT and the GeminiReviewer prompt
Then both list the ladder "Blocker", "Important", "Nit" and the schema "\"severity\": \"Blocker\" | \"Important\" | \"Nit\""
When a model returns severities "Blocker", "important", "CONSIDER", "Nit", "", and "Critical"
Then parse_severity maps them to BLOCKER, IMPORTANT, IMPORTANT, NIT, IMPORTANT, and IMPORTANT
And a missing "severity" key maps to IMPORTANT
And at most 5 NIT findings are kept
```

#### Scenario 1.3: Strict flag rename with deprecated alias
```gherkin
Given a passing Pass 1 report and a semantic report with 1 IMPORTANT finding
When "review-pr --semantic" runs
Then the verdict stays PASS and the summary ends with "(1 non-blocking advisory suggestion(s) from Pass 2)."
When "review-pr --semantic --strict-semantic-important" runs
Then the verdict is CHANGES_REQUESTED with summary "Changes Requested: Strict semantic Important gate flagged 1 advisory finding(s)."
When "review-pr --semantic --strict-semantic-consider" runs
Then the result equals the --strict-semantic-important run
And stderr contains "warning: --strict-semantic-consider is deprecated; use --strict-semantic-important"
And "review-pr --help" does not list --strict-semantic-consider
```

#### Scenario 1.4: A semantic Blocker still blocks
```gherkin
Given a semantic report with 1 BLOCKER finding
When merge_semantic_report runs with strict_semantic_important False
Then the verdict is BLOCKED
```

#### Scenario 1.5: No retired label in live surfaces (regression guard)
```gherkin
When tests/unit/test_severity_taxonomy.py scans the files listed in §3.3.A step 6
Then no line matches the retired-label pattern
And the scan fails when a fixture line "Tally: Important: 1, Consider: 0, Nit: 0" is injected
And the only allowed matches are the deprecated-flag lines in src/cli.py
```

### Story 2: Stage 5 owns `status: shipped`
**As an** engineer agent  
**I want** to finish the Build checkboxes without stamping `shipped`  
**So that** `make verify` stays green and only `pr-review` ships

#### Scenario 2.1: Build completes with the Ship box open
```gherkin
Given a plan at "status: in-progress" whose Build boxes are all "- [x]" and whose "Ship (Stage 5)" box is "- [ ]"
When "python3 scripts/check_docs_chain.py" runs
Then it exits 0
```

#### Scenario 2.2: pr-review ships in one edit
```gherkin
Given the plan from Scenario 2.1 and an implementation commit <sha> on the feat/ branch
When pr-review ticks the Ship box and sets "status: shipped" and "shipped: <sha>" in the same edit
Then check_docs_chain.py exits 0
```

#### Scenario 2.3: Engineer instructions no longer stamp
```gherkin
When .agents/agents/engineer.md is read
Then it contains no instruction to set "status: shipped"
And it tells the engineer to leave the Ship box unticked and hand off to pr-review
And .agents/skills/pr-review/SKILL.md step 5 tells pr-review to tick the Ship box and stamp in the same edit
And docs/templates/plan.template.md ends Section 3 with "### Execution Group 4: Ship (Stage 5, `pr-review` only)" holding exactly one "- [ ]" box
```

#### Scenario 2.4: Ticking the Ship box without stamping fails (unchanged gate)
```gherkin
Given a non-shipped plan whose every box, including Ship, is ticked
When check_docs_chain.py runs
Then it exits 1 with "every task is ticked but status is"
```

### Story 3: Layout-correct paths in shipped skills
**As a** downstream team  
**I want** shipped skills to name my real config paths  
**So that** agents follow instructions that resolve

#### Scenario 3.1: Tidy layout
```gherkin
When "bash bootstrap.sh <dir> --stack=python --yes" scaffolds the tidy layout
Then <dir>/.agents/skills/intent-capture/SKILL.md and <dir>/.agents/skills/bug-fix/SKILL.md contain "`.sdlc/bands.yaml`"
And <dir>/.agents/skills/drift-report/SKILL.md contains "`.sdlc/guard.json`"
And no file under <dir>/.agents/ contains "@BANDS_CFG_REL@", "@GUARD_CFG_REL@", or "@SDLC_SCRIPTS_REL@"
```

#### Scenario 3.2: Flat layout keeps the starter paths
```gherkin
When a flat-layout project is scaffolded
Then intent-capture names "`bands.yaml`" and drift-report names "`sdlc-guard.json`"
```

#### Scenario 3.3: Packer rejects a missing token source
```gherkin
Given embeds.json maps "`sdlc-guard.json`" for skill-drift-report
When the drift-report SKILL.md no longer contains "`sdlc-guard.json`"
Then "python3 scripts/build_bootstrap.py build" exits 2 with "token '`sdlc-guard.json`' does not occur in the source"
```

### Story 4: Skill guardrails
**As a** coding agent  
**I want** each skill to say when not to use it and what done looks like  
**So that** I pick the right skill and do not stop early

#### Scenario 4.1: Every catalog skill has both sections
```gherkin
When "python3 scripts/agent_surfaces.py check" runs on the starter
Then each of the 10 catalog skills has a "## Do NOT use when" section and a "## Output checklist" section
And each section holds at least one line starting with "- "
And the check prints "agent-surfaces: consistent" and exits 0
```

#### Scenario 4.2: Missing section on a catalog skill fails
```gherkin
Given a temp repo copy where .agents/skills/tdd/SKILL.md has no "## Do NOT use when" heading
When agent_surfaces.py check runs
Then it exits 1 with "rule 11: skill `tdd` is missing the `## Do NOT use when` section"
```

#### Scenario 4.3: Custom skills get notes, not violations
```gherkin
Given a temp repo with an extra skill ".agents/skills/team-style/SKILL.md" mapped in the matrix, without either section and with 700 words
When agent_surfaces.py check runs
Then it exits 0
And it prints "note: rule 11: skill `team-style` is missing the `## Do NOT use when` section"
And it prints "note: rule 11: skill `team-style` has 700 words (cap 600)"
```

### Story 5: Deeper secure-api-design
**As an** architect or engineer  
**I want** an itemized security checklist  
**So that** security review is repeatable and auditable

#### Scenario 5.1: Checklist exists with stable IDs
```gherkin
When .agents/skills/secure-api-design/checklist.md is read
Then it lists exactly 24 items "SEC-01" through "SEC-24", in order, each as "- [ ] **SEC-NN** (<OWASP id or `—`>) <text>"
And every OWASP API Security Top 10 (2023) category API1 through API10 is cited at least once
And SKILL.md links to it as "[checklist.md](checklist.md)" and stays at or below 600 words
```

#### Scenario 5.2: The checklist ships downstream
```gherkin
When a project is bootstrapped
Then <dir>/.agents/skills/secure-api-design/checklist.md equals the starter file byte for byte
And tests/unit/test_bootstrap_embed_parity.py covers it
```

### Story 6: Native bug-fix skill
**As a** developer reporting a defect  
**I want** a reproduce → regression test → fix path  
**So that** bugs get fixed test-first without inventing a feature spec

#### Scenario 6.1: Skill and matrix wiring
```gherkin
When agent_surfaces.py check runs
Then ".agents/skills/bug-fix/SKILL.md" exists with "name: bug-fix"
And the AGENTS.md Trigger Matrix Stage 1 row lists "`bug-fix`"
And the bootstrapped AGENTS.md template lists it too
And the check exits 0
```

#### Scenario 6.2: Restorative fix uses parent none
```gherkin
Given an accepted intent with slug "fix-tally-off-by-one"
And a plan "<T>-fix-tally-off-by-one-plan.md" with "parent: none", "status: approved", "approved_by: Maintainer", and "approved_on: <T>"
When code under src/ is edited on a feat/ branch
Then agent_guard.py allows the edit
And check_docs_chain.py exits 0
```

#### Scenario 6.3: tdd no longer claims bug entry
```gherkin
When .agents/skills/tdd/SKILL.md front matter is read
Then its description does not contain "fixing bugs"
And its "## Do NOT use when" section points reported defects to "`bug-fix`"
```

### Story 7: Stop gate
**As a** maintainer  
**I want** agents kept working when fast gates fail on their uncommitted changes  
**So that** turns do not end with a broken docs chain, stale index, surface drift, or a stale bootstrap.sh

#### Scenario 7.1: Antigravity normal stop with a failing gate
```gherkin
Given a git repo whose working tree has an uncommitted change
And "python3 scripts/generate_docs_index.py --check" exits 1
When agent_guard.py receives {"terminationReason": "NO_TOOL_CALL", "continuationActive": false, "fullyIdle": true}
Then it prints JSON with "decision": "continue"
And "reason" starts with "SDLC Stop gate: 1 fast check(s) fail on the current working tree."
And "reason" contains "python3 scripts/generate_docs_index.py --check (exit 1)"
And the process exits 0
```

#### Scenario 7.2: Claude Code stop with a failing gate
```gherkin
Given the same repo state
When agent_guard.py receives {"hook_event_name": "Stop", "stop_hook_active": false, "session_id": "s"}
Then it writes the same reason to stderr and exits 2
```

#### Scenario 7.3: Loop guard, abnormal termination, clean tree, disabled gate
```gherkin
When the Antigravity payload has "continuationActive": true
Or the Claude payload has "stop_hook_active": true
Or "terminationReason" is any value other than "NO_TOOL_CALL" (for example "USER_CANCELED", "ERROR", "MAX_INVOCATIONS", "model_stop")
Or "git status --porcelain" prints nothing
Or the guard config sets "enable_stop_gate": false
Or the repo is not a git work tree
Then the decision is "allow" and no gate script runs
```

#### Scenario 7.4: Gates pass
```gherkin
Given a dirty tree where every gate exits 0
When a normal stop payload arrives
Then the decision is "allow" (Antigravity prints {"decision": "allow"}; Claude exits 0 with no output)
```

#### Scenario 7.5: Timeouts and missing scripts fail open
```gherkin
Given a gate that runs longer than 2 s, or a gate script that does not exist (for example scripts/build_bootstrap.py downstream)
When a normal stop payload arrives
Then that gate counts as passing
And each gate's timeout is min(2.0, 8.0 - elapsed) seconds, and a gate is skipped when that value is below 0.5
And the hook finishes within the 10 s harness timeout
```

#### Scenario 7.6: Malformed payload
```gherkin
When stdin is empty, not JSON, or a JSON array
Then agent_guard.py exits 0 with no output (unchanged fail-open)
```

### Story 8: agent_surfaces.py check v2
**As a** maintainer  
**I want** link, cross-reference, budget, and Windows checks  
**So that** surfaces stay navigable and work on every OS

#### Scenario 8.1: Broken relative link
```gherkin
Given .agents/skills/tdd/SKILL.md contains "[tests.md](test.md)" outside a code fence
When agent_surfaces.py check runs
Then it exits 1 with "rule 9: .agents/skills/tdd/SKILL.md:<line>: broken link `test.md`"
And links to "http://", "https://", "mailto:", or "#…" targets, and links inside ``` fences or `inline code`, are not checked
```

#### Scenario 8.2: Unknown skill or subagent reference
```gherkin
Given AGENTS.md contains "run the `bugfix` skill" and an agent file contains "the `reviewer` subagent"
When agent_surfaces.py check runs
Then it exits 1 with "rule 10: AGENTS.md:<line>: unknown skill `bugfix`"
And "rule 10: .agents/agents/<file>.md:<line>: unknown subagent `reviewer`"
And "`brainstorming` skill" passes because it is in COMPANION_SKILLS
And a backticked slash command "`/drift-reprt`" in AGENTS.md fails with "unknown skill `drift-reprt`", while "`/egm:egm-review`" is ignored
```

#### Scenario 8.3: Budgets
```gherkin
Given a catalog SKILL.md with 601 words, or a description of 1025 characters, or a catalog subagent with 601 words, or a skill support file with 1201 words
When agent_surfaces.py check runs
Then it exits 1 with a "rule 11:" line naming the file, the measured value, and the cap
```

#### Scenario 8.4: Copy fallback when symlinks are unavailable
```gherkin
Given os.symlink raises OSError for .claude/skills
When "python3 scripts/agent_surfaces.py sync" runs
Then .claude/skills is a directory copy of .agents/skills plus ".agent-surfaces-copy"
And sync prints "copied  .claude/skills <- .agents/skills (symlinks unavailable)" and exits 0
And "agent_surfaces.py check" exits 0 and prints "note: rule 2: `.claude/skills` is a local copy; never commit it"
```

#### Scenario 8.5: Copy drift and forced copy
```gherkin
Given a copy-mode .claude/skills whose tdd/SKILL.md differs from .agents/skills/tdd/SKILL.md
When agent_surfaces.py check runs
Then it exits 1 with "rule 2: `.claude/skills` copy drifted from .agents/skills; run agent_surfaces.py sync --copy"
When "agent_surfaces.py sync --copy" runs
Then the copy is rebuilt and check exits 0
And a physical .claude/skills directory without ".agent-surfaces-copy" is never deleted (sync keeps its existing ERROR)
```

#### Scenario 8.6: Git symlink placeholder file
```gherkin
Given core.symlinks=false left .claude/skills as a regular file containing "../.agents/skills"
When agent_surfaces.py check runs
Then it exits 1 with "rule 2: `.claude/skills` is a symlink placeholder file (core.symlinks=false); run agent_surfaces.py sync"
When agent_surfaces.py sync runs
Then the placeholder is replaced by a symlink, or by a copy when symlinks are unavailable
```

### Story 9: One front-matter parser
**As a** maintainer  
**I want** every gate to read front matter the same way  
**So that** CRLF files and quoted values cannot slip past the guard

#### Scenario 9.1: CRLF draft spec blocks code edits
```gherkin
Given docs/specs/<T>-x-design.md uses CRLF line endings and "status: draft"
When an agent writes src/app.py
Then agent_guard.py denies it with "sits at `status: draft`"
And check_docs_chain.py reads the spec without a "no YAML front matter block" problem
And generate_docs_index.py lists the spec
```

#### Scenario 9.2: Quoted values
```gherkin
Given a plan with status: "draft" (double quotes), or status: 'draft' # note
Then all four parsers return "draft"
```

#### Scenario 9.3: Byte-identical copies
```gherkin
When tests/unit/test_front_matter_parity.py extracts _split_front_matter and _front_matter_value with ast from agent_guard.py, check_docs_chain.py, generate_docs_index.py, and agent_surfaces.py
Then the 4 source segments of each function are identical
And the behavior table in §3.3.I passes against the agent_guard.py copy
```

#### Scenario 9.4: No regression on existing artifacts
```gherkin
When each old parser and the new parser read the files that parser consumes at acfd5f3 (the guard, docs-chain, and index parsers on docs/**; the agent_surfaces parser on .agents/**; 117 files in total)
Then they return identical fields
```

#### Scenario 9.5: Malformed blocks
```gherkin
Given front matter with no closing "---", or status: "draft (unclosed quote)
Then the parser returns None for the unclosed block, and the literal "\"draft" for the unclosed quote
And check_docs_chain.py reports "no YAML front matter block" or "status `\"draft` is not one of: approved, draft, superseded" respectively
```

### Story 10: Human-instructed approval with an audit stamp
**As a** maintainer  
**I want** agents to promote a spec or plan when I explicitly approve it in chat, leaving a stamp  
**So that** approval is fast and every promotion is attributable

#### Scenario 10.1: Agent promotes on explicit instruction
```gherkin
Given "block_self_promotion": false and "require_approval_stamp": true in sdlc-guard.json
And a draft spec "docs/specs/<T>-x-design.md"
And the human writes "approve docs/specs/<T>-x-design.md"
When the agent edits the spec to "status: approved", "approved_by: Maintainer", "approved_on: <T>" in one edit
Then agent_guard.py allows the edit
And check_docs_chain.py exits 0
```

#### Scenario 10.2: Promotion without a stamp is denied at edit time
```gherkin
Given the same config
When the agent edits a draft spec to "status: approved" without approved_by or approved_on
Then agent_guard.py denies with "promoting `docs/specs/<T>-x-design.md` out of `status: draft` requires `approved_by: <human name>` and `approved_on: YYYY-MM-DD` in the same edit"
```

#### Scenario 10.3: Invalid stamps
```gherkin
Given an approved spec "docs/specs/<T>-x-design.md"
When approved_by is "", "agent", "Claude", "@verifier", "TBD", "[name]", or longer than 100 characters
Or approved_on is "2026-13-01", "12/06/2026", <T-1> (earlier than the file date), or <T+2> (later than tomorrow)
Then check_docs_chain.py exits 1 with a message naming the field and the rule
And agent_guard.py denies the promoting edit with the same rule text
```

#### Scenario 10.4: Plan approval cannot predate its spec approval
```gherkin
Given a spec "docs/specs/<T-1>-x-design.md" with approved_on <T>
And its plan "docs/plans/<T-1>-x-plan.md" with approved_on <T-1>
When check_docs_chain.py runs
Then it exits 1 with "approved_on <T-1> is earlier than parent spec approval <T>"
```

#### Scenario 10.5: Drafts carry no stamp
```gherkin
Given a draft spec with "approved_by: Maintainer"
When check_docs_chain.py runs
Then it exits 1 with "draft artifact carries an approval stamp; remove it or promote the artifact"
```

#### Scenario 10.6: Grandfathering and back-compat
```gherkin
Given this repository sets "approval_stamp_since": "2026-12-05"
Then approved specs and shipped plans dated before 2026-12-05 without stamps pass
But any stamp present on them is still validated
Given a downstream guard config with no "require_approval_stamp" key
Then no stamp is required and present stamps are still validated
```

#### Scenario 10.7: Strict repositories still deny agent promotion
```gherkin
Given "block_self_promotion": true
When an agent edits a draft spec to "status: approved" with a valid stamp
Then agent_guard.py denies with "cannot self-promote existing design spec"
And the human edits the status and stamp manually
```

#### Scenario 10.8: Silence is not approval
```gherkin
Given the human replies "looks good", "ok", "continue", or "go ahead"
Then the agent does not promote and asks "Approve <path>? [y/N]"
And only "y" or "yes" to that question, or a message containing approve/approved/promote/sign off that names the artifact, counts as explicit approval
```

### Story 11: Guard false positive and bypasses
**As a** maintainer  
**I want** the guard to allow string manipulation and deny wrapped writes  
**So that** it neither blocks legitimate scripts nor lets wrappers bypass it

#### Scenario 11.1: str.replace is not a write
```gherkin
Given a temp repo with a draft spec and the default config
When check_bash runs "python3 - <<'PY'\nprint('a.b'.replace(\".\", \"_\"))\nPY"
Or "python3 -c 'print(\"a/b\".replace(\"/\", \".\"))'"
Or node code calling "s.replace('.', '/')" next to fs.writeFileSync('out.txt', s)
Then the decision is "allow"
And "python3 -c 'import pathlib; pathlib.Path(\"src/a.py\").replace(\"src/b.py\")'" is denied
And "python3 -c 'import os; os.replace(\"src/a.py\", \"src/b.py\")'" is denied
```

#### Scenario 11.2: Shell code from heredoc, here-string, and literal pipes
```gherkin
Given a temp repo with a draft spec docs/specs/<T>-x-design.md and the default config
When check_bash runs any of:
  | bash <<'EOF'\nsed -i '' 's/status: draft/status: approved/' docs/specs/<T>-x-design.md\nEOF |
  | bash -s <<EOF\nrm -rf src/x.py\nEOF |
  | cat <<'EOF' \| sh\nrm -rf src/x.py\nEOF |
  | echo "rm -rf src" \| sh |
  | printf 'rm -rf src/x.py\n' \| bash |
  | bash <<< "rm -rf src/x.py" |
Then the decision is "deny"
And "bash <<'EOF'\necho hello\nEOF", "echo 'git status' | bash", and "bash scripts/run.sh < input.txt" are allowed
```

#### Scenario 11.3: Wrappers
```gherkin
When check_bash runs any of:
  | sudo rm -rf src/x.py |
  | sudo -u root rm -rf src/x.py |
  | sudo -e src/x.py |
  | timeout 5 rm -rf src/x.py |
  | timeout -k 2 5s rm -rf src/x.py |
  | timeout 5 bash -c 'rm -rf src/x.py' |
  | exec rm -rf src/x.py |
  | exec -a foo rm -rf src/x.py |
  | sudo git push origin main |
  | timeout 60 git commit -n -m x |
Then the decision is "deny"
And "sudo ls /", "timeout 5 make verify-fast", and "exec 3>&-" are allowed
```

#### Scenario 11.4: xargs
```gherkin
When check_bash runs any of:
  | echo src/x.py \| xargs sh -c 'rm -f "$0"' |
  | echo x \| xargs rm -f src/x.py |
  | echo src/x.py \| xargs rm -f |
  | git ls-files \| xargs rm -f |
Then the decision is "deny"
And the reason for the last form ends with "(operands supplied by `xargs`/`find` are not statically known; pass explicit paths)"
And "git ls-files | xargs grep -n TODO" is allowed
```

#### Scenario 11.5: find
```gherkin
When check_bash runs any of:
  | find src -name '*.py' -exec sh -c 'rm -f "$1"' _ {} \; |
  | find src -name '*.py' -exec rm -f {} \; |
  | find src -name '*.py' -delete |
  | find . -name '*.pyc' -delete |
Then the decision is "deny"
And "find src -name '*.py' -exec grep -n x {} +" is allowed
And on a branch with an approved plan and "block_self_promotion": false, "find src -name '*.pyc' -delete" is allowed
```

#### Scenario 11.6: Nesting limit still fails closed
```gherkin
When a heredoc-fed shell nests 7 levels of "bash <<EOF" or "sh -c"
Then check_bash denies with "deeper than 6 levels"
```

---

## 3. Architecture & Interface Contracts

### 3.1 System Architecture Diagram (Mermaid)

```mermaid
flowchart LR
    subgraph Harness["Agent harnesses (untrusted actor)"]
        CC["Claude Code"]
        AG["Antigravity"]
        Other["Codex / Cursor / Copilot / DSH"]
    end
    subgraph Hooks["Hook wiring"]
        CS[".claude/settings.json - PreToolUse + Stop (new)"]
        HJ[".agents/hooks.json - PreToolUse + Stop"]
        GH[".githooks pre-commit / pre-push"]
    end
    subgraph Guard["scripts/agent_guard.py (trust boundary)"]
        PTU["evaluate_pre_tool_use - shell expansion v2 + write checks + approval-stamp check"]
        STOP["evaluate_stop (activated)"]
        FM1["_split_front_matter (copy 1)"]
    end
    subgraph Gates["Deterministic gates"]
        DC["check_docs_chain.py + approval stamps - _split_front_matter (copy 2)"]
        IDX["generate_docs_index.py - _split_front_matter (copy 3)"]
        AS["agent_surfaces.py check - rules 1-11 + copy sync - _split_front_matter (copy 4)"]
        BB["build_bootstrap.py --check (starter only)"]
    end
    subgraph Content["Canonical content"]
        AGM["AGENTS.md rules 1-2 + matrix"]
        SK[".agents/skills/* (10 incl. bug-fix) + checklist.md"]
        AGT[".agents/agents/* (4)"]
        RV["REVIEW.md + templates"]
        Docs[("docs/intent | specs | plans")]
        Cfg[("sdlc-guard.json")]
    end
    subgraph Review["src review engine"]
        Model["models.review.parse_severity"]
        SR["semantic / gemini reviewers"]
        Pub["github_publisher + review_agent"]
        CLI["cli review-pr - --strict-semantic-important"]
    end
    Packer["build_bootstrap.py + scripts/bootstrap/*"] --> Boot[("bootstrap.sh")]
    Boot -->|"scaffold / --update"| Downstream[("Downstream repo")]

    CC --> CS --> Guard
    AG --> HJ --> Guard
    Other --> GH --> DC
    STOP -->|"run, 2 s each"| DC & IDX & AS & BB
    PTU --> Cfg
    PTU --> Docs
    DC --> Docs
    IDX --> Docs
    AS --> SK & AGT & AGM
    SR --> Model --> Pub --> CLI
    SK & AGT & AGM & RV & Guard & DC & IDX & AS --> Packer
```

### 3.2 Sequence Diagram for Complex Flows (Mermaid)

Human-instructed promotion (§3.3.J):

```mermaid
sequenceDiagram
    autonumber
    actor Human
    participant Agent
    participant Guard as "agent_guard.py (PreToolUse)"
    participant FS as "docs/specs/*.md"
    participant DC as "check_docs_chain.py"

    Agent->>Human: Draft ready. Approve docs/specs/X-design.md? [y/N]
    alt Ambiguous reply ("ok", "looks good", "continue")
        Human-->>Agent: looks good
        Agent->>Human: Approve docs/specs/X-design.md? [y/N]
    else Explicit approval
        Human-->>Agent: approve the spec / y
        Agent->>Guard: Edit: status draft -> approved + approved_by + approved_on
        alt block_self_promotion true
            Guard-->>Agent: deny (cannot self-promote)
            Agent->>Human: Please set status and stamp yourself
        else stamp missing or invalid (require_approval_stamp true)
            Guard-->>Agent: deny (requires approved_by / approved_on)
        else valid stamp
            Guard-->>Agent: allow
            Agent->>FS: write
            Agent->>DC: python3 scripts/check_docs_chain.py
            DC-->>Agent: exit 0 (stamp valid, dates ordered)
        end
    end
```

Stop gate (§3.3.G):

```mermaid
sequenceDiagram
    autonumber
    participant H as "Harness (Antigravity / Claude Code)"
    participant G as "agent_guard.py evaluate_stop"
    participant Git as "git status --porcelain"
    participant S as "Gate scripts (2 s each, 8 s budget)"

    H->>G: Stop payload
    alt loop guard set, abnormal termination, gate disabled, or no git
        G-->>H: allow
    else normal stop
        G->>Git: status (2 s timeout)
        alt clean tree or git error
            G-->>H: allow
        else dirty tree
            loop check_docs_chain, index --check, agent_surfaces check, build_bootstrap --check
                G->>S: run (missing script or timeout counts as pass)
                S-->>G: exit code + output tail
            end
            alt any non-zero exit
                G-->>H: Antigravity decision continue + reason / Claude stderr + exit 2
            else all zero
                G-->>H: allow
            end
        end
    end
```

### 3.3 Detailed Design

#### A. Severity taxonomy

1. **Canonical labels**: `Blocker`, `Important`, `Nit`. `Severity` enum values stay `BLOCKER`, `IMPORTANT`, `NIT`.
2. **Fate of `Consider`**: retired as a label. It is never emitted. It is accepted only as a case-insensitive input alias for `IMPORTANT` when parsing LLM JSON, because older prompts and cached model behavior may still produce it.
3. **`src/models/review.py`**: add and export `parse_severity(raw: object) -> Severity`. It applies `str(raw).strip().upper()` and maps `BLOCKER` → `BLOCKER`, `IMPORTANT` and `CONSIDER` → `IMPORTANT`, `NIT` → `NIT`, and anything else (including empty and missing) → `IMPORTANT`. `_parse_findings_report` in `semantic_reviewer.py` and the parse loop in `gemini_reviewer.py` call it (missing key passes `None`). The 5-Nit cap is unchanged.
4. **Prompts** (`SEMANTIC_REVIEW_SYSTEM_PROMPT` and the Gemini prompt): replace the ladder with exactly:
   - `- Blocker: Breaks behavior, leaks data, or violates a stated policy.`
   - `- Important: Real but arguable. Missing guard, fragile assumption.`
   - `- Nit: Style, naming, minor phrasing (MAX 5 Nits total, then stop).`
   and the schema line with `"severity": "Blocker" | "Important" | "Nit",`. Model "Blocker" keeps blocking, as model "Important" did before, so blocking semantics are unchanged.
5. **Output**: `GitHubReviewPublisher.calculate_tally` returns keys `blocker`, `important`, `nit`. `format_tally_line` returns `Blocker: {b}, Important: {i}, Nit: {n}`. Inline badges are `🚨 Blocker`, `⚠️ Important`, `💡 Nit`. `ReviewAgent.render_markdown` uses the same tally line. Docstrings drop the "Consider" wording.
6. **CLI** (`src/cli.py`): `merge_semantic_report(..., strict_semantic_important: bool = False)`. The strict summary becomes `Changes Requested: Strict semantic Important gate flagged {n} advisory finding(s).` Add `--strict-semantic-important` (`dest="strict_semantic_important"`, help `Escalate semantic 'Important' findings to blocking CHANGES_REQUESTED (advisory by default)`). Keep `--strict-semantic-consider` with the same `dest`, `help=argparse.SUPPRESS`, and an `argparse.Action` subclass that sets the flag and prints `warning: --strict-semantic-consider is deprecated; use --strict-semantic-important` to stderr.
7. **Docs**: `REVIEW.md` governance bullet → `By default, semantic Pass 2 \`Important\` findings publish as non-blocking advisory comments (pass \`--strict-semantic-important\` to fail CI on them); semantic \`Blocker\` findings always block.` The bootstrapped `scripts/bootstrap/templates/REVIEW.md` line 19 → `- **Non-Blocking Advisory Semantic \`Important\` (Default)**: Semantic Pass 2 \`Important\` findings publish as advisory PR feedback unless strict blocking is opted in; deterministic Blockers and Importants remain blocking.` Also update `.github/workflows/ci.yml:133` comment, `ONBOARDING.md:142` (`Blocker: n, Important: n, Nit: n`), and `docs/FEATURE-MAP.md:13` (`--strict-semantic-important`).
8. **Regression scan** `tests/unit/test_severity_taxonomy.py` (Create). Files: `REVIEW.md`, `AGENTS.md`, `README.md`, `ONBOARDING.md`, `docs/FEATURE-MAP.md`, `bootstrap.sh`, and every tracked file under `src/`, `.agents/`, `docs/templates/`, `.github/workflows/`, `scripts/bootstrap/templates/`. Pattern: `⚠️ Consider|Consider:|"Consider"|\`Consider\`|\bconsider_count\b|\[['"]consider['"]\]|strict-semantic-consider|strict_semantic_consider`. The only allowed matches are the deprecated-flag lines in `src/cli.py`. The upper-case `"CONSIDER"` alias in `src/models/review.py` does not match the pattern. Test files are not scanned. `tests/unit/test_semantic_reviewer.py` and `test_gemini_reviewer.py` each keep one assertion that a model severity `"Consider"` maps to `IMPORTANT`, and `test_cli_pr.py` keeps one assertion for the deprecated flag. A self-test feeds the fixture line `Tally: Important: 1, Consider: 0, Nit: 0` into the matcher and asserts that it is caught.
9. **Tests to update** (they assert the old labels, which contradicts this spec): `tests/unit/test_github_publisher.py`, `test_cli_pr.py`, `test_gemini_reviewer.py`, `test_semantic_reviewer.py`, and any `tests/integration/test_pr_review.py` tally assertion.

#### B. `status: shipped` ownership

1. `docs/templates/plan.template.md`: replace the italic note after Execution Group 3 with:
   ```markdown
   ### Execution Group 4: Ship (Stage 5, `pr-review` only)
   - [ ] **Ship**: `pr-review` ticks this box and, in the same edit, sets `status: shipped` and `shipped: <sha>` (the implementation commit) on the feature branch before the merge. The engineer never ticks it.
   ```
2. `.agents/agents/engineer.md` step 5 → `5. **After the final Build checkbox**: regenerate \`docs/INDEX.md\` if docs changed and hand off to \`pr-review\`. Leave the plan's Ship (Stage 5) box unticked and never set \`status: shipped\`; Stage 5 owns that stamp. If the plan has no Ship box, stop and ask for one instead of ticking the last box.`
3. `.agents/skills/pr-review/SKILL.md` step 5: "tick the plan's Ship box and, in the same edit, set `status: shipped` with `shipped: <sha>`".
4. `.agents/skills/plan-author/SKILL.md` step 5: the last group is always the Ship group with exactly one unticked box.
5. `AGENTS.md` and `scripts/bootstrap/templates/AGENTS.md` Trigger Matrix: Stage 3 exit → `Build checkboxes complete (the Ship box stays open), tests green`. Stage 5 exit → `` `pr-review` ticks the Ship box and stamps `status: shipped` + `shipped: <sha>` on the branch, then PR merged with `--merge` ``.
6. `docs/plans/README.md` rule 9 and `scripts/bootstrap/templates/plans-README.md` rule 9: "Tick Build tasks as you complete them. Stage 5 (`pr-review`) ticks the Ship box and stamps `status: shipped` + `shipped: <short-sha>` in the same edit on the feature branch before merging; …" (rest unchanged).
7. No gate change. `check_finished_plans_are_stamped` keeps failing a fully ticked non-shipped plan, which is now only reachable by ticking the Ship box early.

#### C. Layout tokens

1. `intent-capture/SKILL.md` keeps the literal `` `bands.yaml` ``. `embeds.json` entry `skill-intent-capture` tokens become `[["scripts/", "@SDLC_SCRIPTS_REL@/"], ["`bands.yaml`", "`@BANDS_CFG_REL@`"]]`.
2. `drift-report/SKILL.md`:
   - Description: `"Stage 6 (Maintain). Audit approved docs/specs/ specifications against the implementation code under the configured code_prefixes to surface semantic drift, missing features, incomplete models, and logic shortcuts. Invoke as /drift-report."`
   - Body first paragraph: replace "live code in `src/` and `scripts/`" with "live code under the `code_prefixes` paths configured in `sdlc-guard.json`".
   - `embeds.json` entry `skill-drift-report` changes from `verbatim` to `tokenized` with tokens `[["`sdlc-guard.json`", "`@GUARD_CFG_REL@`"]]`.
3. `apply_layout_tokens` in `template.sh` already rewrites every file under `.agents/`, so no template change is needed for substitution.

#### D. Skill guardrails

Every `SKILL.md` gets, after its process section, two sections with these exact headings: `## Do NOT use when` (bullets `- ` naming the situation and the redirect) and `## Output checklist` (bullets `- [ ] `). Content per skill:

| Skill | Do NOT use when (→ redirect) | Output checklist |
|---|---|---|
| `intent-capture` | An intent for this slug is already `accepted` (→ `spec-architect`). The request is a reproducible defect (→ `bug-fix`, which calls this skill for its intent). The user asks for design, libraries, or code (→ `spec-architect` / `plan-author`). | File at `docs/intent/YYYY-MM-DD-<slug>-intent.md` with `kind: intent`, `status: proposed`. Every template section filled; unknowns under Open Questions. Out of Scope lists at least one item. No implementation or library choices. `docs/INDEX.md` regenerated. Human asked to accept. |
| `spec-architect` | The intent is not `accepted` (→ `intent-capture`). An approved spec already covers the change (→ `plan-author`). A restorative bug fix changes no contract (→ `bug-fix`). Reviewing someone else's spec (→ `adversarial-review`). | `status: draft`, slug equals the intent's. §3.1 flowchart and §3.2 sequence (or explicit N/A). Gherkin for every requirement, including failure cases. §4 Alternatives and §5 Risks filled. Zero open decisions. `adversarial-review` run (max 2 passes) with every finding dispositioned. INDEX regenerated. Human asked to approve. |
| `plan-author` | The parent spec is `draft` or missing, unless `bug-fix` classified the work as restorative (`parent: none`) (→ `spec-architect`). Implementing an approved plan (→ `tdd` with `engineer`). The spec needs design changes (→ `spec-architect`). | `status: draft` and `parent` set. File Change Map marks every path Create, Modify, or Delete. Zero decisions. Each group runs Red → Green → Refactor and ends with `make verify`. Final Ship (Stage 5) group with one unticked box. Risk matrix and proof commands. Plan-pass review run. INDEX regenerated. Human asked to approve. |
| `adversarial-review` | You authored the artifact in this context (→ spawn a fresh reviewer). A third pass would be needed (→ stop at 2 and escalate). The task is to apply fixes (→ the author). Routine verification (→ `verifier-loop`). | Paraphrase recorded first. Every finding has a severity (`Blocker`, `Important`, `Nit`) and a disposition (`PROPOSE FIX`, `CONTEST`, `ESCALATE`, `DECLINE`). Incomplete reviewers listed as `not run`. At most 2 passes. Settled findings not reopened. Report follows `review.template.md`. |
| `secure-api-design` | The change touches no endpoint, auth flow, data model, secret, or external input (→ skip). Pure docs. Dependency CVE triage alone (→ `pr-review`). | Every applicable `checklist.md` item recorded as `pass`, `fail`, or `N/A (<reason>)`. No secrets in code, config, fixtures, or logs. Authorization on every new route. Inputs schema-validated. Failures recorded as findings with a severity. |
| `tdd` | Entry point for a reported defect (→ `bug-fix`). No approved or in-progress plan (→ `plan-author`). Docs-only change. | Each slice's Red observed failing for the expected reason before code. Minimal Green. No weakened, skipped, or deleted tests. Mocks only at boundaries. `make verify` after each slice. Plan box ticked per step. |
| `verifier-loop` | An independent verdict is needed (→ `verifier` subagent in a fresh context). Reviewing a spec or plan (→ `adversarial-review`). | `make verify` exit 0 with the test count. `make eval` exit 0 before claiming done. Lint output reported. Anything skipped listed as `not run`. Failures fixed in code, never in tests. |
| `pr-review` | `make verify` or `make eval` fails, or Build boxes are open (→ `verifier-loop` / `tdd`). On `main`. Post-merge drift (→ `drift-report`). | Verdict plus findings by `Blocker` / `Important` / `Nit`. Formal report saved under `docs/reviews/` when requested. Ship box ticked and `status: shipped` + `shipped: <sha>` set in one edit on the `feat/` branch. INDEX regenerated. Merged only with `gh pr merge --merge`. |
| `drift-report` | Pre-merge review (→ `pr-review`). The spec is `draft` or `superseded`. You intend to fix drift in the same pass (→ report first; fixes go through `bug-fix` or a new intent). | Specs audited and files inspected listed. Each finding cites `spec_path:section`, `code_path:line`, and one of the 4 categories. Status `CLEAN` or findings. One remediation per finding (code fix via `bug-fix`, spec amendment, or new intent). |
| `bug-fix` | The change adds behavior or alters a specified contract (→ `intent-capture` then `spec-architect`). The defect cannot be reproduced (→ record it under the intent's Open Questions and stop). A `bands.yaml` breach without a known defect (→ `intent-capture` with the incident template, then return here). | Reproduction command plus observed vs expected recorded in the intent. Intent accepted. Classification (restorative or contract-changing) recorded. Plan approved (`parent: none` only if restorative). First step is a regression test that fails for the reported reason. Minimal fix. `make verify` exit 0. Lesson appended to `docs/references/lessons.md` when the root cause is a recurring class. |

The `tdd` description becomes `"Stage 3 (Build). Behavioral Test-Driven Development (TDD). Use when building plan steps test-first with vertical slices, pre-agreed public seams, and boundary-only mocking."`

#### E. `secure-api-design`

1. `SKILL.md` (≤ 600 words) sections: `## When to use` (Stage 2a: apply to spec §3.4 and §6; Stage 3: apply while coding; Stage 5: review pass), `## Core rules` (8 numbered rules: authentication and authorization; input validation; output and errors; secrets; data privacy; transport and browser surface; resource limits and resilience; logging and audit), `## Checklist` (one sentence pointing to [checklist.md](checklist.md) and the recording format `SEC-NN: pass | fail | N/A (<reason>)` in spec §6 or the review report), `## Do NOT use when`, `## Output checklist`.
2. `checklist.md` (Create, ≤ 1200 words), each line `- [ ] **SEC-NN** (<OWASP API 2023 id or —>) <text>`:

| ID | OWASP | Item |
|---|---|---|
| SEC-01 | API2 | Every non-public endpoint requires authentication; public endpoints are listed explicitly. |
| SEC-02 | API1 | Every handler that takes an object ID verifies the caller may access that object. |
| SEC-03 | API3 | Responses expose only allowed properties; writes accept only allowed properties (no mass assignment). |
| SEC-04 | API5 | Privileged functions check role or scope server-side; deny by default. |
| SEC-05 | API1 | Queries are scoped by the tenant from the verified token, never from client input. |
| SEC-06 | API2 | Tokens are verified for signature, issuer, audience, and expiry; no tokens in URLs. |
| SEC-07 | API3 | Request bodies validate against a strict schema; unknown fields are rejected. |
| SEC-08 | API4 | Body size, array length, string length, and pagination `limit` have maximums. |
| SEC-09 | API8 | Queries are parameterized; no string-built shell commands, `shell=True`, or `eval` of input. |
| SEC-10 | — | File paths from input are normalized and confined to an allowlisted base directory. |
| SEC-11 | API7 | Outbound URLs from input match an allowlist; private, loopback, and link-local ranges are blocked. |
| SEC-12 | API8 | Untrusted input is never deserialized with unsafe loaders (`pickle`, `yaml.load`, or equivalents). |
| SEC-13 | API4 | Per-identity and per-IP rate limits on auth and expensive endpoints; `429` with `Retry-After`. |
| SEC-14 | API10 | Every outbound call has a timeout; retries are bounded with backoff; critical dependencies have a circuit breaker. |
| SEC-15 | API6 | Sensitive business flows (signup, checkout, password reset) have per-flow abuse limits. |
| SEC-16 | — | Secrets come from the environment or a secret manager; none in code, config, fixtures, or logs. |
| SEC-17 | — | PII and secrets are never logged; error responses carry no stack traces or internal identifiers. |
| SEC-18 | — | New stored PII has a documented purpose, minimization, and retention period. |
| SEC-19 | — | Sensitive data is encrypted in transit (TLS ≥ 1.2) and at rest where stored. |
| SEC-20 | API8 | CORS uses an allowlist (no `*` with credentials); cookies are `Secure`, `HttpOnly`, and `SameSite`. |
| SEC-21 | API2 | Errors use one envelope; auth endpoints do not reveal account existence by message or timing. |
| SEC-22 | — | Security events (login, permission change, failed authorization) are audit-logged with a correlation ID. |
| SEC-23 | API9 | New or changed endpoints are documented with a version in spec §3.4; retired versions are removed. |
| SEC-24 | API10 | New dependencies are pinned and scanned; third-party API responses are validated before use. |

3. Packaging: new embed `skill-secure-api-design-checklist` (`verbatim`, source and target `.agents/skills/secure-api-design/checklist.md`), marker right after `: SDLC_EMBED skill-secure-api-design`.

#### F. `bug-fix` skill

1. `.agents/skills/bug-fix/SKILL.md` (Create, ≤ 600 words). Front matter: `name: bug-fix`, description `"Stages 1-3 (Intent, Plan, Build) for defects. Reproduce a reported bug, capture it as an intent, classify the fix as restorative or contract-changing, then fix it test-first with a regression test that fails for the reported reason."`
2. `## Process`:
   1. **Reproduce** read-only. Record the exact command, input, observed output, and expected output with its source (a spec section, a test, docs, or obvious correctness).
   2. **Intent**: run `intent-capture` (`make new-intent TITLE="Fix <symptom>"`). The Problem Statement holds the reproduction. Ask the human to accept it.
   3. **Classify**. *Restorative*: the expected behavior is already defined by an approved spec, an existing test, or the docs, and the fix changes no public interface, schema, config key, or default. *Contract-changing*: anything else; go to `spec-architect`.
   4. **Plan**: run `plan-author`. A restorative fix uses `parent: none` and cites the violated source in `## 1. Scope & Strategy`. The plan shares the intent's slug. Group 1 Step 1 is the regression test.
   5. **Build** with `tdd`: the regression test must fail for the reported reason before any fix. Name it after the behavior, and cite the intent path in a comment or docstring.
   6. **Verify** with `verifier-loop`, then `pr-review`.
   7. **Lessons**: when the root cause is a recurring class, append an entry to `docs/references/lessons.md` (AGENTS.md rule 7).
3. Then `## Do NOT use when` and `## Output checklist` from §3.3.D, and `## Boundaries`: never edit code before the plan is approved, and never weaken an existing test to reproduce or fix.
4. **Wiring**:
   - `AGENTS.md` rule 1 gains the sentence `A restorative bug fix (\`bug-fix\` skill) may use a plan with \`parent: none\` when it restores behavior an approved spec, test, or doc already defines; the plan still shares the slug of an accepted intent.`
   - Matrix Stage 1 skills cell → `` `intent-capture`; `bug-fix` for a reproducible defect ``.
   - Stage 2b deterministic-gates cell appends `restorative bug fix: \`parent: none\``.
   - Same edits in `scripts/bootstrap/templates/AGENTS.md`.
   - `scripts/bootstrap/template.sh`: add `.agents/skills/bug-fix` to the `mkdir -p` list, marker `: SDLC_EMBED skill-bug-fix` right after `: SDLC_EMBED skill-adversarial-review`, and `"bug-fix"` in `CATALOG_SKILLS`.
   - `embeds.json`: entry `skill-bug-fix` (`tokenized`, tokens `[["scripts/", "@SDLC_SCRIPTS_REL@/"], ["`bands.yaml`", "`@BANDS_CFG_REL@`"]]`; the body must contain `python3 scripts/generate_docs_index.py` and the backticked `` `bands.yaml` `` from its Do NOT use when section).
   - Add `"bug-fix"` to `SKILLS` in `tests/unit/test_multi_tool_directives.py` and to any skill list asserted by `tests/integration/test_bootstrap_e2e.py` or `docs/FEATURE-MAP.md` ("10 skills").

#### G. Stop gate

1. **Dispatch** (`evaluate_payload`): a `toolCall` or `tool_name` key goes to PreToolUse (unchanged). A `terminationReason` key, or `hook_event_name == "Stop"`, goes to `evaluate_stop(payload, repo_root=root)`. `main()` already treats a `terminationReason` payload as Antigravity (JSON on stdout) and anything else as Claude (deny → stderr + exit 2).
2. **Config**: `DEFAULT_CONFIG["enable_stop_gate"] = True`. `sdlc-guard.json` and the bootstrapped guard config set it explicitly to `true`.
3. **`evaluate_stop` algorithm**:
   1. Antigravity (`terminationReason` present): return allow if `continuationActive` is true or `terminationReason != "NO_TOOL_CALL"`. Claude: return allow if `stop_hook_active` is true.
   2. Load config; return allow if `enable_stop_gate` is false.
   3. Run `git status --porcelain --untracked-files=normal` in `repo_root` with a 2 s timeout. Return allow on any error, non-zero exit, or empty output.
   4. Run, in order, `_run_gate_script(repo_root, rel, args, timeout=min(2.0, 8.0 - elapsed))`, where `elapsed` counts from step 1 (including the git call) and a gate is skipped when that timeout is below 0.5 s. `_run_gate_script`'s `timeout` parameter becomes `float`. The gates are `scripts/check_docs_chain.py []`, `scripts/generate_docs_index.py ["--check"]`, `scripts/agent_surfaces.py ["check"]`, and `scripts/build_bootstrap.py ["--check"]`. `_run_gate_script` resolves `.sdlc/scripts/` first and returns `(0, "")` for a missing script or a timeout.
   5. A gate fails when its exit code is non-zero. Its line is `- python3 <resolved rel path> <args> (exit <code>): <tail>`, where the tail is the last 10 non-empty output lines joined with ` | `, cut to 300 characters.
   6. With no failures, return allow. Otherwise the reason is `SDLC Stop gate: {n} fast check(s) fail on the current working tree. Fix them, or tell the user which checks still fail and why, before ending the turn.` plus a newline and the lines, cut to 2000 characters. Antigravity gets `{"decision": "continue", "reason": …}`; Claude gets `{"decision": "deny", "reason": …}` (stderr, exit 2).
   7. Allow is `{"decision": "allow"}`.
4. **Wiring**: `.claude/settings.json` adds `"Stop": [{"hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/scripts/agent_guard.py\""}]}]`. `.agents/hooks.json` is unchanged.
5. **Module docstring**: describe the Stop gate.

#### H. `agent_surfaces.py check` v2

1. **Scanned files** for rules 9–10: `AGENTS.md`, `CLAUDE.md`, `DSH.md` (when present), every `*.md` under `.agents/skills/` and `.agents/agents/`. Lines inside ``` fences are skipped, and inline code spans are removed before link matching.
2. **Rule 9 (links)**: regex `\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)`. Skip targets starting with `http://`, `https://`, `mailto:`, or `#`. Strip `#fragment`. Resolve against the containing file's directory. Fail when the target does not exist: `rule 9: <rel>:<line>: broken link \`<target>\``.
3. **Rule 10 (cross-references)**: `` `([a-z0-9][a-z0-9-]*)` skill\b `` must name a skill directory or a `COMPANION_SKILLS` entry. `` `([a-z0-9][a-z0-9-]*)` subagent\b `` must name a subagent. In `AGENTS.md` only, `` `/([a-z0-9][a-z0-9-]*)` `` must name a skill. `COMPANION_SKILLS = {"brainstorming", "writing-plans", "test-driven-development", "subagent-driven-development", "executing-plans", "systematic-debugging", "using-git-worktrees", "verification-before-completion", "requesting-code-review", "receiving-code-review", "finishing-a-development-branch"}`. Messages: `rule 10: <rel>:<line>: unknown skill \`<name>\`` / `unknown subagent \`<name>\``.
4. **Rule 11 (budgets and sections)**: constants `SKILL_WORD_CAP = 600`, `SKILL_SUPPORT_WORD_CAP = 1200`, `AGENT_WORD_CAP = 600`, `DESCRIPTION_CHAR_CAP = 1024`, `CATALOG_SKILLS` (the 10 skills), `CATALOG_AGENTS = {"product-owner", "architect", "engineer", "verifier"}`. Words are `len(text.split())` over the whole file. Each `SKILL.md` needs `## Do NOT use when` and `## Output checklist`, each followed by at least one `- ` line before the next `## ` heading. Description length counts the decoded front-matter value. Catalog items produce violations; non-catalog items produce `note: rule 11: …` lines with the same text. Messages: `rule 11: skill \`<n>\` is missing the \`## Do NOT use when\` section`, `rule 11: skill \`<n>\` has <w> words (cap 600)`, `rule 11: <rel> has <w> words (cap 1200)`, `rule 11: subagent \`<n>\` has <w> words (cap 600)`, `rule 11: <skill|subagent> \`<n>\` description has <c> characters (cap 1024)`.
5. **Copy fallback**:
   - `sync --copy` forces copy mode for both `SYMLINKS` entries. Without it, copy mode is used for a link when `symlink_to` raises `OSError` or `NotImplementedError`.
   - Copy mode removes an existing directory only when it holds `.agent-surfaces-copy`, then runs `shutil.copytree(source, link, symlinks=False)` and writes `.agent-surfaces-copy` with `GENERATED by agent_surfaces.py sync --copy; do not edit or commit. Source: <target>\n`. It prints `copied  <rel> <- <source rel> (symlinks unavailable)`, or `(forced)` with `--copy`.
   - When `.git` exists, copy mode also runs `git update-index --skip-worktree -- <rel>` for tracked paths (errors ignored) and appends `/<rel>/` to `.git/info/exclude` when it is missing.
   - A regular file at `<rel>` whose stripped content equals the symlink target is a git placeholder: sync replaces it with a symlink, or with a copy on failure.
   - `check`, rule 2: a directory with the marker passes when its relative file set and bytes, excluding the marker, equal the source tree. It then adds the note `rule 2: \`<rel>\` is a local copy; never commit it`; otherwise it fails with `rule 2: \`<rel>\` copy drifted from <source>; run agent_surfaces.py sync --copy`. A placeholder file fails with `rule 2: \`<rel>\` is a symlink placeholder file (core.symlinks=false); run agent_surfaces.py sync`. The `.gitignore` check is skipped in copy mode.
6. Module docstring and `--help` list `sync [--copy]` and rules 9–11.

#### I. Canonical front-matter parser

Each of `scripts/agent_guard.py`, `scripts/check_docs_chain.py`, `scripts/generate_docs_index.py`, and `scripts/agent_surfaces.py` contains these two functions byte for byte (stdlib only, Python ≥ 3.9 with the existing `from __future__ import annotations`):

```python
def _front_matter_value(rest: str) -> str:
    """Decode one flat YAML scalar: quoted (single or double) or plain with ` #` comments."""
    if rest[:1] in ("'", '"'):
        quote = rest[0]
        out: list[str] = []
        i = 1
        while i < len(rest):
            ch = rest[i]
            if quote == '"' and ch == "\\" and i + 1 < len(rest):
                out.append(rest[i + 1])
                i += 2
                continue
            if ch == quote:
                if quote == "'" and rest[i + 1 : i + 2] == "'":
                    out.append("'")
                    i += 2
                    continue
                tail = rest[i + 1 :].strip()
                if not tail or tail.startswith("#"):
                    return "".join(out)
                return rest
            out.append(ch)
            i += 1
        return rest
    for i, ch in enumerate(rest):
        if ch == "#" and (i == 0 or rest[i - 1] in " \t"):
            return rest[:i].rstrip()
    return rest


def _split_front_matter(text: str) -> tuple[dict[str, str] | None, str]:
    """Parse a leading flat YAML front matter block (stdlib only).

    CRLF/CR/BOM-safe and quote-aware. Kept byte-identical in agent_guard.py,
    check_docs_chain.py, generate_docs_index.py, and agent_surfaces.py
    (tests/unit/test_front_matter_parity.py). Returns (fields, body); fields is
    None when the text has no closed `---` block, and body is then the input text.
    """
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    if norm.startswith("\ufeff"):
        norm = norm[1:]
    lines = norm.split("\n")
    if lines[0].rstrip() != "---":
        return None, text
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        return None, text
    fields: dict[str, str] = {}
    for raw in lines[1:end]:
        if not raw.strip() or raw[0] in " \t" or raw.startswith("#"):
            continue
        key, sep, rest = raw.partition(":")
        key = key.strip()
        if (
            not sep
            or not key
            or not (key[0].isalpha() or key[0] == "_")
            or not all(c.isalnum() or c in "_-" for c in key)
        ):
            continue
        fields[key] = _front_matter_value(rest.strip())
    return fields, "\n".join(lines[end + 1 :])
```

- **Delegates** (names and signatures unchanged): `agent_guard._front_matter_fields(text)` returns `_split_front_matter(text)[0]`. `check_docs_chain.read_front_matter(path)` returns `_split_front_matter(<read text>)[0]`. `generate_docs_index.front_matter(path)` returns `_split_front_matter(<read text>)[0] or {}`. `agent_surfaces.parse_front_matter(text)` returns `(fields, body.strip("\n"))`, or `(None, text)`.
- **Semantics**: duplicate keys, last wins. Indented lines, `#` comment lines, and invalid keys are ignored. Double-quoted backslash makes the next character literal. Single-quoted `''` is `'`. An unclosed quote or trailing text after a closing quote returns the raw value. Plain values end at a `#` at position 0 or after a space or tab.
- **Behavior table** (in `tests/unit/test_front_matter_parity.py`): the 16 cases verified on Python 3.14 and `/usr/bin/python3` 3.9.6 during spec authoring. They cover CRLF; bare CR; BOM; double, single, and escaped quotes; comment handling; `C#`; `it''s`; unclosed and trailing-text quotes; a missing closing delimiter; delimiter lines with trailing spaces; nested, comment, and invalid-key lines; duplicate keys; empty values; empty text; and text without front matter.
- **Regression** (measured at `acfd5f3`): the new parser returns fields identical to each old parser on the files that parser consumes (guard, docs-chain, and index parsers on `docs/**`; the `agent_surfaces` parser on `.agents/**`; 117 files). The old guard parser would differ on 13 quoted `.agents/**` descriptions (the new parser strips the quotes), but the guard never reads those files.
- The raw-text regexes `_STATUS_SHIPPED_LINE`, `_STATUS_DRAFT_LINE`, and `_STATUS_ANY_LINE` in `agent_guard.py` stay for shell and partial-edit heuristics.

#### J. Human-instructed approval and audit stamp

1. **AGENTS.md rule 2** (verbatim):
   > 2. **Hard Confirm Gates**: new specs and plans start at `status: draft`, and only a human decides approval. An agent may set `status: approved` only after the human gives an explicit approval instruction for that artifact in the conversation, and must write `approved_by: <human name>` and `approved_on: <YYYY-MM-DD>` in the same edit. Explicit means a message that says approve, approved, promote, or sign off and names the artifact, or "y"/"yes" to the agent's direct question "Approve `<path>`? [y/N]". "ok", "looks good", "continue", and silence are not approval. While any spec is `draft`, plans and code edits are blocked. With `block_self_promotion: true` in `sdlc-guard.json`, the guard denies agent promotions and the human edits the status and stamp.

   `scripts/bootstrap/templates/AGENTS.md` uses the same text with `` `@GUARD_CFG_REL@` `` in place of `` `sdlc-guard.json` ``.
2. **Matrix exits**: Stage 1 → `Intent accepted by a human (an agent records \`accepted\` only on explicit instruction)`. Stage 2a → `Human approves; the human, or the agent on explicit human instruction, sets \`status: approved\` with \`approved_by\` / \`approved_on\``. Stage 2b → same for the plan. The Stage 2a and 2b deterministic-gates cells append `; \`check_docs_chain.py\` validates approval stamps`.
3. **Agents and skills**:
   - `architect.md` boundary → `Never edit \`src/\` or other production code. Promote a spec or plan to \`approved\` only on an explicit human approval instruction (AGENTS.md rule 2), writing \`approved_by\` and \`approved_on\` in the same edit.`
   - `product-owner.md` → `Mark an intent \`accepted\` only on an explicit human instruction.`
   - `spec-architect` step 5 and `plan-author` step 7 → "ask the human to approve; on explicit approval, set `status: approved`, `approved_by`, and `approved_on` in one edit (AGENTS.md rule 2) and tick the §7 Sign-off line with the same name and date (specs only)".
4. **Templates**: `spec.template.md` and `plan.template.md` front matter gain two comment lines after `status: draft`: `# approved_by: <human name>  (set with status: approved, only on explicit human instruction)` and `# approved_on: YYYY-MM-DD`. The spec §7 Sign-off line becomes `- **Sign-off**: [ ] Approved by <approved_by> on <approved_on> (mirrors front matter)`.
5. **Stamp validation** `_approval_stamp_problems(fields: dict[str, str], file_date: str | None, today: datetime.date) -> list[str]`, byte-identical in `check_docs_chain.py` and `agent_guard.py` (parity test). For `approved_by` and `approved_on`:
   - A field counts as present only with a non-empty value. If one is present, both must be.
   - `approved_by`: stripped length 1–100 characters on a single line. No `<`, `>`, `[`, or `]`. Lowercased, with a leading `@` removed, it must not be in `{"agent", "ai", "assistant", "bot", "llm", "model", "architect", "engineer", "verifier", "product-owner", "coordinator", "claude", "claude code", "codex", "gemini", "copilot", "cursor", "antigravity", "jetski", "dsh", "deepseek"}` or `{"tbd", "todo", "n/a", "none", "unknown", "-"}`.
   - `approved_on`: matches `^\d{4}-\d{2}-\d{2}$` and is a real date, not earlier than `file_date` (when given), and not later than `today + 1 day`.
   - Optional `approval_ref`: at most 200 characters on a single line.
   - Messages: `approved_by \`<v>\` must name the approving human (<rule>)`, `approved_on \`<v>\` must be a real YYYY-MM-DD date`, `approved_on <v> is earlier than the artifact date <d>`, `approved_on <v> is in the future`, `approved_by and approved_on must both be set`, `approval_ref must be a single line of at most 200 characters`.
6. **`check_docs_chain.py`** gains `check_approval_stamps`:
   - Config: `require_approval_stamp` (bool, default `False` when absent) and `approval_stamp_since` (`""` or `YYYY-MM-DD`, default `""`; any other string adds the problem `<guard cfg>: approval_stamp_since must be YYYY-MM-DD or empty` and is treated as `""`).
   - R1: when required, specs at `approved` and plans at `approved`, `in-progress`, or `shipped` with a dated filename on or after `approval_stamp_since` (or always when it is `""`) must carry both fields. Legacy numbered files are exempt. Message: `<rel>: status \`<s>\` requires \`approved_by:\` and \`approved_on:\` front matter (AGENTS.md rule 2)`.
   - R2: any spec or plan with a present stamp is validated with `_approval_stamp_problems`, whatever the date, status, or `require_approval_stamp` value.
   - R3: a plan whose parent spec also has a valid `approved_on` must not have an earlier date: `<rel>: approved_on <p> is earlier than parent spec approval <s>`.
   - R4: a `draft` spec or plan with a present stamp fails with `<rel>: draft artifact carries an approval stamp; remove it or promote the artifact`.
   - Uses `datetime.date.today()`, with no override seam (an environment override would let an agent fake the date). The summary line counts `{n} approval stamps`.
   - **Test date convention**: scenarios write dates relative to the run's `datetime.date.today()` as `<T>` (today), `<T-1>`, and `<T+2>`. Test fixtures compute file names and stamp values from that date. No test hard-codes a calendar date for a stamp or a dated fixture filename that a stamp is compared against.
7. **`agent_guard.py`**: in `check_write`, after `_draft_promotion_block_reason`, add `_approval_stamp_block_reason`. It applies when `require_approval_stamp` is true, the target is a spec or plan (same path rules as the promotion check), the on-disk status is `draft`, and the resulting status (full write, or `_simulate_partial_edits`) is not `draft`. It denies unless the resulting front matter passes `_approval_stamp_problems` with both fields present. When partial-edit simulation matches nothing, it denies unless some replacement contains both an `approved_by:` line and an `approved_on:` line. Deny text: `SDLC Policy Violation: promoting \`<rel>\` out of \`status: draft\` requires \`approved_by: <human name>\` and \`approved_on: YYYY-MM-DD\` in the same edit, written only after an explicit human approval instruction (AGENTS.md rule 2). <first problem>`. Shell promotions are not stamp-checked at edit time; `check_docs_chain.py` (the Stop gate, pre-commit, and CI) catches them.
8. **Defaults**:
   - `DEFAULT_CONFIG["block_self_promotion"]` stays `True`, because the guard cannot observe chat and a missing or unreadable config must fail strict.
   - `DEFAULT_CONFIG` gains `require_approval_stamp: False`, `approval_stamp_since: ""`, and `enable_stop_gate: True`.
   - This repository's `sdlc-guard.json` keeps `block_self_promotion: false` and adds `"require_approval_stamp": true`, `"approval_stamp_since": "2026-12-05"`, `"enable_stop_gate": true`.
   - The bootstrapped guard config (template.sh heredoc) adds, after `require_design_confirm`, `"block_self_promotion": true`, `"require_approval_stamp": true`, `"approval_stamp_since": ""`, `"enable_stop_gate": true`.
   - When `--update` CREATES a guard config in an existing repository (the `CREATE` branch that already patches `legacy_max_number`), it sets `approval_stamp_since` to tomorrow's date (today + 1 day) so existing approved artifacts, including ones dated and approved earlier the same day, are not retroactively failed. *Amended 2026-12-04 by coordinator: `approval_stamp_since` = today+1 on `--update` CREATE, per plan review #86 P5.* Existing guard configs are user-owned and are not modified.
9. **Docs**: `docs/specs/README.md` rule 2 and `scripts/bootstrap/templates/specs-README.md` rule 2, plus `docs/plans/README.md` rule 2 and `scripts/bootstrap/templates/plans-README.md` rule 2, append: `On approval, the front matter gains \`approved_by\` and \`approved_on\` (AGENTS.md rule 2), validated by \`check_docs_chain.py\` when \`require_approval_stamp\` is on.`

#### K. Guard false positive and bypasses

1. **`str.replace` false positive**:
   - Remove `replace` from the generic method alternations in `_PY_WRITE_RE` (`\.(?:write_text|write_bytes|unlink|rmdir|rename)\s*\(`) and `_DIR_DESTRUCTIVE_RE` (`\.(?:rmdir|rename)\s*\(`). Keep `os.replace(`.
   - Add `_has_path_replace_call(code: str) -> bool`. It finds each `.replace(` not preceded by the identifier `os`, scans the argument list to the matching `)` while honoring `'…'`, `"…"`, and nested `()[]{}`, and returns true when the list has exactly one top-level argument (`Path.replace(target)`). `str.replace(old, new[, count])` has two or more.
   - `_code_has_write_primitive`: Python `has_write` and the `is_dir_dest` of every language also OR in `_has_path_replace_call(code)`.
2. **Segment metadata**: `_ShellSegment` gains `pipe_from_prev: bool = False` (set when the separator before the segment is `|` or `|&`) and `herestrings: list[str]` (default empty; the word after `<<<`, unquoted).
3. **Stdin-reading shells**: `_shell_reads_stdin(argv) -> bool` is true when the normalized command is in `_NESTED_SHELL_BINS`, no flag cluster contains `c`, and either no operand follows the options or a flag cluster contains `s`. It uses the same option walk as `_nested_shell_code`.
4. **`_expand_shell_command`** additions, each re-parsed recursively at `_depth + 1` and inserted after the reading segment (nesting beyond `_MAX_SHELL_NESTING` yields an opaque segment):
   1. Here-strings of a stdin-reading segment.
   2. A stdin-reading segment with `pipe_from_prev` whose previous segment normalizes to `echo` (operands after leading `-n`, `-e`, `-E` flags, joined by spaces) or `printf` (all operands joined by spaces, with the two-character sequence `\n` turned into a newline).
   3. Every heredoc whose header line parses into at least one stdin-reading segment: the body is shell code (covers `bash <<EOF`, `bash -s <<EOF`, `cat <<EOF | sh`). Interpreter heredoc scanning is unchanged.
   - Other stdin sources (`< file`, `cat file |`, `curl … |`, other programs) are not analyzed (§5).
5. **Wrapper unwrapping**: `_unwrap_argv(argv) -> tuple[list[str], bool]` returns `(normalized argv, operands_from_stdin)`. `_normalize_argv(argv)` returns `_unwrap_argv(argv)[0]`, so every existing caller benefits. Existing `env`, `command`, `nohup`, `time`, and `nice` handling is unchanged. New:
   - `sudo`: value options `-C -D -g -h -p -R -r -t -T -U -u` (separate value token, or attached like `-uroot`) and long options `--close-from --chdir --group --host --prompt --chroot --role --type --command-timeout --other-user --user` (`--x=v` or `--x v`). Other `-` tokens are flags; `--` ends options. A flag cluster with `e` normalizes to `["sudoedit", *operands]`. A cluster with `s` or `i` and remaining operands normalizes to `["sh", "-c", " ".join(operands)]`.
   - `sudoedit`: in `_shell_write_targets`, every operand is a write target.
   - `timeout`: flags `--preserve-status --foreground -v --verbose`; value options `-k -s --kill-after --signal` (separate or `=`/attached). Then one DURATION token, then the command.
   - `exec`: flags made only of `c` and `l` (`-c`, `-l`, `-cl`, `-lc`); `-a NAME` consumes a value. A remainder of only redirections or nothing yields an empty argv.
   - `xargs`: value options `-a -d -E -I -L -n -P -s --arg-file --delimiter --eof --replace --max-lines --max-args --max-procs --max-chars --process-slot-var` (separate or `=`/attached); optional-value short flags `-e -i -l` take only an attached value; flags `-0 -p -r -t -x -o --null --interactive --no-run-if-empty --verbose --exit --open-tty`. The rest is the command. It sets `operands_from_stdin = True`.
6. **xargs operands** (in `_shell_write_targets`): when `operands_from_stdin` is true and the unwrapped command is a writer (`tee`, `sed` with `-i`/`--in-place`, `cp`, `mv`, `rm`, `install`, `patch`, `sudoedit`):
   - If the segment has `pipe_from_prev` and the previous segment is a literal `echo` or `printf` (rules of K.4.2), its words are appended as operands (replacing `{}` under `-I`/`-i`).
   - Otherwise a synthetic target `.` with `is_dir_destructive=True` is added and marked unknown.
   - Unwrapped nested shells (`xargs sh -c 'code'`) go through K.4 via `_nested_shell_code`.
7. **find** (`_find_actions(argv) -> tuple[list[str], bool, list[list[str]]]`):
   - Start points are the tokens after `find` and its leading options (`-H`, `-L`, `-P`, `-O<n>`, `-D <debugopts>`) up to the first token that starts with `-`, `(`, `!`, or `,`. The default is `.`.
   - `-delete` sets the delete flag.
   - Each `-exec|-execdir|-ok|-okdir CMD … (\;|+)` yields a sub-argv.
   - In `_expand_shell_command`, sub-argvs with nested shell code expand as in K.4.
   - In `_shell_write_targets`: `-delete` adds each start point as a dir-destructive target. A writer sub-argv adds its literal non-`{}` operands through the normal writer logic, plus each start point as a dir-destructive target when `{}` appears. Start-point targets are marked unknown.
8. **Unknown-target hint**: when the deny decision in `check_bash` is caused by a target marked unknown, the reason gets the suffix ` (operands supplied by \`xargs\`/\`find\` are not statically known; pass explicit paths)`.
9. **Tests** in `tests/unit/test_agent_guard.py`: every form in Scenarios 11.1–11.6 (deny and allow), under both `block_self_promotion` modes, and under an approved-plan branch for the allow cases in 11.5.

#### L. Bootstrap packaging (summary of packer inputs)

- `scripts/bootstrap/embeds.json`:
  - `skill-intent-capture`: token pair added (§3.3.C).
  - `skill-drift-report`: changes to `tokenized` (§3.3.C).
  - New `skill-bug-fix`, after `skill-adversarial-review` (§3.3.F).
  - New `skill-secure-api-design-checklist`, after `skill-secure-api-design` (§3.3.E).
- `scripts/bootstrap/template.sh`: `mkdir` adds `.agents/skills/bug-fix`; markers as in §3.3.E–F; `CATALOG_SKILLS` gains `bug-fix`; guard config keys as in §3.3.J.8; the update `CREATE` branch sets `approval_stamp_since`.
- `scripts/bootstrap/templates/`: `AGENTS.md` (rules 1–2, matrix), `REVIEW.md` (line 19), `specs-README.md` and `plans-README.md` (rules 2 and 9).
- Packed sources changed by other tracks (`scripts/agent_guard.py`, `scripts/check_docs_chain.py`, `scripts/generate_docs_index.py`, `scripts/agent_surfaces.py`, `.claude/settings.json`, every skill and agent file, the spec and plan templates) reach `bootstrap.sh` only through `python3 scripts/build_bootstrap.py build`, followed by `--check`.
- **Layout-path rule for Track D text**: a `verbatim` skill or agent embed must not gain a literal `` `REVIEW.md` ``, `` `sdlc-guard.json` ``, `` `bands.yaml` ``, or `scripts/` path. If new text needs one, Track E switches that embed to `tokenized` with the matching pair from `apply_layout_tokens` (`@REVIEW_REL@`, `@GUARD_CFG_REL@`, `@BANDS_CFG_REL@`, `@SDLC_SCRIPTS_REL@`). Track D posts the list of such paths when it reports done.

#### M. Stacked-branch nuances (verified on `feat/skills-agents-and-taxonomy-v2` at `acfd5f3`)

1. `check_docs_chain.py --require-plan-for-code --base main` diffs against `main`, which lacks Phases 1–2. While this spec is `draft` it exits 1 by design. Plain `check_docs_chain.py` passes.
2. **Plan-gap window**: Phase 2's plan (`shipped: 748d0d2`) is branch-shipped relative to `main`, so between approval of this spec and creation of the Phase 3 draft plan the guard would accept Phase 3 code edits. Mitigation (process): commit the Phase 3 draft plan in the same session as spec approval, before any code edit.
3. This spec and its plan are dated 2026-12-04, before `approval_stamp_since` (`2026-12-05`). Their stamps are not required by R1, but when the maintainer approves them, the promoting agent writes `approved_by` / `approved_on` anyway, and R2 validates them once the Phase 3 code lands.
4. The Phase 3 PR opens after the Phase 1 and Phase 2 PRs merge with `--merge`.

### 3.4 Interface Contracts

| Surface | Contract |
|---|---|
| `python3 -m src.cli review-pr … [--strict-semantic-important]` | Tally `Blocker: n, Important: n, Nit: n`; exit 0 on PASS, 1 otherwise; `--strict-semantic-consider` is a hidden deprecated alias |
| `agent_guard.py` Stop (Antigravity) | stdin `{"terminationReason", "continuationActive", …}` → stdout `{"decision": "allow"}` or `{"decision": "continue", "reason": …}`; exit 0 |
| `agent_guard.py` Stop (Claude Code) | stdin `{"hook_event_name": "Stop", "stop_hook_active", …}` → exit 0, or exit 2 with the reason on stderr |
| `python3 scripts/agent_surfaces.py sync [--root DIR] [--tools …] [--copy]` | 0 success; 1 on any `ERROR` line |
| `python3 scripts/agent_surfaces.py check [--root DIR]` | 0 consistent (notes allowed); 1 with `rule N:` lines |
| `python3 scripts/check_docs_chain.py` | adds approval-stamp checks; exit 1 on any problem |
| Guard config keys | `block_self_promotion` (default `true`), `require_approval_stamp` (default `false`), `approval_stamp_since` (default `""`), `enable_stop_gate` (default `true`) |
| Spec and plan front matter | optional `approved_by`, `approved_on`, `approval_ref`; required per §3.3.J.6 |
| Skill files | `## Do NOT use when` and `## Output checklist`; budgets per §3.3.H.4 |

### 3.5 Recommended Delivery Partition (input for Stage 2b)

The five tracks own disjoint files and work in parallel on the shared working tree without commits (as in Phases 1–2). Each track's done criteria use only checks that do not depend on another track.

- **Track A (guard and docs gates)**:
  - Files: `scripts/agent_guard.py`, `scripts/check_docs_chain.py`, `scripts/generate_docs_index.py`, `sdlc-guard.json`, `.claude/settings.json`, `tests/unit/test_agent_guard.py`, `tests/unit/test_check_docs_chain.py`, `tests/unit/test_generate_docs_index.py`, `tests/integration/test_hooks.py`, and Create `tests/unit/test_front_matter_parity.py`.
  - Scope: §3.3.G, I (three copies), J.5–J.8 (guard and docs-chain parts, `sdlc-guard.json`), K.
  - Done: its unit and integration tests pass, except the 4-file parity assertion, which runs at integration.
- **Track B (surface checker)**:
  - Files: `scripts/agent_surfaces.py`, `tests/unit/test_agent_surfaces.py`.
  - Scope: §3.3.H and the fourth parser copy (pasted verbatim from §3.3.I).
  - Done: `tests/unit/test_agent_surfaces.py` passes on temp-dir fixtures. The live `agent_surfaces.py check` runs at integration.
- **Track C (review engine taxonomy)**:
  - Files: `src/models/review.py`, `src/models/__init__.py`, `src/agent/semantic_reviewer.py`, `src/agent/gemini_reviewer.py`, `src/agent/review_agent.py`, `src/tools/github_publisher.py`, `src/cli.py`, `tests/unit/{test_github_publisher,test_cli_pr,test_gemini_reviewer,test_semantic_reviewer,test_agent}.py`, `tests/integration/test_pr_review.py`, `.github/workflows/ci.yml` (comment only), `ONBOARDING.md` (line 142).
  - Scope: §3.3.A steps 1–6, 9.
  - Done: those tests pass, and `python3 -m src.cli review-pr --files src/cli.py` prints a `Blocker:` tally.
- **Track D (canonical content)**:
  - Files: `.agents/skills/**` (10 `SKILL.md`, Create `bug-fix/SKILL.md`, Create `secure-api-design/checklist.md`), `.agents/agents/*.md`, generated `.codex/agents/*.toml` and `.github/agents/*.agent.md` (via `agent_surfaces.py sync`), `AGENTS.md`, `REVIEW.md`, `docs/templates/{spec,plan}.template.md`, `docs/specs/README.md`, `docs/plans/README.md`, `tests/unit/test_multi_tool_directives.py`, Create `tests/unit/test_severity_taxonomy.py`.
  - Scope: §3.3.A step 7 (REVIEW.md) and step 8, B, C (skill text), D, E (files), F (skill and AGENTS.md), J.1–J.4, J.9 (repo READMEs).
  - Done: `python3 scripts/check_agents_md.py` exits 0, `tests/unit/test_multi_tool_directives.py` passes, and `git show acfd5f3:scripts/agent_surfaces.py > "$TMPDIR/as.py" && python3 "$TMPDIR/as.py" check --root .` exits 0. Track D regenerates adapters with that same pinned copy (`python3 "$TMPDIR/as.py" sync --root .`), never with Track B's in-progress `scripts/agent_surfaces.py`.
- **Track E (bootstrap packaging)**:
  - Files: `scripts/bootstrap/embeds.json`, `scripts/bootstrap/template.sh`, `scripts/bootstrap/templates/{AGENTS.md,REVIEW.md,specs-README.md,plans-README.md}`, `tests/unit/test_build_bootstrap.py`, `tests/unit/test_bootstrap_embed_parity.py`, `tests/unit/test_bootstrap_cli.py`, `tests/integration/test_bootstrap_e2e.py`, root `bootstrap.sh` (generated).
  - Scope: §3.3.A step 7 (template REVIEW.md), B.5–B.6 (templates), C (embeds), E.3, F.4 (template parts), J.1 and J.8–J.9 (templates), L.
  - Edit-only until Tracks A, B, and D report done.
  - Test edits: `tests/unit/test_bootstrap_embed_parity.py` adds `"@BANDS_CFG_REL@": "bands.yaml"` to `LEGACY_TOKENS` (`@GUARD_CFG_REL@` is already mapped), and `test_parity_set_counts` expects 35 `verbatim` and 13 `tokenized` entries: drift-report moves from verbatim to tokenized, bug-fix adds 1 tokenized entry, and checklist.md adds 1 verbatim entry (35 − 1 + 1, 11 + 2). `tests/integration/test_bootstrap_e2e.py` asserts Scenarios 3.1, 3.2, and 5.2 and the bug-fix skill.
- **Final group**: `docs/FEATURE-MAP.md` (review-pr flag, 10 skills, Stop gate, guard keys), `docs/RELEASES.md`, `docs/plans/00-ROADMAP.md`, `docs/INDEX.md`, the plan's Ship box (by `pr-review`).

Integration order (mandatory):

1. **Parallel phase**: Tracks A, B, C, and D land their files and meet their done criteria. Track E edits its templates and `embeds.json` without building.
2. **Packing**: after A, B, and D report done, Track E runs `python3 scripts/build_bootstrap.py build`, then `--check` (exit 0), then `tests/unit/test_build_bootstrap.py`, `test_bootstrap_embed_parity.py`, `test_bootstrap_cli.py`, and `tests/integration/test_bootstrap_e2e.py`.
3. **Cross-track checks**:
   - `python3 scripts/agent_surfaces.py check` on the live repo (B's rules 9–11 against D's content) exits 0.
   - `tests/unit/test_front_matter_parity.py` (A's three copies plus B's) passes.
   - `tests/unit/test_severity_taxonomy.py` (C's `src/` plus D's and E's docs plus the rebuilt `bootstrap.sh`) passes.
4. **Final group** docs, `python3 scripts/generate_docs_index.py`, `python3 scripts/check_feature_map.py`, then `make verify && make eval`.
5. **Stage 5**: `pr-review` ticks the Ship box and stamps `shipped`.

---

## 4. Alternatives Considered & Trade-Offs

1. **Keep `Important / Consider / Nit` and change the docs instead.**
   - Rejected by author: `Blocker / Important / Nit` already appears in `REVIEW.md`, the review template, two skills, the `verifier`, and the `Severity` enum. Only the `src/` output labels and prompts disagree. Changing the code touches 5 files; changing the docs would touch about 10 surfaces and rename the enum's meaning.
2. **A shared `scripts/sdlc_frontmatter.py` module imported by the four scripts.**
   - Rejected by author: `agent_guard.py` fails open, so an import error (missing file after a partial `--update`, a different `sys.path` when run as `scripts.agent_guard` in tests or from `.agents/` cwd) would silently disable every guard. Byte-identical copies plus an AST parity test keep each script self-contained and make drift a test failure.
3. **Record approval in the spec §7 sign-off line instead of front matter.**
   - Rejected by author: plans have no §7, and historical sign-off lines use 6 phrasings. Front matter goes through the one canonical parser that the guard and gates already share, and is machine-checkable.
4. **Flip `DEFAULT_CONFIG["block_self_promotion"]` to `False` for all repositories.**
   - Rejected by author: the guard cannot observe the chat. A missing or unreadable config must fail strict, and downstream teams may run unattended agents. Opting in is one config line, as this repository already did.
5. **Fail closed on any unanalyzable stdin source (`curl … | sh`, `cat file | bash`, `bash < file`).**
   - Rejected by author: `bash file` is already unanalyzed, so denying `cat file | bash` adds no security and breaks common installers. Literal sources (heredoc, here-string, `echo`, `printf`) are the forms an agent uses to smuggle a single command, and they are now analyzed.
6. **Enforce the Ship box in `check_docs_chain.py`.**
   - Rejected by author: the existing "all ticked but not shipped" gate already catches early ticking. A new rule would fail every historical shipped plan or need another date cutoff, for little gain.
7. **Treat the Stop gate as `make verify-fast`.**
   - Rejected by author: about 15 s exceeds the 10 s Stop hook timeout. The four chosen gates take 0.06–0.44 s each (measured).

---

## 5. Risks, Failure Modes & Mitigations

| Risk / Failure Mode | Impact | Mitigation |
|---|---|---|
| An agent fabricates `approved_by` without a human instruction | False audit record | The stamp is attributable and visible in the diff. `pr-review` and the human release gate review promotion commits. Strict repositories keep `block_self_promotion: true`. Rule 2 defines explicit approval narrowly |
| The Stop gate keeps nagging on pre-existing failures | Extra agent turns | It runs only on a dirty tree, at most once per turn (`continuationActive` / `stop_hook_active`), and asks the agent either to fix or to report |
| Stop hook semantics differ between harness versions | Gate is ignored or loops | Uses the documented `decision: continue` and Claude exit-2 contracts; the loop guard and fail-open timeouts stay in place; `enable_stop_gate: false` is the kill switch |
| Heredoc-fed shell analysis false positives (a heredoc on the same line as a stdin shell that is really data) | Rare legitimate denials | The deny names the target; agents use the structured write tools. Only header lines that contain a stdin-reading shell are analyzed |
| `find . … -delete` is denied in strict repositories even with a narrow `-name` | Cleanup friction | Deny hint and docs: use start points outside `docs/` (`find src tests -name '*.pyc' -delete`) |
| Rule 11 caps break downstream custom skills | `make verify` failure after update | Caps and required sections are violations only for catalog skills and agents; custom ones get notes |
| Copy-mode `.claude/skills` gets committed on Windows | Duplicate skill tree in git | Marker file, `skip-worktree`, `.git/info/exclude` entry, and a `check` note |
| Renaming tally labels breaks downstream parsers of PR comments | Tooling mismatch | Only this starter ships `src/`. Release notes in `docs/RELEASES.md` name the change. The deprecated flag alias keeps CLI compatibility |
| `--update` adds stamp enforcement to old repositories | Retroactive failures | Existing guard configs are user-owned and untouched. A newly created config during `--update` gets `approval_stamp_since` = today + 1 day |
| Parser semantics change (`#` mid-value, quotes) alters a value somewhere | Status misread | Measured 0 field changes across 117 files. The behavior table covers edge cases. One parser removes cross-gate disagreement |

---

## 6. Policy, Security & Quality Constraints

- [ ] **Authentication & Access Control**: the guard stays the trust boundary for agent tool calls. New denials cover only wrapped forms of already-denied writes. Approval needs explicit human instruction plus an attributable stamp.
- [ ] **Input Validation**: Stop and PreToolUse payloads keep their fail-open parsing. Front matter goes through one parser. Stamp values are validated (length, characters, dates, agent-name denylist).
- [ ] **PII & Logging**: Stop reasons include only gate output tails (≤ 300 characters each, ≤ 2000 total) and no file contents. No secrets are printed.
- [ ] **Performance SLA**: the Stop gate finishes within its 8 s budget (2 s per gate, 2 s git status). PreToolUse adds only in-memory parsing.
- [ ] **Portability**: shipped scripts stay stdlib-only on `python3` ≥ 3.9 (`tests/unit/test_py39_compat.py`). The copy fallback covers hosts without symlinks.
- [ ] **No weakened tests**: label-assertion updates in §3.3.A.9 follow from this spec. No test is skipped or deleted.

---

## 7. Adversarial Review & Sign-Off

- **Spec Gate Verdict**: [x] PASSED by `adversarial-review` (stateless Goldfish review; Pass 1 board #79, Pass 2 board #81)
- **Sign-off**: [x] Approved by Maintainer on 2026-12-04 (explicit chat instruction)
- **Ready for Stage 2b (Plan)**: `docs/plans/2026-12-04-skills-agents-and-taxonomy-v2-plan.md`
