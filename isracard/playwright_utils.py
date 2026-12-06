# isracard/playwright_utils.py
from playwright.sync_api import TimeoutError as PWTimeoutError
from pathlib import Path


def debug_frames(page, out_dir: Path, tag: str):
    out_dir.mkdir(parents=True, exist_ok=True)

    page.screenshot(path=str(out_dir / f"{tag}.png"), full_page=True)
    (out_dir / f"{tag}.html").write_text(page.content(), encoding="utf-8")

    lines = []
    for i, f in enumerate(page.frames):
        lines.append(f"{i}: name={f.name!r} url={f.url}")

    (out_dir / f"{tag}_frames.txt").write_text(
        "\n".join(lines), encoding="utf-8"
    )

def debug_dump(page, out_dir: Path, tag: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(out_dir / f"{tag}.png"), full_page=True)
    (out_dir / f"{tag}.html").write_text(page.content(), encoding="utf-8", errors="ignore")

    lines = []
    try:
        for i, fr in enumerate(page.frames):
            lines.append(f"{i}: name={fr.name!r} url={fr.url}")
    except Exception as e:
        lines.append(f"frames_error: {e}")
    (out_dir / f"{tag}_frames.txt").write_text("\n".join(lines), encoding="utf-8", errors="ignore")

def robust_goto(page, url: str, attempts: int = 3) -> None:
    last_err = None
    for _ in range(attempts):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=90_000)
            return
        except PWTimeoutError as e:
            last_err = e
            try:
                page.goto(url, wait_until="commit", timeout=120_000)
                page.wait_for_timeout(2000)
                return
            except PWTimeoutError as e2:
                last_err = e2
                page.wait_for_timeout(2000)
    raise last_err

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
