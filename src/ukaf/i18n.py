"""English by default, Hebrew when --lang he. Numbers stay in Western digits."""

from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "dir": "ltr",
        "lang": "en",
        "title": "What the agents spent, and what shipped",
        "kicker": "ukaf",
        "planning": "Planning / spec",
        "development": "Development",
        "testing": "Testing / CI",
        "deploy": "Deploy + acceptance",
        "fixes": "Fixes",
        "overhead": "Overhead / unattributed",
        "list": "List price",
        "billed": "Billed",
        "tokens": "Tokens",
        "events": "Events",
        "duration": "Duration",
        "stage": "Stage",
        "feature": "Feature",
        "total": "Total",
        "reconciliation": "Reconciliation",
        "pass": "PASS",
        "fail": "FAIL",
        "recommendations": "What to change",
        "action": "Action",
        "evidence": "Evidence",
        "impact": "Impact",
        "dora": "Delivery (DORA)",
        "tiers": "Cost by complexity",
        "models": "The same total, split by model",
        "sponsor": "Sponsor the work",
        "assumptions": "How the numbers were made",
        "features_heading": "Features",
        "waterfall": "Adding up to the export",
        "rubric": "Complexity rubric",
    },
    "he": {
        "dir": "rtl",
        "lang": "he",
        "title": "מה הסוכנים הוציאו, ומה נמסר",
        "kicker": "ukaf",
        "planning": "תכנון ומפרט",
        "development": "פיתוח",
        "testing": "בדיקות ו-CI",
        "deploy": "פריסה וקבלה",
        "fixes": "תיקונים",
        "overhead": "תקורה לא משויכת",
        "list": "מחיר מחירון",
        "billed": "חויב בפועל",
        "tokens": "טוקנים",
        "events": "אירועים",
        "duration": "משך",
        "stage": "שלב",
        "feature": "פיצ'ר",
        "total": "סה״כ",
        "reconciliation": "בדיקת התאמה",
        "pass": "עבר",
        "fail": "נכשל",
        "recommendations": "מה לשנות",
        "action": "פעולה",
        "evidence": "ראיה",
        "impact": "השפעה",
        "dora": "מסירה (DORA)",
        "tiers": "עלות לפי מורכבות",
        "models": "אותו סה״כ, בחלוקה לפי מודל",
        "sponsor": "תמכו בעבודה",
        "assumptions": "איך המספרים חושבו",
        "features_heading": "פיצ'רים",
        "waterfall": "החיבור עד לייצוא",
        "rubric": "מחוון מורכבות",
    },
}


def t(lang: str, key: str) -> str:
    table = STRINGS.get(lang) or STRINGS["en"]
    return table.get(key) or STRINGS["en"][key]


def stage_label(lang: str, name: str) -> str:
    return t(lang, name)
