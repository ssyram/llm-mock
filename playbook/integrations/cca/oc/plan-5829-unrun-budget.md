# 5829 SUT 未跑项实际执行覆盖计划/预算（仅计划，本包未执行任何新 case）

> 2026-11-14 更新：EV1-3 已完成真实 OC 接线（ev1/ev3 lane + 原生精确入口映射），batch1 就绪待 a688 窗口；当前状态与每条命令见 `wave-5829-ready-report.md` 与 `wave-5829-batch1.json`。下表“接线状态”以该报告为准。

身份（只读复用，不自建同源）：`.pi/r/coordinator-source-5829c510/current-sut`，commit `5829c5107802dfe96216999662b209ad866ad63b`，`.version 2026.11.13-1`，source-manifest.json SHA256 `0d678af686d2994388a7b9428dea7145ea1576d0984564c880f4d35c4cd34218`（git archive，committed tree only）。旧 6864/g2/fault 未热改。

## 真实 OC 覆盖现状（按证据，不以配置字符串等同已跑）

| 项 | 证据 | 结论 |
|---|---|---|
| para=2 / batch=16 | fur-161209 真实 setup.json initial_vars + reserve 回执（para=2, max_in_one_batch=16, dispatched analysis=2） | 真实 run 中配置生效过；batch16 从未装满（实派 2） |
| para=2 / batch=2 | 协调者登记 SunFlash 5829（4fn/para2/batch2，session 80761a38-…，等待实际原件结果，**非已通过**） | 5829 上唯一已知真实 OC 覆盖 |
| 并发 32 | 本包与已知信件内无任何真实 OC run 证据 | **未覆盖**：仅存在候选目标值，配置字符串≠已跑；计划跑前须由资源 owner 确认 |
| manifest21 静态检查 | — | 静态检查≠三 OC 链覆盖（协调者信件明示） |

## 统一入口与对账（v4 已就绪）

- 单 case 入口：`FC_MANIFEST_SHA=0d678af6… OC_MOCK_PRODUCT=<5829 sut> bash fault-case-once.sh <fault>`（身份预检+sock 预检+侧车+精确 selector 定位+result.mock/EXPECTED 对账+部分 profile exit1 合法性；`--plan` 零副作用展开）。
- 波次入口：`run-fuzz-wave.sh --mode new-qual --execute`（首败即停；dry-run 缺省）。
- 不扩 DSL；case/期望/witness 引用 `fuzz-plan.json` v3 与 `fixed-seed-events/events-686.json` 固定 seed 事件（light 集 seed s1 内嵌 case_id；heavy seed 1..5 属规格域本轮不开）。

## 未跑项明细（全部 state=planned；本包零执行）

| id | fault | 固定seed | 期望(生产EXPECTED) | witness | 最坏预算 |
|---|---|---|---|---|---|
| fault-fsm-unexpected-reject | fsm_unexpected_reject | s1 | expected_rejection / mock.fault_kind=expected_success_rejected / receipt first_fault=null | receipt+result.mock+case-status所选项+ledger fault行+P2侧车 | 1620s+60s |
| fault-duplicate-tool-result | duplicate_tool_result | s1 | expected_rejection / duplicate_tool_result | 同上+identical_replay_acknowledged | 1620s+60s |
| fault-resubmit-after-success | resubmit_after_success | s1 | expected_rejection / resubmit_after_success | 同上(fired on finished session) | 1620s+60s |
| fault-client-auto-retry | client_auto_retry | s1 | expected_rejection / client_auto_retry | 同上(retryable一次, 无限撞门为负) | 1620s+60s |
| fault-main-no-progress-loop | main_no_progress_loop | s1 | expected_rejection / main_no_progress_loop | 同上(reserve重发拒即冻结) | 1620s+60s |
| fault-worker-spawns-worker | worker_spawns_worker | s1 | expected_rejection / worker_spawns_worker | 同上(spawn步被协议拒) | 1620s+60s |
| fault-compaction-reply-missing-count | compaction_reply_missing_count | s1 | expected_rejection / compaction_reply_missing_count | 同上(count锚缺失被检出) | 1620s+60s |
| declared-load-rate429 | rate429_declared_load | s1 | completed / counts.rate429>0 / first_fault=null | receipt+counts.rate429 | 1620s+60s |
| contrast-mock1-increment | 无(增量对照) | s1 | completed / 增量分账(采样/申请/应用/拒绝/重复) | result.final_state+对照同图无增量g1类 | 2180s+60s |

预算口径（沿用 fuzz-plan v3，不另造）：整场仅启动前检查；单 case 由产品生命周期内部 deadline 硬截止；最坏超一个 case 预算。波次最坏 `worst_case_total_s=15680`（8×1620+2180+9×60）；不宣称整场总 wall 硬上限。OUT 一律 /tmp 短前缀新目录（sock<104B 预检），不在 git 仓内。

## EV1-3：来源与 5829 待接点（纠正版：定义已存在，非待 owner 发明）

来源（只读现有输入，均在用户仓内）：`fixed-seed-events/events-686.json`（ids：`EV1-S3-INFLIGHT-MERGE7-KILL` / `EV2-OP-REPLAY-RECOVER` / `EV3-RESULTREF-PAGED-READ`，含 seed 变体 V1-V3 与旧合同溯源）与 `.pi/research/cca-contract-sync-107/mock-event-inputs-686.md`（入口/环境纪律/旧源样例路径）；原 writer 的 `test-fixed-seed-events.sh` 21/21 已覆盖（本轮实跑仍绿）。

| EV | 语义（源文件忠实转述） | 真实入口 | 5829 接线状态 |
|---|---|---|---|
| EV1 S3在途合7 kill原S拆A2B2 | 新 init ≥7函数 workspace；S=前3/A=中2/B=后2 按 source anchor（file:line+角色序）动态映射；reserve→update 加 A→S/B→S 边（live-SCC 合 7）→ gate 接受 S 草稿→三成员各标自己→仅最终 gate kill 原 S 恰一次；期望 Analysis 剩 A2/B2 不含 S、S 恰 kill 一次、A/B 待两次不含 S 的合法 followup reserve、EqClass 只含已析 S3（phase-local） | `FSM_SESSION_ID/FSM_AGENT_ID/CCV_HOME + python3.11 <SUT>/scripts/cca_gate.py batch --workspace W --task-id tid`；`cca_state.py update` 加边 | **尚未在 5829 真实执行**；执行时 ID 必须从 5829 新 init 响应 nodes[] 按同规则动态映射，禁止套旧 a76 字面 f0..f6 或任何旧 run ID |
| EV2 op replay/recover | 同 operation-id+逐字节同输入重发→`replayed=true` 状态/revision 不变（零副作用）；换输入同 id→拒（digest 不符）；worker 掉线后 `recover --task-id` 状态一致无重复接受 | `cca_state.py update|recover` | **尚未在 5829 真实执行**；同接口待接 |
| EV3 result_ref 分页 | 回执>24576B 时 stdout 仅 envelope（command/revision/replayed/result_ref{path,sha256,bytes}/summary）；消费端必须实际 Read path 并按 sha256 验字节（LIMIT=24576 为 686 源 `scripts/cca_runtime/response_output.py` 事实） | init ≥80 函数 workspace 后任取 get-next/export 大回执 | **尚未在 5829 真实执行**；5829 源码需先实读确认 LIMIT/envelope 是否同形，不得静态宣称已同 |

约束：不扩 DSL、不新增控制器；kernel-only 数学对照沿用 95-A 旧 artifacts 不穿 OC 不重跑；重负载按 `performance.lock`/单例真实算子锁窗口排队（同上文等待资源窗口）。旧合同溯源（a76 head 的 freeze-corners-95 attempt-3 等）仅溯源不热改、不作为 5829 资格证据。

## 等待资源窗口

资源 owner 已明确单例真实算子许可（steering 信 2026-11-13T18:14:54Z）；SunFlash 5829（session 80761a38-a147-4d42-aaac-772f27ff613e）登记在等待实际原件结果。本包所有计划项排队于该单例锁之后；不与 native case 并行、不动 smoke 私有脚本。
