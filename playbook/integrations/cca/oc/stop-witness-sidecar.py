#!/usr/bin/env python3
"""真实 witness 只读侧车：复用本 run owned-processes 出生身份，采样活目录增长与真实退出。

契约：
- 身份核验：ps lstart 与 owned 记录一致才判 alive；不一致=identity_mismatch（pid 复用），不判退出；
- 退出只记采样区间 [last_alive_ns, first_confirmed_exit_ns]（wall），不捏造精确退出 ns；
- 增长窗绑定同次活 run（输出带 run_dir/run_identity），归档/复制的字节不变不能补正证；
- P8 优先 OC 原生 completed parts 时间（--oc-url 容错读取，字段形状不合记 null，不猜）；
- 绝不 kill 任何进程；只读。--tag fixture 标记测试数据，不构成实跑资格。
用法：
  python3 stop-witness-sidecar.py --run-dir R --owned R/l/owned-processes.jsonl \
      [--watch-root R/l/logs] [--interval 0.3] [--max-samples 40] [--name-filter oc] \
      [--oc-url http://127.0.0.1:P --session S --directory D] [--tag fixture] --out sidecar.json
"""
import argparse
import json
import subprocess
import time
import urllib.request
from pathlib import Path


def lstart(pid):
    try:
        out = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() or None


def sample_sizes(root):
    out = {}
    if root and Path(root).is_dir():
        for path in sorted(Path(root).rglob("*")):
            if path.is_file():
                out[str(path.relative_to(root))] = path.stat().st_size
    return out


def oc_last_completed_part(url, session, directory):
    """容错读取 OC 原生消息里最后 completed 工具 part 时间；形状不合返回 None，不猜字段。
    实测真实形状(离线 db 副本验证): part.state 是对象 {status, time:{start,end}}；同时容忍扁平形状。
    """
    try:
        req = urllib.request.Request(f"{url}/session/{session}/message?directory={directory}")
        with urllib.request.urlopen(req, timeout=3) as resp:
            body = json.loads(resp.read() or b"{}")
    except Exception:
        return None, "oc endpoint unreachable/shape unknown"
    best = None
    items = body if isinstance(body, list) else body.get("messages") or body.get("data") or []
    for msg in items:
        for part in (msg.get("parts") or []) if isinstance(msg, dict) else []:
            if not (isinstance(part, dict) and part.get("type") == "tool"):
                continue
            state, times = part.get("state"), []
            if isinstance(state, dict):
                if state.get("status") in ("completed", "success"):
                    t = state.get("time") or {}
                    if isinstance(t, dict):
                        times = [t.get("end"), t.get("start")]
            elif state in ("completed", "success"):
                times = [part.get(k) for k in ("time", "completedAt", "endTime")]
            for v in times:
                if isinstance(v, (int, float)):
                    best = max(best or 0, v)
    return best, None if best is not None else "oc completed-tool part time field not found in payload"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--owned", required=True)
    ap.add_argument("--watch-root")
    ap.add_argument("--interval", type=float, default=0.3)
    ap.add_argument("--max-samples", type=int, default=40)
    ap.add_argument("--name-filter", help="只跟踪该名字的 owned 进程（如 oc）")
    ap.add_argument("--oc-url"); ap.add_argument("--session"); ap.add_argument("--directory")
    ap.add_argument("--post-exit-s", type=float, default=10.0, help="全退后继续采样增长窗（秒，P2退出后增长证据）")
    ap.add_argument("--tag", default="live")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    owned = [json.loads(l) for l in Path(args.owned).read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.name_filter:
        owned = [e for e in owned if e.get("name") == args.name_filter]
    track = {e["pid"]: {"name": e.get("name"), "birth": e.get("birth"), "last_alive_ns": None,
                        "first_confirmed_exit_ns": None, "identity_mismatch": False} for e in owned}
    growth_start, growth_end, growth_window_ns = None, None, None
    oc_success = {"time": None, "sample": None, "at_ns": None}   # 最后一次成功 probe(后续失败不覆盖)
    oc_error = {"note": "not requested", "sample": None}          # 最后一次失败原因(与成功分立)
    started_ns = time.time_ns()
    samples = 0
    all_exit_at = None
    exit_sizes = None
    while samples < args.max_samples:
        now = time.time_ns()
        samples += 1
        for pid, rec in track.items():
            current = lstart(pid)
            if current is None:
                if rec["last_alive_ns"] is not None and rec["first_confirmed_exit_ns"] is None:
                    rec["first_confirmed_exit_ns"] = now      # 仅区间上界：上次存活≤退出<本次确认
                continue
            if rec["birth"] is not None and current != (rec["birth"] or "").strip():
                rec["identity_mismatch"] = True
                continue
            rec["last_alive_ns"] = now
        sizes = sample_sizes(args.watch_root)
        if growth_start is None:
            growth_start = sizes
        growth_end, growth_window_ns = sizes, now - started_ns
        if args.oc_url and args.session and samples % 5 == 1:
            got, note = oc_last_completed_part(args.oc_url, args.session, args.directory or args.run_dir)
            if got is not None:
                oc_success = {"time": got, "sample": samples, "at_ns": now}
            else:
                oc_error = {"note": note, "sample": samples}
        alive_any = any(r["last_alive_ns"] is not None and r["first_confirmed_exit_ns"] is None
                        and not r["identity_mismatch"] for r in track.values())
        if track and not alive_any and samples >= 3:
            if all_exit_at is None:
                all_exit_at = now
                exit_sizes = sizes
            if (now - all_exit_at) / 1e9 >= args.post_exit_s:
                break
        elif alive_any:
            all_exit_at = None
        time.sleep(args.interval)
    delta = {k: (growth_end or {}).get(k, 0) - (growth_start or {}).get(k, 0) for k in (growth_end or {})}
    post_exit_delta = None
    if all_exit_at is not None and growth_end is not None and exit_sizes is not None:
        post_exit_delta = {k: (growth_end or {}).get(k, 0) - exit_sizes.get(k, 0) for k in (growth_end or {})}
    doc = {
        "run_dir": str(Path(args.run_dir).resolve()), "tag": args.tag, "live_run": args.tag == "live",
        "clock_domain": "wall_ns（采样时刻 time.time_ns）", "samples": samples, "interval_s": args.interval,
        "per_pid": {str(pid): rec for pid, rec in track.items()},
        "exit_intervals_ns_wall": {str(pid): [rec["last_alive_ns"], rec["first_confirmed_exit_ns"]]
                                   for pid, rec in track.items()
                                   if rec["first_confirmed_exit_ns"] is not None and not rec["identity_mismatch"]},
        "growth": {"root": args.watch_root, "window_ns": growth_window_ns, "bytes_delta": delta,
                   "quiescent": all(v == 0 for v in delta.values()) if delta else None,
                   "note": "绑定同次活 run 采样；归档/复制副本不可补正证"},
        "post_exit": {"observe_s": args.post_exit_s if all_exit_at is not None else None,
                      "all_exited_at_ns_wall": all_exit_at,
                      "bytes_delta_after_exit": post_exit_delta,
                      "quiescent_after_exit": (all(v == 0 for v in post_exit_delta.values())
                                                if post_exit_delta else None),
                      "note": "全退后继续采样窗口；作为 P2 退出后增长证据"},
        "oc_completed_parts": {
            "last_tool_part_time": oc_success["time"],
            "last_success": oc_success if oc_success["time"] is not None else None,
            "last_error": None if oc_error["note"] == "not requested" else oc_error,
            "note": None if oc_success["time"] is not None else oc_error["note"],
            "clock_domain": "OC API 原生时间字段（wall），与采样钟分列",
            "semantics": "last_tool_part_time=最后一次成功probe保留(关闭后失败不覆盖)；离线db副本恢复不属于本字段",
        },
    }
    Path(args.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"written {args.out}")


if __name__ == "__main__":
    main()
