# CCV integration suites（CCA→CCV 验收 Mock 套件 · 唯一总入口）

本目录是 Mock 仓的 CCV 验收集成目录：不改 Mock 核心、不动 CCA 在跑 lane、不动共享
mounts/runtime；受验源码按每轮实际版本绑定使用，R20 的已提交交付门热更单列前后缀。本文件是人话剧本总入口；
长细节在各子目录 README（见布局表），本文只保留最新结论与索引，不重复展开。

## 这套件做什么 / 不做什么

- **做**：在本机用真实 OC/FSM/生产 CLI/Git/门，对指定 CCV 候选做两类验收——第一类随机
  Analysis 套件（N0 历史 + 七向随机 U1–U7 + N1 原生 + 29 份迁移慢材料 T1–T5 + 候选重绑入口）；
  第二类固定旧 proof 回放（`replay-current/`=R20，`replay-sha256/`=历史 union 正场景及 SHA256 兼容反例）；`replay/` 仅保留早期 kernel 层材料。
- **不做**：不证明 CCV 产品语义全局正确、不证明 Mock 回复的语义质量、不冒充真实人审、
  不回放任何历史 toolResult/PASS 文本、不把 HTTP 契约层当 OC/gate 全链。真实 Flash 对照在仓外独立运行，不计作 Mock 结果。

## 两类当前状态（截至本归档）

| 类 | 状态 |
|---|---|
| 第一类 随机 Analysis | **已按批准范围实测闭合**（详见下），资格绑定 production `1e1d8cdb4…` |
| 第二类 固定旧 proof 回放 | **两条真实交付**：R20 的 469 证明/确认前缀＋54d8cc04 三文件交付后缀；历史 union 在 469 上 canonical 全链。二者均实际内核编译、新 cert、原生退出；模型裁决和人审为显式 Mock，不是自主业务模型/真人背书。SHA256 另有保持原借入域不兼容的闭合反例，未冒称成功。 |
| 真实 Flash / 最终验收 | 同源 106 函数候选469 / DEV df6 原根运行与监护继续；尚无完成比较，不宣称提速或质量优胜。一次独立 Sol 验收和 `convincing.md` 待全部材料齐备。 |

## 第一类实测结论（run `candidate-validation/results/git-handoff-1e1d8cdb4-a/`）

- **21 随机**：seed1 × 7 轴 × 8/16/32 = 21 case，21 passed / 0 failed / 0 skipped
  （`wave/wave.json`；每 case 实际节点/边数见各自 `verdict.json` 的 `graph` 字段，
  callkind 档位为 10/18/34）。
- **N1 原生**：seed17，Fn16/node19/edge28/SCC1（`rec_even↔rec_odd`），18 批接受；真实
  `V_A_SYNTH→V_TRANSFORM` 成功边（`n1d/…/analysis-exit.json` `transition.result=success`），
  `validation.json` exit0 且三自有进程/端口/FSM socket 全停（stop true）；四时点
  `n1-graph-evidence.json` 图事实一致。
- **29 材料 = 171 tests / 0 fail / 0 skip**：首轮 28 绿 + 1 文件败
  （`test_analysis_project_boundaries.py` 项目库 WAL 前提陈旧，原败保留
  `transfer/…/*.log`）；同三重绑定重测该文件 8 用例全绿（fixture 适配见
  `fuzz/wal_reader_retest.py` 与 `fuzz/README.md`），显式合并
  `transfer-retest-sidecar-b1.json`：production `1e1d8cdb4…` / material `c7f8feab9…` /
  overlay `004cba39…` 严格相等，28 条原绿逐字引用 + `previous_attempt` 保留；
  原 `run-report.json`（failed=true）不改写。
- **父侧补充证据（仓外，本目录不复制）**：Git blob 冷读与 live 全表全等、revision 38、
  18 receipts、主文件字节相等、受验 ws git clean —— 外repo
  `.pi/01a1e930…/n1-1e1d-handoff-comparison.json`；官方 73 快测 0fail/1skip，父最终 1e
  重跑 6 交接 + 2 native identity 0skip；e5 完整套件与 `abc434..1e` 仅 devlog 差异。
- **源绑定纪律**：以上 21/29/N1 一律标 **1e1d8cdb4**。官方 HEAD 已到
  `469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01`（相对 1e 仅新 regression 测试 `_sibling`
  增 `addCleanup`，产品/门/skills/vendor/install 字节不变；父实跑该 6 tests 2.105s、
  无 `.pi` 残留）。**不把 1e 结果伪重标为 469**；顶层适用性按"测试清理差异 + 生产代码
  相等"表述。1e / c7 / overlay 三身份不得混用。

## 布局

| 路径 | 内容 |
|---|---|
| `ccv-env.sh` | 共享路径/版本绑定；`CCV_MOCK_CANDIDATE=<SHA>` 显式候选重绑（默认 c7 旧入口不变） |
| `fuzz/` | 第一类主目录：`README.md`=N0/U1–U7/T1–T5 长剧本；`complex-n1/`=N1 剧本（源与 README 已入 provenance hash，不改字节） |
| `candidate-validation/` | 候选真实重测唯一入口 `run-acceptance.sh --candidate SHA --run-id ID`（overlay 三身份、绑定聚合、单文件重测 sidecar） |
| `replay-current/` | 第二类 R20：可读流程、17个闭合兼容模块、真实 canonical 运行及 `DELIVERY-SUFFIX.md`；469前缀/54后缀分记 |
| `replay-sha256/` | 第二类历史 union canonical 成功场景、SHA256 全域借入不兼容反例；源码归档 `b9494608` |
| `replay/` | 早期 kernel 层材料，不能代替上述完整门链 |
| `MANIFEST.md` | 版本绑定、真实结果索引、不证明范围 |
| `results/` | 本地运行产物（不入源码归档；`.gitignore` 排除） |

## 分单元索引（初态/职责/门易错/随机/动作与预期/拒绝后恢复/证据/层级）

**N0 正常路径（历史）**——c7 期 N0：a 预算耗尽未到 SYNTH、b provenance 拒绝、c 复测接线；
仅作历史/复现，**不构成当前资格**（当前原生资格由 1e 上 N1 承担）。证据
`fuzz/results/native-lane/`、`fuzz/results/acceptance-v2-{a,b,c}/`。

**U1 图结构**（`fuzz/README.md`§U1）：初态=随机分支/汇合图+尾部 seed 选定双向 SCC；
职责=初始 SCC 回执、运行中补边成新环后 SCC 更新；门易错=联合稿不能冒充成员稿、旧 SCC
回执不能覆盖新组件；随机=8/16/32 节点×向前边密度×环位置/中途反向边；动作=premature
complete 必拒且 graph/HEAD/receipts 不变→合法完成→真实 submit-direct 补 `f03→f01`→新
ready 含 f01/f03 的 SCC→新联合/成员稿合法接受；证据 `graph:initial-scc/added-edge/new-scc`。
层级=native-fsm-cli（L2）：真实 FSM+生产 CLI/Git，非 OC、无 SYNTH。

**U2 并发顺序**：初态=两独立 root 并发 reserve、目标不相交；职责=防重复认领与错序接受；
门易错=不得只换生成序仍串行、重复 finish 是幂等 no-op 不是拒绝；随机=seed 定完成顺序×
余下依赖；动作=两批真实 writer→先 incomplete 后按 seed 序 finish→每批重复 finish（exit0
且三态不变）→drain；证据 `order:disjoint/finish-order`、`finish:unpolluted`。层级同 U1。

**U3 requests 双向义务**：初态=大图完成后 f01 直交 f03 caller/callee 修订；职责=注册/认领/
分别结案；门易错=仅记快照或终态不算重派；随机=caller/callee 序×SP-TD/WP-BU 首类×16/32
上下文；动作=两注册→按 seed 认领一类（reserve/consume、context claimed_by）→finish→另类
仍待办→drain；证据 `requests:registered/claimed/revised`、逐节点 `terminal:no-requests`。

**U4 版本 superseded**：初态=旧批 consume/submit 后被生产 recover；职责=旧 writer 不得破坏
新半稿；门易错=仅比 blob 不足、恢复不能手改图；随机=修订目标×旧批时序；动作=旧批→recover
（HTTP 夹具确认 quiet）→新批 reserve/submit→旧 actor finish=exit0"任务已重新派遣，请停止"
（非接受）且 graph/HEAD/receipts/新半稿/Git index 不变→新稿接受出不同回执；证据
`versions:old-noop/new-writer/new-accepted`。

**U5 调用类型**：初态=internal 大图+provider+固定 malloc/free（实际 10/18/34 节点）；
职责=internal/无 callee/普通 external/固定 external 四类合法结构；门易错=固定 malloc 有图
义务但不可修订发稿、provider 必走 external 流；随机=混合调用位×baseline；动作=f01 预约上下
文含固定 baseline→对 malloc 提 requests 必在 commit 前拒且三态不变→重写合法 submission 接受
→全部义务闭合；证据 `callkind:fixed-context/external`、`fixed-request:unpolluted`、
`fixed:no-publication`。

**U6 非法交稿**：初态=保留真实已消费批；职责=多故障后可恢复、不把错误测试做成无关新工作区；
随机=empty/outside/unknown-request/no-submission 的 seed 洗牌+未绑定 actor 合法信封；动作=每
变体写实际文件 finish、严格 expect1、逐次比对 graph/Git HEAD/回执字节集→还原合法信封续跑→
最终合法 finish；证据五类 `illegal:*:unpolluted`、`illegal:legal-recovery`。

**U7 worker 异常**：初态=真实 pre-commit hook 失败批 + busy consumed 批；职责=Git 失败原始
归档无 completed、abort 未确认不释放；门易错=取消派遣/FSM terminal≠宿主静默；随机=真实 Git
失败×abort false/true×恢复重派；动作=hook exit1→finish1→raw 无 completed→修复同批 finish0→
下一批 abort=false 时 recover 拒且不变→true 时先完成宿主协议再释放 writer→重派 drain；证据
`worker:raw-not-completed/retry-accepted/abort-confirmed/released`。**层级红线：恢复宿主是
私有 HTTP 夹具，不是 OC 恢复证明**（完整恢复矩阵由 T1 保留）。

**N1 原生（当前资格）**：初态=干净 1e 候选快照、私有 HOME/XDG/FSM、真实 C 预处理（seed17
生成 16 定义函数图）；职责=真实 OC+FSM+生产工具走到真 SYNTH 出口门；门易错=首 `/agent`
依赖初始化超时、启动日志≠首模型请求；非随机（seed 只定源图与批序）；动作=18 批真实
reserve/交稿/回收→`V_A_SYNTH→V_TRANSFORM` 成功即停；拒绝后=不合格即败保留首错；证据=
`candidate-validation/results/git-handoff-1e1d8cdb4-a/n1d/…/`（analysis-exit/validation/
n1-graph-evidence/captures/owned 进程）。层级=native-oc-fsm-mock：模型文字为机械 Mock，
**Mock soft PASS 不证明语义正确**。长剧本 `fuzz/complex-n1/README.md`。

**T1–T5 慢材料矩阵**：初态=c7 固定 29 份材料（`fuzz/transfer-scenarios.json` 锁 sha）在
1e overlay；职责=T1 派遣回收/cancel→abort→quiet→release（2 件）、T2 分档/闭包/并发/边界/
mutex/ID/root/WP cap（10 件）、T3 SCC 子进程/补边/complete-dead/回执/superseded/一致性/
typed probe/final read/reentry（11 件）、T4 external 路由/固定合同/同名定义/baseline/callsites
（3 件）、T5 apply_patch 权限/proof spawn/resident 并发断开重启（3 件）；门易错=skip/fixture
失败/产品失败按回执区分、预算耗尽记 exit124 不算 pass；适配仅两处且逐项留痕（publish 60→180；
WAL reader fixture 前提重建）；动作=逐文件真实执行 unittest；证据=
`…/git-handoff-1e1d8cdb4-a/transfer/` + `transfer-retest-project-boundaries-b1/` +
`transfer-retest-sidecar-b1.json`。层级=本机补充生产回归，**不冒充 N0/随机覆盖**。

**startup probe / 挂载 provenance（辅助）**：`CCV_NATIVE_STARTUP_PROBE=1` 前台探针与
`test_mount_provenance` 只证启动接线与 argv/prefix 严格比较，**短 probe 不是 native 出口通过**。

## 措辞红线

L2 HTTP 恢复 ≠ OC 恢复；Mock soft PASS ≠ 语义正确；短 probe ≠ native 出口。历史
completed（含提前收工）不进入当前覆盖；旧 N0/c7 只作历史与复现，不混当前资格。

## 快速复现入口

```bash
source ccv-env.sh && snapshot_ensure                    # 默认 c7 旧入口原样
CCV_MOCK_CANDIDATE=<候选SHA> bash candidate-validation/run-acceptance.sh \
  --candidate <候选完整SHA> --run-id <唯一ID>            # 21随机+29材料+N1+绑定聚合
python3 fuzz/run-transfer.py --only <文件> …             # 单文件重测（绝对 --output）
python3 candidate-validation/transfer_retest_sidecar.py … # 显式 sidecar 合并
bash fuzz/run-normal.sh <id> 1200                        # N0 历史/c7 复现
bash replay/replay_kernel.sh <dir> <top> <rid> 4         # 仅早期 kernel 层工具
# 两条完整固定剧本：replay-current/README.md 与 replay-sha256/README.md
# 续接已有已验证R20只用 DELIVERY-SUFFIX.md；不得重enter或把后缀改贴成整轮源码。
```

## 源码归档说明

第一类归档仅含必要源（`fuzz/`、`candidate-validation/`、`ccv-env.sh`、本 README、
`MANIFEST.md`、`.gitignore`），不含 results/captures/cache/日志/bin/db/私有 auth。
第一类源码归档 `5f950839`；第二类 union/SHA 源码归档 `b9494608`；R20 源码归档 `32d6d4a32742afc815dcd19ebf89585251e31da8`（46个责任路径，运行证据另存）。
归档提交均为本仓本地 commit，未 push。R20 实际来源与 overlay 字节保存在本机结果目录，不能由 snapshot 目录名或 Git HEAD 单独推断。
