#!/usr/bin/env python3
"""Generate `docs/INDEX.md` from YAML front matter across `docs/{intent,specs,plans,reports,reviews}`.

Never hand-edit `docs/INDEX.md`. CI runs `--check` and fails on drift.
Deliberately omits global aggregate counts inside the generated file so
parallel branches adding initiatives merge cleanly without line conflicts.

Usage:
    python3 scripts/generate_docs_index.py          # write docs/INDEX.md
    python3 scripts/generate_docs_index.py --check  # exit 1 if stale
"""

from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys
from typing import Any


def _resolve_repo_root(script_file: str | pathlib.Path) -> pathlib.Path:
    script_dir = pathlib.Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


REPO = _resolve_repo_root(__file__)
ORDER = {"intent": 0, "spec": 1, "plan": 2, "report": 3}
_SKIP_FILES = frozenset({"README.md", "00-ROADMAP.md"})


def _front_matter_value(rest: str) -> str:
    """Decode one flat YAML scalar: quoted (single or double) or plain with ` #` comments."""
    if rest[:1] in ("'", '"'):
        quote = rest[0]
        out: list[str] = []
        i = 1
        while i < len(rest):
            ch = rest[i]
            if quote == '"' and ch == "\\" and i + 1 < len(rest):
                out.append(rest[i + 1])
                i += 2
                continue
            if ch == quote:
                if quote == "'" and rest[i + 1 : i + 2] == "'":
                    out.append("'")
                    i += 2
                    continue
                tail = rest[i + 1 :].strip()
                if not tail or tail.startswith("#"):
                    return "".join(out)
                return rest
            out.append(ch)
            i += 1
        return rest
    for i, ch in enumerate(rest):
        if ch == "#" and (i == 0 or rest[i - 1] in " \t"):
            return rest[:i].rstrip()
    return rest


def _split_front_matter(text: str) -> tuple[dict[str, str] | None, str]:
    """Parse a leading flat YAML front matter block (stdlib only).

    CRLF/CR/BOM-safe and quote-aware. Kept byte-identical in agent_guard.py,
    check_docs_chain.py, generate_docs_index.py, and agent_surfaces.py
    (tests/unit/test_front_matter_parity.py). Returns (fields, body); fields is
    None when the text has no closed `---` block, and body is then the input text.
    """
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    if norm.startswith("\ufeff"):
        norm = norm[1:]
    lines = norm.split("\n")
    if lines[0].rstrip() != "---":
        return None, text
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        return None, text
    fields: dict[str, str] = {}
    for raw in lines[1:end]:
        if not raw.strip() or raw[0] in " \t" or raw.startswith("#"):
            continue
        key, sep, rest = raw.partition(":")
        key = key.strip()
        if (
            not sep
            or not key
            or not (key[0].isalpha() or key[0] == "_")
            or not all(c.isalnum() or c in "_-" for c in key)
        ):
            continue
        fields[key] = _front_matter_value(rest.strip())
    return fields, "\n".join(lines[end + 1 :])


def front_matter(path: pathlib.Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    return _split_front_matter(text)[0] or {}


def collect(docs: pathlib.Path) -> dict[str, list[tuple[pathlib.Path, dict[str, str]]]]:
    by_slug: dict[str, list[tuple[pathlib.Path, dict[str, str]]]] = collections.defaultdict(list)
    for directory in ("intent", "specs", "plans", "reports", "reviews"):
        folder = docs / directory
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            if path.name in _SKIP_FILES:
                continue
            fm = front_matter(path)
            if fm.get("slug"):
                by_slug[fm["slug"]].append((path, fm))
    for entries in by_slug.values():
        entries.sort(key=lambda item: (ORDER.get(item[1].get("kind", ""), 9), item[0].name))
    return by_slug


def _script_rel(repo: pathlib.Path) -> str:
    script = pathlib.Path(__file__).resolve()
    try:
        return script.relative_to(repo.resolve()).as_posix()
    except ValueError:
        return "scripts/generate_docs_index.py"


def _has_legacy_plans(docs: pathlib.Path) -> bool:
    plans = docs / "plans"
    return plans.is_dir() and any(
        p.name[:3].isdigit() and p.name[3:4] == "-" and p.name != "00-ROADMAP.md"
        for p in plans.glob("*.md")
    )


def _load_docs_index_unspeced(repo: pathlib.Path) -> tuple[list[dict[str, str]], str | None]:
    cfg_path = repo / ".sdlc" / "guard.json"
    if not cfg_path.is_file():
        cfg_path = repo / "sdlc-guard.json"
    if not cfg_path.is_file():
        return [], None
    rel = cfg_path.relative_to(repo).as_posix()
    try:
        loaded: Any = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [], f"{rel}: invalid JSON ({exc})"
    if not isinstance(loaded, dict):
        return [], f"{rel}: guard config must be a JSON object"
    if "docs_index_unspeced" not in loaded:
        return [], None
    raw = loaded["docs_index_unspeced"]
    if not isinstance(raw, list):
        return [], f"{rel}: 'docs_index_unspeced' must be a list of {{\"name\", \"path\"}} objects"
    entries: list[dict[str, str]] = []
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            return [], f"{rel}: 'docs_index_unspeced[{idx}]' must be a JSON object"
        name = item.get("name")
        path = item.get("path")
        if (
            not isinstance(name, str)
            or not name.strip()
            or "\n" in name
            or "\r" in name
            or not isinstance(path, str)
            or not path.strip()
            or "\n" in path
            or "\r" in path
        ):
            return (
                [],
                f"{rel}: 'docs_index_unspeced[{idx}]' must contain non-empty single-line 'name' and 'path' strings",
            )
        entries.append({"name": name.strip(), "path": path.strip()})
    return entries, None


def render(docs: pathlib.Path, *, unspeced: list[dict[str, str]] | None = None) -> str:
    if unspeced is None:
        unspeced, err = _load_docs_index_unspeced(docs.parent)
        if err is not None:
            raise ValueError(err)
    by_slug = collect(docs)
    lines = [
        "# Artifact Index",
        "",
        f"Generated by `{_script_rel(docs.parent)}` from YAML front matter.",
        "Do not edit by hand; CI runs `--check` and fails on drift.",
        "",
    ]
    if _has_legacy_plans(docs):
        lines += [
            "Legacy numbered milestones (`000`-`012`) are tracked in `docs/plans/00-ROADMAP.md`.",
            "",
        ]
    lines += ["---", ""]

    for slug in sorted(by_slug):
        entries = by_slug[slug]
        lines += [
            f"## {slug}",
            "",
            "| Artifact | Kind | Status | Shipped |",
            "|---|---|---|---|",
        ]
        for path, fm in entries:
            rel = path.relative_to(docs).as_posix()
            lines.append(
                f"| [{path.name}]({rel}) | {fm.get('kind', '?')} "
                f"| {fm.get('status', '?')} | {fm.get('shipped', '-')} |"
            )
        kinds = {fm.get("kind") for _, fm in entries}
        if "plan" in kinds and "spec" not in kinds:
            lines += ["", "No design spec (`parent: none`)."]
        lines.append("")

    if not by_slug:
        lines += ["_No YAML-front-matter initiatives recorded yet._", ""]

    if unspeced:
        lines += [
            "## Shipped without any artifact",
            "",
            "| Initiative | Entry point |",
            "|---|---|",
        ]
        for entry in unspeced:
            lines.append(f"| {entry['name']} | `{entry['path']}` |")
        lines.append("")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate or verify docs/INDEX.md.")
    parser.add_argument("--repo", default=str(REPO), help="Repository root path")
    parser.add_argument("--check", action="store_true", help="Exit 1 if docs/INDEX.md is stale")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    docs = repo / "docs"
    index_path = docs / "INDEX.md"
    unspeced, cfg_err = _load_docs_index_unspeced(repo)
    if cfg_err is not None:
        print(f"docs-index: {cfg_err}")
        return 1
    rendered = render(docs, unspeced=unspeced)

    if args.check:
        current = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
        if current != rendered:
            print(
                "docs-index: docs/INDEX.md is stale.\n"
                f"Run `python3 {_script_rel(repo)}` and commit the updated file."
            )
            return 1
        print("docs-index: up to date")
        return 0

    docs.mkdir(parents=True, exist_ok=True)
    index_path.write_text(rendered, encoding="utf-8")
    by_slug = collect(docs)
    plans = [e for entries in by_slug.values() for e in entries if e[1].get("kind") == "plan"]
    shipped = sum(1 for _, fm in plans if fm.get("status") == "shipped")
    print(
        f"docs-index: wrote {index_path.relative_to(repo).as_posix()} - "
        f"{len(by_slug)} initiative(s), {len(plans)} plan(s), {shipped} shipped"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
