# isracard/types.py
from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Optional

@dataclass(frozen=True)
class IsracardConfig:
    imap_host: str
    imap_user: str
    imap_pass: str
    mail_subject_contains: str = ""
    mail_from_contains: str = ""
    mail_body_must_contain: str = ""
    isracard_tz: str = ""
    isracard_month: str = ""          # "11/25" או ""
    isracard_last4: str = ""          # "0135"
    headless: bool = True

@dataclass(frozen=True)
class Txn:
    date: str
    merchant: str
    branch: str
    amount1: Decimal
    amount2: Optional[Decimal]
    note: str
    category: str
    is_standing: bool
    inst_n: Optional[int]
    inst_total: Optional[int]

@dataclass(frozen=True)
class PipelineResult:
    pdf_path: Path
    csv_path: Path
    rows: int
    month: str
    last4: str
