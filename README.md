# mak-proxy

Daily-updated, [Portfolio Performance](https://www.portfolio-performance.info/)-compatible JSON quote feeds for Hungarian State Treasury (MÁK) retail and government bonds (FixMÁP, BMÁP, PMÁP, MÁP+, EMÁP, Babakötvény, MÁK/KTV, DKJ).

A GitHub Action scrapes the *Vételi nettó árfolyam* (bid, net) and *Felhalmozott kamat* (accrued interest) from the [Kincstári árfolyamjegyzés](https://www.allampapir.hu/kincstari_arfolyamjegyzes) JSON API every day and commits one file per security to [`data/`](data/).

> Unofficial. The data is informational only and comes without any warranty; check [allampapir.hu](https://www.allampapir.hu) for the authoritative quotes.

## Data format

`data/<SERIES>.json` is a JSON array sorted ascending by `date`, one entry per date. History is never deleted; each run upserts the current day (the date is the day the workflow ran, in `Europe/Budapest`).

```json
[
  {
    "date": "2026-12-07",
    "price": 0.986576,
    "pct": 98.6576,
    "net_pct": 98.0,
    "accrued_pct": 0.6576
  }
]
```

| Field | Meaning |
|---|---|
| `net_pct` | Vételi nettó árfolyam, in % |
| `accrued_pct` | Felhalmozott kamat, in % (`0.0` for DKJ) |
| `pct` | Vételi bruttó árfolyam = `net_pct + accrued_pct`, in % |
| `price` | `round(pct / 100, 6)`: the unit price for Portfolio Performance, with 1 HUF (or 1 EUR) = 1 share |

Backfilled entries (see below) only have `date`, `price` and `pct`.

**File names** are the series code with `/` replaced by `_`: `2029/Q1` -> `2029_Q1.json`, `D270217` -> `D270217.json`, `2028/U` -> `2028_U.json`. For euro bonds the API's `_EUR` suffix is dropped (`2028/U_EUR` is `2028_U.json`).

[`data/index.json`](data/index.json) lists every series with its latest `date`, `price`, `pct` and file `path`.

## Portfolio Performance setup

For each bond, create a security (HUF, or EUR for EMÁP) and open **Historical Quotes**:

- **Historical Quotes Provider:** `JSON`
- **Feed URL:** `https://raw.githubusercontent.com/<OWNER>/<REPO>/main/data/<SERIES>.json`, for example `https://raw.githubusercontent.com/<OWNER>/<REPO>/main/data/2029_Q1.json`
- **Path to Date:** `$[*].date`
- **Path to Close:** `$[*].price`
- **Factor:** `1`

Keep the holding in units of 1 HUF (or 1 EUR) nominal = 1 share, since `price` is the gross price per 1 unit of face value.

If you instead count a bond in units of its face value (for example MÁK `2027/B`, 10 000 HUF per piece), set **Factor** to that face value (`10000`), so the quote becomes the price per piece.

## Running locally

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python scripts/update_quotes.py --verify   # fetch, check the required series are present, write data/
pytest                                     # offline tests
```

`update_quotes.py` refuses to write anything if the API fails or fewer than 50 series parse. A missing required series (the list in `REQUIRED_SERIES`) only logs a warning unless `--verify` is given. Bonds mature and drop out of the API, so update `REQUIRED_SERIES` over time; the files of matured series are kept and just stop receiving new entries.

## Backfill

`python scripts/backfill.py` seeds history from the `mak/` directory of [havasd/pp-data](https://github.com/havasd/pp-data). Percentage quotes (`> 2`) are divided by 100. Existing entries are never overwritten, and re-runs change nothing. Only files whose names map to a series code are used (FixMÁP, BMÁP, PMÁP, KTV, MÁP+ `N…`, EMÁP, DKJ, Babakötvény); the other `mak/` files (`#map_k…`, `mapp_t_…`) are skipped. The pp-data values behave like gross (net + accrued) prices, matching the scraped `price`. Official allampapir.hu / akk.hu archives are not used.

## GitHub Actions

[`update.yml`](.github/workflows/update.yml) runs daily at 16:00 UTC and can be started manually (**Run workflow**). The optional `backfill` input runs `backfill.py` first. Changes in `data/` are committed and pushed only when files changed.
