"""
Diff parser and line anchor calculator for GitHub Pull Request inline reviews.
"""

import re
from typing import Dict, List, Optional, Set, Tuple

from src.models.review import Finding


def _normalize_diff_path(file_path: str) -> str:
    """Normalize a diff or finding path while preserving leading dots on dotfiles."""
    normalized = file_path.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.strip()


def _unescape_git_path(raw: str) -> str:
    """Decode git C-quoted path escapes (including octal UTF-8 byte escapes)."""
    out = bytearray()
    i = 0
    n = len(raw)
    escapes = {
        "a": 0x07,
        "b": 0x08,
        "f": 0x0C,
        "n": 0x0A,
        "r": 0x0D,
        "t": 0x09,
        "v": 0x0B,
        "\\": ord("\\"),
        '"': ord('"'),
    }
    while i < n:
        if raw[i] == "\\" and i + 1 < n:
            nxt = raw[i + 1]
            if nxt in escapes:
                out.append(escapes[nxt])
                i += 2
                continue
            if i + 3 < n and all(c in "01234567" for c in raw[i + 1 : i + 4]):
                out.append(int(raw[i + 1 : i + 4], 8))
                i += 4
                continue
        out.extend(raw[i].encode("utf-8"))
        i += 1
    return out.decode("utf-8", errors="replace")


class DiffParser:
    """Parses unified git diffs and maps valid diff hunk lines for inline PR commenting."""

    def __init__(self, diff_text: str = ""):
        self.diff_text = diff_text
        self.file_hunks: Dict[str, Set[int]] = {}
        if diff_text:
            self.parse(diff_text)

    def parse(self, diff_text: str) -> Dict[str, Set[int]]:
        """
        Parses unified diff output into a mapping of {file_path: set(valid_new_line_numbers)}.
        Only lines present in diff hunks (the 'RIGHT' side of a PR) can accept inline comments.
        """
        self.diff_text = diff_text
        self.file_hunks = {}

        current_file: Optional[str] = None
        current_new_line = 0
        in_hunk = False
        old_rem = 0
        new_rem = 0

        dev_null_re = re.compile(r"^\+\+\+\s+/dev/null(?:\s|$)")
        file_header_re = re.compile(r'^\+\+\+\s+(?:"b/(.*)"|b/(.*))$')
        hunk_header_re = re.compile(r"^@@\s+-\d+(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@")

        for line in diff_text.splitlines():
            if line.startswith("diff --git "):
                current_file = None
                current_new_line = 0
                in_hunk = False
                old_rem = 0
                new_rem = 0
                continue

            if not in_hunk:
                if dev_null_re.match(line):
                    current_file = None
                    current_new_line = 0
                    continue

                header_body = line.split("\t", 1)[0].rstrip()
                file_match = file_header_re.match(header_body)
                if file_match:
                    quoted_path, unquoted_path = file_match.group(1), file_match.group(2)
                    raw_path = (
                        _unescape_git_path(quoted_path)
                        if quoted_path is not None
                        else unquoted_path
                    )
                    normalized_file = _normalize_diff_path(raw_path)
                    if normalized_file:
                        current_file = normalized_file
                        self.file_hunks.setdefault(current_file, set())
                    else:
                        current_file = None
                        current_new_line = 0
                    continue

                if line.startswith("+++ "):
                    current_file = None
                    current_new_line = 0
                    continue

            if not current_file:
                continue

            hunk_match = hunk_header_re.match(line)
            if hunk_match:
                old_len_str, new_start_str, new_len_str = hunk_match.groups()
                current_new_line = int(new_start_str)
                old_rem = int(old_len_str) if old_len_str is not None else 1
                new_rem = int(new_len_str) if new_len_str is not None else 1
                in_hunk = old_rem > 0 or new_rem > 0
                continue

            if not in_hunk:
                continue

            if line.startswith("+"):
                self.file_hunks[current_file].add(current_new_line)
                current_new_line += 1
                new_rem -= 1
            elif line.startswith(" "):
                self.file_hunks[current_file].add(current_new_line)
                current_new_line += 1
                old_rem -= 1
                new_rem -= 1
            elif line.startswith("-"):
                old_rem -= 1

            if old_rem <= 0 and new_rem <= 0:
                in_hunk = False

        return self.file_hunks

    def resolve_diff_path(self, file_path: str) -> Optional[str]:
        """Resolve a finding path to a unique repo-relative diff path."""
        norm = _normalize_diff_path(file_path)
        if not norm:
            return None
        if norm in self.file_hunks:
            return norm
        matches = [
            path
            for path in self.file_hunks
            if norm.endswith("/" + path) or path.endswith("/" + norm)
        ]
        if len(matches) == 1:
            return matches[0]
        return None

    def is_line_in_diff(self, file_path: str, line_number: int) -> bool:
        """Returns True if the line number is part of an active diff hunk for the file."""
        matched = self.resolve_diff_path(file_path)
        return matched is not None and line_number in self.file_hunks[matched]

    def partition_findings(self, findings: List[Finding]) -> Tuple[List[Finding], List[Finding]]:
        """
        Partitions findings into:
        1. inline_findings: findings that safely anchor to lines inside the diff hunk.
        2. summary_findings: file-level findings or findings outside the active diff hunks.
        """
        inline: List[Finding] = []
        summary: List[Finding] = []

        for finding in findings:
            if (
                finding.line_number is not None
                and finding.line_number > 0
                and self.is_line_in_diff(finding.file_path, finding.line_number)
            ):
                inline.append(finding)
            else:
                summary.append(finding)

        return inline, summary
