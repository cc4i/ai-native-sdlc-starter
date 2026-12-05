# Security Policy

## Supported Versions

Security updates and patches are applied to the `main` branch and the current `1.x` release line. Older releases and unmaintained forks are not supported.

| Version / Branch | Supported |
| :--- | :--- |
| `main` | Yes |
| `1.x` (latest minor) | Yes |
| `< 1.0` | No |

## Reporting a Vulnerability

Do not open public issues, discussions, or pull requests for suspected security vulnerabilities.

Report vulnerabilities privately using one of the following channels:

1. **Email**: Send details, reproduction steps, and affected commit or release tag to `sdlc@antigravity.ai`.
2. **GitHub Security Advisories**: Submit a private vulnerability report via the repository Security tab.

### Response SLA

- **Acknowledgment**: Within **72 hours** of receipt.
- **Triage & Assessment**: Initial severity classification and remediation plan within 7 calendar days.
- **Coordinated Disclosure**: We will coordinate a fix and advisory release before public disclosure.

## Secret Scanning and SDLC Guardrail Boundaries

This repository includes automated SDLC guardrails (`scripts/agent_guard.py`, `src/tools/secret_scanner.py`, `src/tools/ast_checker.py`, and CI policy checks) designed to catch common anti-patterns before merge:

- **In Scope for Guardrails**: Detection of common hardcoded credential patterns (API keys, private key headers, generic token assignments), dangerous AST constructs (`eval`, `exec`, `shell=True`), and untracked home-directory path leaks in tracked artifacts.
- **Out of Scope / User Responsibility**: These static checks are defense-in-depth aids, not a replacement for secret managers, runtime IAM/least-privilege controls, supply-chain dependency auditing, or rotating exposed credentials. Never commit real secrets, `.env` files, or private tokens, and do not rely on inline suppression comments (`nosec` / `allowlist`) to bypass credential review.
