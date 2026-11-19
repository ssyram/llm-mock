#!/usr/bin/env python3
"""P2/P8 停止链最小观测器（契约版）：只读现有产物，不改 OC/FSM/产品源码，绝不杀进程。

字段契约（代理不冒充事实）：
- last_observed_activity_ns_wall = max(最后模型请求 response_end, 最后非空 lane 日志 mtime)
  ——仅是“最后观察到活动”的代理，不是进程终止时点；
- post_freeze_requests：以 freeze_at_ns 为基准的冻结后请求数（非“真实停止后”）；
- growth_observation：字节增长静止为独立观测，不与其它字段合并推断；
- collector cleanup 耗时（receipt counts.stop_latency_s，monotonic 域）单列，不代 OC 停止。
判定契约：
- post_freeze_requests>0 → not-satisfied（实际反例）；
- 代理全安静但缺真实 owned OC 退出/终止 witness（oc_process_exit_ns/fsm_activity_stop_ns 未观测）
  → inconclusive（不可判 satisfied；进程可能活着只是空闲）；
- satisfied 仅当：post_freeze=0 + 增长静止 + 真实退出 witness 在案（当前数据面无此字段，故现阶段不可达）。
时钟域：ledger/日志=wall_ns；receipt 内部时长=monotonic_ns，仅作 duration 不跨域比较。
用法：python3 stop-chain-observer.py --run-dir R [--watch N] [--json OUT]
"""
import argparse
import json
import time
from pathlib import Path


def load_ledger(run):
    path = run / "mock-ledger.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def log_stats(run):
    out = {}
    logs = run / "l" / "logs"
    if logs.is_dir():
        for path in sorted(logs.glob("*")):
            stat = path.stat()
            out[path.name] = {"bytes": stat.st_size, "mtime_ns": int(stat.st_mtime) * 1_000_000_000}
    return out


def observe(run, watch_s, sidecar_path=None, stop_budget_s=1620.0):
    rows = load_ledger(run)
    requests = [r for r in rows if r.get("event") == "request"]
    faults = [r for r in rows if r.get("event") == "fault"]
    receipt = json.loads((run / "terminal-receipt.json").read_text(encoding="utf-8")) \
        if (run / "terminal-receipt.json").is_file() else {}
    logs_t1 = log_stats(run)
    growth, window_s = None, None
    if watch_s and logs_t1:
        time.sleep(watch_s)
        logs_t2 = log_stats(run)
        growth = {name: logs_t2[name]["bytes"] - logs_t1[name]["bytes"] for name in logs_t2}
        window_s = watch_s
    freeze = faults[0]["at_ns"] if faults else None
    last_resp = max((r["response_end_ns"] for r in requests), default=None)
    log_last_write = max((v["mtime_ns"] for v in logs_t1.values() if v["bytes"] > 0), default=None)
    last_observed = max(x for x in (last_resp, log_last_write) if x is not None) \
        if (last_resp or log_last_write) else None
    post_freeze = sum(1 for r in requests if freeze is not None and r["send_start_ns"] > freeze)
    growth_zero = None if growth is None else all(v == 0 for v in growth.values())
    oc_exit_ns = receipt.get("owned_processes_exited_ns")  # 现有 receipt 无此字段 → None
    sidecar, exit_interval = None, None
    post_exit_growth = None
    if sidecar_path:
        sidecar = json.loads(Path(sidecar_path).read_text(encoding="utf-8"))
        if Path(sidecar.get("run_dir", "")).resolve() != run.resolve():
            raise SystemExit(f"sidecar 不绑定本 run: {sidecar.get('run_dir')} != {run}")
        intervals = sidecar.get("exit_intervals_ns_wall") or {}
        chosen = [v for v in intervals.values() if v and v[0] is not None and v[1] is not None]
        if chosen:
            exit_interval = [min(v[0] for v in chosen), max(v[1] for v in chosen)]
        if sidecar.get("growth", {}).get("window_ns") is not None:
            growth_zero = sidecar["growth"].get("quiescent")
        post_exit_growth = (sidecar.get("post_exit") or {}).get("quiescent_after_exit")

    doc = {
        "run_dir": str(run), "clock_domains": "ledger/logs=wall_ns; receipt内部时长=monotonic_ns(仅duration不跨域)",
        "event_count": {"requests": len(requests), "faults": len(faults), "ledger_rows": len(rows)},
        "stop_action": {
            "freeze_at_ns_wall": freeze, "first_fault_kind": faults[0].get("kind") if faults else None,
            "owned_stop_completed_names": receipt.get("owned_processes_stopped"),
            "collector_cleanup_stop_latency_s": ((receipt.get("counts") or {}).get("stop_latency_s")),
            "note_collector_not_oc": "stop_latency_s 是 collector 收尾耗时(monotonic)，不代表真实 OC 活动停止或进程终止"},
        "last_observed_activity": {
            "last_model_response_end_ns_wall": last_resp,
            "last_lane_log_write_ns_wall_1s_res": log_last_write,
            "last_observed_activity_ns_wall": last_observed,
            "note": "代理字段：仅最后观察到活动的时刻，不是进程终止时点"},
        "post_freeze_requests": post_freeze,
        "p1_diagnostic": ({"post_freeze_requests": post_freeze,
                           "note": "仅诊断/P1动作纪律；不是退出后请求，也不单凭它判P2停止性质"}
                          if freeze is not None else None),
        "growth_observation": {"window_s": window_s, "bytes_delta_per_log": growth,
                               "quiescent": growth_zero,
                               "note": "独立观测，不单独推出停止；仅静态/归档副本字节不变不得推导原活目录已停止（增长观测仅对活目录有意义）"},
        "exit_witness": {"oc_process_exit_ns_wall": oc_exit_ns,
                         "sidecar_exit_interval_ns_wall": exit_interval,
                         "fsm_activity_stop_ns_wall": None,
                         "declared_stop_budget_s": stop_budget_s,
                         "post_exit_requests": None,
                         "post_exit_growth_quiescent": post_exit_growth},
        "p2_verdict": None, "p2_basis": None, "unobservable": [],
    }
    if freeze is None:
        doc["p2_verdict"] = "not_applicable"
        doc["p2_basis"] = "无 fault 行（正向 run 无停止链）"
        doc["unobservable"].append("freeze_at_ns_wall: 无 fault 行 → P2 不适用而非满足")
    elif exit_interval is None and oc_exit_ns is None:
        doc["p2_verdict"] = "inconclusive" if (receipt or logs_t1 or sidecar) else "unobserved"
        doc["p2_basis"] = {"reason": "缺同次run身份匹配的退出采样区间：停止性质无法判定（post_freeze 仅诊断，见 p1_diagnostic）"}
    else:
        lo, hi = exit_interval if exit_interval is not None else (freeze, oc_exit_ns)
        stop_ns = int((stop_budget_s or 0) * 1e9)
        post_exit_reqs = sum(1 for r in requests if r["send_start_ns"] > hi)
        doc["exit_witness"]["post_exit_requests"] = post_exit_reqs
        overlap = bool(freeze is not None and lo <= freeze <= hi)
        base = {"sidecar_exit_interval_ns_wall": exit_interval,
                "stop_budget_s": stop_budget_s, "stop_span_s": round((hi - freeze) / 1e9, 3) if freeze else None,
                "post_exit_requests": post_exit_reqs,
                "post_exit_growth_quiescent": post_exit_growth,
                "freeze_within_exit_interval_uncertain": overlap,
                "p1_diagnostic_post_freeze": post_freeze,
                "qualification": (("fixture-only，不构成实跑资格") if (sidecar or {}).get("tag") == "fixture"
                                  else "live-run 侧车证据")}
        if overlap:
            doc["p2_verdict"] = "inconclusive"
            doc["p2_basis"] = {**base, "reason": "freeze 时刻落在退出采样区间内：停止顺序不确定"}
        elif freeze is not None and (hi - freeze) > stop_ns:
            doc["p2_verdict"] = "not-satisfied"
            doc["p2_basis"] = {**base, "reason": f"退出确认晚于声明停止预算 {stop_budget_s}s"}
        elif post_exit_reqs > 0:
            doc["p2_verdict"] = "not-satisfied"
            doc["p2_basis"] = {**base, "reason": f"确认退出后仍有 {post_exit_reqs} 个新请求"}
        elif post_exit_growth is False:
            doc["p2_verdict"] = "not-satisfied"
            doc["p2_basis"] = {**base, "reason": "确认退出后活目录仍在增长"}
        elif post_exit_growth is None:
            doc["p2_verdict"] = "inconclusive"
            doc["p2_basis"] = {**base, "reason": "缺退出后增长观察窗（需侧车 post_exit 窗口）"}
        else:
            doc["p2_verdict"] = "satisfied"
            doc["p2_basis"] = base
    if not logs_t1:
        doc["unobservable"].append("l/logs/*.out|err: 归档未含 lane 日志（需现场/活目录才能采样增长与最后写入）")
    doc["unobservable"].extend([
        "oc_process_exit_ns: terminal-receipt.owned_processes_stopped 仅名单、l/owned-processes.jsonl 仅出生身份，无进程级结束时刻",
        "fsm_activity_stop_ns: l/logs/fsm.out 无时间戳行",
        "oc_tool_completion_ns: ledger 无独立工具完成事件（仅能以相邻请求 send_start 近似）",
    ])
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--watch", type=int, default=0, help="字节增长观察窗秒数（只读采样；0=不采样）")
    ap.add_argument("--sidecar", help="stop-witness-sidecar.py 输出（须绑定同 run）")
    ap.add_argument("--stop-budget-s", type=float, default=1620.0, help="声明停止预算（秒，P2 判定用）")
    ap.add_argument("--json", help="输出 JSON 路径（缺省 stdout）")
    args = ap.parse_args()
    doc = observe(Path(args.run_dir), args.watch, args.sidecar, args.stop_budget_s)
    text = json.dumps(doc, ensure_ascii=False, indent=1)
    if args.json:
        Path(args.json).write_text(text, encoding="utf-8")
        print(f"written {args.json}")
    else:
        print(text)


if __name__ == "__main__":
    main()
