"""
Parity between repository agent surfaces and the copies embedded in bootstrap.sh
(spec 2026-12-03-unify-agent-surfaces §3.9). Embedded heredocs use layout tokens; substituting
the legacy-layout values must reproduce the repository files byte for byte.
"""

import re
import unittest
from pathlib import Path

from scripts.agent_surfaces import LEGACY_PATHS

REPO = Path(__file__).resolve().parent.parent.parent
BOOTSTRAP = REPO / "bootstrap.sh"
LEGACY_TOKENS = {
    "@SDLC_SCRIPTS_REL@": "scripts",
    "@GUARD_CFG_REL@": "sdlc-guard.json",
    "@REVIEW_REL@": "REVIEW.md",
}
_HEREDOC = re.compile(r"cat << 'SDLC_EMBED_EOF' > (\S+)\n(.*?)\nSDLC_EMBED_EOF\n", re.S)


def _embedded() -> dict[str, str]:
    out: dict[str, str] = {}
    for target, body in _HEREDOC.findall(BOOTSTRAP.read_text(encoding="utf-8")):
        target = target.strip('"').replace("${SDLC_SCRIPTS_REL}", "scripts")
        out.setdefault(target, body)
    return out


def _legacy(body: str) -> str:
    for token, value in LEGACY_TOKENS.items():
        body = body.replace(token, value)
    return body


def _parity_set() -> list[str]:
    rels = [p.relative_to(REPO).as_posix() for p in sorted((REPO / ".agents").rglob("*")) if p.is_file()]
    return rels + [".claude/settings.json", "scripts/agent_surfaces.py", "scripts/update-sdlc.sh"]


class TestBootstrapEmbedParity(unittest.TestCase):
    def test_every_surface_file_is_embedded_identically(self) -> None:
        embedded = _embedded()
        for rel in _parity_set():
            with self.subTest(rel=rel):
                self.assertIn(rel, embedded, f"{rel} is not embedded in bootstrap.sh")
                repo_text = (REPO / rel).read_text(encoding="utf-8").rstrip("\n")
                self.assertEqual(_legacy(embedded[rel]), repo_text, f"{rel} drifted from bootstrap.sh")

    def test_no_legacy_surface_heredocs_remain(self) -> None:
        for target in _embedded():
            for legacy in LEGACY_PATHS:
                self.assertFalse(target == legacy or target.startswith(legacy + "/"), target)
            self.assertFalse(target.startswith(".claude/agents/"), target)

    def test_embedded_rule_files_carry_matrix_and_import(self) -> None:
        embedded = _embedded()
        self.assertIn("## SDLC Trigger Matrix", embedded["AGENTS.md"])
        self.assertEqual(embedded["CLAUDE.md"].splitlines()[0], "@AGENTS.md")
        self.assertIn("AGENTS.md", embedded["DSH.md"])


if __name__ == "__main__":
    unittest.main()
