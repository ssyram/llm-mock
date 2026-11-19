"""五项返工的直接负测：生命周期/判重/桥边界/两 phase 义务/计时完整性。

不启动完整 OC pilot：生命周期用真实 Lane 载体＋真实 sleep 子进程＋真实 stop 链；其余
用合成 records/state 直接打到 pilot_checks 与 run_pilot.main 的真实分支。
"""
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap, FROZEN_HOME  # noqa: E402

bootstrap()
from cca_bench import mock_protocol  # noqa: E402
from pilot import case_body, pilot_checks  # noqa: E402
from pilot.graph_spec import build_graph  # noqa: E402
from rework_negative_stubs import (  # noqa: E402
    bridge_fixture, machine_stub, make_lane, record, synthetic_state)


def test_run_protected_cleans_owned_and_keeps_primary_error():
    with tempfile.TemporaryDirectory(prefix="neg-life-") as tmp:
        lane = make_lane(tmp)
        controller = mock_protocol.start_controller()

        def body(holders):
            holders["controller"] = controller
            raise RuntimeError("primary-boom")

        raised = None
        try:
            case_body.run_protected(lane, lane.workspace, None, body, lambda lane: {"ok": True})
        except RuntimeError as error:
            raised = error
        assert str(raised) == "primary-boom", "首错必须原样上抛"
        cleanup = raised.cleanup
        assert cleanup is not None, "异常路径的 cleanup 证据必须保留在异常对象上"
        assert lane.processes["fsm"].process.poll() is not None, "owned 进程必须被停"
        assert not cleanup["cleanup_errors"] and not cleanup["unconfirmed"], cleanup


def test_run_protected_scene_and_stop_failures_recorded_not_masking():
    with tempfile.TemporaryDirectory(prefix="neg-life2-") as tmp:
        lane = make_lane(tmp)
        original_stop = lane.stop_process

        def broken_stop(name, deadline_s=8.0):
            raise OSError("stop-exploded")

        def body(holders):
            raise RuntimeError("primary-2")

        lane.stop_process = broken_stop
        captured = None
        try:
            case_body.run_protected(lane, lane.workspace, None, body,
                                    lambda lane: (_ for _ in ()).throw(ValueError("scene-exploded")))
        except RuntimeError as error:
            captured = error
        finally:
            lane.stop_process = original_stop
        assert captured is not None and str(captured) == "primary-2", "首错必须上抛不被清理错掩"
        errors = captured.cleanup["cleanup_errors"]
        assert any("scene_preserve" in item and "scene-exploded" in item for item in errors), errors
        assert any("stop_processes" in item and "stop-exploded" in item for item in errors), errors
        original_stop("fsm")


def test_dispatch_phase_scoped_no_cross_phase_false_positive():
    problems = []
    counts = pilot_checks._dispatch_checks([record("a1", "analysis", ["t1"]),
                                            record("e1", "eqclass", ["t1"])], problems)
    assert not problems, "A/E 同目标正常执行不是重复: %s" % problems
    assert counts["distinct_phase_target_count"] == 2
    problems2 = []
    pilot_checks._dispatch_checks([record("a1", "analysis", ["t1"]), record("a2", "analysis", ["t1"])],
                                  problems2)
    assert problems2 and "target_dispatched_twice" in problems2[0], "同 phase 真实重复必须红"
    assert isinstance(problems2[0]["target_dispatched_twice"], list), "异常分支返回问题列表而非抛错"


def test_bridge_boundary_pre_commit_red_post_commit_legal():
    by_name = {name: name for name in build_graph("entries", 1, 10)["artifact"].nodes}
    spec, deltas, records = bridge_fixture(first_request=500)
    problems = []
    pilot_checks._bridge_checks(spec, by_name, deltas, records, pilot_checks._target_facts(records),
                                problems, bridge_exit_ns=3000)
    kinds = {key for problem in problems for key in problem}
    assert "unreachable_dispatched_before_bridge" in kinds, "commit 前误派必须红: %s" % problems

    problems2 = []
    spec2, deltas2, records2 = bridge_fixture(first_request=4000)   # probe exit(3000) < first < terminal(9000)
    pilot_checks._bridge_checks(spec2, by_name, deltas2, records2, pilot_checks._target_facts(records2),
                                problems2, bridge_exit_ns=3000)
    assert not problems2, "commit 后、terminal 前合法派U不得误拒: %s" % problems2

    problems3 = []
    spec3, deltas3, records3 = bridge_fixture(first_request=2000)   # (lower, upper] 未证窗口
    pilot_checks._bridge_checks(spec3, by_name, deltas3, records3, pilot_checks._target_facts(records3),
                                problems3, bridge_exit_ns=3000)
    assert any("bridge_boundary_indeterminate" in problem for problem in problems3), "拿不到精确边界＝未证"

    problems4 = []
    spec4, deltas4, records4 = bridge_fixture(first_request=4000)
    pilot_checks._bridge_checks(spec4, by_name, deltas4, records4, pilot_checks._target_facts(records4),
                                problems4, bridge_exit_ns=None)
    assert any("bridge_boundary_unproven" in problem for problem in problems4), "缺 probe 证据不得用 terminal 代 commit"


def test_phase_obligations_per_object_and_dynamic_scope():
    spec = build_graph("fullset", 1, 10)
    identity = {"by_name": {name: name for name in spec["artifact"].nodes}}
    state = synthetic_state()
    outcome = pilot_checks.evaluate(spec, identity, dict(identity["by_name"]), machine_stub([]),
                                    SimpleNamespace(bridge_state="not-configured", bridge_records=[]),
                                    {"state": state}, {"unconfirmed": []}, 2)
    kinds = {key for problem in outcome["problems"] for key in problem}
    assert "analysis_obligations_unaccepted" in kinds, "A 缺 n2/d3 必须红（d3 不在初始 spec 也要核）"
    assert "eqclass_obligations_unaccepted" in kinds, "E 缺对象必须红，即使 E_final 存在"
    assert "n1" not in json.dumps(outcome["problems"]), "已接受的不误报"
    state["accepted"]["analysis"] = {"n1": {}, "n2": {}, "d3": {}}
    state["accepted"]["eqclass"] = {"n1": {}, "n2": {}, "d3": {}}
    outcome2 = pilot_checks.evaluate(spec, identity, dict(identity["by_name"]), machine_stub([]),
                                     SimpleNamespace(bridge_state="not-configured", bridge_records=[]),
                                     {"state": state}, {"unconfirmed": []}, 2)
    obligations_ok = [problem for problem in outcome2["problems"]
                      if "obligations_unaccepted" in problem or "final_deliverable_missing" in problem]
    assert not obligations_ok, "补齐后逐对象义务全过（extern x9 不入义务）: %s" % obligations_ok


def test_wait_completeness_overshoot_not_failure():
    problems = []
    good = [record("w1", "analysis", ["t1"]), record("w2", "analysis", ["t2"])]
    good[0].update(wait_actual_mono_ns=1_200_000_000,
                   wait_end_ns=good[0]["wait_start_ns"] + 1_200_000_000,
                   terminal_ns=good[0]["wait_start_ns"] + 1_200_000_000 + 1000)
    counts = pilot_checks._wait_checks(good, 2, problems)
    assert not problems, "预算内 OS 超醒不是业务失败: %s" % problems
    assert counts["overshoots"][0]["label"] == "w1" and counts["wait_count"] == 2
    assert counts["max_pairwise_overlap_ns"] > 0
    problems2 = []
    bad = [record("b1", "analysis", ["t1"], wait_actual_mono_ns=0),
           record("b2", "analysis", ["t2"], wait_planned_ns=400_000_000),
           record("b3", "analysis", ["t3"], wait_start_ns=9999, wait_end_ns=3000),
           record("b4", "analysis", ["t4"], submit_start_ns=None, terminal_ns=None)]
    pilot_checks._wait_checks(bad, 2, problems2)
    kinds = {key for problem in problems2 for key in problem}
    assert {"no_actual_wait", "planned_wait_out_of_range", "wait_window_out_of_order",
            "attempt_incomplete"} <= kinds, "无实际等待/伪 planned/乱序/缺关联必须红: %s" % kinds
    problems3 = []
    pilot_checks._wait_checks([record("solo", "analysis", ["t1"])], 2, problems3)
    assert any("wait_windows_missing" in problem for problem in problems3)


def test_ok_case_without_worker_records_not_green():
    import pilot.case_body as case_module
    import pilot.run_pilot as run_module
    original = case_module.run_pilot_case

    def stub(home, out, spec, workers, batch, deadline_s, max_new_nodes, max_new_facts):
        Path(out).mkdir(parents=True, exist_ok=True)   # ok 但不落 worker-records.json
        return {"status": "ok", "problems": [], "counts": {}, "wall_s": 0.0}

    case_module.run_pilot_case = stub
    try:
        with tempfile.TemporaryDirectory(prefix="neg-ok-norec-") as tmp:
            out = Path(tmp) / "out"
            code = run_module.main(["--home", str(FROZEN_HOME), "--out", str(out), "--mode", "fullset",
                                    "--workers", "2", "--graph-n", "8", "--deadline-s", "60"])
            summary = json.loads((out / "pilot-summary.json").read_text(encoding="utf-8"))
            assert code == 1, "缺关联的 ok case 不可绿"
            assert summary["case_status"] == "ok" and summary["status"] == "failed"
            assert any("worker-records missing" in error for error in summary["collection_errors"])
    finally:
        case_module.run_pilot_case = original


def run():
    for name, case in sorted({key: value for key, value in globals().items() if key.startswith("test_")}.items()):
        case()
        print("PASS %s" % name)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
