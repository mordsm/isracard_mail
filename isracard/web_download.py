# isracard/web_download.py
from __future__ import annotations
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeoutError
from .playwright_utils import robust_goto,locate_anywhere
from .playwright_utils import debug_frames
from urllib.parse import urlparse, urlunparse
from .playwright_utils import debug_dump  # נוסיף עוד רגע
# ... (שים פה את locate_anywhere/robust_goto/pick_card_and_month_and_show/capture_pdf_after_click/assert_real_pdf)
def swap_host(url: str, new_host: str) -> str:
            u = urlparse(url)
            return urlunparse((u.scheme, new_host, u.path, u.params, u.query, u.fragment))

 
def page_message(page) -> str:
    msg = locate_anywhere(page, "#message")
    if not msg:
        return ""
    try:
        return (msg.inner_text(timeout=1000) or "").strip()
    except Exception:
        return ""


def pick_card_and_month_and_show(page, download_dir: Path, last4="0135", month_mm_yy=None):
    download_dir.mkdir(parents=True, exist_ok=True)

    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(500)

    cards = locate_anywhere(page, "select#cards") or locate_anywhere(page, "select[name='selectedCard']")
    dates = locate_anywhere(page, "select#dates") or locate_anywhere(page, "select[name='selectedDate']")
    btn   = locate_anywhere(page, 'img[alt="הצג דפי חיוב"]')

    if not cards or not dates or not btn:
        debug_frames(page, download_dir, "debug_missing_cards_dates_btn")
        msg = page_message(page)
        suffix = f" Page message: {msg}" if msg else ""
        raise RuntimeError(f"Missing cards/dates/show button.{suffix} See debug_missing_cards_dates_btn.*")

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


def download_statement_pdf(
    *,
    url: str,
    tz: str,
    download_dir: Path,
    last4: str,
    month_mm_yy: str | None,
    headless: bool = True,
) -> Path:
    

    download_dir.mkdir(parents=True, exist_ok=True)
    debug_dir = download_dir / "_debug"
    debug_dir.mkdir(parents=True, exist_ok=True)

    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/122.0.0.0 Safari/537.36")

   
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)  # אל תסמוך על arg headless בשלב הזה

        context = browser.new_context(
            accept_downloads=True,
            ignore_https_errors=True,
            user_agent=UA,
        )

        page = context.new_page()
        robust_goto(page, url, attempts=3)
        page.wait_for_timeout(800)

        

       

        try_url = url
        robust_goto(page, try_url, attempts=1)

        if "you have been blocked" in page.content().lower():
            alt = swap_host(url, "service.isracard.co.il")
            robust_goto(page, alt, attempts=1)






        html = page.content().lower()
        if "you have been blocked" in html or "cloudflare" in html:
            download_dir.mkdir(parents=True, exist_ok=True)
            (download_dir / "debug_blocked.html").write_text(page.content(), encoding="utf-8")
            page.screenshot(path=str(download_dir / "debug_blocked.png"), full_page=True)
            raise RuntimeError("Cloudflare block detected. See debug_blocked.*")

       

        


        t_id = locate_anywhere(page, "#idNumber") or locate_anywhere(page, "input[name='idNumber']")
        if not t_id:
           
            

            debug_dump(page, debug_dir, "no_idNumber")
            raise RuntimeError("Did not find id field (#idNumber). See _debug/no_idNumber.*")

            #raise RuntimeError("Did not find id field (#idNumber or input[name='idNumber']). See debug dump.")

        t_id.fill(tz)

        t_login = locate_anywhere(page, 'a[role="button"][aria-label="כניסה"]')
        if not t_login:
            raise RuntimeError("Did not find login button")
        try:
            with page.expect_navigation(wait_until="domcontentloaded", timeout=10000):
                t_login.click(force=True)
        except Exception:
            t_login.click(force=True)

        page.wait_for_timeout(1200)

        login_msg = page_message(page)
        still_on_login = bool(locate_anywhere(page, "#idNumber") or locate_anywhere(page, "input[name='idNumber']"))
        if still_on_login and login_msg:
            debug_frames(page, download_dir, "debug_login_failed")
            raise RuntimeError(
                "Isracard login did not reach the statement selection page. "
                f"Page message: {login_msg}. "
                "Check ISRACARD_TZ, that this ID is registered for email statements, "
                "and that the email statement link is still valid. See debug_login_failed.*"
            )

        page2 = pick_card_and_month_and_show(
            page, download_dir=download_dir, last4=last4, month_mm_yy=month_mm_yy
        )
        page = page2

        btn = locate_anywhere(page, 'img[alt="הצג דפי חיוב"]')
        if not btn:
            raise RuntimeError("Did not find 'הצג דפי חיוב' button")

        pdf_path = capture_pdf_after_click(page, download_dir, btn, timeout_ms=90000)
        assert_real_pdf(pdf_path)

        browser.close()
        return pdf_path
