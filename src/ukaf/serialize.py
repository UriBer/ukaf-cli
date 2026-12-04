"""JSON and Markdown views of a story. Same numbers as the HTML report."""

from __future__ import annotations

import json

from ukaf import SPONSOR_LINE, SPONSOR_URL, __version__
from ukaf.dora import Dora
from ukaf.i18n import stage_label, t
from ukaf.money import money
from ukaf.recommend import Recommendation
from ukaf.reconcile import Check
from ukaf.story import STAGE_NAMES, Story
from ukaf.timeutil import fmt_duration, iso

TIER_ORDER = ("S", "M", "L", "XL")


def story_document(
    story: Story,
    dora: Dora,
    checks: list[Check],
    recommendations: list[Recommendation],
    *,
    lang: str,
) -> dict:
    hebrew = lang == "he"
    return {
        "version": __version__,
        "language": lang,
        "sponsorship": SPONSOR_URL,
        "window": {
            "start": iso(story.window_start) if story.window_start else None,
            "end": iso(story.window_end) if story.window_end else None,
        },
        "totals": {
            **_money_block(story.events, story.tokens, story.list_micro, story.billed_micro),
            "list_micro_long_context": story.list_micro_long_context,
            "list_usd_long_context": money(story.list_micro_long_context),
            "long_context_unknown_events": story.long_context_unknown_events,
        },
        "features": [_feature_json(feature, hebrew) for feature in story.features],
        "overhead": {
            "events": story.overhead.events,
            "tokens": story.overhead.tokens,
            "list_micro": story.overhead.list_micro,
            "billed_micro": story.overhead.billed_micro,
            "list_usd": money(story.overhead.list_micro),
            "billed_usd": money(story.overhead.billed_micro),
            "on_demand_events": story.overhead.on_demand_events,
            "on_demand_billed_micro": story.overhead.on_demand_billed_micro,
        },
        "models": [
            {
                "model": row.model,
                "priced_as": row.priced_as,
                "fast": row.fast,
                "events": row.events,
                "tokens": row.tokens,
                "list_micro": row.list_micro,
                "billed_micro": row.billed_micro,
                "list_usd": money(row.list_micro),
                "billed_usd": money(row.billed_micro),
            }
            for row in story.models
        ],
        "tiers": _tiers(story),
        "dora": {
            "deploys": dora.deploys,
            "deploy_source": dora.deploy_source,
            "deploys_per_week": round(dora.deploys_per_week, 3),
            "lead_time_us": dora.lead_time_us,
            "lead_time": fmt_duration(dora.lead_time_us, hebrew=hebrew) if dora.lead_time_us is not None else None,
            "lead_time_identity": "testing + deploy",
            "change_failure_rate": dora.change_failure_rate,
            "failed_changes": dora.failed_changes,
            "shipped_changes": dora.shipped_changes,
            "time_to_restore_us": dora.time_to_restore_us,
            "time_to_restore": (
                fmt_duration(dora.time_to_restore_us, hebrew=hebrew) if dora.time_to_restore_us is not None else None
            ),
            "time_to_restore_identity": "fixes stage on failed changes",
        },
        "recommendations": [
            {
                "rule_id": item.rule_id,
                "action": item.action_he if hebrew else item.action_en,
                "evidence": item.evidence_he if hebrew else item.evidence_en,
                "impact": item.impact_he if hebrew else item.impact_en,
                "billed_month_micro": item.billed_month_micro,
                "list_month_micro": item.list_month_micro,
                "minutes_month": item.minutes_month,
            }
            for item in recommendations
        ],
        "reconciliation": {
            "ok": all(item.ok for item in checks),
            "checks": [{"name": item.name, "ok": item.ok, "detail": item.detail} for item in checks],
        },
        "assumptions": list(story.assumptions),
    }


def dumps_json(document: dict) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def render_markdown(
    story: Story,
    dora: Dora,
    checks: list[Check],
    recommendations: list[Recommendation],
    *,
    lang: str,
) -> str:
    hebrew = lang == "he"
    ok = all(item.ok for item in checks)
    lines: list[str] = [
        f"# {t(lang, 'title')}",
        "",
        SPONSOR_LINE,
        "",
        _opening(story, lang),
        "",
        f"## {t(lang, 'waterfall')}",
        "",
        f"| | {t(lang, 'events')} | {t(lang, 'tokens')} | {t(lang, 'list')} | {t(lang, 'billed')} |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for feature in story.features:
        lines.append(
            f"| {feature.repo}#{feature.number} {feature.title} | {feature.events} | "
            f"{feature.tokens} | {money(feature.list_micro)} | {money(feature.billed_micro)} |"
        )
    lines.append(
        f"| {t(lang, 'overhead')} | {story.overhead.events} | {story.overhead.tokens} | "
        f"{money(story.overhead.list_micro)} | {money(story.overhead.billed_micro)} |"
    )
    lines.append(
        f"| **{t(lang, 'total')}** | **{story.events}** | **{story.tokens}** | "
        f"**{money(story.list_micro)}** | **{money(story.billed_micro)}** |"
    )
    lines.extend(["", f"## {t(lang, 'features_heading')}", ""])
    for feature in story.features:
        lines.append(f"### {feature.repo}#{feature.number} — {feature.title}")
        lines.append("")
        lines.append(_feature_prose(feature, lang))
        lines.append("")
        lines.append(f"| {t(lang, 'stage')} | {t(lang, 'duration')} | {t(lang, 'list')} | {t(lang, 'billed')} |")
        lines.append("| --- | ---: | ---: | ---: |")
        for stage in feature.stages:
            lines.append(
                f"| {stage_label(lang, stage.name)} | {fmt_duration(stage.duration_us, hebrew=hebrew)} | "
                f"{money(stage.list_micro)} | {money(stage.billed_micro)} |"
            )
        lines.append(
            f"| **{t(lang, 'total')}** | **{fmt_duration(feature.duration_us, hebrew=hebrew)}** | "
            f"**{money(feature.list_micro)}** | **{money(feature.billed_micro)}** |"
        )
        lines.append("")
        lines.append(
            f"DORA lead time = {t(lang, 'testing')} + {t(lang, 'deploy')} = "
            f"{fmt_duration(feature.lead_time_us, hebrew=hebrew)}."
        )
        lines.append("")
    lines.extend(
        [
            f"## {t(lang, 'reconciliation')}: {t(lang, 'pass') if ok else t(lang, 'fail')}",
            "",
        ]
    )
    for item in checks:
        mark = "ok" if item.ok else "FAIL"
        lines.append(f"- [{mark}] {item.name}: {item.detail}")
    lines.extend(["", f"## {t(lang, 'dora')}", ""])
    lines.append(f"- Deploy frequency: {dora.deploys_per_week:.2f} / week ({dora.deploy_source}).")
    if dora.lead_time_us is not None:
        lines.append(f"- Lead time (median of testing + deploy): {fmt_duration(dora.lead_time_us, hebrew=hebrew)}.")
    if dora.change_failure_rate is None:
        lines.append("- Change failure rate: no shipped changes.")
    else:
        lines.append(
            f"- Change failure rate: {dora.failed_changes}/{dora.shipped_changes} ({dora.change_failure_rate:.0%})."
        )
    if dora.time_to_restore_us is not None:
        lines.append(
            "- Time to restore (median fixes stage on failed changes): "
            f"{fmt_duration(dora.time_to_restore_us, hebrew=hebrew)}."
        )
    lines.extend(["", f"## {t(lang, 'tiers')}", "", _rubric(lang), ""])
    lines.append(f"| Tier | Features | SLOC | {t(lang, 'list')} | {t(lang, 'billed')} |")
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    for row in _tiers(story):
        lines.append(f"| {row['tier']} | {row['features']} | {row['sloc']} | {row['list_usd']} | {row['billed_usd']} |")
    lines.extend(["", f"## {t(lang, 'recommendations')}", ""])
    if not recommendations:
        lines.append("No rule fired on this window.")
    for index, item in enumerate(recommendations, start=1):
        action = item.action_he if hebrew else item.action_en
        evidence = item.evidence_he if hebrew else item.evidence_en
        impact = item.impact_he if hebrew else item.impact_en
        lines.append(f"### {index}. {action}")
        lines.append("")
        lines.append(f"- {t(lang, 'evidence')}: {evidence}")
        lines.append(f"- {t(lang, 'impact')}: {impact}")
        lines.append("")
    lines.extend(["", f"## {t(lang, 'assumptions')}", ""])
    for item in story.assumptions:
        lines.append(f"- {item}")
    lines.extend(["", "---", "", SPONSOR_LINE, ""])
    return "\n".join(lines)


def _feature_json(feature, hebrew: bool) -> dict:
    return {
        "repo": feature.repo,
        "number": feature.number,
        "title": feature.title,
        "url": feature.url,
        "author": feature.author,
        "tier": feature.tier,
        "sloc": feature.sloc,
        "sloc_excluded": feature.sloc_excluded,
        "files_counted": feature.files_counted,
        "files_excluded": feature.files_excluded,
        "failed": feature.failed,
        "events": feature.events,
        "tokens": feature.tokens,
        "list_micro": feature.list_micro,
        "billed_micro": feature.billed_micro,
        "list_usd": money(feature.list_micro),
        "billed_usd": money(feature.billed_micro),
        "duration_us": feature.duration_us,
        "lead_time_us": feature.lead_time_us,
        "lead_time_identity": "testing + deploy",
        "stages": [
            {
                "name": stage.name,
                "duration_us": stage.duration_us,
                "duration": fmt_duration(stage.duration_us, hebrew=hebrew),
                "events": stage.events,
                "tokens": stage.tokens,
                "list_micro": stage.list_micro,
                "billed_micro": stage.billed_micro,
                "list_usd": money(stage.list_micro),
                "billed_usd": money(stage.billed_micro),
            }
            for stage in feature.stages
        ],
    }


def _money_block(events: int, tokens: int, list_micro: int, billed_micro: int) -> dict:
    return {
        "events": events,
        "tokens": tokens,
        "list_micro": list_micro,
        "billed_micro": billed_micro,
        "list_usd": money(list_micro),
        "billed_usd": money(billed_micro),
    }


def _tiers(story: Story) -> list[dict]:
    rows = []
    for tier in TIER_ORDER:
        group = [feature for feature in story.features if feature.tier == tier]
        list_micro = sum(feature.list_micro for feature in group)
        billed_micro = sum(feature.billed_micro for feature in group)
        rows.append(
            {
                "tier": tier,
                "features": len(group),
                "sloc": sum(feature.sloc for feature in group),
                "list_micro": list_micro,
                "billed_micro": billed_micro,
                "list_usd": money(list_micro),
                "billed_usd": money(billed_micro),
            }
        )
    return rows


def _opening(story: Story, lang: str) -> str:
    if lang == "he":
        return (
            f"בייצוא יש {story.events} אירועים. מחיר המחירון {money(story.list_micro)}. "
            f"החשבונית (לפי דרישה בלבד; Included ו-Free מחויבים כאפס) היא {money(story.billed_micro)}. "
            f"{len(story.features)} פיצ'רים מסבירים {money(sum(f.list_micro for f in story.features))} מחירון "
            f"ו-{money(sum(f.billed_micro for f in story.features))} חיוב. "
            f"התקורה היא {money(story.overhead.list_micro)} מחירון ו-{money(story.overhead.billed_micro)} חיוב. "
            "סכום הפיצ'רים והתקורה שווה לייצוא."
        )
    return (
        f"The export has {story.events} events. List price is {money(story.list_micro)}. "
        f"The invoice (on-demand only; Included and Free bill as zero) is {money(story.billed_micro)}. "
        f"{len(story.features)} features account for "
        f"{money(sum(f.list_micro for f in story.features))} list and "
        f"{money(sum(f.billed_micro for f in story.features))} billed. "
        f"Overhead is {money(story.overhead.list_micro)} list and "
        f"{money(story.overhead.billed_micro)} billed. "
        "Feature totals plus overhead equal the export."
    )


def _feature_prose(feature, lang: str) -> str:
    stages = {stage.name: stage for stage in feature.stages}
    hebrew = lang == "he"
    bits = [fmt_duration(stages[name].duration_us, hebrew=hebrew) for name in STAGE_NAMES]
    if lang == "he":
        return (
            f"{feature.title} ({feature.repo}#{feature.number}) הוא שינוי בדרגה {feature.tier}: "
            f"{feature.sloc} שורות כתובות יד ב-{feature.files_counted} קבצים "
            f"({feature.sloc_excluded} שורות בקבצי נעילה או קבצים שנוצרו לא נספרו). "
            f"תכנון {bits[0]}, פיתוח {bits[1]}, בדיקות {bits[2]}, פריסה {bits[3]}, תיקונים {bits[4]}. "
            f"חמשת המקטעים נפגשים קצה אל קצה ומסתכמים ב-{fmt_duration(feature.duration_us, hebrew=True)}."
        )
    return (
        f"{feature.title} ({feature.repo}#{feature.number}) is a tier {feature.tier} change: "
        f"{feature.sloc} hand-written lines across {feature.files_counted} files "
        f"({feature.sloc_excluded} lines in lockfiles or generated files are not counted). "
        f"Planning ran {bits[0]}, development {bits[1]}, testing {bits[2]}, "
        f"deploy and acceptance {bits[3]}, fixes {bits[4]}. "
        f"Those five intervals meet end to end and add up to {fmt_duration(feature.duration_us)}."
    )


def _rubric(lang: str) -> str:
    if lang == "he":
        return (
            "הדרגה היא הגבוהה מבין שני הספים. שורות כתובות יד הן הוספות ועוד מחיקות "
            "בקבצים שאינם קובץ נעילה או קובץ שנוצר. "
            "S: מתחת ל-50 שורות ולכל היותר 3 קבצים. "
            "M: 50–299 שורות או 4–10 קבצים. "
            "L: 300–999 שורות או 11–30 קבצים. "
            "XL: 1000 שורות ומעלה או 31 קבצים ומעלה."
        )
    return (
        "The tier is the higher of the two gates. Hand-written lines are additions plus deletions "
        "on files that are not lockfiles or generated. "
        "S: under 50 lines and at most 3 files. "
        "M: 50–299 lines or 4–10 files. "
        "L: 300–999 lines or 11–30 files. "
        "XL: 1000 lines or more, or 31 files or more."
    )
