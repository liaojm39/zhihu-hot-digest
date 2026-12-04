"""用 2026-12-04 线上真实数字复现「富化死锁」并验证新调度器。

场景（来自 /healthz 实测）：
  * 当日缓存 10 条，3 条带 crosscheck + cross_platform，覆盖分 19
  * punch / lou / vote / quotes 全空
  * 直答已用 60/80，剩余 20 次
  * 旧逻辑：每 15 分钟全量重生成 → 结果被防劣化丢弃 → 继续烧配额

验证目标：
  1. 新调度器不重生成整份简报，只补缺失字段并单独写回；
  2. reserve_after=15 保住刷新底线，单轮最多 4 次调用；
  3. 覆盖分上升，防劣化循环解除；
  4. 失败条目退避后不再重复烧配额。
"""
from __future__ import annotations

import copy
import json
import tempfile
from pathlib import Path

from backend.quota_ledger import QuotaLedger
from backend.enrichment_scheduler import EnrichmentScheduler, EnrichmentConfig, coverage

DAY = "2026-12-04"


def build_cache():
    items = []
    for i in range(1, 11):
        item = {
            "rank": i,
            "title": f"热榜问题 {i}",
            "question_url": f"https://www.zhihu.com/question/{i}",
            "type": "dispute" if i in (3, 6, 7, 9) else "verify",
            "background": "已有背景材料",
            "kanshan": {"line": "看山说"},  # 线上每条都有，覆盖分 +1 ×10
            "sides": ([{"label": "A"}, {"label": "B"}]
                      if i in (3, 6, 7, 9) else []),
        }
        if i <= 3:
            item["crosscheck"] = {"fact": "已核验"}
            item["cross_platform"] = {"platforms": ["知乎"]}
        items.append(item)
    return {
        "date": DAY,
        "source": "live",
        "generated_at": "2026-12-04 11:30",
        "items": items,
    }


def main():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        quota_path = root / "quota_ledger.json"
        # 预置「今日已用 60 次直答」
        quota_path.write_text(json.dumps({
            "date": DAY, "version": 2,
            "counts": {"zhida": 60}, "stages": {}, "outstanding": {}, "backoff": {},
        }), encoding="utf-8")

        ledger = QuotaLedger(
            quota_path, limits={"zhida": 80},
            stage_budgets={"zhida": {"main": 35, "enrich": 25, "crosscheck": 15}},
            day_fn=lambda: DAY, allow_borrow=True, lock_timeout=10.0,
        )
        cache = build_cache()
        writes = []

        calls = {"n": 0}

        def call_fn(item, want_vote, missing):
            calls["n"] += 1
            out = {"punch": "锐评", "lou": {"angle": "角度", "tips": []}}
            if want_vote:
                out["vote"] = {"blue": "支持", "orange": "反对", "melon": "旁观"}
                out["quotes"] = ["甲方说法", "乙方说法"]
            return out

        sched = EnrichmentScheduler(
            ledger=ledger,
            state_path=root / "enrichment_state.json",
            call_fn=call_fn,
            reader=lambda: copy.deepcopy(cache),
            writer=lambda data: writes.append(copy.deepcopy(data)),
            config=EnrichmentConfig(
                max_items_per_run=4, max_calls_per_run=8,
                deadline_seconds=90, base_backoff_seconds=300,
                max_attempts_per_item=3, reserve_after=15,
            ),
            now_fn=lambda: 1_700_000_000.0,
            day_fn=lambda: DAY,
        )

        before = coverage(cache)
        print(f"初始：覆盖分={before}  直答已用={ledger.used('zhida')}/80  "
              f"punch={sum(1 for i in cache['items'] if i.get('punch'))}  lou={sum(1 for i in cache['items'] if i.get('lou'))}")
        print(f"待办扫描：{json.dumps(sched.pending_summary(), ensure_ascii=False)}")

        r1 = sched.run_once(cache)
        print(f"\n第 1 轮：{json.dumps({k: r1.to_dict()[k] for k in ('attempted','succeeded','fields_added','quota_calls','coverage_before','coverage_after','written_back','stop_reason')}, ensure_ascii=False)}")
        print(f"         直答已用={ledger.used('zhida')}/80  剩余={ledger.remaining('zhida')}  实际调用={calls['n']}")

        # 用写回结果作为下一轮的缓存
        if writes:
            cache = writes[-1]
        r2 = sched.run_once(cache)
        print(f"第 2 轮：{json.dumps({k: r2.to_dict()[k] for k in ('attempted','succeeded','fields_added','quota_calls','written_back','stop_reason')}, ensure_ascii=False)}")
        print(f"         直答已用={ledger.used('zhida')}/80  剩余={ledger.remaining('zhida')}")

        final = writes[-1] if writes else cache
        print(f"\n最终：覆盖分={coverage(final)}  "
              f"punch={sum(1 for i in final['items'] if i.get('punch'))}  "
              f"lou={sum(1 for i in final['items'] if i.get('lou'))}  "
              f"vote={sum(1 for i in final['items'] if i.get('vote'))}  "
              f"generated_at={final['generated_at']}")
        print(f"写回次数={len(writes)}  crosscheck 保留={sum(1 for i in final['items'] if i.get('crosscheck'))} 条")
        print(f"阶段账本：{json.dumps(ledger.snapshot()['resources']['zhida']['stages'], ensure_ascii=False)}")


if __name__ == "__main__":
    main()
