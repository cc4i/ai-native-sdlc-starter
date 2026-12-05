"""
GitHub Pull Request Review Publisher & Formatter.
Constructs batch inline comments and summary payloads for GitHub's Pull Request Review API,
and dismisses or outdates superseded bot reviews on new commits.
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from ai_sdlc.models.review import Finding, ReviewReport, Severity
from ai_sdlc.tools.diff_parser import DiffParser, _normalize_diff_path

AI_REVIEW_MARKER = "<!-- ai-sdlc-review -->"


def _sanitize_error(exc: Exception, token: str) -> str:
    """Return concise error text with any bearer token scrubbed."""
    if isinstance(exc, urllib.error.HTTPError):
        raw = f"HTTP {exc.code}: {exc.reason}"
    elif isinstance(exc, urllib.error.URLError):
        raw = f"URLError: {exc.reason}"
    else:
        raw = f"{type(exc).__name__}: {exc}"
    if token:
        for secret in dict.fromkeys((token, token.strip())):
            if secret:
                raw = raw.replace(secret, "[REDACTED]")
    return raw


def _validate_api_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise ValueError(f"Unsupported GitHub API URL: {url!r}")
    return url.rstrip("/")


class GitHubReviewPublisher:
    """Formats review findings into GitHub PR Review payloads and manages bot review lifecycle."""

    def __init__(self, nit_cap: int = 5):
        self.nit_cap = nit_cap

    def calculate_tally(self, findings: List[Finding]) -> Dict[str, int]:
        """
        Calculates the standardized machine-readable severity tally:
        - Blocker (Critical / Blocking)
        - Important (Architectural / Significant)
        - Nit (Style / Minor, capped at nit_cap)
        """
        blocker_count = 0
        important_count = 0
        nit_count = 0

        for f in findings:
            if f.severity == Severity.BLOCKER:
                blocker_count += 1
            elif f.severity == Severity.IMPORTANT:
                important_count += 1
            elif f.severity == Severity.NIT:
                nit_count += 1

        capped_nits = min(nit_count, max(0, self.nit_cap))
        return {
            "blocker": blocker_count,
            "important": important_count,
            "nit": capped_nits,
        }

    def format_tally_line(self, findings: List[Finding]) -> str:
        """Returns the machine-readable tally line: Blocker: n, Important: n, Nit: n"""
        t = self.calculate_tally(findings)
        return f"Blocker: {t['blocker']}, Important: {t['important']}, Nit: {t['nit']}"

    def build_inline_comment_body(self, finding: Finding) -> str:
        """Formats an inline diff review comment with optional 1-click suggestion block."""
        badge = (
            "🚨 Blocker"
            if finding.severity == Severity.BLOCKER
            else ("⚠️ Important" if finding.severity == Severity.IMPORTANT else "💡 Nit")
        )
        body = f"### {badge}: {finding.title}\n\n{finding.message}"
        if finding.rule_id:
            body += f"\n\n*Rule: `{finding.rule_id}`*"

        if finding.suggestion and finding.suggestion.strip():
            body += f"\n\n```suggestion\n{finding.suggestion.strip()}\n```"

        return body

    def build_review_payload(
        self,
        report: ReviewReport,
        diff_parser: DiffParser,
        commit_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Constructs a payload suitable for:
        POST /repos/{owner}/{repo}/pulls/{pull_number}/reviews
        """
        inline_findings, summary_findings = diff_parser.partition_findings(report.findings)

        remaining_nits = max(0, self.nit_cap)
        comments: List[Dict[str, Any]] = []
        for f in inline_findings:
            if f.severity == Severity.NIT:
                if remaining_nits <= 0:
                    continue
                remaining_nits -= 1
            resolved_path = diff_parser.resolve_diff_path(f.file_path) or _normalize_diff_path(
                f.file_path
            )
            comments.append(
                {
                    "path": resolved_path,
                    "line": f.line_number,
                    "side": "RIGHT",
                    "body": self.build_inline_comment_body(f),
                }
            )

        capped_summary: List[Finding] = []
        for sf in summary_findings:
            if sf.severity == Severity.NIT:
                if remaining_nits <= 0:
                    continue
                remaining_nits -= 1
            capped_summary.append(sf)

        # Build main review body with deterministic ownership marker
        tally_line = self.format_tally_line(report.findings)
        body_lines = [
            AI_REVIEW_MARKER,
            "# PR Review Audit Report",
            "",
            f"**Target**: `{report.target_name}`",
            f"**Verdict**: `{report.verdict.value}`",
            f"**Tally**: `{tally_line}`",
            "",
            f"{report.summary or 'Automated AI Code Review completed.'}",
            "",
        ]

        if capped_summary:
            body_lines.append("## Additional Findings (File / Global Scope)")
            for sf in capped_summary:
                sev_icon = (
                    "🚨"
                    if sf.severity == Severity.BLOCKER
                    else ("⚠️" if sf.severity == Severity.IMPORTANT else "💡")
                )
                loc = (
                    f" (`{sf.file_path}:{sf.line_number}`)"
                    if sf.line_number
                    else f" (`{sf.file_path}`)"
                )
                body_lines.append(f"- {sev_icon} **{sf.title}**{loc}: {sf.message}")
            body_lines.append("")

        body_lines.append("---")
        body_lines.append(f"*{tally_line}*")

        payload: Dict[str, Any] = {
            "body": "\n".join(body_lines),
            "event": "COMMENT",  # Strictly advisory, human decides merge
            "comments": comments,
        }

        if commit_id:
            payload["commit_id"] = commit_id

        return payload

    def _github_json_request(
        self,
        url: str,
        token: str,
        *,
        method: str = "GET",
        payload: Optional[Dict[str, Any]] = None,
        timeout: int = 30,
    ) -> Any:
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "ai-sdlc",
        }
        data: Optional[bytes] = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def _minimize_commented_review(
        self,
        *,
        api_base: str,
        graphql_url: str,
        owner: str,
        repo: str,
        pr_number: int,
        review: Dict[str, Any],
        current_commit_id: str,
        token: str,
    ) -> bool:
        review_id = review.get("id")
        node_id = review.get("node_id")
        existing_body = str(review.get("body") or "")
        short_sha = current_commit_id[:12]

        if node_id:
            gql_payload = {
                "query": (
                    "mutation($id: ID!) { "
                    "minimizeComment(input: {subjectId: $id, classifier: OUTDATED}) { "
                    "minimizedComment { isMinimized } } }"
                ),
                "variables": {"id": node_id},
            }
            try:
                gql_resp = self._github_json_request(
                    graphql_url, token, method="POST", payload=gql_payload
                )
                if isinstance(gql_resp, dict) and not gql_resp.get("errors"):
                    minimized = (
                        gql_resp.get("data", {})
                        .get("minimizeComment", {})
                        .get("minimizedComment", {})
                        .get("isMinimized")
                    )
                    if minimized is True:
                        return True
            except urllib.error.HTTPError as exc:
                if exc.code == 403:
                    raise
            except Exception as exc:
                print(
                    f"warning: GraphQL minimize failed for review {review_id}: "
                    f"{_sanitize_error(exc, token)}",
                    file=sys.stderr,
                )

        if review_id is None:
            return False

        # Fallback for non-minimizable PullRequestReview nodes: update body cleanly
        outdated_banner = f"[Outdated — superseded by commit {short_sha}]"
        if outdated_banner in existing_body:
            new_body = existing_body
        elif existing_body.startswith(AI_REVIEW_MARKER):
            rest = existing_body[len(AI_REVIEW_MARKER) :].lstrip("\n")
            new_body = f"{AI_REVIEW_MARKER}\n{outdated_banner}\n\n{rest}"
        else:
            new_body = f"{AI_REVIEW_MARKER}\n{outdated_banner}\n\n{existing_body}"

        put_url = f"{api_base}/repos/{owner}/{repo}/pulls/{pr_number}/reviews/{review_id}"
        try:
            self._github_json_request(
                put_url,
                token,
                method="PUT",
                payload={"body": new_body},
            )
            return True
        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                raise
            print(
                f"warning: Could not mark review {review_id} outdated: {_sanitize_error(exc, token)}",
                file=sys.stderr,
            )
            return False
        except Exception as exc:
            print(
                f"warning: Could not mark review {review_id} outdated: {_sanitize_error(exc, token)}",
                file=sys.stderr,
            )
            return False

    def dismiss_stale_reviews(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        current_commit_id: str,
        token: str,
        *,
        api_base: str = "https://api.github.com",
        graphql_url: Optional[str] = None,
    ) -> int:
        """
        Dismiss or outdate superseded bot reviews matching AI_REVIEW_MARKER.
        Handles >100 review pagination, REST dismissals for CHANGES_REQUESTED/APPROVED,
        GraphQL minimizeComment(OUTDATED) with PUT fallback for COMMENTED, and HTTP 403 tolerance.
        """
        if not owner or not repo or pr_number <= 0 or not current_commit_id or not token:
            return 0

        base_url = _validate_api_url(api_base)
        gql_endpoint = _validate_api_url(graphql_url) if graphql_url else f"{base_url}/graphql"

        all_reviews: List[Dict[str, Any]] = []
        page = 1
        max_pages = 100
        try:
            while page <= max_pages:
                list_url = (
                    f"{base_url}/repos/{owner}/{repo}/pulls/{pr_number}/reviews"
                    f"?per_page=100&page={page}"
                )
                batch = self._github_json_request(list_url, token, method="GET")
                if not isinstance(batch, list) or not batch:
                    break
                all_reviews.extend(item for item in batch if isinstance(item, dict))
                if len(batch) < 100:
                    break
                page += 1
        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                print(
                    f"warning: GitHub API returned HTTP 403 reading reviews for PR #{pr_number}; "
                    "skipping stale review cleanup.",
                    file=sys.stderr,
                )
                return 0
            print(
                f"warning: Failed listing reviews for PR #{pr_number}: {_sanitize_error(exc, token)}",
                file=sys.stderr,
            )
            return 0
        except Exception as exc:
            print(
                f"warning: Failed listing reviews for PR #{pr_number}: {_sanitize_error(exc, token)}",
                file=sys.stderr,
            )
            return 0

        short_sha = current_commit_id[:12]
        cleaned_count = 0
        for rev in all_reviews:
            body = str(rev.get("body") or "")
            if AI_REVIEW_MARKER not in body:
                continue
            if rev.get("commit_id") == current_commit_id:
                continue

            state = str(rev.get("state") or "").upper()
            review_id = rev.get("id")
            if state in ("CHANGES_REQUESTED", "APPROVED") and review_id is not None:
                dismiss_url = (
                    f"{base_url}/repos/{owner}/{repo}/pulls/{pr_number}/reviews/"
                    f"{review_id}/dismissals"
                )
                try:
                    self._github_json_request(
                        dismiss_url,
                        token,
                        method="PUT",
                        payload={"message": f"Superseded by commit {short_sha}"},
                    )
                    cleaned_count += 1
                except urllib.error.HTTPError as exc:
                    if exc.code == 403:
                        print(
                            f"warning: GitHub API returned HTTP 403 dismissing review {review_id}; "
                            "skipping remaining stale cleanup.",
                            file=sys.stderr,
                        )
                        return cleaned_count
                    print(
                        f"warning: Could not dismiss review {review_id}: {_sanitize_error(exc, token)}",
                        file=sys.stderr,
                    )
                except Exception as exc:
                    print(
                        f"warning: Could not dismiss review {review_id}: {_sanitize_error(exc, token)}",
                        file=sys.stderr,
                    )
            elif state == "COMMENTED":
                try:
                    if self._minimize_commented_review(
                        api_base=base_url,
                        graphql_url=gql_endpoint,
                        owner=owner,
                        repo=repo,
                        pr_number=pr_number,
                        review=rev,
                        current_commit_id=current_commit_id,
                        token=token,
                    ):
                        cleaned_count += 1
                except urllib.error.HTTPError as exc:
                    if exc.code == 403:
                        print(
                            f"warning: GitHub API returned HTTP 403 outdating review {review_id}; "
                            "skipping remaining stale cleanup.",
                            file=sys.stderr,
                        )
                        return cleaned_count
                    print(
                        f"warning: Could not outdate review {review_id}: {_sanitize_error(exc, token)}",
                        file=sys.stderr,
                    )

        return cleaned_count

    def publish_review(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        payload: Dict[str, Any],
        token: str,
        *,
        api_base: str = "https://api.github.com",
    ) -> Optional[Dict[str, Any]]:
        """Publish review payload to GitHub PR Reviews API, tolerating 403 fork tokens."""
        if not owner or not repo or pr_number <= 0 or not token:
            return None

        base_url = _validate_api_url(api_base)
        post_url = f"{base_url}/repos/{owner}/{repo}/pulls/{pr_number}/reviews"
        try:
            resp = self._github_json_request(post_url, token, method="POST", payload=payload)
            return resp if isinstance(resp, dict) else {}
        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                print(
                    f"warning: GitHub API returned HTTP 403 publishing review on PR #{pr_number}; "
                    "continuing without remote comment.",
                    file=sys.stderr,
                )
                return None
            print(
                f"warning: Failed publishing PR #{pr_number} review: {_sanitize_error(exc, token)}",
                file=sys.stderr,
            )
            return None
        except Exception as exc:
            print(
                f"warning: Failed publishing PR #{pr_number} review: {_sanitize_error(exc, token)}",
                file=sys.stderr,
            )
            return None
