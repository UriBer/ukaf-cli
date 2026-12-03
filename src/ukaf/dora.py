"""DORA metrics that reuse the stage clock instead of inventing another one.

- Deploy frequency is a count per week, not a duration.
- Lead time for one feature is testing + deploy (first push → acceptance).
- Change failure rate is failed changes / changes that shipped.
- Time to restore is the fixes stage on the changes that failed.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median

from ukaf.story import Story
from ukaf.timeutil import delta_us

WEEK_US = 7 * 86_400 * 1_000_000


@dataclass(frozen=True)
class Dora:
    deploys: int
    deploy_source: str
    weeks: float
    deploys_per_week: float
    lead_time_us: int | None
    change_failure_rate: float | None
    failed_changes: int
    shipped_changes: int
    time_to_restore_us: int | None
    restore_samples: int


def dora_for(story: Story) -> Dora:
    shipped = [feature for feature in story.features if feature.merged or feature.deployed]
    prod_deploys = sum(feature.prod_deploys for feature in story.features)
    if prod_deploys:
        deploys = prod_deploys
        source = "successful production deployments"
    else:
        deploys = sum(1 for feature in shipped if feature.merged)
        source = "merged pull requests, because the input has no production deployment"
    if story.window_start and story.window_end:
        span = max(delta_us(story.window_start, story.window_end), 1)
    else:
        span = WEEK_US
    weeks = span / WEEK_US
    leads = [feature.lead_time_us for feature in shipped]
    failed = [feature for feature in shipped if feature.failed]
    restores = [feature.stages[4].duration_us for feature in failed]
    return Dora(
        deploys=deploys,
        deploy_source=source,
        weeks=weeks,
        deploys_per_week=(deploys / weeks) if weeks else 0.0,
        lead_time_us=int(median(leads)) if leads else None,
        change_failure_rate=(len(failed) / len(shipped)) if shipped else None,
        failed_changes=len(failed),
        shipped_changes=len(shipped),
        time_to_restore_us=int(median(restores)) if restores else None,
        restore_samples=len(restores),
    )
