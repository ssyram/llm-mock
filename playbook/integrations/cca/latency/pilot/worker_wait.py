"""Pilot worker 执行层：桥边增量簿与“等待放 Mock 执行层”的 worker 步进机。

PilotDeltaBook：在冻结 DeltaBook 之上加 (a) 确定性桥边——首个含桥 caller 的合法
analysis 任务把 closure→不可达子图的边写进自己的 findings，结构上保证触发一次（未触发
由 case body 判违规，不靠随机碰撞）；桥边计入边预算，预算不足时记 refused 不静默丢。
(b) 按 (seed, 逻辑标签, attempt) 键的睡眠抽样：同活 worker 重入/传输重放不重抽；仅
recover 产生的新执行尝试（新会话绑定同标签）递增 attempt 并重抽。

PilotWorkerBook：编译后删除 bash sleep 步（生产 bash 白名单无 sleep，等待不放 OC 工具），
记录首个写稿步索引；该步决策由 PilotMachine.hold 在控制器全局锁外延迟 planned_sleep_ns，
即“认领并读包之后、首次写稿之前”的真实等待窗口。
"""
import random
import threading

from cca_bench.suites.mock_worker import BOOTSTRAP, WorkerBook
from cca_bench.suites.mock_delta import DeltaBook


class PilotDeltaBook(DeltaBook):
    def __init__(self, level, seed, initial_nodes, initial_edges, budgets, bridge=None, extern_marks=True):
        super().__init__(level, seed, initial_nodes, initial_edges, budgets, extern_marks=extern_marks)
        self.bridge = dict(bridge) if bridge else None
        self.bridge_state = "pending" if bridge else "not-configured"
        self.bridge_records = []

    def sleep_for(self, label, attempt):
        low, high = self.level.sleep_s_range
        return random.Random(f"{self.seed}:sleep:{label}:a{attempt}").uniform(low, high)

    def draw(self, package, held=()):
        outcome = super().draw(package, held)
        record, findings = outcome["record"], outcome["findings"]
        if self.bridge is not None and self.bridge_state == "pending":
            targets = {target["id"] for target in package.get("targets") or ()}
            eligible = (package.get("phase") == "analysis" and package.get("analysis_type") == "normal"
                        and self.bridge["caller_id"] in targets)
            granted = self._take("facts", 1, self.edge_budget) if eligible else 0
            if eligible:
                if granted:
                    findings.setdefault("edges", []).append(
                        {"caller": self.bridge["caller_id"], "callee": self.bridge["callee_id"],
                         "reason": self.bridge["reason"], "check": "edge-check called: pilot bridge edge"})
                    findings.setdefault("self_check", {})[self.bridge["caller_id"]] = \
                        "edge-adding-check done: edges complete under current context"
                    self.bridge_state = "fired"
                else:
                    self.bridge_state = "refused-no-budget"
                self.bridge_records.append({"label": record["label"], "granted": bool(granted),
                                            "state": self.bridge_state, "record": record["planned"]})
        return outcome


class PilotWorkerBook(WorkerBook):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.attempts = {}
        self.attempt_lock = threading.Lock()

    def _compile(self, state):
        super()._compile(state)
        label = state.record.get("logical_label")
        # 真实任务包 phase（冻结 _compile 已把 package["phase"] 落在 meta）必须进 record：
        # 判重按 (phase,target)，缺 phase 是硬错，不默认不按 label 猜（f4 返工项）。
        state.record["phase"] = state.meta.get("phase")
        with self.attempt_lock:
            self.attempts[label] = self.attempts.get(label, 0) + 1
            attempt = self.attempts[label]
        state.record["attempt"] = attempt
        state.record["planned_sleep_ns"] = int(self.deltas.sleep_for(label, attempt) * 1e9)
        state.steps = tuple(step for step in state.steps if getattr(step, "sleep_s", None) != "draw")
        first_write = next((index for index, step in enumerate(state.steps)
                            if index >= len(BOOTSTRAP) and step.tool == "write"), None)
        if first_write is None:
            from cca_bench.suites.mock_results import MockFault
            raise MockFault("no_write_step", f"{label}: compiled script has no write step to gate the wait on")
        state.record["wait_at_index"] = first_write

    def step(self, payload, tag):
        decision = super().step(payload, tag)
        state = self.by_session.get(payload.get("session_id"))
        if state is not None and decision.get("action") == "tool":
            issued = state.index - 1
            if issued == state.record.get("wait_at_index") and "pending_wait_ns" not in state.record:
                state.record["pending_wait_ns"] = state.record.get("planned_sleep_ns")
        return decision
