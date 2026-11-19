"""Associate per-gate stage timings for one finished latency-case run dir.

Inputs (all inside the mirrored run dir): ops/ops.jsonl (parent RTT ledger),
probe/probe-*.jsonl (child stamps + http spans), ws/_cca_analysis/service.log
(CCA_DEBUG lines: cca_service request_end carries the wire request_id),
fsm/calls.jsonl (sandbox server-side FSM walls), payloads/service-metrics-dump
(service ring; gate entries pair with request_end lines by completion order).
Missing inputs produce null fields and a missing-count, never zero. Stages are
reported side by side without summing overlapping ones (client service-RPC wall
contains service wall; lock_held excludes host time by construction).
"""
import csv
import json
import sys
from pathlib import Path

FIELDS = ("request_id", "agent", "task_id", "committed_op", "rtt_ns", "spawn_to_entry_ns",
          "child_init_ns", "fsm_client_ns", "service_rpc_client_ns", "service_wall_ns",
          "service_lock_wait_ns", "service_lock_held_ns", "service_host_ns", "exit_tail_ns",
          "child_cpu_ns", "child_local_ns", "comm_residual_ns", "archive_wall_ns",
          "probe_missing", "service_debug_missing", "ring_missing", "response_code")


def _load_jsonl(path):
    file = Path(path)
    rows, bad = [], 0
    if not file.is_file():
        return rows, bad
    for line in file.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            bad += 1
    return rows, bad


def parse_probe_events(run_dir):
    probes = {}
    for path in sorted(Path(run_dir, "probe").glob("probe-*.jsonl")) if Path(run_dir, "probe").is_dir() else []:
        rows = _load_jsonl(path)[0]
        spans = [r for r in rows if r.get("event") == "http_span"]
        entry = next((r for r in rows if r.get("event") == "entry"), None)
        exit_ = next((r for r in rows if r.get("event") == "exit"), None)
        if entry:
            agent = entry.get("agent")
            probes.setdefault(agent, []).append(
                {"pid": entry.get("pid"), "entry": entry, "exit": exit_, "spans": spans})
    return probes


def parse_service_log(run_dir):
    ends, archives, order = {}, [], []
    for row in _load_jsonl(Path(run_dir, "ws/_cca_analysis/service.log"))[0]:
        if row.get("component") == "cca_service" and row.get("event") == "request_end":
            key = row.get("request_id")
            ends[key] = row
            if row.get("method") == "gate":
                order.append(key)
        elif row.get("component") == "cca_submission" and row.get("event") == "archive_begin":
            archives.append(row)
    return ends, order, archives


def pair_ring(dump, gate_request_end_order):
    ring = [entry for entry in (dump or {}).get("requests", []) if entry.get("method") == "gate"]
    pairs = {}
    for index, key in enumerate(gate_request_end_order):
        pairs[key] = ring[index] if index < len(ring) else None
    return pairs, len(gate_request_end_order) - len(ring) if len(gate_request_end_order) > len(ring) else 0


def _to_ns(seconds):
    return int(seconds * 1e9) if isinstance(seconds, (int, float)) else None


def _window_call_walls(calls, agent, start, end):
    walls, matched = [], 0
    for call in calls:
        if agent and ("agent_id=%s" % agent) not in str(call.get("path", "")):
            continue
        begin, finish = call.get("start_perf_ns"), call.get("end_perf_ns")
        if begin is None or finish is None:
            continue
        if begin >= start and finish <= end:
            walls.append(finish - begin)
            matched += 1
    return walls, matched


def gate_stage_rows(run_dir):
    ops = _load_jsonl(Path(run_dir, "ops/ops.jsonl"))[0]
    gates = [r for r in ops if r.get("command") == "gate-batch"]
    probes = parse_probe_events(run_dir)
    ends, gate_order, archives = parse_service_log(run_dir)
    dump = None
    dump_path = Path(run_dir, "payloads/service-metrics-dump")
    if dump_path.is_file():
        dump = json.loads(dump_path.read_text(encoding="utf-8"))
    ring_pairs, ring_short = pair_ring(dump, gate_order)
    calls = _load_jsonl(Path(run_dir, "fsm/calls.jsonl"))[0]
    rows = []
    for gate in gates:
        agent, start, end = gate.get("agent"), gate.get("actual_start_ns"), gate.get("full_response_ns")
        probe = None
        for candidate in probes.get(agent, []):
            entry_perf = candidate["entry"].get("perf_ns")
            if entry_perf is not None and start <= entry_perf <= end:
                probe = candidate
                break
        service_span, fsm_walls = None, []
        if probe:
            for span in probe["spans"]:
                if span.get("channel") == "fsm" and span.get("send_ns", 0) >= start:
                    fsm_walls.append(span.get("recv_ns") - span.get("send_ns")
                                     if span.get("recv_ns") is not None else None)
                elif span.get("channel") == "rpc":
                    service_span = span
        end_line = ends.get((service_span or {}).get("request_id"))
        ring = ring_pairs.get((service_span or {}).get("request_id"))
        archive = next((a for a in archives if a.get("operation") == gate.get("operation_id")), None)
        entry, exit_ = (probe or {}).get("entry"), (probe or {}).get("exit")
        child_span_total = ((exit_ or {}).get("perf_ns", 0) - (entry or {}).get("perf_ns", 0)) or None
        fsm_total = sum(w for w in fsm_walls if w is not None) if any(w is not None for w in fsm_walls) else None
        rpc_client = (service_span.get("recv_ns") - service_span.get("send_ns")
                      if service_span and service_span.get("recv_ns") is not None else None)
        service_wall = _to_ns(end_line.get("duration_s")) if end_line else _to_ns(ring.get("wall_s")) if ring else None
        row = {"request_id": gate.get("request_id"), "agent": agent, "task_id": gate.get("task_id"),
               "committed_op": gate.get("operation_id"), "rtt_ns": gate.get("rtt_ns"),
               "spawn_to_entry_ns": entry.get("perf_ns") - start if entry else None,
               "child_init_ns": (probe["spans"][0].get("send_ns") - entry.get("perf_ns"))
               if probe and probe["spans"] and entry else None,
               "fsm_client_ns": fsm_total,
               "service_rpc_client_ns": rpc_client, "service_wall_ns": service_wall,
               "service_lock_wait_ns": _to_ns(end_line.get("lock_wait_s")) if end_line else None,
               "service_lock_held_ns": _to_ns(end_line.get("lock_hold_s")) if end_line else None,
               "service_host_ns": _to_ns(ring.get("host_s")) if ring else None,
               "exit_tail_ns": end - exit_.get("perf_ns") if exit_ else None,
               "child_cpu_ns": int((exit_.get("cpu_s", 0) - entry.get("cpu_s", 0)) * 1e9)
               if exit_ and entry and exit_.get("cpu_s") is not None else None,
               "child_local_ns": (child_span_total - (fsm_total or 0) - (rpc_client or 0))
               if child_span_total and (fsm_total is not None or rpc_client is not None) else child_span_total,
               "comm_residual_ns": (rpc_client - service_wall) if rpc_client is not None and service_wall is not None else None,
               "archive_wall_ns": None, "probe_missing": probe is None,
               "service_debug_missing": end_line is None,
               "ring_missing": ring_pairs.get((service_span or {}).get("request_id"), "absent") in (None, "absent"),
               "response_code": gate.get("response_code")}
        rows.append(row)
    return rows, {"gate_rows": len(gates), "ring_order_short": ring_short,
                  "probe_files": sum(len(v) for v in probes.values())}


def summarize(rows):
    numeric = [f for f in FIELDS if f.endswith("_ns")]
    stats = {}
    for field in numeric:
        values = [r[field] for r in rows if isinstance(r.get(field), (int, float))]
        values.sort()
        if not values:
            stats[field] = {"count": 0, "mean": None, "p50": None, "p95": None, "max": None}
            continue
        stats[field] = {"count": len(values), "mean": sum(values) / len(values),
                        "p50": values[len(values) // 2],
                        "p95": values[min(len(values) - 1, int(len(values) * .95))],
                        "max": values[-1]}
    flags = {flag: sum(1 for r in rows if r.get(flag)) for flag in
             ("probe_missing", "service_debug_missing", "ring_missing")}
    return {"gate_count": len(rows), "stage_stats_ns": stats, "missing_counts": flags}


def write_stages(run_dir, out_dir):
    rows, meta = gate_stage_rows(run_dir)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "gate-stages.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    document = {"run_dir": str(run_dir), "meta": meta, "summary": summarize(rows)}
    (out / "gate-stages-summary.json").write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding="utf-8")
    return document


if __name__ == "__main__":
    print(json.dumps(write_stages(sys.argv[1], Path(sys.argv[1]) / "stages"), ensure_ascii=False, indent=1))
