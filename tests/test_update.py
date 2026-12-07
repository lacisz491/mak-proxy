import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests

import update_quotes as uq

FIX = Path(__file__).parent / "fixtures"
DATE = "2026-12-07"


def fixture_rows():
    rows = []
    for tab in ("mapp", "map", "dkj", "emap"):
        rows += json.loads((FIX / f"get_prices_{tab}.json").read_text(encoding="utf8"))
    return rows


def many_rows(n=60):
    return fixture_rows() + [
        {"name": f"S{i}/X", "bidPrice": "99,0000", "accruedInterest": "0,5000"} for i in range(n)
    ]


def snapshot(data_dir):
    return {p.name: p.read_bytes() for p in data_dir.iterdir()}


def test_run_writes_files_and_index(tmp_path):
    assert uq.run(many_rows(), tmp_path, DATE) == 0
    for name in ("2029_Q1.json", "2028_U.json", "D270217.json", "N2026_50.json", "S1_X.json"):
        assert (tmp_path / name).exists(), name
    index = json.loads((tmp_path / "index.json").read_text(encoding="utf8"))
    series = {i["series"] for i in index}
    assert {"2029_Q1", "2028_U", "D270217", "N2026_50"} <= series
    assert next(i for i in index if i["series"] == "D270217")["price"] == 0.988401


def test_run_is_idempotent(tmp_path):
    uq.run(many_rows(), tmp_path, DATE)
    before = snapshot(tmp_path)
    assert uq.run(many_rows(), tmp_path, DATE) == 0
    assert snapshot(tmp_path) == before


def test_run_adds_new_day_keeps_history(tmp_path):
    uq.run(many_rows(), tmp_path, "2026-12-06")
    uq.run(many_rows(), tmp_path, DATE)
    entries = json.loads((tmp_path / "2029_Q1.json").read_text(encoding="utf8"))
    assert [e["date"] for e in entries] == ["2026-12-06", DATE]


def test_gate_blocks_writes(tmp_path):
    assert uq.run(fixture_rows(), tmp_path, DATE) == 1
    assert list(tmp_path.iterdir()) == []


def test_verify_fails_on_missing_required(tmp_path, caplog):
    assert uq.run(many_rows(), tmp_path, DATE, verify=True) == 1
    assert list(tmp_path.iterdir()) == []
    assert uq.run(many_rows(), tmp_path, DATE) == 0
    assert "2027/Q2" in caplog.text


def test_missing_required_helper():
    entries = {c: {} for c in uq.REQUIRED_SERIES if c not in ("2028/U", "D270331")}
    assert uq.missing_required(entries) == ["2028/U", "D270331"]


def test_budapest_today_midnight():
    assert uq.budapest_today(datetime(2026, 12, 7, 23, 30, tzinfo=timezone.utc)) == "2026-12-08"
    assert uq.budapest_today(datetime(2026, 12, 7, 21, 30, tzinfo=timezone.utc)) == "2026-12-07"


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload, self.status_code = payload, status

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class FakeSession:
    def __init__(self, tabs, fail_csrf_once=False):
        self.headers = {}
        self.tabs = tabs
        self.posts = []
        self.fail_csrf_once = fail_csrf_once

    def get(self, url, **kw):
        return FakeResponse({"data": {"token": "tok"}})

    def post(self, url, json=None, headers=None, **kw):
        self.posts.append((url.rsplit("/", 1)[-1], json, headers))
        if self.fail_csrf_once:
            self.fail_csrf_once = False
            return FakeResponse({"message": "csrf_failed"}, 403)
        if url.endswith("get_papers_with_prices"):
            return FakeResponse({"data": {"papers": {t: {} for t in self.tabs}}})
        return FakeResponse({"data": {"data": self.tabs[json["paper"]]}})


def test_fetch_all_rows_collects_tabs_in_order():
    session = FakeSession({"MAP": [{"name": "a"}], "DKJ": [{"name": "b"}]})
    rows = uq.fetch_all_rows(session, retry_delay=0)
    assert [r["name"] for r in rows] == ["a", "b"]
    assert session.posts[0][2] == {"X-CSRF-TOKEN": "tok"}


def test_fetch_all_rows_refreshes_csrf_once():
    session = FakeSession({"MAP": [{"name": "a"}]}, fail_csrf_once=True)
    assert [r["name"] for r in uq.fetch_all_rows(session, retry_delay=0)] == ["a"]


def test_fetch_all_rows_error_raises():
    class Boom:
        headers = {}

        def get(self, *a, **k):
            raise requests.ConnectionError("down")

    with pytest.raises(uq.ScrapeError):
        uq.fetch_all_rows(Boom(), retry_delay=0)
