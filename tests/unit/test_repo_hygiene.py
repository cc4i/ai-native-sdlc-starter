"""TDD tests for starter hygiene metadata and `.editorconfig` (spec §3.3.F)."""

from __future__ import annotations

import unittest
from pathlib import Path

from scripts.agent_surfaces import LEGACY_TOKENS

REPO_ROOT = Path(__file__).resolve().parents[2]


def _parse_editorconfig_sections(text: str) -> dict[str, dict[str, str]]:
    """Parse INI-style `.editorconfig` into `{section_header: {key: value}}`."""
    sections: dict[str, dict[str, str]] = {}
    current: str = ""
    sections[current] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1].strip()
            sections.setdefault(current, {})
            continue
        key, sep, val = line.partition("=")
        if sep:
            sections.setdefault(current, {})[key.strip().lower()] = val.strip().lower()
    return sections


class TestRepositoryHygiene(unittest.TestCase):
    def test_license_is_mit_for_antigravity_team(self) -> None:
        path = REPO_ROOT / "LICENSE"
        self.assertTrue(path.is_file(), "LICENSE must exist at repo root")
        text = path.read_text(encoding="utf-8")
        self.assertIn("MIT License", text)
        self.assertIn("Copyright (c) 2026 Antigravity Team", text)
        self.assertIn("Permission is hereby granted, free of charge", text)
        self.assertIn('THE SOFTWARE IS PROVIDED "AS IS"', text)

    def test_security_md_policy_sla_and_boundaries(self) -> None:
        path = REPO_ROOT / "SECURITY.md"
        self.assertTrue(path.is_file(), "SECURITY.md must exist at repo root")
        text = path.read_text(encoding="utf-8")
        lower = text.lower()
        self.assertIn("sdlc@antigravity.ai", text)
        self.assertIn("72", lower)
        self.assertIn("supported", lower)
        self.assertIn("main", lower)
        self.assertTrue(
            "secret" in lower and ("boundary" in lower or "boundaries" in lower or "scope" in lower),
            "SECURITY.md must document secret-scanning and SDLC guardrail boundaries",
        )
        self.assertTrue(
            "do not" in lower or "privately" in lower or "advisories" in lower,
            "SECURITY.md must state private disclosure expectations",
        )
        for forbidden in ("/Users/", "/home/", "C:\\Users\\"):
            self.assertNotIn(forbidden, text)

    def test_codeowners_defines_default_routes_and_fork_comment(self) -> None:
        path = REPO_ROOT / ".github" / "CODEOWNERS"
        self.assertTrue(path.is_file(), ".github/CODEOWNERS must exist")
        text = path.read_text(encoding="utf-8")
        comments = "\n".join(line for line in text.splitlines() if line.lstrip().startswith("#"))
        self.assertIn("fork", comments.lower())
        self.assertRegex(text, r"(?m)^\*\s+@antigravity-ai/maintainers\s*$")
        for route in (
            "/.github/workflows/",
            "/scripts/",
            "/AGENTS.md",
            "/REVIEW.md",
            "/docs/templates/",
        ):
            self.assertIn(route, text)

    def test_editorconfig_enforces_cross_editor_formatting_rules(self) -> None:
        path = REPO_ROOT / ".editorconfig"
        self.assertTrue(path.is_file(), ".editorconfig must exist at repo root")
        text = path.read_text(encoding="utf-8")
        sections = _parse_editorconfig_sections(text)

        self.assertEqual(sections.get("", {}).get("root"), "true")

        wildcard = sections.get("*", {})
        self.assertEqual(wildcard.get("charset"), "utf-8")
        self.assertEqual(wildcard.get("end_of_line"), "lf")
        self.assertEqual(wildcard.get("insert_final_newline"), "true")
        self.assertEqual(wildcard.get("trim_trailing_whitespace"), "true")
        self.assertEqual(wildcard.get("indent_style"), "space")
        self.assertEqual(wildcard.get("indent_size"), "4")

        two_space_section = next(
            (
                props
                for header, props in sections.items()
                if all(ext in header for ext in ("yml", "yaml", "json", "ts", "js"))
            ),
            None,
        )
        self.assertIsNotNone(two_space_section, "Missing 2-space section for JS/TS/YAML/JSON")
        assert two_space_section is not None
        self.assertEqual(two_space_section.get("indent_style"), "space")
        self.assertEqual(two_space_section.get("indent_size"), "2")

        makefile_tab = any(
            "makefile" in header.lower() and props.get("indent_style") == "tab"
            for header, props in sections.items()
        )
        go_tab = any(
            "*.go" in header.lower() and props.get("indent_style") == "tab"
            for header, props in sections.items()
        )
        self.assertTrue(makefile_tab, "Makefile must use indent_style = tab")
        self.assertTrue(go_tab, "*.go must use indent_style = tab")

        md_section = next(
            (props for header, props in sections.items() if "*.md" in header.lower()),
            None,
        )
        self.assertIsNotNone(md_section, "Missing *.md section in .editorconfig")
        assert md_section is not None
        self.assertEqual(md_section.get("trim_trailing_whitespace"), "false")

    def test_hygiene_files_contain_no_legacy_tokens(self) -> None:
        for rel in ("LICENSE", "SECURITY.md", ".github/CODEOWNERS", ".editorconfig"):
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), f"{rel} must exist")
            text = path.read_text(encoding="utf-8")
            for tok in LEGACY_TOKENS:
                self.assertNotIn(tok, text, f"{rel} contains legacy token {tok!r}")


if __name__ == "__main__":
    unittest.main()
