"""Shared report analysis and output for the CLI and MCP server."""

from dataclasses import dataclass
from pathlib import Path

from ukaf.delivery import Pull
from ukaf.dora import Dora, dora_for
from ukaf.pricing import default_pricing_path, load_pricing
from ukaf.recommend import Recommendation, recommend
from ukaf.reconcile import Check, assert_reconciled
from ukaf.render_html import render_html
from ukaf.serialize import dumps_json, render_markdown, story_document
from ukaf.story import Story, build_story
from ukaf.usage import UsageEvent, load_usage


@dataclass
class Analysis:
    story: Story
    dora: Dora
    checks: list[Check]
    recommendations: list[Recommendation]

    def document(self, *, lang: str) -> dict:
        return story_document(self.story, self.dora, self.checks, self.recommendations, lang=lang)


def load_events(usage: Path, pricing: Path | None = None, *, team_token_rate: bool = False) -> list[UsageEvent]:
    card = load_pricing(pricing or default_pricing_path())
    return load_usage(usage, card, team_token_rate=team_token_rate)


def analyze(events: list[UsageEvent], pulls: list[Pull]) -> Analysis:
    story = build_story(events, pulls)
    dora = dora_for(story)
    checks = assert_reconciled(story, dora)
    return Analysis(story, dora, checks, recommend(story, dora))


def write_report(analysis: Analysis, out: Path, *, lang: str) -> tuple[dict[str, Path], dict]:
    document = analysis.document(lang=lang)
    args = (analysis.story, analysis.dora, analysis.checks, analysis.recommendations)
    html = render_html(*args, lang=lang)
    markdown = render_markdown(*args, lang=lang)
    paths = {extension: out / f"report.{extension}" for extension in ("html", "json", "md")}
    out.mkdir(parents=True, exist_ok=True)
    paths["html"].write_text(html, encoding="utf-8")
    paths["json"].write_text(dumps_json(document), encoding="utf-8")
    paths["md"].write_text(markdown, encoding="utf-8")
    return paths, document
