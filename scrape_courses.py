# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "playwright>=1.44",
# ]
# ///
"""
Scrape Banner class-search results (sectionResultsCollection) into CSV.

You sign in and navigate to the results table yourself. The script only:
  - opens a browser (keeps your login in .browser-profile)
  - waits until you are on the results page
  - sets page size to 50, scrapes lecture rows, walks pagination, and merges into the output CSV by CRN

Run:
  ./run.sh
  ./run.sh -o fall_2026.csv
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import BrowserContext, Frame, Page, sync_playwright

SCRIPT_DIR = Path(__file__).resolve().parent
RESULTS_COURSES = SCRIPT_DIR / "results" / "courses"
DEFAULT_OUTPUT_CSV = RESULTS_COURSES / "courses.csv"
BROWSERS_DIR = SCRIPT_DIR / ".playwright-browsers"
if BROWSERS_DIR.is_dir():
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(BROWSERS_DIR))

DEFAULT_URL = "https://ssbprod.utsa.edu/StudentRegistrationSsb/ssb/registration"

CSV_HEADER = [
    "Students",
    "CRN",
    "Professor",
    "Subject",
    "Days",
    "Times",
    "Enrollment",
    "Level",
    "Priority",
    "Mode",
    "Contact/Speaker",
    "Email",
    "Dept.",
    "Relevant Info",
    "Date",
]

DAY_FIELDS = [
    ("sunday", "U"),
    ("monday", "M"),
    ("tuesday", "T"),
    ("wednesday", "W"),
    ("thursday", "H"),
    ("friday", "F"),
    ("saturday", "S"),
]

SECTIONS_JS = """
() => {
  const c = window.sectionResultsCollection;
  if (!c || !c.models) return [];
  return c.models.map(m => m.attributes || m);
}
"""


def level_from_course_number(course_number: str) -> str:
    return {
        "1": "Freshman",
        "2": "Sophomore",
        "3": "Junior",
        "4": "Senior",
    }.get((course_number or "")[:1], "")


def banner_time(raw: Any) -> str:
    if raw in (None, ""):
        return ""
    s = str(raw).strip()
    digits = re.sub(r"\D", "", s)
    if len(digits) < 3:
        return s
    digits = digits.zfill(4)[-4:]
    hour = int(digits[:2])
    minute = int(digits[2:])
    suffix = "AM" if hour < 12 else "PM"
    display_hour = hour % 12 or 12
    return f"{display_hour}:{minute:02d} {suffix}"


def row_from_section(a: dict[str, Any]) -> list[str]:
    faculty = a.get("faculty") or []
    prof = ""
    email = ""
    if faculty:
        prof = faculty[0].get("displayName") or ""
        raw_email = faculty[0].get("emailAddress")
        email = str(raw_email).lower() if raw_email else ""

    meetings = a.get("meetingsFaculty") or []
    meeting_time = (meetings[0] or {}).get("meetingTime") if meetings else None
    if meeting_time:
        days = "".join(letter for field, letter in DAY_FIELDS if meeting_time.get(field))
        begin = banner_time(meeting_time.get("beginTime"))
        end = banner_time(meeting_time.get("endTime"))
        times = f"{begin} - {end}" if begin or end else ""
    else:
        days = ""
        times = ""

    return [
        "",
        str(a.get("courseReferenceNumber", "")),
        prof,
        a.get("courseTitle") or "",
        days,
        times,
        str(a.get("enrollment", "")),
        level_from_course_number(str(a.get("courseNumber", ""))),
        "",
        a.get("instructionalMethodDescription") or "",
        "",
        email,
        a.get("subjectDescription") or "",
        "",
        "",
    ]


def results_frame(page: Page) -> Frame | Page:
    for frame in page.frames:
        try:
            has = frame.evaluate(
                "() => !!(window.sectionResultsCollection && sectionResultsCollection.models && sectionResultsCollection.models.length)"
            )
            if has:
                return frame
        except Exception:
            pass
    return page


def current_sections(page: Page) -> list[dict[str, Any]]:
    target = results_frame(page)
    try:
        return target.evaluate(SECTIONS_JS)
    except Exception:
        return []


def has_sections(page: Page) -> bool:
    try:
        return len(current_sections(page)) > 0
    except Exception:
        return False


def find_results_page(context: BrowserContext, fallback: Page) -> Page | None:
    for page in context.pages:
        try:
            if has_sections(page):
                return page
        except Exception:
            pass
    return fallback if has_sections(fallback) else None


def wait_until_results(context: BrowserContext, page: Page, timeout_sec: int = 1800) -> Page:
    message = (
        "In the browser: sign in, run your search, and open the class results table.\n"
        "Optional: set rows-per-page to 50 at the bottom (the script will try this too).\n"
        "Press Enter here when the results table is visible."
    )
    print(f"\n{message}", file=sys.stderr)
    proceed = threading.Event()

    def wait_for_enter() -> None:
        try:
            input()
            proceed.set()
        except EOFError:
            pass

    if sys.stdin.isatty():
        threading.Thread(target=wait_for_enter, daemon=True).start()
    else:
        print("Waiting for results to appear in the browser…", file=sys.stderr)

    deadline = time.monotonic() + timeout_sec
    last_log = 0.0
    while time.monotonic() < deadline:
        if proceed.is_set():
            found = find_results_page(context, page)
            if found:
                print("Continuing…", file=sys.stderr)
                return found
            print("No results detected yet — stay on the results table and try again.", file=sys.stderr)
            proceed.clear()
            if sys.stdin.isatty():
                print("Press Enter when the results table is visible.", file=sys.stderr)
                threading.Thread(target=wait_for_enter, daemon=True).start()

        found = find_results_page(context, page)
        if found:
            print("Continuing (results detected)…", file=sys.stderr)
            return found

        now = time.monotonic()
        if now - last_log >= 15:
            try:
                urls = ", ".join(p.url for p in context.pages)
            except Exception:
                urls = "(browser closed)"
            print(f"  Still waiting… {urls}", file=sys.stderr)
            last_log = now

        for p in context.pages:
            try:
                p.wait_for_timeout(1500)
                break
            except Exception:
                pass
        else:
            raise SystemExit("Browser was closed before results were found.")

    raise TimeoutError(f"Timed out after {timeout_sec}s — open the results table and re-run.")


def set_page_size_50(page: Page) -> None:
    target = results_frame(page)
    changed = target.evaluate(
        """
        () => {
          for (const select of document.querySelectorAll('select')) {
            const opts = [...select.options].map(o => o.textContent.trim());
            if (opts.includes('50')) {
              select.value = [...select.options].find(o => o.textContent.trim() === '50').value;
              select.dispatchEvent(new Event('change', { bubbles: true }));
              return true;
            }
          }
          return false;
        }
        """
    )
    page.wait_for_timeout(1000)
    if not changed:
        print("Could not set page size to 50 — set it manually at the bottom of the table.", file=sys.stderr)


def next_page(page: Page) -> bool:
    target = results_frame(page)
    crns_js = "() => JSON.stringify((window.sectionResultsCollection?.models || []).map(m => m.attributes?.courseReferenceNumber))"
    before = target.evaluate(crns_js)
    candidates = [
        page.get_by_role("button", name=re.compile(r"next", re.I)),
        page.get_by_role("link", name=re.compile(r"next", re.I)),
        page.locator(".pagination-next:not(.disabled), .next:not(.disabled), [aria-label*='Next' i]:not([disabled])"),
    ]
    for locator in candidates:
        try:
            if locator.first.is_visible(timeout=1500) and locator.first.is_enabled(timeout=1500):
                locator.first.click()
                page.wait_for_timeout(1500)
                after = target.evaluate(crns_js)
                return after != before
        except Exception:
            pass
    return False


def scrape_all_pages(page: Page) -> list[list[str]]:
    set_page_size_50(page)
    rows: list[list[str]] = []
    seen_crns: set[str] = set()
    page_num = 1

    while True:
        sections = current_sections(page)
        added = 0
        for section in sections:
            if section.get("scheduleTypeDescription") != "Lecture":
                continue
            crn = str(section.get("courseReferenceNumber", ""))
            if crn and crn in seen_crns:
                continue
            seen_crns.add(crn)
            rows.append(row_from_section(section))
            added += 1
        print(f"Page {page_num}: {added} lecture rows ({len(rows)} total)", file=sys.stderr)
        page_num += 1
        if not next_page(page):
            break
    return rows


def launch_browser(playwright: Any, profile: str, headless: bool):
    if BROWSERS_DIR.is_dir():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(BROWSERS_DIR)

    last_exc: Exception | None = None
    for attempt in (profile, f"{profile}-run"):
        try:
            return playwright.chromium.launch_persistent_context(
                attempt,
                headless=headless,
                args=["--disable-session-crashed-bubble"],
            )
        except Exception as exc:
            last_exc = exc
            msg = str(exc).lower()
            if "already in use" in msg or "existing browser" in msg:
                print(
                    f"Profile {attempt!r} is locked — close the scraper browser window, then retry.",
                    file=sys.stderr,
                )
                continue
            raise
    raise RuntimeError(
        f"Could not open browser profile {profile!r}. Close any window from a previous run, then retry."
    ) from last_exc


def read_existing_rows(path: Path) -> list[list[str]]:
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    if not rows:
        return []
    if rows[0] == CSV_HEADER:
        return rows[1:]
    return rows


def merge_rows(existing: list[list[str]], new: list[list[str]]) -> list[list[str]]:
    """Merge by CRN; rows from this run replace existing rows with the same CRN."""
    crn_idx = CSV_HEADER.index("CRN")
    by_crn: dict[str, list[str]] = {}
    order: list[str] = []

    for row in existing + new:
        if len(row) <= crn_idx:
            continue
        crn = row[crn_idx].strip()
        if not crn:
            continue
        if crn not in by_crn:
            order.append(crn)
        by_crn[crn] = row

    return [by_crn[crn] for crn in order]


def resolve_course_output(path: str | Path) -> Path:
    p = Path(path)
    if p.is_absolute():
        return p
    if p.parent == Path("."):
        return RESULTS_COURSES / p.name
    return p


def write_csv(path: Path, new_rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = read_existing_rows(path)
    merged = merge_rows(existing, new_rows)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_HEADER)
        writer.writerows(merged)

    crn_idx = CSV_HEADER.index("CRN")
    existing_crns = {r[crn_idx].strip() for r in existing if len(r) > crn_idx and r[crn_idx].strip()}
    new_crns = {r[crn_idx].strip() for r in new_rows if len(r) > crn_idx and r[crn_idx].strip()}
    added = len(new_crns - existing_crns)
    updated = len(new_crns & existing_crns)
    print(
        f"Wrote {path}: {len(merged)} rows total "
        f"({added} new, {updated} updated, {len(new_rows)} scraped this run)",
        file=sys.stderr,
    )


def dismiss_cookie_banner(page: Page) -> None:
    for label in ("accept all", "accept", "i agree", "agree"):
        try:
            btn = page.get_by_role("button", name=re.compile(label, re.I))
            if btn.first.is_visible(timeout=800):
                btn.first.click()
                page.wait_for_timeout(500)
                return
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scrape Banner class-search results to CSV (you navigate; script scrapes pages)."
    )
    parser.add_argument(
        "--url",
        default=DEFAULT_URL,
        help="Starting URL (login portal); default UTSA registration",
    )
    parser.add_argument(
        "-o",
        "--output",
        "--out",
        dest="output",
        default=str(DEFAULT_OUTPUT_CSV),
        metavar="FILE",
        help=f"Output CSV path; merges by CRN (default: {DEFAULT_OUTPUT_CSV.relative_to(SCRIPT_DIR)})",
    )
    parser.add_argument("--profile", default=".browser-profile", help="Persistent browser profile directory")
    parser.add_argument("--timeout", type=int, default=1800, help="Seconds to wait for you to reach results")
    args = parser.parse_args()

    with sync_playwright() as p:
        context = launch_browser(p, args.profile, headless=False)
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(args.url, wait_until="domcontentloaded")
        dismiss_cookie_banner(page)

        results_page = wait_until_results(context, page, timeout_sec=args.timeout)
        rows = scrape_all_pages(results_page)
        context.close()

    write_csv(resolve_course_output(args.output), rows)


if __name__ == "__main__":
    main()
