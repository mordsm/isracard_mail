import os
import time
import csv
from datetime import datetime
from pathlib import Path
from email import message_from_bytes
from email.header import decode_header
import imaplib
from email import message_from_bytes
from playwright.sync_api import TimeoutError as PWTimeoutError
from bs4 import BeautifulSoup
from dotenv import load_dotenv

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeoutError

from dateutil.relativedelta import relativedelta  # pip install python-dateutil
import pandas as pd
import re
import pdfplumber
import unicodedata
import re

def norm(s: str) -> str:
    """normalize for matching (hebrew/english, remove niqqud, collapse spaces)"""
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

# קבע/תשלומים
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

def detect_flags(note: str, merchant: str = "", branch: str = ""):
    hay = norm(f"{note} {merchant} {branch}")
    is_standing = bool(RE_STANDING_ORDER.search(hay))
    inst_n = ""
    inst_total = ""
    m = RE_INSTALLMENTS_HE.search(hay)
    if m:
        inst_n, inst_total = m.group(1), m.group(2)
    else:
        # רק אם זה ממש נראה כמו תשלומים - כדי לא לתפוס תאריכים 10/10/25
        m2 = RE_INSTALLMENTS_EN.search(hay)
        if m2:
            a, b = int(m2.group(1)), int(m2.group(2))
            if 1 <= a <= 36 and 2 <= b <= 60 and a <= b:
                inst_n, inst_total = str(a), str(b)
    return is_standing, inst_n, inst_total



DOWNLOAD_LINK_TEXT = "להורדת קובץ פירוט החיובים"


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




import os
import imaplib
from email import message_from_bytes
from email.header import decode_header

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








def get_active_page(context, current_page):
    # אם נפתח טאב/חלון חדש – ניקח את האחרון
    pages = context.pages
    return pages[-1] if len(pages) > 1 else current_page






import time
from pathlib import Path

def locate_anywhere(page, selector: str):
    """
    מחזיר Locator של האלמנט הראשון שנמצא: קודם בדף הראשי, ואז בכל ה-frames.
    אם לא נמצא בכלל – מחזיר None.
    """
    try:
        loc = page.locator(selector)
        if loc.count() > 0:
            return loc.first
    except Exception:
        pass

    for fr in page.frames:
        try:
            loc = fr.locator(selector)
            if loc.count() > 0:
                return loc.first
        except Exception:
            continue

    return None

def submit_and_capture_pdf_old(page, download_dir: Path) -> Path:
    download_dir.mkdir(parents=True, exist_ok=True)

    pdf_bodies: list[bytes] = []

    def on_response(resp):
        try:
            ct = (resp.headers.get("content-type") or "").lower()
            if "application/pdf" in ct:
                pdf_bodies.append(resp.body())
        except Exception:
            pass

    page.on("response", on_response)

    # מריצים submit על iform: קודם ב-main doc, ואם לא קיים אז בכל ה-frames
    submit_js = """
    (reqValue) => {
      function tryDoc(doc){
        const f = doc.getElementById('iform');
        if (!f) return false;
        const r = f.querySelector("[name='reqName']") || doc.getElementById("reqName");
        if (r) r.value = reqValue;
        f.submit();
        return true;
      }

      // main document
      if (tryDoc(document)) return "main";

      // frames (same-origin only)
      for (const fr of window.frames) {
        try {
          if (tryDoc(fr.document)) return "frame";
        } catch (e) {}
      }
      return null;
    }
    """

    for v in ("print", "export", "action"):
        where = page.evaluate(submit_js, v)
        if not where:
            page.screenshot(path=str(download_dir / "debug_no_iform.png"), full_page=True)
            (download_dir / "debug_no_iform.html").write_text(page.content(), encoding="utf-8")
            raise RuntimeError("iform not found in main doc or same-origin frames. See debug_no_iform.*")

        page.wait_for_timeout(6000)
        if pdf_bodies:
            break

    if not pdf_bodies:
        page.screenshot(path=str(download_dir / "debug_no_pdf_after_submit.png"), full_page=True)
        (download_dir / "debug_no_pdf_after_submit.html").write_text(page.content(), encoding="utf-8")
        raise RuntimeError("Submit executed but no PDF response captured. See debug_no_pdf_after_submit.*")

    pdf_data = max(pdf_bodies, key=len)
    out = download_dir / f"isracard_{int(time.time())}.pdf"
    out.write_bytes(pdf_data)
    return out




def _select_card_by_last4(select_locator, last4: str):
    opts = select_locator.locator("option")
    n = opts.count()
    for i in range(n):
        opt = opts.nth(i)
        txt = (opt.inner_text() or "").strip()
        val = opt.get_attribute("value")
        if val and f"- {last4}" in txt:
            select_locator.select_option(value=val)
            return
    raise RuntimeError(f"Card ending with {last4} not found")



def assert_real_pdf(path: Path) -> None:
    data = path.read_bytes()
    if not data.startswith(b"%PDF-"):
        # שמור דיבאג של מה שזה באמת
        sample = data[:2000]
        try:
            txt = sample.decode("utf-8", errors="replace")
        except Exception:
            txt = repr(sample)
        (path.parent / (path.stem + "_NOT_PDF.txt")).write_text(txt, encoding="utf-8", errors="ignore")
        raise RuntimeError(f"File is not a real PDF (missing %PDF- header): {path.name}")


PDF_URL_RE = re.compile(r"https?://[^\s\"']+\.pdf(?:\?[^\s\"']*)?", re.I)


ALLOWED_HOSTS = ("service.isracard.co.il", "f.isracard.co.il")  # חשוב! לא www.isracard.co.il

def click_show_and_save_pdf(page, download_dir: Path) -> Path:
    download_dir.mkdir(parents=True, exist_ok=True)

    btn = page.locator('img[alt="הצג דפי חיוב"]').first
    btn.wait_for(state="attached", timeout=30000)
    btn.scroll_into_view_if_needed()


pdf_bodies = []  # (url, bytes, content_length)

def on_response(resp):
    try:
        ct = (resp.headers.get("content-type") or "").lower()
        if "application/pdf" not in ct:
            return
        url = resp.url
        body = resp.body()  # פה זה ה-PDF האמיתי
        clen = len(body)
        pdf_bodies.append((url, body, clen))
    except Exception:
        pass


    page.on("response", on_response)

    # לחץ ותן זמן לתגובות להגיע (זה לא תמיד ניווט)
    btn.click(force=True)
    page.wait_for_timeout(5000)

    if not pdf_candidates:
        page.screenshot(path=str(download_dir / "debug_no_pdf_after_show.png"), full_page=True)
        (download_dir / "debug_no_pdf_after_show.html").write_text(page.content(), encoding="utf-8")
        raise RuntimeError("No PDF responses captured from allowed hosts. See debug_no_pdf_after_show.*")

    # בחר את ה-PDF עם content-length הכי גדול (לרוב זה הדו"ח האמיתי)
    pdf_url, _ = sorted(pdf_candidates, key=lambda x: x[1], reverse=True)[0]

    # הורד עם cookies דרך request
    resp = page.context.request.get(pdf_url, timeout=90000)
    if not resp.ok:
        raise RuntimeError(f"Failed to fetch captured PDF: status={resp.status} url={pdf_url}")
    
   
    ct = (resp.headers.get("content-type") or "").lower()
    if "application/pdf" not in ct:
        # זה לא PDF, שמור מה קיבלת
        body = resp.body()
        out = download_dir / "debug_fetch_not_pdf.html"
        out.write_bytes(body)
        raise RuntimeError(f"Captured url returned non-PDF content-type={ct}. See {out.name}")


    out_path = download_dir / f"DATE_{int(time.time())}.pdf"
    out_path.write_bytes(resp.body())
    return out_path




DOWNLOAD_HINTS = re.compile(
    r"(download|pdf|xls|xlsx|csv|statement|show\.aspx|download\.aspx|קובץ|הורד|להורדת|פירוט|חיוב|דפי\s*חיוב)",
    re.I
)
PDF_RE = re.compile(r"\.pdf(\?|$)", re.I)

def download_statement_file(page, download_dir: Path) -> Path:
    download_dir.mkdir(parents=True, exist_ok=True)

    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(1200)

    # --- 1) למצוא את האלמנט הכי "הורדה-דמוי" בדף ---
    candidates = page.locator("a, button, input, img")
    n = candidates.count()
    limit = min(n, 400)

    best = None
    best_score = -1

    def score(tag, text, href, onclick, aria, src):
        blob = " ".join([tag or "", text or "", href or "", onclick or "", aria or "", src or ""]).strip()
        if not blob:
            return -1
        if not DOWNLOAD_HINTS.search(blob):
            return 0

        s = 1
        # בונוסים חזקים
        for kw in ["pdf", "csv", "xlsx", "xls", "download", "show.aspx", "download.aspx"]:
            if kw in blob.lower():
                s += 4
        # בונוסים בעברית
        for kw in ["להורדת", "הורד", "קובץ", "פירוט", "חיוב", "דפי חיוב"]:
            if kw in blob:
                s += 3

        # href/src נותן אמינות
        if href:
            s += 2
        if src and ("pdf" in src.lower() or "download" in src.lower()):
            s += 2
        if onclick:
            s += 1

        return s

    for i in range(limit):
        el = candidates.nth(i)
        try:
            tag = (el.evaluate("e => e.tagName") or "").upper()
            href = el.get_attribute("href") or ""
            onclick = el.get_attribute("onclick") or ""
            aria = el.get_attribute("aria-label") or ""
            src = el.get_attribute("src") or ""
            # טקסט רק לאלמנטים שיש להם innerText שימושי
            text = ""
            if tag not in ("INPUT", "IMG"):
                text = (el.inner_text() or "").strip()

            s = score(tag, text, href, onclick, aria, src)
            if s > best_score:
                best_score = s
                best = el
        except Exception:
            continue

    if best is None or best_score <= 0:
        page.screenshot(path=str(download_dir / "debug_no_download.png"), full_page=True)
        (download_dir / "debug_no_download.html").write_text(page.content(), encoding="utf-8")
        raise RuntimeError("No download-like element found. See debug_no_download.*")

    best.scroll_into_view_if_needed()

    url_before = page.url
    pdf_path = click_show_and_save_pdf(page, download_dir)
    assert_real_pdf(pdf_path)
    return pdf_path

   
def pick_card_and_month_and_show(page, download_dir: Path, last4="0135", month_mm_yy=None):
    download_dir.mkdir(parents=True, exist_ok=True)

    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(500)

    cards = locate_anywhere(page, "select#cards") or locate_anywhere(page, "select[name='selectedCard']")
    dates = locate_anywhere(page, "select#dates") or locate_anywhere(page, "select[name='selectedDate']")
    btn   = locate_anywhere(page, 'img[alt="הצג דפי חיוב"]')

    if not cards or not dates or not btn:
        debug_frames(page, download_dir, "debug_missing_cards_dates_btn")
        raise RuntimeError("Missing cards/dates/show button. See debug_missing_cards_dates_btn.*")

    cards.wait_for(state="attached", timeout=30000)
    dates.wait_for(state="attached", timeout=30000)

    _select_card_by_last4(cards, last4)

    # בחירת חודש
    if month_mm_yy:
        # מחפש טקסט option שמכיל mm/yy או mm/20yy
        opts = dates.locator("option")
        found = False
        for i in range(opts.count()):
            txt = (opts.nth(i).inner_text() or "").strip()
            if month_mm_yy in txt:
                dates.select_option(index=i)
                found = True
                break
        if not found:
            debug_frames(page, download_dir, "debug_month_not_found")
            raise RuntimeError(f"Requested month {month_mm_yy} not found in dates dropdown.")
    else:
        # default: חודש קודם = index 1
        if dates.locator("option").count() < 2:
            raise RuntimeError("Dates dropdown doesn't have previous month (index=1).")
        dates.select_option(index=1)

    btn.scroll_into_view_if_needed()

    # לפעמים נפתח popup, לפעמים נשאר באותו עמוד
    try:
        with page.expect_popup(timeout=5000) as pop:
            btn.click(force=True)
        new_page = pop.value
        new_page.wait_for_load_state("domcontentloaded")
        return new_page
    except PWTimeoutError:
        btn.click(force=True)
        page.wait_for_timeout(1000)
        return page





def download_file_via_browser(
    url: str,
    tz: str,
    download_dir: Path,
    *,
    headless: bool = True,
    month_mm_yy: str | None = None,
    last4: str | None = None,
) -> Path:



    download_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)

        context = browser.new_context(
            accept_downloads=True,
            ignore_https_errors=True,   # <-- זה פותר את certificate verify fail
            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/122.0.0.0 Safari/537.36")
            )

        page = context.new_page()

        robust_goto(page, url, attempts=3)
        page.wait_for_timeout(800)

        id_sel = "#idNumber"
        t_id = locate_anywhere(page, id_sel)
        if not t_id:
            page.screenshot(path=str(download_dir / "debug_no_id.png"), full_page=True)
            (download_dir / "debug_no_id.html").write_text(page.content(), encoding="utf-8")
            raise RuntimeError("Did not find #idNumber. See debug_no_id.*")

        t_id.wait_for(state="attached", timeout=30000)
        t_id.fill(tz)





        # 2) כניסה (לא מחכים להורדה כאן)
        login_sel = 'a[role="button"][aria-label="כניסה"]'
        t_login = locate_anywhere(page, login_sel)
        if not t_login:
            page.screenshot(path=str(download_dir / "debug_no_login.png"), full_page=True)
            (download_dir / "debug_no_login.html").write_text(page.content(), encoding="utf-8")
            raise RuntimeError("Did not find login button. See debug_no_login.*")

        t_login.wait_for(state="attached", timeout=30000)
        t_login.scroll_into_view_if_needed()

        try:
            with page.expect_navigation(wait_until="domcontentloaded", timeout=10000):
                t_login.click(force=True)
        except Exception:
            t_login.click(force=True)

        page.wait_for_timeout(1500)


        
        #page = pick_card_and_month_and_show(page, download_dir, last4="0135", month_mm_yy=os.getenv("ISRACARD_MONTH"))

        page2 = pick_card_and_month_and_show(page, download_dir=download_dir, last4=last4, month_mm_yy=os.getenv("ISRACARD_MONTH"))
        if page2 is None:
            debug_frames(page, download_dir, "debug_pick_returned_none")
            raise RuntimeError("pick_card_and_month_and_show returned None")
        page = page2

        btn = locate_anywhere(page, 'img[alt="הצג דפי חיוב"]')
        if not btn:
            page.screenshot(path=str(download_dir / "debug_no_show_btn.png"), full_page=True)
            (download_dir / "debug_no_show_btn.html").write_text(page.content(), encoding="utf-8")
            raise RuntimeError("Did not find 'הצג דפי חיוב' button")

        downloaded_path = capture_pdf_after_click(page, download_dir, btn, timeout_ms=90000)
        

        assert_real_pdf(downloaded_path)

        browser.close()
        return downloaded_path
    

      

        """
                # 4) עכשיו עדיין לא יודע מהו כפתור ההורדה במסך הבא => דיבאג
        page.wait_for_timeout(1200)
        page.screenshot(path=str(download_dir / "debug_after_show.png"), full_page=True)
        (download_dir / "debug_after_show.html").write_text(page.content(), encoding="utf-8")

        browser.close()
        raise RuntimeError("Reached 'show statements' page. Now inspect debug_after_show.* to locate the download link/button.")
        
        """



def capture_pdf_after_click(page, download_dir: Path, click_locator, timeout_ms: int = 90000) -> Path:
    download_dir.mkdir(parents=True, exist_ok=True)

    # נשמור "מועמדים" לקבצים: pdf / attachment / octet-stream
    candidates = []  # list of dict(url, ct, cd, bytes_len, body_bytes)

    def looks_like_file(resp):
        try:
            h = resp.headers
            ct = (h.get("content-type") or "").lower()
            cd = (h.get("content-disposition") or "").lower()
            url = resp.url.lower()

            if "application/pdf" in ct:
                return True
            if "attachment" in cd:
                return True
            if "octet-stream" in ct:
                return True
            if url.endswith(".pdf") or ".pdf?" in url:
                return True
        except Exception:
            return False
        return False

    def on_response(resp):
        try:
            if not looks_like_file(resp):
                return
            body = resp.body()
            candidates.append({
                "url": resp.url,
                "ct": (resp.headers.get("content-type") or ""),
                "cd": (resp.headers.get("content-disposition") or ""),
                "len": len(body),
                "body": body,
            })
        except Exception:
            pass

    page.on("response", on_response)

    click_locator.wait_for(state="attached", timeout=30000)
    click_locator.scroll_into_view_if_needed()

    # 1) נסיון: download event (אם זה באמת "מוריד" קובץ)
    try:
        with page.expect_download(timeout=8000) as d:
            click_locator.click(force=True)
        dl = d.value
        out = download_dir / (dl.suggested_filename or f"isracard_{int(time.time())}.pdf")
        dl.save_as(str(out))
        return out
    except Exception:
        pass

    # 2) אם נפתח פופאפ/טאב
    try:
        with page.expect_popup(timeout=3000) as pop:
            click_locator.click(force=True)
        page2 = pop.value
        page2.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
        page = page2
    except Exception:
        # 3) אחרת: ניווט או AJAX
        try:
            with page.expect_navigation(wait_until="domcontentloaded", timeout=5000):
                click_locator.click(force=True)
        except Exception:
            click_locator.click(force=True)

    # נחכה קצת לאירועים
    deadline = time.time() + (timeout_ms / 1000)
    while time.time() < deadline:
        if candidates:
            break
        page.wait_for_timeout(500)

    # detach listener בצורה שתואמת לכל הגרסאות
    try:
        page.remove_listener("response", on_response)
    except Exception:
        pass

    # 4) אם תפסנו bytes שהם PDF אמיתי – נשמור
    if candidates:
        best = max(candidates, key=lambda x: x["len"])
        out = download_dir / f"isracard_{int(time.time())}.pdf"
        out.write_bytes(best["body"])
        return out

    # 5) fallback: אולי ה-PDF נטען בתוך iframe/embed/object
    page.wait_for_timeout(1500)
    html = page.content()

    import re
    m = re.search(r'(src|data)=["\']([^"\']+\.pdf[^"\']*)["\']', html, re.I)
    if m:
        pdf_url = m.group(2)
        resp = page.context.request.get(pdf_url, timeout=90000)
        out = download_dir / f"isracard_{int(time.time())}.pdf"
        out.write_bytes(resp.body())
        return out

    # דיבאג
    page.screenshot(path=str(download_dir / "debug_no_pdf.png"), full_page=True)
    (download_dir / "debug_no_pdf.html").write_text(html, encoding="utf-8")
    raise RuntimeError("Clicked but no PDF/attachment captured and no iframe/embed pdf url found. See debug_no_pdf.*")


def robust_goto(page, url: str, attempts: int = 3):
    last_err = None
    for i in range(attempts):
        try:
            # ניסיון 1: domcontentloaded עם timeout גדול
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
            return
        except PWTimeoutError as e:
            last_err = e
            # ניסיון 2: מספיק שיבוצע commit (כלומר נוצר response וניווט התחיל)
            try:
                page.goto(url, wait_until="commit", timeout=120_000)
                # לתת קצת זמן לרנדר
                page.wait_for_timeout(2000)
                return
            except PWTimeoutError as e2:
                last_err = e2
                # ריסט קטן בין ניסיונות
                page.wait_for_timeout(2000)

    raise last_err


def debug_frames(page, out_dir: Path, tag: str):
    out_dir.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(out_dir / f"{tag}.png"), full_page=True)
    (out_dir / f"{tag}.html").write_text(page.content(), encoding="utf-8")
    lines = []
    for i, f in enumerate(page.frames):
        lines.append(f"{i}: name={f.name!r} url={f.url}")
    (out_dir / f"{tag}_frames.txt").write_text("\n".join(lines), encoding="utf-8")

def fetch_latest_email_html():
    host = os.environ["IMAP_HOST"]
    user = os.environ["IMAP_USER"]
    password = os.environ["IMAP_PASS"]

    subj_contains = os.environ.get("MAIL_SUBJECT_CONTAINS", "").strip()
    from_contains = os.environ.get("MAIL_FROM_CONTAINS", "").strip().lower()
    body_must = os.environ.get("MAIL_BODY_MUST_CONTAIN", "").strip()

    mail = imaplib.IMAP4_SSL(host)
    mail.login(user, password)

    # נסה קודם INBOX; אם לא תמצא, אפשר להעביר ל-All Mail
    mail.select("INBOX", readonly=True)

    status, data = mail.search(None, "ALL")
    if status != "OK":
        mail.logout()
        raise RuntimeError("IMAP search ALL failed")

    ids = data[0].split()
    if not ids:
        mail.logout()
        raise RuntimeError("INBOX empty")

    N = 400
    for msg_id in reversed(ids[-N:]):
        # בדיקה מהירה לפי headers
        status, hdr = mail.fetch(msg_id, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
        if status != "OK" or not hdr or not hdr[0]:
            continue

        header_msg = message_from_bytes(hdr[0][1])
        subject = _decode_mime_header(header_msg.get("Subject", ""))
        from_ = _decode_mime_header(header_msg.get("From", ""))

        if from_contains and (from_contains not in from_.lower()):
            continue
        if subj_contains and (subj_contains not in subject):
            continue

        # עכשיו נמשוך גוף מלא ונבדוק שמופיע "משה"
        status, msg_data = mail.fetch(msg_id, "(RFC822)")
        if status != "OK":
            continue

        msg = message_from_bytes(msg_data[0][1])
        text, html = _extract_text_and_html(msg)

        haystack = (html or "") + "\n" + (text or "")
        if body_must and (body_must not in haystack):
            continue

        mail.logout()
        if not html:
            # אם אין HTML, נחזיר טקסט כתחליף
            if text:
                return f"<pre>{text}</pre>"
            raise RuntimeError("Matched email found but has no HTML/text body")
        return html

    mail.logout()
    raise RuntimeError(f"No matching email found in last {N} messages (with body containing '{body_must}').")

def extract_link(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for a in soup.find_all("a"):
        txt = (a.get_text() or "").strip()
        if DOWNLOAD_LINK_TEXT in txt:
            href = a.get("href")
            if href:
                return href
    raise RuntimeError(f"Link '{DOWNLOAD_LINK_TEXT}' not found in email HTML.")



def iter_transaction_lines_from_pdf(pdf_path: Path):
    import pdfplumber
    with pdfplumber.open(str(pdf_path)) as pdf:
        for p in pdf.pages:
            text = p.extract_text(x_tolerance=2, y_tolerance=2)
            if not text:
                continue
            for line in text.splitlines():
                line = (line or "").strip()
                if line:
                    yield line


FX_HEADER_RE = re.compile(r"רכישות\s+ב.?חו.?ל", re.I)
IL_HEADER_RE = re.compile(r"עסקאות.*בארץ|בארץ\s*-\s*וכוז", re.I)

# חו"ל: יותר סלחני, כי יש הרבה רעש
FX_RE = re.compile(
    r"^(?P<ils>\d[\d,]*\.\d{2})\s+"
    r"(?P<fee>\d[\d,]*\.\d{2})\s+"
    r"(?P<rate>\d[\d,]*\.\d+)\s+"
    r"(?P<fxdate>\d{2}/\d{2}/\d{2,4})\s+"
    r"(?P<orig>\d[\d,]*\.\d{2})\s+"
    r"(?P<cur>[$€A-Z]{1,3})\s+"
    r"(?P<merchant>.+?)\s+(?P<post>\d{2}/\d{2}/\d{2,4})$"
)

# בארץ (שלך נראה יציב)
IL_RE = re.compile(
    r"^(?P<a1>\d[\d,]*\.\d{2})\s+(?P<a2>\d[\d,]*\.\d{2})\s+"
    r"(?P<branch>[^0-9]+?)\s+(?P<merchant>.+?)\s+(?P<date>\d{2}/\d{2}/\d{2,4})$"
)

def parse_pdf_lines_to_rows(lines):
    rows = []
    section = None
    pending_fx = None  # dict שמחכה לשורת "עיר"

    for line in lines:
        # כותרות סעיפים
        if FX_HEADER_RE.search(line):
            section = "FX"
            pending_fx = None
            continue
        if IL_HEADER_RE.search(line):
            section = "IL"
            pending_fx = None
            continue

        # אם יש pending FX והשורה הבאה נראית "עיר" (בלי מספרים)
        if pending_fx and not re.search(r"\d", line):
            pending_fx["note"] = (pending_fx.get("note","") + " " + line).strip()
            # הפוך את pending לשורה סופית
            merchant = pending_fx["merchant"]
            branch = 'חו"ל'
            category = classify_category(merchant, branch)
            is_standing, inst_n, inst_total = detect_flags("", merchant, branch)
            rows.append([
                pending_fx["date"], merchant, branch,
                pending_fx["amount"], "", pending_fx["note"],
                category, "1" if is_standing else "0", inst_n, inst_total
            ])
            pending_fx = None
            continue

        # חו"ל
        m = FX_RE.match(line)
        if m:
            merchant = m.group("merchant").strip()
            pending_fx = {
                "date": m.group("post").strip(),
                "merchant": merchant,
                "amount": m.group("ils").replace(",", ""),
                "note": f"FX {m.group('orig')} {m.group('cur')} @ {m.group('rate')}"
            }
            continue

        # אם הייתה FX בלי עיר – נסגור אותה אחרי כמה שורות (או מיד אם אתה רוצה)
        if pending_fx and section != "FX":
            merchant = pending_fx["merchant"]
            branch = 'חו"ל'
            category = classify_category(merchant, branch)
            is_standing, inst_n, inst_total = detect_flags("", merchant, branch)
            rows.append([
                pending_fx["date"], merchant, branch,
                pending_fx["amount"], "", pending_fx["note"],
                category, "1" if is_standing else "0", inst_n, inst_total
            ])
            pending_fx = None

        # בארץ
        m = IL_RE.match(line)
        if m:
            merchant = m.group("merchant").strip()
            branch = m.group("branch").strip()
            date = m.group("date").strip()
            a1 = m.group("a1").replace(",", "")
            a2 = m.group("a2").replace(",", "")
            category = classify_category(merchant, branch)
            is_standing, inst_n, inst_total = detect_flags("", merchant, branch)
            rows.append([date, merchant, branch, a1, a2, "", category,
                         "1" if is_standing else "0", inst_n, inst_total])
            continue

    # אם נשאר pending FX בסוף הקובץ
    if pending_fx:
        merchant = pending_fx["merchant"]
        branch = 'חו"ל'
        category = classify_category(merchant, branch)
        is_standing, inst_n, inst_total = detect_flags("", merchant, branch)
        rows.append([
            pending_fx["date"], merchant, branch,
            pending_fx["amount"], "", pending_fx["note"],
            category, "1" if is_standing else "0", inst_n, inst_total
        ])

    return rows


import csv

def convert_pdf_to_csv(pdf_path: Path, csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    header = ["תאריך","שם בית העסק","ענף/מיקום","סכום","סכום נוסף","הערה",
              "קטגוריה","הוראת_קבע","תשלום_מספר","תשלום_מתוך"]

    lines = iter_transaction_lines_from_pdf(pdf_path)
    rows = parse_pdf_lines_to_rows(lines)

    if not rows:
        raise RuntimeError("No transactions parsed from PDF")

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)

def convert_to_csv(src: Path, dst_csv: Path) -> None:
    ext = src.suffix.lower()
    if ext == ".csv":
        dst_csv.write_bytes(src.read_bytes())
        return

    if ext in (".xlsx", ".xls"):
        import pandas as pd
        df = pd.read_excel(src)
        dst_csv.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(dst_csv, index=False, encoding="utf-8-sig")
        return

    if ext == ".pdf":
        convert_pdf_to_csv(src, dst_csv)
        return

    raise RuntimeError(f"Unsupported file type: {ext} ({src.name})")


from decimal import Decimal

LINE_RE = re.compile(
    r"""^\s*
    (?P<date>\d{2}/\d{2}/\d{2})\s+
    (?P<body>.+?)\s+
    (?P<amount1>\d{1,3}(?:,\d{3})*(?:\.\d{2}))\s+
    (?P<amount2>\d{1,3}(?:,\d{3})*(?:\.\d{2}))
    (?:\s+(?P<note>.+))?
    \s*$""",
    re.X
)
import re
from decimal import Decimal

# שורה טיפוסית: 10/09/25 כל בו דוד שונות 20.00 20.00
LINE_RE = re.compile(
    r"""^\s*
    (?P<date>\d{2}/\d{2}/\d{2})\s+
    (?P<body>.+?)\s+
    (?P<amount1>-?\d{1,3}(?:,\d{3})*(?:\.\d{2}))\s+
    (?P<amount2>-?\d{1,3}(?:,\d{3})*(?:\.\d{2}))
    (?:\s+(?P<note>.+))?
    \s*$""",
    re.X
)

# רשימת ענפים – תוסיף כאן כל מה שמופיע אצלך. חשוב: כולל אלה של 2+ מילים
BRANCHES = [
    "מכולת/סופר",
    "מסעדות/קפה",
    "שונות",
    "דלק",
    "תקשורת",
    "אינטרנט/ארנק",
    "מעדניות",
    "דליק",               # אם מופיע כך אצלך
    "שרות רפואי",
    "שירותי חש תש'",      # זה בדיוק המקרה הבעייתי אצלך
    "רשויות",
]
BRANCHES = sorted(set(BRANCHES), key=len, reverse=True)

SKIP_RE = re.compile(r'(סה\"כ|סה"כ|לתאריך|הודעת החיוב|פירוט נוסף|תאריך עסקה|כרטיס בעסקה)', re.I)

def split_merchant_branch(body: str):
    body = body.strip()
    if body.startswith("לא הוצג "):
        body = body[len("לא הוצג "):].strip()

    # התאמת ענף כסיומת (הכי ארוך קודם)
    for br in BRANCHES:
        if body.endswith(br):
            merchant = body[:-len(br)].strip()
            return merchant, br

    # fallback: אם אין התאמה, נשאיר ענף ריק ולא נפרק מילים
    return body, ""

import re

DATE_RE = re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b")
NUM_RE  = re.compile(r"^-?\d{1,3}(?:,\d{3})*(?:\.\d+)?$")

# ענפים נפוצים אצלך (מהדוגמה שהבאת). אפשר להוסיף בלי לשבור.
CATEGORY_SET = {
    'מכולת/סופר', 'מסעדות/קפה', 'דלק', 'תקשורת', "רשויות", "שרות רפואי",
    "מעדניות", "ביטוח", "תרבות", "שונות"
}

# מקומות נפוצים (רק כדי לא לפצל לשתי מילים). אפשר להרחיב.
CITY_BIGRAMS = {
    "גבעת שמואל", "גבעת ברקת", "סאן פרנסיסקו", "סן פרנסיסקו",
}

def _is_num(tok: str) -> bool:
    tok = tok.replace("₪", "").replace("\u200f", "").strip()
    return bool(NUM_RE.match(tok))
FOREIGN_RE = re.compile(
    r"""
    (?P<amount_ils>\d+\.\d{2})\s+        # סכום בש"ח
    (?P<fee>\d+\.\d{2})?\s*
    (?P<rate>\d+\.\d+)?\s*
    (?P<date>\d{2}/\d{2}/\d{2})\s+
    (?P<amount_fx>\d+\.\d{2})\s*\$\s+
    (?P<merchant>.+?)\s+
    (?P<date2>\d{2}/\d{2}/\d{2})
    """,
    re.VERBOSE
)


def parse_transaction_line(line: str):
    line = (line or "").strip()
    if not line:
        return None

    # דלג על שורות כותרת/סיכומים נפוצות
    if "סך" in line and "בויח" in line:
        return None
    if "ישראכרט" in line or "דף חיוב" in line:
        return None

    # --- 1) נסיון: עסקה בארץ (מהטקסט שלך זה יוצא כמו: סכום סכום ענף שם_בית_עסק תאריך) ---
    # דוגמה:
    # 195.75 195.75 מכולת/סופר עוף והודו ברקת- גבעת 10/10/25
    IL_RE = re.compile(
        r"^(?P<amount>\d[\d,]*\.\d{2})\s+(?P<amount2>\d[\d,]*\.\d{2})\s+"
        r"(?P<branch>[^0-9]+?)\s+(?P<merchant>.+?)\s+(?P<date>\d{2}/\d{2}/\d{2,4})$"
    )

    m = IL_RE.match(line)
    if m:
        merchant = m.group("merchant").strip()
        branch = m.group("branch").strip()
        date = m.group("date").strip()
        amount = m.group("amount").replace(",", "")
        amount2 = m.group("amount2").replace(",", "")

        category = classify_category(merchant, branch)
        is_standing, inst_n, inst_total = detect_flags(
            note="", merchant=merchant, branch=branch
        )

        return [
            date,
            merchant,
            branch,
            amount,
            amount2,
            "",
            category,
            "1" if is_standing else "0",
            inst_n,
            inst_total,
        ]

    # --- 2) נסיון: עסקה בחו"ל (בד"כ שורות עם $/EUR וכו') ---
    # מהדוגמה שלך:
    # 66.97 1.89 3.2540 10/10/25 20.00 $ OPENAI *CHATGPT ... 10/10/25 SAN FRANCISCO
    # פה הכי אמין: לתפוס "סכום_ILS ... תאריך ... סכום_מקורי מטבע ... בית_עסק ... תאריך"
    # ונחזיר רק מה שאתה צריך (תאריך, בית עסק, "חו\"ל", סכום ב-₪)
    FX_RE = re.compile(
        r"^(?P<amount_ils>\d[\d,]*\.\d{2})\s+"
        r"(?P<fee>\d[\d,]*\.\d{2})\s+"
        r"(?P<rate>\d[\d,]*\.\d+)\s+"
        r"(?P<fx_date>\d{2}/\d{2}/\d{2,4})\s+"
        r"(?P<amount_orig>\d[\d,]*\.\d{2})\s*(?P<currency>[$€A-Z]{1,3})\s+"
        r"(?P<merchant>.+?)\s+(?P<post_date>\d{2}/\d{2}/\d{2,4})(?:\s+.*)?$"
    )

    m = FX_RE.match(line)
    if m:
        merchant = m.group("merchant").strip()
        date = m.group("post_date").strip()
        amount_ils = m.group("amount_ils").replace(",", "")

        category = classify_category(merchant, 'חו"ל')
        is_standing, inst_n, inst_total = detect_flags(
            note="FX", merchant=merchant, branch='חו"ל'
        )

        return [
            date,
            merchant,
            'חו"ל',
            amount_ils,
            "",
            "FX",
            category,
            "1" if is_standing else "0",
            inst_n,
            inst_total,
        ]

    return None

def run_isracard(
    month_mm_yy: str | None,
    last4: str | None,
    headless: bool,
    base_dir: Path,
) -> dict:
    raw_dir = base_dir / "_downloads"

    html = fetch_latest_email_html()
    url = extract_link(html)

    pdf = download_file_via_browser(
        url,
        tz=os.environ["ISRACARD_TZ"],
        download_dir=raw_dir,
        last4=last4,
        month_mm_yy=month_mm_yy,
        headless=headless,
    )

    csv_path = base_dir / f"isracard_{month_mm_yy or 'latest'}.csv"
    convert_to_csv(pdf, csv_path)

    return {
        "pdf": pdf,
        "csv": csv_path,
        "count": sum(1 for _ in open(csv_path, encoding="utf-8-sig")) - 1,
    }


import argparse

def main():
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", help="mm/yy למשל 11/25", default=os.getenv("ISRACARD_MONTH"))
    ap.add_argument("--last4", default=os.getenv("ISRACARD_LAST4","0135"))
    args = ap.parse_args()
    # ...
    downloaded = download_file_via_browser(url, tz, raw_dir, last4=args.last4, month_mm_yy=args.month)
    # ...
    print(str(csv_path))   # חשוב: להדפיס רק את הנתיב לשימוש באורקסטרטור




def main():
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", help="mm/yy למשל 11/25", default=os.getenv("ISRACARD_MONTH"))
    ap.add_argument("--last4", default=os.getenv("ISRACARD_LAST4","0135"))
    args = ap.parse_args()
    tz = os.environ["ISRACARD_TZ"].strip()

    base = Path("isracart")
    raw_dir = base / "_downloads"

    html = fetch_latest_email_html()
    url = extract_link(html)

    downloaded = download_file_via_browser(url, tz, raw_dir, last4=args.last4, month_mm_yy=args.month)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = base / f"isracard_{ts}.csv"
    convert_to_csv(downloaded, csv_path)

    print(str(csv_path))   # חשוב: להדפיס רק את הנתיב לשימוש באורקסטרטור


if __name__ == "__main__":
    main()
