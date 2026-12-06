# isracard/pipeline.py
from __future__ import annotations
from pathlib import Path
from datetime import datetime
import json
from urllib.parse import parse_qs, urlparse
from .types import IsracardConfig, PipelineResult
from .email_fetch import fetch_latest_email, extract_link
from .web_download import download_statement_pdf
from .convert import convert_to_csv


def _redact_url(url: str) -> dict:
    parsed = urlparse(url)
    return {
        "scheme": parsed.scheme,
        "host": parsed.netloc,
        "path": parsed.path,
        "query_keys": sorted(parse_qs(parsed.query).keys()),
        "url_length": len(url),
    }

def run(
    *,
    cfg: IsracardConfig,
    base_dir: Path,
    month_mm_yy: str | None = None,
    last4: str | None = None,
) -> PipelineResult:
    debug_dir = Path(base_dir) / "_debug"
    debug_dir.mkdir(parents=True, exist_ok=True)
    month = (month_mm_yy or cfg.isracard_month or "").strip() or None
    last4 = (last4 or cfg.isracard_last4 or "").strip()
    if not last4:
        raise ValueError("last4 is required")

    base_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = base_dir / "_downloads"
    out_dir = base_dir / "_out"
    out_dir.mkdir(parents=True, exist_ok=True)

    matched_email = fetch_latest_email(
        host=cfg.imap_host,
        user=cfg.imap_user,
        password=cfg.imap_pass,
        subj_contains=cfg.mail_subject_contains,
        from_contains=cfg.mail_from_contains,
        body_must=cfg.mail_body_must_contain,
    )
    html = matched_email.html
    url = extract_link(html)

    download_dir = Path(base_dir) / "_run"   # תיקייה אחת לכל ריצה
    download_dir.mkdir(parents=True, exist_ok=True)
    (download_dir / "selected_email.html").write_text(html, encoding="utf-8", errors="ignore")
    (download_dir / "selected_email_debug.json").write_text(
        json.dumps(
            {
                "subject": matched_email.subject,
                "from": matched_email.from_,
                "date": matched_email.date,
                "msg_id": matched_email.msg_id,
                "filters": {
                    "subject_contains": cfg.mail_subject_contains,
                    "from_contains": cfg.mail_from_contains,
                    "body_must_contain": cfg.mail_body_must_contain,
                },
                "isracard_tz_length": len(cfg.isracard_tz or ""),
                "isracard_last4": last4,
                "requested_month": month_mm_yy,
                "extracted_link": _redact_url(url),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    pdf_path = download_statement_pdf(
        url=url,
        tz=cfg.isracard_tz,
        download_dir=download_dir,
        last4=last4,
        month_mm_yy=month_mm_yy,
        headless=cfg.headless,
    )



    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = out_dir / f"isracard_{ts}.csv"
    convert_to_csv(pdf_path, csv_path)

    rows = sum(1 for _ in open(csv_path, encoding="utf-8-sig")) - 1
    return PipelineResult(
        pdf_path=pdf_path,
        csv_path=csv_path,
        rows=rows,
        month=month or "latest",
        last4=last4,
    )
