"""f1 首败返工直接负测：真实 mount 执行形态冷启动、首错持久化、缺 DB 不掩错。

复现链用 mock 服务器的真实执行形态：sh -c <command>、继承 env、cwd=脚本目录、stdin=
provider 原始 JSON。根因（frozen mock_reply.py 无执行位 → sh 裸路径 Permission denied →
500 → OC retry）与修复（显式解释器命令）都在真实入口验证；payload 为脱敏 fixture。
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap, FROZEN_HOME  # noqa: E402

bootstrap()
from cca_bench import mock_protocol  # noqa: E402
from cca_bench.suites.mock_faults import Injection  # noqa: E402
from cca_bench.suites.mock_run import REPLY_SCRIPT  # noqa: E402
from pilot import case_body, node_identity  # noqa: E402
from pilot.machine import PilotMachine  # noqa: E402
from pilot.worker_wait import PilotDeltaBook  # noqa: E402
from dataclasses import replace  # noqa: E402
from cca_bench.scenarios import LEVELS  # noqa: E402

LEVEL = replace(LEVELS["mock-0"], delta_p=0.0, new_node_cap=0, new_edge_cap=0, retract_edge_cap=0)


def desensitized_payload(kind):
    system = ("You are a title generator for the session." if kind == "title"
              else "bench pilot system head")
    text = ("suggest a session title" if kind == "title"
            else "BENCH-TAG role=main phase=analysis task=main kind=main\n调用 fsm_enter_fsm ...")
    return json.dumps({"request": {"context": {"messages": [
        {"role": "system", "content": [{"type": "text", "text": system}]},
        {"role": "user", "content": [{"type": "text", "text": text}]}]},
        "options": {"sessionId": "ses_fixture"}},
        "api": "openai-compatible", "model": "bench-model"})


def lane_env(controller_url, probe_dir):
    from pilot.probe_env import PROBE_SOURCE_DIR
    from cca_bench.suites.mock_run import REPLY_SCRIPT
    environment = {key: value for key, value in os.environ.items() if key.upper() != "PATH"}
    environment.update({"MOCK_CONTROLLER_URL": controller_url, "CCA_DEBUG": "1",
                        "CCA_GATE_PROBE_DIR": str(probe_dir),
                        "CCA_REPLY_SCRIPT": str(REPLY_SCRIPT),
                        "CCA_REPLY_TRACE_DIR": str(probe_dir.parent / "reply-trace"),
                        "PYTHONPATH": str(PROBE_SOURCE_DIR), "PATH": os.environ.get("PATH", "")})
    return environment


def run_mount_command(command, payload, environment):
    return subprocess.run(["sh", "-c", command], input=payload, capture_output=True, text=True,
                          cwd=str(Path(REPLY_SCRIPT).parent), env=environment, timeout=30)


def test_bare_path_mount_form_denied_documents_f1_root_cause():
    done = run_mount_command(str(REPLY_SCRIPT), desensitized_payload("title"), {"PATH": os.environ["PATH"]})
    assert done.returncode != 0 and "Permission denied" in done.stderr, (done.returncode, done.stderr)


def test_explicit_interpreter_coldstart_title_reply_via_real_controller():
    with tempfile.TemporaryDirectory(prefix="f1-rework-") as tmp:
        workspace, probe_dir = Path(tmp) / "ws", Path(tmp) / "probe"
        probe_dir.mkdir()
        deltas = PilotDeltaBook(LEVEL, 1, 10, 6, {"max_requests": 50, "max_worker_steps": 50,
                                                  "max_new_nodes": 0, "max_new_facts": 0})
        machine_box = {}

        def factory(ledger):
            machine_box["machine"] = PilotMachine(ledger, LEVEL, 1,
                                                  {"deadline_s": 30, "max_requests": 50, "max_worker_steps": 50,
                                                   "max_new_nodes": 0, "max_new_facts": 0},
                                                  deltas, workspace, "ses_fixture",
                                                  lambda phase: {"enter_fsm": {}, "prompt": "x"}, inject=Injection())
            return machine_box["machine"]

        controller = mock_protocol.start_controller(run_dir=None, machine_factory=factory)
        try:
            done = run_mount_command(case_body.reply_mount_command(), desensitized_payload("title"),
                                     lane_env(controller.url, probe_dir))
            assert done.returncode == 0, done.stderr[-500:]
            reply = json.loads(done.stdout)
            assert reply["content"][0]["text"] == "bench mock run" and reply["stopReason"] == "stop", reply
            probes = list(probe_dir.glob("probe-*.jsonl"))
            assert probes, "probe 必须已随继承 env 落盘（排除 probe 为共因）"
            assert (machine_box["machine"].requests == 1
                    and machine_box["machine"].faults == []), machine_box["machine"].faults
        finally:
            controller.stop()


def test_lane_identity_map_missing_db_empty_not_raising():
    with tempfile.TemporaryDirectory(prefix="f1-nodb-") as tmp:
        assert node_identity.lane_identity_map(Path(tmp) / "ws") == {}


def test_dump_failure_persists_real_cleanup_and_fault():
    with tempfile.TemporaryDirectory(prefix="f1-dump-") as tmp:
        try:
            raise RuntimeError("primary-f1")
        except RuntimeError as captured:
            error = captured
        error.cleanup = {"cleanup_errors": ["stop_processes: OSError: boom"], "unconfirmed": [{"process": "fsm"}],
                         "stop": {"fsm": "terminated"}}
        machine_box = {"machine": type("M", (), {"faults": [{"kind": "client_retry_observed",
                                                             "reason": "OC retrying"}]})()}
        document = case_body.dump_failure(Path(tmp), error, machine_box)
        written = json.loads((Path(tmp) / "cleanup.json").read_text(encoding="utf-8"))
        assert written["primary_error"] == "RuntimeError: primary-f1"
        assert written["cleanup"]["unconfirmed"] == error.cleanup["unconfirmed"]
        assert "stop_processes" in written["cleanup"]["cleanup_errors"][0]
        assert written["first_machine_fault"]["kind"] == "client_retry_observed"
        assert "Traceback" in document["traceback_tail"] and "primary-f1" in document["traceback_tail"]


def test_run_pilot_summary_carries_traceback_and_detail_ref():
    import pilot.case_body as case_module
    import pilot.run_pilot as run_module
    original = case_module.run_pilot_case

    def raising_stub(home, out, spec, workers, batch, deadline_s, max_new_nodes, max_new_facts):
        try:
            raise ValueError("case-body-boom")
        except ValueError as error:
            case_module.dump_failure(Path(out) / "run", error, {})
            raise

    case_module.run_pilot_case = raising_stub
    try:
        with tempfile.TemporaryDirectory(prefix="f1-summary-") as tmp:
            out = Path(tmp) / "out"
            code = run_module.main(["--home", str(FROZEN_HOME), "--out", str(out), "--mode", "fullset",
                                    "--workers", "2", "--graph-n", "8", "--deadline-s", "60"])
            summary = json.loads((out / "pilot-summary.json").read_text(encoding="utf-8"))
            assert code == 1
            assert "ValueError: case-body-boom" in summary["problems"][0]["startup_error"]
            assert "case-body-boom" in (summary.get("traceback_tail") or "")
            assert summary.get("first_error_detail") == "run/cleanup.json"
            detail = json.loads((out / "run" / "cleanup.json").read_text(encoding="utf-8"))
            assert detail["primary_error"].startswith("ValueError")
    finally:
        case_module.run_pilot_case = original


def run():
    for name, case in sorted({key: value for key, value in globals().items() if key.startswith("test_")}.items()):
        case()
        print("PASS %s" % name)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
