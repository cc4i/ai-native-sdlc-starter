"""
Diff parser and line anchor calculator for GitHub Pull Request inline reviews.
"""

import re
from typing import Dict, List, Optional, Set, Tuple

from ai_sdlc.models.review import Finding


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


def _parse_diff_git_line(line: str) -> Tuple[Optional[str], Optional[str]]:
    """Extract normalized (a_path, b_path) from a 'diff --git ...' header line."""
    rest = line[len("diff --git ") :].strip()
    if not rest:
        return None, None

    tokens: List[str] = []
    i = 0
    n = len(rest)
    while i < n and len(tokens) < 2:
        while i < n and rest[i].isspace():
            i += 1
        if i >= n:
            break
        if rest[i] == '"':
            i += 1
            buf: List[str] = []
            while i < n:
                ch = rest[i]
                if ch == "\\" and i + 1 < n:
                    buf.append(rest[i : i + 2])
                    i += 2
                    continue
                if ch == '"':
                    i += 1
                    break
                buf.append(ch)
                i += 1
            tokens.append(_unescape_git_path("".join(buf)))
        else:
            if len(tokens) == 0:
                same_match = re.match(r"^a/(.+)\s+b/\1$", rest[i:])
                if same_match:
                    rel = _normalize_diff_path(same_match.group(1))
                    return rel or None, rel or None
            start = i
            while i < n and not rest[i].isspace():
                i += 1
            tokens.append(rest[start:i])

    def _strip_side(tok: str, prefix: str) -> Optional[str]:
        if tok.startswith(prefix):
            tok = tok[len(prefix) :]
        norm = _normalize_diff_path(tok)
        return norm or None

    a_path = _strip_side(tokens[0], "a/") if len(tokens) >= 1 else None
    b_path = _strip_side(tokens[1], "b/") if len(tokens) >= 2 else None
    return a_path, b_path


def _parse_diff_endpoint(raw_endpoint: str, prefix: str) -> Optional[str]:
    """Parse a raw diff endpoint (quoted/unquoted a/... or b/... or /dev/null)."""
    tok = raw_endpoint.strip()
    if tok == "/dev/null":
        return None
    if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"':
        tok = _unescape_git_path(tok[1:-1])
    if tok.startswith(prefix):
        tok = tok[len(prefix) :]
    norm = _normalize_diff_path(tok)
    return norm or None


class DiffParser:
    """Parses unified git diffs and maps valid diff hunk lines for inline PR commenting."""

    def __init__(self, diff_text: str = ""):
        self.diff_text = diff_text
        self.file_hunks: Dict[str, Set[int]] = {}
        self.added_lines: Dict[str, Set[int]] = {}
        self.deleted_files: Set[str] = set()
        self.binary_files: Set[str] = set()
        if diff_text:
            self.parse(diff_text)

    def parse(self, diff_text: str) -> Dict[str, Set[int]]:
        """
        Parses unified diff output into mappings of hunk lines and added lines.
        `file_hunks` includes '+' and ' ' lines (for GitHub inline comment anchoring),
        while `added_lines` tracks strictly '+' added lines inside @@ hunks.
        """
        self.diff_text = diff_text
        self.file_hunks = {}
        self.added_lines = {}
        self.deleted_files = set()
        self.binary_files = set()

        current_file: Optional[str] = None
        current_new_line = 0
        in_hunk = False
        old_rem = 0
        new_rem = 0
        diff_a_path: Optional[str] = None
        diff_b_path: Optional[str] = None
        pending_old_file: Optional[str] = None

        old_file_re = re.compile(r'^---\s+(?:"a/(.*)"|a/(.*))$')
        dev_null_re = re.compile(r"^\+\+\+\s+/dev/null(?:\s|$)")
        file_header_re = re.compile(r'^\+\+\+\s+(?:"b/(.*)"|b/(.*))$')
        hunk_header_re = re.compile(r"^@@\s+-\d+(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@")
        binary_differ_re = re.compile(r"^Binary files (.+?) and (.+?) differ$")

        for line in diff_text.splitlines():
            if line.startswith("diff --git "):
                current_file = None
                current_new_line = 0
                in_hunk = False
                old_rem = 0
                new_rem = 0
                pending_old_file = None
                diff_a_path, diff_b_path = _parse_diff_git_line(line)
                continue

            if not in_hunk:
                if line.startswith("deleted file mode "):
                    deleted_target = pending_old_file or diff_a_path or diff_b_path
                    if deleted_target:
                        self.deleted_files.add(deleted_target)
                        self.file_hunks.pop(deleted_target, None)
                        self.added_lines.pop(deleted_target, None)
                    current_file = None
                    current_new_line = 0
                    continue

                if line == "GIT binary patch" or line.startswith("GIT binary patch "):
                    bin_target = current_file or diff_b_path or pending_old_file or diff_a_path
                    if bin_target:
                        self.binary_files.add(bin_target)
                        self.file_hunks.pop(bin_target, None)
                        self.added_lines.pop(bin_target, None)
                    current_file = None
                    current_new_line = 0
                    continue

                bin_match = binary_differ_re.match(line.rstrip())
                if bin_match:
                    left_raw, right_raw = bin_match.groups()
                    if right_raw.strip() == "/dev/null":
                        left_path = _parse_diff_endpoint(left_raw, "a/") or diff_a_path
                        if left_path:
                            self.deleted_files.add(left_path)
                            self.binary_files.add(left_path)
                            self.file_hunks.pop(left_path, None)
                            self.added_lines.pop(left_path, None)
                    else:
                        right_path = _parse_diff_endpoint(right_raw, "b/") or diff_b_path
                        if right_path:
                            self.binary_files.add(right_path)
                            self.file_hunks.pop(right_path, None)
                            self.added_lines.pop(right_path, None)
                    current_file = None
                    current_new_line = 0
                    continue

                header_body = line.split("\t", 1)[0].rstrip()
                old_match = old_file_re.match(header_body)
                if old_match:
                    quoted_old, unquoted_old = old_match.groups()
                    raw_old = (
                        _unescape_git_path(quoted_old)
                        if quoted_old is not None
                        else unquoted_old
                    )
                    pending_old_file = _normalize_diff_path(raw_old) or None
                    continue

                if dev_null_re.match(line):
                    deleted_target = pending_old_file or diff_a_path or diff_b_path
                    if deleted_target:
                        self.deleted_files.add(deleted_target)
                        self.file_hunks.pop(deleted_target, None)
                        self.added_lines.pop(deleted_target, None)
                    current_file = None
                    current_new_line = 0
                    continue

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
                        self.added_lines.setdefault(current_file, set())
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
                self.added_lines[current_file].add(current_new_line)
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

    def get_added_lines(self, file_path: str) -> Optional[Set[int]]:
        """Return strictly '+' added line numbers for a scannable file, or None if absent/deleted/binary."""
        matched = self.resolve_diff_path(file_path)
        if matched is None or matched in self.deleted_files or matched in self.binary_files:
            return None
        return set(self.added_lines.get(matched, set()))

    def changed_files(self) -> List[str]:
        """Return ordered diff paths that are neither deleted nor binary and have added lines."""
        return [
            path
            for path, lines in self.added_lines.items()
            if lines and path not in self.deleted_files and path not in self.binary_files
        ]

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
