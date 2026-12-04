"""每周回顾：聚合最近 7 个自然日的归档，不额外消耗模型配额。

用法：python -m jobs.weekly_digest
"""
from __future__ import annotations

import datetime
import json
import pathlib
from collections import Counter

from storage.store import atomic_write_json

ROOT = pathlib.Path(__file__).resolve().parent.parent
ARCHIVE_DIR = ROOT / "data" / "archive"
OUTPUT_PATH = ROOT / "data" / "weekly_latest.json"


def build_weekly_digest(days: int = 7, *, today: datetime.date | None = None) -> dict:
    """统计三态分布并保留窗口内最多 15 条真分歧，新的日期排在前面。"""
    if days < 1:
        raise ValueError("days 必须大于 0")
    reference = today or datetime.date.today()
    cutoff = reference - datetime.timedelta(days=days - 1)
    type_counts: Counter[str] = Counter()
    disputes: list[dict] = []
    dates: list[str] = []

    files = sorted(ARCHIVE_DIR.glob("*.json"), reverse=True) if ARCHIVE_DIR.is_dir() else []
    for path in files:
        try:
            issue_day = datetime.date.fromisoformat(path.stem)
            if not cutoff <= issue_day <= reference:
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                continue
        except (ValueError, OSError, UnicodeError, json.JSONDecodeError):
            continue
        issue_date = data.get("date") or path.stem
        dates.append(issue_date)
        for item in data["items"]:
            if not isinstance(item, dict):
                continue
            item_type = item.get("type") or "verify"
            if item_type not in ("dispute", "consensus", "verify"):
                item_type = "verify"
            type_counts[item_type] += 1
            if item_type == "dispute":
                disputes.append({
                    "date": issue_date,
                    "title": str(item.get("title") or ""),
                    "focus": str(item.get("focus") or ""),
                    "claim_type": str(item.get("claim_type") or ""),
                    "url": str(item.get("question_url") or ""),
                })

    return {
        "dates": dates,
        "days_count": len(dates),
        "type_counts": {key: type_counts[key] for key in ("dispute", "consensus", "verify")},
        "top_disputes": disputes[:15],
    }


def main() -> int:
    weekly = build_weekly_digest()
    atomic_write_json(OUTPUT_PATH, weekly)
    print(json.dumps({"ok": True, "days": weekly["days_count"], "output": str(OUTPUT_PATH)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
