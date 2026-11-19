"""Mock 执行层等待的 adapter 关键路径（真实 controller HTTP + PilotMachine + PilotWorkerBook）。

证明：两个 worker 会话的 0.5–3s 等待在真实 ThreadingHTTPServer 上并发重叠（不被决策
锁串行）；同活会话传输重放（同指纹）不重睡；同任务新会话＝新 attempt 且重抽；编译后的
剧本无 bash sleep 步、首写稿步前等待。全部走真实 /decide HTTP 端点。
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

LEVEL = replace(LEVELS["mock-0"], delta_p=0.0, new_node_cap=0, new_edge_cap=0, retract_edge_cap=0)
BUDGETS = {"deadline_s": 60, "max_requests": 500, "max_worker_steps": 500,
           "max_new_nodes": 0, "max_new_facts": 0}
ROOT = "ses_pilot_root"


def make_context(workspace, task_id, targets):
    task_dir = workspace / "_cca_analysis" / "tasks" / task_id
    task_dir.mkdir(parents=True, exist_ok=True)
    package = {"task_id": task_id, "phase": "analysis", "analysis_type": "normal", "is_cycle": False,
               "mode": "normal", "task_dir": str(task_dir),
               "config": {"workspace": str(workspace), "session": ROOT},
               "targets": [{"id": key, "draft_file": "fn-%s.md" % key} for key in targets],
               "target_inputs": {}, "scc": {"token": "tok", "member_count": len(targets)}}
    path = task_dir / "context.json"
    path.write_text(json.dumps(package), encoding="utf-8")
    return path, package


def payload_for(session, label, result):
    body = {"session_id": session, "tag": {"role": "worker", "phase": "analysis", "task": label, "kind": "batch"},
            "tools_count": 7, "tool_names": ["bash", "read", "write"], "system_head": "bench pilot",
            "system_tail": "", "messages_count": 3, "user_count": 1, "request_bytes": 100,
            "script_start_epoch_ns": time.time_ns(), "trailing": [], "last_tool_result": result}
    return body


def result_of(call_id, text):
    return {"toolCallId": call_id, "toolName": "x", "isError": False, "content_head": text[:200],
            "text": text, "text_chars": len(text),
            "text_sha256": __import__("hashlib").sha256(text.encode()).hexdigest()}


class Client:
    def __init__(self, url):
        self.url = url

    def decide(self, payload):
        request = urllib.request.Request(self.url + "/decide", method="POST",
                                         data=json.dumps({"payload": payload}).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read())


def drive_worker(client, machine_box, workspace, session, label, targets):
    task_id = "task-%s" % label
    context, _ = make_context(workspace, task_id, targets)
    machine_box["machine"].workers.expect(label, "analysis")
    issued, last_payload = [], None

    def roundtrip(result):
        nonlocal last_payload
        payload = payload_for(session, label, result)
        last_payload = payload
        started = time.time_ns()
        decision = client.decide(payload)
        return decision, time.time_ns() - started

    decision, _ = roundtrip(None)
    issued.append(decision["id"])
    const = json.dumps({"const_vars": {"session_id": ROOT, "context_file": str(context),
                                       "agent_id": "ag-%s" % session, "task_id": task_id}})
    decision, _ = roundtrip(result_of(issued[-1], const))
    issued.append(decision["id"])
    decision, first_write = roundtrip(result_of(issued[-1], context.read_text()))
    issued.append(decision["id"])
    assert decision["name"] == "write", "首个正文步必须是写稿（等待挂在它上面）"
    if first_write < 400_000_000:
        raise AssertionError("first-write decision returned too fast: %d ns (wait not in hold?)" % first_write)
    state = machine_box["machine"].workers.by_session[session]
    while not state.terminal:
        decision, _ = roundtrip(result_of(issued[-1], '{"status":"ready"}'
                                          if decision["name"].startswith("fsm_fsm_submit") else
                                          '{"current_state":"%s"}' % ("B_EXIT" if "transition" in decision["name"]
                                                                      else "S_default")))
        if decision.get("action") == "tool":
            issued.append(decision["id"])
    return issued, last_payload


def test_two_waits_overlap_replay_and_attempt(tmp_base):
    workspace = Path(tmp_base) / "ws"
    deltas = PilotDeltaBook(LEVEL, 42, 10, 6, BUDGETS)
    box = {}

    def factory(ledger):
        box["machine"] = PilotMachine(ledger, LEVEL, 42, BUDGETS, deltas, workspace, ROOT,
                                      lambda phase: {"enter_fsm": {}, "prompt": "x"}, inject=Injection())
        return box["machine"]

    controller = mock_protocol.start_controller(run_dir=None, machine_factory=factory)
    try:
        client = Client(controller.url)
        first_done, second_done = threading.Event(), threading.Event()
        results = {}

        def runner(session, label, targets, done):
            results[label] = drive_worker(client, box, workspace, session, label, targets)
            done.set()

        threads = [threading.Thread(target=runner, args=("ses_w1", "w1", ["f1"], first_done)),
                   threading.Thread(target=runner, args=("ses_w2", "w2", ["f2"], second_done))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
        assert all(not thread.is_alive() for thread in threads), "worker drive timed out"
        machine = box["machine"]
        records = {record["logical_task_tag"]: record for record in machine.workers.records()}
        waits = {label: record for label, record in records.items()
                 if record.get("wait_start_ns") and record.get("wait_end_ns")}
        assert len(waits) == 2, "两个会话各等一次：%s" % sorted(waits)
        left, right = waits["w1"], waits["w2"]
        overlap = min(left["wait_end_ns"], right["wait_end_ns"]) - max(left["wait_start_ns"], right["wait_start_ns"])
        assert overlap > 0, "两个独立等待必须实测重叠，overlap=%d" % overlap
        for record in waits.values():
            assert 500_000_000 <= record["wait_planned_ns"] <= 3_000_000_000
            assert abs(record["wait_actual_ns"] - record["wait_planned_ns"]) < 250_000_000
        for record in records.values():
            tools = [step.tool for step in machine.workers.by_session[record["session_id"]].steps]
            assert "bash" not in tools or all(
                "sleep" not in str(step.args_template) for step in machine.workers.by_session[record["session_id"]].steps), \
                "剧本不得含 bash sleep 步"
        # 传输重放：同指纹请求返回缓存决策，不再产生等待、不拋协议异常
        before = dict(left)
        replay = client.decide(results["w1"][1])
        assert replay.get("action") in ("tool", "text")
        assert left.get("wait_start_ns") == before.get("wait_start_ns"), "重放不得重睡"
        # 新会话同任务＝新 attempt＝重抽
        machine.workers.expect("w1", "analysis")
        drive_worker(client, box, workspace, "ses_w1b", "w1", ["f1"])
        re_run = [record for record in machine.workers.records() if record["session_id"] == "ses_w1b"][0]
        assert re_run["attempt"] == 2 and re_run.get("wait_start_ns"), "新 attempt 必须再等"
        assert machine.workers.attempts[left["logical_label"]] == 2, machine.workers.attempts
        assert len(machine.faults) == 0, machine.faults
    finally:
        controller.stop()


def run():
    import tempfile
    with tempfile.TemporaryDirectory(prefix="pilot-wait-test-") as tmp:
        test_two_waits_overlap_replay_and_attempt(tmp)
        print("PASS test_two_waits_overlap_replay_and_attempt")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
