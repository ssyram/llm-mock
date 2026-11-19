# 5829 真实小波可执行接线 ready 报告（准备未运行；等 a688 同锁/范围）

身份：SUT 只读冻结源 `.pi/r/coordinator-source-5829c510/current-sut`（commit `5829c5107802dfe96216999662b209ad866ad63b`，`.version 2026.11.13-1`，source-manifest SHA256 `0d678af686d2994388a7b9428dea7145ea1576d0984564c880f4d35c4cd34218`）。私有运行 copy：`/tmp/oc-ev5829-sut/current-sut`（`ev-sut-prepare.sh`；校验=.version+manifest sha+文件数排除 `__pycache__`；冻结源零改动）。产品/正式提示词/OC/FSM/共享 daemon/旧 actor/用户 tmux 零改动；**不需要任何产品接口变更**（EV1-3 全部用既有生产 CLI/门即可接通，无需 owner 改函数/字段）。

## 本轮交付（自有包 `.pi/research/oc-mock-playbook/`，12 个新文件+README）

| 文件 | 作用 |
|---|---|
| `ev_fixture_gen.py` | 确定性 fixture：ev1=七函数 S3/A2/B2 拓扑（基线调用边 s1→s2→s3→{a1,b1}、a1→a2、b1→b2，无环；EV1 update 补 a2→s1/b2→s1 合 7 环）；chain=N 独立函数（EV3 定标） |
| `ev_anchor_map.py` | id_policy 实现：角色仅来自本次 init 响应 nodes[]（file:line+名序），S=前3/A=中2/B=后2；<7 节点/重复锚/误喂 envelope 一律拒 |
| `result_ref_verify.py` | EV3 消费者义务：实读 result_ref.path 字节+sha256+字节数；任何不符=硬错 exit 2，绝不修不重试 |
| `ev1_merge_kill_scenario.py` / `ev1_lane_run.py` | EV1 真 OC 链（见下）；V1/V2 边序、V3 kill 前同 op-id 逐字节重发（replayed=true 零副作用后再 kill） |
| `ev3_pageref_scenario.py` / `ev3_lane_run.py` | EV3 真 OC 链（见下） |
| `ev-sut-prepare.sh` | 私有 SUT copy 构建/幂等校验 |
| `ev-native-map.json` / `run-native-map-entries.sh` | EV 语义→同版原生测试精确入口（复用不重造，`--list` 零执行） |
| `wave-5829-batch1.json` / `wave-batch-runner.sh` | 最小有限批清单+顺序 runner（首败即停/真实 exitcode/每项硬预算/dry-run 缺省/OUT 非空拒跑） |
| `test-ev-wiring.sh` | 无模型功能测试 **29/29 PASS exit 0**（见证据节） |

EV2 不新造 lane：replay 幂等/摘要不符拒绝由同版原生 `test_cca_v2_storage.py` 精确入口覆盖，recover 真OC由 `test_cca_v2_oc_main_recover.py` 覆盖（均在 batch1 的 native-map 项内执行）——避免同义场景重复。

## batch1 每条唯一命令（全部经 `wave-batch-runner.sh`，dry-run 缺省；`--execute` 需窗口）

0. 预备（无产品进程）：`bash .pi/research/oc-mock-playbook/ev-sut-prepare.sh`
1. `ev-native-map`（预算 120s，witness `/tmp/oc-ev5829-batch1/native-map/*.log`）：`bash .pi/research/oc-mock-playbook/run-native-map-entries.sh` — 6 个精确 pytest 入口（EV2 replay×2、EV2 recover 真OC、EV3 envelope、EV1 merge/split 内核×3、oversized 环策略×2）。首败=pytest 非0，原 stdout/stderr 留 log。
2. `ev1-lane-V1-order-A-first`（900s；witness `…/ev1-v1/witness.json`）：`/opt/homebrew/bin/python3.11 .pi/research/oc-mock-playbook/ev1_lane_run.py --sut /tmp/oc-ev5829-sut/current-sut --ctrl /tmp/oc-ev5829-batch1/ev1-v1 --variant V1`。图=七函数 fixture（非 bench V32）；并发=capacity 1/batch 3；seed=V1 边序（A→S 先）。停止=每标签 60s 有界等待+RealOcLane teardown；首败=exit 5，problems[] 原样。断言：S3 恰为首个在途批、合 7 后 followup 批恰为 A∪B 不含 S、S 恰一个任务且 finished、无 active 任务含 S、eqclass 计划目标 ⊆ S3、analysis complete=false（A/B 真未完）、错相 reserve 被拒。
3. `ev1-lane-V3-replay-before-kill`（900s）：同上 `--variant V3`。额外断言 kill 前同 op-id 重发 replayed=true（EV1×EV2 耦合）。
4. `ev3-lane-pageref`（600s；witness `…/ev3/witness.json`）：`…/ev3_lane_run.py --sut … --ctrl /tmp/oc-ev5829-batch1/ev3 --functions 160`。断言：init stdout 仅 envelope 五键、bytes>24576、in-OC 消费者 shasum/wc 实读一致、独立 verifier exit0、篡改副本 exit2。
5. `fault-fsm-unexpected-reject`（1680s=1620+60 生产 case 预算不截短）：`FC_MANIFEST_SHA=0d678af… OC_MOCK_PRODUCT=/tmp/oc-ev5829-sut/current-sut bash .pi/research/oc-mock-playbook/fault-case-once.sh fsm_unexpected_reject`（既有 v4 入口，seed s1、图 V32/K17、para2/batch16；witness=receipt+result.mock+case-status 所选项+reconcile.json+P2 侧车；首败契约同 fault-case-once：exit 5=对账非绿、6=launcher 活过收尾预算不等待不杀）。

batch 最坏 5520s（公式在 manifest）。**生产 deadline 界**：case 内部由产品生命周期硬截止（mock-0 1620s 族），wrapper 只做启动前预算检查+timeout 硬墙+有界段和，不宣称整场 wall 硬上限；`fault-case-once` 超界返回 6 非绿。

## 证据（本轮真实 exitcode）

- `bash .pi/research/oc-mock-playbook/test-ev-wiring.sh` → **exit 0，29/29**（fixture 确定性/角色映射正负/verifier 正负/私有copy 校验/场景导入零启动/runner 防护 4 项/生产 init 定标/映射解析/清单防护）。定标走 SUT 自带 Fixture 合成 FSM 域（CCA_RESIDENT_REQUIRED=0，无真 FSM/OC/服务启动）：N=56 即原生 result_ref.bytes>24576（128→61415B），证据 `evidence/ev3-sizing-20261114.json`。
- 既有无回归：`test-entry-guards.sh` 9/9 exit 0；`test-fixed-seed-events.sh` 21/21 exit 0。
- `wave-batch-runner.sh` dry-run 5 项 exit 0；污染 OUT --execute 拒跑 exit 2；`run-native-map-entries.sh --list` 6 项 exit 0。
- 真实恢复证据复用（不重跑）：`/private/tmp/ccafs/flash-261114-021333/recovery-eq-parent-1794602018103146000/recovery-report.json`——5829/SunFlash 同 root A4E4 两终门、合法 `try_transition(_fsm_exit)` 退帧、原 root Eq-only 一次续行、158 assistant 全真实 provider、active 454.253s/累计 10147.879s、唯一转录 1584177B 与网络 58659112B 分列。本包 EV runner 的终态判定已按同口径：接受"合法退帧"而非只认显式 exit（`fsm_exit_fsm` 步与 `_fsm_exit` check 均在场景步骤内），不重 A/E/该 case。

## 尚未接通/待跑（明确项+归属）

1. **batch1 未运行**（准备就绪，等 a688 同锁或明确范围豁免；已发资源申请）——本报告是"ready 未启动"，资源申请≠已启动。
2. batch2（同入口不同参，均待窗口）：6 个剩余 fault（各 1680s）、rate429 声明负载（1680s）、contrast-mock1-increment v256（2240s）、EV1 V2 边序（900s）。
3. **并发 32 无真实 OC 证据**：batch16 从未装满（fur-161209 实派 2）。逐级路径=bench `--suite mock` 在 `mock-0.low-low:v32` 上按 level_overrides 提 para/batch（2→8→16→32，每级独立窗口+独立 OUT/前缀），每级以实派数与终态收据为证，不以 para 字符串冒执行。归属：本线执行、a688 给窗。
4. high-high 校准缺：按指示不读旧 DB、不伪造 13390 常量；先走不依赖该数据的上述路径，已向 a688 索要现有真实 vLLM 图 JSON/已测密度产物。
5. 产品侧无需接口变更（本轮结论）；若实跑暴露产品图问题，按原 owner 分诊不改 prompt/权限/断言。

## 给 a688 的资源申请（已发送，cc 协调者）

单 actor 顺序小批：1 个真实 OC lane 同时最多 1 个（EV lane 自带隔离 FSM/临时目录，lane 内本地脚本 provider 无外部模型调用）；峰值约 1 个 oc 进程+1 个 mcp-server-fsm+短暂 worker 子会话；最坏 5520s（manifest 公式），OUT 全在 /tmp 短前缀，不触 git 仓。批后即停，首败保原错停批。
