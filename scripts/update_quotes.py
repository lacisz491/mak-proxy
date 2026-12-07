"""Scrape MÁK bid prices from allampapir.hu and store Portfolio Performance JSON feeds."""
from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from quotes_store import load_series, merge_entries, save_series, write_index

BASE_URL = "https://www.allampapir.hu/api"
USER_AGENT = "Mozilla/5.0 (compatible; mak-proxy; +https://github.com)"
MIN_ENTRIES = 50
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"

log = logging.getLogger("update_quotes")

REQUIRED_SERIES = [
    "2027/Q1", "2027/Q2", "2027/Q3", "2027/Q4", "2027/Q32", "2028/Q3",
    "2029/Q1", "2029/Q2", "2030/Q4", "2031/Q1", "2031/Q2",  # FixMÁP
    "2027/N", "2029/R1",  # BMÁP
    "2027/B",  # MÁK
    "2027/U", "2028/U", "2029/U",  # EMÁP (EUR)
    "D270217", "D270331", "D270428",  # DKJ
]


def parse_hu_decimal(value):
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return value
    return float(value.strip().replace(" ", "").replace(",", "."))


def normalize_code(name: str) -> str:
    return name[: -len("_EUR")] if name.endswith("_EUR") else name


def series_filename(code: str) -> str:
    return code.replace("/", "_")


def row_to_entry(row: dict, date: str):
    net = parse_hu_decimal(row.get("bidPrice"))
    if net is None:
        return None
    accrued = parse_hu_decimal(row.get("accruedInterest")) or 0.0
    net, accrued = float(net), float(accrued)
    pct = round(net + accrued, 4)
    return {
        "date": date,
        "price": round(pct / 100, 6),
        "pct": pct,
        "net_pct": net,
        "accrued_pct": accrued,
    }


def parse_rows(rows: list, date: str) -> dict:
    entries: dict = {}
    for row in rows:
        entry = row_to_entry(row, date)
        if entry is None:
            continue
        code = normalize_code(row["name"])
        if code in entries:
            log.warning("duplicate series code %s, keeping first row", code)
            continue
        entries[code] = entry
    return entries


class ScrapeError(Exception):
    pass


def _request(method, url, retries, retry_delay, **kwargs):
    last = None
    for attempt in range(retries):
        try:
            resp = method(url, timeout=30, **kwargs)
            if resp.status_code == 403:
                return resp  # the caller decides whether to refresh the CSRF token
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last = exc
            if attempt < retries - 1:
                time.sleep(retry_delay)
    raise ScrapeError(f"request to {url} failed: {last}")


def fetch_all_rows(session=None, retries: int = 3, retry_delay: float = 2.0) -> list:
    session = session or requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    def get_token() -> str:
        resp = _request(session.get, f"{BASE_URL}/csrf", retries, retry_delay)
        try:
            return resp.json()["data"]["token"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ScrapeError(f"unexpected CSRF response: {exc}") from exc

    token = get_token()

    def post(path: str, body: dict) -> dict:
        nonlocal token
        for _ in range(2):
            resp = _request(session.post, f"{BASE_URL}/{path}", retries, retry_delay,
                            json=body, headers={"X-CSRF-TOKEN": token})
            if resp.status_code != 403:
                break
            token = get_token()
        else:
            raise ScrapeError(f"{path}: CSRF rejected")
        try:
            return resp.json()["data"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ScrapeError(f"unexpected response from {path}: {exc}") from exc

    tabs = post("networkRate/get_papers_with_prices", {"paper": "MAPP"}).get("papers") or {}
    if not tabs:
        raise ScrapeError("no tabs returned by the API")
    rows: list = []
    for tab in tabs:
        data = post("networkRate/get_prices", {"paper": tab}).get("data")
        if not isinstance(data, list):
            raise ScrapeError(f"tab {tab}: no rows in response")
        rows += data
    return rows


def check_gate(entries: dict) -> None:
    if len(entries) < MIN_ENTRIES:
        raise ScrapeError(f"only {len(entries)} series parsed (minimum {MIN_ENTRIES}); refusing to write")


def missing_required(entries: dict) -> list:
    return [code for code in REQUIRED_SERIES if code not in entries]


def budapest_today(now: datetime | None = None) -> str:
    now = now or datetime.now(ZoneInfo("UTC"))
    return now.astimezone(ZoneInfo("Europe/Budapest")).strftime("%Y-%m-%d")


def run(rows: list, data_dir: Path, date: str, verify: bool = False) -> int:
    data_dir = Path(data_dir)
    entries = parse_rows(rows, date)
    try:
        check_gate(entries)
    except ScrapeError as exc:
        log.error("%s", exc)
        return 1
    missing = missing_required(entries)
    if missing:
        if verify:
            log.error("required series missing: %s", ", ".join(missing))
            return 1
        log.warning("required series missing: %s", ", ".join(missing))
    try:
        merged = {}
        for code, entry in entries.items():
            path = data_dir / f"{series_filename(code)}.json"
            merged[path] = merge_entries(load_series(path), [entry])
    except ValueError as exc:
        log.error("%s", exc)
        return 1
    changed = sum(save_series(path, items) for path, items in merged.items())
    changed += write_index(data_dir)
    log.info("%d series, %d files changed", len(entries), changed)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="fail if a required series is missing")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        rows = fetch_all_rows()
    except ScrapeError as exc:
        log.error("%s", exc)
        return 1
    return run(rows, args.data_dir, budapest_today(), verify=args.verify)


if __name__ == "__main__":
    sys.exit(main())
