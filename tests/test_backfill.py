import json
from pathlib import Path

import pytest

import backfill as bf
import quotes_store as qs

SAMPLE = json.loads((Path(__file__).parent / "fixtures" / "ppdata_sample.json").read_text(encoding="utf8"))


def test_convert_percentage_and_fraction():
    out = {e["date"]: e for e in bf.convert_ppdata(SAMPLE)}
    assert out["2026-12-04"] == {"date": "2026-12-04", "price": 0.995, "pct": 99.5}
    assert out["2026-12-07"] == {"date": "2026-12-07", "price": 0.99875, "pct": 99.875}
    assert out["2026-12-03"]["price"] == 2.0  # boundary: 2 is still a fraction
    assert out["2026-12-02"]["price"] == 0.999  # float noise rounded away


def test_convert_skips_bad_items():
    dates = [e["date"] for e in bf.convert_ppdata(SAMPLE)]
    assert sorted(dates) == ["2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07"]


def seed(path, entries):
    qs.save_series(path, entries)


def test_backfill_never_overwrites(tmp_path):
    existing = {"date": "2026-12-07", "price": 0.5, "pct": 50.0, "net_pct": 49.0, "accrued_pct": 1.0}
    seed(tmp_path / "2029_Q1.json", [existing])
    assert bf.backfill_series(tmp_path, "2029/Q1", SAMPLE) is True
    result = qs.load_series(tmp_path / "2029_Q1.json")
    assert existing in result
    assert [e["date"] for e in result] == ["2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07"]


def test_backfill_idempotent(tmp_path):
    assert bf.backfill_series(tmp_path, "D270217", SAMPLE) is True
    before = (tmp_path / "D270217.json").read_bytes()
    assert bf.backfill_series(tmp_path, "D270217", SAMPLE) is False
    assert (tmp_path / "D270217.json").read_bytes() == before


@pytest.mark.parametrize("name, code", [
    ("fixmap_2029_q1.json", "2029/Q1"),
    ("fixmap_2027_q32.json", "2027/Q32"),
    ("bmap_2029_r1.json", "2029/R1"),
    ("bmap_2027_n.json", "2027/N"),
    ("ktv_2027_b.json", "2027/B"),
    ("pmap_2035_i2.json", "2035/I2"),
    ("emap_2028_u_eur.json", "2028/U"),
    ("pemap_2027_x_eur.json", "2027/X"),
    ("dkj_d270217.json", "D270217"),
    ("baba_2032_s_baba.json", "2032/S_BABA"),
    ("mapp_n2026_50.json", "N2026/50"),
    ("1map_k2022_03.json", None),
    ("mapp_t_n2025_m1.json", None),
    ("README.md", None),
])
def test_series_name_mapping(name, code):
    assert bf.series_from_ppdata_name(name) == code
