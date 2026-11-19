# Analysis 随机 Mock/Fuzz：本机可执行剧本

本目录执行已批准计划第四节，不改 CCV 源码，不开展业务模型 run，不涉及 `replay/`、`replay-current/` 或历史 kernel。
受验源固定为 `c7f8feab9dab020cf447b257f820a349a7e60ce1`，图包固定为 `de62775d`。
旧波次保留作首错证据；旧 `completed=true`（包括提前 21/40 步收工）**不是当前通过证据**。

## 先分清三层

| 层 | 实际执行 | 不能推出什么 |
|---|---|---|
| N0 `native-oc-fsm-mock` | 真实 OC、私有 FSM、原 `tests/mocker` worker、生产交稿/Git/真实 SYNTH 出口门；仅模型回复 Mock | 不证明 Mock 文本的语义正确或真实模型表现 |
| U1–U7 `native-fsm-cli` | 私有原生 FSM、真实图服务/生产 CLI/Git/回执；恢复宿主是私有 HTTP 夹具 | **不能当成 OC 或 gate 全链证明**；没有 SYNTH |
| T1–T5 本机慢矩阵 | 固定快照里的原测试实际执行；各自的 native、HTTP/stub、函数层边界保留 | 不能将单元矩阵计为 N0 或随机覆盖 |

协议层的 HTTP 夹具只模拟 `status/abort` 外部响应，不实现任何接受、拒绝、readiness、版本或完成判定。那些判定来自当前生产代码。
所有服务只按本 lane 的 PID、birth、socket/工作区所有权管理，绝不按名称全局杀进程。

## 最小运行命令

在本目录执行：

```bash
bash run-normal.sh my-native-1 1200
bash run-fuzz-wave.sh --execute --seeds "1" --sizes "16 32"
bash run-fuzz-wave.sh --seeds "17" --sizes "16"  # 只生成计划，不算执行
```

单 case 精确重放（保留计划的字节；输出必须是新目录）：

```bash
source ../ccv-env.sh
snapshot_ensure
python3 fuzz_lane.py --plan results/<wave>/plan-illegal-s1-n16.json \
  --output results/reproduce-illegal-s1-n16 \
  --fsm-bin "$X86_RUNTIME/oi/bin/mcp-server-fsm" --snapshot "$SNAPSHOT_DIR"
```

慢场景本机入口：

```bash
source ../ccv-env.sh
snapshot_ensure
python3 run-transfer.py --snapshot "$SNAPSHOT_DIR" \
  --fsm-bin "$X86_RUNTIME/oi/bin/mcp-server-fsm" --output results/transfer-new
```

慢场景需要既有受控 FSM/plugin、PyYAML 和工具链。`verify-lane.sh` 保留首轮 `acceptance-v2-a` 入口，不再对已有目录全量重跑。
父会话的一次定时 job 使用新入口：

```bash
bash retry-helper.sh acceptance-v2-c
```

当前c入口要求新run-id：N0 + 仅 `scc_typed_probe`、`external_call_sites`、`publish_final_read` 三项helper-INFRA；复用b的26绿（包括527.9秒reentry），不再跑七项或全部29。21随机仍在执行源hash一致后复用。`retry-failed.sh` 只保留为b历史入口，不再用于当前重测。未来修复候选的全部重测走 `../candidate-validation/run-acceptance.sh`（材料/产品分离，源=候选；本目录旧c7入口保持不变）。
`collect_results.py` 与旧 `verify-lane.sh` 的退出码修复由父完成，本轮不覆写。脚本没有 nohup、固定 sleep 或模型轮询；父 schedule 后收 native 完成通知。
单独重测可用 `run-transfer.py --jobs 1 --only <文件名...>`，预算耗尽记 exit124，不能记 pass。

## N0：正常链先走通，SYNTH 出口成功即停

- **起点/目标**：干净源快照、私有 HOME/XDG/FSM、官方建区、真实 C 预处理。复用原 `harness_callgraph_integration.py`，让两函数输入经过 requests、补边成 SCC、联合稿及成员稿，真正走完 Analysis。
- **易错处**：首次 `/agent` 包含依赖初始化，旧 harness 的 30 秒 HTTP 超时发生在 session/模型请求之前；默认安装的七个 Rocq MCP 对 Analysis-only 不必要。启动日志不等于首模型请求。
- **动作**：`normal_entry.py` 将首次 `/agent` 初始化超时设为 240 秒，建区传原有 `--without-rocq-mcp`；实际 OC 固定为与 Flash 准备一致的 `fmv3-beta.14`，不再沿 `/Users/ssyram/bin/opencode` 误选 issue74-test。`normal_worker.py` 复用原身份、collection、稿件、requests、联合稿及退出工具，仅移除故意非法交稿/terminal 拒绝分支，N0 主流程也不插取消故障；这些故障另由 U/T 覆盖。`normal_reply.py` 按 CCA 稳定经验给 Main/worker 私有前缀缓存，辅助软审/stop/watcher 一律 `--no-cache`，不缓存变化中的门结论。`normal_segment.py` 在真实 SYNTH 出口后截断；总业务预算仍为 1200 秒，并非单纯加时。引擎固定 `0a25488b`，不使用 compact 候选。
- **预期**：worker 按真实 FSM 自检/转换，生产工具接受合法稿，原来的 SYNTH 软/硬门实际执行；**`V_A_SYNTH→V_TRANSFORM` 成功后立即停**。不直接设置 FSM 状态、不写假门回执、不进入人审替代该出口。
- **证据**：`results/native-lane/<id>/provenance.json`（源、二进制和回复生产器 sha256）、`captures/`（真实模型请求）、`analysis-exit.json`（持久 FSM 成功边）、`validation.json`、`owned-processes.json`、`stop-evidence.json`。
- **解释边界**：N0 是最小真实宿主连通证明，不称大图。大图机制由下面实际 8/16/32 梯度独立承担。

## 随机性的范围与计账

生成器 `ccv-fuzz/2` 的 seed 绑定 **axis + 节点数 + 图边 + 决策顺序 + 事件**，计划没有 created/墙钟字段。
8 节点用于最低机制诊断；16 节点增加跨层分支、汇合与独立根；32 节点检查同机制在更长依赖前沿上仍成立，不穷举全部组合。
所有图至少有两独立根、两条交错依赖链，seed 增加有向前边；graph 单元还含真实 SCC。callkind 单元额外加两个 external，故实际为 **10/18/34 节点**，不是将 external 漏出计数。
每个计划和回执明确 `node_count/edge_count`，实际执行也记录图尺寸；最终报告逐 case 列实际数，不能只报“32 档”。

事件是明确的故事动作（例如 `requests` 或有界 `drain`），不是猜测的最大工具步数。`drain` 的批数有预算并逐批记录；它完成只代表此动作完成，不跳过后续故障注入。
`verdict.json` 同时记录 planned/executed/succeeded/skipped、实际 CLI 命令数、具名断言和 required_hit/missing。
缺 `expect` 的命令不计接受/拒绝测试；观察项不进 assertion coverage。本版不生成 `mode=observe`，旧 missing_draft 观察只保历史材料。
任意首错或预算耗尽中止该 case；同轴后续尺寸标 skipped，其它轴继续。失败、budget、skipped、required_missing 均不能叫 pass。

## U1 图结构：已完成之后补边成新环

- **起点/目标**：随机分支/汇合大图，尾部有 seed 选定双向 SCC；检查初始 SCC 与运行中 SCC 更新。
- **易错处**：联合稿不能冒充成员稿；旧 SCC 回执不能覆盖新增组件。
- **三个角度/范围**：8/16/32 节点；向前边随机密度；尾部二环位置与中途新增反向边。
- **动作**：premature complete 必须拒且 graph/HEAD/receipts 不变；合法完成初图；通过真实 submit-direct 提交 `f03→f01` 补边，再合法完成。
- **预期/恢复**：确有初始 completed SCC 回执；新边出现在持久图；新 ready 含 f01/f03 的 SCC，而非沿用旧完成事实；随后新联合稿/成员稿合法接受。
- **证据**：`graph:initial-scc/added-edge/new-scc` 及完整 reserve/finish/receipt 日志。

## U2 并发顺序：双 writer 完成先后不由名字决定

- **起点/目标**：两独立 root 同时 reserve，目标不相交；防重复认领和错序接受。
- **易错处**：不能只交换生成顺序却仍串行预约；重复 finish 是当前合同的幂等 no-op，不应伪写成拒绝。
- **三个角度/范围**：大图余下依赖；seed 选择完成顺序；完成后重复 finish。
- **动作**：保留两批实际 writer，写两份合法稿，先检查 incomplete，再按 seed 顺序 finish 两批；每批重复 finish，随后 drain。
- **预期/恢复**：批目标严格不交叉；中途 complete 拒且无污染；两批都接受；重复 finish exit0 但 graph/HEAD/receipts 不变；剩余任务能完成。
- **证据**：`order:disjoint/finish-order`、`finish:unpolluted`、实际 batch/actor。

## U3 requests：双向义务必须认领并分别结案

- **起点/目标**：先完成大图，再由真实 f01 主直交对 f03 同时提出 caller/callee 修订。
- **易错处**：仅记录 requests 快照或最终 complete，不能证明该重派确实重派。
- **三个角度/范围**：seed 决定 caller/callee 顺序；SP-TD/WP-BU 第一类认领；16/32 依赖上下文。
- **动作**：直交后检查两个内容/类型准确注册；按 seed 选择一类 ready，真实 reserve/consume，核对 context claimed_by，然后 finish；另一类仍待办，再 drain。
- **预期/恢复**：请求集合准确；已认领请求归本 batch；新回执替换旧版本而仅本类请求结案；另一类后续合法接受，终态没有遗漏 requests。
- **证据**：`requests:registered/claimed/revised`，逐节点 `terminal:no-requests`。

## U4 版本：真实 superseded 旧 writer 不能破坏新半稿

- **起点/目标**：大图已完成，seed 选 f01/f02 重新提出 callee 修订，制造真实旧批和新批。
- **易错处**：仅改当前文件并比较 blob 不足以证明旧稿处理；恢复不能靠手改图。
- **三个角度/范围**：修订目标；旧批先写稿再被 recover；新批持有 writer 时旧批迟交。
- **动作**：旧批 consume/submit→生产 recover（HTTP 夹具确认 quiet）→新批 reserve/submit→旧 actor finish→新 actor finish。
- **预期/恢复**：旧 finish 按当前合同 exit0 并明确“任务已重新派遣，请停止”，**不是接受旧稿**；graph/HEAD/receipts、新半稿、Git index 均不变；新 writer 仍在；合法新稿接受生成不同回执。
- **证据**：`versions:old-noop/new-writer/new-accepted`，old/new batch 与真实 CLI 回执。

## U5 调用类型：internal、无 callee、普通 external、固定 external

- **起点/目标**：随机 internal 大图再接 provider 与 malloc，实际节点数为档位+2；尾部节点没有 callee。
- **易错处**：固定 malloc 有图义务但不能作为可修订 external 发稿；普通 provider 必须用 external 流。
- **三个角度/范围**：混合调用位置；固定 baseline/context；有/无内部 callee 的合法稿结构。
- **动作**：f01 预约上下文须含固定 malloc baseline；向 malloc 提 requests 必须在 commit 前拒；重写合法 submission 后接受，完成其余 internal/provider。
- **预期/恢复**：固定请求拒绝且 graph/HEAD/receipts 不变；provider 确有 external 回执；固定 malloc 无 submitted 发布；各叶子稿合法接受，所有义务闭合。
- **证据**：`callkind:fixed-context/external`、`fixed-request:unpolluted`、`fixed:no-publication`。

## U6 非法交稿：错内容、错目标、缺信封、错身份

- **起点/目标**：保留真实已消费批，对同批多次故障后仍能恢复，不把错误测试做成互不相关的新工作区。
- **易错处**：观察或 expect 缺席不能计拒绝；失败后只比 graph 不足以排除偷偷 commit/发回执。
- **四个角度/范围**：empty、outside、unknown-request、no-submission 的 seed 洗牌；另以未绑定 actor 试交合法信封。
- **动作**：每变体写实际文件并 finish；每次严格 expect1，比较 graph、Git HEAD、回执字节集合；还原合法信封后继续下一变体，最终正常 finish。
- **预期/恢复**：五种非法提交都拒绝且三类业务状态不污染；同批最终合法接受；余图正常完成。missing_draft 的旧观察不在这组断言中。
- **证据**：五类 `illegal:*:unpolluted`、`illegal:legal-recovery`。

## U7 worker 异常：真实 Git 失败与 abort 未确认不许释放

- **起点/目标**：大图上先让真实 pre-commit hook 失败，再制造已 consume 的 busy worker。
- **易错处**：失败原始归档允许存在，但不得带 completed；取消派遣或 FSM terminal 不等于宿主已静默。
- **三个角度/范围**：实际 Git commit failure；HTTP abort 返回 false/true；恢复后重派并 drain。
- **动作**：hook exit1→finish1→核对 raw 无 completed→hook 修复→同批 finish0；下一批 busy，abort=false 时 recover 必须拒且状态不变；改为确认 true，生产 recover 先完成宿主协议再释放图 writer。
- **预期/恢复**：新回执接受；未确认 abort 不释放；确认后 consumed=true、实际 POST abort 存在、writer 释放；余图重新派遣合法完成。
- **证据**：`worker:raw-not-completed/retry-accepted/abort-rejected:unpolluted/abort-confirmed/released`，`protocol-host.json`。
- **边界**：这是 HTTP 契约层的恢复证明，不冒称真实 OC worker abort；原恢复完整矩阵由 T1 保留。

## T1–T5：迁移慢测试的合并本机义务

`transfer-scenarios.json` 给出每组目标、易错处、多个故障角度、预期与源文件；`run-transfer.py` 实际执行并保留逐文件日志/hash/测试数/skip/退出码。
不把 29 个文件机械复制到新仓。`source_sha256` 锁定固定 commit 干净 snapshot 的29份只读材料，不依赖官方工作树继续保留测试；CCV 清理组可据此移出新增慢件，保留 DEV 原测试及必要共享 fixture/import。
新增 `scc_typed_probe`、`external_call_sites`、`publish_final_read`、`reentry_preserve` 已分别归 T3/T4。publish 只应用已确认的测试预算 `timeout=60→180`，原文/执行文 hash 与适配原因见 `adaptations`，执行时另存 `test-source.py`/`source.json`；语义断言不动。reentry 的真实 Clight/Git 长链有独立1800秒预算，未完只能标 budget，不得用清单存在冒充覆盖。

`transfer_fixture_entry.py` 为每个测试保留 daemon 标准输出、PID/birth/socket、就绪耗时、退出码。T1 旧 TMPDIR 导致 socket 最短105字节，超过 macOS104；本机入口改短 TMPDIR。T5 旧夹具只检查残留 socket exists 再 sleep0.3秒，重启时可能拒连；现复用原生 connect-ready 等待。旧日志被原测试临时目录清理，无法恢复；12次空载旧夹具探针均成功，故原失败原因尚不冒称彻底证明，实际重测以保留的新日志裁决。

| 单元 | 合并场景 | 原文件数 | 与随机单元关系 |
|---|---|---:|---|
| T1 | native 派遣/回收；cancel→abort→quiet→release；失败保持占用 | 2 | N0/U7 的细分矩阵，不替代 N0 |
| T2 | 分档、caller closure、并发、项目边界、mutex/ID/root、WP cap/exemption/limit/rounds | 10 | U1/U2/U3 的复杂组合 |
| T3 | subprocess SCC、补边、complete/dead、completed/failed receipt、superseded/direct/一致性、typed probe、final read、reentry preserve | 11 | U1/U4/U6 的细分矩阵 |
| T4 | external owner 路由、固定合同、同名定义、baseline revision、external callsites | 3 | U5 边界 |
| T5 | apply_patch 权限、proof spawn 引擎、resident 并发/断开/重启 | 3 | 必要基础设施，不声称随机触达 |

测试 skip、fixture/runtime 失败和产品失败按实际回执区分；不沿用已撤回的旧“平台基线失败”判断，不删除、不降低语义预期、不混成绿。

## 结果位置和读法

首轮汇总 `results/acceptance-v2-a/result.json` 的 `passed=false` 保留：native 到 V_A_LOOP/首 worker、35次实际模型请求，尚无 SYNTH 出口；慢矩阵25执行、22绿/3失败/0skip，157 tests（T1类启动失败 Ran0）。
七向真实协议层 **21/21 passed、0 skip，114 planned/114 executed、4460条断言**；复用核对见 `results/reuse-source-check.json`，不是重测。

| 轴 seed1 | 8档实际节点/初始边 | 16档 | 32档 |
|---|---|---|---|
| graph | 8/8 | 16/28 | 32/60 |
| order | 8/11 | 16/27 | 32/63 |
| requests | 8/8 | 16/31 | 32/61 |
| versions | 8/10 | 16/30 | 32/72 |
| callkind | 10/13 | 18/28 | 34/62 |
| illegal | 8/10 | 16/29 | 32/64 |
| worker | 8/6 | 16/27 | 32/58 |

图数来自实际 `graph:actual-size` 日志；U1 运行中再增加1条边。首轮七向机读 `results/acceptance-v2-a/wave/wave.json` 与每 case `verdict.json`。
b已返回：合并29=26绿/3失败/0skip、171 tests；旧e2e/apply_patch/proof_spawn均通过，reentry-preserve两测试527.9秒通过。剩三项明确是未选helper的INFRA，不声称产品缺陷。

`run-transfer.py` 现在在子进程层显式选择 `/Users/ssyram/.local/bin/ccv-clight-inspector` 和 `CCV_REQUIRE_CLIGHT_HELPER=1`，保留x86 fcil环境；每个新回执记helper路径、sha256、OPAMROOT。不造`.ccv-config`假件、不弱化语义断言，publish的已确认180秒预算保留。

b的N0在OC启动前因provenance拒绝：声明Python是symlink、Mock规范化为真实文件。`normal_entry.describe` 现在声明实际resolved argv与解释器hash，原`Lane.start_mock`的逐argv/prefix严格比较完全保留。真实私有Mock server正例通过，错误argv和错误prefix均被拒，见 `results/mount-provenance-64wbej0v/result.json`。

前台真实启动probe `results/native-lane/startup-v2-c-probe1/` 已到beta14首个Mock请求和Main `read_intro`的两次read回复，validation exit0且三自有进程/端口/socket停止。`startup-probe.json`明确 `not_analysis_exit=true`：**不是SYNTH通过**。独立复现启动检查用 `CCV_NATIVE_STARTUP_PROBE=1 bash run-normal.sh <new-probe-id> 180`，不能把其exit0当完整N0结果；c入口会清除该probe模式。

c的新回执写 `results/<new-run-id>/result.json`，不覆盖a/b；`transfer-retry`只含3项实际执行，`transfer-merged`明确26项继承和旧失败历史。产品实际源仍标c7；最终cb855d477在skills/formal/third_party/install.py与c7的git diff为空，不冒称在cb提交重跑。
先读总 `passed`，再分别读 native/CLI/transfer；没有 receipt/未执行的部分不算通过。
逐 case 的 `required_hit/missing` 是场景覆盖门，`assertions` 是本次真正命中的断言，`source` 绑定源提交、执行器/生成器/计划/FSM hash。
首错 `first_failure.txt` 与原 `events.jsonl` 永远保留；复测另建目录，不覆盖历史。
