"""
Parity between packed repository files and the copies embedded in bootstrap.sh
(spec 2026-12-03-unify-agent-surfaces §3.9, spec 2026-12-04-bootstrap-packer-and-fast-ci §3.3.C).
The parity set is every "verbatim" and "tokenized" entry of scripts/bootstrap/embeds.json.
Tokenized heredocs use layout tokens; substituting the legacy-layout values must reproduce the
repository files byte for byte.
"""

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from scripts.agent_surfaces import LEGACY_PATHS

REPO = Path(__file__).resolve().parent.parent.parent
BOOTSTRAP = REPO / "bootstrap.sh"
EMBEDS = REPO / "scripts" / "bootstrap" / "embeds.json"
LEGACY_TOKENS = {
    "@SDLC_SCRIPTS_REL@": "scripts",
    "@GUARD_CFG_REL@": "sdlc-guard.json",
    "@BANDS_CFG_REL@": "bands.yaml",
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


def _target_key(target: str) -> str:
    return target.strip('"').replace("${SDLC_SCRIPTS_REL}", "scripts")


def _parity_set() -> list[dict]:
    embeds = json.loads(EMBEDS.read_text(encoding="utf-8"))["embeds"]
    return [e for e in embeds if e["mode"] in ("verbatim", "tokenized")]


def _apply_tokens(text: str, tokens: list[list[str]]) -> str:
    for src, dst in tokens:
        text = text.replace(src, dst)
    return text


class TestBootstrapEmbedParity(unittest.TestCase):
    def test_parity_set_counts(self) -> None:
        modes = [e["mode"] for e in _parity_set()]
        self.assertEqual(modes.count("verbatim"), 38)
        self.assertEqual(modes.count("tokenized"), 13)

    def test_every_surface_file_is_embedded_identically(self) -> None:
        embedded = _embedded()
        for entry in _parity_set():
            with self.subTest(id=entry["id"]):
                key = _target_key(entry["target"])
                self.assertIn(key, embedded, f"{entry['id']}: {key} is not embedded in bootstrap.sh")
                body = embedded[key]
                repo_text = (REPO / entry["source"]).read_text(encoding="utf-8").rstrip("\n")
                if entry["mode"] == "verbatim":
                    self.assertEqual(body, repo_text, f"{entry['id']} drifted from bootstrap.sh")
                else:
                    self.assertEqual(body, _apply_tokens(repo_text, entry["tokens"]), f"{entry['id']} drifted")
                    self.assertEqual(_legacy(body), repo_text, f"{entry['id']} legacy substitution drifted")

    def test_build_bootstrap_check_passes(self) -> None:
        res = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "build_bootstrap.py"), "--check"],
            cwd=str(REPO),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stdout[-2000:] + res.stderr)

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
