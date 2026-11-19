"""fsm 槽 FIFO ticket 功能测试（真实 controller HTTP + PilotMachine 直接并发）。

同步全部用已落账槽事件（queued/acquired/frozen_wake）做确定性屏障；不同“原生工具完成
速度”用受控的释放时机模拟，排序断言只看 ticket/事件序，不拿 sleep 赌时序。
"""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap  # noqa: E402

bootstrap()
from test_fsm_slot_policy import (AsyncDrive, Client, SUBMIT,  # noqa: E402
                                  drive_to_submit, events_for, payload_for,
                                  result_of, start_machine)
from test_fsm_slot_guard import await_event  # noqa: E402


def queue_view(machine, tool):
    return machine.fsm_slot_summary()["queues"].get(tool, [])


def test_fifo_strict_order_and_no_overtake(tmp_base):
    controller, box, workspace = start_machine(tmp_base, 600)
    try:
        client, machine = Client(controller.url), box["machine"]
        decision_a, _ = drive_to_submit(client, box, workspace, "ses_w1", "w1")
        waiters = [AsyncDrive(client, box, workspace, "ses_w2", "w2"),
                   AsyncDrive(client, box, workspace, "ses_w3", "w3"),
                   AsyncDrive(client, box, workspace, "ses_w4", "w4")]
        tickets = [await_event(machine, "queued", SUBMIT, w.session)["ticket"] for w in waiters]
        assert tickets == sorted(tickets) and len(set(tickets)) == 3, tickets
        assert [t["session"][-2:] for t in queue_view(machine, SUBMIT)] == ["w2", "w3", "w4"]
        queued_limits = [e["limit_s"] for e in events_for(machine, SUBMIT) if e["stage"] == "queued"]
        assert queued_limits and min(queued_limits) > 100.0, "守卫仍是 case 剩余预算（600 域），无 30s 硬编码"
        client.decide(payload_for("ses_w1", "w1", result_of(decision_a["id"], '{"status":"ready"}')))
        acquired, released_call = {}, {}
        for waiter in waiters:
            acquired[waiter.session] = await_event(machine, "acquired", SUBMIT, waiter.session)
            released_call[waiter.session] = acquired[waiter.session]["call_id"]
            later = [w for w in waiters if w.session not in acquired]
            for w in later:                                   # 晚到未获槽：结构性快照，非 sleep
                assert not [e for e in events_for(machine, SUBMIT)
                            if e["stage"] == "acquired" and e["session"] == w.session], "晚到不得先获槽"
            assert machine.fsm_busy[SUBMIT][0] == waiter.session
            if later:   # 持槽者下一请求携带该次 call_id 真实结果才释放下一票；后台发（其后剧本步
                # 会合法串行在 transition 槽上等待，不影响本断言集）；C 的原生完成慢 0.15s
                payload = payload_for(waiter.session, waiter.label, result_of(released_call[waiter.session],
                                                                            '{"status":"ready"}'))
                threading.Thread(target=lambda p=payload, slow=(waiter.session == "ses_w3"):
                                 (time.sleep(0.15) if slow else None,
                                  client.decide(p)), daemon=True).start()
                await_event(machine, "released", SUBMIT, waiter.session)
        order = sorted(acquired.values(), key=lambda e: e["ticket"])
        assert [e["ticket"] for e in order] == sorted(tickets), "获槽严格按 ticket 先后"
        assert all(order[i]["at_ns"] <= order[i + 1]["at_ns"] for i in range(len(order) - 1))
        for waiter in waiters[:-1]:
            rel = [e for e in events_for(machine, SUBMIT) if e["stage"] == "released" and e["session"] == waiter.session]
            assert rel and rel[-1]["call_id"] == released_call[waiter.session], "释放只认持槽者该次 call_id"
        assert machine.faults == [] and not queue_view(machine, SUBMIT)
        assert machine.fsm_busy[SUBMIT][0] == "ses_w4"
    finally:
        controller.stop()


def test_same_request_retry_reuses_ticket(tmp_base):
    controller, box, workspace = start_machine(tmp_base, 600)
    try:
        client, machine = Client(controller.url), box["machine"]
        decision_a, _ = drive_to_submit(client, box, workspace, "ses_w1", "w1")
        waiter = AsyncDrive(client, box, workspace, "ses_w2", "w2")
        first = await_event(machine, "queued", SUBMIT, "ses_w2")
        seq_before = machine.fsm_ticket_seq
        outcome, twin = {}, {}

        def twin_call():
            try:
                outcome["reply"] = client.decide(waiter.last_payload)
            except BaseException as error:  # noqa: BLE001
                twin["error"] = error

        threading.Thread(target=twin_call, daemon=True).start()
        await_event(machine, "queued", SUBMIT, "ses_w2", occurrences=2)  # 屏障：孪生重入已落 queued（复用同票）
        reused = [e for e in events_for(machine, SUBMIT) if e["stage"] == "queued" and e["session"] == "ses_w2"]
        assert len({e["ticket"] for e in reused}) == 1 and any(e.get("reused") for e in reused), reused
        assert machine.fsm_ticket_seq == seq_before, "孪生重入不得产生新票"
        assert len(queue_view(machine, SUBMIT)) == 1, "同请求重试不得重复排队"
        client.decide(payload_for("ses_w1", "w1", result_of(decision_a["id"], '{"status":"ready"}')))
        acquired = await_event(machine, "acquired", SUBMIT, "ses_w2")
        assert acquired["replay"] is False and machine.fsm_busy[SUBMIT][0] == "ses_w2"
        waiter.thread.join(timeout=5)
        for _ in range(200):
            if outcome.get("reply") is not None:
                break
            time.sleep(0.01)
        assert outcome.get("reply", {}).get("id") == acquired["call_id"], "孪生线程回同一决策"
        assert machine.faults == []
    finally:
        controller.stop()


def test_freeze_clears_tickets_and_refuses_new(tmp_base):
    controller, box, workspace = start_machine(tmp_base, 600)
    try:
        client, machine = Client(controller.url), box["machine"]
        drive_to_submit(client, box, workspace, "ses_w1", "w1")
        waiters = [AsyncDrive(client, box, workspace, "ses_w2", "w2"),
                   AsyncDrive(client, box, workspace, "ses_w3", "w3")]
        for waiter in waiters:
            await_event(machine, "queued", SUBMIT, waiter.session)
        machine.freeze("client_retry_observed", "freeze clears tickets test")
        for waiter in waiters:
            await_event(machine, "frozen_wake", SUBMIT, waiter.session)
        assert machine.fsm_slot_summary()["queues"] == {}, "freeze 清票"
        machine.workers.expect("w4", "analysis")
        reply = client.decide(payload_for("ses_w4", "w4", None))
        assert reply.get("code") == "run_frozen" and machine.fsm_slot_summary()["queues"] == {}
        assert machine.faults[0]["kind"] == "client_retry_observed"
    finally:
        controller.stop()


def test_deadline_ticket_exit_does_not_block_later(tmp_base):
    controller, box, workspace = start_machine(tmp_base, 1)
    try:
        client, machine = Client(controller.url), box["machine"]
        drive_to_submit(client, box, workspace, "ses_w1", "w1")
        waiters = [AsyncDrive(client, box, workspace, "ses_w2", "w2"),
                   AsyncDrive(client, box, workspace, "ses_w3", "w3")]
        for waiter in waiters:
            await_event(machine, "queued", SUBMIT, waiter.session)
        for waiter in waiters:
            waiter.thread.join(timeout=10)
            assert not waiter.thread.is_alive(), "先票超时退出后，后票不得被永久堵住"
        assert machine.faults[0]["kind"] == "fsm_tool_slot_timeout"
        assert machine.fsm_slot_summary()["queues"] == {}, "超时/freeze 均清票"
        assert machine.fsm_busy[SUBMIT][0] == "ses_w1", "守卫退出不偷槽"
    finally:
        controller.stop()


def run():
    import tempfile
    with tempfile.TemporaryDirectory(prefix="pilot-fifo-test-") as tmp:
        base = Path(tmp)
        for name, case in (("fifo", test_fifo_strict_order_and_no_overtake),
                           ("retry", test_same_request_retry_reuses_ticket),
                           ("freeze", test_freeze_clears_tickets_and_refuses_new),
                           ("deadline", test_deadline_ticket_exit_does_not_block_later)):
            case(base / name)
            print("PASS %s" % case.__name__)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
