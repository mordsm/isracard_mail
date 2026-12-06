# isracard/pdf_parse.py
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable, List, Optional

import pdfplumber

from .categorize import classify_category, detect_flags
from .types import Txn


FX_HEADER_RE = re.compile(r"רכישות\s+ב.?חו.?ל", re.I)
IL_HEADER_RE = re.compile(r"עסקאות.*בארץ|בארץ\s*-\s*וכוז", re.I)

# חו"ל (סלחני)
FX_RE = re.compile(
    r"^(?P<ils>\d[\d,]*\.\d{2})\s+"
    r"(?P<fee>\d[\d,]*\.\d{2})\s+"
    r"(?P<rate>\d[\d,]*\.\d+)\s+"
    r"(?P<fxdate>\d{2}/\d{2}/\d{2,4})\s+"
    r"(?P<orig>\d[\d,]*\.\d{2})\s+"
    r"(?P<cur>[$€A-Z]{1,3})\s+"
    r"(?P<merchant>.+?)\s+(?P<post>\d{2}/\d{2}/\d{2,4})$"
)

# בארץ (יציב יחסית אצלך)
IL_RE = re.compile(
    r"^(?P<a1>-?\d[\d,]*\.\d{2})\s+(?P<a2>-?\d[\d,]*\.\d{2})\s+"
    r"(?P<branch>[^0-9]+?)\s+(?P<merchant>.+?)\s+(?P<date>\d{2}/\d{2}/\d{2,4})$"
)

SKIP_LINE_RE = re.compile(r'(סה\"כ|סה"כ|לתאריך|הודעת החיוב|פירוט נוסף|תאריך עסקה|כרטיס בעסקה|ישראכרט|דף חיוב)', re.I)


def _to_decimal(s: str) -> Decimal:
    try:
        return Decimal((s or "").replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return Decimal("0")


def iter_pdf_lines(pdf_path: Path) -> Iterable[str]:
    """Yield non-empty text lines from all pages in a PDF."""
    with pdfplumber.open(str(pdf_path)) as pdf:
        for p in pdf.pages:
            text = p.extract_text(x_tolerance=2, y_tolerance=2)
            if not text:
                continue
            for line in text.splitlines():
                line = (line or "").strip()
                if line:
                    yield line


def parse_lines_to_txns(lines: Iterable[str]) -> List[Txn]:
    """
    Parse transaction lines into Txn objects.
    Handles IL section, FX section with optional trailing city line.
    """
    txns: List[Txn] = []
    section: Optional[str] = None
    pending_fx: Optional[dict] = None  # waiting for city line

    def flush_pending_fx():
        nonlocal pending_fx
        if not pending_fx:
            return
        merchant = pending_fx["merchant"]
        branch = 'חו"ל'
        note = pending_fx.get("note", "")
        category = classify_category(merchant, branch)
        is_standing, inst_n, inst_total = detect_flags(note=note, merchant=merchant, branch=branch)
        txns.append(
            Txn(
                date=pending_fx["date"],
                merchant=merchant,
                branch=branch,
                amount1=_to_decimal(pending_fx["amount"]),
                amount2=None,
                note=note,
                category=category,
                is_standing=is_standing,
                inst_n=inst_n,
                inst_total=inst_total,
            )
        )
        pending_fx = None

    for raw in lines:
        line = raw.strip()
        if not line or SKIP_LINE_RE.search(line):
            continue

        # section headers
        if FX_HEADER_RE.search(line):
            flush_pending_fx()
            section = "FX"
            continue
        if IL_HEADER_RE.search(line):
            flush_pending_fx()
            section = "IL"
            continue

        # If we have FX and next line looks like a city (no digits)
        if pending_fx and not re.search(r"\d", line):
            pending_fx["note"] = (pending_fx.get("note", "") + " " + line).strip()
            flush_pending_fx()
            continue

        # FX line
        mfx = FX_RE.match(line)
        if mfx:
            flush_pending_fx()
            merchant = mfx.group("merchant").strip()
            pending_fx = {
                "date": mfx.group("post").strip(),
                "merchant": merchant,
                "amount": mfx.group("ils").replace(",", ""),
                "note": f"FX {mfx.group('orig')} {mfx.group('cur')} @ {mfx.group('rate')}",
            }
            continue

        # If we left FX section or got noise – flush pending FX
        if pending_fx and section != "FX":
            flush_pending_fx()

        # IL line
        mil = IL_RE.match(line)
        if mil:
            merchant = mil.group("merchant").strip()
            branch = mil.group("branch").strip()
            date = mil.group("date").strip()
            a1 = mil.group("a1")
            a2 = mil.group("a2")
            category = classify_category(merchant, branch)
            is_standing, inst_n, inst_total = detect_flags(note="", merchant=merchant, branch=branch)
            txns.append(
                Txn(
                    date=date,
                    merchant=merchant,
                    branch=branch,
                    amount1=_to_decimal(a1),
                    amount2=_to_decimal(a2),
                    note="",
                    category=category,
                    is_standing=is_standing,
                    inst_n=inst_n,
                    inst_total=inst_total,
                )
            )
            continue

    flush_pending_fx()
    return txns


def parse_pdf_to_txns(pdf_path: Path) -> List[Txn]:
    """Convenience: PDF -> Txn list."""
    return parse_lines_to_txns(iter_pdf_lines(pdf_path))
