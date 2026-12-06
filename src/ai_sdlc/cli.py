"""
Command-line interface for the Autonomous AI Code Review Agent.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from ai_sdlc import __version__
from ai_sdlc.agent.review_agent import ReviewAgent
from ai_sdlc.models.review import ReviewReport, Severity, Verdict
from ai_sdlc.tools.diff_parser import DiffParser, _normalize_diff_path
from ai_sdlc.tools.drift_detector import DriftDetector
from ai_sdlc.tools.github_publisher import GitHubReviewPublisher
from ai_sdlc.tools.spec_matcher import discover_branch_spec

_DIFF_EXCLUDED_PREFIXES = ("tests/", "docs/")


class _DeprecatedStrictFlagAction(argparse.Action):
    """Forward the hidden deprecated strict flag to strict_semantic_important."""

    def __init__(self, option_strings, dest, **kwargs):
        super().__init__(option_strings, dest, nargs=0, **kwargs)

    def __call__(self, parser, namespace, values, option_string=None):
        print(
            "warning: --strict-semantic-consider is deprecated; use --strict-semantic-important",
            file=sys.stderr,
        )
        setattr(namespace, self.dest, True)


def merge_semantic_report(
    report: ReviewReport,
    semantic_report: Optional[ReviewReport],
    *,
    strict_semantic_important: bool = False,
) -> ReviewReport:
    """Merge Pass 2 semantic findings into Pass 1 report without blocking on Important by default."""
    if not semantic_report or not semantic_report.findings:
        return report

    report.findings.extend(semantic_report.findings)
    if any(f.severity == Severity.BLOCKER for f in semantic_report.findings):
        report.verdict = Verdict.BLOCKED
        if report.summary.startswith("Review PASSED"):
            report.summary = "Review BLOCKED: Pass 2 semantic reviewer flagged blocker issue(s)."
        return report

    advisory_count = sum(1 for f in semantic_report.findings if f.severity == Severity.IMPORTANT)
    if advisory_count and report.verdict == Verdict.PASS:
        if strict_semantic_important:
            report.verdict = Verdict.CHANGES_REQUESTED
            report.summary = (
                f"Changes Requested: Strict semantic Important gate flagged {advisory_count} "
                "advisory finding(s)."
            )
        else:
            report.summary = (
                f"{report.summary} ({advisory_count} non-blocking advisory suggestion(s) from Pass 2)."
            )
    return report


def get_git_diff_files(base_ref: str = "origin/main") -> List[str]:
    """Gets list of modified non-deleted files compared to base ref."""
    try:
        cmd = ["git", "diff", "--name-only", "--diff-filter=ACMRTUXB", f"{base_ref}...HEAD"]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            cmd = ["git", "diff", "--name-only", "--diff-filter=ACMRTUXB", "main...HEAD"]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)

        files = [f.strip() for f in res.stdout.splitlines() if f.strip()]
        return files
    except Exception:
        return []


def get_git_diff_text(base_ref: str = "origin/main") -> str:
    """Gets unified git diff text compared to base ref."""
    try:
        cmd = ["git", "diff", f"{base_ref}...HEAD"]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0 or not res.stdout.strip():
            cmd = ["git", "diff", "main...HEAD"]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        return res.stdout
    except Exception:
        return ""


def get_git_branch() -> str:
    """Returns the current git branch name, or empty string when unavailable."""
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
    return ""


def _is_diff_excluded_path(rel_path: str) -> bool:
    norm = _normalize_diff_path(rel_path)
    return norm.startswith(_DIFF_EXCLUDED_PREFIXES)


def _read_text_files(
    candidate_paths: Sequence[str],
    diff_parser: DiffParser,
    repo_root: Optional[Path] = None,
) -> Dict[str, str]:
    root = (repo_root or Path.cwd()).resolve()
    files_content: Dict[str, str] = {}
    seen: set[str] = set()

    for raw_path in candidate_paths:
        norm = _normalize_diff_path(raw_path)
        if not norm or norm in seen or _is_diff_excluded_path(norm):
            continue
        seen.add(norm)
        if norm in diff_parser.deleted_files or norm in diff_parser.binary_files:
            continue

        target = Path(norm) if Path(norm).is_absolute() else (root / norm)
        try:
            resolved = target.resolve()
        except OSError:
            continue
        if not Path(norm).is_absolute() and not resolved.is_relative_to(root):
            continue
        if not resolved.is_file():
            continue

        try:
            raw_bytes = resolved.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw_bytes:
            continue
        try:
            files_content[norm] = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            continue

    return files_content


def _resolve_spec_content(
    spec_arg: Optional[str],
    *,
    changed_files: Sequence[str] = (),
) -> str:
    if not spec_arg:
        return ""
    if spec_arg == "auto":
        discovered = discover_branch_spec(
            Path.cwd(),
            changed_files=changed_files,
            branch_name=get_git_branch(),
        )
        if discovered is not None and discovered.is_file():
            return discovered.read_text(encoding="utf-8")
        return ""

    spec_path = Path(spec_arg)
    if spec_path.exists() and spec_path.is_file():
        return spec_path.read_text(encoding="utf-8")
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Autonomous AI Code Review & Security Auditor Agent"
    )
    parser.add_argument("--version", action="version", version=f"ai-sdlc {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. Review single file command
    review_parser = subparsers.add_parser("review", help="Review a file or diff snippet")
    review_parser.add_argument("target", help="Path to file or diff to review")
    review_parser.add_argument(
        "--spec", help="Path to spec.md file or 'auto' for branch spec discovery", default=None
    )
    review_parser.add_argument("--output", help="Path to output markdown report", default=None)

    # 2. Review PR diff command
    review_pr_parser = subparsers.add_parser(
        "review-pr", help="Review entire PR diff against base branch"
    )
    review_pr_parser.add_argument(
        "--base", help="Base branch (default: origin/main)", default="origin/main"
    )
    review_pr_parser.add_argument(
        "--files", nargs="*", help="Explicit list of files to review", default=None
    )
    review_pr_parser.add_argument(
        "--spec", help="Path to spec.md file or 'auto' for branch spec discovery", default=None
    )
    review_pr_parser.add_argument("--output", help="Path to output markdown report", default=None)
    review_pr_parser.add_argument(
        "--inline-json", help="Path to output GitHub PR review JSON payload", default=None
    )
    review_pr_parser.add_argument(
        "--provider",
        choices=["gemini", "claude", "openai", "ollama", "auto"],
        default=None,
        help="LLM provider for semantic review (gemini, claude, openai, ollama, auto)",
    )
    review_pr_parser.add_argument(
        "--use-gemini", action="store_true", help="Enable semantic review with Gemini 3.8 Flash"
    )
    review_pr_parser.add_argument(
        "--semantic",
        action="store_true",
        help="Enable semantic review with configured LLM provider",
    )
    review_pr_parser.add_argument(
        "--strict-semantic-important",
        dest="strict_semantic_important",
        action="store_true",
        help="Escalate semantic 'Important' findings to blocking CHANGES_REQUESTED (advisory by default)",
    )
    review_pr_parser.add_argument(
        "--strict-semantic-consider",
        dest="strict_semantic_important",
        action=_DeprecatedStrictFlagAction,
        default=argparse.SUPPRESS,
        help=argparse.SUPPRESS,
    )
    review_pr_parser.add_argument("--model", help="LLM model name (optional)", default=None)
    review_pr_parser.add_argument(
        "--fail-on-semantic-error",
        action="store_true",
        help="Exit 2 when configured semantic review provider fails or lacks explicit credentials",
    )
    review_pr_parser.add_argument(
        "--commit-id",
        default=None,
        help="PR head commit SHA to anchor review comments and dismiss superseded bot reviews",
    )
    review_pr_parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish PR review to GitHub API and dismiss/outdate superseded bot reviews",
    )
    review_pr_parser.add_argument(
        "--pr-number",
        type=int,
        default=None,
        help="Pull request number (defaults to PR_NUMBER environment variable)",
    )
    review_pr_parser.add_argument(
        "--repo",
        default=None,
        help="GitHub owner/repo slug (defaults to GITHUB_REPOSITORY environment variable)",
    )

    # 3. Deterministic Stage 6 spec-vs-code drift audit command
    drift_parser = subparsers.add_parser(
        "drift", help="Audit approved specs against live code and architectural boundaries"
    )
    drift_parser.add_argument(
        "--repo-root",
        default=".",
        help="Repository root directory (default: current directory)",
    )
    drift_parser.add_argument(
        "--guard-config",
        default=None,
        help="Path to guard config JSON (defaults to sdlc-guard.json or .sdlc/guard.json)",
    )
    drift_parser.add_argument(
        "--format",
        choices=["markdown", "text", "json"],
        default="markdown",
        help="Output format (default: markdown)",
    )
    drift_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON drift report (overrides --format)",
    )
    drift_parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 when drift errors are found",
    )
    drift_parser.add_argument(
        "--fail-on-warnings",
        action="store_true",
        help="Treat warnings as failures under --strict (exit 1 when summary.total > 0)",
    )

    args = parser.parse_args()

    if args.command == "drift":
        try:
            detector = DriftDetector(
                repo_root=args.repo_root,
                guard_config=args.guard_config,
            )
            drift_report = detector.scan(
                strict=bool(args.strict),
                fail_on_warnings=bool(args.fail_on_warnings),
            )
        except (OSError, ValueError) as exc:
            print(f"drift: ERROR: {exc}", file=sys.stderr)
            sys.exit(2)

        if args.json or args.format == "json":
            print(json.dumps(drift_report.to_dict(), indent=2))
        elif args.format == "text":
            print(drift_report.to_text())
        else:
            print(drift_report.to_markdown())

        if args.strict and not drift_report.passed:
            sys.exit(1)
        sys.exit(0)

    provider: Optional[str] = getattr(args, "provider", None)
    if getattr(args, "use_gemini", False):
        provider = "gemini"
    model_name: Optional[str] = getattr(args, "model", None)
    agent = ReviewAgent(provider=provider, model=model_name)

    if args.command == "review":
        target_path = Path(args.target)
        if not target_path.exists():
            print(f"❌ Error: File '{args.target}' does not exist.")
            sys.exit(2)

        spec_content = _resolve_spec_content(args.spec, changed_files=[str(target_path)])
        code_content = target_path.read_text(encoding="utf-8")
        report = agent.review_code(
            code_content=code_content,
            file_path=str(target_path),
            spec_content=spec_content,
        )

    else:
        # args.command == "review-pr"
        diff_text = get_git_diff_text(base_ref=args.base)
        diff_parser = DiffParser(diff_text)

        if args.files:
            code_files = list(args.files)
            all_changed_for_spec = list(args.files)
            spec_content = _resolve_spec_content(args.spec, changed_files=all_changed_for_spec)
            report = agent.review_files(
                file_paths=code_files,
                spec_content=spec_content,
            )
        else:
            git_changed = get_git_diff_files(base_ref=args.base)
            all_changed_for_spec = list(dict.fromkeys([*git_changed, *diff_parser.changed_files()]))
            # Discover spec BEFORE tests/ and docs/ exclusions so docs/plans/* changes resolve specs
            spec_content = _resolve_spec_content(args.spec, changed_files=all_changed_for_spec)

            files_content = _read_text_files(all_changed_for_spec, diff_parser=diff_parser)
            if not files_content and not diff_text.strip():
                report = ReviewReport(
                    target_name="PR Diff (Non-code files)",
                    verdict=Verdict.PASS,
                    findings=[],
                    summary="Review PASSED: No source code modifications detected in this PR.",
                )
            else:
                report = agent.review_diff(
                    diff_parser=diff_parser,
                    files_content=files_content,
                    spec_content=spec_content or None,
                )

        # Pass 2: Optional multi-provider semantic analysis (Gemini, Claude, OpenAI, Ollama)
        enable_semantic = (
            getattr(args, "use_gemini", False)
            or getattr(args, "semantic", False)
            or (getattr(args, "provider", None) is not None)
        )
        explicit_provider = (
            provider
            if provider is not None and provider.lower() not in ("auto", "")
            else None
        )
        fail_on_sem_err = bool(getattr(args, "fail_on_semantic_error", False))
        reviewer = agent.semantic_reviewer

        if enable_semantic and diff_text.strip():
            if reviewer is None or not reviewer.is_available():
                if explicit_provider is not None and fail_on_sem_err:
                    print(
                        f"❌ Semantic review error: {explicit_provider} provider credentials "
                        "or configuration missing.",
                        file=sys.stderr,
                    )
                    sys.exit(2)
            else:
                review_policy = ""
                policy_file = Path("REVIEW.md")
                if policy_file.exists():
                    review_policy = policy_file.read_text(encoding="utf-8")

                semantic_report = reviewer.review_diff(
                    diff_text=diff_text,
                    review_policy=review_policy,
                    spec_content=spec_content,
                )
                sem_err = getattr(reviewer, "last_error", None)
                if sem_err:
                    if fail_on_sem_err:
                        print(f"❌ Semantic review failed: {sem_err}", file=sys.stderr)
                        sys.exit(2)
                    print(f"warning: Semantic review failed: {sem_err}", file=sys.stderr)
                else:
                    report = merge_semantic_report(
                        report,
                        semantic_report,
                        strict_semantic_important=getattr(
                            args, "strict_semantic_important", False
                        ),
                    )

        commit_id: Optional[str] = getattr(args, "commit_id", None) or os.environ.get("GITHUB_SHA")
        publisher = GitHubReviewPublisher()
        payload: Optional[dict[str, object]] = None

        if args.inline_json:
            payload = publisher.build_review_payload(
                report=report, diff_parser=diff_parser, commit_id=commit_id
            )
            out_json = Path(args.inline_json)
            out_json.parent.mkdir(parents=True, exist_ok=True)
            out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            print(f"📦 Inline review payload written to: {out_json}")

        if getattr(args, "publish", False):
            token = os.environ.get("GITHUB_TOKEN", "").strip()
            repo_slug = (
                getattr(args, "repo", None) or os.environ.get("GITHUB_REPOSITORY", "")
            ).strip()
            pr_arg = getattr(args, "pr_number", None)
            pr_raw = str(pr_arg) if pr_arg is not None else os.environ.get("PR_NUMBER", "").strip()

            if not token or "/" not in repo_slug or not pr_raw.isdigit():
                print(
                    "warning: --publish requested without GITHUB_TOKEN, GITHUB_REPOSITORY, "
                    "or PR_NUMBER; skipping GitHub PR publish.",
                    file=sys.stderr,
                )
            else:
                owner, repo_name = repo_slug.split("/", 1)
                pr_num = int(pr_raw)
                if payload is None:
                    payload = publisher.build_review_payload(
                        report=report, diff_parser=diff_parser, commit_id=commit_id
                    )
                if commit_id:
                    publisher.dismiss_stale_reviews(
                        owner=owner,
                        repo=repo_name,
                        pr_number=pr_num,
                        current_commit_id=commit_id,
                        token=token,
                    )
                publisher.publish_review(
                    owner=owner,
                    repo=repo_name,
                    pr_number=pr_num,
                    payload=payload,
                    token=token,
                )

    md_output = agent.render_markdown(report)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md_output, encoding="utf-8")
        print(f"📄 Audit report written to: {out_path}")
    else:
        print(md_output)

    if report.verdict == Verdict.PASS:
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
