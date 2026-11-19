# fsm-slot-fix-report.cf311fa9.32462beb — FIFO ticket 最小修（简短）

事实纠正已先行直发（parent guard KeyError=测试层瞬态≠d16；d16=submit槽排队30.27s未acquired+OC客户端耐心(12.7,30.3]s的client_retry边界，无handler崩证据，不宣handler崩）。本域旧raw/冻结源/产品未动；未跑d16/x32/pilot/native；无新actor源改动。

## 实现（仅 `pilot/fsm_slots.py`，单槽/身份/结果释放/预算界/真实延迟/OC耐心全不动）

每 tool 独立 FIFO 等待队列，ticket=(session, call_id, 全局序号)：后到不越先到（仅队头票+槽空可获）；owner 真实 result（持槽 session 带回该次 call_id）释放后才放下一票；同请求传输重试复用同票不重复排队（孪生线程见持槽者是自己即返回同决策）；freeze/预算耗尽清自己的票并 notify（先票退出不永久堵后票，不偷槽给任何人）；同 session 对自己正持有工具的重放保持快径不入队。守卫仍=case 剩余 deadline（有限），无客户端耐心硬编码（无 30s）。能力边界如实：HTTP 断开不可及时察知，**无 exact cancellation**——断开等待者占票至其自身 limit 或 freeze，由守卫/冻结解释。`queued` 事件带 ticket/reused，summary 增 queues 视图；首错/timeline 纪律不变。

## 测试（真实 controller HTTP + PilotMachine 直接并发；屏障=已落账槽事件，无 sleep 赌时序）

新 `tests/test_fsm_fifo_queue.py`（4 例）：≥3 session 同 tool 严格按 ticket 先后获槽（结构性快照证晚到未抢；释放对 call_id；w3 以 0.15s 模拟慢原生完成；queued limit_s>100 证预算未缩/无 30s 硬编码）；重试复用同票（队列长度1、票序号不增、孪生回同决策）；freeze 清票+拒新票+首错保留；先票 deadline 退出后票不被永久堵（清票+frozen 退出，busy 不偷）。既有 policy/guard 契约测试不动语义全过（guard 的空槽/owner 合法两分支已是显式枚举非 .get 掩）。

命令与 exit（cwd=tests/）：`test_fsm_slot_policy.py` 1/1×3 全 0；`test_fsm_slot_guard.py` 6/6×3 全 0；`test_fsm_fifo_queue.py` 4/4×3 全 0；`run_all.py` 16/16 exit 0 failures=[]。BrokenPipe 噪音仅后台释放线程被 stop 断连，预期。

## 界定（不粉饰）

FIFO 只消除**可证饥饿**（d16 实测后入队先获槽×3、先票饿死 30.27s 而其后服务量仅 14.114s）；**不保证过 C16**——client_retry 根因（OC 客户端耐心阈值，界 (12.7,30.3]s 未测得精确值）与队列总需求是否超耐心仍开放，14s 服务量 vs ~30s 耐心不构成存活保证。C32 排队需求更高，若总等待仍超耐心将同样 client_retry 冻结（此时为首错可见、槽事件/队列可归因）。

## SHA（本轮变化）

- `pilot/fsm_slots.py` `7ed86983374316e0…d09e9caf`（原 ce73fe5a…；149 非空非注释 LOC）
- `tests/test_fsm_fifo_queue.py` `f72e793cd5c13fc2…6d0f7c49e`（新，138）
- `tests/test_fsm_slot_policy.py` `1da50eaa1b99688f…b4f68b3f4`（spy: on_send/last_payload，160）
- `tests/test_fsm_slot_guard.py` `fa868dc4fa371dc4…54ecf19f8`（await_event 支持 occurrences 屏障，152）
- `tests/run_all.py` `52fb0eb73c5406a7…da14ff113e872`（注册 fifo 测试）
- 未变：`pilot/machine.py` 47d2b63d…、`pilot/case_body.py` 9c0c48cd…、`pilot/failure_dump.py` b7d87558…
- 新 jobSHA（8 文件串联）：`81dcf57853060585b2a57f9e99e1a0c8cb3046ab326b7f2c05e1ae140ef56bca`（原 1f206fe6…）

d16+x32 单次重跑由 a688 唯一安排。新旧策略域数值不混算；排队/延迟真实值照记不抹。
