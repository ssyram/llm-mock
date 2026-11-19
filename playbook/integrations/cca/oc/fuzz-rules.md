# Fuzz 规则（对实际生产生成命令；固定 seed、有界预算、失败可重放）

对象：`run-mock0.sh` 背后的打包生成命令（`run_cca_bench.sh light --suite mock --only <case>`）。不 fuzz 共享 daemon/生产队列；每 case 独占 lane，同 worker 串行派发；与人工 tmux 逐段观看**共用同一 ledger+receipt 断言源**，样本分账（不建第二套控制器）。

## 1. 事件模型

- 合法事件：reserve→0.5–3s 任务等待→门禁提交→释放→补派；worker 工具步（FSM 查询/SQL/写/提交门禁）；分页 result_ref 读取（>24576B 封套→Read 解包）；压缩请求（count 续行）；Stop 门裁决；终门；产品 SQL 终态读取；在途 merge→filter-out→partial kill 分支。
- 非法/扰动事件（一次一发，其余时刻同正向路径）：
  - 协议异常 7 类（fsm_unexpected_reject、duplicate_tool_result、resubmit_after_success、client_auto_retry、main_no_progress_loop、worker_spawns_worker、compaction_reply_missing_count）。
  - 声明负载（非异常）：rate429_declared_load @0.3（与 compaction 分开测，不假定因果）。
  - 图扰动：随机加点/加边（多/少按档位预算；撤点撤边走 global-modify(retractions/remove_nodes)、改性质走 update——旧 prune 三命令只做负测分账）。
  - 预算触发（非注入）：六限任一超限。
- 事件生成器：产品仓 `Injection`/`ScenarioMachine`/`DeltaBook` 现有实现；本规则只选参数不新增事件类型。

## 2. 参数域与 seed（与 fuzz-plan.json 一致；计划为唯一其相）

- 档位：mock-0（V32,无增量）已完成 g1 不重跑；7 故障+声明负载逐 case 在计划；mock-1（V256,p=0.10）增量对照 planned-next；mock-2+/10M 不在本轮。
- seed：当前可执行集全部 s1（light case_id 内嵌，不可经选择器改）；heavy 模板 seed 1..5 属规格域未开。**能力边界：seed 可复现决策序列（ScenarioMachine 确定性），不可精确重放真 OC 调度/时序**；失败重放绑定=冻结版本(manifest sha)+完整 case 参数+实际 events 轨迹（spans/ledger）重跑比对。
- 并发：para 2（mock-0）/4（mock-1）；max_in_one_batch=16（教程专用 2 档另列 G8）。
- 预算：六限沿用 case budgets()；战役预算以计划文件 budgets 为准（总 wall 5400s、首败即停）。

## 3. 预期性质与独立判据（状态见 coverage A2；P2/P8 当前未测）

- P1 首个协议异常原子冻结：冻结后 `post_freeze_tool_results==0`；判据=terminal-receipt + ledger 重放。
- P2 有界停止（**未测**：需故障 case 实跑+产品插桩）：验收=请求/文件增长静止 witness，owned_stop 列表/HTTP500/freeze 不算；cleanup 时延≠OC 停止时延；不可观测写 unobserved 不写 0。
- P3 重复结果无副作用：同请求原样重放被确认（identical_replay_acknowledged）且状态不变；伪新请求必异常。
- P4 正向闭合：两终门+SQL 终态 finals≥1、accepted≥functions、无未完任务；判据=产品 SQL 直读。
- P5 无未声明客户端重试：非声明 429 的 OC 重试→冻结（失败性质，出现即停战保留首错）。
- P6 merge→filter-out→partial kill：增归并后原目标提交被 filter-out 且 partial kill 只作用该 SCC；判据=ledger 调度 witness+SQL 终态，不只断终态。
- P7 .version 闸：快照与工作区 .version 不一致→**exit 2**（精确值断言）。
- P8 开销分账：业务等待/控制面/FSM 接入/观察统计分开出数；禁止 wall−Σsleep 冒充纯框架时间。
- 独立判据文件：`mock-ledger.jsonl`（每请求恰一条）、`events/spans.jsonl`、`terminal-receipt.json`、`result.json`、`l/setup.json`、`l/logs/*`；同 seed 同输入重放比对 ledger 决策序列一致。

## 4. 停止条件与失败保留（由 run-fuzz-wave.sh 执行）

- 缺省 dry-run 只展开计划；显式 `--execute` 才逐 case 调实体入口（MODE=old-replay，每 case 独立新 out，首败即停保现场）。
- 单 case 首失败即停（不重试打磨）；保 run_dir/seed/原始回执/首错全文；记入 coverage B 表 failed 行；新 attempt 新目录。
- 战役预算以 fuzz-plan.json budgets 为准（总 wall 5400s）；已绿证据按 hash/版本适用域登记复用；冻结 hash/新 setup 发布后受影响链重跑。

## 5. 重放命令

```bash
bash <本目录>/run-fuzz-wave.sh                 # dry-run 展开计划（不执行）
bash <本目录>/run-fuzz-wave.sh --execute       # 逐 case 真跑（首败即停）
MODE=old-replay OC_MOCK_PRODUCT=/tmp/oc-mock-pb-sut/current-sut OC_MOCK_OUT=/tmp/oc-mock-pb-matrix-old \
  bash <本目录>/run-mock0.sh [case-substr]     # 单 case（g1 口径；/tmp 失效先按 README 重建并校验 manifest）
python3 <SUT>/scripts/cca_bench.py collect --run-dir <out>/runs/<run_id>
```
