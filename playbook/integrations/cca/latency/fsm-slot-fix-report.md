# fsm-slot-fix-report — C16 harness fsm 槽策略一次修（gate-latency-mock-148）

委托：a688 经 parent(01a1d3f3) 1794819122983170000.md；owner 证据 `../cca-98-99-dispatch/pilot-148-matrix1-partial-evidence.json`。写域仅本目录；冻结源/SUT/产品/权限/OCFSM/原件未动（冻结 home 3h 内零 .py 改动）；self-analysis 未碰；未跑矩阵/完整 pilot/OC native/c16/x32/fullset。

## 旧槽语义（冻结实现核实，非推测）

`cca-e2e-99…/suites/mock_machine.py ScenarioMachine`（冻结，只读核实）：

1. 槽键＝**fsm 工具名**（`fsm_busy`），跨全部 session 单槽互斥——身份保护：防宿主进程×工具名的身份串扰（旧 v2 并发曾把 w15 回执给 w14）。worker 剧本尾（`mock_worker.PRODUCT_TAIL`）含 `fsm_fsm_submit_self_check`×2，故 C16 下 root+16 worker 同名争槽。
2. 释放点＝**持槽 session 的下一个模型请求**（`decide` 入口释放）。mock 协议对"工具真实执行完"无更早原生观测——lease 边界＝下一模型请求，不是真工具完成；本轮保持该边界并明示分列。
3. 排队守卫＝`hold(limit_s=20.0)` **固定 20s**。真实 OC 侧 fsm 往返随并发退化（owner 实测排除模拟 sleep 后 fsm→fsm 链隙：C2 p50 0.396s/max 1.106s → C8 p50 1.661s/max 14.329s → C16 p50 2.313s/max 9.396s 截尾），16+ 会话同名合法排队可超 20s → `fsm_tool_slot_timeout` 冻结。判定与 owner 一致：harness 槽策略撞真实退化，非 mock 慢/门禁/图/DB 问题。

## 新策略（仅测试 adapter 层，冻结源零改动）

`pilot/fsm_slots.py`（新，FsmSlotPolicy mixin）＋ `pilot/machine.py` 接线＋ `pilot/case_body.py`（`_watch` 绑沿、落盘）＋ `pilot/failure_dump.py`（异常回执拆分）：

1. **身份保护不动**：仍每 fsm 工具名单槽跨 session 互斥，未改 (session,tool) 并行，未动任何 FSM 身份 TTL。
2. **释放收紧为真结果触发**：`fsm_busy[name]` 改存 `(session, call_id, acquired_ns)` 元组；只有持槽 session 带回**该次调用的真实 toolCallId 结果**才释放。传输重放（结果 id 是上一步的）、伪造 id、他 session 一律不释放也不转让。冻结机按 session 字符串比较的释放循环因元组值自然失效——不是绕过守卫，是把释放权唯一化。
3. **守卫有限且绑真实预算**：等待上限＝case 剩余 deadline（`_watch` 的超时沿，monotonic 同域；绑定前回退机器出生+deadline_s，只更保守）。预算内排队不再 20s 误杀；耗尽时按 `fsm_tool_slot_timeout` 明确首错冻结（message 带 `slot guard = case remaining deadline` 与实际秒数），随后请求全 `run_frozen`、零新工具。无取消 guard、无无限等、无伪结果释放。已 claim 持槽者异常（如伪造回执 `unexpected_tool_result`）冻结保首错，槽不转任何 session；watcher 对 OC 重连重试仍走 `client_retry_observed` 冻结+owned stop（既有路径）。
4. **真实延迟照记不抹**：新增 `fsm_slot_events`（stage=queued/acquired/released/deadline/frozen_wake，含 at_ns、seq（controller 请求序，可对 `controller-calls.jsonl`）、tool、session、call_id、waited_ms、held_ms、limit_s；上限 8192 条+dropped 计数；无任何密钥）＋ 保留冻结 `fsm_holds` 计数；成功路径落 `run/fsm-slots.json`，异常路径入 `cleanup.json`（`fsm_slots`+尾 64 事件）。不加新泛化观测系统。

**口径声明**：harness `hold` 等待（排队等槽）与 nativeFSM 真实执行分列；fsm→fsm 链隙含队列/模型/调度间隙，不得直接当 FSM 服务器耗时。

## C2/C8 可比性

C2/C8 已收数（各 35 gate、missing 0、87.090/86.267ms）不重跑。其数字在**旧槽策略域**（固定 20s 守卫、任意下一请求释放）；本轮起为**新策略域**（结果释放+预算界守卫）。门禁 RTT 结论（并发不涨门禁）不受槽策略影响，但 c16/x32 新格与 C2/C8 并格时按新旧策略域标注，不无条件混同。c16/x32 单次重跑由 a688 安排，本轮不发车。

## 测试（真实路径，非假 dict）

`tests/test_fsm_slot_policy.py`＋`tests/test_fsm_slot_guard.py`：真实 `mock_protocol.start_controller` HTTP 端点＋真实 `PilotMachine`/`PilotWorkerBook`，worker 经 bootstrap/read/write 真实步进到 `PRODUCT_TAIL[0]` 同名槽。覆盖：两 session 同名互斥+身份不串（各自 call id）；owner 合法结果释放；重放不释放不偷槽（旧语义重放会先释放再重排）；预算界明确 fault+零新工具+不误放；fakeclock 预算域过 25s（>旧 20s）仍继续排队（真实等待仅 ~0.5s）；伪造 toolCallId 不释放且冻结保首错；客户端中止不误伤（孤儿 handler 槽身份不变、BrokenPipe 为预期噪音）。

命令与退出码（cwd=tests/）：

- `python3 test_fsm_slot_policy.py` → PASS, exit 0
- `python3 test_fsm_slot_guard.py` → 3 PASS, exit 0
- `python3 run_all.py` → 14/14 全绿 exit 0（两次：拆分前 exit 0、终版拆分后 exit 0；终版为准）

## 代码 + jobSHA

- `pilot/fsm_slots.py`（新） ce73fe5ac726484c…cfeadcc2a8（102 非空非注释 LOC）
- `pilot/failure_dump.py`（新，dump_failure/_write_cleanup 自 case_body 原样拆分＋槽尾迹） b7d87558e6f6a84d…（26）
- `pilot/machine.py` 8678f89b16dbfe12…（67）
- `pilot/case_body.py` 9c0c48cd84cb2151…（186）
- `tests/test_fsm_slot_policy.py` 4305283eb1ede4b0…（157）
- `tests/test_fsm_slot_guard.py` f2a0c6763a7c049e…（104）
- `tests/run_all.py` 3510f297da933e2d…（32，注册两新测试）
- jobSHA（上述 7 文件串联 sha256）：`6c3b742e37be94b2a8a213e6d760f2dc3ffec1924d0e0ce446b925505dc16459`；pilot-job-spec.json `a46abe753e7cbffe…`（未改）

每文件 ≤200 非空非注释 LOC；无 commit。边界与风险：预算界内单槽串行仍在（这是身份保护的代价，真实 fsm 退化会照实体现在排队/等待事件里，不会被抹掉）；若 C32 在 900s 预算内仍触 `fsm_tool_slot_timeout`，那是该并发的真实排队超预算信号，不可为求绿放宽——放宽需 owner 决策（多槽会弱化身份保护）。
