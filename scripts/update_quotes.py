"""Scrape MÁK bid prices from allampapir.hu and store Portfolio Performance JSON feeds."""
from __future__ import annotations

import logging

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
