"""离线简报生成与富化入口。

用法：
    python -m jobs.run_digest --mode full
    python -m jobs.run_digest --mode morning
    python -m jobs.run_digest --mode evening
    python -m jobs.run_digest --mode enrich

耗时调用由定时任务执行；配置 READ_ONLY_WEB=1 后，Web 请求不触发生成。
"""
from __future__ import annotations

import argparse
import json
import os


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="热榜深潜简报离线生成任务")
    parser.add_argument(
        "--mode",
        choices=("full", "morning", "evening", "enrich"),
        default="full",
        help="full/morning=生成当日简报；evening=增量更新；enrich=仅补齐富化字段",
    )
    args = parser.parse_args(argv)

    if args.mode == "evening":
        os.environ.setdefault("INCREMENTAL_REFRESH", "1")

    import app  # 延迟导入，确保环境变量已就绪

    if args.mode == "enrich":
        enricher = getattr(app, "_ENRICH", None)
        if enricher is None:
            print(json.dumps({"ok": False, "error": "enrichment scheduler not installed"}, ensure_ascii=False))
            return 1
        report = enricher.run_once()
        succeeded = bool(report and report.written_back)
        print(json.dumps({
            "ok": succeeded,
            "mode": args.mode,
            "report": report.to_dict() if report else None,
        }, ensure_ascii=False, default=str))
        return 0 if succeeded else 1

    brief = app.generate_and_cache()
    items = brief.get("items") or []
    ok_count = sum(
        1 for item in items
        if isinstance(item, dict) and item.get("background") != app.NO_BACKGROUND
    )
    print(json.dumps({
        "ok": ok_count > 0,
        "mode": args.mode,
        "date": brief.get("date"),
        "total_items": len(items),
        "ok_items": ok_count,
    }, ensure_ascii=False))
    return 0 if ok_count > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
