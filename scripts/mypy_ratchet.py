#!/usr/bin/env python3
"""Monotonic mypy error ratchet: fail on new errors while tolerating a shrinking baseline.

Keys strictly on `file\terror-code` counts (dropping line numbers and message
text so warm-vs-cold mypy cache phrasing differences never cause false failures).

Usage:
    uv run mypy . | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json
    uv run mypy . | python3 scripts/mypy_ratchet.py --baseline mypy-baseline.json --update

Exit codes: 0 clean, 1 new errors, 2 bad invocation.
"""

from __future__ import annotations

import argparse
import collections
import json
import pathlib
import re
import sys
from collections.abc import Iterable

_ERROR = re.compile(
    r"^(?P<file>[^:]+):(?P<line>\d+):(?:\d+:)? error: (?P<message>.*?)\s+\[(?P<code>[a-z-]+)\]\s*$"
)


def parse(stream: Iterable[str]) -> collections.Counter[str]:
    found: collections.Counter[str] = collections.Counter()
    for raw in stream:
        match = _ERROR.match(raw.rstrip("\n"))
        if match is None:
            continue
        file_path = match["file"].replace("\\", "/")
        found[f"{file_path}\t{match['code']}"] += 1
    return found


def load(path: pathlib.Path) -> collections.Counter[str]:
    if not path.exists():
        return collections.Counter()
    return collections.Counter(json.loads(path.read_text(encoding="utf-8")))


def save(path: pathlib.Path, counts: collections.Counter[str]) -> None:
    path.write_text(json.dumps(dict(sorted(counts.items())), indent=2) + "\n", encoding="utf-8")


def describe(signature: str) -> str:
    file_path, code = signature.split("\t", 1)
    return f"  {file_path}  [{code}]"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monotonic mypy error ratchet.")
    parser.add_argument("--baseline", required=True, type=pathlib.Path)
    parser.add_argument(
        "--update",
        action="store_true",
        help="Write the observed errors as the new sorted baseline",
    )
    args = parser.parse_args(argv)

    current = parse(sys.stdin)
    if args.update:
        save(args.baseline, current)
        print(f"mypy-ratchet: baseline written to {args.baseline} ({sum(current.values())} errors)")
        return 0

    baseline = load(args.baseline)
    new_errors: list[tuple[str, int]] = []
    for signature, count in sorted(current.items()):
        allowed = baseline.get(signature, 0)
        if count > allowed:
            new_errors.append((signature, count - allowed))

    fixed = sum(
        max(0, allowed - current.get(signature, 0)) for signature, allowed in baseline.items()
    )

    if new_errors:
        introduced = sum(n for _, n in new_errors)
        print(f"mypy-ratchet: {introduced} new error(s) not in {args.baseline}:\n")
        for signature, n in new_errors:
            print(describe(signature) + (f"  (x{n})" if n > 1 else ""))
        print(
            "\nFix them, or run with --update and commit the baseline diff if explicitly waived."
        )
        return 1

    print(
        f"mypy-ratchet: no new errors "
        f"({sum(current.values())} known, {sum(baseline.values())} allowed)"
    )
    if fixed:
        print(
            f"mypy-ratchet: {fixed} baselined error(s) fixed. Run with --update to tighten baseline."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
