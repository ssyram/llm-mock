"""entries 桥前后义务的真实 CLI 功能依据（无 OC 层，真 init/reserve/finish/接受链）。

真实链：真实 cca_state.py init（scope 携 entries）落权威 → 桥前 reserve 派的批次不得
含不可达侧 → 指定闭包任务经真实 finish 的现行 findings 通道提交桥边 → 桥后 reserve 实
际派发原不可达目标 → 真实 finish 接受。判据全部取自真实回执与权威快照，不做计划层
推断。
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap, FROZEN_HOME  # noqa: E402

bootstrap()
from cca_bench import graph_csource, state_preparation, unit_host  # noqa: E402
from cca_bench.unit_runner import ProductCLI  # noqa: E402
from cca_bench.worker_material import draft_text  # noqa: E402
from pilot import node_identity  # noqa: E402
from pilot.graph_spec import build_graph, obligations  # noqa: E402
from pilot.service_stop import ServiceStopper  # noqa: E402

SESSION = "pilot-entries-cli"


def init_with_entries(tmp, spec, batch):
    """真实 init：源码 + scope(entries) → cca_state.py init 子进程。"""
    home = Path(FROZEN_HOME)
    workspace = Path(tmp) / "ws"
    fsm = Path(tmp) / "fsm"
    identity = node_identity.identity_map(home, spec["artifact"], batch)
    config = state_preparation.sandbox_config(home, workspace, workspace / "src", SESSION, 2, batch)
    sandbox = unit_host.start_fsm(fsm, config)
    graph_csource.write_c_sources(spec["artifact"], workspace / "src")
    scope = {"source_scope": {"scan_roots": ["."], "exclusions": []},
             "entries": [{"id": identity["by_name"][name], "reason": "pilot entry: same-scope closure head"}
                         for name in spec["entries"]]}
    scope_path = workspace / "scope.json"
    scope_path.write_text(json.dumps(scope), encoding="utf-8")
    command = [sys.executable, str(home / "scripts/cca_state.py"), "init", "--session", SESSION,
               "--agent", "main", "--workspace", str(workspace), "--source-root", str(workspace / "src"),
               "--scope-file", str(scope_path), "--operation", "bench-init-entries"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=600,
                            env=state_preparation.clean_env({"FSM_DATA_DIR": str(fsm)}))
    if result.returncode != 0:
        raise RuntimeError("init(entries) failed: %s" % (result.stdout + result.stderr)[-800:])
    return workspace, fsm, sandbox, identity


def finish_task(cli, sandbox, batch, operation, findings=None):
    agent = "bw-%s" % operation
    bound = sandbox.consume(agent)
    if bound != batch["task_id"]:
        raise AssertionError("sandbox bound %s != reserved %s" % (bound, batch["task_id"]))
    task_dir = Path(str(cli.run("get-task-context", ["--task-id", batch["task_id"]], agent=agent,
                                expected_outcome="expected_rejection")["payload"].get("task_dir") or ""))
    if not task_dir.is_dir():
        raise AssertionError("task package dir missing for %s" % batch["task_id"])
    payload = cli.run("get-task-context", ["--task-id", batch["task_id"]], agent=agent)["payload"]
    findings_path = task_dir / "findings.json"
    findings_path.write_text(json.dumps(findings or {"edges": []}), encoding="utf-8")
    for target in payload["targets"]:
        (task_dir / target["draft_file"]).write_text(draft_text(target), encoding="utf-8")
    record = cli.run("finish", ["--task-id", batch["task_id"], "--input", str(findings_path)],
                     agent=agent, operation=operation)
    status = (record.get("payload") or {}).get("status")
    if status != "accepted":
        raise AssertionError("finish %s -> %s: %s" % (operation, status,
                                                      json.dumps(record.get("payload"))[:400]))
    return {target["id"] if isinstance(target, dict) else target for target in payload["targets"]}


def batches_targets(cli, phase="analysis"):
    record = cli.run("reserve", ["--phase", phase, "--para", "4", "--max-in-one-batch", "4"],
                     operation="t-reserve-%d" % time.monotonic_ns())
    batches = (record.get("payload") or {}).get("batches") or []
    return batches, record


def test_entries_bridge_before_and_after():
    spec = build_graph("entries", 1, 10)
    with tempfile.TemporaryDirectory(prefix="pilot-entries-cli-") as tmp:
        workspace, fsm, sandbox, identity = init_with_entries(tmp, spec, 4)
        stopper = ServiceStopper(workspace)
        try:
            cli = ProductCLI(Path(FROZEN_HOME), workspace, SESSION,
                             {"FSM_DATA_DIR": str(fsm), "CCA_RESIDENT_REQUIRED": "1",
                              "HOME": str(Path(tmp) / "home"), "TMPDIR": tmp})
            (Path(tmp) / "home").mkdir(exist_ok=True)
            cli.run("get-next", ["--phase", "analysis"], operation=None)
            state = cli.service_snapshot()["state"]
            assert state["entries"], "entries 必须真实落入权威"
            by_name = identity["by_name"]
            unreachable_before = {by_name[name] for name in spec["artifact"].nodes
                                  if name not in obligations(spec)}
            bridge_caller, bridge_callee = by_name[spec["bridge"]["caller"]], by_name[spec["bridge"]["callee"]]
            accepted, dispatched, bridged = set(), set(), False
            for _round in range(12):
                batches, _record = batches_targets(cli)
                for batch in batches:
                    package = cli.run("get-task-context", ["--task-id", batch["task_id"]], agent="probe",
                                      expected_outcome="expected_rejection")["payload"] or {}
                    targets = {target.get("id") for target in package.get("targets") or ()}
                    if not targets:
                        raise AssertionError("真实任务包无目标: %s" % batch["task_id"])
                    if not bridged:
                        assert not (targets & unreachable_before), \
                            "桥前不得派发不可达侧: %s" % sorted(targets & unreachable_before)
                    if not bridged and bridge_caller in targets:
                        finish_task(cli, sandbox, batch, "t-bridge", findings={
                            "edges": [{"caller": bridge_caller, "callee": bridge_callee,
                                       "reason": "pilot bridge edge via real findings channel",
                                       "check": "edge-check called: pilot bridge edge"}],
                            "self_check": {bridge_caller: "edge-adding-check done: edges complete under current context"}})
                        bridged = True
                    else:
                        finish_task(cli, sandbox, batch, "t-%s" % batch["task_id"])
                    accepted |= targets
                    dispatched |= targets
                if bridged and (dispatched & unreachable_before):
                    break
            assert bridged, "指定桥任务（含桥 caller 的批次）必须被真实派发"
            assert dispatched & unreachable_before, "桥后原不可达目标必须实际进入派发: %s" % sorted(dispatched)
            assert accepted & unreachable_before, "桥后原不可达目标必须经真实 finish 接受"
            state = cli.service_snapshot()["state"]
            accepted_final = set(state["accepted"]["analysis"])
            assert bridge_callee in accepted_final, "接受集必须含桥 callee"
            assert not (accepted_final & unreachable_before) - dispatched, "不得凭空接受"
        finally:
            stopper.stop_owned_service()
            sandbox.stop()


def run():
    test_entries_bridge_before_and_after()
    print("PASS test_entries_bridge_before_and_after")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
