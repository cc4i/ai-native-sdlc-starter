# When to Mock

Mock at **system boundaries** only:

- External HTTP APIs (payments, email, third-party SaaS)
- Clocks, randomness, and non-deterministic external feeds
- Databases or filesystems only when an isolated local/temp instance is impractical (prefer real temp directories and test databases)

Do **not** mock:

- Your own domain classes and pure functions
- Internal service collaborators
- Anything whose real implementation is fast and deterministic locally

## Designing for Mockability

1. **Inject boundary dependencies** as explicit parameters instead of instantiating external clients inside business logic.
2. **Prefer narrow SDK-style operations** (`get_user(id)`, `charge(amount)`) over one generic `fetch(endpoint, options)` multiplexer so test doubles stay simple, typed, and free of branching logic.
