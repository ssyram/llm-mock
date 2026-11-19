# f3 首错根因与修复（新增文件；f1/f2/f3 原件与控制稿未动）

## 根因（确定性，非推断）

`.pi/r/148ctl-f3/stderr.log` 捕获的 controller handler 线程完整 traceback：

```
socketserver process_request_thread → http.server handle_one_request → do_POST
→ mock_machine.py:66 decide → :144 _guarded → mock_main.py:75 step → :110 _advance → :126 _loop
→ extra = self.inject.main_extra(self)
AttributeError: 'NoneType' object has no attribute 'main_extra'
```

**我的 `PilotMachine.__init__` 缺陷**：重建 `self.workers/self.main` 时传的是**原始 `inject` 参数（case_body 工厂不传 → None）**，而冻结 `ScenarioMachine` 已把 `inject or Injection()` 存进 `self.inject`；冻结 `MainScript/WorkerBook` 不自建默认。seq1–7 走 prepare 队列从不进 `_loop`，**req8＝首次 `_loop()` 调用即 AttributeError** → handler 线程裸死 → 连接无响应关闭（reply 侧 `RemoteDisconnected`→502→OC retry→冻结）。f2 重放 harness 显式传了 `Injection()`，恰好掩盖此缺陷——本轮以 f3 原字节补齐该形态复现。

## 修复（本域根因修复＋最小围栏；冻结源零改动）

1. **根因**（`pilot/machine.py`）：重建 workers/main 改传 `self.inject`（默认化后的 Injection）。
2. **围栏**（`PilotMachine.decide`）：冻结机只接 `MockFault`，其他异常本会裸断连。现在捕获意外异常 → `self.fault("controller_handler_error", 首错+traceback尾)`（落 faults+ledger、冻结本 run，不给 OC 盲重试留门）→ 返回协议可见错误（经 reply/mount 成 500）。不吞错、不重试。
3. **生产缺陷留 owner（不改旧 SUT）**：冻结 `mock_protocol._handler.do_POST`（mock_protocol.py:91 `decision = machine.decide(payload)`）对机器实现抛出的非 MockFault 异常无围栏——handler 线程死亡表现为客户端裸断连（本例原签名即此）。真实接口：`start_controller(machine_factory)` 构造的机器对象须保证 `decide()` 不抛非 MockFault，或由调用侧包装（本域已按后者执行）。原例：f3 req8 上述 traceback。

## 确定性复现（原字节，未打印受保护内容）

`tests/test_f3_rework.py` 两项全绿：
- `test_req8_original_bytes_now_decide_normally`：f3 全部 8 份原始 stdin（req8 86,877B，sha16=bf1e129eba880934 完整性校验，进程内直读不外印）经**真实 controller（工厂与 case_body 同形：不传 inject）＋真实 mount 命令**逐请求重放：req1=title、req2–7 决策序列与 f3 逐条一致（enter_fsm→get_state→bash→self_check→try_transition→get_state）、**req8 恢复 A_LOOP 首个 reserve bash 决策**，8 次 decide 全记录、零 fault、零断连。
- `test_unexpected_error_fenced_visible_and_frozen`：注入 `main.step` 抛 RuntimeError → 协议响应含首错类与信息、`faults[0].kind=controller_handler_error` 落 ledger、机器冻结。

`tests/run_all.py` 十一组回归一次 **exit 0**；全 py_compile；LOC≤200。新 SHA256 前 16：`pilot/machine.py` 5b376e8cf7363c64 · `tests/test_f3_rework.py` fa3d0e5b77ee01c8。

## 未跑边界

不启动 f4/entries/完整 pilot（a688 唯一后续调度）；f1/f2/f3 raw 与 270 输入记录未动；controller 清理原回执（全 terminated/unconfirmed 空）复用不重起 OC；self-analysis 未动。
