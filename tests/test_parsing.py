import json
import logging
from pathlib import Path

import update_quotes as uq

FIX = Path(__file__).parent / "fixtures"
DATE = "2026-12-07"


def load(tab):
    return json.loads((FIX / f"get_prices_{tab}.json").read_text(encoding="utf8"))


def row(rows, name):
    return next(r for r in rows if r["name"] == name)


def test_parse_hu_decimal():
    assert uq.parse_hu_decimal("98,8240") == 98.824
    assert uq.parse_hu_decimal("99,0000") == 99.0
    assert uq.parse_hu_decimal(0) == 0
    assert uq.parse_hu_decimal("") is None
    assert uq.parse_hu_decimal(None) is None


def test_normalize_code():
    assert uq.normalize_code("2028/U_EUR") == "2028/U"
    assert uq.normalize_code("2029/Q1") == "2029/Q1"
    assert uq.normalize_code("D270217") == "D270217"
    assert uq.normalize_code("2032/S_BABA") == "2032/S_BABA"


def test_series_filename():
    assert uq.series_filename("2029/Q1") == "2029_Q1"
    assert uq.series_filename("2028/U") == "2028_U"
    assert uq.series_filename("D270217") == "D270217"


def test_fixmap_entry_with_accrued():
    entry = uq.row_to_entry(row(load("map"), "2029/Q1"), DATE)
    assert entry["date"] == DATE
    assert entry["net_pct"] == 99.0
    assert entry["accrued_pct"] == 0.6726
    assert entry["pct"] == round(99.0 + 0.6726, 4)
    assert entry["price"] == round(entry["pct"] / 100, 6)


def test_scaling_example():
    entry = uq.row_to_entry({"bidPrice": "98,0000", "accruedInterest": "0,6576"}, DATE)
    assert entry["pct"] == 98.6576
    assert entry["price"] == 0.986576


def test_bmap_and_mak_and_emap_rows():
    entries = uq.parse_rows(load("map") + load("emap"), DATE)
    assert entries["2027/N"]["accrued_pct"] == 0.2217
    assert entries["2027/B"]["net_pct"] == 99.97
    assert entries["2027/B"]["pct"] == round(99.97 + 0.7181, 4)
    assert entries["2028/U"]["accrued_pct"] == 0.1158
    assert "2028/U_EUR" not in entries


def test_dkj_no_accrued():
    entry = uq.row_to_entry(row(load("dkj"), "D270217"), DATE)
    assert entry["accrued_pct"] == 0.0
    assert entry["pct"] == entry["net_pct"] == 98.8401
    assert entry["price"] == 0.988401


def test_missing_accrued_key_and_none():
    assert uq.row_to_entry({"bidPrice": "99,0000"}, DATE)["accrued_pct"] == 0.0
    assert uq.row_to_entry({"bidPrice": "99,0000", "accruedInterest": None}, DATE)["accrued_pct"] == 0.0


def test_empty_bid_price_skipped():
    empty = {"name": "X/1", "bidPrice": "", "accruedInterest": "1,0000"}
    assert uq.row_to_entry(empty, DATE) is None
    assert uq.parse_rows([empty], DATE) == {}


def test_duplicate_code_first_wins(caplog):
    first = {"name": "2027/U_EUR", "bidPrice": "99,0000"}
    second = {"name": "2027/U", "bidPrice": "50,0000"}
    with caplog.at_level(logging.WARNING):
        entries = uq.parse_rows([first, second], DATE)
    assert entries["2027/U"]["net_pct"] == 99.0
    assert "2027/U" in caplog.text


def test_entry_key_order():
    entry = uq.row_to_entry(row(load("map"), "2029/Q1"), DATE)
    assert list(entry) == ["date", "price", "pct", "net_pct", "accrued_pct"]


def test_required_series_list():
    assert len(uq.REQUIRED_SERIES) == 20
    assert "2028/U" in uq.REQUIRED_SERIES and "D270428" in uq.REQUIRED_SERIES
