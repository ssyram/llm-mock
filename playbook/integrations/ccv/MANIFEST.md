# CCV Mock 套件版本绑定 manifest

本目录全部证据的版本绑定。任何"绿"结论只对下述字节成立。

| 项 | 绑定 |
|---|---|
| 资格 production | `1e1d8cdb4a49fe85809085e524f2389ba4c6468e`（21随机/N1/29材料的实际受测源；sidecar 三重绑定之一） |
| 官方 HEAD | `469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01`（相对 1e 仅新 regression 测试 `_sibling` 增 `addCleanup`；产品/门/skills/vendor/install 字节不变。父实跑该 6 tests 2.105s 无 `.pi` 残留。**21/29/N1 仍标 1e，不重标**） |
| 材料 material | `c7f8feab9dab020cf447b257f820a349a7e60ce1`（29 份迁移慢材料 + 必要闭包字节；`fuzz/transfer-scenarios.json` 逐文件 sha 锁定） |
| overlay | `004cba39c2cd302ba62ca3fcf9dca7fe25b1df4c`（=1e 干净 clone + 仅恢复 c7 材料/闭包的本机提交；`overlay-report.json` 记三身份与恢复集） |
| callgraph 包 | `de62775daad88a6d5b19022c75269051c0a2319a`（`third_party/callgraph/UPSTREAM.json`；候选模式按实际值记录 `CCV_CALLGRAPH_PACKAGE_ACTUAL`） |
| Mock 仓 checkpoint | `be205cf`（既有工作树固定点）+ 本轮源码归档本地 commit（未 push，见 git log；不含任何运行产物） |
| 稳定 Mock 引擎基线 | `0a25488b`（CCA 协调者指定，已 push；工作树 `target/cca-prefix-checkpoint`，native lane 绑定此树） |
| OpenCode | `…/haokun-code-release-inspect/v1.18.31-fmv3-beta.14/opencode-darwin-arm64/bin/opencode`（与 Flash 准备对齐；版本/sha256 见各 provenance） |
| FSM 引擎 | `mcp-server-fsm`（x86 runtime `…/rebase-x86-runtime-ready/oi/bin/`；sha256 记于各 provenance/binding） |
| 工具链 | x86 `opam switch fcil`（`rebase-x86-runtime-ready/prep/env.sh` 只读 source，`LC_ALL=C`；helper `/Users/ssyram/.local/bin/ccv-clight-inspector` + `CCV_REQUIRE_CLIGHT_HELPER=1`；测试 socket 用 `/private/tmp`） |
| Fuzz 生成器 | `ccv-fuzz/2`（`fuzz/fuzz_plan.py`；seed/axis/size 绑定图、事件、决策，无墙钟字段） |
| MLDSA 归档 | `verifications/mldsa2-memory_safety_leak_freedom-2026-07-06/artifacts`（冻结 commit 3220eee；属第二类 replay 素材） |
| rbtree 素材 | `~/ccv-verify/review-policy-rbtree-r20/proof/vst`（review a63b68ac）+ `.local/rbtree-full-proof-archive`（第二类） |
| 共享资源 | 未刷新任何共享 runtime/密钥/挂载；lane 全部私有 HOME/XDG/FSM data-dir/端口 |

## 实跑结果索引（第一类·当前资格，全部绑定 1e1d8cdb4）

- **本轮 run**：`candidate-validation/results/git-handoff-1e1d8cdb4-a/`（`run-report.json` 各层 rc）
  - 21 随机：`wave/wave.json` 21/21 pass、0 skip、114/114 事件；每 case 实际节点/边在 `verdict.json.graph`（callkind 10/18/34）；全部 `source.commit=1e1d8cdb4`
  - N1 原生：`n1d/git-handoff-1e1d8cdb4-a-n1d/`（`analysis-exit.json` 真 `V_A_SYNTH→V_TRANSFORM` success；`validation.json` exit0+stop true；`n1-graph-evidence.json` 四时点 Fn16/node19/edge28/SCC1；seed17、18 批接受）
  - 29 材料：首轮 `transfer/summary.json` 28绿/1败（171 tests、0 skip；原败=`test_analysis_project_boundaries.py` 项目库 WAL 前提陈旧，`run-report.json` 保留 failed=true）；重测 `transfer-retest-project-boundaries-b1/`（8/8 绿，fixture 适配留痕 `source.json`/`fuzz/wal_reader_retest.py`）；显式合并 `transfer-retest-sidecar-b1.json`（29文件/171tests/0fail/0skip，28 原绿逐字引用+previous_attempt）
  - 绑定聚合：`binding.json`（三身份交叉核对 0 mismatch；仅证源绑定，不当测试 pass）
- **父侧仓外证据（本目录不复制，引用为准）**：Git 冷读 `.pi/01a1e930…/n1-1e1d-handoff-comparison.json`（全表全等/revision38/18 receipts/主文件字节相等/受验 ws git clean）；官方 73 快测 0fail/1skip；1e 重跑 6 交接+2 native identity 0skip；e5 套件=abc434..1e 仅 devlog 差异；469d9982 的 6 tests 2.105s
- **历史（c7 期，不构成当前资格）**：`fuzz/results/acceptance-v2-a`（21 随机绿但 N0 预算耗尽、慢矩阵 3 败）、`acceptance-v2-b`（29=26绿/3 helper-INFRA；N0 provenance 拒绝）、`acceptance-v2-c`（N0+3 helper 项）、`fuzz/results/native-lane/`（含 startup probe：not_analysis_exit，不是 SYNTH 通过）、首败 `fuzz/results/fuzz/{illegal-s1,illegal-s1-a}` 与 `replay/results/mldsa-k1`（第二类 deps 自举首败）永久保留
- **第二类（未完成）**：`replay/`（R1/R2 kernel 层未宣称完成、R3 无 transcript 阻塞）、`replay-current/`（RC1 至 `V_CONTRACT`，`node_sat` 协议迁移缺口；第二条旧原文不可访问）——不入本轮成功归档，资料保留

## 不证明什么（总）

- 不证明 CCV 产品语义全局正确；只证明所列单元在所列版本上的实测行为。
- 不证明 SYNTH 软审质量（Mock 回复是 fixture）；L2 的 HTTP 恢复夹具不是 OC 恢复证明；短 probe 不是 native 出口。
- 不证明原成功 run 的 FSM/人审/cert 链在当前候选等价（第二类 R3/RC1 阻塞中）。
- seed 只重现决策序列，非精确调度重放；历史 completed（含提前结束）与 observe 不进入当前覆盖。
- 真实 Flash 未启动（待用户范围裁决）；独立 Sol 最终验收 `convincing.md` pending。
