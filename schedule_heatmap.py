# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "matplotlib>=3.8",
#   "numpy>=1.26",
# ]
# ///
"""
Build a schedule heatmap (day × time) of class occurrences from a courses CSV.

Expects the scraper CSV columns Days and Times (e.g. MWF, 11:00 AM - 11:50 AM).

Run:
  uv run schedule_heatmap.py results/courses/courses.csv
  uv run schedule_heatmap.py results/courses/courses.csv -o my_schedule.png
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

DAY_LETTERS = {
    "U": 0,  # Sunday (Banner)
    "M": 1,
    "T": 2,
    "W": 3,
    "H": 4,  # Thursday (UTSA Banner)
    "F": 5,
    "S": 6,
}

DAY_LABELS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]

SCRIPT_DIR = Path(__file__).resolve().parent
RESULTS_HEATMAPS = SCRIPT_DIR / "results" / "heatmaps"

TIME_RE = re.compile(
    r"^\s*(\d{1,2}):(\d{2})\s*(AM|PM)\s*-\s*(\d{1,2}):(\d{2})\s*(AM|PM)\s*$",
    re.IGNORECASE,
)


def parse_clock(hour: int, minute: int, meridiem: str) -> int:
    """Minutes from midnight."""
    meridiem = meridiem.upper()
    if meridiem == "AM":
        if hour == 12:
            hour = 0
    else:
        if hour != 12:
            hour += 12
    return hour * 60 + minute


def parse_time_range(text: str) -> tuple[int, int] | None:
    match = TIME_RE.match(text.strip())
    if not match:
        return None
    h1, m1, ap1, h2, m2, ap2 = match.groups()
    start = parse_clock(int(h1), int(m1), ap1)
    end = parse_clock(int(h2), int(m2), ap2)
    if end <= start:
        return None
    return start, end


def parse_days(text: str) -> list[int]:
    days: list[int] = []
    for ch in text.strip().upper():
        if ch in DAY_LETTERS and DAY_LETTERS[ch] not in days:
            days.append(DAY_LETTERS[ch])
    return days


def load_occurrences(
    csv_path: Path,
    *,
    slot_minutes: int,
    day_start: int,
    day_end: int,
) -> tuple[np.ndarray, list[str], list[str], int]:
    """
    Returns (grid, day_labels, time_labels, skipped_rows).
    grid shape: (n_days, n_slots) with class-count per slot.
    """
    rows: list[tuple[list[int], int, int]] = []
    skipped = 0

    with csv_path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise SystemExit(f"No header row in {csv_path}")
        for col in ("Days", "Times"):
            if col not in reader.fieldnames:
                raise SystemExit(f"CSV missing required column {col!r}")

        for row in reader:
            days = parse_days(row.get("Days", "") or "")
            times = parse_time_range(row.get("Times", "") or "")
            if not days or times is None:
                skipped += 1
                continue
            start, end = times
            rows.append((days, start, end))

    if not rows:
        raise SystemExit("No schedulable rows found (check Days/Times columns).")

    earliest = min(start for _, start, _ in rows)
    latest = max(end for _, _, end in rows)
    grid_start = (earliest // slot_minutes) * slot_minutes
    grid_end = ((latest + slot_minutes - 1) // slot_minutes) * slot_minutes
    n_slots = (grid_end - grid_start) // slot_minutes
    n_days = day_end - day_start + 1

    grid = np.zeros((n_days, n_slots), dtype=int)

    for days, start, end in rows:
        for day_idx in days:
            if day_idx < day_start or day_idx > day_end:
                continue
            row = day_idx - day_start
            slot_start = max(0, (start - grid_start) // slot_minutes)
            slot_end = min(n_slots, (end - grid_start + slot_minutes - 1) // slot_minutes)
            for s in range(slot_start, slot_end):
                slot_begin = grid_start + s * slot_minutes
                slot_finish = slot_begin + slot_minutes
                if slot_begin < end and slot_finish > start:
                    grid[row, s] += 1

    time_labels = []
    for i in range(n_slots):
        minutes = grid_start + i * slot_minutes
        t = time(hour=minutes // 60, minute=minutes % 60)
        time_labels.append(t.strftime("%I:%M %p").lstrip("0"))

    day_labels = [DAY_LABELS[i] for i in range(day_start, day_end + 1)]
    return grid, day_labels, time_labels, skipped


def plot_heatmap(
    grid: np.ndarray,
    day_labels: list[str],
    time_labels: list[str],
    *,
    title: str,
    output: Path | None,
    show: bool,
) -> None:
    fig, ax = plt.subplots(figsize=(max(10, len(time_labels) * 0.35), 5))
    vmax = max(1, int(grid.max()))
    im = ax.imshow(grid, aspect="auto", cmap="YlOrRd", vmin=0, vmax=vmax, origin="upper")

    ax.set_xticks(range(len(time_labels)))
    step = max(1, len(time_labels) // 20)
    ax.set_xticklabels(
        [lbl if i % step == 0 else "" for i, lbl in enumerate(time_labels)],
        rotation=45,
        ha="right",
        fontsize=8,
    )
    ax.set_yticks(range(len(day_labels)))
    ax.set_yticklabels(day_labels)
    ax.set_xlabel("Time")
    ax.set_ylabel("Day")
    ax.set_title(title)

    cbar = fig.colorbar(im, ax=ax, shrink=0.8)
    cbar.set_label("Concurrent classes")

    for row in range(grid.shape[0]):
        for col in range(grid.shape[1]):
            count = grid[row, col]
            if count > 0:
                color = "white" if count > vmax * 0.55 else "black"
                ax.text(col, row, str(count), ha="center", va="center", fontsize=7, color=color)

    fig.tight_layout()
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output, dpi=150, bbox_inches="tight")
        print(f"Wrote {output}", file=sys.stderr)
    if show:
        plt.show()
    elif not output:
        plt.show()
    plt.close(fig)


def resolve_heatmap_output(path: Path | None, csv_stem: str) -> Path | None:
    if path is None:
        return RESULTS_HEATMAPS / f"{csv_stem}_heatmap.png"
    if path.is_absolute():
        return path
    if path.parent == Path("."):
        return RESULTS_HEATMAPS / path.name
    return path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a day×time heatmap of class occurrences from a courses CSV.",
    )
    parser.add_argument("csv_file", type=Path, help="Courses CSV (Days and Times columns)")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="PNG output path (default: results/heatmaps/<csv_stem>_heatmap.png)",
    )
    parser.add_argument(
        "--slot-minutes",
        type=int,
        default=30,
        choices=(15, 30, 60),
        help="Time bucket size in minutes (default: 30)",
    )
    parser.add_argument(
        "--weekdays-only",
        action="store_true",
        help="Omit Sunday and Saturday from the heatmap",
    )
    parser.add_argument("--show", action="store_true", help="Open interactive plot window")
    args = parser.parse_args()

    csv_path = args.csv_file.resolve()
    if not csv_path.is_file():
        raise SystemExit(f"File not found: {csv_path}")

    day_start, day_end = (1, 5) if args.weekdays_only else (0, 6)
    grid, day_labels, time_labels, skipped = load_occurrences(
        csv_path,
        slot_minutes=args.slot_minutes,
        day_start=day_start,
        day_end=day_end,
    )

    if skipped:
        print(f"Skipped {skipped} row(s) with missing or unparseable Days/Times.", file=sys.stderr)

    output = None if args.show and args.output is None else resolve_heatmap_output(args.output, csv_path.stem)

    title = f"Class schedule — {csv_path.name}"
    plot_heatmap(
        grid,
        day_labels,
        time_labels,
        title=title,
        output=output,
        show=args.show,
    )


if __name__ == "__main__":
    main()
