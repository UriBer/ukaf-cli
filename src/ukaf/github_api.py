"""Fetch pull requests from the GitHub REST API and normalize them.

Offline runs use a JSON fixture instead. This module is only on the live path.
The token is read from the environment and is never written into the report.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Iterator

from ukaf.delivery import Pull, pull_from_dict

API = "https://api.github.com"
LINK_RE = re.compile(r'<([^>]+)>;\s*rel="([^"]+)"')
AGENT_HINT = re.compile(r"\b(?:bc-[0-9a-fA-F-]{8,}|agent-[a-z0-9][a-z0-9-]*)\b")


class GitHubError(RuntimeError):
    pass


def fetch_pulls(
    repos: list[str],
    *,
    token: str | None = None,
    since: str | None = None,
    until: str | None = None,
    max_pulls: int = 30,
    timeout: float = 30,
) -> list[Pull]:
    auth = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not auth:
        raise GitHubError("Set GITHUB_TOKEN or GH_TOKEN, or pass --github-fixture for an offline run.")
    pulls: list[Pull] = []
    for repo in repos:
        pulls.extend(_repo_pulls(repo, auth, since=since, until=until, max_pulls=max_pulls, timeout=timeout))
    return pulls


def _repo_pulls(
    repo: str,
    token: str,
    *,
    since: str | None,
    until: str | None,
    max_pulls: int,
    timeout: float,
) -> list[Pull]:
    owner_repo = repo.strip().removeprefix("https://github.com/").strip("/")
    if owner_repo.count("/") != 1:
        raise GitHubError(f"expected owner/name, got {repo!r}")
    collected: list[Pull] = []
    url = f"{API}/repos/{owner_repo}/pulls?state=closed&sort=updated&direction=desc&per_page=50"
    while url and len(collected) < max_pulls:
        payload, next_url = _get_json(url, token, timeout)
        if not isinstance(payload, list):
            raise GitHubError(f"unexpected pulls payload for {owner_repo}")
        for item in payload:
            if len(collected) >= max_pulls:
                break
            merged = item.get("merged_at")
            created = item.get("created_at") or ""
            if since and (merged or created) < since:
                # Updated-desc means once we are past the window we can stop.
                if (item.get("updated_at") or "") < since:
                    url = ""
                    break
                continue
            if until and created > until:
                continue
            if not merged and not item.get("closed_at"):
                continue
            number = int(item["number"])
            detail = _as_dict(_get_json(f"{API}/repos/{owner_repo}/pulls/{number}", token, timeout)[0])
            commits = _as_list(
                _get_json(
                    f"{API}/repos/{owner_repo}/pulls/{number}/commits?per_page=100",
                    token,
                    timeout,
                )[0]
            )
            files = _as_list(
                _get_json(
                    f"{API}/repos/{owner_repo}/pulls/{number}/files?per_page=100",
                    token,
                    timeout,
                )[0]
            )
            head = ((detail.get("head") or {}) if isinstance(detail.get("head"), dict) else {}).get("sha")
            checks: list[dict] = []
            if head:
                check_doc = _as_dict(
                    _get_json(
                        f"{API}/repos/{owner_repo}/commits/{head}/check-runs?per_page=100",
                        token,
                        timeout,
                    )[0]
                )
                checks = [row for row in _as_list(check_doc.get("check_runs")) if isinstance(row, dict)]
            deployments = _deployments_for(owner_repo, head, token, timeout) if head else []
            issue_created = _linked_issue_created(owner_repo, detail, token, timeout)
            collected.append(
                pull_from_dict(
                    owner_repo,
                    _to_fixture(detail, commits, files, checks, deployments, issue_created),
                )
            )
        url = next_url if url else ""
    return collected


def _deployments_for(repo: str, sha: str, token: str, timeout: float) -> list[dict]:
    listing = _as_list(_get_json(f"{API}/repos/{repo}/deployments?sha={sha}&per_page=20", token, timeout)[0])
    rows: list[dict] = []
    for deploy in listing:
        if not isinstance(deploy, dict):
            continue
        statuses = _as_list(
            _get_json(
                f"{API}/repos/{repo}/deployments/{deploy['id']}/statuses?per_page=10",
                token,
                timeout,
            )[0]
        )
        state = "pending"
        updated = deploy.get("updated_at") or deploy.get("created_at")
        for status in statuses:
            if isinstance(status, dict):
                state = str(status.get("state") or state)
                updated = status.get("created_at") or updated
                break
        rows.append(
            {
                "environment": deploy.get("environment") or "production",
                "state": state,
                "created_at": deploy.get("created_at"),
                "updated_at": updated,
            }
        )
    return rows


def _linked_issue_created(repo: str, pull: dict, token: str, timeout: float) -> str | None:
    body = str(pull.get("body") or "")
    match = re.search(r"(?:fix(?:es|ed)?|clos(?:es|ed)|resolv(?:es|ed))\s+#(\d+)", body, re.I)
    if not match:
        return None
    number = match.group(1)
    try:
        issue = _as_dict(_get_json(f"{API}/repos/{repo}/issues/{number}", token, timeout)[0])
    except GitHubError:
        return None
    if "pull_request" in issue:
        return None
    created = issue.get("created_at")
    return str(created) if created else None


def _to_fixture(
    pull: dict,
    commits: list,
    files: list,
    checks: list,
    deployments: list,
    issue_created: str | None,
) -> dict:
    user = pull.get("user") or {}
    author = user.get("login") if isinstance(user, dict) else "unknown"
    base = pull.get("base") or {}
    messages = []
    commit_rows = []
    for commit in commits:
        if not isinstance(commit, dict):
            continue
        commit_info = commit.get("commit") or {}
        message = ""
        if isinstance(commit_info, dict):
            message = str(commit_info.get("message") or "")
            author_block = commit_info.get("author") or {}
            when = author_block.get("date") if isinstance(author_block, dict) else None
        else:
            when = None
        messages.append(message)
        if when:
            commit_rows.append({"committed_at": when, "message": message})
    blob = "\n".join([str(pull.get("body") or ""), *messages])
    agent_ids = sorted(set(AGENT_HINT.findall(blob)))
    file_rows = []
    for item in files:
        if not isinstance(item, dict):
            continue
        file_rows.append(
            {
                "filename": item.get("filename"),
                "additions": item.get("additions") or 0,
                "deletions": item.get("deletions") or 0,
                "status": item.get("status") or "modified",
            }
        )
    check_rows = []
    for item in checks:
        if not isinstance(item, dict):
            continue
        check_rows.append(
            {
                "name": item.get("name"),
                "conclusion": item.get("conclusion"),
                "started_at": item.get("started_at"),
                "completed_at": item.get("completed_at"),
            }
        )
    return {
        "number": pull.get("number"),
        "title": pull.get("title"),
        "url": pull.get("html_url"),
        "author": author,
        "created_at": pull.get("created_at"),
        "merged_at": pull.get("merged_at"),
        "closed_at": pull.get("closed_at"),
        "base_ref": base.get("ref") if isinstance(base, dict) else "main",
        "issue_created_at": issue_created,
        "body": pull.get("body") or "",
        "agent_ids": agent_ids,
        "reverted": _looks_reverted(str(pull.get("title") or "")),
        "commits": commit_rows,
        "check_runs": check_rows,
        "deployments": deployments,
        "files": file_rows,
    }


def _looks_reverted(title: str) -> bool:
    return bool(re.match(r"revert\b", title.strip(), re.I))


def _get_json(url: str, token: str, timeout: float) -> tuple[object, str]:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "ukaf-cli",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            link = response.headers.get("Link") or ""
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise GitHubError(f"GitHub {exc.code} for {url.split('?')[0]}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise GitHubError(f"GitHub request failed: {exc.reason}") from exc
    next_url = ""
    for target, rel in LINK_RE.findall(link):
        if rel == "next":
            next_url = target
    return json.loads(body), next_url


def _as_dict(value: object) -> dict:
    if isinstance(value, dict):
        return value
    raise GitHubError("expected a JSON object from GitHub")


def _as_list(value: object) -> list:
    if isinstance(value, list):
        return value
    return []


def redact_token(text: str) -> str:
    """Drop anything that looks like a token before it reaches a report or log."""
    return re.sub(r"gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+", "[token]", text)


def iter_repos(values: list[str]) -> Iterator[str]:
    for value in values:
        yield value.strip()
