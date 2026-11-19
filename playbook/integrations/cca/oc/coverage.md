# 覆盖证据/缺口表（按现行生产链关键设施；执行数与通过数分账）

原则：**执行数**（真实跑过、有 terminal-receipt）与**通过数**（completed/expected_rejection）分开记；NA/未跑保留原因；历史证据必须带 hash/版本适用域才可复用；矩阵绿≠覆盖（路径须 provably executed）。

## A. 关键设施 × 适用条件与耦合

| # | 设施 | 正常 | 边界 | 故障恢复 | 并发调度 | 规模 |
|---|---|---|---|---|---|---|
| 1 | 快照 .version 闸 | 全新工作区+.version=2026.11.13-1 | 不一致 **exit 2**（精确断言） | — | — | 待冻结 hash |
| 2 | 私有 FSM serve | socket/token 就绪 | 路径<104B（a0 反例） | 进程退出→冻结 | FSM 工具跨会话串行+hold 计数 | 串行 case 无共享冲突 |
| 3 | setup_cca_v2 --register | 退出0+两命令 | 唯一 prefix；permission 覆写=响亮失败 | 失败原文入 setup.json | 每 run 独立注册 | **B3 合同核对** |
| 4 | OC serve+health | 200 | 90s 限 | 早退响亮失败 | 私有 XDG/HOME | 真 OC 不 mock（白名单） |
| 5 | mock-with-pi 挂载 | mount 回执 | 空 text→可见错误 | 协议错误路径 | 每请求 fresh 进程 | ledger 有界记录 |
| 6 | prompt_async 单投 | 204 | 回执不明即异常 | — | — | — |
| 7 | 继承主循环（reserve→sleep0.5-3s→门禁提交→释放→补派→终门） | 两终门 | — | 6 类注入 | para 2/4；补派波次 | 开销四分账（业务/控制/FSM接入/观察） |
| 8 | 在途 merge→filter-out→partial kill | 需直接走到该分支的剧本 | 新 SCC 归并后原目标合法提交 | partial kill 只作用该 SCC | 依赖增量档 | **未执行**（待 B1 修复+增量档） |
| 9 | worker 任务包读取/步进 | read→compile→有限步 | 包 binding 校验 | **B1：解析器对当前树确定崩** | 类型失配重写计数 | — |
| 10 | result_ref 封套 | >24576B 封套+Read 解包 | envelope 判定负测分账 | 坏引用硬错 | — | 6ca3748e 主线已修 matcher |
| 11 | 撤点撤边/加点加边 | global-modify(retractions/remove_nodes)、update | 旧 prune 三命令负测（KeyError） | — | — | **B3 合同核对** |
| 12 | scc-invariant→analyze-batch FSM | 实际调度 witness | — | — | — | **B3 合同核对** |
| 13 | 产品 SQL 终态 | product_state 直读 | finals/accepted 断言 | 不可读照实记录 | — | — |
| 14 | compaction（独立测） | interval/transcript 由 level | count 锚缺失注入 | 辅助请求全入 ledger | — | mock-2+ 明显 |
| 15 | 429（独立测，与压缩分开） | mock-0.rate429@0.3 正常完成 | 未声明客户端重试→冻结 | — | — | — |
| 16 | 停止纪律 | 出生身份复核+post_stop=0（产品 receipt 字段=停进程后请求数；本线观测器字段为 post_freeze_requests，基准=freeze，勿混） | identity-mismatch 不动他人 | 首错保留；新 attempt 不覆盖旧败 | — | — |
| 17 | 图增量对照 | 每增量档配无增量对照 | 采样/申请/应用/拒绝/重复分记 | 预算尽→停新增完成已有 | — | mock-1 起启用 |

## B. 本线执行台账（product 6ca3748e+dirty2300；框架 3e5026a；binary sha256 见 evidence/env-*.json）

| attempt | case | 执行 | 通过 | 终态(首因) | 证据 |
|---|---|---|---|---|---|
| a0 | mock-0.low-low:v32 | 1 | 0 | failed: FSM socket path exceeds AF_UNIX limit（出目录过深；环境修正=短路径 /tmp） | attempts/a0-afunix/ |
| a1 | 同上 | 1 | 0 | failed: client_retry_observed（**实为 B1 崩溃被掩盖**，见缺口） | attempts/a1-retry-disconnect/ |
| a2 | 同上 | 1 | 0 | failed: 同 a1，同位 seq19，确定性复现 | matrix-light→/tmp/oc-mock-pb-matrix（含 logs/38f0babb…-t1.log 全 traceback） |
| **g1** | 同 case（同一入口 old-replay） | 1 | **1** | **completed exit0，wall 236.2s**：reserve 34/refill 16/model_requests 403/tool_decisions 323/compactions 11；SQL 终态 accepted analysis 32/32、eqclass 32/32、unfinished 0、两终门过 | attempts/g1-old-sut-green/（receipt/ledger 506 行/lane.json/setup.json） |
| **g2** | 同 case（唯一入口 new-qual） | 1 | **1** | **completed exit0，wall 255.8s**（新合同稳定hash 6864c64a，.version=2026.11.13-1 全链真实：新任务包 inputs/ 布局经B1修复真实编译、生产生成命令 setup --register 唯一prefix、401模型请求/322工具决策/10压缩、SQL终态 accepted 32/32 两相/unfinished 0/双终门、owned清理无unconfirmed）；侧车活run真实witness：3 owned进程退出区间（身份核验无失配）+204.6s增长窗末静止；A2错版负测 exit=2 精确+内容哈希零副作用 | attempts/g2-newcontract-green/ |
| — | 其余 13 light case | 0 | 0 | planned/NA（high-high×3 因缺 calibration NA） | plan/light-mock/cases.json |

**g1 适用域（关键）**：旧合同冻结 SUT 私有 copy（/tmp/oc-mock-pb-sut/current-sut，copy 校验=文件数一致+manifest sha256 67762fc5…，**非逐字节比对，不声称逐字节源身份相同**；身份=source-manifest.json，origin=a76e5963 树+dirty 覆盖；裸树无 git，HEAD 不可用）；**root 无 .version=旧合同，不证明新合同五条资格**；runner 为本线新接线（模式化/身份绑定/防覆盖），产品/框架源零改动。

## A2. 原设计/现行合同 → 实际 case/条件/witness/状态（映射表；同版单元/CLI证据可复用，不要求每条数学轨迹穿 OC；关键耦合用真 OC 代表链）

| 合同面 | 现行接口 | 承载 case（计划见 fuzz-plan.json） | 路径 witness 来源 | 状态 |
|---|---|---|---|---|
| operation-id 重放与恢复 | 产品 recovery 面（owner 待确认当前形态） | 无现成 light case | 需主 lane/a688 合作的固定 seed 小图事件（已请求） | 待办（owner 协作） |
| entries/reachable/范围与终门 | 终门 timeline + product_state | positive-mock0（已绿 g1） | receipt timeline 两终门 + SQL finals/accepted | **已执行（g1，旧合同面）** |
| fn↔extern 及阶段消费 | extern_marks/双向批次 | 无专门 light case；g1 顺带 extern_marked=0 | 需带 extern 场景（owner 协作） | 待办 |
| S 在途合环拆 A/B/filter-out/partial kill | 现行 update/global-modify 面 | 无现成 case（mock-1 增量仅随机加边） | 需固定 seed 构造事件（a688 已应提供） | 待办（事件未到） |
| global-modify 排空/事实改写 | global-modify(retractions/remove_nodes) | 新合同面 | 需新合同 hash+补丁 | 待办（G1） |
| 任务身份/发布/终态 | 任务包身份+发布终态 SQL | positive-mock0（g1） | submission/accepted 计数+终态 | 已执行（同上） |
| result_ref 分页/封套 | >24576B 封套+Read 解包 | 新合同面（旧面 matcher 旧 bug 已修） | ledger 成对封套/解包记录 | 待办（G1/B3） |
| .version 闸 | 不一致 exit 2 | 负测专属 | 退出码精确断言 | 待办（G1；入口 new-qual 已拒无 .version 树） |
| prune 三命令负测 | 已删命令 KeyError | 负测专属 | 错误类型分账 | 待办（G1） |
| scc-invariant→analyze-batch | 新合同派发 | 新合同面 | 实际调度 witness | 待办（G1/B3） |
| 429/compaction 分离 | rate429@0.3 / compaction 政策 | declared-load-rate429（planned）；compaction 在正向 g1 已过 11 次 | rate429 计数+压缩计数分账 | 429 待跑；compaction 已执行（g1） |
| 停止链/增长静止 witness | 停止序列 | 7 故障 case（planned） | **需产品插桩（owner）**：owned_stop 列表≠增长静止；cleanup 时延≠OC 停止时延 | 未测（见 D-G9） |
| 教程输入 1/小环/batch2 | 无现成交互模式 | — | 同一 ledger/receipt 断言源 | **规划态未完，不以自动 mock0 代充**（G8） |

**首条 OC 证据（a1/a2，尽管终态 failed）**：真 FSM 起服、真 setup 注册（prefix bench-*）、真 OC serve 健康、真 mock 二进制挂载、prompt_async 204、**18–20 个真实模型请求**流经真 mock server（main.s1–s10 工具步、w1/w2 worker 会话派生、1 次 compaction、title 请求），全部入 ledger。失败点=worker 任务包编译（bench 侧），非 OC/FSM/mock 接线。

## C. 历史证据复用登记（版本适用域）

| 来源 | case/事实 | 结果 | 适用域 |
|---|---|---|---|
| /tmp/cca-lt-a76e5963 | mock-1.low-low:v256 | completed 355s exit0 | 仅 a76e5963 树（result_ref matcher 旧 bug 未修） |
| /tmp/cca-lt-a76e5963 | mock-2.low-low:v4096 | failed（matcher 未解封套） | 反例；主线 6ca3748e 修 |
| /tmp/cca-lt-6ca3748e | unit_service:submit.mixed | failed：cca_state KeyError 'prune-wait' | 证明旧树非整链基线；与今日合同第3条一致（prune 已删） |
| /tmp/cb96-hz7eygxd/o/runs/r-799c9bf5a1-t1-261113174039 | mock-0.low-low:v32 同 case | completed exit0（receipt 已只读复验：owned processes 全停、无 unconfirmed） | callgraph owner 旧合同链证据；配套 bench-script-tests.stderr.log(134.918s)/tests-2931.jsonl 为 owner 报告路径，/tmp 现场已不在；**socket102 归档属 collector 错误非用例失败，分账勿串** |
| 本线 g1（见 B 表） | 同 case | completed exit0 | 旧合同 SUT+新 runner 接线，与 r-799c9bf5a1 互为独立复现 |
| 考古报告 §4 清单 | dispatch-redesign 规格三文档、oc 级套件、mock-restart-20261113 等 | 未逐项复核 | 只作索引；复用前须按 hash 域重核 |

## D. 缺口表（归属明确；不自造能力、不隐藏不支持项）

| # | 缺口 | 精确事实 | 归属 |
|---|---|---|---|
| B1 | **mock suite worker 包解析器对新任务包契约漂移** | `mock_worker._compile` 期望顶层 `targets/target_inputs/scc`；新包=`inputs/context.json`+`inputs/target-N.json`→KeyError 'unfilled task_meta placeholder: {file}'（两次同位复现；traceback 在 attempts/a2） | **已交主 lane 唯一 writer**（协调者 2026-11-13）；修后用真实新任务包/生产生成命令复跑；旧合同面不回归 |
| B2 | **controller 异常无围栏，首错被掩盖** | `mock_protocol.do_POST` 对 decide 无 try/except→B1 假首因 client_retry_observed | 已交主 lane 唯一 writer；**验收标准（协调者）：归属方须用停止链证明实际 OC 活动停/请求日志增长有界+首错保留——HTTP 500/freeze ≠停止**；本线 attempts/a1/a2 证据已归档供其核验 |
| B3 | mock suite 对今日五条合同的核对未做 | envelope 24576B 判定/Read 解包、exit 2、prune 负测分账、scc-invariant→analyze-batch witness、快照 .version=2026.11.13-1 全新工作区——需 owner 确认 mock suite 相应面或出补丁 | 主 lane owner+本线（hash 到后核对） |
| G1 | 新合同稳定 hash 未发布 | fast2 绿后 commit&push（事件推送不轮询）；D 后 setup --register 真实回执由主 lane 给，不从旧源猜 | 主 lane owner 01a1cfbc |
| G1' | 旧合同冻结 SUT 已可用（新信息） | `.local/cca-scc-pbt-20261113/.pi/research/cca-scc-pbt-20261113/campaign-96/current-sut`（只读；身份=旁侧 source-manifest.json sha256 67762fc5，勿信裸树 git HEAD；禁 gitinit/chmod/连旧DB/启旧actor）；本线 g1 已在私有 copy 验证 runner 接线，既有成功不重复跑 | callgraph owner 01a1a688 |
| G4 | 增量档/注入 case/merge-filter-out-partial-kill 分支未执行 | 依赖 B1 修复+新合同 hash（旧合同面 g1 已绿）；callgraph owner 将提供 S 在途合环拆 A/B、op replay 恢复、result_ref 分页小图固定 seed 事件/失败重放，不必每条数学轨迹走 OC | 本线 |
| G5 | high-high 档 NA（缺 CCA_BENCH_CALIBRATION 实测出度） | 3/14 case 不可构造 | 校准数据 owner |
| G6 | 框架 markdown-playbook OC 完整接线未合入 | 3e5026a 仅真 Pi+合成封套；本线用既有 mount+reply 命令契约为边界 | mock-with-pi owner |
| G7 | fuzz 战役未执行 | 规则见 fuzz-rules.md；待 B1 修复 | 本线 |
| G8 | 教程式逐段剧本（tmux 输入 1）未成形 | 现 suite 为整 case 自动推进；2/3 环/自环/无环/max_in_one_batch=2 教程集待建；按同一事件/断言源实现，不以自动 mock0 代充 | Mock owner 01a1d3f3+本线 |
| G9 | 停止链 witness —— 最小观测已接线（契约版），真实停止资格待新 hash 实测 | 包内 `stop-chain-observer.py`（只读，契约版）：代理字段具名 `last_observed_activity_ns_wall`（非终止时点）、`post_freeze_requests`（基准=freeze，非真实停止后）、增长静止为独立观测、collector cleanup 单列。判定三级：反例→not-satisfied；代理安静但缺真实 owned OC 退出/终止 witness（oc_process_exit_ns/fsm_activity_stop_ns）→inconclusive（进程可能活着只是空闲，不得 satisfied）；satisfied 需真实退出 witness 在案（现阶段数据面无此字段，不可达）。测试 13/13（含空闲反例）+真实只读：**a2=not-satisfied（post_freeze=1 实际反例）**；g1=not_applicable。真实新 hash 停止资格仍待实际退出与受保护 OC 工具观测 | 主 lane（插桩可选）+本线（实测） |

## E. 边界澄清（考古 ≠ 运行规范）

- 硬边界不变：不改产品/框架源码、正式文档/提示词；不 commit CCA 仓；不动共享 daemon/生产队列/旧 actor/md-playbook tmux 会话；不碰性能锁/key 预算。
- **历史退役通道**（不再使用）：旧 submit_command/claim 提交面、submit AGENT-ID 直提、旧 refresh 机制、节点 deprecated 人工标记/certainty 字段、旧模拟器自建 provider/内存全存/permission=allow 路径——这些是已退役的通道与旧实现，非对现行字段的禁令。
- **现行义务**：当前生产生成的命令/字段（setup --register、entry/launch、门禁提交、SQL 终态）必须实际执行；计算性质 deprecated/boundary 自动决定照用；真 OC 的 provider 可路由到 Mock 挂载（即本线拓扑）。
- 不改正式文档/提示词；不碰性能锁/key 预算；半 Mock 仅单元性能不代证全流程；10M 档不立即跑；不虚报全面。
