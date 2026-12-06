# isracard/convert.py
from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable, List, Optional
from decimal import Decimal

from .types import Txn
from .pdf_parse import parse_pdf_to_txns


CSV_HEADER = [
    "תאריך",
    "שם בית העסק",
    "ענף/מיקום",
    "סכום",
    "סכום נוסף",
    "הערה",
    "קטגוריה",
    "הוראת_קבע",
    "תשלום_מספר",
    "תשלום_מתוך",
]


def _fmt_decimal(d: Optional[Decimal]) -> str:
    if d is None:
        return ""
    # keep 2 decimals consistently
    return f"{d:.2f}"


def txns_to_csv_rows(txns: Iterable[Txn]) -> List[list]:
    rows: List[list] = []
    for t in txns:
        rows.append([
            t.date,
            t.merchant,
            t.branch,
            _fmt_decimal(t.amount1),
            _fmt_decimal(t.amount2),
            t.note or "",
            t.category or "אחר",
            "1" if t.is_standing else "0",
            "" if t.inst_n is None else str(t.inst_n),
            "" if t.inst_total is None else str(t.inst_total),
        ])
    return rows


def write_csv(txns: Iterable[Txn], csv_path: Path) -> int:
    """Write CSV and return number of data rows written."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    rows = txns_to_csv_rows(txns)
    if not rows:
        raise RuntimeError("No transactions to write")

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(CSV_HEADER)
        w.writerows(rows)

    return len(rows)


def convert_pdf_to_csv(pdf_path: Path, csv_path: Path) -> int:
    """Parse PDF -> Txn -> write CSV. Returns number of transactions."""
    txns = parse_pdf_to_txns(pdf_path)
    if not txns:
        raise RuntimeError("No transactions parsed from PDF")
    return write_csv(txns, csv_path)


def convert_to_csv(src: Path, dst_csv: Path) -> int:
    """
    Generic converter:
    - .pdf -> parse + write
    - .csv -> copy (returns row count excluding header if possible)
    - .xlsx/.xls -> to_csv
    Returns number of data rows (best-effort).
    """
    ext = src.suffix.lower()
    dst_csv.parent.mkdir(parents=True, exist_ok=True)

    if ext == ".pdf":
        return convert_pdf_to_csv(src, dst_csv)

    if ext == ".csv":
        dst_csv.write_bytes(src.read_bytes())
        # best-effort count
        try:
            with open(dst_csv, encoding="utf-8-sig") as f:
                return max(0, sum(1 for _ in f) - 1)
        except Exception:
            return 0

    if ext in (".xlsx", ".xls"):
        import pandas as pd
        df = pd.read_excel(src)
        df.to_csv(dst_csv, index=False, encoding="utf-8-sig")
        return int(len(df))

    raise RuntimeError(f"Unsupported file type: {ext} ({src.name})")
