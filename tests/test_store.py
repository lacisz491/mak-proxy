import json

import pytest

import quotes_store as qs


def e(date, price=1.0):
    return {"date": date, "price": price, "pct": round(price * 100, 4)}


def test_merge_upserts_same_date():
    merged = qs.merge_entries([e("2026-12-01"), e("2026-12-02", 1.0)], [e("2026-12-02", 1.1)])
    assert merged == [e("2026-12-01"), e("2026-12-02", 1.1)]


def test_merge_sorts_and_dedupes():
    merged = qs.merge_entries([e("2026-12-03"), e("2026-12-01")], [e("2026-12-02"), e("2026-12-02", 2.0)])
    assert [x["date"] for x in merged] == ["2026-12-01", "2026-12-02", "2026-12-03"]
    assert merged[1]["price"] == 2.0


def test_merge_preserves_history():
    old = [e("2026-11-01"), e("2026-11-02")]
    merged = qs.merge_entries(old, [e("2026-12-07")])
    assert merged[:2] == old and len(merged) == 3


def test_merge_no_overwrite_mode():
    merged = qs.merge_entries([e("2026-12-02", 1.0)], [e("2026-12-02", 9.0), e("2026-12-01", 0.5)], overwrite=False)
    assert merged == [e("2026-12-01", 0.5), e("2026-12-02", 1.0)]


def test_load_missing_and_empty(tmp_path):
    assert qs.load_series(tmp_path / "nope.json") == []
    empty = tmp_path / "empty.json"
    empty.write_text("")
    assert qs.load_series(empty) == []


def test_load_corrupt_raises(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(ValueError, match="bad.json"):
        qs.load_series(bad)
    assert bad.read_text() == "{not json"
    notlist = tmp_path / "obj.json"
    notlist.write_text("{}")
    with pytest.raises(ValueError, match="obj.json"):
        qs.load_series(notlist)


def test_save_series_stable_and_change_flag(tmp_path):
    path = tmp_path / "sub" / "X.json"
    assert qs.save_series(path, [e("2026-12-01")]) is True
    first = path.read_bytes()
    assert first.endswith(b"\n")
    assert b'\n  {\n    "date"' in first
    assert qs.save_series(path, [e("2026-12-01")]) is False
    assert path.read_bytes() == first


def test_build_index_latest_entry(tmp_path):
    qs.save_series(tmp_path / "B_1.json", [e("2026-12-01", 1.0), e("2026-12-02", 1.2)])
    qs.save_series(tmp_path / "A.json", [e("2026-12-02", 0.9)])
    (tmp_path / "empty.json").write_text("[]")
    (tmp_path / "index.json").write_text(json.dumps([{"series": "stale"}]))
    index = qs.build_index(tmp_path)
    assert [i["series"] for i in index] == ["A", "B_1"]
    assert list(index[1]) == ["series", "date", "price", "pct", "path"]
    assert index[1] == {"series": "B_1", "date": "2026-12-02", "price": 1.2, "pct": 120.0, "path": "data/B_1.json"}


def test_write_index_reports_change(tmp_path):
    qs.save_series(tmp_path / "A.json", [e("2026-12-02")])
    assert qs.write_index(tmp_path) is True
    assert qs.write_index(tmp_path) is False
    assert json.loads((tmp_path / "index.json").read_text())[0]["series"] == "A"
