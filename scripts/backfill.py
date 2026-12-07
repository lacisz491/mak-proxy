"""Seed historical prices from havasd/pp-data (mak/) into data/<SERIES>.json without overwriting."""
from __future__ import annotations

import argparse
import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import requests

from quotes_store import load_series, merge_entries, save_series, write_index
from update_quotes import DEFAULT_DATA_DIR, USER_AGENT, ScrapeError, _request, series_filename

log = logging.getLogger("backfill")

LISTING_URL = "https://api.github.com/repos/havasd/pp-data/contents/mak"

# pp-data file name pattern -> series code template (the live API's normalized codes)
_PATTERNS = [
    (re.compile(r"^mapp_(n\d{4})_(\d+)\.json$"), lambda m: f"{m[1].upper()}/{m[2]}"),
    (re.compile(r"^(?:fixmap|bmap|ktv|pmap)_(\d{4})_([a-z]\d*)\.json$"), lambda m: f"{m[1]}/{m[2].upper()}"),
    (re.compile(r"^(?:pemap|emap)_(\d{4})_([a-z])_eur\.json$"), lambda m: f"{m[1]}/{m[2].upper()}"),
    (re.compile(r"^dkj_(d\d{6})\.json$"), lambda m: m[1].upper()),
    (re.compile(r"^baba_(\d{4})_s_baba\.json$"), lambda m: f"{m[1]}/S_BABA"),
]


def series_from_ppdata_name(filename: str):
    for pattern, build in _PATTERNS:
        match = pattern.match(filename)
        if match:
            return build(match)
    return None


def convert_ppdata(items: list) -> list:
    out = []
    for item in items:
        try:
            datetime.strptime(item["date"], "%Y-%m-%d")
            price = float(item["price"])
        except (KeyError, TypeError, ValueError):
            continue
        if price <= 0:
            continue
        if price > 2:
            price /= 100
        price = round(price, 6)
        out.append({"date": item["date"], "price": price, "pct": round(price * 100, 4)})
    return out


def backfill_series(data_dir: Path, code: str, items: list) -> bool:
    path = Path(data_dir) / f"{series_filename(code)}.json"
    existing = load_series(path)
    merged = merge_entries(existing, convert_ppdata(items), overwrite=False)
    return save_series(path, merged) if merged != existing else False


def _session() -> requests.Session:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    if os.environ.get("GITHUB_TOKEN"):
        session.headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    return session


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--source", choices=["pp-data"], default="pp-data")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    session = _session()
    try:
        listing = _request(session.get, LISTING_URL, 3, 2.0).json()
        changed = skipped = 0
        for item in listing:
            code = series_from_ppdata_name(item["name"])
            if code is None:
                skipped += 1
                log.info("skipping unmapped file %s", item["name"])
                continue
            items = _request(session.get, item["download_url"], 3, 2.0).json()
            changed += backfill_series(args.data_dir, code, items)
        write_index(args.data_dir)
    except (ScrapeError, ValueError, KeyError, TypeError) as exc:
        log.error("backfill failed: %s", exc)
        return 1
    log.info("%d files changed, %d unmapped files skipped", changed, skipped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
