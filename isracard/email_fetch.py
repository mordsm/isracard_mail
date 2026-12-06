# isracard/email_fetch.py
from __future__ import annotations
import imaplib
from email import message_from_bytes
from email.header import decode_header
from dataclasses import dataclass
from bs4 import BeautifulSoup

DOWNLOAD_LINK_TEXT = "להורדת קובץ פירוט החיובים"

@dataclass(frozen=True)
class MatchedEmail:
    html: str
    subject: str
    from_: str
    date: str
    msg_id: str


def _decode_mime_header(value: str) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    out = []
    for part, enc in parts:
        if isinstance(part, bytes):
            out.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(part)
    return "".join(out)

def _extract_text_and_html(msg):
    html = None
    text = None

    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition", "")).lower()
            if "attachment" in disp:
                continue
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            charset = part.get_content_charset() or "utf-8"
            content = payload.decode(charset, errors="replace")
            if ctype == "text/html" and html is None:
                html = content
            elif ctype == "text/plain" and text is None:
                text = content
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            content = payload.decode(charset, errors="replace")
            if msg.get_content_type() == "text/html":
                html = content
            elif msg.get_content_type() == "text/plain":
                text = content

    return text, html

def fetch_latest_email_html(
    *,
    host: str,
    user: str,
    password: str,
    subj_contains: str = "",
    from_contains: str = "",
    body_must: str = "",
    mailbox: str = "INBOX",
    scan_last: int = 400,
) -> str:
    return fetch_latest_email(
        host=host,
        user=user,
        password=password,
        subj_contains=subj_contains,
        from_contains=from_contains,
        body_must=body_must,
        mailbox=mailbox,
        scan_last=scan_last,
    ).html


def fetch_latest_email(
    *,
    host: str,
    user: str,
    password: str,
    subj_contains: str = "",
    from_contains: str = "",
    body_must: str = "",
    mailbox: str = "INBOX",
    scan_last: int = 400,
) -> MatchedEmail:
    mail = imaplib.IMAP4_SSL(host)
    mail.login(user, password)
    mail.select(mailbox, readonly=True)

    status, data = mail.search(None, "ALL")
    if status != "OK":
        mail.logout()
        raise RuntimeError("IMAP search ALL failed")

    ids = data[0].split()
    if not ids:
        mail.logout()
        raise RuntimeError(f"{mailbox} empty")

    from_contains = (from_contains or "").lower().strip()
    subj_contains = (subj_contains or "").strip()
    body_must = (body_must or "").strip()

    for msg_id in reversed(ids[-scan_last:]):
        status, hdr = mail.fetch(msg_id, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
        if status != "OK" or not hdr or not hdr[0]:
            continue

        header_msg = message_from_bytes(hdr[0][1])
        subject = _decode_mime_header(header_msg.get("Subject", ""))
        from_ = _decode_mime_header(header_msg.get("From", ""))
        date_ = _decode_mime_header(header_msg.get("Date", ""))

        if from_contains and (from_contains not in from_.lower()):
            continue
        if subj_contains and (subj_contains not in subject):
            continue

        status, msg_data = mail.fetch(msg_id, "(RFC822)")
        if status != "OK":
            continue

        msg = message_from_bytes(msg_data[0][1])
        text, html = _extract_text_and_html(msg)

        haystack = (html or "") + "\n" + (text or "")
        if body_must and (body_must not in haystack):
            continue

        mail.logout()
        if html:
            return MatchedEmail(
                html=html,
                subject=subject,
                from_=from_,
                date=date_,
                msg_id=msg_id.decode(errors="replace"),
            )
        if text:
            return MatchedEmail(
                html=f"<pre>{text}</pre>",
                subject=subject,
                from_=from_,
                date=date_,
                msg_id=msg_id.decode(errors="replace"),
            )
        raise RuntimeError("Matched email found but has no HTML/text body")

    mail.logout()
    raise RuntimeError(f"No matching email found in last {scan_last} messages")

def extract_link(html: str, *, link_text: str = DOWNLOAD_LINK_TEXT) -> str:
    soup = BeautifulSoup(html, "lxml")
    for a in soup.find_all("a"):
        txt = (a.get_text() or "").strip()
        if link_text in txt:
            href = a.get("href")
            if href:
                return href
    raise RuntimeError(f"Download link not found: '{link_text}'")
