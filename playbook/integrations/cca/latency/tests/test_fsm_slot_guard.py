"""fsm 槽守卫功能测试（真实 controller HTTP 路径）：预算界、fakeclock 跨旧 20s、
空槽/owner 未变/合法下一 owner/伪造 id 四契约。同步一律用已落账槽事件做屏障
（await_event），不睡时间赌时序。共享构造与驱动 helper 来自 test_fsm_slot_policy。"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap  # noqa: E402

bootstrap()
from test_fsm_slot_policy import (AsyncDrive, Client, SUBMIT,  # noqa: E402
                                  drive_to_submit, events_for, payload_for,
                                  result_of, start_machine)


def await_event(machine, stage, tool=None, session=None, timeout_s=8.0, occurrences=1):
    """受控同步屏障：等第 occurrences 个匹配槽事件出现（确定性终止条件），超时才失败。"""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        hits = [event for event in machine.fsm_slot_events
                if event["stage"] == stage and (tool is None or event["tool"] == tool)
                and (session is None or event["session"] == session)]
        if len(hits) >= occurrences:
            return hits[occurrences - 1]
        time.sleep(0.005)
    raise AssertionError("event %s/%s/%s x%d not seen; tail=%s" % (stage, tool, session, occurrences,
                                                                   machine.fsm_slot_events[-20:]))


def test_guard_is_case_remaining_budget_and_faults(tmp_base):
    controller, box, workspace = start_machine(tmp_base, 1)
    try:
        client, machine = Client(controller.url), box["machine"]
        drive_to_submit(client, box, workspace, "ses_w1", "w1")
        assert machine.fsm_busy[SUBMIT][0] == "ses_w1"
        waiter = AsyncDrive(client, box, workspace, "ses_w2", "w2")
        waiter.thread.join(timeout=10)
        assert not waiter.thread.is_alive(), "预算耗尽后守卫必须明确 fault，不得无限等"
        assert waiter.error is not None and "slot guard = case remaining deadline" in str(waiter.error) \
            and "held by ses_w1" in str(waiter.error), str(waiter.error)
        first = machine.faults[0]
        assert first["kind"] == "fsm_tool_slot_timeout" and "ses_w1" in first["reason"] \
            and "case remaining deadline" in first["reason"], first
        assert machine.frozen_ns is not None
        assert machine.fsm_busy[SUBMIT][0] == "ses_w1", "守卫触发不得把槽放给错误 session"
        assert [e for e in events_for(machine, SUBMIT) if e["stage"] == "deadline"], "需 deadline 阶段事件"
        before = machine.tool_decisions
        later = client.decide(payload_for("ses_w3", "w3", None))
        assert later.get("code") == "run_frozen" and machine.tool_decisions == before, \
            "冻结后零新工具动作"
    finally:
        controller.stop()


def test_wait_beyond_old_20s_allowed_within_budget(tmp_base):
    controller, box, workspace = start_machine(tmp_base, 600)
    try:
        client, machine = Client(controller.url), box["machine"]
        decision_a, _ = drive_to_submit(client, box, workspace, "ses_w1", "w1")
        machine.born_mono_ns -= 25 * 1_000_000_000          # fakeclock：预算域已过 25s（>旧 20s 界）
        limit = machine._slot_wait_limit_s()
        assert limit > 20.0, "剩余预算 575s 量级时守卫必须远高于旧 20s，实际 %.1fs" % limit
        waiter = AsyncDrive(client, box, workspace, "ses_w2", "w2")
        time.sleep(0.3)
        assert waiter.thread.is_alive() and waiter.decision is None, "预算内必须继续排队而非 fault"
        time.sleep(0.3)
        client.decide(payload_for("ses_w1", "w1", result_of(decision_a["id"], '{"status":"ready"}')))
        waiter.thread.join(timeout=5)
        assert waiter.decision is not None, str(waiter.error)
        queued = [e for e in events_for(machine, SUBMIT) if e["stage"] == "queued" and e["session"] == "ses_w2"]
        acquired = [e for e in events_for(machine, SUBMIT) if e["stage"] == "acquired" and e["session"] == "ses_w2"]
        assert queued and queued[-1]["limit_s"] > 20.0, queued
        assert acquired and acquired[-1]["waited_ms"] >= 250, acquired
        assert machine.faults == [] and machine.frozen_ns is None
    finally:
        controller.stop()


def test_release_without_waiter_leaves_slot_empty(tmp_base):
    """空槽契约：无等待者时持槽者真实结果释放后 busy 无该键＝released/no owner，合法态
    （非失保护：保护不变量是至多一持槽者＋只认真实结果释放，空＝零持槽者）。"""
    controller, box, workspace = start_machine(tmp_base, 600)
    try:
        client, machine = Client(controller.url), box["machine"]
        decision_a, _ = drive_to_submit(client, box, workspace, "ses_w1", "w1")
        assert machine.fsm_busy[SUBMIT][0] == "ses_w1"
        advance = client.decide(payload_for("ses_w1", "w1", result_of(decision_a["id"], '{"status":"ready"}')))
        assert advance.get("action") == "tool", advance
        released = await_event(machine, "released", SUBMIT, "ses_w1")
        assert released["call_id"] == decision_a["id"] and SUBMIT not in machine.fsm_busy
        assert machine.faults == [] and machine.frozen_ns is None
    finally:
        controller.stop()


def test_abort_keeps_owner_and_freeze_refuses_waiters(tmp_base):
    """owner 未变契约：客户端中止不释放不偷槽；冻结门让等待者退出且不获取（不偷槽）。"""
    controller, box, workspace = start_machine(tmp_base, 600)
    try:
        client, machine = Client(controller.url), box["machine"]
        drive_to_submit(client, box, workspace, "ses_w1", "w1")
        waiter = AsyncDrive(Client(controller.url, timeout=0.25), box, workspace, "ses_w2", "w2")
        await_event(machine, "queued", SUBMIT, "ses_w2")
        waiter.thread.join(timeout=10)
        assert waiter.error is not None, "客户端中止：parked 请求必须超时而非拿到决策"
        assert machine.fsm_busy[SUBMIT][0] == "ses_w1" and machine.faults == [], "中止不得释放/偷槽/造 fault"
        machine.freeze("client_retry_observed", "abort test stop")
        await_event(machine, "frozen_wake", SUBMIT, "ses_w2")
        assert machine.fsm_busy[SUBMIT][0] == "ses_w1", "冻结门只退等待者不获取，owner 不变"
        assert machine.faults[0]["kind"] == "client_retry_observed", "首错保留为冻结因"
    finally:
        controller.stop()


def test_live_waiter_is_legitimate_next_owner(tmp_base):
    """合法下一 owner 契约：释放/获取并发受控重现——入队不改 owner；释放后活等待者获槽。"""
    controller, box, workspace = start_machine(tmp_base, 600)
    try:
        client, machine = Client(controller.url), box["machine"]
        decision_a, _ = drive_to_submit(client, box, workspace, "ses_w1", "w1")
        waiter = AsyncDrive(client, box, workspace, "ses_w2", "w2")
        await_event(machine, "queued", SUBMIT, "ses_w2")
        assert machine.fsm_busy[SUBMIT][0] == "ses_w1", "入队不改变现 owner"
        client.decide(payload_for("ses_w1", "w1", result_of(decision_a["id"], '{"status":"ready"}')))
        waiter.thread.join(timeout=5)
        assert waiter.decision is not None and waiter.decision["name"] == SUBMIT, str(waiter.error)
        acquired = await_event(machine, "acquired", SUBMIT, "ses_w2")
        assert acquired["replay"] is False and machine.fsm_busy[SUBMIT][0] == "ses_w2"
        released = [e for e in events_for(machine, SUBMIT) if e["stage"] == "released"]
        assert released[-1]["session"] == "ses_w1" and machine.faults == []
    finally:
        controller.stop()


def test_forged_result_id_never_releases_and_freezes(tmp_base):
    """伪造 toolCallId 契约：不释放、不转槽；首错为 unexpected_tool_result，等待者经冻结门退出。"""
    controller, box, workspace = start_machine(tmp_base, 600)
    try:
        client, machine = Client(controller.url), box["machine"]
        drive_to_submit(client, box, workspace, "ses_w1", "w1")
        waiter = AsyncDrive(client, box, workspace, "ses_w2", "w2")
        await_event(machine, "queued", SUBMIT, "ses_w2")
        reply = client.decide(payload_for("ses_w1", "w1", result_of("call-forged-999", '{"status":"ready"}')))
        assert reply.get("code") == "mock_fault" and "unexpected_tool_result" in reply.get("message", ""), reply
        assert machine.faults[0]["kind"] == "unexpected_tool_result"
        assert not [e for e in events_for(machine, SUBMIT) if e["stage"] == "released"], "伪造 id 不得释放"
        assert machine.fsm_busy[SUBMIT][0] == "ses_w1", "持槽者异常冻结：槽不转任何 session"
        await_event(machine, "frozen_wake", SUBMIT, "ses_w2")
        waiter.thread.join(timeout=5)
        assert waiter.error is not None and "run_frozen" in str(waiter.error), str(waiter.error)
    finally:
        controller.stop()


def run():
    import tempfile
    with tempfile.TemporaryDirectory(prefix="pilot-guard-test-") as tmp:
        base = Path(tmp)
        for name, case in (("budget", test_guard_is_case_remaining_budget_and_faults),
                           ("clock", test_wait_beyond_old_20s_allowed_within_budget),
                           ("empty", test_release_without_waiter_leaves_slot_empty),
                           ("abort", test_abort_keeps_owner_and_freeze_refuses_waiters),
                           ("owner", test_live_waiter_is_legitimate_next_owner),
                           ("forged", test_forged_result_id_never_releases_and_freezes)):
            case(base / name)
            print("PASS %s" % case.__name__)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
