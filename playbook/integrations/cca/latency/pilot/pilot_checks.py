"""Pilot 终局断言与计数：一切判据取自真实回执（worker records、reserve 收据、权威快照）。

义务按最终权威图动态计算（entry 闭包内 active function；fullset=全部 active），
Analysis 与 EqClass 分别逐对象核，extern 不强加 Eq；桥前误派以“桥 worker 提交起点
（pre-commit 下界）→ 桥任务真实 finish 子进程退出（post-commit 上界）”窗口判定，
缺 probe 证据即未证；等待按单调持续时长校验，OS 超醒只记 overshoot 不算业务失败。
"""
from pilot.graph_spec import obligations

WAIT_TOLERANCE_NS = 250_000_000


def _final_obligations(state):
    nodes = state["nodes"]
    internal = {key for key, node in nodes.items()
                if node.get("kind") == "function" and node.get("classification") == "active"}
    entries = state.get("entries") or []
    roots = {item["id"] for item in entries} & internal
    if not roots:
        return internal
    edges = [(edge["caller"], edge["callee"]) for edge in state["raw_edges"].values()]
    reachable, changed = set(roots), True
    while changed:
        changed = False
        for caller, callee in edges:
            if caller in reachable and callee not in reachable and callee in internal:
                reachable.add(callee)
                changed = True
    return reachable


def evaluate(spec, identity, lane_ids, machine, deltas, final, stop, workers, bridge_exit_ns=None):
    records = machine.workers.records()
    problems, counts = [], {}
    if identity["by_name"] != lane_ids:
        problems.append({"identity_map_diverged": sorted(set(identity["by_name"].items()) ^ set(lane_ids.items()))[:4]})
    if machine.faults:
        problems.append({"first_fault": machine.faults[0]})
    for gate in ("analysis_final_gate_ns", "eqclass_final_gate_ns"):
        if gate not in machine.main.stats["timeline"]:
            problems.append({"missing_timeline": gate})
    state = None
    if "error" in (final or {}):
        problems.append({"final_state": final["error"]})
    else:
        state = final["state"]
    if state is not None:
        by_name = identity["by_name"]
        obligation = _final_obligations(state)
        for phase in ("analysis", "eqclass"):
            missing = obligation - set(state["accepted"][phase])
            if missing:
                problems.append({phase + "_obligations_unaccepted": sorted(missing)[:6]})
            if not state["accepted"][phase + "_final"]:
                problems.append({phase + "_final_deliverable_missing": True})
        if spec["mode"] == "entries":
            callee = by_name.get(spec["bridge"]["callee"])
            if callee is not None and callee not in obligation:
                problems.append({"bridge_edge_not_effective": callee})
        tasks = list(state["tasks"].values())
        unfinished = sum(1 for task in tasks if task["state"] != "finished")
        if unfinished:
            problems.append({"unfinished_tasks": unfinished})
        counts["final"] = {"nodes": len(state["nodes"]), "edges": len(state["raw_edges"]),
                           "final_obligation": len(obligation),
                           "accepted": {phase: len(state["accepted"][phase])
                                        for phase in ("analysis", "eqclass")},
                           "initial_spec_obligation": len({by_name[n] for n in obligations(spec)})}
    counts["bridge"] = _bridge_checks(spec, identity["by_name"], deltas, records, _target_facts(records),
                                      problems, bridge_exit_ns)
    counts["dispatch"] = _dispatch_checks(records, problems)
    counts["waits"] = _wait_checks(records, workers, problems)
    if (stop or {}).get("unconfirmed"):
        problems.append({"stop_unconfirmed": stop["unconfirmed"]})
    counts["phases"] = {phase: dict(kinds) for phase, kinds in machine.ledger.counts.items()}
    counts["reserves"] = machine.main.stats["reserves"]
    counts["attempts"] = dict(machine.workers.attempts)
    counts["inflight_peak"] = machine.main.stats["inflight_peak"]
    return {"status": "failed" if problems else "ok", "problems": problems, "counts": counts}


def _target_facts(records):
    facts = {}
    for record in records:
        for target in record.get("targets") or ():
            facts.setdefault((record.get("phase"), target), []).append(record["logical_task_tag"])
    return facts


def _dispatch_checks(records, problems):
    phaseless = sorted(record.get("logical_task_tag") for record in records if not record.get("phase"))
    if phaseless:
        problems.append({"record_missing_phase": phaseless[:6]})
    facts = _target_facts(records)
    duplicates = [{"phase": phase, "target": target, "labels": sorted(set(labels))}
                  for (phase, target), labels in sorted(facts.items()) if len(set(labels)) > 1]
    if duplicates:
        problems.append({"target_dispatched_twice": duplicates[:4]})
    return {"worker_count": len(records),
            "submitted": sum(1 for record in records if record.get("submitted")),
            "terminal_accepted": sum(1 for record in records if record.get("terminal_outcome") == "accepted"),
            "distinct_phase_target_count": len(facts)}


def _first_request(records, label):
    for record in records:
        if record.get("logical_task_tag") == label:
            return record.get("first_request_ns")
    return None


def _bridge_checks(spec, by_name, deltas, records, target_facts, problems, bridge_exit_ns=None):
    bridge = {"state": deltas.bridge_state, "records": deltas.bridge_records}
    if spec["mode"] != "entries":
        return bridge
    if deltas.bridge_state != "fired":
        problems.append({"bridge_not_fired": deltas.bridge_state})
        return bridge
    granted = {row["label"] for row in deltas.bridge_records if row["granted"]}
    bridge_records = [record for record in records if record.get("delta", {}).get("label") in granted]
    if not bridge_records:
        problems.append({"bridge_worker_record_missing": True})
        return bridge
    unreachable_ids = {by_name[name] for name in spec["unreachable"]}
    lower = min(record.get("submit_start_ns") or 0 for record in bridge_records)
    upper = bridge_exit_ns
    bridge["boundary"] = {"submit_start_ns": lower, "finish_exit_unix_ns": upper,
                          "basis": "worker submit_start (pre-commit lower) vs probe finish exit (post-commit upper)"}
    if upper is None:
        problems.append({"bridge_boundary_unproven": "no probe finish-exit evidence for the bridge task"})
        upper = lower
    violations, indeterminate, after = [], [], []
    for (phase, target), labels in sorted(target_facts.items()):
        if phase != "analysis" or target not in unreachable_ids:
            continue
        for label in sorted(set(labels)):
            first = _first_request(records, label)
            if first is None:
                continue
            if first < lower:
                violations.append({"target": target, "label": label, "first_request_ns": first})
            elif first <= upper:
                indeterminate.append({"target": target, "label": label, "first_request_ns": first})
            else:
                after.append({"target": target, "label": label})
    if violations:
        problems.append({"unreachable_dispatched_before_bridge": violations[:4]})
    if indeterminate:
        problems.append({"bridge_boundary_indeterminate": indeterminate[:4]})
    if not after:
        problems.append({"bridge_no_post_boundary_dispatch": "no unreachable target dispatched after the boundary"})
    bridge.update({"violations": violations, "indeterminate": indeterminate, "after_boundary": after,
                   "bridge_terminal_ns": max(record.get("terminal_ns") or 0 for record in bridge_records)})
    return bridge


def _wait_checks(records, workers, problems):
    waited, overshoots = [], []
    if len(records) < 2:
        problems.append({"not_enough_workers_for_independent_waits": len(records)})
    for record in records:
        label = record.get("logical_task_tag")
        missing = [key for key in ("wait_planned_ns", "wait_start_ns", "wait_end_ns", "wait_actual_mono_ns",
                                   "submit_start_ns", "terminal_ns") if record.get(key) is None]
        if record.get("terminal_outcome") != "accepted":
            missing.append("terminal_outcome=accepted")
        if missing:
            problems.append({"attempt_incomplete": label, "missing": missing})
            continue
        waited.append(record)
        planned, mono = record["wait_planned_ns"], record["wait_actual_mono_ns"]
        if not 500_000_000 <= planned <= 3_000_000_000:
            problems.append({"planned_wait_out_of_range": label, "planned_ns": planned})
        if mono <= 0:
            problems.append({"no_actual_wait": label, "mono_ns": mono})
        if not record.get("first_request_ns", 0) <= record["wait_start_ns"] <= record["wait_end_ns"] <= record["terminal_ns"]:
            problems.append({"wait_window_out_of_order": label})
        if mono - planned > WAIT_TOLERANCE_NS:
            overshoots.append({"label": label, "overshoot_ns": mono - planned})
    if len(waited) < min(2, workers):
        problems.append({"wait_windows_missing": len(waited)})
    overlap = max((min(a["wait_end_ns"], b["wait_end_ns"]) - max(a["wait_start_ns"], b["wait_start_ns"])
                  for a in waited for b in waited if a is not b), default=None)
    if len(waited) >= 2 and (overlap is None or overlap <= 0):
        problems.append({"no_real_wait_overlap": overlap})
    return {"wait_count": len(waited), "overshoots": overshoots, "max_pairwise_overlap_ns": overlap,
            "waits": [{"label": record["logical_task_tag"], "planned_ns": record.get("wait_planned_ns"),
                       "mono_ns": record.get("wait_actual_mono_ns"),
                       "start_ns": record["wait_start_ns"], "end_ns": record["wait_end_ns"]}
                      for record in waited]}
