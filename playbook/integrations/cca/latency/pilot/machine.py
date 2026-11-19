"""Pilot 判定机：冻结 ScenarioMachine 之上把每任务等待移到 Mock 执行层。

控制器协议（mock_protocol._handler）先在全局锁内调 decide（纯簿记），再在锁外调
hold——本子类在 hold 中对“首个写稿步”决策延迟 planned_sleep_ns：等待发生在 Mock
执行层、不占全局决策锁、不依赖任何 OC 工具权限；ThreadingHTTPServer 每请求一线程，
两个 worker 的等待窗口可实测重叠。同活 worker 的传输重放由冻结机指纹去重挡下（缓存
决策不再产生 pending，不重睡）；recover 的新会话绑定同任务＝新 attempt，由
PilotWorkerBook 重新抽样。等待窗口（unix ns 域）写入 worker record，供关联器做重叠
与分账，不与 perf_counter 域混算。

entries 模式：Main 的真实 init 命令追加生产自有 --scope-file（默认 scope 无 entries，
entries 只能经 init 落权威）；其余 Main 步骤与冻结剧本一致。
"""
import time

from cca_bench.suites.mock_machine import ScenarioMachine
from cca_bench.suites.mock_main import PASSED, MainScript, moved

from pilot.fsm_slots import FsmSlotPolicy
from pilot.worker_wait import PilotWorkerBook


class PilotMainScript(MainScript):
    def __init__(self, workers, entry_provider, tag_line, inject=None, scope_file=None):
        super().__init__(workers, entry_provider, tag_line, inject)
        self.scope_file = scope_file

    def _advance(self):
        if self.stage != "prepare" or self.scope_file is None:
            super()._advance()
            return
        variables = self.vars
        self.queue += [self._bash(f"init {self._ident()} --source-root {variables['S']}"
                                  f" --scope-file {self.scope_file} --operation bench-init", r'"nodes"',
                                  lambda text: self.stats["timeline"].setdefault("init_done_ns", time.time_ns())),
                       ("fsm_fsm_submit_self_check", {"target": "A_LOOP", "checks": []}, PASSED, None),
                       ("fsm_fsm_try_transition", {"target": "A_LOOP"}, moved("A_LOOP"), None),
                       ("fsm_fsm_get_state", {}, r'"const_vars"', None)]
        self.stage = "loop"
        self.stats["timeline"]["analysis_start_ns"] = time.time_ns()


class PilotMachine(FsmSlotPolicy, ScenarioMachine):
    def __init__(self, ledger, level, seed, budgets, deltas, workspace, root_session, entry_provider,
                 worker_tail="product", inject=None, rate429=None, compaction=None, on_call=None,
                 serialize_fsm_tools=True, scope_file=None):
        super().__init__(ledger, level, seed, budgets, deltas, workspace, root_session, entry_provider,
                         worker_tail=worker_tail, inject=inject, rate429=rate429, compaction=compaction,
                         on_call=on_call, serialize_fsm_tools=serialize_fsm_tools)
        # 传 self.inject（冻结机已默认 Injection()）而非原始参数：MainScript/WorkerBook 不自建默认，
        # 传 None 会在首次 _loop()/compile 时 AttributeError（f3 req8 首错根因）。
        self.workers = PilotWorkerBook(level.name, deltas, ledger, workspace, root_session, worker_tail, self.inject)
        self.main = PilotMainScript(self.workers, entry_provider, self.tag_line, self.inject, scope_file=scope_file)
        # fsm 槽策略 adapter（pilot/fsm_slots.py）：保单槽身份串行，释放按真实 toolCallId
        # 结果、守卫绑定 case 剩余 deadline；fsm_busy 值为 (session, call_id, at_ns) 元组。
        self._fsm_slots_init()

    def decide(self, payload):
        """意外异常围栏（f3）＋槽释放（先于分类：回执里带该次 call_id 真实结果才放）。"""
        try:
            self._release_on_real_result(payload)
            return super().decide(payload)
        except BaseException as error:  # noqa: BLE001 - 不吞错：落首错＋回 500，不让 OC 盲重试
            import traceback
            from cca_bench.mock_steps import fault_error
            reason = "%s: %s | %s" % (type(error).__name__, error, traceback.format_exc()[-1200:].replace(chr(10), " | "))
            self.fault("controller_handler_error", reason, payload)
            return fault_error(reason)

    def hold(self, payload, decision, limit_s=None):
        """hold 在控制器锁外（v1 新增缝）：裸异常会断连并被 OC retry 掩成 client_retry
        （d16 首因定性教训），必须与 decide 同纪律：落首错、回协议可见错误。"""
        try:
            return self._hold_step(payload, decision, limit_s)
        except BaseException as error:  # noqa: BLE001 - 不吞错：hold 侧异常协议可见，不断连
            import traceback
            from cca_bench.mock_steps import fault_error
            reason = "%s: %s | %s" % (type(error).__name__, error, traceback.format_exc()[-1200:].replace(chr(10), " | "))
            self.fault("controller_hold_error", reason, payload)
            return fault_error(reason)

    def _hold_step(self, payload, decision, limit_s):
        state = self.workers.by_session.get(payload.get("session_id"))
        if state is not None and decision.get("action") == "tool":
            pending = state.record.pop("pending_wait_ns", None)
            if pending:
                started, planned = time.time_ns(), pending
                mono_start = time.monotonic_ns()
                time.sleep(planned / 1e9)
                ended = time.time_ns()
                state.record.update(wait_start_ns=started, wait_end_ns=ended,
                                    wait_actual_ns=ended - started, wait_planned_ns=planned,
                                    wait_actual_mono_ns=time.monotonic_ns() - mono_start)
        return self._slot_hold(payload, decision, limit_s)
