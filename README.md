# Course scraper

Tools for exporting UTSA Banner class-search results to CSV and visualizing when in-person classes overlap across the week.

The scraper automates what [`original.js`](original.js) did manually in the browser console: read `sectionResultsCollection`, keep lecture sections, and write rows you can analyze or plot.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (runs Python 3.11+ and installs script dependencies automatically)
- macOS/Linux (tested on macOS; Playwright installs Chromium on first run)

## Quick start

From the repo root:

```bash
# 1. Scrape (opens a browser; you sign in and run your search)
./run.sh

# 2. Heatmap from a saved CSV
uv run schedule_heatmap.py results/courses/fall26_ndrb_courses.csv
```

On first run, `run.sh` installs Playwright Chromium into `.playwright-browsers/` if needed.

## Workflow

### 1. Scrape courses to CSV

```bash
./run.sh
./run.sh -o fall26_ndrb_courses.csv
```

**You handle navigation.** The script:

1. Opens Chromium with a persistent profile (`.browser-profile/`) so login survives between runs
2. Waits until the Banner **class results** table is visible (press Enter in the terminal when prompted, or keep working in the browser until it detects results)
3. Sets page size to **50**, scrapes **Lecture** rows from `sectionResultsCollection`, walks pagination, and merges into the output CSV by **CRN**

| Flag | Description |
|------|-------------|
| `-o`, `--output`, `--out` | Output CSV (default: `results/courses/courses.csv`) |
| `--url` | Registration entry URL (default: UTSA SSB) |
| `--profile` | Browser profile directory (default: `.browser-profile`) |
| `--timeout` | Seconds to wait for results (default: 1800) |

**Output path rules**

- Default and bare filenames (`-o fall26.csv`) → `results/courses/`
- Paths with directories (`-o archive/fall26.csv`) → relative to your current working directory
- Absolute paths → used as-is

Re-running the scraper **merges** by CRN: new CRNs are appended, existing CRNs are updated.

### 2. Schedule heatmap

```bash
uv run schedule_heatmap.py results/courses/fall26_ndrb_courses.csv
uv run schedule_heatmap.py results/courses/fall26_ndrb_courses.csv -o busy_week.png
uv run schedule_heatmap.py results/courses/fall26_ndrb_courses.csv --weekdays-only --slot-minutes 15
uv run schedule_heatmap.py results/courses/fall26_ndrb_courses.csv --show
```

Builds a **day × time** heatmap: each cell shows how many classes overlap that 30-minute slot (configurable). Darker cells mean more concurrent classes.

| Flag | Description |
|------|-------------|
| `-o`, `--output` | PNG path (default: `results/heatmaps/<csv_stem>_heatmap.png`) |
| `--slot-minutes` | `15`, `30`, or `60` (default: 30) |
| `--weekdays-only` | Mon–Fri only (drops Sun/Sat) |
| `--show` | Open an interactive plot window instead of only saving PNG |

Rows without parseable `Days` / `Times` are skipped (e.g. “Online only, no set time”). The heatmap only reflects scheduled meeting times.

**Output path rules** match the scraper: bare `-o` filenames go under `results/heatmaps/`; other relative or absolute paths behave the same way.

## Project layout

```
course_scraper/
├── run.sh                 # Scraper entrypoint (uv + Playwright)
├── scrape_courses.py      # Banner → CSV
├── schedule_heatmap.py    # CSV → PNG heatmap
├── original.js            # Legacy console snippet (reference)
├── results/
│   ├── courses/           # CSV output (.gitkeep tracked; data gitignored)
│   └── heatmaps/          # PNG output (.gitkeep tracked; images gitignored)
├── .browser-profile/      # Login session (gitignored)
└── .playwright-browsers/  # Local Chromium install (gitignored)
```

Generated CSVs and PNGs under `results/` are not committed; `.gitkeep` files keep the folders in git.

## CSV format

Header written by the scraper:

`Students`, `CRN`, `Professor`, `Subject`, `Days`, `Times`, `Enrollment`, `Level`, `Priority`, `Mode`, `Contact/Speaker`, `Email`, `Dept.`, `Relevant Info`, `Date`

**Days** use Banner letters: `M`, `T`, `W`, `H` (Thursday at UTSA), `F`, `S`, `U` (Sunday), combined like `MWF` or `TH`.

**Times** look like `11:00 AM - 11:50 AM`.

## Running without `run.sh`

Both Python scripts use [PEP 723](https://docs.astral.sh/uv/guides/scripts/#declaring-script-dependencies) inline metadata, so dependencies install on demand:

```bash
uv run scrape_courses.py -o sum26_ndrb_courses.csv
uv run schedule_heatmap.py results/courses/sum26_ndrb_courses.csv
```

## Tips

- In Banner, set **50 rows per page** before scraping (the script tries to do this automatically).
- Name outputs by term/subject, e.g. `fall26_ndrb_courses.csv`, so multiple searches do not overwrite each other.
- If the browser crashes, the scraper may fall back to a `-run` profile directory; both profile dirs are gitignored.

## License

No license file is included yet; treat as private/internal unless otherwise specified.
