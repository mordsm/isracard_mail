# isracard/config.py
from __future__ import annotations
import os
from .types import IsracardConfig

def load_config_from_env() -> IsracardConfig:
    def g(name: str, default: str = "") -> str:
        return os.environ.get(name, default).strip()

    return IsracardConfig(
        imap_host=g("IMAP_HOST"),
        imap_user=g("IMAP_USER"),
        imap_pass=g("IMAP_PASS"),
        mail_subject_contains=g("MAIL_SUBJECT_CONTAINS"),
        mail_from_contains=g("MAIL_FROM_CONTAINS"),
        mail_body_must_contain=g("MAIL_BODY_MUST_CONTAIN"),
        isracard_tz=g("ISRACARD_TZ"),
        isracard_month=g("ISRACARD_MONTH"),
        isracard_last4=g("ISRACARD_LAST4"),
        headless=g("HEADLESS", "1") not in ("0", "false", "False"),
    )
