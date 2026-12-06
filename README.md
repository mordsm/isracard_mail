# Isracard Mail

Isracard Mail is a local automation tool for turning an Isracard monthly statement email into a usable CSV file.

The project does this flow:

1. Connects to an email inbox through IMAP.
2. Finds the latest matching Isracard statement email.
3. Extracts the statement download link from the email body.
4. Opens the Isracard statement page with Playwright.
5. Enters the Israeli ID number, selects the requested card and month, and downloads the statement PDF.
6. Parses the PDF into transaction rows.
7. Writes a UTF-8 CSV with categories and extra flags such as standing order and installment details.

The goal is to make credit-card statements usable by other local tools without manually opening email, logging into Isracard, downloading the PDF, and cleaning the data each month.

## Current Package Layout

The active code lives in `isracard/`.

Important files:

- `isracard/cli.py`: command-line entry point.
- `isracard/pipeline.py`: orchestrates the full email -> browser -> PDF -> CSV flow.
- `isracard/config.py`: reads environment variables into config.
- `isracard/email_fetch.py`: IMAP search and email link extraction.
- `isracard/web_download.py`: Playwright browser automation for Isracard.
- `isracard/pdf_parse.py`: parses Isracard PDF text into transactions.
- `isracard/convert.py`: writes PDF/CSV/XLS/XLSX input to CSV output.
- `isracard/categorize.py`: simple merchant/category and flag rules.
- `isracard/types.py`: dataclasses for config, transactions, and pipeline results.

Older folders such as `isracard_mail_old/`, run folders such as `run1/`, and output folders such as `isracart/` are not the active implementation path.

## Install

This project uses Python 3.10+.

With `uv`:

```powershell
uv sync
```

Install Playwright's browser runtime:

```powershell
uv run playwright install chromium
```

If you are using an already-created virtual environment instead of `uv`, install dependencies from `pyproject.toml` and then run:

```powershell
python -m playwright install chromium
```

## Configuration

Create a `.env` file for local secrets and statement filters. Do not commit real credentials.

Example:

```env
IMAP_HOST=imap.example.com
IMAP_USER=your_email@example.com
IMAP_PASS=your_app_password

MAIL_SUBJECT_CONTAINS=ישראכרט
MAIL_FROM_CONTAINS=isracard
MAIL_BODY_MUST_CONTAIN=להורדת קובץ פירוט החיובים

ISRACARD_TZ=123456789
ISRACARD_MONTH=11/25
ISRACARD_LAST4=0135

HEADLESS=1
```

Environment variables:

- `IMAP_HOST`: IMAP SSL host.
- `IMAP_USER`: mailbox user.
- `IMAP_PASS`: mailbox password or app password.
- `MAIL_SUBJECT_CONTAINS`: optional subject filter.
- `MAIL_FROM_CONTAINS`: optional sender filter.
- `MAIL_BODY_MUST_CONTAIN`: optional body text filter.
- `ISRACARD_TZ`: Israeli ID number used on the statement page.
- `ISRACARD_MONTH`: optional default month, usually `MM/YY`.
- `ISRACARD_LAST4`: last 4 digits of the card to select.
- `HEADLESS`: `1` for headless browser, `0`/`false` for visible browser.

## Run

From the project root:

```powershell
uv run python -m isracard.cli --month 11/25 --last4 0135 --base-dir isracart
```

Without `uv`:

```powershell
python -m isracard.cli --month 11/25 --last4 0135 --base-dir isracart
```

Arguments:

- `--month`: statement month to choose. If omitted, the code uses `ISRACARD_MONTH`. If that is also empty, it chooses the default previous-month option from the site.
- `--last4`: last 4 digits of the card. If omitted, the code uses `ISRACARD_LAST4`.
- `--base-dir`: output/debug base folder. Default is `isracart`.
- `--json`: print a JSON result instead of only the CSV path.

Example JSON run:

```powershell
uv run python -m isracard.cli --month 11/25 --last4 0135 --json
```

## Output

The pipeline creates folders under `--base-dir`.

Typical structure:

```text
isracart/
  _run/
    DATE-...pdf
    _debug/
  _out/
    isracard_YYYYMMDD_HHMMSS.csv
```

The CLI normally prints only the CSV path so another local orchestrator can consume it easily. With `--json`, it prints:

```json
{
  "pdf_path": "...",
  "csv_path": "...",
  "rows": 42,
  "month": "11/25",
  "last4": "0135"
}
```

## CSV Columns

The generated CSV is written with `utf-8-sig` encoding for better spreadsheet compatibility.

Columns include:

- transaction date
- merchant name
- branch/location
- amount
- additional amount, when present
- note
- category
- standing-order flag
- installment number
- installment total

Category and flag detection is rule-based in `isracard/categorize.py`. It is intentionally simple and can be extended by adding merchant patterns.

## How The Pipeline Works

`isracard.pipeline.run()` is the main orchestration function.

It:

1. Loads filters and credentials from `IsracardConfig`.
2. Calls `fetch_latest_email_html()` to scan the latest inbox messages.
3. Calls `extract_link()` to find the Isracard statement link.
4. Calls `download_statement_pdf()` to automate the Isracard page and save a PDF.
5. Calls `convert_to_csv()` to parse or convert the downloaded file into CSV.
6. Returns `PipelineResult` with paths, row count, month, and card suffix.

## Debugging

The browser automation writes debug files when it cannot find expected elements or detects a block.

Look under:

```text
<base-dir>/_run/_debug/
```

Common debug files:

- `no_idNumber.html`
- `no_idNumber.png`
- `no_idNumber_frames.txt`
- `debug_missing_cards_dates_btn.html`
- `debug_missing_cards_dates_btn.png`
- `debug_blocked.html`
- `debug_blocked.png`

Common issues:

- Cloudflare or access block: try `HEADLESS=0`, inspect the browser/debug screenshot, or run from a different network.
- No ID field found: the email link may be expired, blocked, or no longer the expected Isracard flow.
- Month not found: check the month format and what appears in the site's date dropdown.
- No transactions parsed: inspect the downloaded PDF and parser debug output; the statement format may have changed.

## Notes For Maintainers

- The active source package is named `isracard`, while `pyproject.toml` still uses the project name `isracard_mail`.
- The reliable development command is `python -m isracard.cli`.
- The downloader currently launches Chromium with `headless=False` inside `web_download.py`, even though config has a `headless` field. Treat that as a current implementation detail when documenting or debugging runs.
- Do not commit `.env`, downloaded statements, generated CSVs, or debug pages/screenshots. They can contain private financial data.
