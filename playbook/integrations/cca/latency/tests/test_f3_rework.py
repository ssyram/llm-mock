"""f3 首错返工直接测试：原字节 req8 确定性重放＋意外异常围栏。

原件：.pi/r/f3/run/reply-trace/stdin-*.json（f3 真实 8 请求的完整原始载荷，受保护——
测试只在进程内读入喂给真实入口，不打印原文；仅核 stdinHash 完整性）。重放经真实
controller（工厂与 case_body 同形：不传 inject）＋真实 mount 命令（wrapper→冻结
reply）。修复前症状＝RemoteDisconnected 裸断连；修复后 req8 应恢复 reserve bash 决策，
意外异常应回协议可见错误并冻结、落 ledger 首错。
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap, FROZEN_HOME  # noqa: E402

bootstrap()
from cca_bench import mock_protocol  # noqa: E402
from cca_bench.suites.mock_faults import Injection  # noqa: E402
from pilot import case_body  # noqa: E402
from pilot.machine import PilotMachine  # noqa: E402
from pilot.worker_wait import PilotDeltaBook  # noqa: E402

TRACE = Path(os.environ.get("CCA_F3_TRACE") or "/nonexistent")
if not TRACE.is_dir():
    raise SystemExit(
        "CCA_F3_TRACE 未设置或不存在（f3 原始 reply-trace 属私有证据不随包迁移，"
        "需显式指向旧实验域 .pi/r/f3/run/reply-trace 的可读副本）"
    )
REQ8_SHA16 = "bf1e129eba880934"
EXPECTED_TOOLS = ["fsm_enter_fsm", "fsm_fsm_get_state", "bash",
                  "fsm_fsm_submit_self_check", "fsm_fsm_try_transition", "fsm_fsm_get_state"]


def stdin_files():
    files = sorted(TRACE.glob("stdin-*.json"), key=lambda path: int(path.stem.split("-")[1]))
    assert len(files) == 8, "f3 原件应为 8 份 stdin: %d" % len(files)
    return files


def build_controller(run_dir, workspace, session):
    level = case_body.pilot_level(2, 4, 2)
    budgets = case_body.pilot_budgets(level, 10, 3, 900, 2, 4)
    deltas = PilotDeltaBook(level, 1, 10, 3, budgets)
    box = {}

    def factory(ledger):   # 与 case_body 同形：不传 inject（这正是 f3 首错的触发形态）
        box["machine"] = PilotMachine(ledger, level, 1, budgets, deltas, workspace, session,
                                      lambda phase: {"enter_fsm": {"name": "n", "vars": {}}, "prompt": "x"},
                                      on_call=None, scope_file=None)
        return box["machine"]

    controller = mock_protocol.start_controller(run_dir=run_dir, machine_factory=factory)
    return controller, box, lambda: [json.loads(line) for line in (Path(run_dir) / "mock-ledger.jsonl")
                                     .read_text().splitlines()]


def wrapper_env(controller_url, trace_dir, probe_dir):
    from pilot.probe_env import PROBE_SOURCE_DIR
    from cca_bench.suites.mock_run import REPLY_SCRIPT
    environment = dict(os.environ)
    environment.update({"MOCK_CONTROLLER_URL": controller_url, "CCA_DEBUG": "1",
                        "CCA_GATE_PROBE_DIR": str(probe_dir), "CCA_REPLY_SCRIPT": str(REPLY_SCRIPT),
                        "CCA_REPLY_TRACE_DIR": str(trace_dir), "PYTHONPATH": str(PROBE_SOURCE_DIR)})
    return environment


def run_reply(environment, payload_bytes):
    return subprocess.run(["sh", "-c", case_body.reply_mount_command()], input=payload_bytes,
                          capture_output=True, timeout=60, cwd="/tmp", env=environment)


def test_req8_original_bytes_now_decide_normally():
    files = stdin_files()
    req8_bytes = files[7].read_bytes()
    assert hashlib.sha256(req8_bytes).hexdigest()[:16] == REQ8_SHA16, "req8 原件完整性"
    with tempfile.TemporaryDirectory(prefix="f3-rw-") as tmp:
        root = Path(tmp)
        probe, trace = root / "probe", root / "reply-trace"
        probe.mkdir()
        controller, box, ledger_rows = build_controller(str(root / "run"), root / "ws",
                                                        "ses_e1cab262affeEArrkYXkp8Gxws")
        environment = wrapper_env(controller.url, trace, probe)
        try:
            seen_tools = []
            for index, path in enumerate(files[:7]):
                done = run_reply(environment, path.read_bytes())
                assert done.returncode == 0, "reply exit %d: %s" % (done.returncode, done.stderr[-200:])
                head = done.stdout.decode("utf-8", "replace")[:220]
                assert "RemoteDisconnected" not in head, "第 %d 请求不得再裸断连: %s" % (index + 1, head)
                assert "controller_handler_error" not in head, "修复后不得再触发围栏: %s" % head
                found = re.search(r'"name": "(fsm_[a-z_]+|bash)"', head)
                if index == 0:
                    assert "bench mock run" in head, "req1 title 决策"
                else:
                    seen_tools.append(found.group(1) if found else head[:60])
            assert seen_tools == EXPECTED_TOOLS, "req2-7 必须与 f3 决策序列一致: %s" % seen_tools
            final = run_reply(environment, req8_bytes)
            head = final.stdout.decode("utf-8", "replace")[:220]
            assert '"name": "bash"' in head, "req8 应恢复 A_LOOP 首个 reserve bash 决策: %s" % head
            rows = ledger_rows()
            assert not box["machine"].faults, box["machine"].faults
            assert box["machine"].requests == 8
            assert sum(1 for row in rows if row.get("event") == "request") == 8, "controller 应记录 8 次 decide"
        finally:
            controller.stop()


def test_unexpected_error_fenced_visible_and_frozen():
    with tempfile.TemporaryDirectory(prefix="f3-fence-") as tmp:
        root = Path(tmp)
        (root / "probe").mkdir()
        controller, box, ledger_rows = build_controller(str(root / "run"), root / "ws", "ses_fence")
        machine = box["machine"]
        original_step = machine.main.step

        def exploding_step(payload):
            raise RuntimeError("injected-unexpected")

        machine.main.step = exploding_step
        try:
            request = urllib.request.Request(controller.url + "/decide", method="POST",
                                             data=json.dumps({"payload": {"session_id": "ses_fence",
                                                                          "tag": {"role": "main", "phase": "analysis",
                                                                                  "task": "main", "kind": "main"},
                                                                          "tools_count": 3, "tool_names": ["bash"],
                                                                          "system_head": "bench",
                                                                          "messages_count": 2, "user_count": 1,
                                                                          "trailing": []}}).encode(),
                                             headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=10) as response:
                decision = json.loads(response.read())
            assert decision["action"] == "error" and decision["code"] == "mock_fault", decision
            assert "injected-unexpected" in decision["message"], "首错类与信息必须协议可见"
            assert machine.faults[0]["kind"] == "controller_handler_error", machine.faults[0]["kind"]
            assert machine.frozen_ns is not None, "意外错误必须冻结本 run，不给 OC 盲重试留门"
            rows = ledger_rows()
            assert any(row.get("kind") == "controller_handler_error" and "injected-unexpected" in row.get("reason", "")
                       for row in rows), "首错必须落 ledger"
        finally:
            machine.main.step = original_step
            controller.stop()


def run():
    for name, case in sorted({key: value for key, value in globals().items() if key.startswith("test_")}.items()):
        case()
        print("PASS %s" % name)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
