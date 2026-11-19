"""f2 首败返工直接测试：真实 mock-server 全序列重放＋wrapper 取证＋probe 失败戳。

复现边界如实：f2 真实第 8 请求的原文字（含 OC 系统提示）不可离线恢复（服务器无
capture）；本测试用 f2 DB 原文消息经真实 server＋真实 mount 命令重放 8 请求，req1-7
须与 f2 逐条一致、req8（reserve 决策）经真实链路正常返回——排除脚本/协议形状/内容
（除系统提示外）与执行位/env 因素；wrapper 保证 f3 首现即留全量证据。
"""
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap, FROZEN_HOME  # noqa: E402

bootstrap()
from cca_bench import mock_protocol  # noqa: E402
from cca_bench.suites import mock_plan  # noqa: E402
from cca_bench.suites.mock_faults import Injection  # noqa: E402
from pilot import case_body  # noqa: E402
from pilot.machine import PilotMachine  # noqa: E402
from pilot.worker_wait import PilotDeltaBook  # noqa: E402

FORENSICS = Path(__file__).resolve().parents[1] / "f2-forensics"
sys.path.insert(0, str(FORENSICS))
from f2_forensics_support import openai_body_for  # noqa: E402

EXPECTED = ["bench mock run", "fsm_enter_fsm", "fsm_fsm_get_state", "bash",
            "fsm_fsm_submit_self_check", "fsm_fsm_try_transition", "fsm_fsm_get_state", "bash"]


def controller_factory(workspace, session):
    level = case_body.pilot_level(2, 4, 2)
    budgets = case_body.pilot_budgets(level, 10, 3, 900, 2, 4)
    deltas = PilotDeltaBook(level, 1, 10, 3, budgets)
    box = {}

    def factory(ledger):
        box["machine"] = PilotMachine(ledger, level, 1, budgets, deltas, workspace, session,
                                      lambda phase: {"enter_fsm": {"name": "n", "vars": {}}, "prompt": "x"},
                                      inject=Injection())
        return box["machine"]

    return mock_protocol.start_controller(run_dir=None, machine_factory=factory), box


def wrapper_env(controller_url, trace_dir, probe_dir):
    from pilot.probe_env import PROBE_SOURCE_DIR
    from cca_bench.suites.mock_run import REPLY_SCRIPT
    environment = dict(os.environ)
    environment.update({"MOCK_CONTROLLER_URL": controller_url, "CCA_DEBUG": "1",
                        "CCA_GATE_PROBE_DIR": str(probe_dir), "CCA_REPLY_SCRIPT": str(REPLY_SCRIPT),
                        "CCA_REPLY_TRACE_DIR": str(trace_dir), "PYTHONPATH": str(PROBE_SOURCE_DIR)})
    return environment


def test_full_sequence_via_real_server_matches_f2_and_req8_decides():
    parts = json.loads((FORENSICS / "f2-parts.json").read_text(encoding="utf-8"))
    tools = mock_plan.binaries()
    with tempfile.TemporaryDirectory(prefix="f2-rw-") as tmp:
        root = Path(tmp)
        trace, probe = root / "reply-trace", root / "probe"
        probe.mkdir()
        controller, box = controller_factory(root / "ws", "ses_e1ce22e1cffe8ua8HuXX7DTD2M")
        env = wrapper_env(controller.url, trace, probe)
        server = subprocess.Popen([tools["mock_server"], "--port", "0", "--mounts-file", str(root / "mounts.json")],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        try:
            url = server.stdout.readline().strip().split()[-1]
            added = subprocess.run([tools["mock_server"], "add", case_body.reply_mount_command(),
                                    "--name", "bench", "--server-url", url],
                                   capture_output=True, text=True, env=env, timeout=30)
            assert added.returncode == 0, added.stderr
            decisions = []
            for index in range(8):
                body = openai_body_for(parts, max(0, index - 1), title=(index == 0))
                body["prompt_cache_key"] = "ses_e1ce22e1cffe8ua8HuXX7DTD2M"
                request = urllib.request.Request(url + "/bench/v1/chat/completions",
                                                 data=json.dumps(body).encode(),
                                                 headers={"Content-Type": "application/json"})
                try:
                    with urllib.request.urlopen(request, timeout=30) as response:
                        raw = response.read().decode()
                        found = __import__("re").findall(r'"name":"([a-z_]+)"', raw)
                        decisions.append(found[0] if found else
                                         ("bench mock run" if "bench mock run" in raw else raw[:80]))
                except urllib.error.HTTPError as error:
                    decisions.append("HTTP%d:%s" % (error.code, error.read().decode()[:120]))
            assert decisions[:7] == EXPECTED[:7], "req1-7 必须与 f2 逐条一致: %s" % decisions
            assert decisions[7] == "bash", "req8（reserve 决策）经真实链路必须返回: %s" % decisions[7]
            outcomes = sorted(trace.glob("outcome-*.json"))
            assert len(outcomes) == 8 and all(json.loads(p.read_text())["exit"] == 0 for p in outcomes)
            assert box["machine"].requests == 8 and box["machine"].faults == [], box["machine"].faults
        finally:
            controller.stop()
            server.terminate()
            server.wait(timeout=10)


def test_wrapper_records_failing_reply_first_error_locally():
    with tempfile.TemporaryDirectory(prefix="f2-wrap-") as tmp:
        root = Path(tmp)
        trace, probe = root / "reply-trace", root / "probe"
        trace.mkdir()
        env = dict(os.environ)
        env.pop("MOCK_CONTROLLER_URL", None)
        from cca_bench.suites.mock_run import REPLY_SCRIPT
        env.update({"CCA_REPLY_SCRIPT": str(REPLY_SCRIPT), "CCA_REPLY_TRACE_DIR": str(trace),
                    "PATH": os.environ.get("PATH", "")})
        done = subprocess.run(["sh", "-c", case_body.reply_mount_command()], input='{"request": {}}',
                              capture_output=True, text=True, cwd=str(root), env=env, timeout=30)
        assert done.returncode == 0, "协议可见错误仍按 reply 原样返回"
        payload = json.loads(done.stdout)
        assert payload["error"]["code"] == "no_controller"
        outcome = json.loads(sorted(trace.glob("outcome-*.json"))[-1].read_text())
        assert "no_controller" in outcome["stdout_head"] and outcome["stdin_bytes"] == 15
        stdin_file = sorted(trace.glob("stdin-*.json"))[-1]
        assert stdin_file.read_text() == '{"request": {}}'


def test_probe_stamps_http_failure_events():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "probe"))
    import importlib
    with tempfile.TemporaryDirectory(prefix="f2-probe-") as tmp:
        os.environ["CCA_GATE_PROBE_DIR"] = tmp
        try:
            import sitecustomize
            importlib.reload(sitecustomize)
            import http.client
            try:
                connection = http.client.HTTPConnection("127.0.0.1", 1, timeout=2)
                connection.request("/rpc", "{}")
                connection.getresponse()
            except OSError:
                pass
            rows = [json.loads(line) for path in sorted(Path(tmp).glob("probe-*.jsonl"))
                    for line in path.read_text().splitlines()]
            assert any(row["event"] == "http_span_error" for row in rows), rows[:4]
        finally:
            os.environ.pop("CCA_GATE_PROBE_DIR", None)


def run():
    for name, case in sorted({key: value for key, value in globals().items() if key.startswith("test_")}.items()):
        case()
        print("PASS %s" % name)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
