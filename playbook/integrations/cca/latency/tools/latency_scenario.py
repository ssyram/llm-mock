"""Instrumented reserve-submit scenario (scenario-b shape) for gate-latency staging.

Reuses the frozen machinery read-only: run_context case lifecycle, UnitEnv,
GateRunner boundary, material preparation, ledger writers. Differences vs
frozen scenario_b: (1) instrumented runner installs the child probe + CCA_DEBUG;
(2) background ring pairs add graph-scale dimension without adding obligations;
(3) full service metrics ring dump is persisted before the service stops.
Assertions kept from scenario_b: no duplicate dispatch, accepted == obligations,
final witness drained, active <= workers, committed gate op identity.
"""
import threading
from collections import deque
from pathlib import Path

from cca_bench.unit_fixtures import Builder
from cca_bench.unit_tables import attach_service_stats, batch_targets, write_host_calls, write_requests

from cca_e2e99_v3 import op_metrics, run_context
from cca_e2e99_v3.gate_exec import gate_operation_rows
from cca_e2e99_v3.material import timed_worker_prepare

from instrumented_gate import install


def pool_graph(obligations, background_pairs, seed):
    builder = Builder("gate-latency-pool", seed)
    builder.singles(obligations)
    for index in range(background_pairs):
        builder.ring(2, "bg%d-" % index, "background")
    return builder.build()


def run_latency_case(out_root, home, seed, workers, batch, factor, background_pairs, arm="probe"):
    params = {"workers": workers, "batch": batch, "factor": factor,
              "background_pairs": background_pairs, "profile": "gate-latency", "seeds": [seed], "arm": arm}
    install(run_context, arm)
    obligations_count = workers * factor * batch
    artifact = pool_graph(obligations_count, background_pairs, seed)
    bundle = run_context.open_case(out_root, home, "gate-latency-%dw-%dbg" % (workers, background_pairs * 2),
                                   seed, params, artifact, para=workers, max_in_one_batch=batch)
    env, gate = bundle["env"], bundle["gate"]
    try:
        obligations = {env.by_name[name] for name in artifact.roles["target"]}
        queue, cond = deque(), threading.Condition()
        state = {"prepared": 0, "preparing": 0, "submitted": 0, "accepted": set(), "dispatched": set(),
                 "gate_rows": [], "reserve_rows": [], "problems": [], "errors": []}

        def prepare_batches(batches):
            prepared = []
            for item in batches:
                agent = env.bind(item)
                _, _, material_ns = timed_worker_prepare(env.cli, item["task_id"], agent)
                run_context.record_material(bundle, material_ns)
                prepared.append({"task_id": item["task_id"], "agent": agent, "targets": batch_targets(item)})
            return prepared

        def worker():
            while True:
                with cond:
                    while not queue:
                        if state["errors"] or obligations <= state["accepted"]:
                            return
                        cond.wait(timeout=0.5)
                    item = queue.popleft()
                try:
                    gate_record = gate.submit(item["task_id"], item["agent"])
                    committed = gate_operation_rows(env.workspace / "_cca_analysis/callgraph.db", item["task_id"])
                    if committed != ["gate-%s-1" % item["task_id"]]:
                        state["problems"].append({"task": item["task_id"], "committed": committed})
                    run_context.ledger_gate(bundle, gate_record, concurrency=workers,
                                            committed_op=committed[0] if committed else None)
                except Exception as error:  # noqa: BLE001 - recorded; loop unwinds via cond
                    with cond:
                        state["errors"].append("%s: %s" % (type(error).__name__, error))
                        cond.notify_all()
                    return
                with cond:
                    state["gate_rows"].append(gate_record)
                    state["submitted"] += 1
                    reports = (gate_record["payload"] or {}).get("reports", {})
                    state["accepted"].update(key for key, row in reports.items() if row.get("status") == "accepted")
                    with env.lock:
                        env.inflight -= 1
                    cond.notify_all()

        threads = [threading.Thread(target=worker, daemon=True) for _ in range(workers)]
        for thread in threads:
            thread.start()

        def main_reserve(operation, **kwargs):
            record = env.reserve(operation, batch=batch, **kwargs)
            run_context.ledger_write(bundle, record, concurrency="main", expected_operation=operation)
            batches = record["payload"].get("batches") or []
            with cond:
                state["reserve_rows"].append(record)
                state["dispatched"].update(_row_targets(record))
                state["preparing"] += len(batches)
            prepared = prepare_batches(batches)
            with cond:
                queue.extend(prepared)
                state["preparing"] -= len(prepared)
                state["prepared"] += len(prepared)
                cond.notify_all()
            return record

        main_reserve("main-fill", new=workers)
        serial = 0
        while obligations - state["dispatched"] and not state["errors"]:
            bundle["run"].check_deadline("main reserve loop")
            with env.lock:
                free = max(0, workers - env.inflight)
            record = (main_reserve("main-topup-%d" % serial, new=free) if free
                      else main_reserve("main-probe-%d" % serial, para=workers))
            if free and not record["payload"].get("batches") and not record["payload"].get("in_flight"):
                state["problems"].append({"dependency_blocked_with_undispatched":
                                          sorted(obligations - state["dispatched"])[:4]})
                break
            serial += 1
        with cond:
            while (state["submitted"] < state["prepared"] or state["preparing"]) and not state["errors"]:
                cond.wait(timeout=1.0)
        for thread in threads:
            thread.join(timeout=60)
        unexpected = state["dispatched"] - obligations
        if unexpected:
            state["problems"].append({"background_or_unexpected_dispatched": sorted(unexpected)[:4]})
        if state["accepted"] != obligations:
            state["problems"].append({"accepted": len(state["accepted"]), "obligations": len(obligations),
                                      "missing": sorted(obligations - state["accepted"])[:4],
                                      "unexpected": sorted(state["accepted"] - obligations)[:4]})
        dispatched = [key for row in state["reserve_rows"] for key in _row_targets(row)]
        if len(dispatched) != len(set(dispatched)):
            state["problems"].append({"duplicate_dispatch":
                                      sorted({k for k in dispatched if dispatched.count(k) > 1})[:4]})
        final = env.reserve("main-final-witness", para=workers, batch=batch)
        run_context.ledger_write(bundle, final, concurrency="main", expected_operation="main-final-witness")
        if final["payload"].get("batches") or final["payload"].get("in_flight"):
            state["problems"].append({"final_reserve_not_drained": len(final["payload"].get("batches") or [])})
        for row in state["reserve_rows"] + [final]:
            active = (row.get("payload") or {}).get("active")
            if active is not None and active > workers:
                state["problems"].append({"reserve_active_exceeded_para": active})
        if env.defects:
            state["problems"].append({"reserve_para_defects": env.defects[:4]})
        metrics_dump = env.cli.service_metrics()
        bundle["run"].payload("service-metrics-dump", metrics_dump or {"unavailable": True})
        quality = attach_service_stats(env.cli, env.cli.records)
        write_requests(bundle["run"], env.cli.records + gate.records)
        write_host_calls(bundle["run"], env.sandbox.calls())
        evidence = bundle["run"].payload("latency-evidence", {
            "workers": workers, "obligations": len(obligations), "batch": batch, "factor": factor,
            "background_pairs": background_pairs, "graph": artifact.stats,
            "registered_v": len(artifact.nodes), "registered_e": len(artifact.edges),
            "reserve_calls": len(state["reserve_rows"]) + 1, "gate_submissions": len(state["gate_rows"]),
            "accepted_targets": len(state["accepted"]), "undispatched": len(obligations - state["dispatched"]),
            "violations": state["problems"] or None, "material_ns": bundle["material_ns"],
            "preparation": env.preparation, "observation_arm": arm,
            "gate_command": gate.command, "stats": op_metrics.group_stats(bundle["ledger"])})
        if state["problems"]:
            raise RuntimeError("latency case violations: %s" % (state["problems"][:4],))
        result = run_context.close_case(bundle, {"workers": workers, "obligations": len(obligations),
                                                 "gate_submissions": len(state["gate_rows"]),
                                                 "reserve_calls": len(state["reserve_rows"]) + 1},
                                        {"evidence": evidence}, quality, {"preparation": env.preparation})
        result.update({"evidence": evidence, "cleanup_ns": bundle["cleanup_ns"]})
        return result
    except BaseException as error:  # noqa: BLE001 - failure receipt keeps original error verbatim
        receipt = run_context.fail_case(bundle, error)
        return {"receipt": receipt, "error": "%s: %s" % (type(error).__name__, error)}


def _row_targets(record):
    return [key for item in (record.get("payload") or {}).get("batches") or [] for key in batch_targets(item)]
