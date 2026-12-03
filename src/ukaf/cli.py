"""Command line. `ukaf report` writes HTML, JSON, and Markdown."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ukaf import SPONSOR_LINE, __version__
from ukaf.delivery import load_fixture
from ukaf.dora import dora_for
from ukaf.github_api import GitHubError, fetch_pulls
from ukaf.pricing import default_pricing_path, load_pricing
from ukaf.recommend import recommend
from ukaf.reconcile import ReconciliationError, assert_reconciled
from ukaf.render_html import render_html
from ukaf.serialize import dumps_json, render_markdown, story_document
from ukaf.story import build_story
from ukaf.usage import load_usage


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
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

    args = parser.parse_args(argv)
    if args.version or args.command is None and argv == ["--version"]:
        print(SPONSOR_LINE)
        return 0
    if args.command is None:
        parser.print_help()
        print()
        print(SPONSOR_LINE)
        return 0
    try:
        return _report(args)
    except (OSError, ValueError, GitHubError, ReconciliationError) as exc:
        print(f"ukaf: {exc}", file=sys.stderr)
        return 2


def _report(args: argparse.Namespace) -> int:
    if bool(args.github_fixture) == bool(args.repo):
        raise ValueError("pass exactly one of --github-fixture or --repo")
    card = load_pricing(args.pricing or default_pricing_path())
    events = load_usage(args.usage, card, team_token_rate=args.team_token_rate)
    if args.github_fixture:
        pulls = load_fixture(args.github_fixture)
    else:
        pulls = fetch_pulls(
            list(args.repo),
            since=args.since,
            until=args.until,
            max_pulls=args.max_prs,
        )
    story = build_story(events, pulls)
    dora = dora_for(story)
    checks = assert_reconciled(story, dora)
    recommendations = recommend(story, dora)
    document = story_document(story, dora, checks, recommendations, lang=args.lang)
    html_text = render_html(story, dora, checks, recommendations, lang=args.lang)
    markdown = render_markdown(story, dora, checks, recommendations, lang=args.lang)
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.html").write_text(html_text, encoding="utf-8")
    (out / "report.json").write_text(dumps_json(document), encoding="utf-8")
    (out / "report.md").write_text(markdown, encoding="utf-8")
    print(f"wrote {out / 'report.html'}")
    print(f"list {document['totals']['list_usd']}  billed {document['totals']['billed_usd']}")
    print(SPONSOR_LINE)
    if not document["reconciliation"]["ok"]:
        return 2
    return 0


def version_text() -> str:
    return f"{__version__}\n{SPONSOR_LINE}"
