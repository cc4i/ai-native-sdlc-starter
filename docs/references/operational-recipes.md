# Operational Recipes & Hardening Templates

Battle-tested engineering recipes graduated from high-velocity AI-Native SDLC repositories. Adopt each recipe as your project adds configuration models, databases, or cloud/LLM SDK integrations.

---

## 1. Bidirectional `.env.example` vs. Settings Parity Test

**Problem**: Developers and AI agents add fields to `Settings` (`pydantic-settings` or dataclass config) without documenting them in `.env.example`, or delete obsolete settings while leaving stale environment variables behind.

**Recipe**: Add a fast unit test that checks both directions (`Settings` fields -> `.env.example` keys and `.env.example` keys -> `Settings` fields) with an explicit allowlist for infrastructure-only variables (such as `PORT` or `UV_CACHE_DIR`).

```python
"""Verify every Settings field is documented in .env.example and vice versa."""

from __future__ import annotations

import pathlib
import re

# Replace with your actual Settings class (e.g., pydantic_settings.BaseSettings)
from src.config import Settings

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"

# Variables consumed by process supervisors or Docker rather than Settings
INFRA_ONLY_KEYS: frozenset[str] = frozenset({"PORT", "LOG_LEVEL"})
# Internal fields intentionally omitted from .env.example
INTERNAL_ONLY_FIELDS: frozenset[str] = frozenset({"testing_override"})

_KEY_RE = re.compile(r"^\s*(?:#\s*)?([A-Z][A-Z0-9_]{2,})=")


def _parse_env_example_keys(path: pathlib.Path) -> set[str]:
    keys: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _KEY_RE.match(line)
        if match:
            keys.add(match.group(1))
    return keys


def test_env_example_matches_settings_bidirectionally() -> None:
    documented = _parse_env_example_keys(ENV_EXAMPLE)
    model_fields = {
        name.upper()
        for name in Settings.model_fields
        if name not in INTERNAL_ONLY_FIELDS
    }

    undocumented = sorted(model_fields - documented)
    stale = sorted(documented - model_fields - INFRA_ONLY_KEYS)

    assert not undocumented, f"Settings fields missing from .env.example: {undocumented}"
    assert not stale, f"Stale keys in .env.example not in Settings: {stale}"
```

---

## 2. Concurrent Local Test-DB `flock` Serialization Helper

**Problem**: Running parallel AI agents in multiple git worktrees against a single local PostgreSQL/MySQL test database causes cross-run schema wipes, deadlocks, and flaky integration failures.

**Recipe**: Serialize destructive test-DB fixtures across OS processes using a non-blocking probe + blocking `fcntl.flock` on a shared lock file under `/tmp`.

```python
"""Serialize concurrent local test-DB runs across worktrees using fcntl.flock."""

from __future__ import annotations

import contextlib
import fcntl
import os
import pathlib
import sys
from collections.abc import Iterator

DEFAULT_LOCK_PATH = pathlib.Path("/tmp/project-test-db.lock")


@contextlib.contextmanager
def test_db_lock(lock_path: pathlib.Path = DEFAULT_LOCK_PATH) -> Iterator[None]:
    """Acquire an exclusive advisory lock before migrating or truncating a shared test DB."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.stderr.write(
                f"[test-db-lock] Another test run holds {lock_path}; waiting...\n"
            )
            sys.stderr.flush()
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)

        handle.seek(0)
        handle.truncate()
        handle.write(f"pid={os.getpid()} cwd={os.getcwd()}\n")
        handle.flush()
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
```

Wire it into `tests/conftest.py` as a session-scoped `autouse=True` fixture for integration tests (`pytest -m integration`).

---

## 3. Offline CI Dummy API Key & Fake `authorized_user` ADC Pattern

**Problem**: Unit tests that instantiate cloud or LLM SDK clients (`google-genai`, `google-cloud-*`, `openai`, `anthropic`) fail in CI when credentials are absent, or worse, accidentally read a developer's local `~/.config/gcloud/application_default_credentials.json` and make billable network calls.

**Recipe**: Inject deterministic offline dummy credentials in `tests/conftest.py` and in CI workflow `env:` blocks, combined with fake `authorized_user` ADC JSON in a temporary directory.

```python
"""Prevent unit tests from touching real workstation credentials or live APIs."""

from __future__ import annotations

import json
import pathlib
import pytest


@pytest.fixture(autouse=True)
def isolate_cloud_and_llm_credentials(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Point cloud ADC and LLM API keys at inert offline placeholders."""
    fake_adc = tmp_path / "fake-adc.json"
    fake_adc.write_text(
        json.dumps(
            {
                "type": "authorized_user",
                "client_id": "offline-test-client.apps.googleusercontent.com",
                "client_secret": "offline-test-secret",
                "refresh_token": "offline-test-refresh-token",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(fake_adc))
    monkeypatch.setenv("GEMINI_API_KEY", "test-offline-dummy-key")
    monkeypatch.setenv("OPENAI_API_KEY", "test-offline-dummy-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-offline-dummy-key")
```

Pair this with network-layer transport mocks (`httpx.MockTransport` or injected fake clients) so any accidental outbound call fails immediately rather than silently billing an account.

---

## Recipe 4: Elephant-Goldfish Model (EGM) Companion Workflow & `project-start` Test-Drive

- **Applies when**: You install the optional upstream [Elephant-Goldfish Model (`egm`)](https://github.com/google/elephant-goldfish-model) plugin alongside `project-start` (see `docs/references/companion-plugins.md`) without vendoring plugin source code into `bootstrap.sh`.
- **Status in `project-start`**: **Active** (ready for hands-on testing against this repository's SDLC workflow; non-blocking when absent elsewhere).

### SDLC Stage Mapping (Preset Composition)

| SDLC Stage | Recommended EGM Command | `project-start` Target / Gate |
| :--- | :--- | :--- |
| **Stage 1 (Intent Capture)** | `/egm:egm-brainstorm` | Challenges problem statement, non-goals, and design trade-offs before authoring `docs/intent/YYYY-MM-DD-<slug>-intent.md` |
| **Stage 2a (Design Spec)** | `/egm:egm-review` (preset: `"Feature spec only"`) + `/egm:egm-resolve` | Runs stateless Goldfish Paraphrase-First and hostile design checks before promoting `status: draft -> approved`; classify findings 4 ways (`PROPOSE FIX`, `CONTEST`, `ESCALATE`, `DECLINE`) |
| **Stage 2b (Implementation Plan)** | `/egm:egm-review` (preset: `"Implementation plan only"`) + `/egm:egm-resolve` | Audits `## 2. File Change Map` (`Create \| Modify \| Delete`), Zero-Decision readiness, and Non-Existent References before promoting `status: draft -> approved` |
| **Stage 6 (Post-Ship Hygiene)** | `/egm:egm-drift-report` | Audits checked-in `docs/specs/*.md` against `src/` and `scripts/` for Missing Features, Incomplete Models, Logic Shortcuts, and Architectural Divergence |

### Hands-On Test-Drive Walkthrough Inside `project-start`

1. Verify `egm` is installed locally (for example `agy plugin list` or checking your local agent plugin manager; install instructions live in `docs/references/companion-plugins.md`).
2. **Stage 1**: Run `/egm:egm-brainstorm` on a sample change idea, then scaffold `make new-intent TITLE="Sample Idea"` and capture accepted constraints in `docs/intent/`.
3. **Stage 2a & 2b**: Draft a spec (`docs/templates/spec.template.md` with Mermaid diagrams, `Alternatives Considered`, and `Risks, Failure Modes & Mitigations`), run `/egm:egm-review` choosing `"Feature spec only"`, triage output with `/egm:egm-resolve`, confirm design (`status: approved`), write a plan (`docs/templates/plan.template.md` with `Create | Modify | Delete` File Change Map), and run `/egm:egm-review` choosing `"Implementation plan only"`.
4. **Stage 6**: Run `/egm:egm-drift-report` (or the native `drift-report` skill / `/drift-report` slash command when `egm` is absent) to audit `docs/specs/` against current `src/` and `scripts/`.

### Bounded EGM Convergence Rules

- **Caller Re-Audit Cap (`max 1 re-audit`)**: Inside `project-start`, enforce `egm-review`'s `max 1 re-audit` stage cap (`max 2` total passes) over `egm-review-loop`'s 5-round / 2-consecutive-clean-round default, scoping the re-audit strictly to the diff of applied edits.
- **Settled Lock & Claim-Minimality**: Lock `CONTEST` (backed by `file:line` counter-evidence) and `DECLINE` items so fresh Goldfish reviewers do not reopen them; narrow ambiguous text instead of adding new claims, and halt to escalate on churn.
- **Advisory Drift Only**: Treat `/egm:egm-drift-report` as read-only hygiene feedback; never inflate spec prose just to mirror internal helper details.

---

## Recipe 5: Companion Plugin Overlay (Superpowers, Modern Web Guidance, Chrome DevTools)

- **Applies when**: any of the plugins registered in `docs/references/companion-plugins.md` is installed.
- **Rule of precedence**: `AGENTS.md` and repository skills own artifact locations, templates, and gates; plugin skills contribute technique only. Superpowers documents that `AGENTS.md` instructions take precedence over its skills.

### Walkthrough

1. **Stage 1-2a**: let superpowers `brainstorming` drive the interview, but write the result with `intent-capture` to `docs/intent/`, then with `spec-architect` to `docs/specs/YYYY-MM-DD-<slug>-design.md` at `status: draft`.
2. **Stage 2b**: let `writing-plans` break the work down, but write it with `plan-author` to `docs/plans/YYYY-MM-DD-<slug>-plan.md` at `status: draft`. Wait for human approval.
3. **Stage 3**: run `using-git-worktrees` only on a `feat/` branch; drive execution groups with `subagent-driven-development` under the `engineer` role; apply Modern Web Guidance when writing HTML, CSS, or JS; debug with Chrome DevTools.
4. **Stage 4**: `verification-before-completion` plus `verifier-loop`; `make verify` remains the gate. Use Chrome DevTools for live UI, performance, and accessibility checks.
5. **Stage 5**: `requesting-code-review` plus `pr-review`; `finishing-a-development-branch` must open a PR and merge with `gh pr merge --merge`.
6. **Stage 6**: `npx modern-web-guidance@latest legacy-scan .` and Chrome DevTools performance traces feed new intents through `intent-capture`.

