---
name: secure-api-design
description: "Stages 2a and 3 (Spec and Build). Apply security, privacy, and API standards to designs, code, and review passes. Trigger whenever creating/updating endpoints, models, or authentication flows."
---

# Secure API Design & Governance Skill

This skill enforces baseline enterprise security and privacy standards across specification, implementation, and review.

## When to use
- **Stage 2a (Spec)**: apply to spec §3.4 (API Contracts) and §6 (Policy, Security & Quality Constraints).
- **Stage 3 (Build)**: apply while coding endpoints, auth flows, data models, external calls, or secret handling.
- **Stage 5 (Review)**: run as a security review pass over the branch diff.

## Core rules
1. **Authentication and authorization**: require authentication on every non-public endpoint (list public endpoints explicitly); verify server-side role/scope and per-object/tenant ownership (`SEC-01`–`SEC-06`).
2. **Input validation**: validate request bodies against strict schemas rejecting unknown fields; parameterize queries; normalize paths; allowlist outbound URLs; ban unsafe deserializers, `eval`, and `shell=True` (`SEC-07`–`SEC-12`).
3. **Output and errors**: return only allowed properties using one consistent error envelope; omit stack traces, internal identifiers, and account-existence hints (`SEC-03`, `SEC-17`, `SEC-21`).
4. **Secrets**: load keys and credentials from the environment or a secret manager; never put secrets in code, config, fixtures, or logs (`SEC-16`, `SEC-17`).
5. **Data privacy**: document purpose, minimization, and retention for stored PII; never log PII or secrets (`SEC-17`, `SEC-18`).
6. **Transport and browser surface**: encrypt sensitive data in transit (TLS ≥ 1.2) and at rest; use strict CORS allowlists (never `*` with credentials) and `Secure`, `HttpOnly`, `SameSite` cookies (`SEC-19`, `SEC-20`).
7. **Resource limits and resilience**: bound payload size, array length, string length, and pagination; enforce per-identity/per-IP/per-flow rate limits (`429` with `Retry-After`), outbound timeouts, bounded retries, and circuit breakers (`SEC-08`, `SEC-13`–`SEC-15`).
8. **Logging and audit**: audit-log security events with correlation IDs; document endpoint versions in spec §3.4, remove retired versions, and pin/scan dependencies (`SEC-22`–`SEC-24`).

## Checklist
Evaluate every applicable item in [checklist.md](checklist.md) and record each result as `SEC-NN: pass | fail | N/A (<reason>)` in spec §6 or the review report.

## Do NOT use when
- The change touches no endpoint, auth flow, data model, secret, or external input (→ skip).
- Pure docs.
- Dependency CVE triage alone (→ `pr-review`).

## Output checklist
- [ ] Every applicable `checklist.md` item recorded as `pass`, `fail`, or `N/A (<reason>)`.
- [ ] No secrets in code, config, fixtures, or logs.
- [ ] Authorization on every new route.
- [ ] Inputs schema-validated.
- [ ] Failures recorded as findings with a severity.
