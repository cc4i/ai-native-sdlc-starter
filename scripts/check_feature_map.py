#!/usr/bin/env python3
"""Config-driven feature surface gate against `docs/FEATURE-MAP.md`.

Reads triggers from `sdlc-surface.json` (pure Python 3.14 stdlib):
1. `registry_triggers`: any modification fires.
2. `surface_dir_triggers`: adding or deleting a non-test file fires.
3. Waiver: a commit trailer `Feature-map: none - <reason>` parsed via Git's
   native `%(trailers:...)` format passes and records why in git history.

Exit codes:
  0  clean or waived
  1  this branch changed feature surface without updating the map (blocks gh pr create)
  3  the feature map itself is missing, unstamped, or has an invalid commit stamp (CI-only)
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import pathlib
import re
import subprocess
import sys


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
BASE_CANDIDATES = ("origin/main", "main")

_NOT_SURFACE = re.compile(
    r"""
      (^|/)(tests?|__tests__|__pycache__)/
    | (^|/)test_[^/]+\.py$
    | \.(test|spec)\.(ts|tsx|js|jsx)$
    | (^|/)conftest\.py$
    | (^|/)__init__\.py$
    """,
    re.X,
)
_WAIVER_VALUE = re.compile(r"^(?:none|n/a)[ \t]*-[ \t]*(\S.*)$", re.IGNORECASE | re.DOTALL)
_WAIVER_BARE = re.compile(r"^(?:none|n/a)[ \t]*-?[ \t]*$", re.IGNORECASE)
_STAMP = re.compile(r"Verified against `([0-9a-f]{7,40})` \((\d{4}-\d{2}-\d{2})\)")


@dataclasses.dataclass(frozen=True)
class Trigger:
    path: str
    section: str
    registry: bool

    def matches(self, rel_path: str) -> bool:
        return rel_path.startswith(self.path) if self.path.endswith("/") else rel_path == self.path


def load_surface_config(repo: pathlib.Path) -> tuple[str, list[Trigger]]:
    cfg_path = repo / ".sdlc" / "surface.json"
    if not cfg_path.is_file():
        cfg_path = repo / "sdlc-surface.json"
    if not cfg_path.is_file():
        return "docs/FEATURE-MAP.md", []
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    map_path = str(data.get("map_path") or "docs/FEATURE-MAP.md")
    triggers: list[Trigger] = []
    for item in data.get("registry_triggers") or []:
        triggers.append(Trigger(str(item["path"]), str(item["section"]), True))
    for item in data.get("surface_dir_triggers") or []:
        triggers.append(Trigger(str(item["path"]), str(item["section"]), False))
    return map_path, triggers


def git(*args: str, repo: pathlib.Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=repo)


def resolve_base(repo: pathlib.Path, explicit: str | None) -> str | None:
    candidates = (explicit,) if explicit else BASE_CANDIDATES
    for ref in candidates:
        if (
            ref
            and git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", repo=repo).returncode
            == 0
        ):
            return ref
    return None


def changed_files(repo: pathlib.Path, rev_range: str | None) -> dict[str, str]:
    out: dict[str, str] = {}

    def record(path: str, status: str) -> None:
        if out.get(path) in ("A", "D") and status == "M":
            return
        out[path] = status

    if rev_range:
        fields = git("diff", "--name-status", "-z", rev_range, repo=repo).stdout.split("\0")
        i = 0
        while i < len(fields):
            code = fields[i]
            if not code:
                i += 1
                continue
            if code[0] == "R" and i + 2 < len(fields):
                record(fields[i + 1], "D")
                record(fields[i + 2], "A")
                i += 3
            elif i + 1 < len(fields):
                record(fields[i + 1], code[0])
                i += 2
            else:
                break

    entries = git("status", "--porcelain", "-z", repo=repo).stdout.split("\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        if len(entry) < 4:
            i += 1
            continue
        code, path = entry[:2], entry[3:]
        if code[0] == "R" and i + 1 < len(entries):
            record(path, "A")
            record(entries[i + 1], "D")
            i += 2
            continue
        letter = code.strip()[0]
        record(path, "A" if letter == "?" else letter)
        i += 1
    return out


def fired(changed: dict[str, str], triggers: list[Trigger]) -> list[tuple[str, Trigger, str]]:
    hits: list[tuple[str, Trigger, str]] = []
    for path, status in sorted(changed.items()):
        if _NOT_SURFACE.search(path):
            continue
        for trigger in triggers:
            if not trigger.matches(path):
                continue
            if trigger.registry or status in ("A", "D"):
                hits.append((path, trigger, status))
    return hits


def waiver(repo: pathlib.Path, rev_range: str | None) -> tuple[str | None, bool]:
    if not rev_range:
        return None, False
    raw = git(
        "log",
        "--format=%(trailers:key=Feature-map,valueonly,separator=%x00)%x00",
        rev_range,
        repo=repo,
    ).stdout
    attempted = False
    for value in (v.strip() for v in raw.split("\0")):
        if not value:
            continue
        found = _WAIVER_VALUE.match(value)
        if found:
            return " ".join(found.group(1).split()), True
        if _WAIVER_BARE.match(value):
            attempted = True
    return None, attempted


def exists_case_exactly(repo: pathlib.Path, rel: str) -> bool:
    path = repo / rel
    parent = path.parent
    if not parent.is_dir():
        return False
    return path.name in {child.name for child in parent.iterdir()}


def check_stamp(repo: pathlib.Path, map_rel: str, problems: list[str]) -> str:
    path = repo / map_rel
    if not exists_case_exactly(repo, map_rel):
        problems.append(f"{map_rel} does not exist (with exact casing).")
        return ""
    found = _STAMP.search(path.read_text(encoding="utf-8"))
    if not found:
        problems.append(
            f"{map_rel} has no `Verified against `<sha>` (<date>)` stamp line in its header."
        )
        return ""
    sha, date = found.group(1), found.group(2)
    if git("rev-parse", "--is-shallow-repository", repo=repo).stdout.strip() == "true":
        return f"stamped {sha} ({date}), unverified in shallow clone"
    if git("rev-parse", "--verify", "HEAD", repo=repo).returncode != 0:
        return f"stamped {sha} ({date}), unverified before initial commit"
    if git("cat-file", "-e", f"{sha}^{{commit}}", repo=repo).returncode != 0:
        problems.append(f"{map_rel}: stamped `{sha}`, which is not a commit in this repository")
        return ""
    if git("merge-base", "--is-ancestor", sha, "HEAD", repo=repo).returncode != 0:
        problems.append(f"{map_rel}: stamped `{sha}`, which is not reachable from HEAD")
        return ""
    behind = git("rev-list", "--count", f"{sha}..HEAD", repo=repo).stdout.strip() or "0"
    return f"stamped {sha} ({date}), {behind} commits behind HEAD"


def _report(map_rel: str, map_problems: list[str], gate_problems: list[str]) -> int:
    if gate_problems:
        print("check-feature-map: branch does not account for its surface changes\n")
        for problem in gate_problems + map_problems:
            print(problem)
        return 1
    if map_problems:
        print(f"check-feature-map: {map_rel} itself is not in a usable state\n")
        for problem in map_problems:
            print(problem)
        return 3
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify branch surface changes update FEATURE-MAP.")
    parser.add_argument("--base", help="Base ref (default: origin/main, main)")
    parser.add_argument("--range", dest="rev_range", help="Explicit A..B commit range")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    map_rel, triggers = load_surface_config(repo)
    map_problems: list[str] = []
    gate_problems: list[str] = []
    stamp = check_stamp(repo, map_rel, map_problems)

    rev_range = args.rev_range
    if rev_range is None:
        base = resolve_base(repo, args.base)
        merge_base = git("merge-base", base, "HEAD", repo=repo).stdout.strip() if base else ""
        head = git("rev-parse", "HEAD", repo=repo).stdout.strip()
        if merge_base and merge_base != head:
            rev_range = f"{merge_base}..HEAD"

    changed = changed_files(repo, rev_range)
    where = rev_range or "the working tree"
    hits = fired(changed, triggers)

    if not hits:
        print(
            f"check-feature-map: {len(changed)} file(s) changed in {where}, "
            f"none feature surface. {stamp}"
        )
        return _report(map_rel, map_problems, gate_problems)

    if map_rel in changed:
        print(
            f"check-feature-map: {len(hits)} feature-surface change(s) in {where}, "
            f"and {map_rel} was updated. {stamp}"
        )
        return _report(map_rel, map_problems, gate_problems)

    reason, attempted = waiver(repo, rev_range)
    if reason:
        print(f"check-feature-map: {len(hits)} feature-surface change(s), waived: {reason}")
        return _report(map_rel, map_problems, gate_problems)

    width = max(len(path) for path, _, _ in hits)
    lines = [f"{len(hits)} file(s) change feature surface, but {map_rel} is untouched.", ""]
    for path, trigger, status in hits:
        verb = {"A": "added", "D": "deleted", "M": "changed"}.get(status, status)
        lines.append(f"  {path:<{width}}  {verb:>7}  ->  map section {trigger.section}")
    lines += [
        "",
        f"Update {map_rel} in this branch or add a commit trailer with a reason:",
        "    Feature-map: none - <reason why user-facing surface did not change>",
    ]
    if attempted:
        lines.append(
            "A `Feature-map: none` trailer was found with no reason after the dash; add a reason."
        )
    gate_problems.append("\n".join(lines))
    return _report(map_rel, map_problems, gate_problems)


if __name__ == "__main__":
    sys.exit(main())
