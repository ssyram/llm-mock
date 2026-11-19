"""f4 返工直接测试：真实数据全链关联＋真实生产者 phase 全路径。

不手造待测字段：计时验证用 f4 真实 run 副本（probe/service.log/worker-records 原样
copy，只读原件）；phase 验证用真实 controller 驱动 PilotWorkerBook 从真实任务包读包
落 phase→保存 JSON→pilot_checks 全路径，负例仅在真实产出记录上做最小变异。
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap, FROZEN_HOME  # noqa: E402

bootstrap()
from cca_bench import mock_protocol  # noqa: E402
from cca_bench.suites.mock_faults import Injection  # noqa: E402
from dataclasses import replace  # noqa: E402
from cca_bench.scenarios import LEVELS  # noqa: E402
from pilot import attempt_associate, pilot_checks  # noqa: E402
from pilot.machine import PilotMachine  # noqa: E402
from pilot.worker_wait import PilotDeltaBook  # noqa: E402

F4_RUN = Path(os.environ.get("CCA_F4_RUN") or "/nonexistent")
if not F4_RUN.is_dir():
    raise SystemExit(
        "CCA_F4_RUN 未设置或不存在（f4 真实 run 副本属私有证据不随包迁移，"
        "需显式指向旧实验域 .pi/r/f4/run 的可读副本）"
    )
LEVEL = replace(LEVELS["mock-0"], delta_p=0.0, new_node_cap=0, new_edge_cap=0, retract_edge_cap=0)
BUDGETS = {"deadline_s": 60, "max_requests": 500, "max_worker_steps": 500, "max_new_nodes": 0,
           "max_new_facts": 0}


def test_f4_real_artifacts_associate_fully():
    with tempfile.TemporaryDirectory(prefix="f4-assoc-") as tmp:
        run_dir = Path(tmp) / "run"
        (run_dir / "l" / "w" / "_cca_analysis").mkdir(parents=True)
        shutil.copytree(F4_RUN / "probe", run_dir / "probe")
        shutil.copy(F4_RUN / "worker-records.json", run_dir / "worker-records.json")
        shutil.copy(F4_RUN / "l" / "w" / "_cca_analysis" / "service.log",
                    run_dir / "l" / "w" / "_cca_analysis" / "service.log")
        rows = attempt_associate.attempt_rows(run_dir)
        assert len(rows) == 7
        for row in rows:
            assert not row["probe_missing"], "f4 gate 提交子进程必须可配（agent=FSM_AGENT_ID）"
            assert not row["service_debug_missing"], "request_id 桥必须接通 service request_end"
            process = row["finish_processes"][0]
            assert process["mode"] == "batch" and process["cpu_s"] is not None
            assert process["rpc"] and process["rpc"][0]["request_id"], "rpc span 必须带 wire request_id"
            assert process["rpc"][0]["client_ns"] is not None and process["rpc"][0]["client_ns"] > 0
            end = row["service_ends"][0]
            assert end["duration_ns"] and end["lock_wait_ns"] is not None and end["lock_held_ns"] is not None
            assert end["method"] == "gate" and end["request_id"] == process["rpc"][0]["request_id"]
        summary = attempt_associate.summarize(rows)
        assert summary["probe_missing_count"] == 0 and summary["service_debug_missing_count"] == 0
        assert len(summary["finish_rpc_client_ns"]) == 7 and len(summary["finish_service_wall_ns"]) == 7
        assert len(summary["finish_cpu_s"]) == 7 and all(value > 0 for value in summary["finish_cpu_s"])


def _drive_worker(client, machine, workspace, session, label, phase, targets):
    task_id = "task-%s" % label
    context_dir = workspace / "_cca_analysis" / "tasks" / task_id
    context_dir.mkdir(parents=True, exist_ok=True)
    package = {"task_id": task_id, "phase": phase, "analysis_type": "normal" if phase == "analysis" else "eqclass",
               "is_cycle": False, "mode": "normal", "task_dir": str(context_dir),
               "config": {"workspace": str(workspace), "session": "ses_root"},
               "targets": [{"id": key, "draft_file": "fn-%s.md" % key, "input_ref": "r-%s" % key}
                            for key in targets],
               "target_inputs": {"r-%s" % key: {"analysis_base": {"content": "eq 行为基线 %s" % key}}
                                  for key in targets},
               "scc": {"token": "t", "member_count": len(targets)}}
    context = context_dir / "context.json"
    context.write_text(json.dumps(package), encoding="utf-8")
    machine.workers.expect(label, phase)
    payload = {"session_id": session, "tag": {"role": "worker", "phase": phase, "task": label, "kind": "batch"},
               "tools_count": 7, "tool_names": ["bash", "read", "write"], "system_head": "bench",
               "messages_count": 3, "user_count": 1, "request_bytes": 10, "trailing": []}
    last = None

    def decide(result):
        nonlocal last
        body = {**payload, "last_tool_result": result, "script_start_epoch_ns": time.time_ns()}
        last = body
        request = urllib.request.Request(client.url + "/decide", method="POST",
                                         data=json.dumps({"payload": body}).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read())

    import hashlib

    def result_of(call_id, text):
        return {"toolCallId": call_id, "isError": False, "text": text,
                "text_sha256": hashlib.sha256(text.encode()).hexdigest()}

    decision = decide(None)
    issued = [decision["id"]]
    decision = decide(result_of(issued[-1], json.dumps(
        {"const_vars": {"session_id": "ses_root", "context_file": str(context),
                        "agent_id": session, "task_id": task_id}})))
    issued.append(decision["id"])
    decision = decide(result_of(issued[-1], context.read_text()))
    issued.append(decision["id"])
    while not machine.workers.by_session[session].terminal:
        text = ('{"status":"ready"}' if decision["name"].startswith("fsm_fsm_submit")
                else '{"current_state":"%s"}' % ("B_EXIT" if "transition" in decision["name"] else "S_default"))
        decision = decide(result_of(issued[-1], text))
        if decision.get("action") == "tool":
            issued.append(decision["id"])
    return last


def test_phase_produced_from_real_package_through_saved_records():
    with tempfile.TemporaryDirectory(prefix="f4-phase-") as tmp:
        workspace = Path(tmp) / "ws"
        deltas = PilotDeltaBook(LEVEL, 3, 10, 6, BUDGETS)
        box = {}

        def factory(ledger):
            box["machine"] = PilotMachine(ledger, LEVEL, 3, BUDGETS, deltas, workspace, "ses_root",
                                          lambda phase: {"enter_fsm": {}, "prompt": "x"}, inject=Injection())
            return box["machine"]

        controller = mock_protocol.start_controller(run_dir=None, machine_factory=factory)
        try:
            client = type("C", (), {"url": controller.url})()
            _drive_worker(client, box["machine"], workspace, "ses_w1", "w1", "analysis", ["tA"])
            _drive_worker(client, box["machine"], workspace, "ses_w2", "w2", "eqclass", ["tA"])
            records = box["machine"].workers.records()
            saved = Path(tmp) / "worker-records.json"
            saved.write_text(json.dumps(records), encoding="utf-8")
            loaded = json.loads(saved.read_text())
            phases = {record["logical_task_tag"]: record.get("phase") for record in loaded}
            assert phases == {"w1": "analysis", "w2": "eqclass"}, phases
            problems = []
            pilot_checks._dispatch_checks(loaded, problems)
            assert not problems, "跨 phase 同目标合法: %s" % problems
            duplicate = [dict(loaded[0]), {**loaded[0], "logical_task_tag": "w1b", "session_id": "ses_w1b"}]
            problems2 = []
            pilot_checks._dispatch_checks(duplicate, problems2)
            assert any("target_dispatched_twice" in problem for problem in problems2), "同 phase 真重复必须红"
            phaseless = [dict(loaded[0])]
            del phaseless[0]["phase"]
            problems3 = []
            pilot_checks._dispatch_checks(phaseless, problems3)
            assert any("record_missing_phase" in problem for problem in problems3), "缺 phase 必须硬错"
            replay = [dict(loaded[0]), dict(loaded[0])]
            problems4 = []
            pilot_checks._dispatch_checks(replay, problems4)
            assert not any("target_dispatched_twice" in problem for problem in problems4), "同 task 回放不重计"
        finally:
            controller.stop()


def run():
    for name, case in sorted({key: value for key, value in globals().items() if key.startswith("test_")}.items()):
        case()
        print("PASS %s" % name)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
