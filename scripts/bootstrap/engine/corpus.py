"""Release corpus loader, SHA normalization, and pristine-upstream checks."""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import zipfile
from typing import Any

from .constants import CORPUS_KEYS, LAYOUT_TOKEN_VALUES

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_cached_corpus: dict[str, dict[str, list[str]]] | None = None


def sha256_bytes(data: bytes) -> str:
    """Return lowercase hex SHA-256 digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


def normalize_eval_manifest(data: bytes) -> str | None:
    """Normalize dataset SHA-256 values in ``evals/manifest.json`` for comparison."""
    try:
        obj = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(obj, dict):
        return None
    ds = obj.get("datasets")
    if isinstance(ds, list):
        for item in ds:
            if isinstance(item, dict) and "sha256" in item:
                item["sha256"] = "@SHA256@"
    return json.dumps(obj, sort_keys=True)


def corpus_key(rel: str) -> str:
    """Map a repo-relative path (tidy or legacy) to its canonical corpus key."""
    if rel in CORPUS_KEYS:
        return CORPUS_KEYS[rel]
    for prefix in (".sdlc/scripts/", "scripts/"):
        if rel.startswith(prefix):
            return "scripts/" + rel[len(prefix) :]
    for prefix in (".gemini/skills/", ".agents/skills/"):
        if rel.startswith(prefix):
            return "skills/" + rel[len(prefix) :]
    return rel


def canonical_corpus(data: object) -> dict[str, dict[str, list[str]]]:
    """Validate and canonicalize a release corpus mapping."""
    if not isinstance(data, dict) or set(data) != {"hashes", "templates"}:
        raise ValueError('corpus must be an object with exactly "hashes" and "templates"')
    out: dict[str, dict[str, list[str]]] = {}
    for section in ("hashes", "templates"):
        table = data[section]
        if not isinstance(table, dict):
            raise ValueError(f'"{section}" must be an object')
        out[section] = {}
        for key, values in table.items():
            if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
                raise ValueError(f'"{section}"["{key}"] must be an array of strings')
            out[section][str(key)] = sorted(set(values))
    return out


def _read_corpus_json_bytes(source: pathlib.Path | None = None) -> bytes | None:
    if source is not None:
        if source.is_file():
            if zipfile.is_zipfile(source):
                with zipfile.ZipFile(source, "r") as zf:
                    if "payload/corpus.json" in zf.namelist():
                        return zf.read("payload/corpus.json")
                    return None
            return source.read_bytes()
        if source.is_dir():
            for rel in ("payload/corpus.json", "corpus.json"):
                cand = source / rel
                if cand.is_file():
                    return cand.read_bytes()
        return None

    here = pathlib.Path(__file__).resolve()
    for parent in here.parents:
        if parent.is_file() and zipfile.is_zipfile(parent):
            with zipfile.ZipFile(parent, "r") as zf:
                if "payload/corpus.json" in zf.namelist():
                    return zf.read("payload/corpus.json")
        for rel in ("payload/corpus.json", "corpus.json"):
            cand = parent / rel
            if cand.is_file():
                return cand.read_bytes()
    return None


def reset_corpus_cache() -> None:
    """Clear the cached release corpus mapping."""
    global _cached_corpus
    _cached_corpus = None


def load_corpus(source: pathlib.Path | None = None) -> dict[str, dict[str, list[str]]]:
    """Load and canonicalize the release corpus from zipapp payload, file, or repo."""
    global _cached_corpus
    if source is None and _cached_corpus is not None:
        return _cached_corpus
    raw = _read_corpus_json_bytes(source)
    if raw is None:
        parsed: dict[str, dict[str, list[str]]] = {"hashes": {}, "templates": {}}
    else:
        try:
            parsed = canonical_corpus(json.loads(raw.decode("utf-8")))
        except (OSError, UnicodeDecodeError, ValueError):
            parsed = {"hashes": {}, "templates": {}}
    if source is None:
        _cached_corpus = parsed
    return parsed


def known_upstream(
    rel: str,
    data: bytes,
    *,
    project_name: str,
    stack: str,
    corpus: dict[str, Any] | None = None,
) -> bool:
    """Return True when ``data`` matches a historical bootstrap.sh output for ``rel``."""
    corp = corpus if corpus is not None else load_corpus()
    key = corpus_key(rel)
    known_hashes = set(corp.get("hashes", {}).get(key, ()))
    if sha256_bytes(data) in known_hashes:
        return True
    if key == "evals/manifest.json":
        norm = normalize_eval_manifest(data)
        if norm is not None and sha256_bytes(norm.encode("utf-8")) in known_hashes:
            return True
    templates = corp.get("templates", {}).get(key, ())
    if not templates:
        return False
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    wanted = _DATE.sub("@DATE@", text.rstrip("\n"))

    def _render(template: str, values: dict[str, str]) -> str:
        rendered = template
        for token, value in values.items():
            rendered = rendered.replace(token, value)
        rendered = rendered.replace("@PROJECT_NAME@", project_name).replace("@STACK@", stack)
        return _DATE.sub("@DATE@", rendered.replace("@DATE_TODAY@", "@DATE@").rstrip("\n"))

    append_templates = corp.get("templates", {}).get("README.md#append", ())
    for values in LAYOUT_TOKEN_VALUES.values():
        appends = {_render(a, values) for a in append_templates} if key == "README.md" else None
        for template in templates:
            rendered = _render(template, values)
            if rendered == wanted:
                return True
            if appends and wanted.startswith(rendered):
                rest = [line for line in wanted[len(rendered) :].split("\n") if line.strip()]
                if rest and all(line in appends for line in rest):
                    return True
    return False
