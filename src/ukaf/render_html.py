"""One self-contained HTML file. Charts are inline SVG, so the page works offline."""

from __future__ import annotations

import html
from decimal import Decimal
from statistics import median

from ukaf import SPONSOR_LINE, SPONSOR_URL
from ukaf.dora import Dora
from ukaf.i18n import stage_label, t
from ukaf.money import MICRO, money, mul_div_half_even
from ukaf.recommend import Recommendation
from ukaf.reconcile import Check
from ukaf.serialize import _feature_prose, _opening, _rubric, _tiers
from ukaf.story import STAGE_NAMES, Feature, Story
from ukaf.timeutil import fmt_duration

# Stage colors stay consistent across charts and tables.
COLORS = {
    "planning": "#7C9CFF",
    "development": "#4FD1C5",
    "testing": "#F6C453",
    "deploy": "#A78BFA",
    "fixes": "#F87171",
    "overhead": "#8A94B8",
}


def render_html(
    story: Story,
    dora: Dora,
    checks: list[Check],
    recommendations: list[Recommendation],
    *,
    lang: str,
) -> str:
    hebrew = lang == "he"
    ok = all(item.ok for item in checks)
    status = t(lang, "pass") if ok else t(lang, "fail")
    status_class = "pass" if ok else "fail"
    parts = [
        "<!DOCTYPE html>",
        f'<html lang="{t(lang, "lang")}" dir="{t(lang, "dir")}">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{html.escape(t(lang, 'title'))}</title>",
        f"<style>{_CSS}</style>",
        "</head>",
        "<body>",
        '<header class="top">',
        f'<p class="kicker">{html.escape(t(lang, "kicker"))}</p>',
        f"<h1>{t(lang, 'hero_first')} <em>{t(lang, 'hero_last')}</em></h1>",
        _headlines(story, lang),
        f'<p class="lede">{html.escape(_opening(story, lang))}</p>',
        f'<p class="sponsor"><a href="{SPONSOR_URL}">{html.escape(t(lang, "sponsor"))}</a></p>',
        "</header>",
        "<main>",
        f'<section class="banner {status_class}">',
        f"<strong>{html.escape(t(lang, 'reconciliation'))}: {html.escape(status)}</strong>",
        f"<span>{len(checks)} {t(lang, 'checks')}. "
        + (
            "Every stage adds up to its feature, and every feature plus overhead adds up to the export."
            if not hebrew
            else "כל שלב מסתכם לפיצ'ר שלו, וכל הפיצ'רים ועוד התקורה מסתכמים לייצוא."
        )
        + "</span>",
        "</section>",
        _card("waterfall", t(lang, "stage_story"), _waterfall(story, lang)),
        _card("tiers", t(lang, "tier_story"), _tier_breakdown(story, lang)),
        _card("daily", t(lang, "priciest_day"), _daily(story, lang)),
        _card("recommendations", t(lang, "recommendations"), _recs(recommendations, lang, hebrew)),
        _card("delivery", t(lang, "dora"), _dora_block(dora, lang, hebrew)),
    ]
    details = [
        _details(t(lang, "models"), _model_table(story, lang)),
        _details(
            t(lang, "reconciliation"),
            "<ul class='checks'>"
            + "".join(
                f"<li class='{('ok' if item.ok else 'bad')}'><code>{'OK' if item.ok else 'FAIL'}</code> "
                f"{html.escape(item.name)} — {html.escape(item.detail)}</li>"
                for item in checks
            )
            + "</ul>",
        ),
        _details(
            t(lang, "assumptions"),
            "<ul>" + "".join(f"<li>{html.escape(item)}</li>" for item in story.assumptions) + "</ul>",
        ),
    ]
    if story.features:
        details.append(
            _details(
                t(lang, "features_heading"),
                "".join(_feature_section(feature, lang, hebrew) for feature in story.features),
            )
        )
    parts.append(_card("details", t(lang, "report_details"), "".join(details)))
    parts.append("</main>")
    parts.append(f"<footer>{html.escape(SPONSOR_LINE)}</footer>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def _feature_section(feature: Feature, lang: str, hebrew: bool) -> str:
    rows = []
    for stage in feature.stages:
        rows.append(
            "<tr>"
            f"<td><span class='swatch' style='background:{COLORS[stage.name]}'></span>"
            f"{html.escape(stage_label(lang, stage.name))}</td>"
            f"<td>{html.escape(fmt_duration(stage.duration_us, hebrew=hebrew))}</td>"
            f"<td>{stage.events}</td>"
            f"<td>{money(stage.list_micro)}</td>"
            f"<td>{money(stage.billed_micro)}</td>"
            "</tr>"
        )
    rows.append(
        "<tr class='sum'>"
        f"<td>{html.escape(t(lang, 'total'))}</td>"
        f"<td>{html.escape(fmt_duration(feature.duration_us, hebrew=hebrew))}</td>"
        f"<td>{feature.events}</td>"
        f"<td>{money(feature.list_micro)}</td>"
        f"<td>{money(feature.billed_micro)}</td>"
        "</tr>"
    )
    failed = ""
    if feature.failed:
        failed = " · failed change" if lang != "he" else " · שינוי שנכשל"
    return (
        "<article class='feature'>"
        f"<h3><a href='{html.escape(feature.url)}'>{html.escape(feature.repo)}#{feature.number}</a> "
        f"{html.escape(feature.title)}</h3>"
        f"<p class='meta'>tier {html.escape(feature.tier)} · {feature.sloc} SLOC · "
        f"{html.escape(feature.author)}{failed}</p>"
        f"<p>{html.escape(_feature_prose(feature, lang))}</p>"
        f"{_stacked(feature)}"
        "<table><thead><tr>"
        f"<th>{html.escape(t(lang, 'stage'))}</th>"
        f"<th>{html.escape(t(lang, 'duration'))}</th>"
        f"<th>{html.escape(t(lang, 'events'))}</th>"
        f"<th>{html.escape(t(lang, 'list'))}</th>"
        f"<th>{html.escape(t(lang, 'billed'))}</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        f"<p class='identity'>Lead time = testing + deploy = "
        f"{html.escape(fmt_duration(feature.lead_time_us, hebrew=hebrew))}.</p>"
        "</article>"
    )


def _stacked(feature: Feature) -> str:
    total = feature.duration_us or 1
    x = 0.0
    rects = []
    for stage in feature.stages:
        width = 100.0 * stage.duration_us / total
        rects.append(
            f"<rect x='{x:.4f}' y='0' width='{width:.4f}' height='18' "
            f"fill='{COLORS[stage.name]}'><title>{html.escape(stage.name)}</title></rect>"
        )
        x += width
    return f"<svg class='bar' viewBox='0 0 100 18' role='img' aria-hidden='true'>{''.join(rects)}</svg>"


def _model_table(story: Story, lang: str) -> str:
    body = []
    for row in story.models:
        body.append(
            "<tr>"
            f"<td>{html.escape(row.model)}</td>"
            f"<td>{html.escape(row.priced_as)}</td>"
            f"<td>{row.events}</td>"
            f"<td>{money(row.list_micro)}</td>"
            f"<td>{money(row.billed_micro)}</td>"
            "</tr>"
        )
    body.append(
        "<tr class='sum'>"
        f"<td colspan='2'>{html.escape(t(lang, 'total'))}</td>"
        f"<td>{story.events}</td>"
        f"<td>{money(story.list_micro)}</td>"
        f"<td>{money(story.billed_micro)}</td>"
        "</tr>"
    )
    return (
        "<table><thead><tr><th>Model</th><th>Priced as</th>"
        f"<th>{html.escape(t(lang, 'events'))}</th>"
        f"<th>{html.escape(t(lang, 'list'))}</th>"
        f"<th>{html.escape(t(lang, 'billed'))}</th>"
        "</tr></thead><tbody>" + "".join(body) + "</tbody></table>"
    )


def _tier_table(story: Story, lang: str) -> str:
    body = []
    list_sum = 0
    billed_sum = 0
    for row in _tiers(story):
        list_sum += row["list_micro"]
        billed_sum += row["billed_micro"]
        per = "—"
        if row["sloc"]:
            per = money(int(row["list_micro"] / row["sloc"] * 100))
        body.append(
            "<tr>"
            f"<td>{row['tier']}</td>"
            f"<td>{row['features']}</td>"
            f"<td>{row['sloc']}</td>"
            f"<td>{per}</td>"
            f"<td>{row['list_usd']}</td>"
            f"<td>{row['billed_usd']}</td>"
            "</tr>"
        )
    body.append(
        "<tr class='sum'>"
        f"<td>{html.escape(t(lang, 'features_heading'))}</td><td></td><td></td><td></td>"
        f"<td>{money(list_sum)}</td><td>{money(billed_sum)}</td></tr>"
    )
    body.append(
        "<tr>"
        f"<td>{html.escape(t(lang, 'overhead'))}</td><td></td><td></td><td></td>"
        f"<td>{money(story.overhead.list_micro)}</td><td>{money(story.overhead.billed_micro)}</td></tr>"
    )
    body.append(
        "<tr class='sum'>"
        f"<td>{html.escape(t(lang, 'total'))}</td><td></td><td></td><td></td>"
        f"<td>{money(list_sum + story.overhead.list_micro)}</td>"
        f"<td>{money(billed_sum + story.overhead.billed_micro)}</td></tr>"
    )
    per_header = "List / 100 SLOC" if lang != "he" else "מחירון / 100 שורות"
    return (
        "<table><thead><tr><th>Tier</th><th>Features</th><th>SLOC</th>"
        f"<th>{html.escape(per_header)}</th>"
        f"<th>{html.escape(t(lang, 'list'))}</th>"
        f"<th>{html.escape(t(lang, 'billed'))}</th>"
        "</tr></thead><tbody>" + "".join(body) + "</tbody></table>"
    )


def _dora_block(dora: Dora, lang: str, hebrew: bool) -> str:
    lead = fmt_duration(dora.lead_time_us, hebrew=hebrew) if dora.lead_time_us is not None else "—"
    restore = fmt_duration(dora.time_to_restore_us, hebrew=hebrew) if dora.time_to_restore_us is not None else "—"
    cfr = "—" if dora.change_failure_rate is None else f"{dora.change_failure_rate:.0%}"
    note = (
        "Lead time is the median of (testing + deploy) across shipped changes. "
        "Time to restore is the median fixes stage on failed changes. "
        "Neither number is a second timeline beside the stages above."
        if lang != "he"
        else "זמן ההובלה הוא החציון של (בדיקות + פריסה) על שינויים שנמסרו. "
        "הזמן לשיקום הוא חציון שלב התיקונים בשינויים שנכשלו. "
        "אף אחד מהמספרים אינו ציר זמן שני לצד השלבים למעלה."
    )
    return (
        f"<p>{html.escape(note)}</p>"
        "<div class='metrics'>"
        f"<div><span>{dora.deploys_per_week:.2f}</span><small>deploys / week</small>"
        f"<small>{html.escape(dora.deploy_source)}</small></div>"
        f"<div><span>{html.escape(lead)}</span><small>lead time</small></div>"
        f"<div><span>{html.escape(cfr)}</span><small>change failure rate "
        f"({dora.failed_changes}/{dora.shipped_changes})</small></div>"
        f"<div><span>{html.escape(restore)}</span><small>time to restore</small></div>"
        "</div>"
    )


def _recs(recommendations: list[Recommendation], lang: str, hebrew: bool) -> str:
    if not recommendations:
        empty = "No rule fired on this window." if lang != "he" else "אף כלל לא הופעל בחלון הזה."
        return f"<p>{html.escape(empty)}</p>"
    blocks = []
    for item in recommendations:
        action = item.action_he if hebrew else item.action_en
        evidence = item.evidence_he if hebrew else item.evidence_en
        impact = item.impact_he if hebrew else item.impact_en
        blocks.append(
            "<article class='rec'>"
            f"<h3>{html.escape(action)}</h3>"
            f"<p><strong>{html.escape(t(lang, 'evidence'))}.</strong> {html.escape(evidence)}</p>"
            f"<p><strong>{html.escape(t(lang, 'impact'))}.</strong> {html.escape(impact)}</p>"
            "</article>"
        )
    return "".join(blocks)


def _display_money(micro: int) -> str:
    if 0 < abs(micro) < MICRO // 100:
        return money(micro)
    return f"${Decimal(micro) / MICRO:,.2f}" if micro >= 0 else f"-${Decimal(-micro) / MICRO:,.2f}"


def _card(section_id: str, title: str, body: str) -> str:
    return f"<section class='card' id='{section_id}'><h2>{html.escape(title)}</h2>{body}</section>"


def _details(label: str, body: str) -> str:
    return f"<details><summary>{html.escape(label)}</summary>{body}</details>"


def _tile(label: str, value: str, color: str = "") -> str:
    return f"<div class='card'><small>{label}</small><strong class='{color}'><bdi>{value}</bdi></strong></div>"


def _headlines(story: Story, lang: str) -> str:
    count = len(story.features)
    attributed = story.list_micro - story.overhead.list_micro
    average = _display_money(mul_div_half_even(attributed, 1, count)) if count else "—"
    return (
        "<div class='metrics headline'>"
        + _tile(t(lang, "export_list"), _display_money(story.list_micro), "list")
        + _tile(t(lang, "export_billed"), _display_money(story.billed_micro), "billed")
        + _tile(t(lang, "per_feature"), average)
        + _tile(t(lang, "features_heading"), str(count))
        + "</div>"
    )


def _rect(x: float, width: float, y1: float, y2: float, color: str, label: str) -> str:
    return (
        f"<rect x='{x:.2f}' y='{min(y1, y2):.2f}' width='{width:.2f}' height='{abs(y1 - y2):.2f}' "
        f"rx='5' fill='{color}'><title>{html.escape(label)}</title></rect>"
    )


def _cost_table(rows: list[tuple[str, int, int, str]], header: str, lang: str) -> str:
    return (
        f"<table><thead><tr><th>{html.escape(header)}</th><th>{t(lang, 'list')}</th>"
        f"<th>{t(lang, 'billed')}</th></tr></thead><tbody>"
        + "".join(
            f"<tr><th scope='row'><span class='swatch' style='background:{color}'></span>{html.escape(label)}</th>"
            f"<td>{money(listed)}</td><td>{money(billed)}</td></tr>"
            for label, listed, billed, color in rows
        )
        + "</tbody></table>"
    )


def _waterfall(story: Story, lang: str) -> str:
    stages = {name: [0, 0] for name in STAGE_NAMES}
    for feature in story.features:
        for stage in feature.stages:
            stages[stage.name][0] += stage.list_micro
            stages[stage.name][1] += stage.billed_micro
    rows = [(t(lang, name), *stages[name], COLORS[name]) for name in STAGE_NAMES]
    overhead = (t(lang, "overhead"), story.overhead.list_micro, story.overhead.billed_micro, COLORS["overhead"])
    total = (t(lang, "total"), story.list_micro, story.billed_micro, "#E8ECF8")
    rows.extend((overhead, total))

    steps = []
    cumulative = 0
    for _, listed, _, _ in rows[:-1]:
        steps.append((cumulative, cumulative + listed))
        cumulative += listed
    steps.append((0, story.list_micro))
    low = min(min(step) for step in steps)
    high = max(max(step) for step in steps)

    def y(value: int) -> float:
        return 203 - 166 * (value - low) / (high - low or 1)

    svg = [
        "<svg class='chart' viewBox='0 0 840 214' role='img' "
        f"aria-label='{t(lang, 'stage_story')} · {t(lang, 'list')}'>"
    ]
    for tick in range(5):
        grid_y = 37 + tick * 166 / 4
        svg.append(f"<path class='gridline' d='M0 {grid_y}H840'/>")
    svg.append(f"<path class='baseline' d='M0 {y(0):.2f}H840'/>")
    for index, ((label, listed, _, color), (start, end)) in enumerate(zip(rows, steps, strict=True)):
        x = index * 120 + 23
        svg.append(_rect(x, 74, y(start), y(end), color, f"{label} · {money(listed)}"))
        if index < len(steps) - 1:
            svg.append(f"<path class='connector' d='M{x + 74} {y(end):.2f}h46'/>")
        svg.append(
            f"<text x='{x + 37}' y='{min(y(start), y(end)) - 10:.2f}' text-anchor='middle' "
            f"class='chart-value' direction='ltr'>{_display_money(listed)}</text>"
        )
    svg.append("</svg>")
    labels = (
        "<div class='chart-labels'>"
        + "".join(f"<span dir='auto'>{html.escape(label)}</span>" for label, *_ in rows)
        + "</div>"
    )
    features = [
        (f"{feature.repo}#{feature.number}", feature.list_micro, feature.billed_micro, COLORS["development"])
        for feature in story.features
    ]
    return (
        f"<p>{t(lang, 'stage_caption')}</p>"
        f"<div class='chart-scroll' dir='ltr'><div class='waterfall'>{''.join(svg)}{labels}</div></div>"
        + _cost_table(rows, t(lang, "stage"), lang)
        + _details(
            t(lang, "features_heading") + " + " + t(lang, "overhead"),
            _cost_table([*features, overhead, total], t(lang, "feature"), lang)
            + f"<p>{t(lang, 'overhead')} · {story.overhead.events} {t(lang, 'events')} · "
            f"{story.overhead.tokens} {t(lang, 'tokens')}</p>",
        )
    )


def _tier_breakdown(story: Story, lang: str) -> str:
    rows = _tiers(story)
    averages = [mul_div_half_even(row["list_micro"], 1, row["features"]) if row["features"] else 0 for row in rows]
    peak = max(map(abs, averages)) or 1
    bars = "".join(
        f"<div class='tier-row'><strong class='tier-badge'>{row['tier']}</strong><div>"
        f"<div class='tier-meta'><span>{row['features']} {t(lang, 'features_heading')} · {row['sloc']} SLOC</span>"
        f"<span>{t(lang, 'list')} <bdi>{_display_money(row['list_micro'])}</bdi> · "
        f"{t(lang, 'billed')} <bdi>{_display_money(row['billed_micro'])}</bdi></span></div>"
        f"<div class='tier-bar' aria-hidden='true'><span style='width:{abs(average) / peak:.4%}'></span></div></div>"
        f"<strong><bdi>{_display_money(average) if row['features'] else '—'}</bdi>"
        f"<small>{t(lang, 'per_feature')}</small></strong></div>"
        for row, average in zip(rows, averages, strict=True)
    )
    return f"<p>{html.escape(_rubric(lang))}</p>{bars}" + _details(t(lang, "tiers"), _tier_table(story, lang))


def _daily(story: Story, lang: str) -> str:
    days = story.daily_spend
    if not days:
        return f"<p>{t(lang, 'no_daily')}</p>"
    priciest = max(days, key=lambda row: row.list_micro)
    typical = round(median(Decimal(row.list_micro) for row in days))
    bases = [row.list_micro - row.fast_list_micro for row in days]
    totals = [row.list_micro for row in days]
    low = min(0, min(bases), min(totals))
    high = max(0, max(bases), max(totals))

    def y(value: int) -> float:
        return 172 - 145 * (value - low) / (high - low or 1)

    width = max(640, len(days) * 42)
    gap = width / len(days)
    bar_width = min(gap * 0.66, 78)
    svg = [
        f"<svg class='chart' style='min-width:{width * 0.72:.0f}px' viewBox='0 0 {width} 210' role='img' "
        f"aria-label='{t(lang, 'daily_caption')}'>",
        f"<path class='baseline' d='M0 {y(0):.2f}H{width}'/>",
    ]
    for index, (row, base) in enumerate(zip(days, bases, strict=True)):
        center = gap * (index + 0.5)
        x = center - bar_width / 2
        svg.append(_rect(x, bar_width, y(0), y(base), COLORS["planning"], f"{row.day} · {money(base)}"))
        if row.fast_list_micro:
            svg.append(
                _rect(
                    x,
                    bar_width,
                    y(base),
                    y(row.list_micro),
                    COLORS["fixes"],
                    f"{row.day} · Fast {money(row.fast_list_micro)}",
                )
            )
        highlight = " class='peak-date'" if row is priciest else ""
        svg.append(
            f"<text x='{center:.2f}' y='197' text-anchor='middle' direction='ltr'{highlight}>{row.day:%m-%d}</text>"
        )
    svg.append(f"<path class='median' d='M0 {y(typical):.2f}H{width}'/></svg>")
    table = (
        f"<table><thead><tr><th>UTC</th><th>{t(lang, 'list')}</th><th>{t(lang, 'billed')}</th>"
        "<th>Fast</th></tr></thead><tbody>"
        + "".join(
            f"<tr><th scope='row'><bdi>{row.day}</bdi></th><td>{money(row.list_micro)}</td>"
            f"<td>{money(row.billed_micro)}</td><td>{money(row.fast_list_micro)}</td></tr>"
            for row in days
        )
        + "</tbody></table>"
    )
    return (
        f"<p>{t(lang, 'daily_caption')}</p><div class='metrics daily-metrics'>"
        + _tile(f"<bdi>{priciest.day}</bdi> · {t(lang, 'list')}", _display_money(priciest.list_micro), "list")
        + _tile(t(lang, "billed"), _display_money(priciest.billed_micro), "billed")
        + _tile(t(lang, "fast_on_peak"), _display_money(priciest.fast_list_micro), "fast")
        + f"</div><div class='chart-scroll' dir='ltr'>{''.join(svg)}</div>"
        f"<p class='legend'><span class='swatch list-swatch'></span>{t(lang, 'standard_spend')} · "
        f"<span class='swatch fast-swatch'></span>Fast · "
        f"<span class='median-key'></span>{t(lang, 'daily_baseline')} <bdi>{_display_money(typical)}</bdi></p>"
        + _details(t(lang, "daily_details"), table)
    )


_CSS = """
:root {
  color-scheme: dark;
  --paper: #0b1020;
  --card: #141b33;
  --line: #2e3a62;
  --ink: #e8ecf8;
  --muted: #a9b3d6;
  --blue: #7c9cff;
  --teal: #4fd1c5;
  --gold: #f6c453;
  --red: #f87171;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  padding: clamp(1rem, 4vw, 3.5rem);
  min-height: 100vh;
  background: radial-gradient(1100px 620px at 85% -140px, #24306b, transparent 75%), var(--paper);
  color: var(--ink);
  font: 1rem/1.55 system-ui, sans-serif;
}
.top, main, footer { max-width: 1080px; margin-inline: auto; }
h1, h2, h3, p { margin-block: 0; }
h1, h2, h3 { line-height: 1.12; }
h1 { max-width: 16ch; font-size: clamp(2.5rem, 6.4vw, 4.6rem); letter-spacing: -.045em; margin-block: 1rem 1.5rem; }
h2 { font-size: clamp(1.55rem, 3.3vw, 2.45rem); letter-spacing: -.035em; margin-bottom: .6rem; }
h3 { font-size: 1.13rem; }
h1 em { color: var(--teal); font-style: normal; }
p { color: var(--muted); margin-block: .6rem; }
a { color: #a9beff; text-underline-offset: .2em; }
.kicker {
  display: inline-block; margin: 0; padding: .25rem .8rem;
  border: 1px solid var(--line); border-radius: 999px; background: var(--card); color: var(--ink);
}
.sponsor { font-size: .85rem; }
.lede { max-width: 86ch; overflow-wrap: anywhere; }
.card {
  min-width: 0; padding: clamp(.85rem, 2.5vw, 1.65rem);
  border: 1px solid var(--line); border-radius: 1.25rem; background: var(--card);
}
main > .card, .banner { margin-block: 1rem; }
.banner {
  display: flex; flex-wrap: wrap; gap: .25rem 1rem; padding: .7rem 1rem;
  border: 1px solid var(--line); border-radius: .75rem; color: var(--muted);
}
.banner.pass strong, .billed { color: var(--teal); }
.banner.fail strong, .fast, .checks .bad { color: var(--red); }
.list { color: var(--blue); }
.metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .7rem; }
.metrics small, .tier-row small { display: block; color: var(--muted); font-weight: 500; }
.metrics strong, .metrics div > span {
  display: block; font-size: clamp(1.4rem, 3.5vw, 2.65rem);
  line-height: 1.16; font-weight: 800; letter-spacing: -.04em;
  font-variant-numeric: tabular-nums; overflow-wrap: anywhere;
}
#delivery .metrics div, .daily-metrics .card { padding: .8rem; border-radius: .8rem; background: #10162c; }
.daily-metrics { grid-template-columns: repeat(3, minmax(0, 1fr)); margin-block: 1rem; }
.chart-scroll { overflow-x: auto; }
.chart { display: block; width: 100%; height: auto; font: 15px system-ui, sans-serif; fill: var(--muted); }
.chart-value, .peak-date { fill: var(--ink); font-weight: 800; }
.chart-value { font-size: 17px; }
.waterfall { min-width: 570px; }
.chart-labels { display: grid; grid-template-columns: repeat(7, 1fr); text-align: center; font-size: .8rem; color: var(--muted); }
.chart-labels span { padding-inline: .25rem; }
.gridline { stroke: var(--line); opacity: .55; }
.baseline, .connector { stroke: #8794bb; }
.connector, .median { stroke-dasharray: 5 5; }
.median { stroke: var(--gold); stroke-width: 1.5px; }
.median-key { display: inline-block; width: 1rem; border-top: 2px dashed var(--gold); vertical-align: middle; }
table { width: 100%; border-collapse: collapse; font-size: .87rem; margin-block: .6rem; font-variant-numeric: tabular-nums; }
th, td { text-align: start; padding: .38rem .45rem; border-bottom: 1px solid var(--line); overflow-wrap: anywhere; }
th { font-weight: 650; }
thead, .meta, .identity, .legend { color: var(--muted); font-size: .86rem; }
tr.sum, #waterfall > table tr:last-child { background: #1e2850; font-weight: 700; }
.swatch { display: inline-block; width: .65rem; height: .65rem; border-radius: .15rem; margin-inline-end: .4rem; }
.list-swatch { background: var(--blue); }
.fast-swatch { background: var(--red); }
.bar { width: 100%; height: 14px; display: block; border-radius: 6px; margin-block: .8rem; }
details { overflow-x: auto; margin-top: .8rem; padding-top: .65rem; border-top: 1px solid var(--line); }
summary { cursor: pointer; color: #cad3f4; font-weight: 650; }
.feature { padding-block: 1rem; border-bottom: 1px solid var(--line); }
.tier-row { display: grid; grid-template-columns: 3rem minmax(0, 1fr) minmax(6rem, auto); gap: .8rem; align-items: center; margin-block: 1rem; }
.tier-badge { border-radius: .65rem; padding: .5rem 0; background: #1e2850; color: var(--gold); text-align: center; font-size: 1.2rem; }
.tier-meta { display: flex; justify-content: space-between; flex-wrap: wrap; gap: .1rem .7rem; color: var(--muted); font-size: .82rem; }
.tier-bar { height: .8rem; margin-top: .35rem; border-radius: 999px; background: #222c51; overflow: hidden; }
.tier-bar span { display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg, var(--blue), #a78bfa); }
.rec { padding: .9rem 1rem; border: 1px solid var(--line); border-radius: .8rem; margin-top: .7rem; background: #10162c; }
.rec:first-of-type { border-color: var(--teal); }
.rec p { margin-bottom: 0; }
.rec p strong { color: var(--gold); }
.rec p:last-child strong { color: var(--teal); }
footer { margin-top: 2rem; color: var(--muted); font-size: .85rem; }
@media (max-width: 680px) {
  .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .tier-row { grid-template-columns: 2.3rem minmax(0, 1fr); gap: .4rem .7rem; }
  .tier-row > strong:last-child { grid-column: 2; }
  table { min-width: 275px; }
  .card { overflow-x: auto; }
}
"""
