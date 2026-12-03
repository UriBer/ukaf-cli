"""One self-contained HTML file. Charts are inline SVG, so the page works offline."""

from __future__ import annotations

import html

from ukaf import SPONSOR_LINE, SPONSOR_URL
from ukaf.dora import Dora
from ukaf.i18n import stage_label, t
from ukaf.money import money
from ukaf.recommend import Recommendation
from ukaf.reconcile import Check
from ukaf.serialize import _feature_prose, _opening, _rubric, _tiers
from ukaf.story import Story
from ukaf.timeutil import fmt_duration

# Ink on warm paper. Stage colors are stable so a reader can match the bar to the table.
COLORS = {
    "planning": "#c4b49a",
    "development": "#1f6f5b",
    "testing": "#d4762c",
    "deploy": "#1e4d7b",
    "fixes": "#8c2f39",
    "overhead": "#6e675f",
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
        f"<h1>{html.escape(t(lang, 'title'))}</h1>",
        f'<p class="lede">{html.escape(_opening(story, lang))}</p>',
        f'<p class="sponsor"><a href="{SPONSOR_URL}">{html.escape(t(lang, "sponsor"))}</a></p>',
        "</header>",
        "<main>",
        f'<section class="banner {status_class}">',
        f"<strong>{html.escape(t(lang, 'reconciliation'))}: {html.escape(status)}</strong>",
        f"<span>{len(checks)} checks. "
        + (
            "Every stage adds up to its feature, and every feature plus overhead adds up to the export."
            if lang != "he"
            else "כל שלב מסתכם לפיצ'ר שלו, וכל הפיצ'רים ועוד התקורה מסתכמים לייצוא."
        )
        + "</span>",
        "</section>",
        f"<h2>{html.escape(t(lang, 'features_heading'))}</h2>",
    ]
    for feature in story.features:
        parts.append(_feature_section(feature, lang, hebrew))
    parts.append(f"<h2>{html.escape(t(lang, 'overhead'))}</h2>")
    parts.append(
        "<p>"
        + (
            "Spend with no pull request. It is not a sixth stage inside a feature, and it is not folded into a feature to make the chart look tidier."
            if lang != "he"
            else "הוצאה בלי בקשת משיכה. זה לא שלב שישי בתוך פיצ'ר, והוא לא נדחף לפיצ'ר כדי לייפות את התרשים."
        )
        + "</p>"
    )
    parts.append(
        "<table><thead><tr>"
        f"<th>{html.escape(t(lang, 'events'))}</th>"
        f"<th>{html.escape(t(lang, 'tokens'))}</th>"
        f"<th>{html.escape(t(lang, 'list'))}</th>"
        f"<th>{html.escape(t(lang, 'billed'))}</th>"
        "</tr></thead><tbody><tr>"
        f"<td>{story.overhead.events}</td>"
        f"<td>{story.overhead.tokens}</td>"
        f"<td>{money(story.overhead.list_micro)}</td>"
        f"<td>{money(story.overhead.billed_micro)}</td>"
        "</tr></tbody></table>"
    )
    parts.append(f"<h2>{html.escape(t(lang, 'waterfall'))}</h2>")
    parts.append(_waterfall(story, lang))
    parts.append(f"<h2>{html.escape(t(lang, 'reconciliation'))}</h2>")
    parts.append("<ul class='checks'>")
    for item in checks:
        mark = "ok" if item.ok else "bad"
        parts.append(
            f"<li class='{mark}'><code>{'OK' if item.ok else 'FAIL'}</code> "
            f"{html.escape(item.name)} — {html.escape(item.detail)}</li>"
        )
    parts.append("</ul>")
    parts.append(f"<h2>{html.escape(t(lang, 'models'))}</h2>")
    parts.append(
        "<p>"
        + (
            "This is the same export total, split by model. Do not add it to the feature table."
            if lang != "he"
            else "זה אותו סה״כ של הייצוא, בחלוקה לפי מודל. אל תחברו אותו לטבלת הפיצ'רים."
        )
        + "</p>"
    )
    parts.append(_model_table(story, lang))
    parts.append(f"<h2>{html.escape(t(lang, 'tiers'))}</h2>")
    parts.append(f"<p>{html.escape(_rubric(lang))}</p>")
    parts.append(_tier_table(story, lang))
    parts.append(f"<h2>{html.escape(t(lang, 'dora'))}</h2>")
    parts.append(_dora_block(dora, lang, hebrew))
    parts.append(f"<h2>{html.escape(t(lang, 'recommendations'))}</h2>")
    parts.append(_recs(recommendations, lang, hebrew))
    parts.append(f"<h2>{html.escape(t(lang, 'assumptions'))}</h2>")
    parts.append("<ul>")
    for item in story.assumptions:
        parts.append(f"<li>{html.escape(item)}</li>")
    parts.append("</ul>")
    parts.append("</main>")
    parts.append(f"<footer>{html.escape(SPONSOR_LINE)}</footer>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def _feature_section(feature, lang: str, hebrew: bool) -> str:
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


def _stacked(feature) -> str:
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


def _waterfall(story: Story, lang: str) -> str:
    rows = [
        (f"{feature.repo}#{feature.number}", feature.list_micro, feature.billed_micro, COLORS["development"])
        for feature in story.features
    ]
    rows.append((t(lang, "overhead"), story.overhead.list_micro, story.overhead.billed_micro, COLORS["overhead"]))
    rows.append((t(lang, "total"), story.list_micro, story.billed_micro, "#1c1915"))
    peak = max((max(item[1], item[2]) for item in rows), default=1) or 1
    width = 640
    row_h = 36
    height = row_h * len(rows) + 8
    label_w = 150
    chart_w = width - label_w - 16
    svg = [
        f"<svg class='waterfall' viewBox='0 0 {width} {height}' role='img'>",
    ]
    for index, (label, listed, billed, color) in enumerate(rows):
        y = 8 + index * row_h
        is_total = index == len(rows) - 1
        bar_w = chart_w * (listed / peak) if peak else 0
        billed_w = chart_w * (billed / peak) if peak else 0
        svg.append(
            f"<text x='0' y='{y + 16}' class='wlabel'>{html.escape(label)}</text>"
            f"<rect x='{label_w}' y='{y}' width='{bar_w:.2f}' height='14' fill='{color}' "
            f"opacity='{'1' if is_total else '0.9'}'></rect>"
            f"<rect x='{label_w}' y='{y + 16}' width='{billed_w:.2f}' height='8' fill='{color}' "
            f"opacity='0.45'></rect>"
        )
    svg.append("</svg>")
    table = [
        "<table><thead><tr><th></th>"
        f"<th>{html.escape(t(lang, 'list'))}</th><th>{html.escape(t(lang, 'billed'))}</th>"
        "</tr></thead><tbody>"
    ]
    for label, listed, billed, _color in rows:
        tag = "th" if label == t(lang, "total") else "td"
        table.append(f"<tr><{tag}>{html.escape(label)}</{tag}><td>{money(listed)}</td><td>{money(billed)}</td></tr>")
    table.append("</tbody></table>")
    legend = (
        "<p class='legend'>Upper bar is list price. Lower bar is billed. "
        "The last row is the export total, equal to the sum of the rows above.</p>"
        if lang != "he"
        else "<p class='legend'>הפס העליון הוא מחיר מחירון. הפס התחתון הוא החיוב. "
        "השורה האחרונה היא סה״כ הייצוא, ושווה לסכום השורות שמעליה.</p>"
    )
    return legend + "".join(svg) + "".join(table)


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
    for index, item in enumerate(recommendations, start=1):
        action = item.action_he if hebrew else item.action_en
        evidence = item.evidence_he if hebrew else item.evidence_en
        impact = item.impact_he if hebrew else item.impact_en
        blocks.append(
            "<article class='rec'>"
            f"<h3>{index}. {html.escape(action)}</h3>"
            f"<p><strong>{html.escape(t(lang, 'evidence'))}.</strong> {html.escape(evidence)}</p>"
            f"<p><strong>{html.escape(t(lang, 'impact'))}.</strong> {html.escape(impact)}</p>"
            "</article>"
        )
    return "".join(blocks)


_CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body {
  margin: 0 auto;
  max-width: 880px;
  padding: 2.5rem 1.25rem 4rem;
  background: #f4efe6;
  color: #1c1915;
  font: 16px/1.5 "Iowan Old Style", Palatino, "Palatino Linotype", Georgia, serif;
}
h1 { font-size: 2.1rem; line-height: 1.15; margin: 0.2rem 0 0.8rem; letter-spacing: -0.02em; }
h2 { margin-top: 2.4rem; font-size: 1.35rem; }
h3 { margin-bottom: 0.2rem; font-size: 1.1rem; }
a { color: #1e4d7b; }
.kicker { letter-spacing: 0.16em; text-transform: uppercase; font-family: "Source Sans 3", "Segoe UI", sans-serif; font-size: 0.78rem; margin: 0; }
.lede { font-size: 1.12rem; }
.sponsor { font-family: "Segoe UI", sans-serif; font-size: 0.9rem; }
.banner { display: flex; gap: 0.8rem; align-items: baseline; padding: 0.7rem 0.9rem; border: 1px solid; margin: 1.2rem 0; }
.banner.pass { background: #e5f2ea; border-color: #1f6f5b; }
.banner.fail { background: #f8e4e2; border-color: #8c2f39; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; font-family: "Segoe UI", sans-serif; font-size: 0.92rem; margin: 0.6rem 0 1rem; }
th, td { text-align: start; padding: 0.35rem 0.4rem; border-bottom: 1px solid #ddd4c6; }
th { font-weight: 600; }
tr.sum td, tr.sum th { border-top: 2px solid #1c1915; font-weight: 650; }
.swatch { display: inline-block; width: 0.7rem; height: 0.7rem; margin-inline-end: 0.4rem; vertical-align: middle; }
.bar { width: 100%; height: 18px; display: block; margin: 0.4rem 0 0.6rem; }
.waterfall { width: 100%; height: auto; }
.wlabel { font: 12px "Segoe UI", sans-serif; fill: #1c1915; }
.feature { padding-bottom: 0.4rem; border-bottom: 1px solid #e3dacb; margin-bottom: 1.2rem; }
.meta, .identity, .legend { font-family: "Segoe UI", sans-serif; font-size: 0.88rem; color: #3d3832; }
.checks { padding-inline-start: 1.1rem; font-family: "Segoe UI", sans-serif; font-size: 0.88rem; }
.checks li.bad { color: #8c2f39; font-weight: 650; }
.metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 0.8rem; }
.metrics div { background: #fffdf8; border: 1px solid #e3dacb; padding: 0.7rem; }
.metrics span { display: block; font-size: 1.25rem; }
.metrics small { display: block; color: #3d3832; font-family: "Segoe UI", sans-serif; }
.rec { background: #fffdf8; border-inline-start: 4px solid #1f6f5b; padding: 0.2rem 0.9rem; margin: 0.8rem 0; }
footer { margin-top: 3rem; font-family: "Segoe UI", sans-serif; font-size: 0.85rem; color: #3d3832; }
code { font-family: ui-monospace, monospace; font-size: 0.8rem; }
"""
