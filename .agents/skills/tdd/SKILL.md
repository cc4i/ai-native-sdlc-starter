---
name: tdd
description: "Stage 3 (Build). Behavioral Test-Driven Development (TDD). Use when building plan steps test-first with vertical slices, pre-agreed public seams, and boundary-only mocking."
---

# Test-Driven Development

TDD is the red -> green loop. This skill defines what makes tests worth keeping: testing public behavior at clear seams, working in vertical slices, and eliminating tautological or implementation-coupled tests.

## What a good test is

Tests verify observable behavior through public interfaces, not internal structure. A good test reads like a specification and survives internal refactoring unchanged.

See [tests.md](tests.md) for good vs. bad examples and [mocking.md](mocking.md) for mocking boundaries.

## Seams: where tests go

A **seam** is the public boundary where behavior is observed without reaching inside internals.

- Identify and agree on the public seams before writing tests.
- Focus test effort on critical paths, state transitions, and boundary inputs rather than internal helper plumbing.

## Anti-patterns

- **Implementation-coupled**: Mocks internal collaborators, calls private methods, or asserts internal call order rather than observable output.
- **Tautological**: Recomputes the expected value using the same logic as the code under test (`assert add(a, b) == a + b`). Derive expected values from independent known literals or spec examples.
- **Horizontal slicing**: Writing all tests upfront before any implementation locks in imagined internal shapes. Work in **vertical slices** instead: one behavior test -> minimal implementation -> green -> next slice.

## Rules of the loop

1. **Red before green**: Write one failing behavioral test first and confirm it fails for the expected reason.
2. **Minimal green**: Write only enough production code to make that test pass.
3. **Never weaken failing tests**: Fix implementation code unless the test itself is proven to contradict `spec.md`.
4. **Keep verification green**: Run `make verify` after every atomic slice.

## Do NOT use when
- Entry point for a reported defect (→ `bug-fix`).
- No approved or in-progress plan (→ `plan-author`).
- Docs-only change.

## Output checklist
- [ ] Each slice's Red observed failing for the expected reason before code.
- [ ] Minimal Green.
- [ ] No weakened, skipped, or deleted tests.
- [ ] Mocks only at boundaries.
- [ ] `make verify` after each slice.
- [ ] Plan box ticked per step.
