"""Regression scan guarding against retired 'Consider' severity labels."""

import re
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent

FIXED_FILES = (
    "REVIEW.md",
    "AGENTS.md",
    "README.md",
    "ONBOARDING.md",
    "docs/FEATURE-MAP.md",
    "bootstrap.sh",
)
SCAN_DIRS = (
    "src",
    ".agents",
    "docs/templates",
    ".github/workflows",
    "scripts/bootstrap/templates",
)

RETIRED_LABEL_RE = re.compile(
    r'⚠️ Consider|Consider:|"Consider"|`Consider`|\bconsider_count\b'
    r'|\[[\'"]consider[\'"]\]|strict-semantic-consider|strict_semantic_consider'
)


def find_retired_label_hits(lines: list[str], rel: str) -> list[str]:
    """Return formatted hit strings for any retired severity label in lines."""
    hits: list[str] = []
    for lineno, line in enumerate(lines, 1):
        for match in RETIRED_LABEL_RE.finditer(line):
            token = match.group(0)
            if rel == "src/ai_sdlc/cli.py" and token == "strict-semantic-consider":
                continue
            hits.append(f"{rel}:{lineno}: {token!r}: {line.strip()[:120]}")
    return hits


def _live_surface_paths() -> list[Path]:
    paths: list[Path] = []
    seen: set[Path] = set()
    for rel in FIXED_FILES:
        path = REPO / rel
        if path.is_file() and not path.is_symlink():
            seen.add(path)
            paths.append(path)

    res = subprocess.run(
        [
            "git",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            *SCAN_DIRS,
        ],
        cwd=REPO,
        capture_output=True,
        check=False,
    )
    if res.returncode == 0:
        for raw in res.stdout.split(b"\0"):
            if not raw:
                continue
            path = REPO / raw.decode("utf-8", errors="replace")
            if path.is_file() and not path.is_symlink() and path not in seen:
                seen.add(path)
                paths.append(path)
    return sorted(paths)


class TestSeverityTaxonomy(unittest.TestCase):
    def test_matcher_catches_fixture_line(self) -> None:
        """Self-test: matcher catches injected retired tally and respects cli.py flag alias."""
        hits = find_retired_label_hits(["Tally: Important: 1, Consider: 0, Nit: 0"], "sample.py")
        self.assertTrue(hits, "Expected retired-label matcher to catch Consider: fixture")
        self.assertIn("Consider:", hits[0])

        allowed = find_retired_label_hits(
            ['parser.add_argument("--strict-semantic-consider", help=argparse.SUPPRESS)'],
            "src/ai_sdlc/cli.py",
        )
        self.assertEqual(allowed, [])

    def test_no_retired_severity_labels_in_live_surfaces(self) -> None:
        """No live code, skill, workflow, or doc surface emits retired Consider labels."""
        hits: list[str] = []
        for path in _live_surface_paths():
            data = path.read_bytes()
            if b"\0" in data:
                continue
            rel = path.relative_to(REPO).as_posix()
            lines = data.decode("utf-8", errors="replace").splitlines()
            hits.extend(find_retired_label_hits(lines, rel))
        self.assertEqual(hits, [], "Retired severity labels found:\n" + "\n".join(hits))


if __name__ == "__main__":
    unittest.main()
