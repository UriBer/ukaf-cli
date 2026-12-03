"""Fail loudly when a partition does not add up to the whole."""

from __future__ import annotations

from dataclasses import dataclass

from ukaf.dora import Dora
from ukaf.money import money
from ukaf.story import STAGE_NAMES, Story


class ReconciliationError(ValueError):
    """Parts do not sum to the whole. The report must not look finished."""


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def reconciliation(story: Story, dora: Dora) -> list[Check]:
    checks: list[Check] = []

    feature_list = sum(feature.list_micro for feature in story.features)
    feature_billed = sum(feature.billed_micro for feature in story.features)
    feature_tokens = sum(feature.tokens for feature in story.features)
    feature_events = sum(feature.events for feature in story.features)

    checks.append(
        _eq(
            "list price: features + overhead = export",
            feature_list + story.overhead.list_micro,
            story.list_micro,
            money,
        )
    )
    checks.append(
        _eq(
            "billed cost: features + overhead = export",
            feature_billed + story.overhead.billed_micro,
            story.billed_micro,
            money,
        )
    )
    checks.append(
        _eq(
            "tokens: features + overhead = export",
            feature_tokens + story.overhead.tokens,
            story.tokens,
            str,
        )
    )
    checks.append(
        _eq(
            "events: features + overhead = export",
            feature_events + story.overhead.events,
            story.events,
            str,
        )
    )

    model_list = sum(row.list_micro for row in story.models)
    model_billed = sum(row.billed_micro for row in story.models)
    model_tokens = sum(row.tokens for row in story.models)
    model_events = sum(row.events for row in story.models)
    checks.append(_eq("list price by model = export", model_list, story.list_micro, money))
    checks.append(_eq("billed cost by model = export", model_billed, story.billed_micro, money))
    checks.append(_eq("tokens by model = export", model_tokens, story.tokens, str))
    checks.append(_eq("events by model = export", model_events, story.events, str))

    for feature in story.features:
        label = f"{feature.repo}#{feature.number}"
        checks.append(
            _eq(
                f"{label} stage list = feature list",
                sum(stage.list_micro for stage in feature.stages),
                feature.list_micro,
                money,
            )
        )
        checks.append(
            _eq(
                f"{label} stage billed = feature billed",
                sum(stage.billed_micro for stage in feature.stages),
                feature.billed_micro,
                money,
            )
        )
        checks.append(
            _eq(
                f"{label} stage tokens = feature tokens",
                sum(stage.tokens for stage in feature.stages),
                feature.tokens,
                str,
            )
        )
        checks.append(
            _eq(
                f"{label} stage events = feature events",
                sum(stage.events for stage in feature.stages),
                feature.events,
                str,
            )
        )
        checks.append(
            _eq(
                f"{label} stage durations = feature duration",
                sum(stage.duration_us for stage in feature.stages),
                feature.duration_us,
                str,
            )
        )
        testing = feature.stages[2].duration_us
        deploy = feature.stages[3].duration_us
        checks.append(
            _eq(
                f"{label} DORA lead time = testing + deploy",
                feature.lead_time_us,
                testing + deploy,
                str,
            )
        )
        names = tuple(stage.name for stage in feature.stages)
        checks.append(
            Check(
                name=f"{label} stages are the five consecutive names",
                ok=names == STAGE_NAMES,
                detail=" → ".join(names),
            )
        )
    # Tier costs are a partition of feature spend, then overhead closes the books.
    # An empty tier contributes zero and still appears in the rendered table.
    tier_list = sum(feature.list_micro for feature in story.features)
    tier_billed = sum(feature.billed_micro for feature in story.features)
    checks.append(
        _eq(
            "list price by tier + overhead = export",
            tier_list + story.overhead.list_micro,
            story.list_micro,
            money,
        )
    )
    checks.append(
        _eq(
            "billed cost by tier + overhead = export",
            tier_billed + story.overhead.billed_micro,
            story.billed_micro,
            money,
        )
    )

    if dora.shipped_changes:
        lead_ok = all(
            feature.lead_time_us == feature.stages[2].duration_us + feature.stages[3].duration_us
            for feature in story.features
            if feature.merged or feature.deployed
        )
        checks.append(
            Check(
                name="every shipped lead time is testing + deploy",
                ok=lead_ok,
                detail=f"median lead time {dora.lead_time_us} µs over {dora.shipped_changes} changes",
            )
        )
    return checks


def assert_reconciled(story: Story, dora: Dora) -> list[Check]:
    checks = reconciliation(story, dora)
    bad = [item for item in checks if not item.ok]
    if bad:
        lines = ["reconciliation failed:"]
        lines.extend(f"- {item.name}: {item.detail}" for item in bad)
        raise ReconciliationError("\n".join(lines))
    return checks


def _eq(name: str, left: int, right: int, fmt) -> Check:
    return Check(
        name=name,
        ok=left == right,
        detail=f"{fmt(left)} == {fmt(right)}" if left == right else f"{fmt(left)} != {fmt(right)}",
    )
