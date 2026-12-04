"""Build the additive story.

Every feature is five consecutive stages. Stage durations telescope, so they add
up to the feature duration. Each usage event is placed in exactly one stage or
in overhead. Money and tokens move with the event, so the same identity holds
for list price, billed cost, and tokens.

DORA lead time is not a second clock. It is testing + deploy, the two stages
that sit between the first push and acceptance.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from ukaf.delivery import Deployment, Pull, measure
from ukaf.money import money, mul_div_half_even
from ukaf.timeutil import delta_us
from ukaf.usage import UsageEvent

STAGE_NAMES = ("planning", "development", "testing", "deploy", "fixes")

# Production-looking environment names. Anything else still counts when the
# pull has no production deployment and only one environment.
PROD_ENVS = {"production", "prod", "live"}


@dataclass
class Stage:
    name: str
    duration_us: int = 0
    list_micro: int = 0
    billed_micro: int = 0
    tokens: int = 0
    events: int = 0

    def add(self, event: UsageEvent) -> None:
        self.list_micro += event.list_micro
        self.billed_micro += event.billed_micro
        self.tokens += event.total_tokens
        self.events += 1


@dataclass
class Feature:
    repo: str
    number: int
    title: str
    url: str
    author: str
    tier: str
    sloc: int
    sloc_excluded: int
    files_counted: int
    files_excluded: int
    stages: list[Stage]
    list_micro: int
    billed_micro: int
    tokens: int
    events: int
    duration_us: int
    lead_time_us: int
    failed: bool
    deployed: bool
    prod_deploys: int
    merged: bool
    fast_list_micro: int
    fast_billed_micro: int
    fast_saving_list_micro: int
    fast_saving_billed_micro: int
    bounds: tuple[datetime, datetime, datetime, datetime, datetime, datetime]


@dataclass
class ModelRollup:
    model: str
    priced_as: str
    events: int = 0
    tokens: int = 0
    list_micro: int = 0
    billed_micro: int = 0
    fast: bool = False


@dataclass
class Overhead:
    list_micro: int = 0
    billed_micro: int = 0
    tokens: int = 0
    events: int = 0
    on_demand_events: int = 0
    on_demand_billed_micro: int = 0
    on_demand_list_micro: int = 0
    models: dict[str, int] = field(default_factory=dict)
    on_demand_models: dict[str, int] = field(default_factory=dict)


@dataclass
class FastTotals:
    events: int = 0
    list_micro: int = 0
    billed_micro: int = 0
    saving_list_micro: int = 0
    saving_billed_micro: int = 0
    models: dict[str, int] = field(default_factory=dict)


@dataclass
class DailySpend:
    day: date
    list_micro: int = 0
    billed_micro: int = 0
    fast_list_micro: int = 0


@dataclass
class Story:
    features: list[Feature]
    overhead: Overhead
    models: list[ModelRollup]
    events: int
    tokens: int
    list_micro: int
    billed_micro: int
    window_start: datetime | None
    window_end: datetime | None
    fast: FastTotals
    max_mode_events: int
    max_mode_list_micro: int
    max_mode_billed_micro: int
    default_priced_models: tuple[str, ...]
    assumptions: tuple[str, ...]
    list_micro_long_context: int
    long_context_unknown_events: int
    daily_spend: list[DailySpend] = field(default_factory=list)


def build_story(events: list[UsageEvent], pulls: list[Pull]) -> Story:
    claims = _claim_agents(pulls)
    by_pull, unassigned = _assign(events, pulls, claims)
    features = [_feature(pull, by_pull.get(id(pull), [])) for pull in pulls]
    features.sort(key=lambda item: (item.repo, item.number))

    overhead = Overhead()
    fast = FastTotals()
    models: dict[tuple[str, str], ModelRollup] = {}
    default_priced: set[str] = set()
    max_events = max_list = max_billed = 0

    def note_common(event: UsageEvent) -> None:
        nonlocal max_events, max_list, max_billed
        key = (event.model, event.priced_as)
        roll = models.get(key)
        if roll is None:
            roll = ModelRollup(model=event.model, priced_as=event.priced_as, fast=event.fast)
            models[key] = roll
        roll.events += 1
        roll.tokens += event.total_tokens
        roll.list_micro += event.list_micro
        roll.billed_micro += event.billed_micro
        if event.used_default:
            default_priced.add(event.model)
        if event.max_mode:
            max_events += 1
            max_list += event.list_micro
            max_billed += event.billed_micro
        if event.fast:
            fast.events += 1
            fast.list_micro += event.list_micro
            fast.billed_micro += event.billed_micro
            delta = event.list_micro - event.non_fast_list_micro
            fast.saving_list_micro += max(delta, 0)
            if delta > 0 and event.list_micro > 0 and event.billed_micro > 0:
                fast.saving_billed_micro += mul_div_half_even(event.billed_micro, delta, event.list_micro)
            fast.models[event.model] = fast.models.get(event.model, 0) + 1

    for event in unassigned:
        overhead.events += 1
        overhead.list_micro += event.list_micro
        overhead.billed_micro += event.billed_micro
        overhead.tokens += event.total_tokens
        overhead.models[event.model] = overhead.models.get(event.model, 0) + 1
        if event.billed_micro > 0:
            overhead.on_demand_events += 1
            overhead.on_demand_billed_micro += event.billed_micro
            overhead.on_demand_list_micro += event.list_micro
            overhead.on_demand_models[event.model] = overhead.on_demand_models.get(event.model, 0) + 1
        note_common(event)

    for feature_events in by_pull.values():
        for event in feature_events:
            note_common(event)

    daily: dict[date, DailySpend] = {}
    for event in events:
        day = event.at.astimezone(UTC).date() if event.at.tzinfo else event.at.date()
        row = daily.setdefault(day, DailySpend(day))
        row.list_micro += event.list_micro
        row.billed_micro += event.billed_micro
        if event.fast:
            row.fast_list_micro += event.list_micro

    if events:
        window_start = min(event.at for event in events)
        window_end = max(event.at for event in events)
    else:
        window_start = window_end = None

    assumptions = [
        "Included and Free rows have billed cost 0. Their list price still comes from the pricing table.",
        "List price is rounded half-even to a micro-dollar on each event, then summed. The total is the sum of the rows, not a re-price of the totals.",
        "Fast savings assume the invoice scales with list price: billed saving = billed × (list − non-fast list) / list, per event.",
        "Bot and Auto skus with no published rate are priced as Grok 4.7 standard. See the pricing file.",
        "The fixes stage is only time after acceptance (a revert, a restore, or a later commit). Rework before the first green CI stays inside testing.",
        "DORA lead time equals the testing stage plus the deploy stage. It is not a separate overlapping window.",
    ]
    if default_priced:
        assumptions.append(
            "These model ids were missing from the pricing table and used the default rate: "
            + ", ".join(sorted(default_priced))
            + "."
        )

    list_micro = sum(event.list_micro for event in events)
    list_micro_long_context = sum(event.long_context_list_micro for event in events)
    unknown = sum(event.long_context_status == "unknown" for event in events)
    assumptions.extend(sorted({event.long_context_assumption for event in events if event.long_context_assumption}))
    if list_micro_long_context != list_micro:
        affected = "row" if unknown == 1 else "rows"
        assumptions.append(
            f"Long-context list price range {money(list_micro)}–{money(list_micro_long_context)} USD. "
            f"Per-request input length is unknown for {unknown} usage {affected}. "
            "The upper bound prices all tokens in the affected usage at long-context rates."
        )

    return Story(
        features=features,
        overhead=overhead,
        models=sorted(models.values(), key=lambda item: (-item.list_micro, item.model)),
        events=len(events),
        tokens=sum(event.total_tokens for event in events),
        list_micro=list_micro,
        list_micro_long_context=list_micro_long_context,
        long_context_unknown_events=unknown,
        billed_micro=sum(event.billed_micro for event in events),
        window_start=window_start,
        window_end=window_end,
        fast=fast,
        max_mode_events=max_events,
        max_mode_list_micro=max_list,
        max_mode_billed_micro=max_billed,
        default_priced_models=tuple(sorted(default_priced)),
        assumptions=tuple(assumptions),
        daily_spend=sorted(daily.values(), key=lambda row: row.day),
    )


def _claim_agents(pulls: list[Pull]) -> dict[str, Pull]:
    claims: dict[str, Pull] = {}
    for pull in pulls:
        for agent_id in pull.agent_ids:
            previous = claims.get(agent_id)
            if previous is not None and previous is not pull:
                raise ValueError(
                    f"agent {agent_id} is claimed by {previous.repo}#{previous.number} "
                    f"and {pull.repo}#{pull.number}; an event cannot sit in two features"
                )
            claims[agent_id] = pull
    return claims


def _assign(
    events: list[UsageEvent],
    pulls: list[Pull],
    claims: dict[str, Pull],
) -> tuple[dict[int, list[UsageEvent]], list[UsageEvent]]:
    grouped: dict[str, list[UsageEvent]] = defaultdict(list)
    loose: list[UsageEvent] = []
    for event in events:
        if event.agent_id:
            grouped[event.agent_id].append(event)
        else:
            loose.append(event)

    by_pull: dict[int, list[UsageEvent]] = defaultdict(list)
    unassigned: list[UsageEvent] = list(loose)

    for agent_id, agent_events in grouped.items():
        owner = claims.get(agent_id)
        if owner is None:
            owner = _time_match(agent_events[0].at, pulls, claims)
        if owner is None:
            unassigned.extend(agent_events)
            continue
        by_pull[id(owner)].extend(agent_events)
    return by_pull, unassigned


def _time_match(moment: datetime, pulls: list[Pull], claims: dict[str, Pull]) -> Pull | None:
    """Assign an unclaimed agent only when a single open PR has no agent id of its own.

    Pulls that already name an agent do not absorb a second one. Events with no
    agent id are never guessed; the caller leaves them in overhead.
    """
    del claims
    hits: list[Pull] = []
    for pull in pulls:
        if pull.agent_ids:
            continue
        start = pull.issue_created_at or pull.created_at
        end = pull.merged_at or pull.closed_at or pull.created_at
        if start <= moment <= end:
            hits.append(pull)
    if len(hits) == 1:
        return hits[0]
    return None


def _feature(pull: Pull, events: list[UsageEvent]) -> Feature:
    measured = measure(pull.files)
    first_push = min(pull.commits) if pull.commits else pull.created_at
    agent_launch = min(event.at for event in events) if events else first_push
    feature_start = pull.issue_created_at or agent_launch
    accepted = _accepted_at(pull, first_push)
    ci_done = _ci_done(pull, first_push, accepted)
    fixes_end = _fixes_end(pull, events, accepted)

    # Later milestones win. Each earlier boundary is pulled back so the five
    # intervals stay consecutive and non-overlapping. A milestone that would
    # have landed out of order becomes a zero-length stage instead of a second
    # overlapping clock.
    end = max(feature_start, agent_launch, first_push, ci_done, accepted, fixes_end)
    if events:
        end = max(end, max(event.at for event in events))
    accepted = min(accepted, end)
    ci_done = min(ci_done, accepted)
    first_push = min(first_push, ci_done)
    agent_launch = min(agent_launch, first_push)
    feature_start = min(feature_start, agent_launch)
    fixes_end = end
    bounds = (feature_start, agent_launch, first_push, ci_done, accepted, fixes_end)

    stages = [Stage(name) for name in STAGE_NAMES]
    for index in range(5):
        stages[index].duration_us = delta_us(bounds[index], bounds[index + 1])

    fast_list = fast_billed = fast_save_list = fast_save_billed = 0
    for event in events:
        stages[_stage_index(event.at, bounds)].add(event)
        if event.fast:
            fast_list += event.list_micro
            fast_billed += event.billed_micro
            delta = event.list_micro - event.non_fast_list_micro
            if delta > 0:
                fast_save_list += delta
                if event.billed_micro > 0 and event.list_micro > 0:
                    fast_save_billed += mul_div_half_even(event.billed_micro, delta, event.list_micro)

    list_micro = sum(stage.list_micro for stage in stages)
    billed_micro = sum(stage.billed_micro for stage in stages)
    tokens = sum(stage.tokens for stage in stages)
    event_count = sum(stage.events for stage in stages)
    duration = sum(stage.duration_us for stage in stages)
    lead = stages[2].duration_us + stages[3].duration_us
    failed = bool(pull.reverted or pull.incident)
    prod_deploys = _prod_deploy_count(pull)
    deployed = prod_deploys > 0
    return Feature(
        repo=pull.repo,
        number=pull.number,
        title=pull.title,
        url=pull.url,
        author=pull.author,
        tier=measured.tier,
        sloc=measured.hand_written,
        sloc_excluded=measured.excluded,
        files_counted=measured.files_counted,
        files_excluded=measured.files_excluded,
        stages=stages,
        list_micro=list_micro,
        billed_micro=billed_micro,
        tokens=tokens,
        events=event_count,
        duration_us=duration,
        lead_time_us=lead,
        failed=failed,
        deployed=deployed,
        prod_deploys=prod_deploys,
        merged=pull.merged_at is not None,
        fast_list_micro=fast_list,
        fast_billed_micro=fast_billed,
        fast_saving_list_micro=fast_save_list,
        fast_saving_billed_micro=fast_save_billed,
        bounds=bounds,
    )


def _stage_index(moment: datetime, bounds: tuple[datetime, ...]) -> int:
    """Boundary instants belong to the stage that starts there. The last stage is closed."""
    if moment <= bounds[0]:
        return 0
    for index in range(4):
        if moment < bounds[index + 1]:
            return index
    return 4


def _accepted_at(pull: Pull, first_push: datetime) -> datetime:
    prod = [
        item.updated_at
        for item in pull.deployments
        if item.state.lower() in {"success", "active"}
        and _is_prod(item, pull.deployments)
        and item.updated_at >= first_push - timedelta(seconds=1)
    ]
    if prod:
        return min(prod)
    if pull.merged_at:
        return pull.merged_at
    if pull.closed_at:
        return pull.closed_at
    return first_push


def _is_prod(item: Deployment, all_items: tuple[Deployment, ...]) -> bool:
    name = item.environment.strip().lower()
    if name in PROD_ENVS:
        return True
    names = {deploy.environment.strip().lower() for deploy in all_items}
    return names <= PROD_ENVS or names == {name}


def _prod_deploy_count(pull: Pull) -> int:
    return sum(
        1
        for item in pull.deployments
        if item.state.lower() in {"success", "active"} and _is_prod(item, pull.deployments)
    )


def _ci_done(pull: Pull, first_push: datetime, accepted: datetime) -> datetime:
    completed = [
        item.completed_at
        for item in pull.checks
        if item.completed_at is not None and first_push <= item.completed_at <= accepted
    ]
    successes = [
        item.completed_at
        for item in pull.checks
        if item.completed_at is not None
        and item.conclusion.lower() == "success"
        and first_push <= item.completed_at <= accepted
    ]
    if successes:
        return min(successes)
    if completed:
        return max(completed)
    return first_push


def _fixes_end(pull: Pull, events: list[UsageEvent], accepted: datetime) -> datetime:
    points = [accepted]
    if pull.incident and pull.incident.resolved_at:
        points.append(pull.incident.resolved_at)
    if pull.reverted and pull.closed_at:
        points.append(pull.closed_at)
    for moment in pull.commits:
        if moment > accepted:
            points.append(moment)
    for event in events:
        if event.at > accepted:
            points.append(event.at)
    return max(points)
