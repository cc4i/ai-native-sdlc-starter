#!/usr/bin/env python3
"""Opt-in static live-suite coverage audit template.

Scans backend route decorators (FastAPI/Flask/Express) and optional frontend
`data-testid` anchors and verifies every declared route/anchor appears in at
least one live/E2E test file under `--live-tests-dir`.

Pure Python 3.14 stdlib. Exit 0 if 100% covered, 1 if gaps exist.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

_PY_ROUTE_RE = re.compile(
    r"@\w+\.(?:get|post|put|patch|delete|route)\(\s*['\"](/[^'\"]*)['\"]"
)
_TS_ROUTE_RE = re.compile(
    r"\b(?:app|router)\.(?:get|post|put|patch|delete)\(\s*['\"](/[^'\"]*)['\"]"
)
_TESTID_RE = re.compile(r"data-testid\s*=\s*['\"]([a-zA-Z0-9_.:-]+)['\"]")


def collect_routes(routes_dir: pathlib.Path) -> set[str]:
    routes: set[str] = set()
    if not routes_dir.is_dir():
        return routes
    for path in sorted(routes_dir.rglob("*")):
        if not path.is_file() or path.suffix not in {".py", ".ts", ".tsx", ".js", ".jsx"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        pattern = _PY_ROUTE_RE if path.suffix == ".py" else _TS_ROUTE_RE
        routes.update(pattern.findall(text))
    return routes


def collect_testids(ui_dir: pathlib.Path | None) -> set[str]:
    testids: set[str] = set()
    if ui_dir is None or not ui_dir.is_dir():
        return testids
    for path in sorted(ui_dir.rglob("*")):
        if not path.is_file() or path.suffix not in {".tsx", ".jsx", ".html", ".vue", ".svelte"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        testids.update(_TESTID_RE.findall(text))
    return testids


def read_live_corpus(live_dir: pathlib.Path) -> str:
    if not live_dir.is_dir():
        return ""
    chunks: list[str] = []
    for path in sorted(live_dir.rglob("*")):
        if path.is_file() and path.suffix in {".py", ".ts", ".tsx", ".js", ".jsx"}:
            chunks.append(path.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(chunks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit static backend route and UI data-testid coverage against live tests."
    )
    parser.add_argument("--routes-dir", required=True, help="Directory with backend route modules")
    parser.add_argument("--live-tests-dir", required=True, help="Directory with live/E2E test files")
    parser.add_argument("--ui-dir", default=None, help="Optional UI directory to scan data-testid")
    args = parser.parse_args(argv)

    routes = collect_routes(pathlib.Path(args.routes_dir))
    testids = collect_testids(pathlib.Path(args.ui_dir) if args.ui_dir else None)
    corpus = read_live_corpus(pathlib.Path(args.live_tests_dir))

    missing_routes = sorted(r for r in routes if r not in corpus)
    missing_testids = sorted(t for t in testids if t not in corpus)

    if missing_routes or missing_testids:
        print("audit-live-coverage: uncovered surface detected:", file=sys.stderr)
        for route in missing_routes:
            print(f"  - route not referenced in live tests: {route}", file=sys.stderr)
        for tid in missing_testids:
            print(f"  - data-testid not referenced in live tests: {tid}", file=sys.stderr)
        return 1

    print(
        f"audit-live-coverage: {len(routes)} route(s) and {len(testids)} data-testid anchor(s) covered."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
