"""Command line. `ukaf report` writes HTML, JSON, and Markdown."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ukaf import SPONSOR_LINE, __version__
from ukaf.check.commands import add_commands
from ukaf.delivery import load_fixture
from ukaf.github_api import GitHubError, fetch_pulls
from ukaf.reconcile import ReconciliationError
from ukaf.reporting import analyze, load_events, write_report


class _CheckArgumentError(ValueError):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        if self.prog in {"ukaf check", "ukaf calibrate"}:
            raise _CheckArgumentError(message)
        super().error(message)


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(
        prog="ukaf",
        description="Turn coding-agent usage and pull requests into one additive cost story.",
    )
    parser.add_argument("--version", action="store_true", help="print version and the sponsorship line")
    sub = parser.add_subparsers(dest="command")

    report = sub.add_parser("report", help="write the HTML, JSON, and Markdown story")
    report.add_argument("--usage", required=True, type=Path, help="Cursor usage CSV export")
    report.add_argument("--pricing", type=Path, default=None, help="pricing table (TOML)")
    report.add_argument("--github-fixture", type=Path, help="offline pull-request JSON")
    report.add_argument("--repo", action="append", default=[], help="owner/name, repeatable; uses the GitHub API")
    report.add_argument("--since", help="only load pull requests updated on or after this ISO date")
    report.add_argument("--until", help="only load pull requests created on or before this ISO date")
    report.add_argument("--max-prs", type=int, default=30)
    report.add_argument("--team-token-rate", action="store_true", help="add the Teams Cursor Token Rate")
    report.add_argument("--lang", choices=("en", "he"), default="en")
    report.add_argument("--out", type=Path, required=True, help="directory for report.html, report.json, report.md")

    sub.add_parser("mcp", help="run the MCP server over stdio")

    add_commands(sub)
    try:
        args, extra = parser.parse_known_args(argv)
        if extra:
            message = f"unrecognized arguments: {' '.join(extra)}"
            if args.command in {"check", "calibrate"}:
                raise _CheckArgumentError(message)
            parser.error(message)
    except _CheckArgumentError as exc:
        print(f"ukaf: {exc}", file=sys.stderr)
        return 2
    if args.version or args.command is None and argv == ["--version"]:
        print(SPONSOR_LINE)
        return 0
    if args.command is None:
        parser.print_help()
        print()
        print(SPONSOR_LINE)
        return 0
    if args.command == "mcp":
        try:
            from ukaf.mcp_server import run
        except ModuleNotFoundError as exc:
            if exc.name != "mcp":
                raise
            print('ukaf: MCP support requires pip install "ukaf-cli[mcp]"', file=sys.stderr)
            return 2
        run()
        return 0
    try:
        return getattr(args, "handler", _report)(args)
    except (OSError, ValueError, GitHubError, ReconciliationError) as exc:
        print(f"ukaf: {exc}", file=sys.stderr)
        return 2


def _report(args: argparse.Namespace) -> int:
    if bool(args.github_fixture) == bool(args.repo):
        raise ValueError("pass exactly one of --github-fixture or --repo")
    events = load_events(args.usage, args.pricing, team_token_rate=args.team_token_rate)
    if args.github_fixture:
        pulls = load_fixture(args.github_fixture)
    else:
        pulls = fetch_pulls(
            list(args.repo),
            since=args.since,
            until=args.until,
            max_pulls=args.max_prs,
        )
    analysis = analyze(events, pulls)
    paths, document = write_report(analysis, args.out, lang=args.lang)
    print(f"wrote {paths['html']}")
    print(f"list {document['totals']['list_usd']}  billed {document['totals']['billed_usd']}")
    print(SPONSOR_LINE)
    if not document["reconciliation"]["ok"]:
        return 2
    return 0


def version_text() -> str:
    return f"{__version__}\n{SPONSOR_LINE}"
