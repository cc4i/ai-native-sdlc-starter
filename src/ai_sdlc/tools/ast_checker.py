"""
Python AST Security and Code Quality Inspector.
"""

import ast
import io
import re
import tokenize
from pathlib import Path
from typing import List, Optional, Set

from ai_sdlc.models.review import Finding, Severity

_PYTHON_SNIPPET_RE = re.compile(
    r"^\s*(?:"
    r"def\s+[A-Za-z_]\w*\s*\(|"
    r"async\s+def\s+[A-Za-z_]\w*\s*\(|"
    r"class\s+[A-Za-z_]\w*\s*[:(]|"
    r"from\s+[A-Za-z_][\w.]*\s+import\s+|"
    r"import\s+[A-Za-z_][\w.]*(?:\s+as\s+[A-Za-z_]\w*)?(?:\s*,\s*[A-Za-z_][\w.]*(?:\s+as\s+[A-Za-z_]\w*)?)*\s*(?:#.*)?$|"
    r"try\s*:|"
    r"(?:eval|exec)\s*\("
    r")",
    re.MULTILINE,
)

_NOSEC_COMMENT_RE = re.compile(r"^#\s*nosec(?=$|\s|:|\[)", re.IGNORECASE)

DANGEROUS_CALLS = {
    "eval": (
        Severity.BLOCKER,
        "AST-001",
        "Dangerous execution: 'eval()' evaluates untrusted input as arbitrary Python code.",
    ),
    "exec": (
        Severity.BLOCKER,
        "AST-002",
        "Dangerous execution: 'exec()' executes arbitrary statements.",
    ),
}

_PICKLE_MODULES = frozenset({"pickle", "_pickle", "cPickle"})
_SAFE_YAML_LOADERS = frozenset({"SafeLoader", "CSafeLoader"})


def _extract_nosec_lines(content: str) -> Set[int]:
    """Return line numbers containing a real Python '# nosec' comment (outside string literals)."""
    nosec_lines: Set[int] = set()
    try:
        for tok_type, tok_str, (start_line, _), _, _ in tokenize.generate_tokens(
            io.StringIO(content).readline
        ):
            if tok_type == tokenize.COMMENT and _NOSEC_COMMENT_RE.match(tok_str):
                nosec_lines.add(start_line)
    except (tokenize.TokenError, IndentationError):
        return nosec_lines
    return nosec_lines


def _is_safe_yaml_loader(expr: Optional[ast.AST]) -> bool:
    if expr is None:
        return False
    if isinstance(expr, ast.Name):
        return expr.id in _SAFE_YAML_LOADERS
    if isinstance(expr, ast.Attribute):
        return expr.attr in _SAFE_YAML_LOADERS
    return False


class AstVisitor(ast.NodeVisitor):
    def __init__(
        self,
        file_path: str,
        added_lines: Optional[Set[int]] = None,
        nosec_lines: Optional[Set[int]] = None,
    ):
        self.file_path = file_path
        self.added_lines = added_lines
        self.nosec_lines = nosec_lines or set()
        self.findings: List[Finding] = []
        self.os_aliases: Set[str] = set()
        self.os_system_aliases: Set[str] = set()
        self.pickle_aliases: Set[str] = set()
        self.pickle_load_aliases: Set[str] = set()
        self.yaml_aliases: Set[str] = set()
        self.yaml_load_aliases: Set[str] = set()
        self.shadowed_modules: Set[str] = set()

    def collect_imports(self, tree: ast.AST) -> None:
        """Pre-collect module and function import aliases across the AST."""
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    local = alias.asname or alias.name.split(".")[0]
                    if alias.name == "os":
                        self.os_aliases.add(local)
                    elif alias.name in _PICKLE_MODULES:
                        self.pickle_aliases.add(local)
                    elif alias.name == "yaml":
                        self.yaml_aliases.add(local)
                    elif local in ("os", "yaml", *_PICKLE_MODULES):
                        self.shadowed_modules.add(local)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                for alias in node.names:
                    local = alias.asname or alias.name
                    if mod == "os" and alias.name == "system":
                        self.os_system_aliases.add(local)
                    elif mod in _PICKLE_MODULES and alias.name in ("load", "loads"):
                        self.pickle_load_aliases.add(local)
                    elif mod == "yaml" and alias.name in ("load", "load_all"):
                        self.yaml_load_aliases.add(local)
                    elif local in ("os", "yaml", *_PICKLE_MODULES):
                        self.shadowed_modules.add(local)

    def _emit(
        self,
        node: ast.AST,
        severity: Severity,
        title: str,
        message: str,
        rule_id: str,
    ) -> None:
        start_line = getattr(node, "lineno", 1)
        end_line = getattr(node, "end_lineno", None) or start_line
        if any(ln in self.nosec_lines for ln in range(start_line, end_line + 1)):
            return
        if self.added_lines is not None:
            intersecting = [ln for ln in range(start_line, end_line + 1) if ln in self.added_lines]
            if not intersecting:
                return
            line_number = min(intersecting)
        else:
            line_number = start_line

        self.findings.append(
            Finding(
                severity=severity,
                title=title,
                message=message,
                file_path=self.file_path,
                line_number=line_number,
                rule_id=rule_id,
            )
        )

    def _is_module_call(
        self, func: ast.Attribute, aliases: Set[str], default_names: Set[str]
    ) -> bool:
        if not isinstance(func.value, ast.Name):
            return False
        name = func.value.id
        if name in aliases:
            return True
        return name in default_names and name not in self.shadowed_modules

    def visit_Call(self, node: ast.Call):
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
            if func_name in DANGEROUS_CALLS:
                sev, rule_id, msg = DANGEROUS_CALLS[func_name]
                self._emit(
                    node,
                    severity=sev,
                    title=f"Dangerous Function Call: {func_name}()",
                    message=msg,
                    rule_id=rule_id,
                )
            elif func_name in self.os_system_aliases:
                self._emit(
                    node,
                    severity=Severity.BLOCKER,
                    title="Command Injection Risk",
                    message="os.system() invokes a subshell and risks command injection.",
                    rule_id="AST-005",
                )
            elif func_name in self.pickle_load_aliases:
                self._emit(
                    node,
                    severity=Severity.BLOCKER,
                    title="Unsafe Deserialization",
                    message="pickle.load/loads() can execute arbitrary code on untrusted data.",
                    rule_id="AST-006",
                )
            elif func_name in self.yaml_load_aliases:
                self._check_yaml_load(node)

        elif isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            # Detect subprocess.Popen / run with shell=True
            if attr in ("Popen", "run", "call", "check_output", "check_call"):
                for kw in node.keywords:
                    if (
                        kw.arg == "shell"
                        and isinstance(kw.value, ast.Constant)
                        and kw.value.value is True
                    ):
                        self._emit(
                            node,
                            severity=Severity.BLOCKER,
                            title="Command Injection Risk",
                            message=f"subprocess.{attr} called with shell=True",
                            rule_id="AST-003",
                        )
            elif attr == "system" and self._is_module_call(
                node.func, self.os_aliases, {"os"}
            ):
                self._emit(
                    node,
                    severity=Severity.BLOCKER,
                    title="Command Injection Risk",
                    message="os.system() invokes a subshell and risks command injection.",
                    rule_id="AST-005",
                )
            elif attr in ("load", "loads") and self._is_module_call(
                node.func, self.pickle_aliases, set(_PICKLE_MODULES)
            ):
                self._emit(
                    node,
                    severity=Severity.BLOCKER,
                    title="Unsafe Deserialization",
                    message=f"pickle.{attr}() can execute arbitrary code on untrusted data.",
                    rule_id="AST-006",
                )
            elif attr in ("load", "load_all") and self._is_module_call(
                node.func, self.yaml_aliases, {"yaml"}
            ):
                self._check_yaml_load(node)

        for kw in node.keywords:
            if (
                kw.arg == "verify"
                and isinstance(kw.value, ast.Constant)
                and kw.value.value is False
            ):
                self._emit(
                    node,
                    severity=Severity.BLOCKER,
                    title="TLS Verification Disabled",
                    message="TLS certificate verification disabled via verify=False.",
                    rule_id="AST-008",
                )
                break

        self.generic_visit(node)

    def _check_yaml_load(self, node: ast.Call) -> None:
        loader_expr = next((kw.value for kw in node.keywords if kw.arg == "Loader"), None)
        if loader_expr is None and len(node.args) >= 2:
            loader_expr = node.args[1]
        if not _is_safe_yaml_loader(loader_expr):
            self._emit(
                node,
                severity=Severity.BLOCKER,
                title="Unsafe YAML Deserialization",
                message="yaml.load() without SafeLoader/CSafeLoader allows arbitrary object instantiation.",
                rule_id="AST-007",
            )

    def visit_ExceptHandler(self, node: ast.ExceptHandler):
        # Detect except Exception: pass or bare except: pass
        if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
            self._emit(
                node,
                severity=Severity.IMPORTANT,
                title="Silent Exception Swallow",
                message="Silent exception handling (except: pass) hides bugs and fails silently.",
                rule_id="AST-004",
            )
        self.generic_visit(node)


class AstSecurityCheckerTool:
    """Inspects Python source code AST for security vulnerabilities and anti-patterns."""

    def scan(
        self,
        content: str,
        file_path: str = "",
        added_lines: Optional[Set[int]] = None,
    ) -> List[Finding]:
        cleaned_path = file_path.strip()
        if cleaned_path:
            if Path(cleaned_path).suffix.lower() != ".py":
                return []
        elif not _PYTHON_SNIPPET_RE.search(content):
            return []

        try:
            tree = ast.parse(content)
        except SyntaxError as e:
            err_line = e.lineno or 1
            if added_lines is not None and err_line not in added_lines:
                return []
            return [
                Finding(
                    severity=Severity.BLOCKER,
                    title="Python Syntax Error",
                    message=f"Failed to parse AST: {e.msg}",
                    file_path=file_path,
                    line_number=e.lineno,
                    rule_id="AST-000",
                )
            ]

        nosec_lines = _extract_nosec_lines(content)
        visitor = AstVisitor(
            file_path=file_path,
            added_lines=added_lines,
            nosec_lines=nosec_lines,
        )
        visitor.collect_imports(tree)
        visitor.visit(tree)
        return visitor.findings
