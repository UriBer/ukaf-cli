# ukaf check — תכנון פונקציונלי

Current implementation: `ukaf check --dry-run` compares options without writing to the ledger or applying the approval gate. `ukaf check --store` records the estimate and applies the gate. Store mode is the default.

> גרסה ציבורית: שמות פרויקטים ונתיבים מקומיים הוחלפו בתוויות כלליות (repo-A, repo-B, חבילה X). המספרים המצרפיים נשארו.

תאריך: 4.12.2026 (Asia/Jerusalem) · יעד: `ukaf-cli` (MIT, חינמי, FinOps בלבד) · בסיס קוד: UriBer/ukaf-cli @ `6adf974` (גרסה 0.1.0) · סטטוס: **מעודכן בהחלטות אורי מ־4.12.2026 (סעיף 18 גובר על כל סעיף אחר)**; מימוש P0+P1 ב־draft PR, `feat/ukaf-check`.

> כל מספר בדף שמסומן **[נתון]** נלקח מהנתונים שעל הקופסה (יצוא Cursor 4.11–3.12.2026, 15,755 שורות; דשבורד ה־PRs המיוחסים; `estimates-ledger.md`; `estimate.md`). מספר שמסומן **[הנחה]** הוא פרמטר תכנון שלא נמדד, וצריך כיול. אין כאן מספרים שלא באחת משתי הקטגוריות.


> **עדכון 4.12.2026 — החלטות מחייבות (פירוט בסעיף 18).** (1) תעריף שעתי לאדם ניתן להגדרה, ברירת מחדל $50/ש'. (2) `ukaf check` (הרצה אמיתית בלבד, לא dry-run) דורש אישור כשהאומדן לעבודה מעל סף: ברירת מחדל $30 לעבודה; קדימות: דגל CLI > משתנה סביבה > קובץ config > ברירת מחדל. (3) אומדן באינדוקציה: הכללה מעבודות שהושלמו דרך פיצ'רים (tier, קבצים/SLOC, repo, מודל, effort) עם shrinkage / שקלול דמיון כלפי priors גלובליים — לא התאמה מדויקת לתא; עובד גם עם אפס היסטוריה. (4) Fast הוא מכפיל חיוב בלבד (אותם טוקנים, $ שונה), ומוצג ב־what-if לצד מודל ו־effort. (5) משלוח: פקודת `ukaf check`, MCP tool `check_estimate`, ו־skill לסוכנים. (6) `ukaf calibrate` לומד מה־ledger (בפועל מול אומדן) ומעדכן פרמטרים ו־priors. (7) כל אומדן בשלוש גרסאות: סוכן בלבד, אדם בלבד, היברידי (בסיס).

---

## 0. תקציר מנהלים

1. **מה בונים.** שתי פקודות חדשות ב־ukaf-cli: `ukaf estimate` (אומדן מכויל לעבודה חדשה, עם טווחים) ו־`ukaf dry-run` (אותו אומדן + סימולציית תוכנית, מודל, Fast/effort, מאגר התוכנית שנותר, וטבלת what-if) — בלי להפעיל שום סוכן. ועוד `calibrate` (בניית פרופיל כיול מההיסטוריה), `ledger` (שמירה והשוואה של אומדן מול בפועל) ו־`check` (שער לפני הרצה, עם exit codes). בצד MCP: חמישה tools חדשים לסוכני קוד.
2. **על מה זה מבוסס.** על `Story.features` שכבר קיים: לכל PR יש tier, טוקנים, מחירון, חיוב, ו־5 שלבי זמן. חסרים בו שלושה שדות (טוקנים לפי סוג, ספאן פעילות הסוכן, ומחיר non-Fast מצטבר) — הם התוספת היחידה לליבה הקיימת. אפס תלויות חדשות בליבה (stdlib בלבד), כמו היום.
3. **ממצא שמעצב את כל התכנון [נתון].** ה־tier מסביר טוקנים בצורה חלשה: ב־28 PRs של repo-A החציון הוא S 13.1M · M 18.3M · L 23.9M · XL 23.7M טוקנים, אבל הטווח הכולל 0.2M–121.2M ו־p90/p50 = 2.73. לכן האומדן חייב להיות **התפלגות עם p10/p50/p75/p90 ורמת ביטחון**, לא מספר אחד — וסכום חציונים של כמה עבודות **מקטין** את הסך (חבילת X: סכום חציונים $111–114 לעומת חציון מצרפי $150.5, p90 $215.9).
4. **המקרה המוכיח את הצורך [נתון].** ב־`estimates-ledger.md`: אומדן ידני 5–6 ימים מול 27 דקות בפועל, ו־4.5 ימים מול 20 דקות. וגם חבילת X A+B: אומדן ידני "סוכן בלבד" 51.5–77 שעות, מול ≈2.8–3.4 שעות כשמסכמים חציוני launch→merge מההיסטוריה. הכלי אמור להציג את הפער הזה כדגל (`manual_estimate_gap`) ולא להסתיר אותו.
5. **מה חינמי ומה מסחרי.** כל מה שמחשב, מכייל ומדווח — חינמי (MIT). אכיפה אוטומטית בתזמור (בחירת מודל/Fast/effort לפי תקציב, ניתוב בין מאגרי תוכנית, פיצול עבודות, כיול אוטומטי מתוזמן, בנצ'מרקים בין צוותים) שייכת ל־Ukaf המסחרי.

---

## 1. מטרות ולא־מטרות

### מטרות
- **G1** אומדן לפני הרצה של: טוקנים (לפי סוג), מחירון ($ list), חיוב צפוי מול מאגר התוכנית, זמן מכונה (wall-clock), וזמן אדם עד לייצור (מפורק).
- **G2** כל אומדן הוא התפלגות (p10/p50/p75/p90) + ביטחון + דגלי סיכון, מבוסס על ההיסטוריה של המשתמש עצמו (repo × מודל × tier) עם נפילה מדורגת ל־priors כשאין היסטוריה.
- **G3** `dry-run`: סימולציה בלבד — אפס סוכנים, אפס כתיבה מחוץ ל־`--out`, אפס רשת (חוץ מקריאת GitHub אופציונלית), תוצאה דטרמיניסטית.
- **G4** what-if: Fast on/off, effort, מודל, Max Mode, מאגר שנותר, tier גבוה מהצפוי.
- **G5** לולאת משוב: כל אומדן נשמר, ואחרי מיזוג מושווה לפועל (MAPE, bias, כיסוי טווח) ומזין כיול מחדש.
- **G6** שימוש משלושה צדדים: אדם ב־CLI, סוכן קוד דרך MCP, ושער אוטומטי לפני עבודה (`check`).
- **G7** שומר על הכללים הקיימים של הכלי: סכומים מתחברים (additive), `reconcile` נכשל כשחלק לא פוגש את השלם, ו־Hebrew/English (`i18n.py`).

### לא־מטרות
- לא מפעילים סוכן, לא פותחים PR, לא כותבים ל־GitHub (קריאה בלבד, כמו `github_api.py`).
- לא מנבאים איכות קוד או סיכוי להצלחה — רק עלות וזמן.
- אין ML כבד/תלויות (numpy/sklearn). סטטיסטיקה פשוטה, ניתנת להסבר: quantiles, shrinkage, bootstrap דטרמיניסטי.
- לא מחליף תמחור של Cursor: גודל מאגר התוכנית אינו מפורסם — הכלי מקבל אותו כקלט או מעריך אותו מההיסטוריה, ולא "יודע" אותו.
- לא מחשב עלות אדם ב־₪ (אין תעריף בכלי); מחזיר שעות. המרה לכסף — בכלי חיצוני.
- לא אוטומציה של החלטה (מה להריץ) — זה Ukaf המסחרי.

---

## 2. חלוקה: ukaf-cli (חינמי) מול Ukaf (מסחרי)

| יכולת | ukaf-cli (MIT) | Ukaf מסחרי |
|---|---|---|
| `calibrate`, `estimate`, `dry-run`, `check`, `ledger score` | כן | כן (אותו ליבה) |
| MCP tools (5 חדשים) | כן | כן |
| priors מובנים (cold start) | כן, קטנים ומוצהרים | priors עשירים לפי תעשייה/גודל repo |
| כיול מ־CSV ו־PRs מקומיים | כן, ידני/מ־CI | כיול אוטומטי מתוזמן, drift detection |
| אכיפה: חסימת הרצה שחורגת מתקציב | `check` מחזיר exit code; ההחלטה של הקורא | שער בתוך ה־orchestrator שבוחר מודל/Fast/effort אוטומטית |
| ניתוב בין מאגרי תוכנית / חשבונות | לא | כן |
| פיצול עבודה גדולה לחלקים לפי תקציב | המלצה בלבד | ביצוע |
| בנצ'מרק בין צוותים/ארגונים | לא | כן |
| SLA לאישורים (human time) ותזכורות | רק מדידה | כן |

עיקרון: ה"מחשבון" והמדידה חינמיים; ה"מערכת הפעלה" של ההחלטה והביצוע מסחרית. תואם את ההצבה הקיימת: ukaf-cli = FinOps בלבד.

---

## 3. סיפורי משתמש

### 3.1 CLI (אדם)
- **U1** כמנהל/מפתח: "כמה תעלה לי עבודה M עם grok-4.7 בלי Fast?" → `ukaf estimate job.json --calibration cal.json` מחזיר טוקנים, $ ו־זמן עם טווח.
- **U2** כמנהל: "מה ההבדל בין Fast לבלי Fast, ומה נשאר במאגר?" → `ukaf dry-run job.json --pool-list-remaining-usd 0` מחזיר what-if.
- **U3** כראש פרויקט: "כמה יעלו 11 עבודות החבילה, ומתי זה מגיע לייצור?" → `ukaf estimate package.json` מצרף עבודות (Monte Carlo דטרמיניסטי), לא סוכם חציונים.
- **U4** כבעל הכלי: "כמה טעיתי?" → `ukaf ledger score` מחזיר MAPE/bias/כיסוי לפי מימד ו־tier.

### 3.2 MCP (סוכן קוד, לפני תחילת עבודה)
- **U5** סוכן קוד שקיבל משימה קורא `estimate_job` עם תיאור + signals, ומקבל p50/p90 ודגלים לפני שהוא מתחיל; אם חורג מתקציב שקבע המשתמש — עוצר ושואל.
- **U6** סוכן קורא `dry_run_job` להשוואת אפשרויות (Fast/effort) ובוחר/ממליץ בלי להריץ.
- **U7** בסיום עבודה הסוכן קורא `record_estimate` (או ה־hook עושה זאת) כדי שהאומדן יישמר ויושווה לפועל.

### 3.3 בדיקה לפני עבודה (pre-job check)
- **U8** hook/CI/pre-commit/כלל Cursor: `ukaf check job.json --max-list-usd 40 --percentile p90 --require-confidence medium`; exit 0 = להמשיך, 10 = חריגת תקציב, 11 = המאגר/התקרה לא מספיקים, 12 = ביטחון נמוך מדי, 2 = שגיאת קלט (כמו `ukaf report` היום).

---

## 4. התאמה לקוד הקיים (UriBer/ukaf-cli @ 6adf974)

מה שכבר קיים ונשען עליו:

| רכיב קיים | שימוש בתכנון |
|---|---|
| `usage.py` → `UsageEvent` (cache_write, input, cache_read, output, model, fast, `list_micro`, `non_fast_list_micro`, `billed_micro`, `at`) | מקור לטוקנים לפי סוג, ל־Fast counterfactual ול־ספאן הפעילות |
| `pricing.py` → `PriceCard.resolve`, `price_tokens`, `cursor.toml` (כולל `fast`, `non_fast`, Max Mode +20%) | תמחור טוקנים חזויים ו־what-if Fast/מודל — **אותו קוד**, כדי שאומדן ותוצאה בפועל ישתמשו בדיוק באותו מחירון |
| `delivery.py` → `measure`, `tier_for`, `TIER_ORDER`, `Pull`, `FileChange`, `Deployment` | rubric ה־tier (S/M/L/XL לפי SLOC וקבצים) — האומדן משתמש באותה פונקציה, כך ש"tier חזוי" ו"tier נמדד" ניתנים להשוואה |
| `story.py` → `Feature` (tier, tokens, list/billed, 5 `Stage` עם `duration_us`, `lead_time_us`, `fast_*`) | יחידת הכיול: PR ממוזג עם שימוש מיוחס |
| `reporting.py` → `analyze`, `load_events` | `calibrate` קורא להם; אין מסלול ניתוח שני |
| `serialize.py` → `story_document` (JSON עם `version`, `features`, `tiers`, `assumptions`) | פורמט הפלט: אותה שפה (`*_micro` ints + מחרוזות `*_usd`), אותו חתימת `assumptions` |
| `recommend.py` → כלל Fast, tier_split | מזינים את דגלי הסיכון; what-if של Fast משתמש באותו חישוב counterfactual |
| `reconcile.py` | מקבל זהויות חדשות לאומדן (סעיף 12) |
| `mcp_server.py` (`MCPServer`, `ToolError`, `@server.tool(structured_output=True)`, נתיבי קבצים מקומיים) | אותו דפוס ל־5 ה־tools החדשים |
| `i18n.py` | תוויות he/en |
| `cli.py` (`argparse`, exit code 2 לשגיאה, `SPONSOR_LINE`) | פקודות חדשות באותו סגנון; `ukaf mcp` ללא שינוי |

מה שחסר ומוסיפים לליבה (שינויים מינימליים, תואמים לאחור):

1. `Feature` מקבל: `tokens_by_type` (cache_write, input, cache_read, output), `non_fast_list_micro` (סכום), `models` (model → tokens), ו־`agent_active_us` (ראו 6.4). `_feature()` כבר עובר על כל ה־events של ה־PR, כך שזו הוספה של כמה מונים.
2. `github_api.py` / `Pull`: קריאה לשדות review (`first_review_at`, `approved_at`) כדי לפרק את זמן האדם ל־סקירה/אישור/המתנה למיזוג. **היום אין** — זו תלות של שלב 2.
3. מודול חדש `src/ukaf/estimate/` (stdlib בלבד): `spec.py`, `classify.py`, `calibrate.py`, `model.py`, `whatif.py`, `pool.py`, `ledger.py`, `render.py`, ו־`data/priors.toml` (חבילה, כמו `cursor.toml`).
4. `cli.py`: פקודות `calibrate`, `estimate`, `dry-run`, `check`, `ledger`. `mcp_server.py`: 5 tools.
5. גרסת סכמה נפרדת: `estimate_schema = 1` (לא נוגעים במפתח `version` של report.json).

---

## 5. קלטים

### 5.1 Job spec (JSON או TOML; בלי YAML כדי לשמור ליבה ללא תלויות)

```json
{
  "id": "sz-f1",
  "title": "אבחנות מרובות, היררכיה, סינון גלריה",
  "repo": "repo-A",
  "requirements": ["REQ-0008", "REQ-0018", "REQ-0029", "REQ-0033"],
  "description": "טקסט חופשי או קישור למסמך הדרישות",
  "tier": "XL",
  "signals": {
    "files_touched": 20,
    "predicted_sloc": 1400,
    "repo_files": 900,
    "hot_files": [{"path": "Component.tsx", "lines": 4499}],
    "layers": ["data", "functions", "ui"],
    "migration": true,
    "new_dependency": false,
    "tests_required": true
  },
  "model": "grok-4.7",
  "effort": "high",
  "fast": false,
  "max_mode": false,
  "mode": "hybrid",
  "human": {"touch_hours": null, "approval_gate_hours": null, "deploy_manual": false}
}
```

- `tier`: S/M/L/XL, או `"auto"` (ברירת מחדל), או `null` עם `tier_alternatives` כמו `{"L": 0.25, "XL": 0.75}` (התפלגות).
- `mode`: `agent_only` | `hybrid` | `human_only`. ל־`human_only` הכלי אינו מעריך טוקנים (מחזיר רק מבנה זמן אם יש כיול אנושי).
- `model` אלמנט חובה אם אין ברירת מחדל ב־calibration; משתמש ב־aliases של `cursor.toml`.
- חבילה = קובץ עם `jobs: [...]` + `shared: {...}` (repo, model, fast).

### 5.2 סיווג אוטומטי (`tier: "auto"`)
סדר עדיפות (הראשון שקיים מנצח):
1. `tier` מפורש.
2. `signals.predicted_sloc` + `signals.files_touched` → `tier_for(sloc, files)` — **אותה פונקציה** של הכלי; ה־tier הוא הגבוה משני השערים.
3. `signals` חלקיים (למשל רק קבצים) → tier לפי השער היחיד + `confidence: low`.
4. רק טקסט/REQ: הצעה בלבד (מספר REQ/AC → tier לפי יחס SLOC/AC מההיסטוריה של ה־repo אם קיים קישור REQ↔PR; אחרת "unknown"). **לא מנחשים בשקט**: הפלט כולל `tier_source` ו־`tier_dist`.
- `hot_files`: קובץ ענק במגע (למשל `Component.tsx` 4,499 שורות — מתוך `estimate.md`) מפעיל דגל `large_file_context` ומעלה את המשקל ל־tier הבא ב־`tier_dist` (**[הנחה]**: +0.15 הסתברות לכל קובץ מעל 3,000 שורות, תקרה 0.4; מכויל בשלב 3).
- אות repo: `--repo-path .` סורק `git ls-files` מקומית (מספר קבצים, שורות) — אין רשת.

### 5.3 קלטי סביבה (dry-run)
`--pool-list-remaining-usd`, `--on-demand-cap-remaining-usd`, `--pricing` (TOML, כמו `report`), `--team-token-rate`, `--workday` (ראו 7.4), `--now`.

---

## 6. מודל הכיול ההיסטורי

### 6.1 יחידת כיול
"עבודה שהושלמה" = `Feature` (PR) עם שימוש מיוחס (`events > 0`), ממוזג. PRs שחזרו (revert/incident) נשמרים בדגל `failed` ולא נכללים בחציון "עלות לשילוח" אך נכללים בחישוב `rework_factor` (ראו 6.6). PRs בלי שימוש מיוחס (`no-usage-rows`) לא נכנסים — כך עושה גם הדשבורד.

### 6.2 מפתח התא
`(repo, model_family, effort, fast, tier)`. טוקנים מנורמלים כך ש־Fast **לא** משנה אותם (**[הנחה]** — מקור: ה־counterfactual של `ukaf` מתמחר מחדש את אותם טוקנים; בנתונים כל 28 ה־PRs של repo-A רצו על `grok-4.7-high-fast`, אז אין היום ראיה אמפירית ל־non-Fast; כל ההרצות מ־4.12 מייצרות אותה — ראו 6.8).

### 6.3 התפלגויות ונתוני אמת
לכל תא: `n`, וקוונטילים p10/p25/p50/p75/p90 לטוקנים (סה"כ), למחירון, לחיוב, לספאן המכונה, ולזמני האדם. נתוני אמת לדוגמה (repo-A, `repo-A`, 28 PRs מיוחסים, [נתון]):

| tier | n | טוקנים p50 | טווח | מחירון non-Fast p50 | launch→merge p50 | PR→merge p50 / p75 / p90 (דק') |
|---|---:|---:|---|---:|---:|---|
| S | 3 | 13.1M | 12.1–18.4M | $7.30 | 1.8 | 2.2 / 7.6 / 23.1 |
| M | 9 | 18.3M | 1.0–121.2M | $10.45 | 11.1 | 9.6 / 23.5 / 323.7 |
| L | 11 | 23.9M | 0.2–96.0M | $13.22 | 27.0 | 19.8 / 141.5 / 336.8 |
| XL | 5 | 23.7M | 20.1–67.3M | $13.69 | 54.8 | 52.2 / 247.0 / 616.7 |
| כל ה־PRs הממוזגים | 46 (3 repos) | — | — | — | — | 13.1 / 53.1 / 401.4 |

הערות: ספירות הזמן (launch→merge, PR→merge) הן על כל ה־repos (S=8, M=17, L=14, XL=7 PRs ממוזגים), טוקנים ומחירון — על repo-A בלבד. ההתפלגות המצרפית של טוקנים לפי PR (repo-A, n=28): p10 / p25 / p50 / p75 / p90 = 0.38 / 0.60 / 1.00 / 1.55 / 2.73 כפול החציון (21.6M). ממוצע/חציון = 1.36.
מיקס הטוקנים [נתון]: 96.1% cache read / 3.4% input (כולל cache write — ל־Grok 4.7 אין עמלת cache write נפרדת, הוא מתומחר כ־input) / 0.4% output (עיגול; 99.9% בסה"כ). מחירי Grok 4.7 non-Fast: $2 / $0.5 / $6 למיליון (קלט / cache / פלט); Fast הוא פי 2 (`cursor.toml`). מחיר מעורב non-Fast = 0.961×0.5 + 0.034×2 + 0.004×6 = **$0.5725 למיליון טוקנים** (נגזר; בדיקת שפיות: 13.1M × 0.5725 = $7.50 מול $7.30 בטבלה — הפער נובע מקבוצות PRs/עיגול שונים).

### 6.4 זמן מכונה (machine wall-clock)
- **מדידה:** `agent_active_us` = לכל `agent_id` ב־PR: סכום מרווחים בין events סמוכים שבהם הפער ≤ `idle_gap` (ברירת מחדל 10 דקות, **[הנחה]**), כלומר זמן שבו הסוכן באמת רץ; ו־`agent_span_us` = last − first event. שניהם מחושבים מ־`UsageEvent.at`.
- **למה לא `launch→PR`:** ב־[נתון] לפחות חלק מה־PRs ה־PR נפתח לפני שורת השימוש הראשונה (`launch_after_pr`), כך ש־launch→PR לא יציב.
- **חיזוי:** (א) ישיר: קוונטילים של `agent_active` לפי תא; (ב) כשיש מעט נתונים: `tokens / throughput`, כש־throughput (טוקנים לדקה) מכויל לפי מודל/Fast. **אין היום** ב־[נתון] על הקופסה נתוני throughput ל־Fast מול non-Fast (שורות ה־CSV הגולמי לא על הקופסה; נשארו רק דשבורדים נגזרים) — ולכן `fast_speedup` ברירת מחדל = `null` והכלי אומר "לא ידוע" ולא ממציא מספר.
- **נקודות כיול ידועות [נתון]** (דור קוד ראשון בלבד, בלי סקירה/פריסה): repo-B PR3 +7.6k שורות ≈ 30 דקות; PR4 +14.4k שורות ≈ 40 דקות. Sprint: חציון PR→merge 13 דקות; idea→prod ≈ 45 דקות.
- **פירוק לפי שלבי ukaf:** כל שלב (planning / development / testing / deploy / fixes) מקבל גם `actor_split`: `agent_active`, `ci_wait`, `human_wait`. המטרה: אותו סיפור חיבורי של `Story`, עם ציר שחקן.

### 6.5 זמן אדם עד לייצור
שלושה מונחים נפרדים (לא מערבבים — "אין שעון שני"):
1. **`human_touch_h`** — שעות עבודה אקטיביות של אדם (ניסוח, החלטות, אישור, בדיקת קבלה). לא נמדד מ־GitHub. קלט `human.touch_hours` או ברירת מחדל מכיול ledger (שלב 3). **[הנחה]** עד אז.
2. **`elapsed_to_prod`** — זמן לוח מתחילת העבודה עד פריסת ייצור: `machine_active + ci_wait + review_wait + approval_wait + merge_to_prod`.
3. **`calendar_days`** — המרת (2) לימי עבודה לפי `--workday` (ברירת מחדל 8 שעות; ימי עבודה ושעות — **[הנחה]**, ניתנים להגדרה).

פירוק `elapsed_to_prod`:

| רכיב | מקור היסטורי | זמין היום |
|---|---|---|
| planning/spec (issue → launch) | `Pull.issue_created_at` → `agent_launch` | כן, כשיש issue |
| machine_active | 6.4 | כן |
| ci_wait (testing: first push → first green) | `story.py` שלב testing | כן |
| review_wait (PR נפתח → approval ראשון) | review API | **לא** (שלב 2) |
| approval/merge wait (approval → merge) | review + `merged_at` | **חלקי**: יש PR→merge כולל [נתון: p50 13.1 / p75 53.1 / p90 401.4 דק'] |
| merge_to_prod (deploy + acceptance) | `Deployment`, שלב deploy | כן, כשיש deployments; אחרת = merge |
| approval_gate (מדיניות: אין merge/deploy בלי אישור מפורש) | פרמטר | **[הנחה]** — X: 4–8 שעות מ־`estimate.md` (אומדן ידני, לא נמדד) |

### 6.6 rework_factor
יחס `list(כל ה־events של PR כולל תיקונים אחרי ירוק) / list(עד ירוק ראשון)` לפי תא. מוצג כדגל כשהוא > 1.25 (**[הנחה]** סף). לא מוסיפים לו "overhead גלובלי": [נתון] בחודש הזה 54.2% מהמחירון ($1,259.01 מתוך $2,321.11 המתומחר) יוחס ל־PRs ו־45.8% לא; זה כולל בוטים שאינם קוד (automation, knowledge-work, cua) ולכן **לא עוברים** כמס על עבודה חדשה. תקורה של עבודה נלווית (snapshots, i18n, עזרה, סמוק) נכנסת כשורה מפורשת בחבילה (`kind: "overhead"`), כמו ב־`estimate.md`.

### 6.7 היררכיית נפילה (cold start) ו־shrinkage
```
תא (repo, model, effort, fast, tier)  — n ≥ 1
  ↓ אם n < 5, ערבוב עם:
(repo, model, effort, fast) מנורמל ל־tier לפי יחס חציונים גלובלי
  ↓
(model_family, tier) על כל ה־repos
  ↓
priors.toml (נתוני המחבר; n=28, מוצהר)
```
- משקל: `w = n / (n + k)`, `k = 5` **[הנחה]** (לכיול ב־backtest). קוונטיל מעורב: `q = w·q_cell + (1−w)·q_parent`.
- **ביטחון:** `high` — n ≥ 15, חלון ≤ 45 יום, מודל זהה, CV של טוקנים < 1.0; `medium` — n 5–14; `low` — n 1–4 או נפילה ל־repo אחר; `none` — priors בלבד (הפלט מציג "no calibration: priors only"). **[הנחה]** — הספים נבדקים בשלב 3.
- דריפט: מודל חדש / ירידה ב־`cache_read%` מעל 5 נק' מהפרופיל / חלון ישן > 90 יום → `confidence` יורד דרגה + דגל.

### 6.8 מה אי אפשר לכייל היום [נתון/חסר]
- non-Fast: אין PR מיוחס אחד (כל ה־28 ב־Fast). הערכת non-Fast היא מחירון פי 0.5 על אותם טוקנים (counterfactual), ולכן הטווח מסומן `basis: "fast_counterfactual"` עד שיהיו ≥ 5 PRs non-Fast. מ־4.12 (כיבוי Fast בסוכני ענן) זה יתחיל להצטבר — ניסוי טבעי; `calibrate` מדווח אותו.
- effort: ביצוא יש `grok-4.7-medium-fast` — 28 events, 61.8M טוקנים, $73.78 מחירון, **בלי** שיוך ל־PR. לכן `effort=medium` ב־what-if מוצג כ־`uncalibrated`.
- throughput לפי Fast: אין (6.4).

---

## 7. פלטים

### 7.1 מבנה
כל מדד הוא אובייקט `{p10, p50, p75, p90}`; כסף כ־`*_micro` (int, כמו `serialize.py`) + `*_usd` מחרוזת; שעות כ־`*_min`.

- **tokens:** `total`, `by_type` {`cache_read`, `input`, `cache_write`, `output`} (סכום הסוגים = total; בדיקת reconcile).
- **cost:** `list` (מחירון), `list_non_fast`, `billed` (מול מאגר, ראו 8.3), `by_type`.
- **machine:** `active_min`, `ci_wait_min`, `wall_min`.
- **human:** `touch_h`, `elapsed_to_prod_min` ופירוק: `planning`, `review`, `approval`, `merge_wait`, `deploy_acceptance`, וכן `calendar_days`.
- **stages:** חמשת שלבי ukaf עם `duration` ו־`actor_split` (משתלב ב־`story_document`).
- **tier:** `tier_dist`, `tier_source`, `confidence`, `basis` (`cell` / `parent` / `priors` / `fast_counterfactual`).
- **risk_flags:** ראו 7.3.
- **assumptions:** כמו `story.assumptions` — רשימת מחרוזות; כל [הנחה] מופיעה שם.

### 7.2 דוגמת פלט (קטע — מתוך סימולציה אמיתית של חבילת X, סעיף 16)
```json
{
  "estimate_schema": 1,
  "job": {"id": "sz-package", "jobs": 11, "mode": "hybrid"},
  "calibration": {"hash": "sha256:…", "window": ["2026-11-04", "2026-12-03"], "cells_used": 4, "confidence": "low"},
  "tokens": {
    "total": {"p50": 262900000, "p75": 320100000, "p90": 377200000},
    "by_type_p50": {"cache_read": 252600000, "input": 8900000, "output": 1050000}
  },
  "cost": {
    "list_usd": {"p50": "$150.50", "p75": "$183.30", "p90": "$215.90"},
    "fast_on_list_usd": {"p50": "$301.00", "p75": "$366.50", "p90": "$431.90"}
  },
  "risk_flags": ["manual_estimate_gap", "large_file_context", "fast_counterfactual", "pool_exhausted"],
  "assumptions": ["tokens independent of Fast", "overhead excluded"]
}
```
(הערכים הם תוצאת הסימולציה בסעיף 16 — מספרים אמיתיים מהנתונים; הפורמט הוא הצעה.)

### 7.3 דגלי סיכון
| דגל | תנאי | הסבר |
|---|---|---|
| `low_confidence` | confidence ≤ low | מעט היסטוריה |
| `tier_uncertain` | הסתברות למקסימום tier < 0.6 | הסיווג לא חד |
| `wide_distribution` | p90/p50 > 2 | [נתון] p90/p50 = 2.73 ב־repo-A |
| `large_file_context` | קובץ > 3,000 שורות במגע | עומס הקשר/טוקנים |
| `fast_counterfactual` | אין PRs non-Fast | 6.8 |
| `effort_uncalibrated` | effort ללא תא | 6.8 |
| `manual_estimate_gap` | אומדן ידני מסופק והכלי שונה ביותר מפי 3 | ראו 16.6 |
| `pool_exhausted` / `cap_exceeded` | המאגר/התקרה לא מספיקים | 8.3 |
| `human_gate_policy` | `approval_gate_hours` מוגדר | זמן לוח נשלט במדיניות |
| `rework_high` | rework_factor > 1.25 | 6.6 |
| `migration` / `new_dependency` | מ־signals | נוטים להרחיב tier וזמן אדם |
| `manual_deploy` | `deploy_manual` | פריסה ידנית (כמו X דרך Chilka/RDP לפי `estimate.md`) |

### 7.4 סיכום חבילה
`estimate` על כמה עבודות: Monte Carlo דטרמיניסטי (seed = hash של ה־spec+calibration, 20,000 דגימות, **[הנחה]** עצמאות בין עבודות; `--correlated` נותן גבול עליון קומונוטוני). **לא מסכמים חציונים** — ראו 16.3. זמן מכונה: סדרתי כברירת מחדל, `--parallel N` לביצוע מקבילי. זמן אדם: תור ביקורת יחיד כברירת מחדל.

---

## 8. סמנטיקת dry-run

### 8.1 הבטחות
1. לא מופעל שום סוכן, לא נוצר branch/PR, לא נשלחת הודעה.
2. כתיבה רק ל־`--out` (ולקובץ ledger כשמבקשים במפורש `--record`).
3. רשת: אפס. GitHub נקרא רק כשמעבירים `--repo` (כמו `report`). MCP: נתיבים מקומיים בלבד.
4. דטרמיניזם: אותו spec + calibration hash + pricing hash + `--now` → אותו פלט, ביט־ביט.
5. כל מה שנחשב מהנחה מופיע ב־`assumptions`.

### 8.2 מה מדמים
- **תוכנית (plan):** פירוק ה־spec לעבודות, tier לכל אחת, סדר ביצוע (סדרתי/מקבילי), חלוקת PRs.
- **בחירת מודל:** `--model` מהמחירון; אם אין תא — נפילה (6.7).
- **הגדרות:** Fast on/off (`cursor.toml` `fast`/`non_fast`), effort (low/medium/high — רק אם יש תא, אחרת `uncalibrated`), Max Mode (+20% כפי שב־`price_tokens`).
- **מאגר:** `pool_list_remaining` ו־`on_demand_cap_remaining`.

### 8.3 מודל החיוב מול המאגר
```
absorbed = min(list_p, pool_remaining)
overflow = list_p - absorbed
billed   = overflow            # on-demand מחויב במחירון — [הנחה]
if billed > on_demand_cap_remaining: דגל cap_exceeded (ההרצה עלולה להיעצר)
```
- [נתון] בחודש הזה החיוב היה 6.1% מהמחירון ($141.27 מתוך $2,321.11) — ככל שהמאגר ספג את רוב המחירון; היחס מוצג כהקשר, לא כחיזוי.
- גודל המאגר אינו מפורסם. `calibrate` מעריך את `pool_observed_list_usd` = סכום מחירון כל שורות `Included` עד שורת `On-demand` הראשונה בחלון. [נתון — ניתוח קודם בצ'אט] Pro+ ספג בערך $1,825 מחירון החודש לפני שהתחיל on-demand; לא נוסף לכלי כקבוע.
- מכסה שבועית (למשל Grok Bot) אינה נראית ב־CSV: קלט ידני `--weekly-quota-used 0.787` בלבד לתצוגה/דגל, בלי חישוב.

### 8.4 טבלת what-if (פלט)
כל שורה = תרחיש; עמודות: `scenario`, `list p50`, `list p90`, `billed p50`, `billed p90`, `machine p50`, `Δ list vs base`, `confidence`, `flags`.

| scenario | מקור |
|---|---|
| base (כפי שהוגדר) | spec |
| fast=off / fast=on | `cursor.toml` ×2 |
| effort low/medium/high | רק עם תא, אחרת `uncalibrated` |
| model=… | מחירון + נפילה |
| max_mode=on | +20% בקוד |
| tier+1 (מקרה גרוע) | `tier_dist` מוסט |
| pool=0 (כל החיוב on-demand) | 8.3 |
| start after reset | בלי מאגר חדש — מוסבר בפלט |

### 8.5 Pre-job check (`check`)
`dry-run` + שער. exit codes: 0 / 10 חריגת תקציב / 11 מאגר/תקרה / 12 ביטחון נמוך מדי / 2 קלט שגוי (תואם ל־exit 2 הקיים).

---

## 9. לולאת משוב

### 9.1 רישום
`ukaf ledger add` (או `--record`) כותב שורה ל־`estimates.jsonl`: `est_id`, `created_at` (UTC + שעון מקומי), `spec_hash`, `calibration_hash`, `pricing_hash`, ה־outputs, ו־`links` (`repo`, `agent_id`, `pr`). זיהוי הפועל: `Estimate: est-…` ב־body של ה־PR (כמו `Agent: bc-…` היום), ואחרת `agent_id`.

### 9.2 ציון
`ukaf ledger score --usage … --github-fixture|--repo …` מצמיד כל אומדן ל־`Feature` בפועל (אותו `analyze`), ומחשב לכל מימד (tokens, list, billed, machine_active, elapsed_to_prod):
- **APE** = |פועל − p50| / פועל; **MAPE**, **median APE**, **sMAPE** (לא מוגדר כשפועל = 0 → מדלגים ומדווחים).
- **bias** = ממוצע (p50 − פועל)/פועל (סימן: חיובי = הערכת־יתר).
- **כיסוי** = אחוז הפועל ב־[p10, p90] (יעד נומינלי 80%) ו־[p25, p75] (50%).
- **pinball loss** לכל קוונטיל; **tier hit-rate** (tier חזוי מול `Feature.tier` נמדד).
- פילוח: tier / repo / model / mode.

### 9.3 כיול מחדש
`calibrate --window 60d --recency-weight 2` — חלון נע, משקל כפול לחצי האחרון (**[הנחה]**), winsorize ב־p99, החרגת PRs `failed` מהחציון (אך לא מ־`rework_factor`). הפלט מדווח דלתא מהפרופיל הקודם. כיול אינו משנה אומדנים שכבר נרשמו (הם מקושרים ל־`calibration_hash`).

### 9.4 ראיה לצורך (נתונים אמיתיים, ledger ידני)
| משימה | אומדן סוכן | בפועל | יחס |
|---|---|---|---|
| xAPI hub core (PR 1, ריצה 1) | 5–6 ימים | 27 דק' | אומדן/פועל ≈ פי 98 (אמצע הטווח 5.5 ימים × 8 ש' = 2,640 דק'; יום = 8 שעות [הנחה]) |
| Scale rework (PR 1, ריצה 2) | 4.5 ימים | 20 דק' | אומדן/פועל ≈ פי 108 (4.5 × 8 ש' = 2,160 דק'; אותה הנחה) |

שתי נקודות בלבד, מאומדן אנושי/ידני, לא מהכלי; הן **המניע** ל־`manual_estimate_gap` ול־calibration מהיסטוריה, לא הוכחת דיוק של הכלי.

---

## 10. CLI — מפרט

```
ukaf calibrate  --usage U.csv (--github-fixture F.json | --repo owner/name ...) [--since D] [--until D]
                [--window 60d] [--recency-weight 2] [--pricing P.toml] --out cal.json [--lang en|he]
ukaf estimate   JOB.json  [--calibration cal.json | --usage U.csv --github-fixture F.json]
                [--model M] [--effort E] [--fast|--no-fast] [--max-mode] [--mode agent_only|hybrid|human_only]
                [--percentile p50|p75|p90] [--parallel N] [--correlated] [--workday 8] [--json|--md] [--out DIR] [--record]
ukaf dry-run    JOB.json  (כל הדגלים של estimate) [--pool-list-remaining-usd X] [--on-demand-cap-remaining-usd Y]
                [--weekly-quota-used 0.787] [--what-if fast,effort,model,max-mode,tier+1,pool0] [--out DIR]
ukaf check      JOB.json  [--max-list-usd X] [--max-billed-usd X] [--percentile p90] [--require-confidence medium]
ukaf ledger add   --estimate est.json
ukaf ledger score --ledger estimates.jsonl --usage U.csv (--github-fixture F.json | --repo ...) [--out DIR]
```

דוגמה:
```
$ ukaf dry-run sz-package.json --calibration cal.json --pool-list-remaining-usd 0 --what-if fast
ukaf dry-run · 11 jobs · confidence: low (cells: XL n=5, L n=11, M n=9, S n=3)
                      list p50   list p90   billed p50  machine p50   human→prod p50
  base (fast=off)      $150.50    $215.90    $150.50     ~3.4 h        ~3.0 h review/merge + gates
  fast=on              $301.00    $431.90    $301.00     speedup: unknown
  flags: manual_estimate_gap, large_file_context, fast_counterfactual, pool_exhausted
ukaf <version> · sponsor the work: https://github.com/sponsors/UriBer
```
(שורת הספונסר: כמו היום, אחת, בלי nag.)

---

## 11. MCP tools — מפרט

כולם `structured_output=True`, נתיבים מקומיים, `ToolError` על קלט שגוי (כמו הקיימים).

| Tool | קלט עיקרי | פלט |
|---|---|---|
| `estimate_job` | `job` (אובייקט או נתיב), `calibration` (נתיב) או `usage_csv`+`github_fixture`, `percentile?` | אומדן (7.1) |
| `dry_run_job` | כמו הנ"ל + `pool_list_remaining_usd?`, `on_demand_cap_remaining_usd?`, `what_if[]?` | אומדן + `what_if[]` + `plan` |
| `calibration_status` | `calibration` | חלון, `cells[]` (n, confidence), `pool_observed_list_usd`, drift |
| `record_estimate` | `estimate`, `ledger` | `est_id` |
| `score_estimates` | `ledger`, `usage_csv`, `github_fixture` | MAPE/bias/כיסוי |

קלט `dry_run_job`:
```json
{
  "job": {"id": "sz-f2", "repo": "repo-A", "tier": "L", "model": "grok-4.7", "fast": false},
  "calibration": "/abs/path/cal.json",
  "pool_list_remaining_usd": 0,
  "what_if": ["fast", "max_mode", "tier+1"]
}
```
פלט (קטע):
```json
{
  "estimate_schema": 1,
  "tier": {"value": "L", "source": "explicit", "dist": {"L": 1.0}},
  "confidence": "medium",
  "tokens": {"total": {"p50": 23090000}},
  "cost": {"list_usd": {"p50": "$13.22"}, "billed_usd": {"p50": "$13.22"}},
  "what_if": [
    {"scenario": "fast=on", "list_usd": {"p50": "$26.44"}, "delta_list_usd": "$13.22"},
    {"scenario": "tier+1", "list_usd": {"p50": "$13.69"}, "delta_list_usd": "$0.47"}
  ],
  "risk_flags": ["pool_exhausted", "fast_counterfactual"]
}
```
(המספרים: מחירון L non-Fast p50 מ־[נתון]; Fast ×2 מ־`cursor.toml`; XL p50 $13.69 מ־[נתון].)

כלל למיומנות הסוכן (`skills/ukaf-cli/SKILL.md`): "לפני עבודה מעל tier M — קרא `estimate_job`; אם p90 גבוה מהתקציב שהמשתמש הגדיר — עצור ושאל". זה כלל ידידותי, לא אכיפה (אכיפה = Ukaf המסחרי).

---

## 12. סכמת נתונים

### 12.1 `calibration.json`
```json
{
  "estimate_schema": 1,
  "built_at": "2026-12-04T16:00:00+02:00",
  "source": {"usage_rows": 15755, "usage_sha256": "…", "prs": 48, "attributed_prs": 45},
  "window": {"start": "2026-11-04", "end": "2026-12-03"},
  "pricing_sha256": "…",
  "token_mix": {"cache_read": 0.961, "input": 0.034, "output": 0.004},
  "pool_observed_list_usd": null,
  "cells": [{
    "key": {"repo": "repo-A", "model": "grok-4.7-high-fast", "effort": "high", "fast": true, "tier": "L"},
    "n": 11,
    "tokens": {"p10": 0, "p50": 0, "p75": 0, "p90": 0},
    "list_micro": {"p50": 0, "p90": 0},
    "non_fast_list_micro": {"p50": 0, "p90": 0},
    "agent_active_min": {"p50": 0, "p90": 0},
    "pr_to_merge_min": {"p50": 19.8, "p75": 141.5, "p90": 336.8},
    "rework_factor": {"p50": 1.0}
  }]
}
```
(הערכים 0 הם placeholder של סכמה; ערכי אמת בטבלה 6.3.)

### 12.2 `priors.toml` (חבילה)
```toml
[source]
note = "ukaf author data, grok-4.7-high-fast, 2026-11-04..2026-12-03, n=28 attributed PRs"
[token_mix]
cache_read = 0.961
input = 0.034
output = 0.004
[tier.S]   # list_usd non-Fast p50 — נתון
list_nonfast_p50 = 7.30
[tier.M]
list_nonfast_p50 = 10.45
[tier.L]
list_nonfast_p50 = 13.22
[tier.XL]
list_nonfast_p50 = 13.69
[ratios]   # יחס לקוונטיל ל־p50, n=28
p10 = 0.38
p25 = 0.60
p75 = 1.55
p90 = 2.73
```
חשוב: priors הם נתונים מצרפיים בלי שמות לקוחות/פרויקטים (תואם למדיניות פרסום).

### 12.3 `estimates.jsonl` (ledger)
אובייקט לשורה: `est_id`, `created_at`, `spec_hash`, `calibration_hash`, `pricing_hash`, `job`, `outputs`, `links`, `actuals` (מתמלא ב־`score`, בקובץ `scores.json` נפרד — ה־ledger append-only).

### 12.4 שינויי dataclass בליבה
`Feature` + 4 שדות (6/הקוד הקיים), `Pull` + `first_review_at`, `approved_at` (שלב 2). אין שינוי בחתימות קיימות; שדות חדשים עם ברירת מחדל.

---

## 13. מקרי קצה

1. **אין היסטוריה** → priors בלבד, `confidence: none`, טווח נשען על יחסי p10/p90 הכלליים, הודעה מפורשת.
2. **PR עם tier שונה מהחזוי** → נמדד ב־`tier hit-rate`; אומדן נשאר כפי שנרשם.
3. **מודל לא ברשימה** → `cursor.toml` `[default]` (`used_default=true`) → דגל + `confidence` מופחת.
4. **שורת שימוש בלי טוקנים / `Included` / `Free`** → כמו היום: מחירון מחושב, חיוב 0; ב־[נתון] 2,431 שורות ללא מחירון ידוע (`lp_unknown` 177.4M טוקנים) — לא נכנסות לכיול.
5. **שני סכומי מחירון בנתונים** ($2,321.11 בדשבורד, מתומחר בלבד; $2,425.24 ב־`ukaf report` עם מחירון ברירת מחדל לשורות לא מוכרות) — הכלי תמיד מציג מול איזה pricing hash חושב.
6. **Fast ו־non-Fast מעורבבים בתא** → מפרידים ל־`fast` במפתח; עד אז counterfactual.
7. **PR שנפתח לפני ההרצה** (`launch_after_pr`) → משתמשים ב־`agent_active`, לא ב־launch→PR.
8. **ריבוי סוכנים ב־PR** → סכום `agent_active` (union של מרווחים), לא הספאן הכולל.
9. **Revert/incident** → `failed`; מחוץ לחציון "עלות לשילוח", בתוך `rework_factor`.
10. **Outliers** (0.2M ו־121.2M ב־repo-A) → winsorize רק ב־p99 לחישוב ממוצע; הקוונטילים הגולמיים נשארים.
11. **מכסת מאגר לא ידועה** → `pool_list_remaining_usd` לא סופק: מדלגים על `billed`, מדווחים רק `list`; אין "ניחוש".
12. **אזורי זמן** → הכל UTC פנימית; הצגה לפי `--tz` (ברירת מחדל מקומי). ללא `--now` — דטרמיניזם נשבר רק בתצוגת "התחל אחרי איפוס".
13. **Max Mode** → +20% בקוד (`price_tokens`), לא נכפל פעמיים ב־Fast.
14. **Hebrew RTL** → טקסט בפלט `--lang he`; מספרים/קוד LTR (כמו report).
15. **Team token rate** → `--team-token-rate` כמו ב־report.
16. **חבילה עם תלות** → סדר לפי `depends_on`; חסימה אנושית בלי אישור (`approval_gate_hours`) מוסיפה זמן לוח אך לא עלות.

---

## 14. קריטריוני קבלה (testable)

- **AC1** `estimate` על `examples/usage.csv` + `examples/github.json` + job S מחזיר JSON תקין עם `p10 ≤ p50 ≤ p75 ≤ p90` לכל מדד.
- **AC2** סכום `tokens.by_type` שווה ל־`tokens.total` בכל קוונטיל (זהות reconcile חדשה).
- **AC3** `fast_on.list = 2 × fast_off.list` עבור זוגות `fast`/`non_fast` שמוגדרים כ־2× ב־`cursor.toml` (Grok 4.7); זוג שאינו 2× מחושב לפי הטבלה ומסומן.
- **AC4** `dry-run` לא כותב מחוץ ל־`--out`, לא פותח socket (בדיקת test עם חסימת רשת), ומחזיר פלט זהה בהרצה כפולה.
- **AC5** `check` מחזיר 0/10/11/12/2 לפי התנאים; בדיקות לכל קוד.
- **AC6** כשאין תא → `confidence: none`, `basis: priors`, והודעה; לא קורס.
- **AC7** `ledger score` על 3 אומדנים ו־3 PRs ידועים מחזיר MAPE, bias, כיסוי תואמים לחישוב ידני בבדיקה.
- **AC8** אותו spec + calibration → bit-identical (seed יציב).
- **AC9** MCP: חמשת ה־tools מופיעים ב־`tools/list`, ו־`estimate_job` מחזיר structured output לפי הסכמה (בדיקה בסגנון `tests/test_mcp_server.py`).
- **AC10** `--lang he` מחזיר תוויות בעברית; JSON ללא שינוי במפתחות.
- **AC11** חבילת 11 עבודות: p50 המצרפי **גדול** מסכום החציונים כשיש עיקום ימני (בדיקת תכונה על הנתונים בסעיף 16).
- **AC12** `ruff check`, `ruff format --check`, `pytest` ירוקים; `dependencies = []` נשאר ריק; MCP נשאר ב־extra.
- **AC13** כל [הנחה] מופיעה ב־`assumptions` בפלט.

---

## 15. שלבי הפצה

| שלב | תוכן | קריטריון יציאה |
|---|---|---|
| **P0 — מדידה** | הרחבת `Feature` (טוקנים לפי סוג, `agent_active_us`, non-Fast); `ukaf calibrate` + `calibration.json`; דוח "מה למדנו" | זהויות reconcile חדשות ירוקות; ערכי טבלה 6.3 משוחזרים מה־CSV המלא |
| **P1 — אומדן** | `estimate` (single + package), priors, ביטחון, דגלים, MCP `estimate_job`, `calibration_status` | AC1,2,6,8,9 |
| **P2 — dry-run** | `dry-run`, what-if, מאגר/on-demand, `check`, exit codes; Review API → פירוק זמן אדם | AC3,4,5 |
| **P3 — משוב** | `ledger`, `score`, MAPE/bias/כיסוי, כיול מחדש, סיווג אוטומטי משופר, כיול ספים (k, 3,000 שורות, 1.25) | AC7; backtest על ≥ 30 PRs |
| **P4 — מסחרי** | (מחוץ ל־ukaf-cli) שער בתוך orchestrator, ניתוב בין מאגרים, כיול מתוזמן, בנצ'מרקים | — |

סדר סיכון: P0 הוא ההוכחה; בלי הנתונים המלאים (ה־CSV הגולמי לא על הקופסה כרגע, רק דשבורדים נגזרים) אין אומדן זמן מכונה מכויל.

---

## 16. דוגמה מחושבת — חבילת X A+B (F1–F10 + MOS)

### 16.1 קלט
11 עבודות, ה־tier **החזוי** מתוך `estimate.md` (אומדן ידני, לא מדידה): F1 XL · F2 L · F3 L · F4 M · F5 S · F6 S · F7 S · F8 M · F9 S–M · F10 S · B (חזרת MOS שלבים 1–5) L–XL. מודל `grok-4.7`, Fast כבוי, `mode: hybrid`, repo `repo-A`. תקורה (snapshots, i18n, עזרה, סמוק) **מחוץ** לחישוב — שורה נפרדת.

### 16.2 עלות לכל עבודה (non-Fast, p50, [נתון] טבלה 6.3)
| עבודה | tier | list p50 |
|---|---|---:|
| F1 | XL | $13.69 |
| F2, F3 | L | $13.22 כל אחת |
| F4, F8 | M | $10.45 כל אחת |
| F5, F6, F7, F10 | S | $7.30 כל אחת |
| F9 | S–M | $7.30–$10.45 |
| B | L–XL | $13.22–$13.69 |
| **סכום חציונים** | | **$110.75–$114.37** |

### 16.3 סימולציה מצרפית (לא סכום חציונים)
Monte Carlo: 20,000 דגימות, seed 7, כל עבודה = מחיר החציון של ה־tier × מכפיל שנדגם מ־28 יחסי PR/חציון של repo-A (**[הנחה]** עצמאות; tier גבוה לטווחי S–M ו־L–XL, כלומר F9=M, B=XL). הסימולציה ממומשת בגרסה אב־טיפוס ב־אב־טיפוס מקומי.

| | p10 | p50 | p75 | p90 |
|---|---:|---:|---:|---:|
| list non-Fast | $103.4 | **$150.5** | $183.3 | $215.9 |
| list Fast (×2) | $206.8 | $301.0 | $366.5 | $431.9 |
| טוקנים (M) | — | 262.9 | 320.1 | 377.2 |

סיבת הפער מסכום החציונים: התפלגות עם זנב ימני (ממוצע/חציון = 1.36). ל־p50 המצרפי: cache read 252.6M · input 8.9M · output 1.05M טוקנים (לפי מיקס 96.1/3.4/0.4).

### 16.4 תקורה והסכמה עם האומדן הקודם בצ'אט
`estimate.md` מעריך תקורה $60–180 (ידני, לא מכויל). p50 $150.5 + $60–180 = **$210–330** (אמצע ≈ $270, כפי שנאמר בצ'אט); p90 $215.9 + $180 ≈ **$396** (קרוב ל"עד $400–500" שנאמר בצ'אט). הכלי יציג תקורה כשורה נפרדת ולא כאחוז.

### 16.5 זמן
- **מכונה (סדרתי, p50 `launch→merge` לפי tier, כל ה־repos):** low 167.0 דק' (2.8 ש') = XL 54.8 + L 27.0×2 + B(L) 27.0 + M 11.1×2 + F9(S) 1.8 + S 1.8×4 · high 204.1 דק' (3.4 ש') = ... + B(XL) 54.8 + F9(M) 11.1. הערה: launch→merge כולל המתנות אדם; `agent_active` נקי יהיה נמוך יותר (P0).
- **אדם — PR→merge (p50, סדרתי, תור ביקורת יחיד):** low 141.8 דק' (2.4 ש') · high 181.6 דק' (3.0 ש'). זנב: p90 לכל PR XL = 616.7 דק' (≈10.3 ש'), L = 336.8, M = 323.7 — מיזוג ממתין ללילה/סוף שבוע [נתון]. לכן `elapsed_to_prod` מוצג כ־p50 + p90 לכל PR ולא כסכום p90.
- **מדיניות X [הנחה]:** אין merge/deploy בלי אישור מפורש (`estimate.md`) → `approval_gate_hours` = 4–8 שעות (ידני) → דגל `human_gate_policy`. שעות Uri בהיברידי לפי `estimate.md`: 18–28 שעות — זה אומדן **ידני**, `human.touch_h` נשאר "לא מכויל".

### 16.6 הפער מול האומדן הידני
| | ידני (`estimate.md`) | מכויל (כלי) |
|---|---|---|
| סוכן בלבד, A+B | 51.5–77 שעות | 2.8–3.4 שעות (launch→merge p50, סדרתי) |
| יחס | | ≈ פי 15–28 |
הכלי מדווח `manual_estimate_gap` ומציג מה אומר כל צד: הידני כולל לולאות סקירה, CI וסמוק; ההיסטוריה כוללת PRs שכבר הוגדרו היטב. אין כאן פסיקה — זו השאלה שה־`ledger score` אמור לסגור אחרי הרצה אחת של החבילה.

### 16.7 תוצאה (dry-run, `--pool-list-remaining-usd 0` — on-demand מלא עד 18.12 לפי נתוני הצ'אט)
| תרחיש | list p50 | list p90 | billed p50 | הערה |
|---|---:|---:|---:|---|
| base, non-Fast | $150.5 | $215.9 | $150.5 | overflow מלא, `cap_exceeded` (on-demand $101.09 מתוך $100 לפי הצ'אט) |
| Fast on | $301.0 | $431.9 | $301.0 | זמן: speedup לא ידוע |
| tier+1 | ≥ $150.5 | — | — | לפי `tier_dist` |
| effort=medium | — | — | — | `uncalibrated` |
המלצת הכלי: להתחיל אחרי איפוס ה־on-demand (18.12), non-Fast; ביטחון `low` (S n=3, XL n=5).

---

## 17. הנחות, סיכונים ושאלות פתוחות

**הנחות (מסומנות [הנחה] לעיל):** k=5 ל־shrinkage; `idle_gap` 10 דק'; סף 3,000 שורות ו־+0.15; סף rework 1.25; חיוב overflow במחירון; עצמאות בין עבודות; יום עבודה 8 שעות; `approval_gate` 4–8 שעות ל־X; Fast לא משנה טוקנים.

**סיכונים:**
- התפלגות רחבה: p90/p50 = 2.73 — גם עם כיול, ה־p90 גדול פי ~3 מהחציון.
- Fast מול non-Fast: כל נתוני האמת ב־Fast; ההערכה non-Fast היא counterfactual.
- זמן מכונה: אין היום נתוני מדידה נקיים (6.4); ה־CSV הגולמי לא על הקופסה.
- tier חלש כמנבא (13.1 / 18.3 / 23.9 / 23.7M) — ייתכן שיתווספו signals (קבצים ענקיים, layers, migration) ב־P3.
- חיוב תלוי בתוכנית ובגודל מאגר שאינו מפורסם; הכלי לא יכול לחזות אותו בלי קלט.

**שאלות לאורי:** (1) תעריף שעתי לתרגום שעות אדם? (2) האם `approval_gate` ל־X ברירת מחדל, או רק לפרויקטים מסוימים? (3) האם לשלוח priors מצרפיים בחבילה הציבורית (לא כוללים שמות)? (4) לחשוף את `check` ב־skill כברירת מחדל לסוכנים?

**מקורות נתונים:** יצוא Cursor 4.11–3.12.2026 (15,755 שורות; $2,321.11 מתומחר / $141.27 חיוב); דשבורד מקומי (`*.json`) (PRs מיוחסים, lead times, sloc/tier); `estimates-ledger.md` (קובץ מקומי); `estimate.md` (קובץ מקומי); קוד `UriBer/ukaf-cli@6adf974`; `cursor.toml` (מחירון Cursor 3.12.2026).

---

## 18. החלטות מחייבות (אורי, 4.12.2026) — גוברות על סעיפים 0–17

| # | החלטה | השפעה על התכנון |
|---|---|---|
| D1 | **תעריף שעתי לאדם** ניתן להגדרה, ברירת מחדל **$50/ש'** (`--human-rate`, `UKAF_HUMAN_RATE_USD`, `[check] human_rate_usd_per_hour`). | עונה על שאלה (1) בסעיף 17. שעות אדם מתורגמות ל־$ בכל שלוש הגרסאות. |
| D2 | **שער אישור** ב־`ukaf check`: אם האומדן לעבודה מעל הסף — נדרש אישור. ברירת מחדל **$30 לעבודה**. קדימות: **דגל > env > config > ברירת מחדל** (`--approval-threshold`, `UKAF_APPROVAL_THRESHOLD_USD`, `[check] approval_threshold_usd`). | **השער חל רק בהרצה אמיתית** (`ukaf check` בלי `--dry-run`): אינטראקטיבי — שאלת y/N; לא־אינטראקטיבי (או `--json`) — exit 3 + `"approval_required": true`. **ב־dry-run (`--dry-run`) השער לא מופעל לעולם**: אין שאלה, exit 0, ורק שדה מידע `would_require_approval`. מחליף את `approval_gate` מבוסס השעות מסעיף 17 ואת שאלה (2). |
| D3 | **אומדן באינדוקציה**: הכללה מעבודות שהושלמו דרך פיצ'רים — tier, קבצים/SLOC, repo, מודל, effort — עם shrinkage / שקלול דמיון כלפי priors גלובליים, **לא** התאמה מדויקת לתא. חייב לעבוד עם אפס היסטוריה. | מחליף את היררכיית התאים בסעיף 6.7: במקום מפתח תא `(repo, model, effort, fast, tier)` — שקלול kernel על מרחק פיצ'רים, `n_eff = Σw`, ו־`w = n_eff/(n_eff+k)` כלפי ה־prior. עם אפס היסטוריה: priors בלבד, `confidence: none`. |
| D4 | **Fast = מכפיל חיוב**: אותם טוקנים, מחיר שונה. מוצג ב־dry-run what-if יחד עם וריאנטים של מודל ו־effort. | מאשר את ההנחה בסעיף 6.2 כהחלטה. טוקנים לא משתנים בין Fast ל־non-Fast בשום וריאנט. |
| D5 | **משלוח משולש**: `ukaf check` (אומדן + dry-run what-if), MCP tool **`check_estimate`** בשרת הקיים, ו־skill לסוכנים (`skills/ukaf-check/SKILL.md`) שמורה להריץ check לפני עבודה ולכבד את השער. | הפקודות `estimate` ו־`dry-run` מסעיף 10 מתאחדות ל־`check` (`--what-if` לטבלה). חמשת ה־MCP tools מסעיף 11 מצטמצמים ל־`check_estimate` בשלב זה. עונה על שאלה (4). |
| D6 | **`ukaf calibrate`** לומד מעבודה שהושלמה ב־ledger (בפועל מול אומדן) ומעדכן פרמטרים ו־priors. | ה־ledger (סעיף 12.3) נכנס כבר ב־P1: `check --record` רושם אומדן; שורות עם `actual` מזינות את `calibrate`. |
| D7 | **שלוש גרסאות לכל אומדן**: סוכן בלבד, אדם בלבד, היברידי (**בסיס**). | הפלט מכיל `variants.{agent_only,human_only,hybrid}`; השער והסיכום משתמשים בהיברידי. |

**היקף ה־PR הראשון (P0+P1, לפי D1–D7):** `ukaf check` (אומדן + what-if + שער), `ukaf calibrate` (מ־ledger / קובץ עבודות שהושלמו), `check_estimate` ב־MCP, skill, priors בחבילה (מצרפיים בלבד, בלי שמות — עונה על שאלה (3) כברירת מחדל, ניתן לשינוי), בדיקות, וסעיף ב־README. **לא בהיקף:** הרחבת `Feature` בליבה (טוקנים לפי סוג, `agent_active_us`), חיוב מול מאגר התוכנית, Review API, הפעלה אוטומטית של סוכנים, ופרסום ל־PyPI / MCP Registry. מכפיל long-context (Cursor, >256k) נכלל בקומיט המשך ב־PR #6.


**החלטות נוספות (אורי, 4.12.2026, אחרי PR #6):**
- **בסיס השער נשאר עלות הסוכן בלבד** (hybrid agent cost ב־`gate_quantile`, ברירת מחדל p75) מול הסף. שעות אדם לא נכנסות לשער, כי ב־$50/ש' הן לבדן עוברות את $30 כמעט בכל עבודה. זה ההתנהגות הקיימת, ואושרה במפורש.
- **מכפיל long-context נכנס ל־PR #6** (קומיט המשך, בלי force-push): לפי תיעוד Cursor, ב־Grok 4.7 כש־**input ארוך מ־256k טוקנים** הבקשה כולה מתומחרת ב־2× מהמחירון הרגיל, וב־Fast ב־3× מהמחירון הרגיל (לא 2× מ־Fast), עד חלון 500k. ה־API של Grok (xAI) משתמש בסף 200k — ukaf מתמחר שימוש Cursor לפי כלל Cursor. הכלל מוגדר בכרטיס המחירים (לא מקודד לכל מודל). בשורות CSV מצרפיות, גודל ההקשר לכל בקשה אינו ידוע: אם סכום ה־prompt בשורה ≤ הסף, long-context לא חל; אם הוא מעל הסף מוצג טווח (מחירון רגיל עד מחירון long-context) ודגל `unknown`.
- מספרי העלות המצרפיים ב־`docs/check-design.md` נשארים; אין להסיר אותם.

**שינוי היקף (אורי, 4.12.2026): ללא caching.** אין פיצ'ר או וריאנט של יחס cache, אין מדידת cache hit-rate, ואין קשר ל־POC של Langfuse/LiteLLM. מיקס הטוקנים (כולל cache read) נשאר רק כקבוע תמחור ב־priors, לא כקלט או כ־what-if. ההתמקדות: dry-run יציב ובדוק של `ukaf check` (אומדן + what-if, Fast כמכפיל חיוב, שער אישור).



### Long-context pricing and approval (English addendum, 2026-12-04)

Cursor prices the entire Grok 4.7 request at 2× standard when input exceeds 256,000 tokens, up to a 500k context window. Fast is 3× standard (1.5× Fast). The rates cover input, cache reads, and output. The published 500k SKUs already use those prices. The xAI Grok API bills the entire request at 2× once the prompt reaches 200,000 tokens. The bundled rate card uses the Cursor threshold. [Cursor Grok 4.7](https://cursor.com/docs/models/grok-4-7) · [Cursor models and pricing](https://cursor.com/docs/models-and-pricing) · [xAI API pricing](https://docs.grok.com/developers/pricing)

Cursor leaves the threshold treatment of cache reads unspecified. The rate card defaults to `prompt`, which counts uncached input, cache writes, and cache reads. A custom model rule can use `input` to count uncached input and cache writes only. Aggregated CSV rows above the threshold carry `unknown` status. Their listed prices feed reconciliation, and the report upper bound prices all tokens on those rows at long-context rates.

Uri confirmed on 2026-12-04 that the approval gate compares only the baseline hybrid agent cost at `gate_quantile` against the threshold (default p75 and $30). Human cost is excluded. The what-if scenario reprices the same estimated tokens at long-context rates and shows the hypothetical threshold result.
