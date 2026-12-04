"""Parsing, pricing, attribution, and the sums-to-whole invariant."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from ukaf.cli import main
from ukaf.delivery import FileChange, load_fixture, measure, tier_for
from ukaf.dora import dora_for
from ukaf.money import money, usd_to_micro
from ukaf.pricing import load_pricing, price_tokens
from ukaf.recommend import recommend
from ukaf.reconcile import ReconciliationError, assert_reconciled
from ukaf.render_html import render_html
from ukaf.reporting import analyze, write_report
from ukaf.serialize import story_document
from ukaf.story import build_story
from ukaf.usage import load_usage

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def test_pricing_fast_is_published_rate_not_an_extra_multiplier():
    card = load_pricing()
    priced = price_tokens(
        card,
        "grok-4.7-high-fast",
        cache_write=0,
        input_tokens=0,
        cache_read=1_000_000,
        output_tokens=0,
        max_mode=False,
        team_token_rate=False,
    )
    assert priced.fast
    assert priced.priced_as == "grok-4.7-fast"
    assert priced.list_micro == 1_000_000  # $1 / MTok cache read
    assert priced.non_fast_list_micro == 500_000  # $0.50 standard
    assert priced.used_default is False


def test_max_mode_adds_twenty_percent():
    card = load_pricing()
    base = price_tokens(
        card,
        "grok-4.7",
        cache_write=0,
        input_tokens=1_000_000,
        cache_read=0,
        output_tokens=0,
        max_mode=False,
        team_token_rate=False,
    )
    boosted = price_tokens(
        card,
        "grok-4.7",
        cache_write=0,
        input_tokens=1_000_000,
        cache_read=0,
        output_tokens=0,
        max_mode=True,
        team_token_rate=False,
    )
    assert base.list_micro == 2_000_000
    assert boosted.list_micro == 2_400_000


def test_csv_included_free_and_blank_tokens(tmp_path: Path):
    path = tmp_path / "usage.csv"
    path.write_text(
        "Date,Cloud Agent ID,Automation ID,Kind,Model,Max Mode,"
        "Input (w/ Cache Write),Input (w/o Cache Write),Cache Read,Output Tokens,Total Tokens,Cost\n"
        '"2026-11-01T00:00:00.000Z","","","Included","grok-4.7","No","10","20","30","40","100","Included"\n'
        '"2026-11-01T00:01:00.000Z","","","Free","jev-1.14.0","Yes","","","","","","Free"\n'
        '"2026-11-01T00:02:00.000Z","agent-1","","On-Demand","grok-4.7","No","0","0","0","0","0","0.002"\n',
        encoding="utf-8",
    )
    events = load_usage(path, load_pricing())
    assert len(events) == 3
    assert events[0].billed_micro == 0
    assert events[0].total_tokens == 100
    assert events[0].list_micro > 0
    assert events[1].billed_micro == 0
    assert events[1].total_tokens == 0
    assert events[1].max_mode is True
    assert events[2].billed_micro == usd_to_micro(Decimal("0.002"))
    assert events[2].agent_id == "agent-1"


@pytest.mark.parametrize(
    ("model", "input_tokens", "cache_read", "output", "status", "multiplier"),
    [
        ("grok-4.7", 0, 256_000, 1, "no", 1),
        ("grok-4.7", 1, 256_000, 1, "yes", 2),
        ("grok-4.7-fast", 1, 256_000, 1, "yes", 3),
        ("grok-4.7", 1, 0, 256_001, "no", 1),
        ("grok-4.7-500k", 1, 256_000, 1, "applied", 2),
        ("grok-4.7-fast-500k", 1, 256_000, 1, "applied", 3),
    ],
)
def test_single_request_long_context(model, input_tokens, cache_read, output, status, multiplier):
    priced = price_tokens(
        load_pricing(),
        model,
        input_tokens=input_tokens,
        cache_write=0,
        cache_read=cache_read,
        output_tokens=output,
        max_mode=False,
        team_token_rate=False,
        single_request=True,
    )
    assert priced.long_context_status == status
    assert priced.long_context_list_micro == priced.list_micro
    assert priced.list_micro == multiplier * (2 * input_tokens + cache_read // 2 + 6 * output)


@pytest.mark.parametrize("model", ["composer-2.5", "grok-4.6", "grok-4.5"])
def test_models_without_long_context_pricing(model):
    priced = price_tokens(
        load_pricing(),
        model,
        input_tokens=300_000,
        cache_write=0,
        cache_read=0,
        output_tokens=100,
        max_mode=False,
        team_token_rate=False,
        single_request=True,
    )
    assert priced.long_context_status == "not_applicable"
    assert priced.long_context_list_micro == priced.list_micro


def test_custom_long_context_basis_multipliers_and_surcharges(tmp_path):
    path = tmp_path / "pricing.toml"
    path.write_text(
        """
[default]
input = 1
cache_read = 1
output = 1

[token_rate]
usd_per_mtok = 0.25

[models.example]
input = 1
cache_write = 2
cache_read = 3
output = 4

[models.example.long_context]
threshold_tokens = 10
threshold_basis = "input"
input = 3
cache_write = 2
cache_read = 4
output = 1.5
"""
    )
    card = load_pricing(path)
    kwargs = dict(input_tokens=9, cache_read=100, output_tokens=3, max_mode=True, team_token_rate=True)
    no = price_tokens(card, "example", cache_write=1, **kwargs)
    unknown = price_tokens(card, "example", cache_write=2, **kwargs)
    assert no.long_context_status == "no"
    assert no.long_context_list_micro == no.list_micro
    assert unknown.long_context_status == "unknown"
    assert unknown.list_micro == round((9 + 4 + 300 + 12) * 1.2 + 114 * 0.25)
    assert unknown.long_context_list_micro == round((27 + 8 + 1200 + 18) * 1.2 + 114 * 0.25)


def test_aggregated_long_context_report(tmp_path):
    path = tmp_path / "usage.csv"
    path.write_text(
        "Date,Cloud Agent ID,Automation ID,Kind,Model,Max Mode,"
        "Input (w/ Cache Write),Input (w/o Cache Write),Cache Read,Output Tokens,Total Tokens,Cost\n"
        "2026-11-01T00:00:00Z,,,Included,grok-4.7,No,0,1,256000,1,,Included\n"
        "2026-11-01T00:01:00Z,,,Included,grok-4.7,No,0,0,256000,1,,Included\n"
        "2026-11-01T00:02:00Z,,,Included,grok-4.7-500k-fast,No,0,1,256000,1,,Included\n"
    )
    events = load_usage(path, load_pricing())
    assert [event.long_context_status for event in events] == ["unknown", "no", "applied"]
    assert events[0].list_micro == 128_008
    assert events[0].long_context_list_micro == 2 * events[0].list_micro
    assert events[1].long_context_list_micro == events[1].list_micro
    assert events[2].long_context_list_micro == events[2].list_micro == 384_024
    paths, doc = write_report(analyze(events, []), tmp_path, lang="en")
    assert doc["reconciliation"]["ok"]
    assert doc["totals"]["long_context_unknown_events"] == 1
    assert doc["totals"]["list_micro_long_context"] == doc["totals"]["list_micro"] + events[0].list_micro
    for key in ("md", "html"):
        report = paths[key].read_text()
        assert "Long-context list price range $0.640038–$0.768046" in report
        assert "unknown for 1 usage row." in report


def test_lockfiles_do_not_inflate_tier():
    sloc = measure(
        (
            FileChange("src/app.py", 40, 5),
            FileChange("package-lock.json", 9000, 10),
            FileChange("src/generated/types.pb.go", 400, 0),
        )
    )
    assert sloc.hand_written == 45
    assert sloc.excluded == 9410
    assert sloc.files_counted == 1
    assert sloc.tier == "S"
    assert tier_for(50, 1) == "M"
    assert tier_for(10, 4) == "M"
    assert tier_for(1000, 1) == "XL"
    assert tier_for(10, 31) == "XL"


def test_stages_and_overhead_sum_to_the_export():
    events = load_usage(EXAMPLES / "usage.csv", load_pricing())
    pulls = load_fixture(EXAMPLES / "github.json")
    story = build_story(events, pulls)
    dora = dora_for(story)
    checks = assert_reconciled(story, dora)
    assert all(item.ok for item in checks)
    assert story.events == len(events)
    feature_list = sum(feature.list_micro for feature in story.features)
    assert feature_list + story.overhead.list_micro == story.list_micro
    assert sum(feature.billed_micro for feature in story.features) + story.overhead.billed_micro == story.billed_micro

    by_number = {feature.number: feature for feature in story.features}
    invoice = by_number[18]
    # Planning is the spec gap before the agent, and it holds no events.
    assert invoice.stages[0].events == 0
    assert invoice.stages[0].duration_us > 0
    assert invoice.stages[1].events == 2  # both agent rows land in development
    assert invoice.stages[2].duration_us > 0
    assert invoice.stages[4].duration_us == 0
    assert invoice.lead_time_us == invoice.stages[2].duration_us + invoice.stages[3].duration_us
    assert invoice.tier == "M"
    assert invoice.sloc == 260
    assert invoice.sloc_excluded == 2005

    billing = by_number[21]
    assert billing.tier == "XL"
    assert billing.failed
    assert billing.stages[4].events == 1  # the post-accept agent row
    assert billing.stages[4].duration_us > 0
    assert "launch_to_merge" not in story_document(story, dora, checks, [], lang="en")["features"][0]

    # The stray agent, the bot rows, and the pool rows are not forced into a feature.
    assert story.overhead.events == 6
    assert story.overhead.billed_micro > 0


def test_agent_claimed_by_two_pulls_is_rejected(tmp_path: Path):
    usage = tmp_path / "usage.csv"
    usage.write_text(
        "Date,Cloud Agent ID,Automation ID,Kind,Model,Max Mode,"
        "Input (w/ Cache Write),Input (w/o Cache Write),Cache Read,Output Tokens,Total Tokens,Cost\n"
        '"2026-11-03T11:00:00.000Z","agent-demo-1","","Included","grok-4.7","No","0","10","0","1","11","Included"\n',
        encoding="utf-8",
    )
    fixture = {
        "repos": [
            {
                "full_name": "northwind/widgets",
                "pulls": [
                    _pull(18, "agent-demo-1"),
                    _pull(19, "agent-demo-1"),
                ],
            }
        ]
    }
    path = tmp_path / "github.json"
    path.write_text(__import__("json").dumps(fixture), encoding="utf-8")
    with pytest.raises(ValueError, match="claimed"):
        build_story(load_usage(usage, load_pricing()), load_fixture(path))


def test_reconciliation_fails_loudly_when_a_stage_is_tampered():
    events = load_usage(EXAMPLES / "usage.csv", load_pricing())
    story = build_story(events, load_fixture(EXAMPLES / "github.json"))
    story.features[0].stages[1].list_micro += 1
    with pytest.raises(ReconciliationError, match="reconciliation failed"):
        assert_reconciled(story, dora_for(story))


def test_recommendations_are_concrete_and_ranked():
    events = load_usage(EXAMPLES / "usage.csv", load_pricing())
    story = build_story(events, load_fixture(EXAMPLES / "github.json"))
    dora = dora_for(story)
    items = recommend(story, dora)
    assert items
    assert [item.rank() for item in items] == sorted((item.rank() for item in items), reverse=True)
    ids = {item.rule_id for item in items}
    assert "fast-mode" in ids
    for item in items:
        assert item.action_en
        assert item.evidence_en
        assert item.impact_en
        assert item.billed_month_micro > 0 or item.list_month_micro > 0 or item.minutes_month > 0
        assert "$" in item.impact_en or "minute" in item.impact_en
    fast = next(item for item in items if item.rule_id == "fast-mode")
    assert "Fast" in fast.action_en
    assert "%" in fast.evidence_en
    assert fast.billed_month_micro > 0


def test_hebrew_report_is_rtl_and_uses_the_same_totals():
    events = load_usage(EXAMPLES / "usage.csv", load_pricing())
    pulls = load_fixture(EXAMPLES / "github.json")
    story = build_story(events, pulls)
    dora = dora_for(story)
    checks = assert_reconciled(story, dora)
    items = recommend(story, dora)
    page = render_html(story, dora, checks, items, lang="he")
    assert 'dir="rtl"' in page
    assert "תכנון" in page
    assert "בדיקת התאמה" in page
    en = story_document(story, dora, checks, items, lang="en")
    he = story_document(story, dora, checks, items, lang="he")
    assert en["totals"] == he["totals"]
    assert he["reconciliation"]["ok"] is True


def test_money_format_is_exact_micro_dollars():
    assert money(1_234_567) == "$1.234567"
    assert money(2000) == "$0.002000"
    assert money(0) == "$0.000000"


def test_version_mentions_sponsorship(capsys: pytest.CaptureFixture[str]):
    assert main(["--version"]) == 0
    assert "https://github.com/sponsors/UriBer" in capsys.readouterr().out


def test_cli_report_matches_committed_example(tmp_path: Path):
    out = tmp_path / "out"
    code = main(
        [
            "report",
            "--usage",
            str(EXAMPLES / "usage.csv"),
            "--github-fixture",
            str(EXAMPLES / "github.json"),
            "--out",
            str(out),
            "--lang",
            "en",
        ]
    )
    assert code == 0
    import json

    fresh = json.loads((out / "report.html").read_text(encoding="utf-8") and (out / "report.json").read_text())
    committed = json.loads((EXAMPLES / "report.json").read_text(encoding="utf-8"))
    assert fresh["totals"] == committed["totals"]
    assert fresh["reconciliation"]["ok"] is True
    assert (out / "report.html").read_bytes() == (EXAMPLES / "report.html").read_bytes()
    assert "@" not in (EXAMPLES / "usage.csv").read_text(encoding="utf-8")


def test_funding_file_lists_github_and_leaves_other_platforms_commented():
    text = (ROOT / ".github" / "FUNDING.yml").read_text(encoding="utf-8")
    assert "github: UriBer" in text
    for platform in ("open_collective", "ko_fi", "buy_me_a_coffee", "polar", "thanks_dev"):
        assert f"# {platform}:" in text or f"# {platform} :" in text


def _pull(number: int, agent: str) -> dict:
    return {
        "number": number,
        "title": f"Change {number}",
        "author": "ada",
        "created_at": "2026-11-03T10:00:00Z",
        "merged_at": "2026-11-03T19:05:00Z",
        "issue_created_at": "2026-11-03T09:00:00Z",
        "agent_ids": [agent],
        "commits": [{"committed_at": "2026-11-03T16:00:00Z"}],
        "check_runs": [{"name": "ci", "conclusion": "success", "completed_at": "2026-11-03T18:00:00Z"}],
        "deployments": [
            {
                "environment": "production",
                "state": "success",
                "created_at": "2026-11-03T18:10:00Z",
                "updated_at": "2026-11-03T19:00:00Z",
            }
        ],
        "files": [{"filename": "src/app.py", "additions": 10, "deletions": 1}],
    }


def test_report_cards_use_sample_totals_and_ranked_recommendations():
    events = load_usage(EXAMPLES / "usage.csv", load_pricing())
    story = build_story(events, load_fixture(EXAMPLES / "github.json"))
    dora = dora_for(story)
    items = recommend(story, dora)
    page = render_html(story, dora, assert_reconciled(story, dora), items, lang="en")
    for section in ("waterfall", "tiers", "daily", "recommendations"):
        assert f"<section class='card' id='{section}'>" in page
    assert "<bdi>$40.70</bdi>" in page
    waterfall = page.split("id='waterfall'", 1)[1].split("</section>", 1)[0]
    assert waterfall.count("class='connector'") == 6
    assert "Total · $40.702400" in waterfall
    assert "Overhead / unattributed · " + money(story.overhead.list_micro) in waterfall
    assert sum(row.list_micro for row in story.daily_spend) == story.list_micro
    assert sum(row.billed_micro for row in story.daily_spend) == story.billed_micro
    assert sum(row.fast_list_micro for row in story.daily_spend) == story.fast.list_micro
    peak = max(story.daily_spend, key=lambda row: row.list_micro)
    assert f"<bdi>{peak.day}</bdi> · List price" in page
    assert f"{peak.day} · Fast {money(peak.fast_list_micro)}" in page
    assert page.index(items[0].action_en) < page.index(items[-1].action_en)


def test_report_handles_empty_usage():
    story = build_story([], [])
    dora = dora_for(story)
    page = render_html(story, dora, assert_reconciled(story, dora), [], lang="en")
    assert "No daily usage data available." in page
    assert "No rule fired on this window." in page
    assert "Total · $0.000000" in page
    assert "width:0.0000%" in page
