"""Parity and behavior tests for the canonical YAML front-matter parser and stamp helper."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from scripts import agent_guard

REPO_ROOT = Path(__file__).resolve().parents[2]
PARSER_SCRIPTS = (
    REPO_ROOT / "scripts" / "agent_guard.py",
    REPO_ROOT / "scripts" / "check_docs_chain.py",
    REPO_ROOT / "scripts" / "generate_docs_index.py",
    REPO_ROOT / "scripts" / "agent_surfaces.py",
)
STAMP_SCRIPTS = (
    REPO_ROOT / "scripts" / "agent_guard.py",
    REPO_ROOT / "scripts" / "check_docs_chain.py",
)

# 16 canonical cases from spec §3.3.I
FRONT_MATTER_CASES: tuple[tuple[str, str, dict[str, str] | None, str], ...] = (
    (
        "crlf",
        "---\r\nstatus: draft\r\n---\r\n# Body\r\n",
        {"status": "draft"},
        "# Body\n",
    ),
    (
        "bare_cr",
        "---\rstatus: draft\r---\rBody",
        {"status": "draft"},
        "Body",
    ),
    (
        "bom",
        "\ufeff---\nstatus: approved\n---\nBody\n",
        {"status": "approved"},
        "Body\n",
    ),
    (
        "double_and_escaped_quotes",
        '---\nslug: "a:b #1"\nnote: "say \\"hi\\"\\\\ok"\n---\n',
        {"slug": "a:b #1", "note": 'say "hi"\\ok'},
        "",
    ),
    (
        "single_quotes_and_comment",
        "---\nstatus: 'draft' # note\n---\n",
        {"status": "draft"},
        "",
    ),
    (
        "single_quote_escaped_apostrophe",
        "---\nnote: 'it''s fine'\n---\n",
        {"note": "it's fine"},
        "",
    ),
    (
        "plain_comment_handling",
        "---\na: val # comment\nb: val\t# tab\nc: # start\n---\n",
        {"a": "val", "b": "val", "c": ""},
        "",
    ),
    (
        "mid_token_hash_csharp",
        "---\nlang: C# # dotnet\n---\n",
        {"lang": "C#"},
        "",
    ),
    (
        "unclosed_quotes",
        '---\nbad_dq: "draft\nbad_sq: \'draft\n---\n',
        {"bad_dq": '"draft', "bad_sq": "'draft"},
        "",
    ),
    (
        "trailing_text_after_quote",
        '---\nbad: "draft" extra\n---\n',
        {"bad": '"draft" extra'},
        "",
    ),
    (
        "missing_closing_delimiter",
        "---\nstatus: draft\n# no close\n",
        None,
        "---\nstatus: draft\n# no close\n",
    ),
    (
        "delimiter_lines_with_trailing_spaces",
        "---   \nstatus: draft\n---\t \nbody\n",
        {"status": "draft"},
        "body\n",
    ),
    (
        "nested_comment_and_invalid_key_lines",
        "---\n# comment\n  nested: x\n\tindented: y\n1bad: z\nbad key: q\nnocolon\n_ok-1: yes\n---\n",
        {"_ok-1": "yes"},
        "",
    ),
    (
        "duplicate_keys_last_wins",
        "---\nstatus: draft\nstatus: approved\n---\n",
        {"status": "approved"},
        "",
    ),
    (
        "empty_values",
        "---\na:\nb:   \n---\n",
        {"a": "", "b": ""},
        "",
    ),
    (
        "empty_text",
        "",
        None,
        "",
    ),
)
# Additional non-front-matter case covered alongside empty_text in §3.3.I
NO_FRONT_MATTER_TEXT = "# Heading\n---\nstatus: draft\n---\n"


def _extract_function_source(path: Path, func_name: str) -> str:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == func_name:
            segment = ast.get_source_segment(source, node)
            if segment is None:
                raise AssertionError(f"Could not extract source segment for {func_name} in {path}")
            return segment
    raise AssertionError(f"Function {func_name!r} not found in {path}")


class TestFrontMatterParity(unittest.TestCase):
    def test_behavior_table(self) -> None:
        for name, text, expected_fields, expected_body in FRONT_MATTER_CASES:
            with self.subTest(case=name):
                fields, body = agent_guard._split_front_matter(text)
                self.assertEqual(fields, expected_fields)
                self.assertEqual(body, expected_body)
        with self.subTest(case="text_without_front_matter"):
            fields, body = agent_guard._split_front_matter(NO_FRONT_MATTER_TEXT)
            self.assertIsNone(fields)
            self.assertEqual(body, NO_FRONT_MATTER_TEXT)

    def test_copies_are_byte_identical(self) -> None:
        for fn_name in ("_front_matter_value", "_split_front_matter"):
            segments = {
                str(path.relative_to(REPO_ROOT)): _extract_function_source(path, fn_name)
                for path in PARSER_SCRIPTS
            }
            baseline_path, baseline_src = next(iter(segments.items()))
            for rel, src in segments.items():
                with self.subTest(func=fn_name, script=rel):
                    self.assertEqual(
                        src,
                        baseline_src,
                        f"{fn_name} in {rel} differs from {baseline_path}",
                    )

    def test_approval_stamp_helper_identical(self) -> None:
        segments = {
            str(path.relative_to(REPO_ROOT)): _extract_function_source(
                path, "_approval_stamp_problems"
            )
            for path in STAMP_SCRIPTS
        }
        baseline_path, baseline_src = next(iter(segments.items()))
        for rel, src in segments.items():
            with self.subTest(script=rel):
                self.assertEqual(
                    src,
                    baseline_src,
                    f"_approval_stamp_problems in {rel} differs from {baseline_path}",
                )


if __name__ == "__main__":
    unittest.main()
