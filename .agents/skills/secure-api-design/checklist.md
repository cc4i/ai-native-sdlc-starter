# Secure API Design Checklist

Record each item as `SEC-NN: pass | fail | N/A (<reason>)` in spec §6 or the review report.

- [ ] **SEC-01** (API2) Every non-public endpoint requires authentication; public endpoints are listed explicitly.
- [ ] **SEC-02** (API1) Every handler that takes an object ID verifies the caller may access that object.
- [ ] **SEC-03** (API3) Responses expose only allowed properties; writes accept only allowed properties (no mass assignment).
- [ ] **SEC-04** (API5) Privileged functions check role or scope server-side; deny by default.
- [ ] **SEC-05** (API1) Queries are scoped by the tenant from the verified token, never from client input.
- [ ] **SEC-06** (API2) Tokens are verified for signature, issuer, audience, and expiry; no tokens in URLs.
- [ ] **SEC-07** (API3) Request bodies validate against a strict schema; unknown fields are rejected.
- [ ] **SEC-08** (API4) Body size, array length, string length, and pagination `limit` have maximums.
- [ ] **SEC-09** (API8) Queries are parameterized; no string-built shell commands, `shell=True`, or `eval` of input.
- [ ] **SEC-10** (—) File paths from input are normalized and confined to an allowlisted base directory.
- [ ] **SEC-11** (API7) Outbound URLs from input match an allowlist; private, loopback, and link-local ranges are blocked.
- [ ] **SEC-12** (API8) Untrusted input is never deserialized with unsafe loaders (`pickle`, `yaml.load`, or equivalents).
- [ ] **SEC-13** (API4) Per-identity and per-IP rate limits on auth and expensive endpoints; `429` with `Retry-After`.
- [ ] **SEC-14** (API10) Every outbound call has a timeout; retries are bounded with backoff; critical dependencies have a circuit breaker.
- [ ] **SEC-15** (API6) Sensitive business flows (signup, checkout, password reset) have per-flow abuse limits.
- [ ] **SEC-16** (—) Secrets come from the environment or a secret manager; none in code, config, fixtures, or logs.
- [ ] **SEC-17** (—) PII and secrets are never logged; error responses carry no stack traces or internal identifiers.
- [ ] **SEC-18** (—) New stored PII has a documented purpose, minimization, and retention period.
- [ ] **SEC-19** (—) Sensitive data is encrypted in transit (TLS ≥ 1.2) and at rest where stored.
- [ ] **SEC-20** (API8) CORS uses an allowlist (no `*` with credentials); cookies are `Secure`, `HttpOnly`, and `SameSite`.
- [ ] **SEC-21** (API2) Errors use one envelope; auth endpoints do not reveal account existence by message or timing.
- [ ] **SEC-22** (—) Security events (login, permission change, failed authorization) are audit-logged with a correlation ID.
- [ ] **SEC-23** (API9) New or changed endpoints are documented with a version in spec §3.4; retired versions are removed.
- [ ] **SEC-24** (API10) New dependencies are pinned and scanned; third-party API responses are validated before use.
