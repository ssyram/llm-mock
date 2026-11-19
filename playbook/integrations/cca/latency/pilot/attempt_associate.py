"""逐次计时关联：worker attempt × probe 子进程 × 服务 request_end，全按可验证 ID 配对。

键：probe entry 的 argv（cca_state.py finish --task-id T --agent A）→ worker record 的
(task_id, agent)；probe http span 的 wire request_id → service.log request_end 行。不做
行序/时序假设：乱序、重复（同 attempt 多次 finish／重写重交）全序列保留，缺项为 null
并计数。时钟域不混算：probe perf_ns 仅进程内差值有效；probe/controller/service 的
unix_ns 同机墙钟可对齐；summary 只报各域内差值与覆盖率，未知残差不归 IO。
"""
import json
from pathlib import Path

FIELDS = ("label", "session", "attempt", "task_id", "agent", "phase", "kind", "target_count",
          "wait_planned_ns", "wait_start_ns", "wait_end_ns", "wait_actual_ns",
          "submit_start_ns", "terminal_ns", "finish_processes", "service_ends",
          "probe_missing", "service_debug_missing")

WORKER_GATE_MODES = ("batch", "eqclass-batch", "eqclass-cycle", "analysis-batch", "analysis-cycle")
GATE_MODES = WORKER_GATE_MODES + ("analysis-functions", "analysis-final", "eqclass-final", "prepare")


def _jsonl(path):
    file = Path(path)
    if not file.is_file():
        return []
    rows = []
    for line in file.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows


def _argv_fields(argv):
    """argv 可为全量（新 probe：[script, args...]）或 args-only（旧 probe：argv[0]缺失）。
    身份优先级：argv 内 --task-id/--agent 显式 flag；否则 gate 形态用 env agent。"""
    items = list(argv)
    script = items.pop(0) if items and (items[0].endswith(".py") or "/" in items[0]) else None
    fields = {"command": None, "task_id": None, "agent": None, "mode": None, "script": None}
    if script is None and items and items[0] in GATE_MODES:
        fields["command"], fields["mode"] = "gate", items[0]
    elif script:
        fields["script"] = Path(script).name
        fields["command"] = fields["script"] + (" " + items[0] if items else "")
        if fields["script"] == "cca_gate.py" and items:
            fields["mode"] = items[0]
    for index, item in enumerate(items):
        if item == "--task-id" and index + 1 < len(items):
            fields["task_id"] = items[index + 1]
        if item == "--agent" and index + 1 < len(items):
            fields["agent"] = items[index + 1]
    return fields


def load_probes(probe_dir):
    """提交子进程表：cca_state.py finish（argv --task-id/--agent）与 cca_gate.py 守卫
    （无 argv 身份，用 env FSM_AGENT_ID＝entry.agent 匹配 worker actor）两类都收。"""
    finishes = {}
    for path in sorted(Path(probe_dir).glob("probe-*.jsonl")) if Path(probe_dir).is_dir() else []:
        rows = _jsonl(path)
        entry = next((row for row in rows if row.get("event") == "entry"), None)
        if not entry:
            continue
        try:
            argv = json.loads(entry.get("argv") or "[]")
        except ValueError:
            argv = []
        fields = _argv_fields(argv)
        command, mode = fields["command"] or "", fields["mode"]
        is_finish = "finish" in command
        # worker 提交门：全量 argv（script 名 cca_gate.py）或旧 args-only（command=="gate"）；
        # mode 必须是 worker 提交模式，非 worker mode（analysis-functions 等）仍排除。
        is_gate_submit = (mode in WORKER_GATE_MODES
                          and (fields.get("script") == "cca_gate.py" or command == "gate"))
        if not (is_finish or is_gate_submit):
            continue
        spans = [row for row in rows if row.get("event") == "http_span"]
        exit_row = next((row for row in rows if row.get("event") == "exit"), None)
        agent = fields["agent"] or entry.get("agent")
        finishes.setdefault((fields["task_id"], agent), []).append({
            "pid": entry.get("pid"), "mode": mode, "command": command or "cca_gate.py",
            "entry_unix_ns": entry.get("unix_ns"),
            "exit_unix_ns": (exit_row or {}).get("unix_ns"),
            "cpu_s": ((exit_row or {}).get("cpu_s", 0) - entry.get("cpu_s", 0)) or None,
            "rpc": [{"request_id": span.get("request_id"), "client_ns": (
                span["recv_ns"] - span["send_ns"]) if span.get("recv_ns") is not None else None,
                "bytes": span.get("bytes")} for span in spans if span.get("channel") == "rpc"],
            "fsm_span_count": sum(1 for span in spans if span.get("channel") == "fsm")})
    return finishes


def load_service_ends(service_log):
    ends = {}
    for row in _jsonl(service_log):
        if row.get("component") == "cca_service" and row.get("event") == "request_end":
            ends.setdefault(row.get("request_id"), []).append({
                "request_id": row.get("request_id"),
                "duration_ns": int(row["duration_s"] * 1e9) if row.get("duration_s") is not None else None,
                "lock_wait_ns": int(row["lock_wait_s"] * 1e9) if row.get("lock_wait_s") is not None else None,
                "lock_held_ns": int(row["lock_hold_s"] * 1e9) if row.get("lock_hold_s") is not None else None,
                "method": row.get("method"), "command": row.get("command"), "operation": row.get("operation")})
    return ends


def attempt_rows(run_dir):
    run_dir = Path(run_dir)
    records = json.loads((run_dir / "worker-records.json").read_text(encoding="utf-8")) \
        if (run_dir / "worker-records.json").is_file() else []
    finishes = load_probes(run_dir / "probe")
    service_logs = sorted((run_dir / "l" / "w").glob("_cca_analysis/service.log")) \
        if (run_dir / "l" / "w").is_dir() else []
    ends = load_service_ends(service_logs[0]) if service_logs else {}
    rows = []
    for record in records:
        agent = record.get("actor_id") or record.get("agent")
        processes = list(finishes.get((record.get("task_id"), agent), []))
        processes += [process for (task, key), group in finishes.items()
                      if task is None and key == agent for process in group]
        processes.sort(key=lambda process: process.get("entry_unix_ns") or 0)
        matched_ends = []
        for process in processes:
            for span in process["rpc"]:
                matched_ends.extend(ends.get(span["request_id"], []))
        row = {field: record.get(field) for field in ("label", "session", "attempt", "task_id", "agent",
                                                      "phase", "kind", "target_count") if field in record}
        row.update({field: record.get(field) for field in ("wait_planned_ns", "wait_start_ns", "wait_end_ns",
                                                           "wait_actual_ns", "submit_start_ns", "terminal_ns")})
        row["kind"] = record.get("task_kind", record.get("kind"))
        row["target_count"] = len(record.get("targets") or ())
        row["finish_processes"] = processes
        row["service_ends"] = matched_ends
        row["probe_missing"] = not processes
        row["service_debug_missing"] = not matched_ends
        rows.append(row)
    return rows


def max_finish_exit_ns(probe_dir, task_ids=None, agents=None):
    """提交子进程退出（unix ns）最大值——桥 commit 后上界的真实证据（task 或 agent 匹配）。"""
    wanted_tasks = {task for task in (task_ids or ()) if task}
    wanted_agents = {agent for agent in (agents or ()) if agent}
    exits = [process["exit_unix_ns"] for (task, agent), group in load_probes(probe_dir).items()
             if (task in wanted_tasks or (task is None and agent in wanted_agents))
             for process in group if process.get("exit_unix_ns")]
    return max(exits) if exits else None


def summarize(rows):
    waited = [row for row in rows if row.get("wait_start_ns")]
    overlaps = []
    for index, left in enumerate(waited):
        for right in waited[index + 1:]:
            overlaps.append(min(left["wait_end_ns"], right["wait_end_ns"])
                            - max(left["wait_start_ns"], right["wait_start_ns"]))
    rpc_client = [span["client_ns"] for row in rows for process in row["finish_processes"]
                  for span in process["rpc"] if span["client_ns"] is not None]
    service_wall = [end["duration_ns"] for row in rows for end in row["service_ends"]
                    if end["duration_ns"] is not None]
    return {"attempt_count": len(rows), "wait_count": len(waited),
            "wait_overlap_ns": overlaps, "probe_missing_count": sum(1 for row in rows if row["probe_missing"]),
            "service_debug_missing_count": sum(1 for row in rows if row["service_debug_missing"]),
            "finish_rpc_client_ns": rpc_client, "finish_service_wall_ns": service_wall,
            "finish_cpu_s": [process["cpu_s"] for row in rows for process in row["finish_processes"]
                             if process["cpu_s"] is not None],
            "clock_domains": {"probe_perf": "per-process monotonic (deltas only)",
                              "controller/wait/service_at": "unix wall ns (same machine)",
                              "residual_policy": "unclassified residuals stay null; never reported as IO"}}


def write_timing(run_dir):
    rows = attempt_rows(run_dir)
    summary = summarize(rows)
    run_dir = Path(run_dir)
    with (run_dir / "attempt-timing.jsonl").open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    (run_dir / "timing-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"rows": len(rows), "summary": summary}
