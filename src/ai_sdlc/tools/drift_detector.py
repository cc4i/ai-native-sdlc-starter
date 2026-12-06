"""Stage 6 Spec-vs-Code Drift Detector (pure Python 3.9+ stdlib)."""

from __future__ import annotations

import ast
import collections
import fnmatch
import json
import pathlib
import re
from typing import Any

_DEFAULT_CODE_PREFIXES: tuple[str, ...] = ("src/", "scripts/")
_CODE_EXTENSIONS: frozenset[str] = frozenset({".py", ".sh", ".ts", ".js", ".go", ".rs"})
_EXCLUDED_CODE_PARTS: frozenset[str] = frozenset({"__pycache__", ".venv", "tests", "templates"})
_ACTIVE_PLAN_STATUSES: frozenset[str] = frozenset({"approved", "in-progress", "shipped"})

_BACKTICK_RE = re.compile(r"`([^`]+)`")
_SYMBOL_DECL_RE = re.compile(
    r"^(class|(?:async\s+)?def)\s+([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)\b"
)
_LEGACY_APPROVED_RE = re.compile(r"^\*\*Status\*\*:\s*Approved\b", re.MULTILINE | re.IGNORECASE)
_LEGACY_ACTIVE_PLAN_RE = re.compile(
    r"^\*\*Status\*\*:\s*(?:Approved|In-Progress|Shipped|Completed|Complete)\b",
    re.MULTILINE | re.IGNORECASE,
)
_ALT_HEADING_RE = re.compile(
    r"^#{1,4}\s+[^\n]*alternatives\s+considered\b", re.IGNORECASE
)
_HEADING_RE = re.compile(r"^#{1,4}\s+")
_MIGRATION_PROSE_RE = re.compile(
    r"\b(?:Moved to|Replaced by|Removed|Superseded|legacy|Delete)\b", re.IGNORECASE
)
_GIT_MV_RE = re.compile(r"\bgit\s+mv\s+(\S+)\s+(\S+)")
_ARROW_MAP_RE = re.compile(r"`([^`]+)`\s*(?:->|→)\s*`([^`]+)`")
_BRACE_RE = re.compile(r"^(.*)\{([^{}]+)\}(.*)$")
_LINE_SUFFIX_RE = re.compile(r"(?::|#L).*$")


class DriftFinding:
    """Single deterministic drift finding between specs, plans, code, and boundaries."""

    def __init__(
        self,
        rule_id: str,
        severity: str,
        category: str,
        spec_ref: str,
        code_ref: str,
        message: str,
    ) -> None:
        self.rule_id = rule_id
        self.severity = severity
        self.category = category
        self.spec_ref = spec_ref
        self.code_ref = code_ref
        self.message = message

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, DriftFinding):
            return NotImplemented
        return self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"DriftFinding(rule_id={self.rule_id!r}, severity={self.severity!r}, "
            f"category={self.category!r}, spec_ref={self.spec_ref!r}, "
            f"code_ref={self.code_ref!r}, message={self.message!r})"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "category": self.category,
            "spec_ref": self.spec_ref,
            "code_ref": self.code_ref,
            "message": self.message,
        }


class DriftReport:
    """Aggregated drift report matching JSON schema_version 1.0.0."""

    def __init__(
        self,
        repo_root: str,
        specs_scanned: int,
        plans_scanned: int,
        code_files_scanned: int,
        boundaries_checked: bool,
        summary: dict[str, int],
        passed: bool,
        findings: list[DriftFinding],
        schema_version: str = "1.0.0",
    ) -> None:
        self.schema_version = schema_version
        self.repo_root = repo_root
        self.specs_scanned = specs_scanned
        self.plans_scanned = plans_scanned
        self.code_files_scanned = code_files_scanned
        self.boundaries_checked = boundaries_checked
        self.summary = summary
        self.passed = passed
        self.findings = findings

    def __repr__(self) -> str:
        return (
            f"DriftReport(schema_version={self.schema_version!r}, "
            f"specs_scanned={self.specs_scanned}, plans_scanned={self.plans_scanned}, "
            f"code_files_scanned={self.code_files_scanned}, "
            f"boundaries_checked={self.boundaries_checked}, "
            f"summary={self.summary!r}, passed={self.passed!r}, "
            f"findings={self.findings!r})"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "repo_root": self.repo_root,
            "specs_scanned": self.specs_scanned,
            "plans_scanned": self.plans_scanned,
            "code_files_scanned": self.code_files_scanned,
            "boundaries_checked": self.boundaries_checked,
            "summary": dict(self.summary),
            "passed": self.passed,
            "findings": [finding.to_dict() for finding in self.findings],
        }

    def to_markdown(self) -> str:
        status = "CLEAN" if self.summary["total"] == 0 else (
            "FAILED" if not self.passed else "WARNINGS"
        )
        lines = [
            f"# Spec-to-Code Drift Report ({status})",
            "",
            f"- **Repo Root**: `{self.repo_root}`",
            f"- **Specs Scanned**: {self.specs_scanned}",
            f"- **Plans Scanned**: {self.plans_scanned}",
            f"- **Code Files Scanned**: {self.code_files_scanned}",
            f"- **Boundaries Checked**: {self.boundaries_checked}",
            (
                f"- **Summary**: {self.summary['error']} error(s), "
                f"{self.summary['warning']} warning(s), {self.summary['total']} total"
            ),
            "",
        ]
        if not self.findings:
            lines.append("No drift findings detected.")
            return "\n".join(lines)

        lines.append("## Findings")
        lines.append("")
        for f in self.findings:
            ref_parts = [p for p in (f.spec_ref, f.code_ref) if p]
            refs = " vs ".join(f"`{p}`" for p in ref_parts)
            lines.append(
                f"- **[{f.severity.upper()}] `{f.rule_id}`** ({refs}): {f.message}"
            )
        return "\n".join(lines)

    def to_text(self) -> str:
        header = (
            f"drift: specs={self.specs_scanned} plans={self.plans_scanned} "
            f"code={self.code_files_scanned} errors={self.summary['error']} "
            f"warnings={self.summary['warning']} passed={self.passed}"
        )
        if not self.findings:
            return header
        rows = [
            f"{f.severity.upper()} {f.rule_id} spec={f.spec_ref or '-'} "
            f"code={f.code_ref or '-'} :: {f.message}"
            for f in self.findings
        ]
        return "\n".join([header, *rows])


def _strip_dot_slash(raw: str) -> str:
    norm = raw.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def _front_matter_value(rest: str) -> str:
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


def _parse_front_matter(text: str) -> dict[str, str] | None:
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    if norm.startswith("\ufeff"):
        norm = norm[1:]
    lines = norm.split("\n")
    if not lines or lines[0].rstrip() != "---":
        return None
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        return None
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
    return fields


def _expand_braces(token: str) -> list[str]:
    match = _BRACE_RE.match(token)
    if not match:
        return [token]
    prefix, inner, suffix = match.groups()
    return [f"{prefix}{part.strip()}{suffix}" for part in inner.split(",") if part.strip()]


def _load_guard_prefixes(
    repo_root: pathlib.Path, guard_config: pathlib.Path | str | None
) -> list[str]:
    if guard_config is not None:
        cfg_path = pathlib.Path(guard_config)
        if not cfg_path.is_absolute():
            cfg_path = repo_root / cfg_path
        if not cfg_path.is_file():
            raise ValueError(f"Guard config file not found: {cfg_path}")
    else:
        sdlc_cfg = repo_root / "sdlc-guard.json"
        nested_cfg = repo_root / ".sdlc" / "guard.json"
        if sdlc_cfg.is_file():
            cfg_path = sdlc_cfg
        elif nested_cfg.is_file():
            cfg_path = nested_cfg
        else:
            return list(_DEFAULT_CODE_PREFIXES)

    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid guard config '{cfg_path}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Guard config '{cfg_path}' must be a JSON object")

    raw_prefixes = data.get("code_prefixes")
    if raw_prefixes is None:
        return list(_DEFAULT_CODE_PREFIXES)
    if not isinstance(raw_prefixes, list) or not all(isinstance(p, str) for p in raw_prefixes):
        raise ValueError(f"Guard config '{cfg_path}' code_prefixes must be a list of strings")
    cleaned = [_strip_dot_slash(p) for p in raw_prefixes if _strip_dot_slash(p)]
    return cleaned or list(_DEFAULT_CODE_PREFIXES)


def _valid_allowlist(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    for rel_path, prefixes in value.items():
        if not isinstance(rel_path, str) or not isinstance(prefixes, dict):
            return False
        for prefix, count in prefixes.items():
            if not isinstance(prefix, str) or isinstance(count, bool) or not isinstance(count, int):
                return False
            if count < 0:
                return False
    return True


def _load_boundaries(
    repo_root: pathlib.Path,
) -> tuple[bool, str, list[dict[str, Any]], dict[str, dict[str, int]]]:
    nested = repo_root / ".sdlc" / "boundaries.json"
    root_cfg = repo_root / "boundaries.json"
    if nested.is_file():
        cfg_path = nested
        cfg_rel = ".sdlc/boundaries.json"
    elif root_cfg.is_file():
        cfg_path = root_cfg
        cfg_rel = "boundaries.json"
    else:
        return False, "", [], {}

    try:
        loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid {cfg_rel}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError(f"Invalid {cfg_rel}: top level must be a JSON object")

    rules = loaded.get("rules")
    if rules is None:
        rules = []
    if not isinstance(rules, list) or not all(isinstance(r, dict) for r in rules):
        raise ValueError(f"Invalid {cfg_rel}: 'rules' must be a list of objects")

    allowlist = loaded.get("allowlist")
    if allowlist is None or allowlist == []:
        allowlist = {}
    if not _valid_allowlist(allowlist):
        raise ValueError(f"Invalid {cfg_rel}: 'allowlist' must map path -> prefix -> non-negative int")

    return True, cfg_rel, rules, allowlist


def _resolve_relative_import(rel_path: str, module: str | None, level: int) -> str | None:
    if level == 0:
        return module
    parts = list(pathlib.PurePosixPath(rel_path).parts)
    pkg_parts = parts[:-1]
    ascend = level - 1
    if ascend > len(pkg_parts):
        return module
    base_parts = pkg_parts[: len(pkg_parts) - ascend]
    if module:
        return ".".join([*base_parts, module])
    return ".".join(base_parts) if base_parts else None


def _match_boundary_prefix(mod_name: str, prefixes: tuple[str, ...]) -> str | None:
    for prefix in prefixes:
        if mod_name == prefix or mod_name.startswith(f"{prefix}."):
            return prefix
    return None


class _DocArtifact:
    """Internal representation of an approved spec or plan file."""

    def __init__(
        self,
        path: pathlib.Path,
        rel: str,
        text: str,
        front_matter: dict[str, str] | None,
        is_active_plan: bool = False,
    ) -> None:
        self.path = path
        self.rel = rel
        self.text = text
        self.front_matter = front_matter
        self.is_active_plan = is_active_plan


def _is_template_or_skip(name: str, skip_names: frozenset[str]) -> bool:
    if name in skip_names:
        return True
    return fnmatch.fnmatch(name.lower(), "*template*")


def _collect_approved_specs(docs_dir: pathlib.Path, repo_root: pathlib.Path) -> list[_DocArtifact]:
    specs_dir = docs_dir / "specs"
    if not specs_dir.is_dir():
        return []
    specs: list[_DocArtifact] = []
    for path in sorted(specs_dir.glob("*.md")):
        if not path.is_file() or _is_template_or_skip(path.name, frozenset({"README.md"})):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        fm = _parse_front_matter(text)
        if fm is not None:
            approved = fm.get("status", "").strip().lower() == "approved"
        else:
            approved = bool(_LEGACY_APPROVED_RE.search(text))
        if approved:
            specs.append(
                _DocArtifact(
                    path=path,
                    rel=path.relative_to(repo_root).as_posix(),
                    text=text,
                    front_matter=fm,
                )
            )
    return specs


def _collect_plans(docs_dir: pathlib.Path, repo_root: pathlib.Path) -> list[_DocArtifact]:
    plans_dir = docs_dir / "plans"
    if not plans_dir.is_dir():
        return []
    plans: list[_DocArtifact] = []
    for path in sorted(plans_dir.glob("*.md")):
        if not path.is_file() or _is_template_or_skip(
            path.name, frozenset({"README.md", "00-ROADMAP.md"})
        ):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        fm = _parse_front_matter(text)
        if fm is not None:
            active = fm.get("status", "").strip().lower() in _ACTIVE_PLAN_STATUSES
        else:
            active = bool(_LEGACY_ACTIVE_PLAN_RE.search(text))
        plans.append(
            _DocArtifact(
                path=path,
                rel=path.relative_to(repo_root).as_posix(),
                text=text,
                front_matter=fm,
                is_active_plan=active,
            )
        )
    return plans


def _collect_moved_deleted_paths(plans: list[_DocArtifact]) -> set[str]:
    excluded: set[str] = set()
    for plan in plans:
        if not plan.is_active_plan:
            continue
        for raw_line in plan.text.splitlines():
            stripped = raw_line.strip()
            if not stripped.startswith("|"):
                continue
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if len(cells) < 2:
                continue
            col0, col1 = cells[0], cells[1]
            col1_lower = col1.lower()
            desc = " | ".join(cells[2:]) if len(cells) >= 3 else ""

            if "delete" in col1_lower or "move" in col1_lower:
                for tok in _BACKTICK_RE.findall(col0):
                    for expanded in _expand_braces(_strip_dot_slash(tok)):
                        excluded.add(expanded)
                        if "move" in col1_lower and expanded.startswith("src/ai_sdlc/"):
                            excluded.add("src/" + expanded[len("src/ai_sdlc/") :])
                for old_path, _new_path in _GIT_MV_RE.findall(desc):
                    cleaned = _strip_dot_slash(old_path.strip("`'\".,;)"))
                    if cleaned:
                        excluded.add(cleaned)
                for old_tok, _new_tok in _ARROW_MAP_RE.findall(desc):
                    cleaned = _strip_dot_slash(old_tok)
                    if cleaned:
                        excluded.add(cleaned)
    return excluded


def _matches_code_prefix(candidate: str, prefixes: list[str]) -> bool:
    for prefix in prefixes:
        if prefix.endswith("/"):
            if candidate.startswith(prefix):
                return True
        elif candidate == prefix:
            return True
    return False


def _is_contained_path(repo_root: pathlib.Path, rel: str) -> pathlib.Path | None:
    if not rel or pathlib.PurePosixPath(rel).is_absolute():
        return None
    try:
        resolved = (repo_root / rel).resolve()
    except OSError:
        return None
    if not resolved.is_relative_to(repo_root):
        return None
    return resolved


def _extract_code_token(
    raw_token: str,
    prefixes: list[str],
) -> str | None:
    parts = raw_token.strip().split()
    if not parts:
        return None
    seg = _strip_dot_slash(parts[0].strip("'\"").rstrip(",;"))
    seg = _LINE_SUFFIX_RE.sub("", seg)
    if not seg:
        return None
    if any(ch in seg for ch in "*?<>[]{}") or "..." in seg or "YYYY" in seg or "NNN" in seg:
        return None
    if not _matches_code_prefix(seg, prefixes):
        return None
    if seg.endswith("/"):
        return None
    last_seg = seg.rsplit("/", 1)[-1]
    if len(last_seg) <= 1:
        return None
    exact_root_prefixes = {p for p in prefixes if not p.endswith("/")}
    if "." not in last_seg and seg not in exact_root_prefixes:
        return None
    return seg


def _iter_non_excluded_spec_lines(text: str) -> list[tuple[int, str]]:
    kept: list[tuple[int, str]] = []
    in_fence = False
    fence_lang = ""
    in_alt = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```") and (in_fence or "```" not in stripped[3:]):
            if not in_fence:
                in_fence = True
                lang_parts = stripped[3:].strip().lower().split()
                fence_lang = lang_parts[0] if lang_parts else ""
            else:
                in_fence = False
                fence_lang = ""
            continue
        if in_fence and fence_lang in ("gherkin", "diff"):
            continue
        if _HEADING_RE.match(stripped):
            in_alt = bool(_ALT_HEADING_RE.match(stripped))
        if in_alt:
            continue
        if "→" in line or " -> " in line or _MIGRATION_PROSE_RE.search(line):
            continue
        kept.append((lineno, line))
    return kept


def _collect_python_symbols(
    py_path: pathlib.Path, cache: dict[pathlib.Path, tuple[set[str], set[str]]]
) -> tuple[set[str], set[str]] | None:
    if py_path in cache:
        return cache[py_path]
    try:
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return None
    classes: set[str] = set()
    functions: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            classes.add(node.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.add(node.name)
    cache[py_path] = (classes, functions)
    return cache[py_path]


def _collect_code_files(repo_root: pathlib.Path, prefixes: list[str]) -> list[str]:
    found: set[str] = set()
    for prefix in prefixes:
        target = repo_root / prefix.rstrip("/")
        if not target.exists():
            continue
        candidates = [target] if target.is_file() else sorted(target.rglob("*"))
        for item in candidates:
            if not item.is_file() or item.name == "__init__.py":
                continue
            rel_path = item.relative_to(repo_root)
            if any(part in _EXCLUDED_CODE_PARTS for part in rel_path.parts):
                continue
            if item.suffix not in _CODE_EXTENSIONS:
                continue
            found.add(rel_path.as_posix())
    return sorted(found)


def _plan_matches_spec(plan: _DocArtifact, spec: _DocArtifact) -> bool:
    fm = plan.front_matter or {}
    if fm.get("status", "").strip().lower() == "abandoned":
        return False
    parent = _strip_dot_slash(fm.get("parent", ""))
    if parent and parent.lower() != "none":
        if parent == spec.rel or parent.endswith(f"/{spec.path.name}"):
            return True
    if spec.rel in plan.text or spec.path.name in plan.text or spec.path.stem in plan.text:
        return True
    spec_slug = (spec.front_matter or {}).get("slug", "").strip()
    plan_slug = fm.get("slug", "").strip()
    if spec_slug and plan_slug and spec_slug == plan_slug and parent.lower() != "none":
        return True
    return False


class DriftDetector:
    """Deterministic Stage 6 audit checking specs, plans, code modules, and boundaries."""

    def __init__(
        self,
        repo_root: pathlib.Path | str = ".",
        guard_config: pathlib.Path | str | None = None,
        docs_root: str = "docs",
    ) -> None:
        root_path = pathlib.Path(repo_root)
        if not root_path.exists() or not root_path.is_dir():
            raise ValueError(f"Repository root does not exist or is not a directory: {root_path}")
        self.repo_root = root_path.resolve()
        self.guard_config = guard_config
        self.docs_root = docs_root

    def scan(
        self,
        *,
        strict: bool = False,
        fail_on_warnings: bool = False,
    ) -> DriftReport:
        """Scan specs, plans, code modules, and boundaries; return structured DriftReport."""
        del strict  # Kept on signature so callers can pass CLI strict flag uniformly.
        prefixes = _load_guard_prefixes(self.repo_root, self.guard_config)
        boundaries_checked, bnd_rel, rules, allowlist = _load_boundaries(self.repo_root)
        docs_dir = self.repo_root / self.docs_root

        specs = _collect_approved_specs(docs_dir, self.repo_root)
        plans = _collect_plans(docs_dir, self.repo_root)
        moved_deleted = _collect_moved_deleted_paths(plans)
        code_files = _collect_code_files(self.repo_root, prefixes)

        findings: list[DriftFinding] = []
        findings.extend(self._check_spec_paths_and_symbols(specs, prefixes, moved_deleted))
        findings.extend(self._check_unimplemented_specs(specs, plans, prefixes))
        findings.extend(self._check_untraced_code(code_files, specs, plans))
        if boundaries_checked:
            findings.extend(self._check_boundaries(bnd_rel, rules, allowlist))

        error_count = sum(1 for f in findings if f.severity == "error")
        warning_count = sum(1 for f in findings if f.severity == "warning")
        total = len(findings)
        passed = (total == 0) if fail_on_warnings else (error_count == 0)

        return DriftReport(
            repo_root=str(self.repo_root),
            specs_scanned=len(specs),
            plans_scanned=len(plans),
            code_files_scanned=len(code_files),
            boundaries_checked=boundaries_checked,
            summary={"error": error_count, "warning": warning_count, "total": total},
            passed=passed,
            findings=findings,
        )

    def _check_spec_paths_and_symbols(
        self,
        specs: list[_DocArtifact],
        prefixes: list[str],
        moved_deleted: set[str],
    ) -> list[DriftFinding]:
        findings: list[DriftFinding] = []
        seen_missing: set[tuple[str, str]] = set()
        ast_cache: dict[pathlib.Path, tuple[set[str], set[str]]] = {}

        for spec in specs:
            for lineno, line in _iter_non_excluded_spec_lines(spec.text):
                tokens = _BACKTICK_RE.findall(line)
                if not tokens:
                    continue
                line_py_files: list[tuple[str, pathlib.Path]] = []
                line_symbols: list[tuple[str, str]] = []

                for tok in tokens:
                    if re.search(
                        rf"`{re.escape(tok)}`\s+(?:does not|do not|did not|never)\s+exist\b",
                        line,
                        re.IGNORECASE,
                    ):
                        continue

                    sym_match = _SYMBOL_DECL_RE.match(tok.strip())
                    if sym_match:
                        kind = "class" if sym_match.group(1) == "class" else "def"
                        line_symbols.append((kind, sym_match.group(2)))

                    candidate = _extract_code_token(tok, prefixes)
                    if not candidate:
                        continue
                    resolved = _is_contained_path(self.repo_root, candidate)
                    if resolved is not None and resolved.exists():
                        if candidate.endswith(".py") and resolved.is_file():
                            line_py_files.append((candidate, resolved))
                        continue
                    if candidate in moved_deleted:
                        continue
                    key = (spec.rel, candidate)
                    if key not in seen_missing:
                        seen_missing.add(key)
                        findings.append(
                            DriftFinding(
                                rule_id="DRIFT-PATH-MISSING",
                                severity="error",
                                category="missing_declared_path",
                                spec_ref=f"{spec.rel}:{lineno}",
                                code_ref=f"{candidate}:1",
                                message=(
                                    f"Approved spec references '{candidate}' under "
                                    "code_prefixes, which does not exist on disk."
                                ),
                            )
                        )

                unique_py = list({rel: p for rel, p in line_py_files}.items())
                if len(unique_py) == 1 and line_symbols:
                    py_rel, py_path = unique_py[0]
                    parsed = _collect_python_symbols(py_path, ast_cache)
                    if parsed is None:
                        continue
                    classes, functions = parsed
                    for kind, sym_name in line_symbols:
                        leaf = sym_name.split(".", 1)[-1]
                        ok = (leaf in classes) if kind == "class" else (leaf in functions)
                        if not ok:
                            findings.append(
                                DriftFinding(
                                    rule_id="DRIFT-SYMBOL-MISSING",
                                    severity="error",
                                    category="missing_declared_symbol",
                                    spec_ref=f"{spec.rel}:{lineno}",
                                    code_ref=f"{py_rel}:1",
                                    message=(
                                        f"Declared symbol '{kind} {sym_name}' not found "
                                        f"in '{py_rel}'."
                                    ),
                                )
                            )
        return findings

    def _check_unimplemented_specs(
        self,
        specs: list[_DocArtifact],
        plans: list[_DocArtifact],
        prefixes: list[str],
    ) -> list[DriftFinding]:
        findings: list[DriftFinding] = []
        for spec in specs:
            if any(_plan_matches_spec(plan, spec) for plan in plans):
                continue
            has_existing_code = False
            for tok in _BACKTICK_RE.findall(spec.text):
                candidate = _extract_code_token(tok, prefixes)
                if not candidate:
                    continue
                resolved = _is_contained_path(self.repo_root, candidate)
                if resolved is not None and resolved.is_file():
                    has_existing_code = True
                    break
            if not has_existing_code:
                findings.append(
                    DriftFinding(
                        rule_id="DRIFT-SPEC-UNIMPLEMENTED",
                        severity="warning",
                        category="unimplemented_spec",
                        spec_ref=f"{spec.rel}:1",
                        code_ref="",
                        message=(
                            f"Approved spec '{spec.rel}' has no matching plan and "
                            "references no existing files under code_prefixes."
                        ),
                    )
                )
        return findings

    def _check_untraced_code(
        self,
        code_files: list[str],
        specs: list[_DocArtifact],
        plans: list[_DocArtifact],
    ) -> list[DriftFinding]:
        corpus_parts = [spec.text for spec in specs]
        corpus_parts.extend(plan.text for plan in plans if plan.is_active_plan)
        corpus = "\n".join(corpus_parts)

        findings: list[DriftFinding] = []
        for rel_posix in code_files:
            if rel_posix not in corpus:
                findings.append(
                    DriftFinding(
                        rule_id="DRIFT-CODE-UNTRACED",
                        severity="warning",
                        category="untraced_code_module",
                        spec_ref="",
                        code_ref=f"{rel_posix}:1",
                        message=(
                            f"Code module '{rel_posix}' is not referenced in any "
                            "approved spec or active/shipped plan."
                        ),
                    )
                )
        return findings

    def _check_boundaries(
        self,
        bnd_rel: str,
        rules: list[dict[str, Any]],
        allowlist: dict[str, dict[str, int]],
    ) -> list[DriftFinding]:
        raw_violations: list[tuple[str, str, int, str, str]] = []
        for rule in rules:
            name = str(rule.get("name") or "unnamed")
            roots = tuple(str(r) for r in (rule.get("source_roots") or []))
            forbidden = tuple(str(p) for p in (rule.get("forbidden_prefixes") or []))
            seen: set[str] = set()
            for rel_root in roots:
                root_path = self.repo_root / rel_root
                if not root_path.exists():
                    continue
                py_files = [root_path] if root_path.is_file() else sorted(root_path.rglob("*.py"))
                for py_file in py_files:
                    rel_posix = py_file.relative_to(self.repo_root).as_posix()
                    if rel_posix in seen:
                        continue
                    seen.add(rel_posix)
                    try:
                        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel_posix)
                    except (OSError, UnicodeDecodeError, SyntaxError):
                        continue
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Import):
                            for alias in node.names:
                                hit = _match_boundary_prefix(alias.name, forbidden)
                                if hit:
                                    raw_violations.append(
                                        (name, rel_posix, node.lineno, alias.name, hit)
                                    )
                        elif isinstance(node, ast.ImportFrom):
                            resolved = _resolve_relative_import(rel_posix, node.module, node.level)
                            if resolved:
                                hit = _match_boundary_prefix(resolved, forbidden)
                                if hit:
                                    raw_violations.append(
                                        (name, rel_posix, node.lineno, resolved, hit)
                                    )
                                else:
                                    for alias in node.names:
                                        candidate = f"{resolved}.{alias.name}"
                                        sub_hit = _match_boundary_prefix(candidate, forbidden)
                                        if sub_hit:
                                            raw_violations.append(
                                                (name, rel_posix, node.lineno, candidate, sub_hit)
                                            )

        raw_violations.sort()
        counts: dict[tuple[str, str], int] = collections.Counter(
            (rel_posix, matched) for _, rel_posix, _, _, matched in raw_violations
        )
        findings: list[DriftFinding] = []
        for rule_name, rel_posix, lineno, target, matched in raw_violations:
            allowed = int((allowlist.get(rel_posix) or {}).get(matched, 0))
            if counts[(rel_posix, matched)] > allowed:
                findings.append(
                    DriftFinding(
                        rule_id="DRIFT-BOUNDARY",
                        severity="error",
                        category="boundary_violation",
                        spec_ref=bnd_rel,
                        code_ref=f"{rel_posix}:{lineno}",
                        message=(
                            f"[{rule_name}] {rel_posix}:{lineno} imports '{target}' "
                            f"(forbids '{matched}')."
                        ),
                    )
                )
        return findings
