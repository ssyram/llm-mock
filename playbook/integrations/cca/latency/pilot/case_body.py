"""Pilot 正文：图→真实部署→Mock 控制器→一次投递→观察→停止→证据落盘。

生命周期契约：start_fsm/deploy/start_oc/create_root/deliver/watch/read_final 全部在
run_protected 内；任何阶段异常先尽力保现场（快照只读），再统一停本 lane 出生身份进程
与 marker 核实的自有服务（OC→Mock→service→FSM），cleanup 错误独立记录不掩首错。真实
面：Lane 私有部署、Main 经 OC bash 跑真实 cca_state.py、worker 真实 finish、常驻图服务
与 SQLite 权威、FSM 守卫。Mock 面仅模型回复与每任务等待（hold 锁外延迟）。
"""
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

from cca_bench import graph_csource, mock_protocol, workspace_isolation
from cca_bench.suites import mock_plan, mock_stop
from cca_bench.suites.mock_lane import Lane
from cca_bench.suites.mock_run import REPLY_SCRIPT
from cca_bench.unit_runner import ProductCLI
from cca_bench.scenarios import LEVELS

from pilot import attempt_associate, node_identity, probe_env
from pilot.failure_dump import _write_cleanup, dump_failure
from pilot.machine import PilotMachine
from pilot.service_stop import ServiceStopper
from pilot.worker_wait import PilotDeltaBook
from pilot.case_spec import GIB, pilot_budgets, pilot_level  # noqa: F401  兼容既有调用面


def run_protected(lane, workspace, calls_stream, body, scene_preserve):
    """body(holders) 全程受护；holders 可登记 controller 供清理。异常→先保现场再统一清。"""
    holders, primary, cleanup = {}, None, {"cleanup_errors": [], "unconfirmed": [], "stop": None}
    context = None
    try:
        context = body(holders)
    except BaseException as error:  # noqa: BLE001 - 首错原样保留，清理错误只记录
        primary = error
        try:
            cleanup["scene"] = scene_preserve(lane)
        except BaseException as scene_error:  # noqa: BLE001
            cleanup["cleanup_errors"].append("scene_preserve: %s: %s" % (type(scene_error).__name__, scene_error))
    finally:
        try:
            cleanup["stop"] = mock_stop.stop_processes(lane, ServiceStopper(workspace))
            cleanup["unconfirmed"] = cleanup["stop"].get("unconfirmed") or []
        except BaseException as error:  # noqa: BLE001
            cleanup["cleanup_errors"].append("stop_processes: %s: %s" % (type(error).__name__, error))
        controller = holders.get("controller")
        if controller is not None:
            try:
                controller.stop()
            except BaseException as error:  # noqa: BLE001
                cleanup["cleanup_errors"].append("controller: %s: %s" % (type(error).__name__, error))
        if calls_stream is not None:
            try:
                calls_stream.close()
            except BaseException as error:  # noqa: BLE001
                cleanup["cleanup_errors"].append("calls: %s: %s" % (type(error).__name__, error))
    if primary is not None:
        primary.cleanup = cleanup
        raise primary
    return context, cleanup


def reply_mount_command():
    """f1 根因：冻结 reply 无执行位，sh -c 裸路径 Permission denied；f2 教训：reply 失败
    只在 OC 侧留 500，本地无痕。改为挂本域 wrapper：透传协议，另落全量取证。"""
    wrapper = Path(__file__).resolve().parent / "reply_trace.py"
    return "%s %s" % (sys.executable, wrapper)


def run_pilot_case(home, out_root, spec, workers, batch, deadline_s, max_new_nodes, max_new_facts):
    home, run_dir = Path(home), Path(out_root) / "run"
    artifact = spec["artifact"]
    level = pilot_level(workers, batch, max_new_nodes)
    budgets = pilot_budgets(level, len(artifact.nodes), len(artifact.edges), deadline_s, max_new_nodes, max_new_facts)
    workspace = run_dir / "l" / "w"
    workspace_isolation.isolate_workspace(workspace, git=True)
    graph_csource.write_c_sources(artifact, workspace / "src")
    identity = node_identity.identity_map(home, artifact, batch)
    scope = {"source_scope": {"scan_roots": ["."], "exclusions": []}}
    if spec["mode"] == "entries":
        scope["entries"] = [{"id": identity["by_name"][name], "reason": "pilot entry: same-scope closure head"}
                            for name in spec["entries"]]
    scope_path = workspace / "scope.json"
    scope_path.write_text(json.dumps(scope, ensure_ascii=False), encoding="utf-8")
    tools = mock_plan.binaries()
    lane = Lane(f"pilot-{spec['mode']}-{spec['size_invariant']['seed']}", run_dir / "l", workspace,
                tools, workers, batch)
    probe = probe_env.install_probe_env(lane, run_dir)
    lane.prepare_dirs()
    calls = (run_dir / "controller-calls.jsonl").open("w", encoding="utf-8")
    root, deltas, machine_box = None, None, {}

    def body(holders):
        nonlocal root, deltas
        lane.start_fsm()
        lane.deploy(home)
        lane.start_oc()
        root = lane.create_root()
        bridge = None
        if spec["bridge"]:
            bridge = {"caller_id": identity["by_name"][spec["bridge"]["caller"]],
                      "callee_id": identity["by_name"][spec["bridge"]["callee"]],
                      "reason": "pilot bridge: closure member -> initially unreachable same-scope subgraph"}
        deltas = PilotDeltaBook(level, spec["size_invariant"]["seed"], len(artifact.nodes), len(artifact.edges),
                                budgets, bridge=bridge)

        def factory(ledger):
            machine_box["machine"] = PilotMachine(
                ledger, level, spec["size_invariant"]["seed"], budgets, deltas, workspace, root, lane.entry,
                on_call=lambda call: calls.write(json.dumps(call, ensure_ascii=False) + "\n"),
                scope_file=str(scope_path) if spec["mode"] == "entries" else None)
            return machine_box["machine"]

        holders["controller"] = mock_protocol.start_controller(run_dir=run_dir, machine_factory=factory)
        mount = lane.start_mock(holders["controller"].url, reply_mount_command())
        entry = lane.entry("analysis")
        delivered_ns = lane.deliver_once(machine_box["machine"].tag_line + "\n" + entry["prompt"])
        _watch(lane, machine_box["machine"], run_dir, budgets, deadline_s)
        final = _read_final(home, workspace, root)
        lane_ids = node_identity.lane_identity_map(workspace)
        return {"mount": mount, "delivered_ns": delivered_ns, "final": final, "lane_ids": lane_ids}

    def scene_preserve(lane):
        return _read_final(home, workspace, root) if root is not None else {"error": "no root session yet"}

    started = time.monotonic()
    try:
        context, cleanup = run_protected(lane, workspace, calls, body, scene_preserve)
    except BaseException as error:
        dump_failure(run_dir, error, machine_box)
        raise
    from pilot import pilot_checks
    machine = machine_box["machine"]
    bridge_exit_ns = None
    if deltas is not None and deltas.bridge_records:
        granted = {row["label"] for row in deltas.bridge_records if row["granted"]}
        bridge = [r for r in machine.workers.records() if r.get("delta", {}).get("label") in granted]
        bridge_exit_ns = attempt_associate.max_finish_exit_ns(
            run_dir / "probe", [r.get("task_id") for r in bridge], agents=[r.get("actor_id") for r in bridge])
    outcome = pilot_checks.evaluate(spec, identity, context["lane_ids"], machine, deltas,
                                    context["final"], cleanup, workers, bridge_exit_ns=bridge_exit_ns)
    outcome.update({"wall_s": round(time.monotonic() - started, 3), "delivered_ns": context["delivered_ns"],
                    "mount": context["mount"], "probe": probe, "binaries": tools, "root_session": root,
                    "budgets": budgets, "level": {"para": level.para, "batch": level.max_in_one_batch,
                                                  "delta_p": level.delta_p}, "cleanup": cleanup,
                    "watch_walk": getattr(machine, "watch_walk", None)})
    _dump(run_dir, machine, deltas, outcome)
    return outcome


def _watch(lane, machine, run_dir, budgets, deadline_s):
    from pilot.watch_walk import ArtifactWalk
    deadline = time.monotonic() + deadline_s
    # 槽排队守卫与 watch 超时用同一沿（monotonic 域）：预算内排队不等死，超预算先明确 fault。
    machine.bind_deadline_clock(time.monotonic_ns() + deadline_s * 1_000_000_000)
    # b8 首因：活 OC 快照 index.lock 瞬态删除与走查 stat 相撞的 ENOENT 只记竞态并下拍重测。
    walk = ArtifactWalk(run_dir, budgets["artifact_budget_bytes"])
    try:
        while machine.frozen_ns is None and not machine.main.done:
            time.sleep(0.5)
            if time.monotonic() > deadline:
                machine.freeze("timed_out", "pilot deadline reached before the terminal gate")
                return
            dead = [name for name, process in lane.processes.items() if not process.alive()]
            if dead:
                machine.freeze("owned_process_exited", "lane process exited mid-run: %s" % dead)
                return
            retrying = [key for key, value in lane.status().items() if isinstance(value, dict) and value.get("type") == "retry"]
            if retrying:
                machine.freeze("client_retry_observed", "OC retrying a request the mock did not fail: %s" % retrying[:4])
                return
            if walk.over_budget(walk.measure()):
                machine.freeze("artifact_budget_exhausted", "run directory exceeded artifact_budget_bytes")
                return
    finally:
        machine.watch_walk = walk.report()


def _read_final(home, workspace, root, lane=None):
    try:
        cli = ProductCLI(home, workspace, root, {"CCA_RESIDENT_REQUIRED": "1"})
        snapshot = cli.service_snapshot()
        if isinstance(snapshot, dict) and isinstance(snapshot.get("state"), dict):
            return {"state": snapshot["state"]}
    except Exception as error:  # noqa: BLE001 - 终态不可读照实记录，不造数
        return {"error": "%s: %s" % (type(error).__name__, error)}
    return {"error": "resident snapshot unavailable after run"}


def _dump(run_dir, machine, deltas, outcome):
    run_dir = Path(run_dir)
    records = machine.workers.records()
    (run_dir / "worker-records.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    (run_dir / "delta-records.json").write_text(json.dumps(deltas.records, ensure_ascii=False, indent=1), encoding="utf-8")
    (run_dir / "delta-budget.json").write_text(json.dumps(deltas.usage(), ensure_ascii=False), encoding="utf-8")
    (run_dir / "fsm-slots.json").write_text(
        json.dumps({"summary": machine.fsm_slot_summary(), "events": list(machine.fsm_slot_events)},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    (run_dir / "final-state.json").write_text(json.dumps(outcome, ensure_ascii=False, indent=1), encoding="utf-8")
    _write_cleanup(run_dir, {"cleanup": outcome.get("cleanup"), "unconfirmed": (outcome.get("cleanup") or {}).get("unconfirmed")})
