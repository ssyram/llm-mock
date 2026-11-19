"""Pilot fsm 槽策略 adapter：冻结单槽身份保护不动，释放/守卫/FIFO 按真实运行重定。

冻结 ScenarioMachine 的槽语义（c16 首错 fsm_tool_slot_timeout 根因面）：
  - 槽键 = fsm 工具名，跨全部 session 单槽互斥。这是身份保护：旧 v2 并发曾把 w15 的回执串给
    w14，宿主进程×工具名的身份串扰靠它防住，不并行化；
  - 释放点 = 持槽 session 的下一个模型请求。mock 协议上没有更原生的“工具已执行完”观测，
    lease 边界＝下一模型请求而非真实工具完成（harness hold 等待与 nativeFSM 执行分列）；
  - 排队守卫 = 固定 20s。真实 OC 侧 fsm 往返随并发退化（C8 tail 14.3s / C16 tail 9.4s 截尾），
    C16 同名合法排队可超 20s，被守卫误杀。

本 adapter 相对冻结机的收紧/修正（d16 证据驱动）：
  - 释放只认持槽 session 带回该次调用的真实 toolCallId 结果：重放（结果 id 是上一步的）、
    伪造 id、他 session 一律不释放；fsm_busy 值存 (session, call_id, acquired_ns) 元组，冻结机
    按 session 字符串比较的释放循环因此自然失效——不被旁路，也不改冻结源；
  - 排队守卫绑定本 case 剩余 deadline（与 _watch 超时同沿）：预算内排队不误杀，耗尽按
    fsm_tool_slot_timeout 明确首错冻结。不引入任何“客户端耐心”硬编码（OC 耐心未知未测得）；
  - 等待队列改 FIFO ticket（d16 实测 CV notify_all 唤醒无序：后入队者先获槽、先票饿死 30s）：
    每 tool 独立队列，ticket=(session, call_id, 序号)，后到不越先到；同请求传输重试复用同票
    不重复排队；owner 真实结果释放后才放行下一票；freeze/超时清自己的票并 notify（先票退出
    不堵后票）；同票孪生线程见持槽者即自己时直接返回不重复获取。单槽互斥、身份、真实延迟、
    预算界全不动。能力边界如实：HTTP 断开不可及时察知，无 exact cancellation——断开的等待
    者占票直到其自身 limit 或 freeze，由守卫/冻结解释，不偷放给他人。
"""
import time
from collections import deque

MAX_SLOT_EVENTS = 8192
FROZEN_REPLY = {"action": "error", "status": 503, "code": "run_frozen", "message": "bench run is frozen"}


class FsmSlotPolicy:
    def _fsm_slots_init(self):
        self.deadline_mono_ns = None
        self.born_mono_ns = time.monotonic_ns()
        self.fsm_slot_events = []
        self.fsm_slot_dropped = 0
        self.fsm_wait_queues = {}        # tool -> deque[(session, call_id, ticket)]
        self.fsm_ticket_seq = 0

    def bind_deadline_clock(self, deadline_mono_ns):
        """case 侧把真实 run deadline（_watch 的超时沿）交给槽守卫。绑定前回退机器出生
        时刻＋deadline_s：只会更早到界（保守方向），不会等过真实停止。"""
        self.deadline_mono_ns = int(deadline_mono_ns)

    def _slot_wait_limit_s(self):
        deadline = self.deadline_mono_ns
        if deadline is None:
            deadline = self.born_mono_ns + int(float(self.budgets.get("deadline_s") or 0.0) * 1e9)
        return max(0.0, (deadline - time.monotonic_ns()) / 1e9)

    def _slot_event(self, stage, tool, session, **fields):
        event = {"stage": stage, "at_ns": time.time_ns(), "seq": self.requests,
                 "tool": tool, "session": session}
        event.update(fields)
        if len(self.fsm_slot_events) < MAX_SLOT_EVENTS:
            self.fsm_slot_events.append(event)
        else:
            self.fsm_slot_dropped += 1

    def _held_by_session(self, name, session):
        holder = self.fsm_busy.get(name)
        return holder is not None and holder[0] == session

    def _ticket_admitted(self, name, ticket):
        queue = self.fsm_wait_queues.get(name)
        return bool(queue) and queue[0] is ticket and self.fsm_busy.get(name) is None

    def _drop_ticket(self, name, ticket):
        queue = self.fsm_wait_queues.get(name)
        if queue is not None:
            try:
                queue.remove(ticket)
            except ValueError:
                pass

    def _release_on_real_result(self, payload):
        """只有持槽 session 带回该次 call_id 的真实结果才释放；重放/伪造 id/他 session
        不释放，也不转让给任何 session。释放后 FIFO 头票经 notify 获槽。"""
        session = payload.get("session_id")
        result_id = (payload.get("last_tool_result") or {}).get("toolCallId")
        released = []
        if result_id is None:
            return released
        with self.fsm_cv:
            for name, holder in list(self.fsm_busy.items()):
                if holder[0] == session and holder[1] == result_id:
                    del self.fsm_busy[name]
                    released.append((name, holder))
            if released:
                self.fsm_cv.notify_all()
        at_ns = time.time_ns()
        for name, holder in released:
            self._slot_event("released", name, holder[0], call_id=holder[1],
                             held_ms=(at_ns - holder[2]) // 1_000_000)
        return released

    def _slot_hold(self, payload, decision, limit_s=None):
        """同名 fsm 工具跨 session 单槽互斥保持不变；等待改 FIFO ticket；上限＝case 剩余
        deadline（有限，无客户端耐心硬编码）。"""
        name = decision.get("name") or ""
        if not self.serialize_fsm_tools or decision.get("action") != "tool" or not name.startswith("fsm_"):
            return decision
        session, call_id = payload.get("session_id"), decision.get("id")
        started = time.time_ns()
        with self.fsm_cv:
            if self._held_by_session(name, session):
                self._slot_event("acquired", name, session, call_id=call_id, waited_ms=0, replay=True)
                return decision
            queue = self.fsm_wait_queues.setdefault(name, deque())
            ticket = next((entry for entry in queue if entry[0] == session and entry[1] == call_id), None)
            fresh = ticket is None
            if fresh:
                self.fsm_ticket_seq += 1
                ticket = (session, call_id, self.fsm_ticket_seq)
                queue.append(ticket)
            limit = self._slot_wait_limit_s() if limit_s is None else float(limit_s)
        self._slot_event("queued", name, session, call_id=call_id, ticket=ticket[2],
                         limit_s=round(limit, 3), reused=not fresh)
        with self.fsm_cv:
            self.fsm_cv.wait_for(lambda: self.frozen_ns is not None
                                 or self._ticket_admitted(name, ticket)
                                 or self._held_by_session(name, session), timeout=limit)
            if self.frozen_ns is not None:
                self._drop_ticket(name, ticket)
                self.fsm_cv.notify_all()
                self._slot_event("frozen_wake", name, session, ticket=ticket[2])
                return dict(FROZEN_REPLY)
            if self._held_by_session(name, session):
                self._slot_event("acquired", name, session, call_id=call_id, waited_ms=0,
                                 replay=True, twin=True)
                return decision
            if not self._ticket_admitted(name, ticket):
                holder = self.fsm_busy.get(name)
                held_by = holder[0] if holder is not None else "queue"
                self._drop_ticket(name, ticket)
                self.fsm_cv.notify_all()
                self._slot_event("deadline", name, session, held_by=held_by,
                                 limit_s=round(limit, 3), ticket=ticket[2])
                return self.fault("fsm_tool_slot_timeout",
                                  "%s held by %s over %.1fs (slot guard = case remaining deadline)"
                                  % (name, held_by, limit), payload)
            self.fsm_wait_queues[name].remove(ticket)
            acquired_at = time.time_ns()
            self.fsm_busy[name] = (session, call_id, acquired_at)
            waited = acquired_at - started
            if waited > 1_000_000:
                self.fsm_holds["count"] += 1
                self.fsm_holds["waited_ns"] += waited
                self.fsm_holds["max_wait_ns"] = max(self.fsm_holds["max_wait_ns"], waited)
        self._slot_event("acquired", name, session, call_id=call_id, ticket=ticket[2],
                         waited_ms=waited // 1_000_000, replay=False)
        return decision

    def fsm_slot_summary(self):
        with self.fsm_cv:
            return {"holds": dict(self.fsm_holds),
                    "busy": {name: {"session": holder[0], "call_id": holder[1]}
                             for name, holder in self.fsm_busy.items()},
                    "queues": {name: [{"session": t[0], "call_id": t[1], "ticket": t[2]}
                                      for t in queue]
                               for name, queue in self.fsm_wait_queues.items() if queue},
                    "events": len(self.fsm_slot_events),
                    "events_dropped": self.fsm_slot_dropped}
