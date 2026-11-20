# 固定历史业务2：SHA-256/224 当前完整证明回放

**完成：union原生canonical完整Mock协议已V_DELIVER并正常退出；SHA256另有闭合不相容反例，不标成功。**
最终结果见`RESULT.md`，固定场景与来源索引见`EVIDENCE.md`。独占本目录；CCV生产、
`replay-current`、`fuzz`、`candidate-validation` 和共享Mock core不写。

## 固定场景与来源

- 当前受验源：干净 clone `469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01`，不是旧c7。
- 历史成功：`verifications/sha256-memory_safety_leak_freedom_lifecycle-mcp-2026-09-28`，
  V_DELIVER `b7b86d2f81705016373edf71e9a1566c387933aa`；历史25定义函数、21公开API、0admit。
- 原目标：`memory_safety`、`leak_freedom`、`lifecycle`；保留原源C、API/extern funspec PRE/POST、
  token/payload所有权与原覆盖限制；不新增密码学、功能正确性、终止性或并发断言。
- `source-inventory.json`逐件记录C/Coq/cert/原假设账本SHA256；两份归档 `.i` 与当前
  `tests/sha256`字节相等。**历史成功只选材，不作为当前门/编译结果。**
- 原NL/人审/OC日志未归档：本轮稿件显著标记 **“从已证明原件重建，非旧原文”**，
  每函数引用原spec/rep/body Qed与C，汇总引用cert/原assumptions账本及lifecycle。
  不编造历史发言。Mock裁决显式非真人签字；没有真实Flash业务模型，RootEntry不携带其它run答案。

## 可读固定步骤（非随机）

1. 当前候选 `install.py workspace` 建仓外私有Git工作区；私有HOME/XDG/FSM/socket/OC端口。
   绝对source指定x86 runtime env，fcil/Rocq9.0、`LC_ALL=C`，安装记录定位用户helper。
2. 复制两份历史 `.i` 和原targets；进入真实FSM V_INTAKE，正常提交；真实intake_finalize
   重生Clight、functions与callgraph。不是播放旧toolResult。
3. V_A_INTENT：按25/21 exact-set写重建intent；真实V_A_LOOP初始化与派遣。
4. V_A_LOOP：生产get-next/reserve，真实worker身份消费子FSM任务；稿件引用原spec与完整原body
   证明；真实submission、局部门和finish结算；直到无live writer且complete。
5. V_A_LIFECYCLE/V_A_SYNTH：从原Action/step/Iassert/rep及原前提账本重建当前六节lifecycle、
   五节goal；两条原API条件ID保留；真实analysis_present，不以写齐文档代替门成功。
6. V_TRANSFORM：保留0源变换，生产function-map/lock finalize；必要review route用显著标注的
   Mock裁决，逐项确认本轮producer生成项目，不冒充历史人审。
7. V_CONTRACT：保留当前生成件；复用原spec/rep/extern/Qed，必要lifecycle协议兼容证明
   分职责写真实closed Qed；不修改共享生成器，不给public PRE增加条件，不以sat(node_rep)循环定义Inv。
8. V_PROVE：原25 body Qed复用；当前真实coq_make资源纪律增量/clean编译、admit/axiom/
   freshness/ownership/coverage各门。长编译由父会话单次scriptTask运行，不在子会话空等。
9. V_CONFIRM：明确Mock确认；当前确认门。V_VERIFIED→V_DELIVER运行真实final_evidence/
   gen_cert/gen_report/deliver_check；只有实际终态与本轮cert才算全链成功。

## 执行现场与边界

主运行 `s2-sha2` 工作区：`~/.ccv-mock-replay-sha256/lanes/s2-sha2/workspaces/s2-sha2`。
当前已真实完成 V_INTAKE→分析循环→SYNTH→Mock人审→TRANSFORM→V_CONTRACT；events、checkpoint、Git账本在
`results/s2-sha2/`。初次 `s2-sha` helper配置拒绝保留，不当成功；`s2-sha2`同态首败为
禁止的环境helper override（即便同路径也拒绝），修正为正式安装记录并取消override后真实通过。

冻结client来源和原hash见`frozen-client-provenance.json`。协议为真实FSM prepare→逐项执行
当前hard checks→commit；模型文案为固定Mock。现client对soft reviewer计划显式生成本轮固定Mock裁决并记账，
不宣称运行了真实LLM语义review；所以只证命令层真实硬门链，不冒充OC/LLM语义审核或真人批准。
OC仅私有serve供当前生产CLI检查worker活性，不证明OC模型全链。

## 已闭合SHA反例与自治替代

`compat/COUNTEREXAMPLE.md`给出原ctx_raw@offset4可满足、但当前统一wf_addr对任何size都要求malloc对齐8的
真实closed Qed反例；`compat/kernel-build.log` rc0，8文件kernel接受，`assumptions.log`两条不可编码定理
均Closed under the global context。不加强public PRE、不删原可满足Inv，不将SHA标为全链通过。

替代固定历史成功业务为union-word-view 2026-09-11 run2，原workspace交付commit
`0cccc8e848c8e9578062f3995d20637e73e34df7`；历史FSM计量+原cert/report可核，不是只跑过kernel。
保留原三targets、3函数、原用户全域extra_goal_1与真实宽写后重叠窄读；其原C有main，原cert已将lifecycle列N/A。
`results/s2-union/`实际full-run.exit=0，当前469硬门+clean kernel+新cert/report/deliver_check已到V_DELIVER；
新cert SHA256=`8b9f9a32095a8fbdd4a6eb1f3264bd05afcc2ab1474d4f640fe1cc2bce0969ce`，三函数、原extra_goal全域、
0admit、原6公理真实Locate迁移，原8份spec/rep/lemma/goal/body源逐字保留。**它只算命令层硬门成功，旧client的
本地Mock review文本不等于canonical软门已执行**（`native-exit.json`明确false）。之后已用原生client/hook正常
self-check→exit_fsm到inactive；checkpoint记录精确停自有进程/监听，不抬级OC宿主证明。

## 原生canonical软门完整层（独立run）

`canonical_union.py`只将同一固定场景的transition/exit路由到已安装、未改的真实
`mcp-server-fsm-client` stdio MCP；用同版本原生hook的session-start/identity-acquire及daemon实际PID/birth
权威，不伪造PID或历史identity。canonical客户端自己运行hard checks、resolve artifacts、collect evidence、
run_judge、schema/语义校验、原票数聚合、review-log和commit；不是raw commit省掉review。

本地`mock_reviewer.py`是显式Mock Claude judge进程（沿既有runtime reviewer_integration fixture方式），
捕获实际输入/会话号，只回显canonical传入的真实judge session id；裁决固定且非真人/非真实模型。
没有启动Flash或外部业务模型；OC serve只用于旧worker-status协议，不是review source/OC模型宿主。

新run `s2-union-canonical`实际exit0，已V_DELIVER并原生退出到inactive；7个review.pass、11次真实Mock judge，
contract/proof保持原N3/threshold2，3条summary与实际进程数/聚合均已验。新cert SHA256：
`914e5d9a8583750fecd4c32c04d6621aa37f34f80a1a6487f33db2b8bbc0c75d`。
首个SourceAuthMissing真实拒绝保留；修正Mock hook不把仅用于status的OC URL冒充source后真实通过。
22份实际运行源已按hash/mtime冻结；`cleanup-verification.json`实际确认自有63212端口、FSM socket及精确PID均退出。
`run-canonical-union.sh`是本轮父单次长任务原入口，成功后未再运行；本层按新case原始证据独立计成功，不混旧skip-soft。

最小适配与来源详见`ADAPTATIONS.md`。10项重建/来源/代码长度/反例/Mock wire短测全过；短测不当全链成功。
所有当前实际rc、失败、未完阶段保留；不push、不按名kill、不动共享daemon。
