"""fsm 槽策略功能测试（真实 controller HTTP + PilotMachine + PilotWorkerBook）。

场景一：两个不同 session 同名 fsm 工具互斥且身份不串；持槽者带回该次 toolCallId 真实
结果才释放；传输重放（同指纹）既不释放也不偷槽（旧冻结语义在重放时会先释放再重排）。
场景二/三/四见 test_fsm_slot_guard.py（预算界/fakeclock/伪造 id/中止清理）。
"""
import json
import sys
import threading
import time
import urllib.request
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap  # noqa: E402

bootstrap()
from cca_bench import mock_protocol  # noqa: E402
from cca_bench.suites.mock_faults import Injection  # noqa: E402
from cca_bench.scenarios import LEVELS  # noqa: E402
from pilot.machine import PilotMachine  # noqa: E402
from pilot.worker_wait import PilotDeltaBook  # noqa: E402

LEVEL = replace(LEVELS["mock-0"], delta_p=0.0, new_node_cap=0, new_edge_cap=0, retract_edge_cap=0,
                sleep_s_range=(0.05, 0.15))
SUBMIT = "fsm_fsm_submit_self_check"
ROOT = "ses_pilot_root"


def budgets(deadline_s):
    return {"deadline_s": deadline_s, "max_requests": 500, "max_worker_steps": 500,
            "max_new_nodes": 0, "max_new_facts": 0}


def make_context(workspace, label):
    task_id = "task-%s" % label
    task_dir = workspace / "_cca_analysis" / "tasks" / task_id
    task_dir.mkdir(parents=True, exist_ok=True)
    package = {"task_id": task_id, "phase": "analysis", "analysis_type": "normal", "is_cycle": False,
               "mode": "normal", "task_dir": str(task_dir),
               "config": {"workspace": str(workspace), "session": ROOT},
               "targets": [{"id": "f-%s" % label, "draft_file": "fn-%s.md" % label}],
               "target_inputs": {}, "scc": {"token": "tok", "member_count": 1}}
    path = task_dir / "context.json"
    path.write_text(json.dumps(package), encoding="utf-8")
    return path


def payload_for(session, label, result):
    return {"session_id": session, "tag": {"role": "worker", "phase": "analysis", "task": label, "kind": "batch"},
            "tools_count": 7, "tool_names": ["bash", "read", "write"], "system_head": "bench pilot",
            "system_tail": "", "messages_count": 3, "user_count": 1, "request_bytes": 100,
            "script_start_epoch_ns": time.time_ns(), "trailing": [], "last_tool_result": result}


def result_of(call_id, text):
    import hashlib
    return {"toolCallId": call_id, "toolName": "x", "isError": False, "content_head": text[:200],
            "text": text, "text_chars": len(text),
            "text_sha256": hashlib.sha256(text.encode()).hexdigest()}


class Client:
    def __init__(self, url, timeout=30):
        self.url, self.timeout = url, timeout

    def decide(self, payload, timeout=None):
        request = urllib.request.Request(self.url + "/decide", method="POST",
                                         data=json.dumps({"payload": payload}).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout or self.timeout) as response:
            return json.loads(response.read())


class AsyncDrive:
    """后台驱动一个 worker 到首个 fsm_fsm_submit_self_check；末次 decide 会停在槽等待。"""

    def __init__(self, client, box, workspace, session, label):
        self.client, self.box, self.workspace, self.session, self.label = \
            client, box, workspace, session, label
        self.decision, self.payload, self.error, self.last_payload = None, None, None, None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        try:
            self.decision, self.payload = drive_to_submit(
                self.client, self.box, self.workspace, self.session, self.label,
                on_send=lambda payload: setattr(self, "last_payload", payload))
        except BaseException as error:  # noqa: BLE001
            self.error = error


def drive_to_submit(client, box, workspace, session, label, on_send=None):
    """推进到剧本首个 fsm_fsm_submit_self_check（PRODUCT_TAIL[0]），返回决策与发它时的 payload。"""
    context = make_context(workspace, label)
    box["machine"].workers.expect(label, "analysis")
    task_id = "task-%s" % label
    result = None
    for _ in range(32):
        payload = payload_for(session, label, result)
        if on_send is not None:
            on_send(payload)
        decision = client.decide(payload)
        assert decision.get("action") == "tool", decision
        if decision["name"] == SUBMIT:
            return decision, payload
        name = decision["name"]
        if name == "fsm_fsm_get_state":
            text = json.dumps({"const_vars": {"session_id": ROOT, "context_file": str(context),
                                              "agent_id": "ag-%s" % session, "task_id": task_id}})
        elif name == "read":
            text = context.read_text(encoding="utf-8")
        elif name.startswith("fsm_fsm_submit"):
            text = '{"status":"ready"}'
        elif "transition" in name:
            text = '{"current_state":"B_EXIT"}'
        elif name == "fsm_exit_fsm":
            text = '{"current_state":"S_default"}'
        else:
            text = '{"current_state":"S_default"}'
        result = result_of(decision["id"], text)
    raise AssertionError("never reached %s for %s" % (SUBMIT, label))


def start_machine(tmp_base, deadline_s):
    workspace = Path(tmp_base) / ("ws-%s" % deadline_s)
    box = {}

    def factory(ledger):
        box["machine"] = PilotMachine(ledger, LEVEL, 42, budgets(deadline_s),
                                      PilotDeltaBook(LEVEL, 42, 10, 6, budgets(deadline_s)),
                                      workspace, ROOT, lambda phase: {"enter_fsm": {}, "prompt": "x"},
                                      inject=Injection())
        return box["machine"]

    controller = mock_protocol.start_controller(run_dir=None, machine_factory=factory)
    return controller, box, workspace


def events_for(machine, tool):
    return [event for event in machine.fsm_slot_events if event["tool"] == tool]


def test_exclusion_release_and_replay_no_steal(tmp_base):
    controller, box, workspace = start_machine(tmp_base, 600)
    try:
        client, machine = Client(controller.url), box["machine"]
        decision_a, payload_a = drive_to_submit(client, box, workspace, "ses_w1", "w1")
        assert machine.fsm_busy[SUBMIT][0] == "ses_w1", machine.fsm_busy
        waiter = AsyncDrive(client, box, workspace, "ses_w2", "w2")
        time.sleep(0.25)
        assert waiter.thread.is_alive() and waiter.decision is None, "同名工具必须互斥：w2 不得在 w1 持槽期拿到决策"
        assert machine.fsm_busy[SUBMIT][0] == "ses_w1"
        replay = client.decide(payload_a)
        assert replay["id"] == decision_a["id"], "同指纹重放必须回缓存决策"
        time.sleep(0.2)
        assert waiter.thread.is_alive() and waiter.decision is None, "重放（结果 id 是上一步的）不得释放/偷槽"
        assert machine.fsm_busy[SUBMIT][0] == "ses_w1"
        assert not [e for e in events_for(machine, SUBMIT) if e["stage"] == "released"], "释放只能由真实结果触发"
        advance = client.decide(payload_for("ses_w1", "w1", result_of(decision_a["id"], '{"status":"ready"}')))
        assert advance.get("action") == "tool", advance
        waiter.thread.join(timeout=5)
        assert waiter.decision is not None and waiter.decision["name"] == SUBMIT, waiter.error or waiter.decision
        assert waiter.decision["id"] != decision_a["id"] and waiter.decision["id"].startswith("w2."), \
            "回执身份不串：w2 拿到的是自己的 call id"
        stages = [event["stage"] for event in events_for(machine, SUBMIT)]
        assert "acquired" in stages and "released" in stages and "queued" in stages, stages
        released = [e for e in events_for(machine, SUBMIT) if e["stage"] == "released"]
        assert released[-1]["session"] == "ses_w1" and released[-1]["call_id"] == decision_a["id"]
        acquired_w2 = [e for e in events_for(machine, SUBMIT) if e["stage"] == "acquired" and e["session"] == "ses_w2"]
        assert acquired_w2 and acquired_w2[-1]["replay"] is False and acquired_w2[-1]["waited_ms"] >= 200
        client.decide(payload_for("ses_w1", "w1", result_of(decision_a["id"], '{"status":"ready"}')))
        assert "fsm_fsm_try_transition" not in machine.fsm_busy or \
            machine.fsm_busy["fsm_fsm_try_transition"][0] == "ses_w1", "持槽回执重放不得释放新持槽"
        assert machine.faults == [] and machine.frozen_ns is None
        summary = machine.fsm_slot_summary()
        assert summary["events"] == len(machine.fsm_slot_events) and summary["busy"][SUBMIT]["session"] == "ses_w2"
    finally:
        controller.stop()


def run():
    import tempfile
    with tempfile.TemporaryDirectory(prefix="pilot-slot-test-") as tmp:
        test_exclusion_release_and_replay_no_steal(tmp)
        print("PASS test_exclusion_release_and_replay_no_steal")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
