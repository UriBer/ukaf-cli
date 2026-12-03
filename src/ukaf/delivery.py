"""Pull-request facts, whether they came from a JSON fixture or the GitHub API.

Both paths normalize into the same records. SLOC excludes lockfiles and generated
paths so a dependency bump does not become an XL feature.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ukaf.timeutil import parse_time

# Filenames (case-insensitive) that are lockfiles, not hand-written code.
LOCKFILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "npm-shrinkwrap.json",
    "cargo.lock",
    "poetry.lock",
    "pipfile.lock",
    "uv.lock",
    "bun.lock",
    "gemfile.lock",
    "composer.lock",
    "go.sum",
    "packages.lock.json",
    "podfile.lock",
    "cartfile.resolved",
    "mix.lock",
    "flake.lock",
    "pubspec.lock",
}

# Substrings matched against the full path, lowercased.
GENERATED_MARKERS = (
    "/node_modules/",
    "/vendor/",
    "/dist/",
    "/build/",
    "/generated/",
    "/coverage/",
    ".min.js",
    ".min.css",
    ".pb.go",
    ".pb.ts",
    "_pb2.py",
    ".generated.",
    ".g.dart",
)

AGENT_RE = re.compile(r"\b(bc-[0-9a-fA-F-]{8,}|agent-[A-Za-z0-9][A-Za-z0-9-]*)\b")

# Complexity rubric. A feature takes the higher tier of the two columns.
# Hand-written SLOC is additions + deletions on files that are not lockfiles
# or generated. Counted files are those same paths.
#
# | Tier | Hand-written SLOC | Counted files |
# | S    | under 50          | 3 or fewer    |
# | M    | 50–299            | 4–10          |
# | L    | 300–999           | 11–30         |
# | XL   | 1000 or more      | 31 or more    |
TIER_ORDER = ("S", "M", "L", "XL")


@dataclass(frozen=True)
class FileChange:
    filename: str
    additions: int
    deletions: int
    status: str = "modified"

    @property
    def excluded(self) -> bool:
        return is_excluded(self.filename)


@dataclass(frozen=True)
class CheckRun:
    name: str
    conclusion: str
    started_at: datetime | None
    completed_at: datetime | None


@dataclass(frozen=True)
class Deployment:
    environment: str
    state: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Incident:
    started_at: datetime | None
    resolved_at: datetime | None


@dataclass(frozen=True)
class Pull:
    repo: str
    number: int
    title: str
    url: str
    author: str
    created_at: datetime
    merged_at: datetime | None
    closed_at: datetime | None
    base_ref: str
    issue_created_at: datetime | None
    commits: tuple[datetime, ...]
    checks: tuple[CheckRun, ...]
    deployments: tuple[Deployment, ...]
    files: tuple[FileChange, ...]
    agent_ids: frozenset[str]
    reverted: bool
    incident: Incident | None
    body: str = ""


@dataclass(frozen=True)
class Sloc:
    hand_written: int
    excluded: int
    files_counted: int
    files_excluded: int
    tier: str


def is_excluded(filename: str) -> bool:
    path = filename.replace("\\", "/")
    name = path.rsplit("/", 1)[-1].lower()
    if name in LOCKFILES:
        return True
    lowered = f"/{path.lower()}"
    return any(marker in lowered for marker in GENERATED_MARKERS)


def measure(files: tuple[FileChange, ...]) -> Sloc:
    hand = excluded = files_counted = files_excluded = 0
    for change in files:
        churn = max(change.additions, 0) + max(change.deletions, 0)
        if change.excluded:
            excluded += churn
            files_excluded += 1
        else:
            hand += churn
            files_counted += 1
    return Sloc(
        hand_written=hand,
        excluded=excluded,
        files_counted=files_counted,
        files_excluded=files_excluded,
        tier=tier_for(hand, files_counted),
    )


def tier_for(sloc: int, files: int) -> str:
    if sloc < 50:
        by_sloc = 0
    elif sloc < 300:
        by_sloc = 1
    elif sloc < 1000:
        by_sloc = 2
    else:
        by_sloc = 3
    if files <= 3:
        by_files = 0
    elif files <= 10:
        by_files = 1
    elif files <= 30:
        by_files = 2
    else:
        by_files = 3
    return TIER_ORDER[max(by_sloc, by_files)]


def load_fixture(path: Path) -> list[Pull]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    pulls: list[Pull] = []
    for repo in doc.get("repos") or []:
        full_name = str(repo["full_name"])
        for raw in repo.get("pulls") or []:
            pulls.append(pull_from_dict(full_name, raw))
    return pulls


def pull_from_dict(repo: str, raw: dict) -> Pull:
    commits = tuple(parse_time(item["committed_at"]) for item in raw.get("commits") or [])
    checks = tuple(
        CheckRun(
            name=str(item.get("name") or "ci"),
            conclusion=str(item.get("conclusion") or ""),
            started_at=_opt_time(item.get("started_at")),
            completed_at=_opt_time(item.get("completed_at")),
        )
        for item in raw.get("check_runs") or []
    )
    deployments = tuple(
        Deployment(
            environment=str(item.get("environment") or "production"),
            state=str(item.get("state") or ""),
            created_at=parse_time(item["created_at"]),
            updated_at=parse_time(item.get("updated_at") or item["created_at"]),
        )
        for item in raw.get("deployments") or []
    )
    files = tuple(
        FileChange(
            filename=str(item["filename"]),
            additions=int(item.get("additions") or 0),
            deletions=int(item.get("deletions") or 0),
            status=str(item.get("status") or "modified"),
        )
        for item in raw.get("files") or []
    )
    incident_raw = raw.get("incident")
    incident = None
    if incident_raw:
        incident = Incident(
            started_at=_opt_time(incident_raw.get("started_at")),
            resolved_at=_opt_time(incident_raw.get("resolved_at")),
        )
    explicit = {str(item) for item in raw.get("agent_ids") or [] if str(item).strip()}
    texts = [str(raw.get("body") or "")]
    texts.extend(str(item.get("message") or "") for item in raw.get("commits") or [])
    explicit |= _agents_in_text("\n".join(texts))
    number = int(raw["number"])
    return Pull(
        repo=repo,
        number=number,
        title=str(raw.get("title") or f"PR {number}"),
        url=str(raw.get("url") or f"https://github.com/{repo}/pull/{number}"),
        author=str(raw.get("author") or "unknown"),
        created_at=parse_time(raw["created_at"]),
        merged_at=_opt_time(raw.get("merged_at")),
        closed_at=_opt_time(raw.get("closed_at")),
        base_ref=str(raw.get("base_ref") or "main"),
        issue_created_at=_opt_time(raw.get("issue_created_at")),
        commits=commits,
        checks=checks,
        deployments=deployments,
        files=files,
        agent_ids=frozenset(explicit),
        reverted=bool(raw.get("reverted")),
        incident=incident,
        body=str(raw.get("body") or ""),
    )


def _agents_in_text(text: str) -> set[str]:
    found: set[str] = set()
    for match in AGENT_RE.finditer(text):
        token = match.group(1)
        if token.lower().startswith("bc-") or token.lower().startswith("agent-"):
            found.add(token)
    return found


def _opt_time(value: object) -> datetime | None:
    if value is None or value == "":
        return None
    return parse_time(str(value))
