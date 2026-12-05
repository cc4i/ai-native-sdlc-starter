"""
ReviewAgent - Autonomous multi-pass code review orchestrator.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Tuple

from ai_sdlc.agent.gemini_reviewer import GeminiReviewer
from ai_sdlc.agent.semantic_reviewer import BaseSemanticReviewer, get_semantic_reviewer
from ai_sdlc.models.review import Finding, ReviewReport, Severity, Verdict
from ai_sdlc.tools.ast_checker import AstSecurityCheckerTool
from ai_sdlc.tools.diff_parser import DiffParser
from ai_sdlc.tools.secret_scanner import SecretScannerTool
from ai_sdlc.tools.spec_matcher import SpecComplianceTool


class ReviewAgent:
    """Orchestrates security, AST, spec compliance, and multi-provider semantic LLM tools to produce code review audits."""

    def __init__(
        self,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        self.secret_scanner = SecretScannerTool()
        self.ast_checker = AstSecurityCheckerTool()
        self.spec_matcher = SpecComplianceTool()
        self.semantic_reviewer: Optional[BaseSemanticReviewer] = get_semantic_reviewer(
            provider=provider, model=model, api_key=api_key
        )
        self.gemini_reviewer: GeminiReviewer
        if isinstance(self.semantic_reviewer, GeminiReviewer):
            self.gemini_reviewer = self.semantic_reviewer
        else:
            self.gemini_reviewer = GeminiReviewer(model=model, api_key=api_key)

    @staticmethod
    def _summarize_findings(
        findings: List[Finding], scope_suffix: str = ""
    ) -> Tuple[Verdict, str]:
        if any(f.severity == Severity.BLOCKER for f in findings):
            count = sum(1 for f in findings if f.severity == Severity.BLOCKER)
            return (
                Verdict.BLOCKED,
                f"Review BLOCKED: Found {count} blocker issue(s){scope_suffix}.",
            )
        if any(f.severity == Severity.IMPORTANT for f in findings):
            count = sum(1 for f in findings if f.severity == Severity.IMPORTANT)
            return (
                Verdict.CHANGES_REQUESTED,
                f"Changes Requested: Found {count} important issue(s){scope_suffix}.",
            )
        return (
            Verdict.PASS,
            f"Review PASSED: Zero blockers or security issues detected{scope_suffix}.",
        )

    def review_code(
        self,
        code_content: str,
        file_path: str = "diff.patch",
        spec_content: str = "",
    ) -> ReviewReport:
        findings: List[Finding] = []

        # Pass 1: Secret & Credential Scanning
        findings.extend(self.secret_scanner.scan(code_content, file_path=file_path))

        # Pass 2: AST Security & Anti-Pattern Analysis
        findings.extend(self.ast_checker.scan(code_content, file_path=file_path))

        # Pass 3: Spec Acceptance Compliance
        if spec_content:
            findings.extend(
                self.spec_matcher.scan(code_content, spec_content=spec_content, file_path=file_path)
            )

        verdict, summary = self._summarize_findings(findings)
        return ReviewReport(
            target_name=file_path,
            verdict=verdict,
            findings=findings,
            summary=summary,
        )

    def review_files(
        self,
        file_paths: List[str],
        base_dir: str = ".",
        spec_content: str = "",
    ) -> ReviewReport:
        """Reviews multiple files and aggregates findings into a single PR review report."""
        all_findings: List[Finding] = []
        files_content: Dict[str, str] = {}
        valid_files_count = 0

        for f in file_paths:
            path = Path(base_dir) / f if not Path(f).is_absolute() else Path(f)
            if path.exists() and path.is_file():
                valid_files_count += 1
                try:
                    content = path.read_text(encoding="utf-8")
                    files_content[f] = content
                    sub_report = self.review_code(
                        code_content=content,
                        file_path=f,
                        spec_content="",
                    )
                    all_findings.extend(sub_report.findings)
                except (OSError, UnicodeDecodeError):
                    continue

        if spec_content and files_content:
            all_findings.extend(
                self.spec_matcher.scan_diff(files_content, spec_content=spec_content)
            )

        verdict, summary = self._summarize_findings(
            all_findings, f" across {valid_files_count} file(s)"
        )
        target_desc = (
            f"PR Changes ({valid_files_count} files)"
            if valid_files_count > 1
            else (file_paths[0] if file_paths else "PR Diff")
        )
        return ReviewReport(
            target_name=target_desc,
            verdict=verdict,
            findings=all_findings,
            summary=summary,
        )

    def review_diff(
        self,
        diff_parser: DiffParser,
        files_content: Mapping[str, str],
        spec_content: Optional[str] = None,
        target_name: Optional[str] = None,
    ) -> ReviewReport:
        """Run hunk-scoped deterministic security/AST scans and diff-wide spec compliance."""
        findings: List[Finding] = []
        scannable_files: Dict[str, str] = {}

        for file_path, content in files_content.items():
            if "\x00" in content:
                continue
            matched_path = diff_parser.resolve_diff_path(file_path)
            if (
                matched_path is None
                or matched_path in diff_parser.deleted_files
                or matched_path in diff_parser.binary_files
            ):
                continue
            added_lines = diff_parser.get_added_lines(matched_path)
            if not added_lines:
                continue

            scannable_files[matched_path] = content
            findings.extend(
                self.secret_scanner.scan(
                    content,
                    file_path=matched_path,
                    added_lines=added_lines,
                )
            )
            if Path(matched_path).suffix.lower() == ".py":
                findings.extend(
                    self.ast_checker.scan(
                        content,
                        file_path=matched_path,
                        added_lines=added_lines,
                    )
                )

        if spec_content and scannable_files:
            findings.extend(
                self.spec_matcher.scan_diff(
                    scannable_files,
                    spec_content=spec_content,
                    diff_text=diff_parser.diff_text,
                )
            )

        scanned_count = len(scannable_files)
        verdict, summary = self._summarize_findings(
            findings, f" across {scanned_count} file(s)"
        )
        target_desc = target_name or (
            f"PR Diff ({scanned_count} files)"
            if scanned_count > 1
            else (next(iter(scannable_files)) if scanned_count == 1 else "PR Diff")
        )
        return ReviewReport(
            target_name=target_desc,
            verdict=verdict,
            findings=findings,
            summary=summary,
        )

    def render_markdown(self, report: ReviewReport) -> str:
        blockers = [f for f in report.findings if f.severity == Severity.BLOCKER]
        importants = [f for f in report.findings if f.severity == Severity.IMPORTANT]
        nits = [f for f in report.findings if f.severity == Severity.NIT]

        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        lines = [
            "# PR Review Audit Report",
            "",
            f"**Target**: `{report.target_name}`  ",
            "**Reviewer**: Autonomous AI ReviewAgent  ",
            f"**Date**: {date_str}  ",
            f"**Verdict**: `{report.verdict.value}`  ",
            "",
            "---",
            "",
            "## 1. Executive Summary",
            report.summary,
            "",
            "## 2. Findings by Severity Tier",
            "",
            f"### 🚨 Tier 1: Blocker ({len(blockers)} found)",
        ]

        if blockers:
            for b in blockers:
                loc = f" (`{b.file_path}:{b.line_number}`)" if b.line_number else ""
                lines.append(f"- **[{b.rule_id}] {b.title}**{loc}: {b.message}")
                if b.suggestion and b.suggestion.strip():
                    lines.append(f"  ```suggestion\n  {b.suggestion.strip()}\n  ```")
        else:
            lines.append("*None.*")

        lines.extend(
            [
                "",
                f"### ⚠️ Tier 2: Important ({len(importants)} found)",
            ]
        )

        if importants:
            for imp in importants:
                loc = f" (`{imp.file_path}:{imp.line_number}`)" if imp.line_number else ""
                lines.append(f"- **[{imp.rule_id}] {imp.title}**{loc}: {imp.message}")
                if imp.suggestion and imp.suggestion.strip():
                    lines.append(f"  ```suggestion\n  {imp.suggestion.strip()}\n  ```")
        else:
            lines.append("*None.*")

        capped_nits = nits[:5]
        lines.extend(
            [
                "",
                f"### 💡 Tier 3: Nit / Suggestions ({len(capped_nits)} shown, cap 5)",
            ]
        )

        if capped_nits:
            for nit in capped_nits:
                loc = f" (`{nit.file_path}:{nit.line_number}`)" if nit.line_number else ""
                lines.append(f"- {nit.title}{loc}: {nit.message}")
                if nit.suggestion and nit.suggestion.strip():
                    lines.append(f"  ```suggestion\n  {nit.suggestion.strip()}\n  ```")
        else:
            lines.append("*None.*")

        tally_line = (
            f"Blocker: {len(blockers)}, Important: {len(importants)}, Nit: {len(capped_nits)}"
        )

        lines.extend(
            [
                "",
                "---",
                "## 3. Governance Sign-Off",
                f"- **Automated Verification**: {report.verdict.value}",
                "- **Human Code Owner Sign-Off**: [ ] Required for Blocker / Production Releases",
                f"- **Severity Tally**: `{tally_line}`",
                "",
                f"*{tally_line}*",
                "",
            ]
        )

        return "\n".join(lines)
