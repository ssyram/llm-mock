# OC Mock 总剧本（真实 OpenCode × 私有真实 FSM × 真实产品生成命令 × mock-with-pi Mock LLM）

- 唯一可执行入口：本目录 `run-mock0.sh`（执行打包生成命令 `scripts/run_cca_bench.sh light --out <out> --suite mock --only <case>`，参数原样透传，冲突响亮失败；不手写等价命令）。
- 正文可追溯：每幕对应产品仓 `scripts/cca_bench/suites/mock_run.py` `start()/watch()/execute()/finish()` 与 `native_lane.py`；历史继承自用户 L11566/L11736/L11750/L11764/L11780/L11808/L12351 原话簇（考古报告 §1，不重复考古）。
- 版本域：每次运行前落盘 `evidence/env-<tag>.json`（产品 HEAD+dirty 数、mock-with-pi HEAD、mock-llm-server sha256、opencode/fsm 版本）。**当前产品树是改动中 main lane；主 lane owner（01a1cfbc）已通告 fast2 绿后 commit&push 发布稳定 hash（事件推送，不轮询）。任何绿只证明该次执行；D 后新 hash/.version/new setup 必须重跑受影响链。**

## 第0幕 适用条件（跑之前必须全真）

| 条件 | 判据 | 证据 |
|---|---|---|
| 冻结快照齐套 | 稳定 hash 快照 + `.version=2026.11.13-1`；**全新工作区，不复用旧 workspace/旧快照** | owner 稳定 hash 通告（待） |
| 真实二进制四件套 | `opencode`、`mcp-server-fsm`(+client/hook)、`mock-llm-server`(=3e5026a src，sha256 973bfb0b，cargo 判定与 HEAD 等价)、`fsm-plugin.js` | `evidence/env-*.json` |
| 出目录短路径且在 git 仓外 | FSM socket < AF_UNIX 104B；`run_cca_bench.sh` 自检拒绝仓内 | attempts/a0 反例（见 coverage B 表） |
| 已知失配不重撞 | bench worker 包解析器对当前树确定崩（B1）；不重试打磨 | coverage 缺口表 |

## 第0.5幕 快照与 .version 闸（owner 合同第 1/5 条）

- 真实动作：新 setup 从稳定 hash 快照建全新工作区；运行前快照 `.version` 与工作区 `_cca_analysis/.version` 一致才继续。
- 负测路径（分账，不混入正向）：两者不一致 → 进程 **exit 2**（精确断言退出码 2，不是非零）。
- 证据：setup.json、两处 `.version` 内容、退出码。

## 第1幕 准备：图 fixture 与隔离工作区（bench harness）

- 真实动作：`graph_catalog.obtain` 构造确定性图（mock-0=V32/K17/low-low/seed1，无增量；mock-1=V256 增量 p=0.10/new_edge 1；对照设计：**每档随机增量配同档无增量对照**）；`workspace_isolation.isolate_workspace(git=True)`；写 C 源。
- 证据：`runs/<id>/graphs/` + tables `graphs` 行（sha256/耗时）。

## 第2幕 私有真实 FSM

- `mcp-server-fsm serve --data-dir <run>/l/fsm`（私有，不连共享 daemon）；判据=15s 内 `server.sock`+`auth.token`；日志 `l/logs/fsm.*`。

## 第3幕 生产生成命令：setup_cca_v2 --register（正文级 argv）

```
python3 <产品>/scripts/setup_cca_v2.py --workspace <l>/w --source-root <l>/w/src --para 2 --batch-cap 16 \
  --prefix bench-<run_id> --fsm-data-dir <l>/fsm --server-url http://127.0.0.1:<oc_port> \
  --python python3 --opencode <opencode> --register
```
- 只追加 provider `bench-mock/bench-model` → `http://127.0.0.1:<mock_port>/bench/v1`；带 permission 覆写即响亮失败（不复制旧测试 permission=allow 假绿路径）。
- 证据：`l/setup.json`（launch_command/entry_command）、workspace `opencode.cca-v2-bench-<id>.json`。

## 第4幕 真实 OC serve

- `<launch_command> serve --hostname 127.0.0.1 --port <oc_port>`；判据=`GET /global/health`=200（90s 内）。**不 mock OC 本体**（用户证据白名单 L4831）。

## 第5幕 mock-with-pi Mock LLM 挂载（真二进制）

- `mock-llm-server --port <mock_port> --mounts-file <l>/mounts.json`（env `MOCK_CONTROLLER_URL`）+ `mock-llm-server add <产品>/scripts/cca_bench/mock_reply.py --name bench`。
- 模型可见路径：OC → mock-llm-server（每请求 fresh reply 脚本进程）→ controller 判定 → AssistantMessage/`{"error":{...}}`。每请求恰一条 `mock-ledger.jsonl` 有界记录（decisions>4KiB 只按尺寸留摘要）。
- 辅助请求（title/gate/compaction）全部入 ledger 分账，不当废信息丢弃。

## 第6幕 根会话与唯一投递

- `POST /session` → `<entry_command> analysis --session <root>`（产品入口脚本 enter_fsm 配置）→ `prompt_async` 单投（204；回执不明即异常不重投）。

## 第7幕 继承的主循环（用户 L11566 原话的实现）

- 流程：reserve → 每任务 **0.5–3s 模拟等待**（工具 sleep 级，每任务一次）→ 真实门禁提交（findings.json 唯一提交面）→ 释放占用 → 持续补派（回程即再 reserve）→ Analysis 终门 → EqClass 终门。
- **极端合法链（L11764，必须有直接走到的剧本）**：某点在途执行后他人将其归并入 SCC → reserve 时合法 / 提交时因新加边进入新 SCC → 该 SCC 被 filter-out → 对其实施 partial kill（kill 只作用于该 SCC）。
- 扰动（L11780）：Mock 随机挑图上点/边添加（多/少由档位预算控制），全过程留痕（采样/申请/应用/拒绝/重复分记）；预算用尽停止新增、完成已有。
- 有限反应（L11780）：除 Main 外每回复先检查请求合法；预期通过被拒=异常冻结交监护，**绝不循环撞 FSM/撑爆 transcript**；停止必须停真实 OC 活动（进程+文件增长双验），只回 HTTP 错不算停（防客户端无限重试）。
- 开销分账（L11750）：业务等待/控制面/FSM 接入（连接实际时间在调用端采）/观察统计分开；**不得用 wall−Σsleep 冒充纯框架时间**。
- 证据：ledger 逐请求决策（title/Stop门/压缩/Main步/worker步/协议异常恰居其一）、`events/spans.jsonl`、`main.stats.timeline`（含两终门）。

## 第8幕 EqClass 与新接口合同（owner 2026-11-13 五条）

- result_ref 封套：**stdout>24576B** 时只回 `{command,revision,result_ref,summary}`，完整 JSON 在 `result_ref.path`，须实际 Read 解包；不匹配封套判定场景当完整对象处理（envelope 判定负测分账）。
- scc-members 等 FSM 查询同链路；**scc-invariant 任务现派给 analyze-batch FSM（含 EqClass 阶段），必须有实际调度 witness**（不只断终态）。
- 撤点撤边：`to-global-modify` → `global-modify(retractions/remove_nodes)`；加点加边改性质走 `update`。**旧命令 prune-wait/prune-edges/prune-cancel 已删**：引用即 KeyError——旧命令负测与合法新通道分开记账，不恢复旧逻辑。
- 证据：ledger eqclass 请求、result_ref 封套与解包 Read 的成对记录、终门 `eqclass_final_gate_ns`。

## 第9幕 终态闭合（真实 SQL，非目录存在）

- `mock_tables.product_state` 直读产品终态；`_require_closed`：无未完任务、finals≥1、accepted(analysis)≥functions、accepted(eqclass)≥active_functions、两终门齐。
- 证据：`terminal-receipt.json`(completed/exit0)、`result.json`、counts（reserve/refill/dispatched/submitted/accepted/model_requests/tool_decisions/compactions/rate429/wall_s/seed 全量）。**矩阵绿≠覆盖；路径须有 provably executed 证据。**

## 第10幕 停止纪律（L11880 防假绿）

- 只停本 run 出生进程（pid+lstart 复核；identity-mismatch 不动他人）；停止后新请求/字节仍计数（`post_stop_requests`=0 为停稳判据）；首错保留原文；**失败重跑新 attempt 目录，不覆盖原始失败**（本线 attempts/a0,a1,a2 即此纪律）。

## 第11幕 故障注入（mock-0.low-low.<fault>，当前实际支持集）

| 场景 | 注入点(step>3 后首个 worker 工具步) | 预期 | 判据 |
|---|---|---|---|
| fsm_unexpected_reject | 隐去 draft write | expected_success_rejected | expected_rejection + 有界停 |
| duplicate_tool_result | 原样重放/伪新请求 | duplicate_tool_result | 同上；无副作用确认记录 |
| resubmit_after_success | Main 唤醒已完成 worker | resubmit_after_success | 同上 |
| client_auto_retry | mock 答可重试协议错 | client_auto_retry | 同上 |
| main_no_progress_loop | Main 重发同 reserve | main_no_progress_loop | 同上 |
| worker_spawns_worker | worker 步改 agent spawn | worker_spawns_worker | 同上 |
| compaction_reply_missing_count | 压缩回复去计数锚 | compaction_reply_missing_count | 同上 |
| rate429_declared_load | 主线 30% 声明 429 | **非异常，正常完成** | completed + rate429 计数>0 |

- 429 与 compaction **分别测**（各自独立 case/knob），不假定 429 引起压缩；压缩 count 续行 state 保存（L11980/85）。
- 预算冻结（同属实际支持路径）：deadline/requests/steps/artifact/disk/memory 六限任一超限 → 冻结保留现场。

## 第12幕 教程式可读剧本（L12351，规划态，见缺口 G8）

- 目标形态：tmux 真 OC 中用户输入 `1` 逐段推进；每段讲实际命令/应如何返回/如何解释/如何确认；覆盖 2 点环/3 点环/自环/无环/加边成环/partial kill 后 live-SCC 重组、max_in_one_batch=2；Main 每段停供看图；体现 refresh 等 incidental。
- 现状：现有 mock suite 是整 case 自动推进，无逐段交互模式；**同一事件/断言来源**（ledger+receipt）已可支撑自动有界 fuzz 与人工逐段观看，不另维护第二套控制器；样本分账（人工观看样本与 fuzz 样本分开计）。

## 规模边界（只作边界引用，不触发大实验）

- 规格八级 mock-0..7（32→10M）与 96 格矩阵是**助手初值非用户逐字**，进 manifest 锁定后才可改；10M 终档规划不承诺本机。
- 参考规模（协调者转，仅写边界）：OpenHiTLS C 1688 文件/531,685 LOC；vLLM 3182 文件/956,518 LOC(Python 825,102)；旧 m12 前端 42,172 定义/live-SCC 13,390 属旧分析范围，不混当前扫描。
- 当前执行域：小图纵向闭环（V32）先行；V256 带增量对照次之；更大档待冻结 hash+calibration。

## 重放命令（一条）

```bash
bash <本目录>/run-mock0.sh                                    # 正向最小纵向闭环 mock-0.low-low:v32
bash <本目录>/run-mock0.sh mock-0.low-low.<fault>:v32         # 任一注入 case
python3 <产品>/scripts/cca_bench.py collect --run-dir <out>/runs/<run_id>   # 完整性核验
```
