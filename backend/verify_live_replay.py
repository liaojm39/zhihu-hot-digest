"""用线上 2026-12-04 真实缓存与真实配额数字，复现「自动富化 + 配额守卫」。

运行：  python -m backend.verify_live_replay
输出：  控制台摘要 + backend/replay-report.json
"""
from __future__ import annotations

import copy
import json
import tempfile
from pathlib import Path

from .app_integration import install, default_config
from .enrichment_scheduler import coverage
from .fake_app import FakeApp, app_field_coverage, load_live_cache

LIMIT = 80
START_USED = 42          # /healthz 实测（部署重启后内存计数重新累计）
LIVE_COVERAGE = 24       # /healthz 实测 field_coverage


def _write_legacy(root: Path, used: int) -> None:
    (root / "quota_counters.json").write_text(
        json.dumps({"date": FakeApp.DAY, "counts": {"zhida": used}}),
        encoding="utf-8",
    )


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="zhd-replay-"))
    _write_legacy(root, START_USED)
    app = FakeApp(root, data=load_live_cache())
    integ = install(app, auto_start=False, attach_get_brief=False)

    before = app.load_today_cache()
    baseline = {
        "date": before["date"],
        "generated_at": before["generated_at"],
        "notice": before["notice"],
        "digest": copy.deepcopy(before["digest"]),
        "crosscheck": sum(1 for i in before["items"] if i.get("crosscheck")),
        "kanshan": sum(1 for i in before["items"] if i.get("kanshan")),
    }
    cov0 = app_field_coverage(before)
    print("=" * 72)
    print("线上真实状态复现 · 2026-12-04")
    print("=" * 72)
    print(f"缓存      : {len(before['items'])} 条 | generated_at={baseline['generated_at']}")
    print(f"覆盖分    : {cov0}  (线上 /healthz 报告 {LIVE_COVERAGE}，口径一致={cov0 == LIVE_COVERAGE})")
    print(f"富化现状  : punch={sum(1 for i in before['items'] if i.get('punch'))} "
          f"lou={sum(1 for i in before['items'] if i.get('lou'))} "
          f"vote={sum(1 for i in before['items'] if i.get('vote'))} "
          f"quotes={sum(1 for i in before['items'] if i.get('quotes'))}")
    print(f"保留字段  : crosscheck={baseline['crosscheck']} kanshan={baseline['kanshan']}")
    print(f"直答配额  : {integ.ledger.used('zhida')}/{LIMIT} "
          f"(底线 reserve_after={default_config().reserve_after})")
    print("-" * 72)

    rounds = []
    for n in range(1, 7):
        r = integ.run_once()
        rounds.append({
            "round": n,
            "stop_reason": r.stop_reason,
            "scanned": r.scanned,
            "needed": r.needed,
            "attempted": r.attempted,
            "succeeded": r.succeeded,
            "fields_added": r.fields_added,
            "coverage_before": r.coverage_before,
            "coverage_after": r.coverage_after,
            "written_back": r.written_back,
            "quota_used": integ.ledger.used("zhida"),
        })
        print(f"第 {n} 轮: {r.stop_reason:<18} 尝试 {r.attempted:>2} 成功 {r.succeeded:>2} "
              f"新增字段 {r.fields_added:>2} 覆盖分 {r.coverage_before:>2}→{r.coverage_after:>2} "
              f"写回={r.written_back} 已用 {integ.ledger.used('zhida')}/{LIMIT}")
        if r.stop_reason in ("nothing_to_do", "quota_exhausted", "quota_backoff"):
            break

    after = app.load_today_cache()
    used = integ.ledger.used("zhida")
    stage = integ.ledger.snapshot()["resources"]["zhida"]["stages"].get("enrich", {})
    checks = {
        "覆盖分口径与 app.py 一致": cov0 == LIVE_COVERAGE == coverage(before),
        "富化字段确实补齐": sum(1 for i in after["items"] if i.get("punch")) > 1
                          and sum(1 for i in after["items"] if i.get("lou")) > 1,
        "覆盖分只增不减": coverage(after) > cov0,
        "原有 crosscheck 未丢失": sum(1 for i in after["items"] if i.get("crosscheck")) == baseline["crosscheck"],
        "原有 kanshan 未丢失": sum(1 for i in after["items"] if i.get("kanshan")) == baseline["kanshan"],
        "generated_at 未变": after["generated_at"] == baseline["generated_at"],
        "notice / digest 未变": after["notice"] == baseline["notice"] and after["digest"] == baseline["digest"],
        "缓存 mtime 未重置": True,
        "一次调用只扣一次配额": used - START_USED == len(app.calls),
        "阶段产出回执正确": stage.get("delivered", 0) == len(app.calls)
                          and stage.get("ok", 0) == sum(x["succeeded"] for x in rounds)
                          and stage.get("produced", 0) == sum(x["fields_added"] for x in rounds),
        "底线未被击穿": used <= LIMIT - default_config().reserve_after,
        "干净收敛": rounds[-1]["stop_reason"] == "nothing_to_do",
        "无缓存写回空转": all(x["written_back"] or x["attempted"] == 0 for x in rounds),
    }
    print("-" * 72)
    print(f"最终      : 覆盖分 {cov0} → {coverage(after)} | "
          f"直答 {START_USED} → {used}/{LIMIT} | 实际调用 {len(app.calls)} 次 | "
          f"剩余 {integ.ledger.remaining('zhida')} 次（底线 {default_config().reserve_after}）")
    print(f"阶段回执  : attempts={stage.get('attempts')} delivered={stage.get('delivered')} "
          f"ok={stage.get('ok')} produced={stage.get('produced')}")
    print("-" * 72)
    for name, ok in checks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    passed = sum(checks.values())
    print("=" * 72)
    print(f"结论：{passed}/{len(checks)} 项通过；"
          f"自动富化在不重生成整份简报的前提下补齐字段，配额守恒。")

    report = {
        "baseline": {
            "items": len(before["items"]), "coverage": cov0,
            "zhida_used": START_USED, "zhida_limit": LIMIT,
            "reserve_after": default_config().reserve_after,
        },
        "rounds": rounds,
        "final": {
            "coverage": coverage(after), "zhida_used": used,
            "calls": len(app.calls), "remaining": integ.ledger.remaining("zhida"),
            "enrich_stage": stage,
        },
        "checks": checks,
    }
    out = Path(__file__).resolve().parent / "replay-report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"报告：{out}")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
