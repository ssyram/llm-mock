# f3 定点修复收尾（bf18f625）

根因/复现/修复/生产缺陷留档全在 `f3-first-failure-root-cause.md`。要点：

**根因（确定性）**：`stderr.log` 完整 traceback＝我的 `PilotMachine` 重建 workers/main 时传原始 `inject`（None）而非 `self.inject`（冻结机已默认 Injection()）；req8＝首次 `_loop()` 即 `AttributeError: 'NoneType'.main_extra` → handler 线程裸死 → `RemoteDisconnected` → 502 → OC retry → 冻结。f2 重放 harness 显式传 `Injection()` 掩盖了它，f3 原字节补齐复现。

**修复**：根因一行（传 `self.inject`）＋ `PilotMachine.decide` 意外异常围栏（首错+traceback 落 faults/ledger、冻结本 run、回协议可见错误，不吞错不重试）。冻结 `mock_protocol.do_POST` 无异常围栏＝生产缺陷，已给 owner 原调用/真实接口（mock_protocol.py:91 + 上述 traceback），不改旧 SUT。

**确定性复现**：`tests/test_f3_rework.py` 两项全绿——f3 全部 8 份原字节 stdin（req8 sha16 完整性校验、进程内直读零外印）经真实 controller（与 case_body 同形工厂：不传 inject）＋真实 mount 重放：req1–7 与 f3 逐条一致、**req8 恢复 reserve bash 决策**、8 次 decide 全记录零断连；意外异常注入回协议可见错误＋ledger 首错＋冻结。`tests/run_all.py` 十一组 exit 0。

**新 SHA256 前 16**：`pilot/machine.py` 5b376e8cf7363c64 · `tests/test_f3_rework.py` fa3d0e5b77ee01c8。原件/输入记录/清理回执未动；未启动 f4/entries/完整 pilot（a688 唯一后续调度）；self-analysis 未动。
