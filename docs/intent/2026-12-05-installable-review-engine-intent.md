---
slug: installable-review-engine
kind: intent
status: accepted
date: 2026-12-05
owner: product-owner
---

# Installable Review Engine & Hardened Release/CI Pipeline

## 1. Problem Statement

### Current State

The repository's review engine currently operates only from an unbuilt source checkout (`src.*`), lacks package build configuration, and exposes fragmented CLI invocation paths across automation, documentation, and local developer workflows. Release versions diverge across project metadata, runtime package metadata, the bootstrap installer, and the workflow defaults, while the release script lacks clean-tree verification across untracked files, installer parity verification, artifact checksum generation, and multi-target version synchronization.

In automated and local code reviews, diff-mode deterministic scanning filters target paths down to a narrow subset of application source files and evaluates entire file contents on disk rather than changed hunk lines. Existing deterministic detectors miss several common credential formats, credential-bearing connection strings, high-entropy literals, and unsafe execution/serialization/TLS patterns. Meanwhile, semantic provider integrations split across duplicated classes with inconsistent error redaction, stale default model identifiers, zero local offline provider support, no payload chunking on large diffs, and silent swallowing of provider errors. Finally, specification compliance checks run file-by-file rather than across the full PR change set, and the CI review job uses a single hardcoded provider without automatic specification discovery, head-commit anchoring, or cleanup of superseded bot reviews.

### User Pain / Friction

- **Broken distribution and awkward invocation**: Developers and CI environments cannot build or install the tool as a standalone Python package with a working `ai-sdlc` entrypoint.
- **Release drift and unsafe tagging**: Maintainers risk tagging releases with mismatched versions across project metadata, runtime reporting, and the generated `bootstrap.sh` installer, or missing untracked files and checksum manifests.
- **Missed defects and noisy diff reviews**: Diff reviews fail to scan non-application files (CI workflows, configuration, shell scripts, Terraform) while reporting pre-existing issues on untouched lines inside modified files.
- **Unreliable semantic reviews**: Large diffs exceed single-request payload limits, stale defaults fail or degrade quality, local/air-gapped reviewers lack an offline option, and CI/scripts cannot distinguish provider outages from clean passes.
- **False-positive compliance gaps and cluttered PRs**: Per-file compliance checks flag missing requirements implemented in sibling files, and repeated CI pushes accumulate stale bot reviews anchored without explicit head commit metadata.

### Impact & Urgency

Phase 5 resolves the operational readiness gaps blocking external distribution, repeatable zero-drift releases, accurate diff-only PR gating, and reliable multi-provider CI enforcement.

---

## 2. Proposed Outcome

Success looks like:

1. **Standard installable package & CLI**: Installing the project builds a working distribution exposing `ai-sdlc` cleanly across editable installs, `uv`/`pip` environments, CI, and developer workflows, with updated architectural boundary enforcement.
2. **Single version Source of Truth & hardened releases**: Project metadata, runtime version reporting, the bootstrap installer template, generated installer, and release tooling share one synchronized version and enforce strict pre-tag validation, dry-run inspection, and release checksum integrity.
3. **Hunk-accurate multi-file deterministic scanning**: Diff-mode review (`--base`/`--diff`) scans strictly added/modified lines across all changed non-binary, non-deleted code, script, configuration, and workflow files across the repository (excluding `tests/` and `docs/` by default, while preserving full-file scanning on explicitly passed `--files` paths), with expanded credential, DSN, gated high-entropy, and unsafe-code detectors yielding zero false positives on repository sources.
4. **Unified, resilient semantic review**: All semantic providers share a single base abstraction for HTTP transport, retries, key redaction, output normalization, diff chunking with deduplication, current default models, optional local inference when configured, and explicit opt-in failure exit codes on provider errors.
5. **Diff-wide compliance & automated PR review**: Specification compliance evaluates the entire diff once rather than fragmenting per file, and CI PR review auto-selects available providers, auto-discovers the branch specification, anchors review comments to the PR head commit, and dismisses or outdates superseded bot reviews.

---

## 3. Affected Users & Systems

- **Primary Users**: Repository maintainers cutting releases, application developers running `make review-pr` / `ai-sdlc` locally, and contributors receiving automated PR reviews.
- **Systems / Modules**: Packaging & build metadata, CLI entrypoint & review engine internals, static/secret/compliance scanners, semantic review adapters, GitHub PR publisher, release & bootstrap scripts, CI/release workflows, boundary/typecheck/eval tooling, and developer documentation.

---

## 4. Constraints & Boundaries

### Security & Privacy

- Raw credentials, API keys, and DSN passwords must remain masked in scanner output, logs, and semantic provider error messages.
- Secret/AST scanning additions must keep secret-free logs and preserve fail-safe inline suppression rules without leaking unredacted fragments.
- Stale PR review cleanup and automated CI commits/comments must follow least-privilege token scoping (`pull-requests: write`, `contents: read`).

### Performance & Maintainability

- Default CI semantic and compliance steps must bound payload sizes deterministically via chunking so large PR diffs remain reviewable without overflowing context windows.
- Boundary rules, typechecking (`mypy`), linting (`ruff`), surface sync, and documentation integrity checks must remain green without weakening ratchets or tests.

### Backward Compatibility

- Explicit `--files` invocations continue evaluating full file contents.
- Default behavior when no semantic provider credentials are configured continues soft-failing/skipping semantic review unless explicit failure mode is requested.
- External installer manifest JSON schema keys consumed by downstream projects must remain compatible even when installer version variables unify.

### Out of Scope

- Full-repository secret history rewriting or pre-existing technical debt remediation on unmodified files outside PR hunks.
- Adding mandatory third-party SDK runtime dependencies (provider integrations use existing standard library HTTP/CLI mechanisms and existing dependencies).
- Implementing multi-language AST parsers beyond Python AST security rules (non-Python files in diff mode are covered by hunk-scoped secret/compliance scanning).
- Auto-committing git changes inside `scripts/release.sh` (forbidden by release workflow policy).

---

## 5. Open Questions & Assumptions

- **Verified Baseline Assumption**: The repository at `feat/stack-native-scaffolds-and-dx` currently has no packaging build-system backend, diverges across three distinct version declarations (`1.1.0`, `1.0.0`, `2.0.0`), lacks hunk-level diff filtering in review execution, and has zero current false positives against the planned new secret and AST rules.
- **Clean Package Namespace Decision Deferred to Design**: Whether legacy `src.*` import paths are cleanly replaced across internal callers/tests or bridged temporarily is resolved in the architecture specification.
- **Unresolved Questions**: None remaining for intent scoping.

---

## 6. Approval & Handover

- **Accepted By**: Human / Project Owner (accepted at Phase 5 architectural assignment)
- **Date Accepted**: 2026-12-05
- **Next Stage**: Stage 2a — Architecture Specification (`docs/specs/2026-12-05-installable-review-engine-design.md`)
