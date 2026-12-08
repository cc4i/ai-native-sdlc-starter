"""
Parity between packed repository files and the copies embedded in bootstrap.sh
(spec 2026-12-03-unify-agent-surfaces §3.9, spec 2026-12-06-brownfield-adopt-and-updater-safety-design §3.4.1).
The parity set is every "verbatim" and "tokenized" entry of scripts/bootstrap/embeds.json.
Tokenized entries in payload/files/<id> use layout tokens; substituting the legacy-layout values
must reproduce the repository files byte for byte.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path

from scripts import build_bootstrap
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


def _decoded_zip() -> tuple[list[dict], dict[str, bytes]]:
    boot_text = BOOTSTRAP.read_text(encoding="utf-8")
    parts = build_bootstrap.split_pyz(boot_text)
    if parts is None:
        raise AssertionError("bootstrap.sh is missing SDLC_PYZ_B64 zipapp block")
    pyz_bytes = build_bootstrap.decode_pyz(parts[1])
    if pyz_bytes is None:
        raise AssertionError("bootstrap.sh contains invalid SDLC_PYZ_B64 base64")
    with zipfile.ZipFile(io.BytesIO(pyz_bytes), "r") as zf:
        embeds = json.loads(zf.read("payload/embeds.json").decode("utf-8"))
        files = {
            name: zf.read(name)
            for name in zf.namelist()
            if name.startswith("payload/files/")
        }
    return embeds, files


def _embedded() -> dict[str, str]:
    embeds, files = _decoded_zip()
    out: dict[str, str] = {}
    for entry in embeds:
        target = _target_key(entry["target"])
        body = files[f"payload/files/{entry['id']}"].decode("utf-8").rstrip("\n")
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
        all_embeds = json.loads(EMBEDS.read_text(encoding="utf-8"))["embeds"]
        modes = [e["mode"] for e in all_embeds]
        self.assertEqual(len(all_embeds), 90)
        self.assertEqual(modes.count("verbatim"), 38)
        self.assertEqual(modes.count("tokenized"), 14)
        self.assertEqual(modes.count("template"), 38)

    def test_every_surface_file_is_embedded_identically(self) -> None:
        packed_embeds, files = _decoded_zip()
        packed_by_id = {e["id"]: e for e in packed_embeds}
        for entry in _parity_set():
            with self.subTest(id=entry["id"]):
                entry_id = entry["id"]
                self.assertIn(entry_id, packed_by_id, f"{entry_id} missing from payload/embeds.json")
                member = f"payload/files/{entry_id}"
                self.assertIn(member, files, f"{member} missing from packed zipapp")
                body = files[member].decode("utf-8").rstrip("\n")
                repo_text = (REPO / entry["source"]).read_text(encoding="utf-8").rstrip("\n")
                if entry["mode"] == "verbatim":
                    self.assertEqual(body, repo_text, f"{entry_id} drifted from bootstrap.sh")
                else:
                    self.assertEqual(body, _apply_tokens(repo_text, entry["tokens"]), f"{entry_id} drifted")
                    self.assertEqual(_legacy(body), repo_text, f"{entry_id} legacy substitution drifted")

    def test_build_bootstrap_check_passes(self) -> None:
        res = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "build_bootstrap.py"), "--check"],
            cwd=str(REPO),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stdout[-2000:] + res.stderr)

    def test_no_legacy_surface_heredocs_remain(self) -> None:
        boot_text = BOOTSTRAP.read_text(encoding="utf-8")
        self.assertNotIn("SDLC_EMBED_EOF", boot_text)
        self.assertNotIn(": SDLC_EMBED ", boot_text)
        for target in _embedded():
            for legacy in LEGACY_PATHS:
                self.assertFalse(target == legacy or target.startswith(legacy + "/"), target)
            self.assertFalse(target.startswith(".claude/agents/"), target)

    def test_embedded_rule_files_carry_matrix_and_import(self) -> None:
        _, files = _decoded_zip()
        agents_md = files["payload/files/agents-md"].decode("utf-8")
        claude_md = files["payload/files/claude-md"].decode("utf-8")
        dsh_md = files["payload/files/dsh-md"].decode("utf-8")
        self.assertIn("## SDLC Trigger Matrix", agents_md)
        self.assertEqual(claude_md.splitlines()[0], "@AGENTS.md")
        self.assertIn("AGENTS.md", dsh_md)

    def test_baseline_and_surfaces_embeds_have_zero_dated_or_roadmap_citations(self) -> None:
        import re

        from scripts.bootstrap.engine.constants import EMBED_COMPONENT

        citation_re = re.compile(r"docs/(?:specs|plans|intent)/[0-9][0-9A-Za-z._-]*\.md")
        all_embeds = json.loads(EMBEDS.read_text(encoding="utf-8"))["embeds"]
        bs_embeds = [e for e in all_embeds if EMBED_COMPONENT.get(e["id"]) in ("baseline", "surfaces")]
        self.assertEqual(len(bs_embeds), 40)

        _, packed_files = _decoded_zip()
        for entry in bs_embeds:
            if entry["id"] == "roadmap":
                continue
            src_text = (REPO / entry["source"]).read_text(encoding="utf-8")
            self.assertEqual(
                citation_re.findall(src_text),
                [],
                f"Source {entry['source']} ({entry['id']}) matched _CITATION",
            )
            packed_text = packed_files[f"payload/files/{entry['id']}"].decode("utf-8")
            self.assertEqual(
                citation_re.findall(packed_text),
                [],
                f"Packed bootstrap.sh embed {entry['id']} matched _CITATION",
            )

        po_packed = packed_files["payload/files/agent-product-owner"].decode("utf-8")
        agents_packed = packed_files["payload/files/agents-md"].decode("utf-8")
        readme_packed = packed_files["payload/files/readme"].decode("utf-8")
        self.assertIn("00-ROADMAP.md (when present)", po_packed)
        self.assertIn("00-ROADMAP.md` (when present)", agents_packed)
        self.assertIn("(docs/plans/README.md)", readme_packed)
        self.assertIn("(`00-ROADMAP.md` when present)", readme_packed)


if __name__ == "__main__":
    unittest.main()
