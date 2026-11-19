# f2 第 8 请求首败取证结论（新增文件；.pi/r/f2 与 .pi/r/148ctl-f2 原件未动）

## 已排除（真实证据，非推断）

- **执行位/env/mount 形态**：f2 mount 已是显式解释器；req1-7 同一路径全部成功（probe 85942/85981/86007/86034/86066/86093/86137 均有 /decide span，决策序列 title→enter_fsm→get_state→bash(init)→submit_self_check→try_transition→get_state 与 ledger/controller-calls 逐条一致）。
- **probe-86038 归属**：argv[1:]=["--workspace",W] ＝ `cca_service.py --workspace W`（常驻服务，由 seq4 init 的 ensure_service 拉起）；其 750.781 退出与清理回执（stop receipts 全 terminated、unconfirmed 空）吻合，是 cleanup SIGTERM 而非崩溃——**产品 CLI，与 reply 无关**。
- **脚本/协议形状层崩溃**：用 f2 OC DB 只读副本（含 WAL，复制到 f2-forensics/，原件未动）抽取全部原文消息（user 提示＋6 个 tool 结果），重构 8 个请求：(a) 直连统一形状逐请求冷启动 1-7 与 f2 逐条一致、req8 正常决策；(b) 经**真实 mock-llm-server**（真实 add/真实 mount 命令、SSE 响应、prompt_cache_key=session）全序列重放：req1-7 与 f2 逐条一致、**req8（A_LOOP 首个 reserve bash 决策）经真实链路正常返回**（test_f2_rework 全绿）。服务器归一化形状（system/user content 为 str、toolResult 块无 type 字段、options/sessionId 来源）均已覆盖。
- **服务器解码/路由**：req8 的 reply 子进程确实被 spawn（probe-86180 entry）⇒ 服务器解码成功；脚本层无静默分支（所有错误路径都打印 stdout 错误对象）。

## 未证与剩余假设（如实）

真实 req8 输入 ≈75KB+，其中 ~34KB 为 OC 系统提示原文（含工具 schema），**不可离线恢复**（服务器未开 capture，OC 未存原文；oc.log 第 8 条 stream 行疑似随 SIGTERM 缓冲丢失——末行止于 loop step=6）。故"f2 真实 req8 上 reply 52ms 退出且无 decide"的触发器无法离线定论；剩余假设两类：真实输入内容触发的脚本早错（stdout 错误对象→500→retry，与全部观测一致），或瞬时 controller 连接失败（原 probe 连接失败不留痕，无法回溯区分）。

## 最小修复（本域，f3 首现即抓全量证据；产品/冻结源/权限零改动）

1. `pilot/reply_trace.py`（mount 改挂 wrapper，协议透传 stdout/exitcode 零行为变化）：逐次落 `run/reply-trace/stdin-*.json` 原文＋`outcome-*.json`（exit/wall/stdin_bytes/stdout_head/stderr_tail）——f3 若复发，失败请求的**精确原文与错误**本地可得。
2. `probe/sitecustomize.py`：request/getresponse 失败均戳 `http_span_error`（连接失败不再无痕）；修两个真实缺陷——atexit 戳无守卫（宿主目录先删即崩）、http 包装把 stdlib 默认 `headers={}` 误改 `None`。
3. 短测 `tests/test_f2_rework.py` 三项全绿：真实 server 全序列重放（1-7 一致＋req8 决策＋8 份 outcome）、wrapper 失败路径本地留首错（no_controller 例）、probe 失败戳。`tests/run_all.py` 十组 exit 0。
