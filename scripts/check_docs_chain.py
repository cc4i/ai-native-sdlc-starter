#!/usr/bin/env python3
"""Enforce YAML front-matter SDLC artifact chain integrity and citation validity.

Pure Python 3.14 stdlib so CI can run this before package installation.
Legacy numbered artifacts (`000-*.md` through `999-*.md`) without YAML front
matter are grandfathered cleanly; all dated `YYYY-MM-DD-*.md` artifacts (and
any file carrying YAML front matter) are enforced strictly.

Checks:
1. Shape: `slug`, `kind` (matching directory), valid `status` per kind state
   machine, `parent` on plans (resolving spec or explicit `none`), and
   `shipped:` on `shipped` plans.
2. Slug consistency: intent cannot remain `proposed`/`rejected` once a spec or
   plan shares its slug; `in-progress`/`shipped` plan cannot point at a `draft`
   spec; plan `parent` must be a spec artifact carrying the same slug.
3. Shipped commit reachability: `shipped:` must be a hex commit SHA present in
   git and reachable from `HEAD` (gracefully degraded on shallow clones).
4. Repo-wide citations: every `docs/{intent,specs,plans}/<dated>.md` reference
   in tracked files must exist on disk.
5. Bidirectional plan checkboxes: `shipped` plans may not have unticked `- [ ]`
   boxes; non-shipped plans with `- [x]` boxes and zero `- [ ]` boxes fail.

Exit codes: 0 clean, 1 violations found.
"""

from __future__ import annotations

import argparse
import dataclasses
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent

STATES: dict[str, set[str]] = {
    "intent": {"proposed", "accepted", "superseded", "rejected"},
    "spec": {"draft", "approved", "superseded"},
    "plan": {"draft", "approved", "in-progress", "shipped", "abandoned"},
    "report": {"final"},
}

KIND_OF_DIR: dict[str, str] = {
    "intent": "intent",
    "specs": "spec",
    "plans": "plan",
    "reports": "report",
}

DECIDED_INTENT = frozenset({"accepted", "superseded"})
STARTED_PLAN = frozenset({"in-progress", "shipped"})

_LEGACY_NUMBERED = re.compile(r"^[0-9]{3}-.*\.md$")
_CITATION = re.compile(r"docs/(?:specs|plans|intent)/\d{4}-\d{2}-\d{2}-[0-9A-Za-z._-]*\.md")
_SHA = re.compile(r"[0-9a-f]{7,40}")
_OPEN_BOX = re.compile(r"^\s*[-*]\s\[ \]", re.MULTILINE)
_DONE_BOX = re.compile(r"^\s*[-*]\s\[[xX]\]", re.MULTILINE)
_SKIP_FILENAMES = frozenset({"README.md", "00-ROADMAP.md"})


@dataclasses.dataclass(frozen=True)
class Artifact:
    rel: str
    name: str
    kind: str
    slug: str | None
    status: str | None
    parent: str | None
    shipped: str | None


def read_front_matter(path: pathlib.Path) -> dict[str, str] | None:
    """Parse leading flat YAML `---` front matter without external dependencies."""
    text = path.read_text(encoding="utf-8", errors="ignore")
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 4)
    if end == -1:
        return None
    fields: dict[str, str] = {}
    for line in text[4:end].split("\n"):
        if ":" in line:
            key, _, value = line.partition(":")
            fields[key.strip()] = value.split("#")[0].strip()
    return fields


def read_artifacts(docs: pathlib.Path, repo: pathlib.Path, problems: list[str]) -> list[Artifact]:
    artifacts: list[Artifact] = []
    for directory, kind in KIND_OF_DIR.items():
        folder = docs / directory
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            if path.name in _SKIP_FILENAMES:
                continue
            rel = path.relative_to(repo).as_posix()
            fields = read_front_matter(path)
            if fields is None:
                if _LEGACY_NUMBERED.match(path.name):
                    continue
                problems.append(f"{rel}: no YAML front matter block")
                artifacts.append(Artifact(rel, path.name, kind, None, None, None, None))
                continue
            for required in ("slug", "kind", "status"):
                if not fields.get(required):
                    problems.append(f"{rel}: front matter is missing `{required}`")
            if fields.get("kind") not in (None, "", kind):
                problems.append(
                    f"{rel}: kind is `{fields['kind']}` but it sits in docs/{directory}/"
                )
            status = fields.get("status")
            if status and status not in STATES[kind]:
                allowed = ", ".join(sorted(STATES[kind]))
                problems.append(f"{rel}: status `{status}` is not one of: {allowed}")

            parent = fields.get("parent")
            if kind == "plan":
                if not parent:
                    problems.append(
                        f"{rel}: a plan must declare `parent` (a spec path, or `none`)"
                    )
                elif parent != "none" and not (repo / parent).exists():
                    problems.append(f"{rel}: parent `{parent}` does not resolve")
                if status == "shipped" and not fields.get("shipped"):
                    problems.append(
                        f"{rel}: status is shipped but there is no `shipped:` commit SHA"
                    )
            artifacts.append(
                Artifact(
                    rel=rel,
                    name=path.name,
                    kind=kind,
                    slug=fields.get("slug") or None,
                    status=status or None,
                    parent=parent or None,
                    shipped=fields.get("shipped") or None,
                )
            )
    return artifacts


def check_slug_consistency(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    by_slug: dict[str, list[Artifact]] = {}
    for artifact in artifacts:
        if artifact.slug:
            by_slug.setdefault(artifact.slug, []).append(artifact)
    by_rel = {artifact.rel: artifact for artifact in artifacts}
    checked = 0

    for slug, group in sorted(by_slug.items()):
        intent = next((a for a in group if a.kind == "intent"), None)
        specs = [a for a in group if a.kind == "spec"]
        plans = [a for a in group if a.kind == "plan"]
        downstream = specs + plans

        if intent is not None and intent.status is not None and downstream:
            checked += 1
            if intent.status not in DECIDED_INTENT:
                names = ", ".join(sorted(d.name for d in downstream))
                verdict = (
                    "was rejected, but"
                    if intent.status == "rejected"
                    else f"is still `{intent.status}`, but"
                )
                problems.append(
                    f"{intent.rel}: {verdict} {names} already exists for slug `{slug}`"
                )

        specs_by_rel = {s.rel: s for s in specs}
        for plan in (p for p in plans if p.status in STARTED_PLAN):
            spec = specs_by_rel.get(str(plan.parent))
            if spec is not None and spec.status == "draft":
                checked += 1
                problems.append(
                    f"{plan.rel}: is `{plan.status}` while its spec {spec.name} is still `draft`"
                )

    for plan in artifacts:
        if plan.kind != "plan" or plan.parent in (None, "none"):
            continue
        target = by_rel.get(str(plan.parent))
        if target is None:
            if (repo / str(plan.parent)).exists():
                checked += 1
                problems.append(
                    f"{plan.rel}: parent `{plan.parent}` exists but is not an artifact"
                )
            continue
        checked += 1
        if target.kind != "spec":
            problems.append(
                f"{plan.rel}: parent `{plan.parent}` is a {target.kind}, not a spec"
            )
        elif target.slug != plan.slug:
            problems.append(
                f"{plan.rel}: parent `{plan.parent}` carries slug `{target.slug}`, "
                f"not `{plan.slug}`"
            )
    return checked


def _git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=repo)


def check_shipped_commits(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    stamped = [a for a in artifacts if a.kind == "plan" and a.shipped]
    if not stamped:
        return 0
    if _git(repo, "rev-parse", "--git-dir").returncode != 0:
        print(f"docs-chain: not a git checkout; {len(stamped)} shipped commit(s) unverified")
        return 0
    if _git(repo, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        print(f"docs-chain: shallow clone; {len(stamped)} shipped commit(s) unverified")
        return 0
    if _git(repo, "rev-parse", "--verify", "HEAD").returncode != 0:
        print(f"docs-chain: no commits yet; {len(stamped)} shipped commit(s) unverified")
        return 0

    verdicts: dict[str, str | None] = {}
    for sha in sorted({str(a.shipped) for a in stamped}):
        if not _SHA.fullmatch(sha):
            verdicts[sha] = "is not a commit SHA (branches, tags, or HEAD move)"
        elif _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            verdicts[sha] = "is not a commit in this repository"
        elif _git(repo, "merge-base", "--is-ancestor", sha, "HEAD").returncode != 0:
            verdicts[sha] = "is a commit, but is not reachable from HEAD"
        else:
            verdicts[sha] = None

    for plan in stamped:
        why = verdicts[str(plan.shipped)]
        if why is not None:
            problems.append(f"{plan.rel}: shipped `{plan.shipped}` {why}")
    return len(stamped)


def check_citations(repo: pathlib.Path, problems: list[str]) -> int:
    ls = _git(repo, "ls-files", "-z")
    if ls.returncode != 0:
        return 0
    checked = 0
    for name in ls.stdout.split("\0"):
        if not name:
            continue
        path = repo / name
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for match in sorted(set(_CITATION.findall(text))):
            checked += 1
            if not (repo / match).exists():
                problems.append(f"{name}: cites `{match}`, which does not exist")
    return checked


def check_plan_checkboxes(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status != "shipped":
            continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        open_boxes = _OPEN_BOX.findall(text)
        if open_boxes:
            problems.append(
                f"{art.rel}: shipped with {len(open_boxes)} unticked task box(es). "
                "Tick completed items or rewrite dropped tasks as `- [x] Task - DROPPED: <reason>`."
            )
    return checked


def check_finished_plans_are_stamped(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status in ("shipped", "abandoned", None):
            continue
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        if _DONE_BOX.search(text) and not _OPEN_BOX.search(text):
            checked += 1
            problems.append(
                f"{art.rel}: every task is ticked but status is {art.status!r}. "
                "Stamp `status: shipped` with `shipped: <sha>` or untick incomplete tasks."
            )
    return checked


def check_plans_account_for_feature_map(
    artifacts: list[Artifact], repo: pathlib.Path, problems: list[str]
) -> int:
    """When docs/FEATURE-MAP.md exists, shipped plans must explicitly account for it."""
    feature_map_rel = "docs/FEATURE-MAP.md"
    if not (repo / feature_map_rel).is_file():
        return 0
    checked = 0
    for art in artifacts:
        if art.kind != "plan" or art.status != "shipped":
            continue
        checked += 1
        text = (repo / art.rel).read_text(encoding="utf-8", errors="ignore")
        if feature_map_rel not in text:
            problems.append(
                f"{art.rel}: shipped without accounting for `{feature_map_rel}`. "
                "Add a task line naming it (ticked, or `- [x] Update docs/FEATURE-MAP.md - DROPPED: <reason>`)."
            )
    return checked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify SDLC docs chain integrity.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    docs = repo / "docs"
    problems: list[str] = []

    artifacts = read_artifacts(docs, repo, problems)
    rules = check_slug_consistency(artifacts, repo, problems)
    commits = check_shipped_commits(artifacts, repo, problems)
    citations = check_citations(repo, problems)
    boxes = check_plan_checkboxes(artifacts, repo, problems)
    check_finished_plans_are_stamped(artifacts, repo, problems)
    mapped = check_plans_account_for_feature_map(artifacts, repo, problems)

    if problems:
        print(f"docs-chain: {len(problems)} problem(s)\n")
        for problem in problems:
            print(f"  {problem}")
        return 1

    print(
        f"docs-chain: {len(artifacts)} YAML artifacts, {citations} citations, "
        f"{commits} shipped commits, {boxes} shipped plans, {mapped} feature-map checks, "
        f"{rules} cross-artifact rules, all consistent"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
