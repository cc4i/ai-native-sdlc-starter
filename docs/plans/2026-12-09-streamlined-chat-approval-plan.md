---
slug: streamlined-chat-approval
kind: plan
status: shipped
approved_by: Maintainer
approved_on: 2026-12-09
shipped: be2653a
parent: docs/specs/2026-12-09-streamlined-chat-approval-design.md
---

# Plan: Streamlined Chat-Based Approval Without Mandatory Stamp Wording

**Linked Spec**: [`2026-12-09-streamlined-chat-approval-design.md`](../specs/2026-12-09-streamlined-chat-approval-design.md)  
**Author**: Architect Agent  
**Date**: 2026-12-09  

---

## 1. Scope & Strategy

- **Objective**: Implement [`2026-12-09-streamlined-chat-approval-design.md`](../specs/2026-12-09-streamlined-chat-approval-design.md) §3.3 across this repository (`AGENTS.md`, `sdlc-guard.json`, skills, subagents, adapters, templates, READMEs, `docs/FEATURE-MAP.md`) and `bootstrap.sh` (`scripts/bootstrap/engine/{emit,adopt,update}.py`, `scripts/bootstrap/templates/*`, `scripts/bootstrap/corpus.json`, packed `bootstrap.sh`).
- **Strategy**: Strict TDD (`Red -> Green -> Refactor/Verify`) across 4 sequential Build execution groups plus 1 Stage 5 Ship group.
- **Affected Callers & Blast Radius**:
  - `scripts/agent_guard.py` and `scripts/check_docs_chain.py` keep all existing enforcement logic and `DEFAULT_CONFIG["block_self_promotion"] = True` untouched; opt-in `block_self_promotion: true` and `require_approval_stamp: true` continue working identically.
  - Guard configs (`sdlc-guard.json`, `scripts/bootstrap/engine/emit.py:_default_guard_dict`, `scripts/bootstrap/engine/adopt.py:build_auto_baseline_guard`, and `scripts/bootstrap/engine/update.py` `CREATE` branch) switch defaults to `block_self_promotion: false` and `require_approval_stamp: false`.
  - Canonical `.agents/` sources propagate to `.codex/agents/` and `.github/agents/` via `python3 scripts/agent_surfaces.py sync`, and pack into `bootstrap.sh` via `python3 scripts/build_bootstrap.py build` (preserving 90 embeds: 38 verbatim, 14 tokenized, 38 template).
- **Estimated Execution Groups**: 4 sequential Build groups + 1 Ship (Stage 5) group.

---

## 2. File Change Map

*Target Scope & File Boundary (`Create | Modify | Delete`) & Zero-Decision Rule: Every path, symbol, config key, and test change is settled here from Spec §3.3 before implementation begins.*

| Path | Change Type | Purpose / Description |
| :--- | :--- | :--- |
| `sdlc-guard.json` | Modify | Set `"require_approval_stamp": false` while keeping `"block_self_promotion": false` and `"approval_stamp_since": "2026-12-05"` |
| `AGENTS.md` | Modify | Update Rule 2 and `## SDLC Trigger Matrix` rows for clear affirmative chat approval and status-only flips |
| `scripts/bootstrap/templates/AGENTS.md` | Modify | Mirror updated Rule 2 (`@GUARD_CFG_REL@`) and `## SDLC Trigger Matrix` rows for bootstrapped projects |
| `scripts/bootstrap/engine/emit.py` | Modify | Set `"block_self_promotion": False` and `"require_approval_stamp": False` in `_default_guard_dict` |
| `scripts/bootstrap/engine/adopt.py` | Modify | Set `"block_self_promotion": False` and `"require_approval_stamp": False` in `build_auto_baseline_guard` |
| `scripts/bootstrap/engine/update.py` | Modify | Set `approval_stamp_since = tomorrow` whenever `approval_stamp_since == ""` on guard `CREATE` |
| `.agents/agents/product-owner.md` | Modify | Update Boundary line 20 for affirmative chat acceptance (AGENTS.md rule 2) |
| `.agents/agents/architect.md` | Modify | Update Boundary line 19 for affirmative chat approval and status-only promotion |
| `.codex/agents/product-owner.toml` | Modify | Regenerated Codex adapter via `python3 scripts/agent_surfaces.py sync` |
| `.codex/agents/architect.toml` | Modify | Regenerated Codex adapter via `python3 scripts/agent_surfaces.py sync` |
| `.github/agents/product-owner.agent.md` | Modify | Regenerated Copilot adapter via `python3 scripts/agent_surfaces.py sync` |
| `.github/agents/architect.agent.md` | Modify | Regenerated Copilot adapter via `python3 scripts/agent_surfaces.py sync` |
| `.agents/skills/intent-capture/SKILL.md` | Modify | Update step 5 handoff wording for clear affirmative human reply |
| `.agents/skills/spec-architect/SKILL.md` | Modify | Update step 5 confirmation wording for status-only `draft -> approved` flip |
| `.agents/skills/plan-author/SKILL.md` | Modify | Update step 7 confirmation wording for status-only `draft -> approved` flip |
| `docs/templates/intent.template.md` | Modify | Replace §6 manual stamp checkbox with status-controlled acceptance line |
| `docs/templates/spec.template.md` | Modify | Remove `# approved_by:` / `# approved_on:` comments and update §7 approval line |
| `docs/templates/plan.template.md` | Modify | Remove `# approved_by:` / `# approved_on:` comments while preserving Ship group |
| `docs/specs/README.md` | Modify | Align rule 2 with affirmative chat approval and optional stamps |
| `scripts/bootstrap/templates/specs-README.md` | Modify | Align rule 2 in bootstrap spec README template |
| `docs/plans/README.md` | Modify | Align rule 2 with affirmative chat approval and optional stamps |
| `scripts/bootstrap/templates/plans-README.md` | Modify | Align rule 2 in bootstrap plan README template |
| `docs/FEATURE-MAP.md` | Modify | Update Sections 3 and 4 descriptions for streamlined Rule 2 and guard defaults |
| `docs/plans/00-ROADMAP.md` | Modify | Update state-machine caption and add milestone row on Ship |
| `docs/INDEX.md` | Modify | Regenerated via `python3 scripts/generate_docs_index.py` |
| `scripts/bootstrap/corpus.json` | Modify | Refreshed release template corpus via `python3 scripts/build_bootstrap.py refresh-corpus` |
| `bootstrap.sh` | Modify | Rebuilt zipapp via `python3 scripts/build_bootstrap.py build` |
| `tests/unit/test_multi_tool_directives.py` | Modify | Update Rule 2 and template contract assertions per Spec §3.3.E.2 |
| `tests/unit/test_agent_guard.py` | Modify | Add default-config (`block_self_promotion: false`, `require_approval_stamp: false`) unstamped promotion + draft-block test |
| `tests/unit/test_bootstrap_adopt_and_update.py` | Modify | Assert `block_self_promotion` is `False` and `require_approval_stamp` is `False` on `auto_baseline_guard` |
| `tests/integration/test_bootstrap_e2e.py` | Modify | Update `test_bootstrapped_guard_config_keys` and `test_update_created_guard_config_sets_approval_stamp_since` |

---

## 3. Micro-Stepped Execution Groups

### Execution Group 1: Guard Configs & Bootstrap Engine Defaults (TDD)
- [x] **Step 1.1 (Red)**:
  - Add unit test `test_streamlined_default_unstamped_promotion_allowed_and_draft_code_blocked` in `tests/unit/test_agent_guard.py` verifying that with `{"block_self_promotion": false, "require_approval_stamp": false}`, promoting a `draft` spec or plan to `status: approved` without `approved_by` or `approved_on` is allowed across full write (`write_file`, `Write`) and partial edit (`Edit`, `edit_file`, `replace_file_content`) tools, while editing `src/` against a still-draft spec or plan remains denied.
  - Update `tests/unit/test_bootstrap_adopt_and_update.py` (`test_audit_json_is_zero_write_and_matches_schema_with_docs_chain_counts` and `test_ast_inherited_guard_and_deferred_guard_json`) to assert `guard["block_self_promotion"] is False`, `guard["require_approval_stamp"] is False`, and (in `test_audit_json_is_zero_write_and_matches_schema_with_docs_chain_counts`) `guard["approval_stamp_since"] == tomorrow`.
  - Update `tests/integration/test_bootstrap_e2e.py` (`test_bootstrapped_guard_config_keys` and `test_update_created_guard_config_sets_approval_stamp_since`) to assert `block_self_promotion` is `False`, `require_approval_stamp` is `False`, and `approval_stamp_since` matches `""` (`init`) / `tomorrow_str` (`--update` `CREATE`).
  - Run `uv run pytest tests/unit/test_agent_guard.py tests/unit/test_bootstrap_adopt_and_update.py tests/integration/test_bootstrap_e2e.py -k "guard_config or streamlined or audit_json_is_zero_write or ast_inherited_guard"` and confirm Red failures on the current `True` defaults.
- [x] **Step 1.2 (Green)**:
  - Update `sdlc-guard.json` (`"require_approval_stamp": false`).
  - Update `scripts/bootstrap/engine/emit.py` (`_default_guard_dict`: `"block_self_promotion": False`, `"require_approval_stamp": False`).
  - Update `scripts/bootstrap/engine/adopt.py` (`build_auto_baseline_guard`: `"block_self_promotion": False`, `"require_approval_stamp": False`).
  - Update `scripts/bootstrap/engine/update.py` (`CREATE` branch: change `if guard_obj.get("require_approval_stamp") is True and guard_obj.get("approval_stamp_since") == "":` to `if guard_obj.get("approval_stamp_since") == "":`).
- [x] **Step 1.3 (Verify)**:
  - Run `python3 scripts/build_bootstrap.py build`.
  - Run `uv run pytest tests/unit/test_agent_guard.py tests/unit/test_bootstrap_adopt_and_update.py tests/integration/test_bootstrap_e2e.py -k "guard_config or streamlined or audit_json_is_zero_write or ast_inherited_guard"` and confirm Green.
  - Run `make verify`.

### Execution Group 2: Directives, Agents, Skills, Templates & READMEs (TDD)
- [x] **Step 2.1 (Red)**:
  - Update `tests/unit/test_multi_tool_directives.py` per Spec §3.3.E.2:
    - Update `test_rule2_human_instructed_approval_text` to assert `"looks good"` is accepted as affirmative approval, `Flip only the \`status\` field`, and opt-in `require_approval_stamp: true` / `block_self_promotion: true`.
    - Update `test_plan_template_has_ship_group_and_stamp_comments` (retaining Ship-group single-box checks) to assert `# approved_by:` and `# approved_on:` are absent from `docs/templates/plan.template.md`.
    - Update `test_spec_template_sign_off_mirrors_front_matter` to assert `# approved_by:` and `# approved_on:` are absent from `docs/templates/spec.template.md`, §7 contains `- **Approval**: Controlled by YAML front matter \`status: approved\` (AGENTS.md rule 2)`, and `docs/templates/intent.template.md` §6 contains `- **Acceptance**: Controlled by YAML front matter \`status: accepted\` (AGENTS.md rule 2)`.
  - Run `uv run pytest tests/unit/test_multi_tool_directives.py` and confirm Red failures against the old Rule 2 and template text.
- [x] **Step 2.2 (Green)**:
  - Apply exact Spec §3.3.A edits to `AGENTS.md` and `scripts/bootstrap/templates/AGENTS.md` (Rule 2 and `## SDLC Trigger Matrix` rows for Stages 1, 2a, 2b).
  - Apply exact Spec §3.3.C edits to `.agents/agents/product-owner.md`, `.agents/agents/architect.md`, `.agents/skills/intent-capture/SKILL.md`, `.agents/skills/spec-architect/SKILL.md`, and `.agents/skills/plan-author/SKILL.md` (introducing zero literal `sdlc-guard.json` tokens).
  - Apply exact Spec §3.3.D edits to `docs/templates/intent.template.md`, `docs/templates/spec.template.md`, `docs/templates/plan.template.md`, `docs/specs/README.md`, `scripts/bootstrap/templates/specs-README.md`, `docs/plans/README.md`, and `scripts/bootstrap/templates/plans-README.md` (zero em-dash characters).
- [x] **Step 2.3 (Sync & Verify)**:
  - Run `python3 scripts/agent_surfaces.py sync` to regenerate `.codex/agents/product-owner.toml`, `.codex/agents/architect.toml`, `.github/agents/product-owner.agent.md`, and `.github/agents/architect.agent.md`.
  - Run `python3 scripts/build_bootstrap.py build`.
  - Run `uv run pytest tests/unit/test_multi_tool_directives.py tests/unit/test_bootstrap_embed_parity.py`.
  - Run `make verify`.

### Execution Group 3: Documentation, Feature Map, Index & Full Bootstrap Verification
- [x] **Step 3.1**: Update `docs/FEATURE-MAP.md` Sections 3 and 4 to reflect `block_self_promotion: false`, `require_approval_stamp: false`, and Rule 2 affirmative chat approval with status-only promotion.
- [x] **Step 3.2**: Update `docs/plans/00-ROADMAP.md` state-machine caption (`only a human decides acceptance / approval`).
- [x] **Step 3.3**: Regenerate `docs/INDEX.md` (`python3 scripts/generate_docs_index.py`), rebuild `bootstrap.sh` (`python3 scripts/build_bootstrap.py build`), and verify `python3 scripts/build_bootstrap.py --check`.
- [x] **Step 3.4**: Run `make verify` and `make eval` and confirm zero failures, zero lint/type errors, and clean surface/embed/docs-chain parity.

### Execution Group 4: Commit & Corpus Sync
- [x] **Step 4.1**: Stage explicit modified/new paths (never `git add -A`) and commit the implementation on `feat/streamlined-chat-approval` (triggers `.githooks/pre-commit`).
- [x] **Step 4.2**: Run `python3 scripts/build_bootstrap.py refresh-corpus && python3 scripts/build_bootstrap.py build` to record updated release template hashes in `scripts/bootstrap/corpus.json` and repack `bootstrap.sh`, tick all Build checkboxes above, run `make verify && make eval`, and commit the refreshed corpus and plan updates.

### Execution Group 5: Ship (Stage 5, `pr-review` only)
- [x] **Ship**: `pr-review` ticks this box, updates `docs/plans/00-ROADMAP.md` with the milestone row and implementation SHA, stamps `status: shipped` and `shipped: <sha>` in the same edit on `feat/streamlined-chat-approval`, opens the PR, and merges with `gh pr merge --merge`. The engineer never ticks it.

---

## 4. Risk Matrix & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :--- | :--- |
| Literal `sdlc-guard.json` leaks into non-tokenized `.agents/` files | High | Follow exact Spec §3.3.C wording without `sdlc-guard.json`; verified by `test_bootstrap_embed_parity.py` and `test_bootstrap_e2e.py` |
| Guard `CREATE` path in `update.py` skips `approval_stamp_since` when `require_approval_stamp` defaults to `false` | Medium | Update condition in `update.py` to `if guard_obj.get("approval_stamp_since") == "":` and assert `tomorrow_str` in `test_bootstrap_e2e.py` |
| Existing `test_multi_tool_directives.py` or `test_bootstrap_e2e.py` assertions break on new defaults | Medium | Follow Red-Green-Verify order in Groups 1-2 and run full `make verify` after each group |
| Accidental em-dash character added to templates breaks `test_multi_tool_directives.py` / E2E tests | Low | Use ASCII punctuation only; verified by `test_multi_tool_directives.py` and `test_bootstrap_e2e.py` |
| Stale `scripts/bootstrap/corpus.json` after template edits | Low | Run `python3 scripts/build_bootstrap.py refresh-corpus && python3 scripts/build_bootstrap.py build` in Group 4 after commit |

---

## 5. Proof of Correctness & Harness

- [x] **Command**: `make verify` exits code 0.
- [x] **Command**: `make eval` exits code 0.
- [x] **Command**: `python3 scripts/check_docs_chain.py --require-plan-for-code --base main` exits code 0.
- [x] **Command**: `python3 scripts/agent_surfaces.py check && python3 scripts/build_bootstrap.py --check` exits code 0.
- [x] **Unit & Integration Tests**: Updated directive/adopt/bootstrap E2E tests and new `tests/unit/test_agent_guard.py` default-config promotion regression test pass without skips.
- [x] **Zero Anti-Shortcuts**: No `TODO`, `FIXME`, skipped tests, or weakened guards.
