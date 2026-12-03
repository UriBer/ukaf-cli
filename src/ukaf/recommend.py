"""Rule-based recommendations. Every item names the action, the evidence, and a number."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from statistics import median

from ukaf.dora import Dora
from ukaf.money import mul_div_half_even
from ukaf.story import Feature, Story
from ukaf.timeutil import delta_us, fmt_duration

US_PER_DAY = 86_400 * 1_000_000
US_PER_MIN = 60 * 1_000_000


@dataclass(frozen=True)
class Recommendation:
    rule_id: str
    action_en: str
    action_he: str
    evidence_en: str
    evidence_he: str
    impact_en: str
    impact_he: str
    billed_month_micro: int
    list_month_micro: int
    minutes_month: int

    def rank(self) -> tuple[int, int, int]:
        return (self.billed_month_micro, self.list_month_micro, self.minutes_month)


def recommend(story: Story, dora: Dora) -> list[Recommendation]:
    scale = _scale(story)
    items = [
        _fast(story, scale),
        _overhead_on_demand(story, scale),
        _max_mode(story, scale),
        _change_failure(story, dora, scale),
        _testing(story, scale),
        _tier_split(story, scale),
    ]
    kept = [item for item in items if item is not None]
    kept.sort(key=lambda item: item.rank(), reverse=True)
    return kept


def _scale(story: Story) -> Decimal:
    if story.window_start is None or story.window_end is None:
        return Decimal(1)
    days = Decimal(delta_us(story.window_start, story.window_end)) / Decimal(US_PER_DAY)
    if days < 1:
        days = Decimal(1)
    return Decimal(30) / days


def _month(micro: int, scale: Decimal) -> int:
    return int((Decimal(micro) * scale).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


def _fast(story: Story, scale: Decimal) -> Recommendation | None:
    fast = story.fast
    if fast.events == 0 or story.list_micro <= 0:
        return None
    share = fast.list_micro / story.list_micro
    if share < 0.15 and fast.saving_billed_micro <= 0:
        return None
    billed_month = _month(fast.saving_billed_micro, scale)
    list_month = _month(fast.saving_list_micro, scale)
    if billed_month <= 0 and list_month < 5_000_000:
        return None
    models = ", ".join(sorted(fast.models))
    pct = round(share * 100)
    action_en = (
        "Turn off Fast mode for cloud agents (model picker: Fast = off) and rerun those jobs at the standard rate."
    )
    action_he = "כבו מצב Fast לסוכני הענן (בורר המודל: Fast כבוי) והריצו את אותן עבודות במחיר הרגיל."
    evidence_en = (
        f"{pct}% of list cost was Fast ({models}), {fast.events} events, "
        f"list {_usd(fast.list_micro)} of {_usd(story.list_micro)}. "
        f"On-demand billed on those rows was {_usd(fast.billed_micro)}. "
        "Fast list price on the rate card is the published fast rate; the counterfactual "
        "re-prices the same tokens at the matching non-fast model."
    )
    evidence_he = (
        f"{pct}% ממחיר המחירון היה Fast ({models}), {fast.events} אירועים, "
        f"מחירון {_usd(fast.list_micro)} מתוך {_usd(story.list_micro)}. "
        f"החיוב לפי דרישה בשורות האלה היה {_usd(fast.billed_micro)}. "
        "החיסכון מחשב את אותם טוקנים לפי המודל בלי Fast."
    )
    impact_en = f"Saves about {_usd(billed_month)}/month billed" + (
        f" and {_usd(list_month)}/month of list price." if list_month else "."
    )
    impact_he = f"חיסכון של כ-{_usd(billed_month)} לחודש בחיוב" + (
        f" ועוד {_usd(list_month)} לחודש במחירון." if list_month else "."
    )
    return Recommendation(
        "fast-mode",
        action_en,
        action_he,
        evidence_en,
        evidence_he,
        impact_en,
        impact_he,
        billed_month,
        list_month,
        0,
    )


def _overhead_on_demand(story: Story, scale: Decimal) -> Recommendation | None:
    overhead = story.overhead
    if overhead.on_demand_billed_micro <= 0:
        return None
    billed_month = _month(overhead.on_demand_billed_micro, scale)
    if billed_month < 1_000_000:
        return None
    models = ", ".join(sorted(overhead.on_demand_models))
    share = overhead.on_demand_billed_micro / story.billed_micro if story.billed_micro else 0
    pct = round(share * 100)
    return Recommendation(
        "unattached-on-demand",
        "Stop on-demand runs that are not attached to a pull request "
        "(set their on-demand cap to $0, or run them only inside the included pool).",
        "עצרו הרצות לפי דרישה שאינן משויכות לבקשת משיכה (תקרת on-demand של $0, או רק בתוך המכסה הכלולה).",
        (
            f"{overhead.on_demand_events} on-demand events with no pull request billed "
            f"{_usd(overhead.on_demand_billed_micro)} ({pct}% of billed). Models: {models}."
        ),
        (
            f"{overhead.on_demand_events} אירועי on-demand בלי בקשת משיכה חייבו "
            f"{_usd(overhead.on_demand_billed_micro)} ({pct}% מהחיוב). מודלים: {models}."
        ),
        f"Saves about {_usd(billed_month)}/month billed if those runs stop.",
        f"חיסכון של כ-{_usd(billed_month)} לחודש בחיוב אם ההרצות האלה נעצרות.",
        billed_month,
        _month(overhead.on_demand_list_micro, scale),
        0,
    )


def _max_mode(story: Story, scale: Decimal) -> Recommendation | None:
    if story.max_mode_events == 0 or story.list_micro <= 0:
        return None
    share = story.max_mode_list_micro / story.list_micro
    if share < 0.10:
        return None
    # Legacy Max Mode is +20% on top of the token price, so the premium is 1/6 of the gross.
    list_save = mul_div_half_even(story.max_mode_list_micro, 1, 6)
    billed_save = mul_div_half_even(story.max_mode_billed_micro, 1, 6)
    billed_month = _month(billed_save, scale)
    list_month = _month(list_save, scale)
    if billed_month <= 0 and list_month < 5_000_000:
        return None
    pct = round(share * 100)
    return Recommendation(
        "max-mode",
        "Turn Max Mode off except on tasks that need the longer context window.",
        "כבו Max Mode חוץ ממשימות שבאמת צריכות את חלון ההקשר הארוך.",
        (
            f"Max Mode was on for {story.max_mode_events} events and {pct}% of list cost "
            f"({_usd(story.max_mode_list_micro)}). The pricing rule used here is the legacy +20%."
        ),
        (
            f"Max Mode היה דלוק ב-{story.max_mode_events} אירועים וב-{pct}% ממחיר המחירון "
            f"({_usd(story.max_mode_list_micro)}). הכלל כאן הוא +20% של התוכניות הישנות."
        ),
        (f"Saves about {_usd(billed_month)}/month billed ({_usd(list_month)}/month list) by dropping the 20% uplift."),
        (f"חיסכון של כ-{_usd(billed_month)} לחודש בחיוב ({_usd(list_month)} לחודש מחירון) בלי תוספת ה-20%."),
        billed_month,
        list_month,
        0,
    )


def _change_failure(story: Story, dora: Dora, scale: Decimal) -> Recommendation | None:
    if not dora.shipped_changes or dora.change_failure_rate is None:
        return None
    if dora.change_failure_rate < 0.20 or dora.time_to_restore_us is None:
        return None
    extra_rate = Decimal(str(dora.change_failure_rate)) - Decimal("0.15")
    if extra_rate <= 0:
        return None
    per_month = Decimal(dora.deploys) * scale
    minutes = extra_rate * per_month * Decimal(dora.time_to_restore_us) / Decimal(US_PER_MIN)
    minutes_month = int(minutes.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
    if minutes_month < 30:
        return None
    names = ", ".join(f"{feature.repo}#{feature.number}" for feature in story.features if feature.failed)
    pct = round(float(dora.change_failure_rate) * 100)
    restore = fmt_duration(dora.time_to_restore_us)
    restore_he = fmt_duration(dora.time_to_restore_us, hebrew=True)
    return Recommendation(
        "change-failure",
        "Block merge while required CI is red, and name an owner who reverts a bad production deploy the same day.",
        "חסמו מיזוג כש-CI הנדרש אדום, וקבעו אחראי שמחזיר פריסה כושלת באותו היום.",
        (
            f"{dora.failed_changes} of {dora.shipped_changes} shipped changes failed ({pct}%): {names}. "
            f"Median time to restore, which is the fixes stage, was {restore}."
        ),
        (
            f"{dora.failed_changes} מתוך {dora.shipped_changes} שינויים שנמסרו נכשלו ({pct}%): {names}. "
            f"חציון הזמן לשיקום, שהוא שלב התיקונים, היה {restore_he}."
        ),
        (
            f"Holding the failure rate at 15% would avoid about {minutes_month} minutes/month of restore time "
            f"at this deploy rate ({dora.deploy_source})."
        ),
        (f"החזקת שיעור הכשל על 15% תחסוך כ-{minutes_month} דקות בחודש של זמן שיקום בקצב הפריסה הזה."),
        0,
        0,
        minutes_month,
    )


def _testing(story: Story, scale: Decimal) -> Recommendation | None:
    usable = [feature for feature in story.features if feature.lead_time_us > 0]
    if not usable:
        return None
    testing = [feature.stages[2].duration_us for feature in usable]
    leads = [feature.lead_time_us for feature in usable]
    med_test = int(median(testing))
    med_lead = int(median(leads))
    if med_lead <= 0 or med_test < 10 * US_PER_MIN:
        return None
    if med_test / med_lead < 0.5:
        return None
    saved_each = Decimal("0.3") * Decimal(med_test) / Decimal(US_PER_MIN)
    monthly = saved_each * Decimal(len(usable)) * scale
    minutes_month = int(monthly.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
    if minutes_month < 15:
        return None
    pct = round(100 * med_test / med_lead)
    worst = max(usable, key=lambda feature: feature.stages[2].duration_us)
    return Recommendation(
        "shrink-testing",
        (
            f"Cache the dependency install in CI and skip jobs that already passed on the same SHA. "
            f"Start with {worst.repo}#{worst.number}, where testing was "
            f"{fmt_duration(worst.stages[2].duration_us)}."
        ),
        (
            f"שמרו במטמון את התקנת התלויות ב-CI ודלגו על עבודות שכבר עברו על אותו SHA. "
            f"התחילו ב-{worst.repo}#{worst.number}, שם הבדיקות נמשכו "
            f"{fmt_duration(worst.stages[2].duration_us, hebrew=True)}."
        ),
        (
            f"Median testing stage is {fmt_duration(med_test)} and that is {pct}% of median lead time "
            f"({fmt_duration(med_lead)}, which is testing + deploy) across {len(usable)} features."
        ),
        (
            f"חציון שלב הבדיקות הוא {fmt_duration(med_test, hebrew=True)} וזה {pct}% מחציון זמן ההובלה "
            f"({fmt_duration(med_lead, hebrew=True)}, שהוא בדיקות + פריסה) על פני {len(usable)} פיצ'רים."
        ),
        (
            f"A 30% shorter testing stage is about {int(saved_each)} minutes per feature, "
            f"{minutes_month} minutes/month at this feature rate."
        ),
        (f"קיצור של 30% בשלב הבדיקות הוא כ-{int(saved_each)} דקות לפיצ'ר, {minutes_month} דקות בחודש בקצב הזה."),
        0,
        0,
        minutes_month,
    )


def _tier_split(story: Story, scale: Decimal) -> Recommendation | None:
    def bucket(tier: str) -> list[Feature]:
        return [feature for feature in story.features if feature.tier == tier and feature.sloc > 0]

    bench_features = bucket("S") or bucket("M")
    if not bench_features:
        return None
    bench_sloc = sum(feature.sloc for feature in bench_features)
    bench_list = sum(feature.list_micro for feature in bench_features)
    if bench_sloc <= 0 or bench_list <= 0:
        return None
    bench_tier = bench_features[0].tier
    candidates = bucket("XL") or bucket("L")
    worst: tuple[int, Feature] | None = None
    for feature in candidates:
        if feature.list_micro <= 0:
            continue
        # micro-dollars per hand-written line, compared with the benchmark tier.
        feature_rate = feature.list_micro / feature.sloc
        bench_rate = bench_list / bench_sloc
        if feature_rate <= bench_rate * 1.5:
            continue
        list_save = int(feature.list_micro - bench_rate * feature.sloc)
        if list_save <= 0:
            continue
        billed_save = (
            mul_div_half_even(feature.billed_micro, list_save, feature.list_micro) if feature.list_micro else 0
        )
        score = billed_save or list_save
        if worst is None or score > worst[0]:
            worst = (score, feature)
    if worst is None:
        return None
    feature = worst[1]
    bench_rate = bench_list / bench_sloc
    list_save = int(feature.list_micro - bench_rate * feature.sloc)
    billed_save = mul_div_half_even(feature.billed_micro, list_save, feature.list_micro) if feature.list_micro else 0
    billed_month = _month(billed_save, scale)
    list_month = _month(list_save, scale)
    if billed_month <= 0 and list_month < 5_000_000:
        return None
    per_100_feature = int(feature.list_micro / feature.sloc * 100)
    per_100_bench = int(bench_list / bench_sloc * 100)
    return Recommendation(
        "split-large-change",
        (
            f"Split {feature.repo}#{feature.number} into reviews of at most 300 hand-written lines "
            f"(tier M or smaller) before the agent keeps going."
        ),
        (
            f"פצלו את {feature.repo}#{feature.number} לסקירות של לכל היותר 300 שורות כתובות יד "
            f"(דרגה M או קטנה יותר) לפני שהסוכן ממשיך."
        ),
        (
            f"{feature.repo}#{feature.number} is tier {feature.tier}: {feature.sloc} hand-written lines, "
            f"list {_usd(feature.list_micro)} ({_usd(per_100_feature)} per 100 lines). "
            f"Tier {bench_tier} in this window was {_usd(per_100_bench)} per 100 lines."
        ),
        (
            f"{feature.repo}#{feature.number} בדרגה {feature.tier}: {feature.sloc} שורות כתובות יד, "
            f"מחירון {_usd(feature.list_micro)} ({_usd(per_100_feature)} ל-100 שורות). "
            f"דרגה {bench_tier} בחלון הזה הייתה {_usd(per_100_bench)} ל-100 שורות."
        ),
        (
            f"At the tier {bench_tier} list rate the same lines would have been about "
            f"{_usd(list_month)}/month less on the list price"
            + (
                f" and {_usd(billed_month)}/month less billed."
                if billed_month
                else ", with no billed saving while the pool covers it."
            )
        ),
        (
            f"לפי מחיר המחירון של דרגה {bench_tier} אותן שורות היו עולות כ-"
            f"{_usd(list_month)} פחות לחודש במחירון"
            + (
                f" וכ-{_usd(billed_month)} פחות בחיוב."
                if billed_month
                else ", בלי חיסכון בחיוב כל עוד המכסה מכסה את זה."
            )
        ),
        billed_month,
        list_month,
        0,
    )


def _usd(micro: int) -> str:
    amount = (Decimal(micro) / Decimal(1_000_000)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    return f"${amount}"
