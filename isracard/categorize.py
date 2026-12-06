# isracard/categorize.py
from __future__ import annotations

import re
import unicodedata
from typing import Tuple, Optional


def norm(s: str) -> str:
    """Normalize for matching (Hebrew/English, remove niqqud, collapse spaces)."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"[\u0591-\u05C7]", "", s)  # remove niqqud/cantillation
    s = re.sub(r"\s+", " ", s).strip()
    return s


CATEGORY_RULES = [
    ("דלק",       [r"\bדלק\b", r"\bפז\b", r"\bסונול\b", r"\bטן\b", r"\byellow\b", r"\bpaz\b", r"\bsonol\b"]),
    ("תקשורת",    [r"\bHOT\b", r"הוט", r"\bYES\b", r"\bסלקום\b", r"\bפרטנר\b", r"\bפלאפון\b", r"\bbezeq\b", r"בזק"]),
    ("מכולת/סופר",[r"רמי לוי", r"שופרסל", r"ויקטורי", r"יינות ביתן", r"מחסני השוק", r"סופר", r"מכולת"]),
    ("מסעדות/קפה",[r"מסעד", r"קפה", r"\bcafe\b", r"\bcoffee\b", r"פיצה", r"בורגר", r"שווארמה", r"גרעיני"]),
    ("בריאות",    [r"כללית", r"מכבי", r"מאוחדת", r"בית חולים", r"pharm", r"pharmacy", r"סופר-פארם", r"סופרפארם"]),
    ("ביטוח",     [r"בטוח", r"ביטוח", r"harel", r"הראל", r"כלל ביטוח", r"מגדל"]),
    ("תרומות",    [r"אגודת", r"עמותה", r"בית הכנסת", r"קהילות", r"צדקה", r"תרומה"]),
    ("ענן/תוכנה",  [r"\bgoogle cloud\b", r"\bgcp\b", r"\bopenai\b", r"\bchatgpt\b", r"\bazure\b", r"\baws\b", r"\bamazon web services\b"]),
]

RE_STANDING_ORDER = re.compile(r"(ה\.?\s*קבע|הוראת\s*קבע|חיוב\s*קבוע|מנוי)", re.I)
RE_INSTALLMENTS_HE = re.compile(r"(?:תשלום|תשלומים)\s*(\d+)\s*(?:מתוך|\/)\s*(\d+)", re.I)
RE_INSTALLMENTS_EN = re.compile(r"\b(\d+)\s*/\s*(\d+)\b")  # fallback אם כתוב 1/12 וכד'


def classify_category(merchant: str, branch: str = "") -> str:
    hay = norm(f"{merchant} {branch}").lower()
    for cat, pats in CATEGORY_RULES:
        for p in pats:
            if re.search(p, hay, flags=re.I):
                return cat
    return "אחר"


def detect_flags(note: str, merchant: str = "", branch: str = "") -> Tuple[bool, Optional[int], Optional[int]]:
    """
    Returns: (is_standing_order, installment_n, installment_total)
    """
    hay = norm(f"{note} {merchant} {branch}")
    is_standing = bool(RE_STANDING_ORDER.search(hay))

    inst_n: Optional[int] = None
    inst_total: Optional[int] = None

    m = RE_INSTALLMENTS_HE.search(hay)
    if m:
        inst_n, inst_total = int(m.group(1)), int(m.group(2))
        return is_standing, inst_n, inst_total

    # Only if it "looks like installments" (avoid dates like 10/10/25)
    m2 = RE_INSTALLMENTS_EN.search(hay)
    if m2:
        a, b = int(m2.group(1)), int(m2.group(2))
        if 1 <= a <= 36 and 2 <= b <= 60 and a <= b:
            inst_n, inst_total = a, b

    return is_standing, inst_n, inst_total
