# oc-mock-playbook 稳定实验包（自包含；仓内真实入口）

本目录是本线的稳定交付包：实体入口/计划/runner/测试/文档/计划依赖/执行证据全部在此，不依赖 agent 托管路径。ART 存档（`~/.pi/agent/sessions/--…--/subagent-artifacts/outputs/3e3cf7f1-a962-43ae-abba-2fa4fee466d2/.pi/research/oc-mock-playbook/`）仅作报告归档（含 13MB 旧 mock-llm-server 二进制备份，不随包）。

## 布局（相对引用均在本包内，已验证可达）

| 文件 | 说明 |
|---|---|
| `run-mock0.sh` | 唯一实体入口 v2（模式化：`MODE=old-replay`/`new-qual`，默认拒绝 exit 2；**case 选择器非 CLI 透传**，`--flag` 响亮拒绝；出目录非空自动换新防覆盖；身份逐次落盘 `evidence/env-<tag>.json`） |
| `fuzz-plan.json` | 机器可读计划 v3（每 case 参数/预期/witness/预算；done-green 仅绑旧合同域 manifest sha；预算口径 pre-start-check-only） |
| `run-fuzz-wave.sh` | 有界波 runner v2（`--mode old-replay|new-qual` 显式；与 MODE env 冲突=exit 2；new-qual 须显式 `OC_MOCK_PRODUCT` 且打印 .version 绑定；dry-run 缺省） |
| `test-entry-guards.sh` | 防护测试 v2（合并断言 exit+原因文本；META 自测；包引用检查；9/9 PASS exit 0） |
| `stop-chain-observer.py` | P2/P8 停止链最小观测器（只读；双时钟域分离；缺项具体到对象字段；P2 witness 判定） |
| `test-stop-chain-observer.sh` | 观测器功能测试（17/17 PASS exit 0） |
| `stop-witness-sidecar.py` + `test-stop-witness-sidecar.sh` | 活run只读侧车（身份核验/退出区间/增长窗/OC parts容错）+ 11/11 |
| `fault-case-once.sh` + `test-fault-case-once.sh` | 协调者单故障亲跑一次性入口 v4（SUT自举校验/全新短out/new-qual/侧车自动发现/精确selector定位+result.mock对账+部分profile exit1合法性；FC_MANIFEST_SHA 可覆盖身份 sha；--plan 只展开）+ 38/38 |
| `ev_fixture_gen.py` / `ev_anchor_map.py` / `result_ref_verify.py` | EV 接线三件：确定性fixture生成（ev1 七函数 S3/A2/B2 拓扑 / chain N函数）；init响应动态角色映射（仅运行时响应 nodes[] 按 file:line，拒旧字面ID）；EV3 消费者义务（实读页字节+sha256，坏引用硬错 exit2） |
| `ev1_merge_kill_scenario.py` + `ev1_lane_run.py` | EV1 真OC链（S在途合7只kill原S拆A/B）：复用 SUT CampaignScenario/RealOcLane（真oc+真FSM+生产setup/register+生产CLI）；V1/V2 边序与 V3 kill前同op-id replay 变体；有界标签等待/首败保原错/witness.json |
| `ev3_pageref_scenario.py` + `ev3_lane_run.py` | EV3 真OC链：原生 >24576B init 回执仅 envelope；in-OC 消费者 shasum/wc 实读；独立 verifier 绿 + 篡改副本硬错 exit2 |
| `ev-sut-prepare.sh` | 5829 私有 SUT copy（/tmp/oc-ev5829-sut；校验=.version+manifest sha+文件数排除__pycache__；只读冻结源不动） |
| `ev-native-map.json` + `run-native-map-entries.sh` | EV语义→同版原生测试精确入口映射（复用不重造）：EV2 replay/recover、EV3 envelope、EV1 merge/split 内核与 oversized 环策略；--list 零执行展开 |
| `wave-5829-batch1.json` + `wave-batch-runner.sh` | 最小有限执行批清单+顺序 runner v2（fault预算按wrapper真实UPPER 4230重算，整批7050；预算=启动前检查，无runner级kill；首败即停/真实exitcode/OUT非空拒跑；每entry带evidence_class：ev1/ev3=自建provider native，fault=mock-with-pi框架资格）；未入批项与并发32待测如实列在 not_in_this_batch |
| `run-oc4-lock-batch.py` | 锁批一次性控制器：脚本事件等 D1 record.json 终态→fcntl.flock(performance.lock, LOCK_EX)→串行待执行段→真实exit→单次通知（a688+协调者）；队列(d1/lock)与执行分账，queued≠started；无外层kill |
| `ev_fw_adapter.py` + `ev_fw_reply.py` + `ev-fw-smoke.py`/`test-ev-fw-adapter.sh` | EV框架adapter：复用同一Scenario决策经 mock-with-pi 真binary/Unified mount（reply script完整raw透传+toolResult→tool/toolsAdded→tools翻译+ScenarioMachine决策回映射+recorder回灌lane.calls）；零OC冒烟 6/6 断言绿；lane runner加 --framework 入口（框架真实运行待授权） |
| `ev_offline_fixture.py` + `test_ev1_construction.py` + `test_ev3_construction.py` + `test-ev-scenario-construction.sh` | EV场景构造面离线功能测试：全label（EV1 16×V1/V3、EV3 17）真实shape脱敏fixture实构+lazy全materialize+_update_step真路径断言+V3 replay重发计数+__call__集成+NameError canary（pre-fix逐字复刻必经__call__触发；修后同输入干净）；共 79 PASS；无OC无模型 |
| `mock_fence_ledger_repro.py` + `evidence/mock-fence-ledger-repro.json` | 共享controller decide围栏最小确定性反例（不启HTTP）：产品start_controller自建CountLedger（公开API无record）+adapter机器仅decide/faults/resume不触ledger；围栏表达式ledger.record→AttributeError；SUT源行/SHA16存证；生产缺陷vs注入契约由owner判定，未改SUT未加别名 |
| `ev1_task_targets.py` + `test_ev1_consumption.py`/`test-ev1-consumption.sh` | 结果感知guard（Ev1Scenario：真实toolResult校验，预期成功被拒/产品错误即永久停保首错，声明拒绝（blocked-x/blocked-a/e）记泳继续；转录计数去重）+任务包精确目标解析（batch task_id→真实inputs/target-*.json→target.id，身份约束init nodes，缺证hardstop不空过）+complete blocked/killed后验；直接功能测试12/12用attempt3真raw（脱敏内存）；围栏freeze钩可选性实证 |
| `test-ev-wiring.sh` | EV 接线无模型功能测试 29/29（实际消费新入口/fixture/adapter/映射/清单；生产 init 定标 N=56 实测 >24576B，证据 evidence/ev3-sizing-20261114.json） |
| `fault-case-reconcile.py` | 实时/离线共用对账入口（selector 恰一命中；EXPECTED 映射对 result.mock.fault_kind；first_fault=null 语义；launcher exit1 按 run-matrix 契约判合法性；只读 raw，产物仅写 --out） |
| `p8-parts-offline-recover.py` + `test-offline-forensics.sh` | P8 离线恢复：取证目录 pristine 三件套（hash+provenance 校验+临时工作副本）实读 schema 后恢复真实 completed tool parts/state.time；不启服务/不碰原库 + 8/8 |
| `offline-recompute-fur161209.sh` | fur-161209 原证据一次性可重跑离线复算：raw 前后 hash 守卫+reconcile+P8 合并证据（evidence/offline-recompute-fur-161209.json） |
| `plan-5829-unrun-budget.md` | 5829 未跑项实际执行覆盖计划/预算（真实覆盖证据分账：para32 无真实 run；EV1-3 定义缺项如实空缺） |
| `tutorial/case-batch2.json` | 教程 batch2 case（产品代码只读生成+level_overrides max_in_one_batch=2；未执行） |
| `fixed-seed-events/events-686.json` + `test-fixed-seed-events.sh` | 三类小轨迹固定seed/事件/角色动态映射/断言/重放绑定 manifest（S3在途合7只kill原S、op replay/recover、result_ref>24576B分页）+ SUT面只读核验（21/21 exit0） |
| `tutorial-plan.md` | 教程 input-1/小环/batch2 与固定 seed 耦合准备计划（未执行；不另造状态机） |
| `evidence/stop-chain-{a2,g1}.json` | 真实 run 停止链观测输出（a2: P2 not-satisfied 实测；g1: 不适用） |
| `playbook.md` / `coverage.md` / `fuzz-rules.md` | 总剧本 12 幕 / 覆盖+§A2 合同映射+缺口 / fuzz 规则 |
| `plan/light-mock/cases.json`（及 `plan/light/`） | T6b 依赖的 light 清单 |
| `evidence/*.json` | 4 次真实运行指纹 + g1 纠错件（原错误 capture 原样保留） |
| `attempts/{a0-afunix,a1-retry-disconnect,a2-b1-drift,g1-old-sut-green}` | 执行证据（含 g1 completed exit0 receipt/ledger） |

## 用法

```bash
bash .pi/research/oc-mock-playbook/test-entry-guards.sh        # 防护自测（无产品运行）
bash .pi/research/oc-mock-playbook/run-fuzz-wave.sh --mode old-replay           # dry-run 展开计划
bash .pi/research/oc-mock-playbook/run-fuzz-wave.sh --mode old-replay --execute # 真跑（首败即停）
# 单 case（g1 口径重放）：
MODE=old-replay OC_MOCK_PRODUCT=/tmp/oc-mock-pb-sut/current-sut OC_MOCK_OUT=/tmp/oc-mock-pb-matrix-old \
  bash .pi/research/oc-mock-playbook/run-mock0.sh
```

- 旧合同 SUT 私有 copy 在 `/tmp`（易失）；失效时从只读冻结源重建并校验 `shasum -a 256 …/source-manifest.json` = `67762fc559aecb99791fef13099f341da1c1767f6ebb9ae5d70b58afce206993`；copy 校验=文件数+manifest sha，**非逐字节**。
- 耗时口径：g1 `terminal-receipt.json counts.wall_s=236.206`（投递→收尾正文）vs `case-status.json wall_s=240.783`（matrix 全周期含投递前准备）。
- 预算口径（诚实声明）：整场总预算仅启动前检查；单 case 由产品生命周期内部 deadline 硬截止；最坏可超一个 case 预算（有界上限见 `fuzz-plan.json` budgets.worst_case_total_s=15680s）；不自行 kill 进程组。

## 未完边界（不因包就绪而清除）

batch1 执行实事（2026-11-13/14Z）：native-map6 免锁小批 6/6 PASS（97s）；锁批 ev1-lane-V1 首败 exit5 停批（原始首因=本线 ev_anchor_map 读嵌套 node["source"]，而 5829 真实 init 锚点是节点顶层 file/line；已在保留raw上离线复算得 S3/A2/B2 精确拓扑，raw/exit5 原样保留）；后续3段未跑、不自动重试（新重试需故障明确/资源事件）；框架路径（--framework）已就绪但零真实运行，不计框架资格。ev1-merge-split-kernel 需私有copy内只读 .git gitfile（基线 ac385a1f，ev-sut-prepare.sh 已校验/排除）。

batch2 attempt2 实事（2026-11-14T22:21Z，授权 received/1794608296299032000）：wave-5829-batch2-ev1v1fw 单次 --framework attempt 持锁执行 exit1 71.9s——Unified pipe 在真 OC 内首次通流（19决策/24翻译体/mount回执，真FSM状态回传）；里程碑 START+init/动态映射达成，reserve/merge/filter/partial-kill 未达；双根因=私有bug#2（_update_step 缺request，已离线修未重跑）+产品 mock_protocol decide 围栏调不存在的 CountLedger.record（已送owner，修复前框架异常闭环不完整）。单attempt已消费，不自动续段不重试。离线构造测试另揭私有bug#3（self.ANALYSIS_REPORT 应为产品模块级常量，旧流程会在 CHILD_WRITE 构造再炸）并已修。

batch3 attempt3 实事（2026-11-14T00:40Z，授权 received/1794616451750806000）：新SUT=/tmp/oc944/current-sut（git archive 944a5a46，逐文件manifest cfd9df5a…，与旧源仅mock_protocol.py差异）；前置实跑58+21+fixed-fence+smoke6/6全绿；持锁单次执行 exit1 18.9s——围栏修复在真OC流验证有效（machine_fault原错落ledger+500+流程继续）；里程碑 START+init/角色映射/ev1-followup真实返回达成，reserve-s/blocked-x未派发（A_LOOP白名单拒Bash，门禁原错全留），merge未达（write被拒后update抢跑FileNotFoundError，产品原错保留）；私有bug#4（followup blocked-batches无targets键→KeyError）已离线修并回验不重启；设计层发现：CampaignScenario位置机不感知FSM门禁拒绝，A_LOOP期间bash/write步骤被拒后仍前进致write/update失步——需下一最小范围决策，不自动改。

教程输入 1/小环/batch2（G8）、P2/P8 停止链观测（G9，插桩归主 lane）、新合同五条耦合链（B3/G1，待 D 后稳定 hash/.version/new setup）仍按 coverage.md 缺口表推进。B1/B2 修复归主 lane 唯一 writer。本包不承载新设计；产品/正式文档/提示词零改动。
