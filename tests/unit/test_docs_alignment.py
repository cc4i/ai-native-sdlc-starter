"""
Retired-name guard for live documentation (docs-code-alignment spec Scenario 2.1).

Historical records (dated or legacy-numbered intents, specs, plans, reviews) are
excluded; only docs that describe the current system are scanned.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent

LIVE_DOCS_FIXED = (
    "README.md",
    "ONBOARDING.md",
    "AGENTS.md",
    "CLAUDE.md",
    "DSH.md",
    "REVIEW.md",
    "docs/intent/README.md",
    "docs/specs/README.md",
    "docs/plans/README.md",
    "docs/reviews/README.md",
    "docs/plans/00-ROADMAP.md",
    "docs/FEATURE-MAP.md",
    "docs/RELEASES.md",
    "evals/README.md",
)
LIVE_DOC_GLOBS = (
    ".agents/**/*.md",
    "docs/templates/*.md",
    "docs/references/*.md",
    "docs/architecture/*.md",
)

RETIRED = {
    "spec-validator": re.compile(r"spec-validator"),
    "plan-validator": re.compile(r"plan-validator"),
    "implementation-validator": re.compile(r"implementation-validator"),
    "auditor role": re.compile(r"\bauditors?\b", re.IGNORECASE),
    "/grill-me command": re.compile(r"/grill-me"),
    "/plan command": re.compile(r"(?<![\w/.-])/plan\b(?![-/.])"),
    "SPEC_VALIDATED": re.compile(r"SPEC_VALIDATED"),
    "@agent fix": re.compile(r"@agent\s+fix"),
    "review-file": re.compile(r"review-file"),
    "NNN- naming": re.compile(r"\bNNN-"),
    "00X- naming": re.compile(r"\b00X-"),
    "old stage 1 Plan": re.compile(r"\bStage\s*1\b\W{0,4}Plan", re.IGNORECASE),
    "old stage 2 Design": re.compile(r"\bStage\s*2\b\W{0,4}Design", re.IGNORECASE),
    "Prompt Antigravity": re.compile(r"Prompt Antigravity"),
    "CHANGES REQUESTED": re.compile(r"CHANGES REQUESTED"),
}


def live_docs() -> list[Path]:
    paths = [REPO / rel for rel in LIVE_DOCS_FIXED]
    for pattern in LIVE_DOC_GLOBS:
        paths.extend(sorted(REPO.glob(pattern)))
    return [p for p in paths if p.is_file()]


class TestDocsAlignment(unittest.TestCase):
    def test_live_doc_list_is_present(self) -> None:
        missing = [rel for rel in LIVE_DOCS_FIXED if not (REPO / rel).is_file()]
        self.assertEqual(missing, [], "live doc list references missing files")

    def test_no_retired_names_in_live_docs(self) -> None:
        hits: list[str] = []
        for path in live_docs():
            rel = path.relative_to(REPO).as_posix()
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                for label, pattern in RETIRED.items():
                    if pattern.search(line):
                        hits.append(f"{rel}:{lineno}: {label}: {line.strip()[:120]}")
        self.assertEqual(hits, [], "retired names in live docs:\n" + "\n".join(hits))


if __name__ == "__main__":
    unittest.main()
