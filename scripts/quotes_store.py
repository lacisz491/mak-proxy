"""Read, merge and write per-series quote files and the index."""
from __future__ import annotations

import json
from pathlib import Path

INDEX_NAME = "index.json"


def merge_entries(existing: list, new: list, overwrite: bool = True) -> list:
    by_date = {x["date"]: x for x in existing}
    for entry in new:
        if overwrite or entry["date"] not in by_date:
            by_date[entry["date"]] = entry
    return [by_date[d] for d in sorted(by_date)]


def load_series(path: Path) -> list:
    path = Path(path)
    if not path.exists():
        return []
    text = path.read_text(encoding="utf8")
    if not text.strip():
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: invalid JSON ({exc})") from exc
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a JSON array")
    return data


def _write_if_changed(path: Path, payload) -> bool:
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if path.exists() and path.read_text(encoding="utf8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf8")
    return True


def save_series(path: Path, entries: list) -> bool:
    return _write_if_changed(Path(path), entries)


def build_index(data_dir: Path) -> list:
    index = []
    for path in sorted(Path(data_dir).glob("*.json")):
        if path.name == INDEX_NAME:
            continue
        entries = load_series(path)
        if not entries:
            continue
        latest = max(entries, key=lambda x: x["date"])
        index.append({
            "series": path.stem,
            "date": latest["date"],
            "price": latest["price"],
            "pct": latest["pct"],
            "path": f"data/{path.name}",
        })
    return index


def write_index(data_dir: Path) -> bool:
    return _write_if_changed(Path(data_dir) / INDEX_NAME, build_index(data_dir))
