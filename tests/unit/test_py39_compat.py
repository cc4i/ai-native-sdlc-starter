"""Static Python 3.9 compatibility gate (spec Scenario 6.4, §3.3.I).

Shipped scripts and bootstrap-generated Python must run on stock ``python3`` >= 3.9.
Each source must parse with ``ast.parse(feature_version=(3, 9))`` and must not use:

* ``dt.UTC`` / ``datetime.UTC`` (added in 3.11),
* an unguarded ``import tomllib`` (added in 3.11),
* a PEP 604 ``X | Y`` annotation without ``from __future__ import annotations``,
* ``isinstance`` / ``issubclass`` with a ``|`` union (3.10+).
"""

from __future__ import annotations

import ast
import io
import re
import unittest
import zipfile
from pathlib import Path

from scripts import build_bootstrap

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / "scripts"
TEMPLATES = SCRIPTS / "bootstrap" / "templates"
ENGINE_DIR = SCRIPTS / "bootstrap" / "engine"
TEMPLATE_SH = SCRIPTS / "bootstrap" / "template.sh"
BOOTSTRAP_SH = REPO_ROOT / "bootstrap.sh"

_HEREDOC_START = re.compile(r"<<\s*'(PY_\w+)'")

RULE_SYNTAX = "syntax-py39"
RULE_UTC = "datetime-UTC"
RULE_TOMLLIB = "unguarded-tomllib"
RULE_PEP604 = "pep604-annotation-without-future"
RULE_ISINSTANCE_UNION = "isinstance-union"


def _has_future_annotations(tree: ast.Module) -> bool:
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            if any(alias.name == "annotations" for alias in node.names):
                return True
    return False


def _contains_bitor(node: ast.AST | None) -> bool:
    if node is None:
        return False
    return any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr) for n in ast.walk(node))


def _catches_import_error(handler: ast.ExceptHandler) -> bool:
    names: list[ast.expr] = []
    if handler.type is None:
        return True
    names = list(handler.type.elts) if isinstance(handler.type, ast.Tuple) else [handler.type]
    return any(isinstance(n, ast.Name) and n.id in {"ImportError", "ModuleNotFoundError"} for n in names)


def _guarded_import_nodes(tree: ast.Module) -> set[int]:
    guarded: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and any(_catches_import_error(h) for h in node.handlers):
            for stmt in node.body:
                for inner in ast.walk(stmt):
                    guarded.add(id(inner))
    return guarded


def _annotations(tree: ast.Module):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args
            for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg):
                if arg is not None and arg.annotation is not None:
                    yield arg.annotation
            if node.returns is not None:
                yield node.returns
        elif isinstance(node, ast.AnnAssign):
            yield node.annotation


def find_violations(source: str, label: str, line_offset: int = 0) -> list[str]:
    """Return ``label:line:rule`` strings for every Python 3.9 incompatibility in ``source``."""
    try:
        tree = ast.parse(source, filename=label, feature_version=(3, 9))
    except SyntaxError as exc:
        return [f"{label}:{(exc.lineno or 0) + line_offset}:{RULE_SYNTAX}"]

    found: list[str] = []

    def report(node: ast.AST, rule: str) -> None:
        found.append(f"{label}:{getattr(node, 'lineno', 0) + line_offset}:{rule}")

    guarded = _guarded_import_nodes(tree)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and node.attr == "UTC"
            and isinstance(node.value, ast.Name)
            and node.value.id in {"dt", "datetime"}
        ):
            report(node, RULE_UTC)
        elif isinstance(node, ast.ImportFrom) and node.module == "datetime":
            if any(alias.name == "UTC" for alias in node.names):
                report(node, RULE_UTC)
        if isinstance(node, ast.Import) and any(a.name == "tomllib" for a in node.names):
            if id(node) not in guarded:
                report(node, RULE_TOMLLIB)
        elif isinstance(node, ast.ImportFrom) and node.module == "tomllib" and id(node) not in guarded:
            report(node, RULE_TOMLLIB)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"isinstance", "issubclass"}
            and len(node.args) >= 2
            and _contains_bitor(node.args[1])
        ):
            report(node, RULE_ISINSTANCE_UNION)

    if not _has_future_annotations(tree):
        for annotation in _annotations(tree):
            if _contains_bitor(annotation):
                report(annotation, RULE_PEP604)
    return sorted(set(found))


def extract_py_heredocs(path: Path) -> list[tuple[str, int, str]]:
    """Return ``(name, first_body_line, body)`` for each ``<< 'PY_*'`` heredoc in a shell file."""
    lines = path.read_text(encoding="utf-8").splitlines()
    docs: list[tuple[str, int, str]] = []
    i = 0
    while i < len(lines):
        match = _HEREDOC_START.search(lines[i])
        if not match:
            i += 1
            continue
        name = match.group(1)
        start = i + 1
        end = start
        while end < len(lines) and lines[end].rstrip() != name:
            end += 1
        if end >= len(lines):
            raise AssertionError(f"{path.name}:{i + 1}: heredoc {name} has no closing delimiter")
        docs.append((name, start + 1, "\n".join(lines[start:end]) + "\n"))
        i = end + 1
    return docs


def _scan_files(paths: list[Path]) -> list[str]:
    violations: list[str] = []
    for path in paths:
        rel = path.relative_to(REPO_ROOT).as_posix()
        violations.extend(find_violations(path.read_text(encoding="utf-8"), rel))
    return violations


class TestPy39Compatibility(unittest.TestCase):
    def test_shipped_scripts_are_py39_compatible(self):
        scripts = sorted(SCRIPTS.glob("*.py"))
        self.assertTrue(scripts)
        violations = _scan_files(scripts)
        self.assertEqual(violations, [], "Python 3.9 incompatibilities:\n" + "\n".join(violations))

    def test_bootstrap_sources_are_py39_compatible(self):
        for required in (TEMPLATES, ENGINE_DIR, TEMPLATE_SH, BOOTSTRAP_SH):
            self.assertTrue(required.exists(), f"missing {required.relative_to(REPO_ROOT)}")
        violations = _scan_files(sorted(TEMPLATES.glob("*.py")))
        engine_files = sorted(ENGINE_DIR.glob("*.py"))
        self.assertGreaterEqual(len(engine_files), 12)
        violations.extend(_scan_files(engine_files))

        for shell in (TEMPLATE_SH, BOOTSTRAP_SH):
            self.assertEqual(extract_py_heredocs(shell), [], f"unexpected legacy PY_* heredoc in {shell.name}")

        boot_text = BOOTSTRAP_SH.read_text(encoding="utf-8")
        parts = build_bootstrap.split_pyz(boot_text)
        self.assertIsNotNone(parts, "bootstrap.sh is missing SDLC_PYZ_B64 zipapp block")
        assert parts is not None
        pyz_bytes = build_bootstrap.decode_pyz(parts[1])
        self.assertIsNotNone(pyz_bytes, "bootstrap.sh has invalid SDLC_PYZ_B64 archive")
        assert pyz_bytes is not None
        py_members: list[str] = []
        with zipfile.ZipFile(io.BytesIO(pyz_bytes), "r") as zf:
            for name in sorted(zf.namelist()):
                if name.endswith(".py"):
                    py_members.append(name)
                    source = zf.read(name).decode("utf-8")
                    violations.extend(find_violations(source, f"bootstrap.sh[{name}]"))
        self.assertIn("__main__.py", py_members)
        self.assertIn("engine/cli.py", py_members)
        self.assertEqual(violations, [], "Python 3.9 incompatibilities:\n" + "\n".join(violations))

    def test_rules_detect_negative_fixtures(self):
        negatives = {
            RULE_SYNTAX: "match command:\n    case 1:\n        pass\n",
            RULE_UTC: "import datetime as dt\nnow = dt.datetime.now(dt.UTC)\n",
            RULE_TOMLLIB: "import tomllib\n",
            RULE_PEP604: "def f(x: int | None) -> None:\n    return None\n",
            RULE_ISINSTANCE_UNION: "ok = isinstance(1, int | str)\n",
        }
        for rule, source in negatives.items():
            with self.subTest(rule=rule):
                violations = find_violations(source, "fixture.py")
                self.assertTrue(
                    any(v.endswith(f":{rule}") for v in violations), f"{rule} not detected: {violations}"
                )
                self.assertTrue(all(v.startswith("fixture.py:") for v in violations))

        positives = {
            "guarded tomllib": "try:\n    import tomllib\nexcept ImportError:\n    tomllib = None\n",
            "future-annotated PEP 604": (
                "from __future__ import annotations\n\ndef f(x: int | None) -> None:\n    return None\n"
            ),
            "timezone.utc": "import datetime as dt\nnow = dt.datetime.now(dt.timezone.utc)\n",
            "isinstance tuple": "ok = isinstance(1, (int, str))\n",
        }
        for label, source in positives.items():
            with self.subTest(clean=label):
                self.assertEqual(find_violations(source, "fixture.py"), [])

        with self.subTest("line offset maps heredoc lines to the shell file"):
            self.assertEqual(find_violations("x = 1\nimport tomllib\n", "b.sh[PY_X]", line_offset=10), [
                f"b.sh[PY_X]:12:{RULE_TOMLLIB}"
            ])


if __name__ == "__main__":
    unittest.main()
