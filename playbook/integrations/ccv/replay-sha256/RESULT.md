# 第二条历史固定业务：最终结果

## 结论

**替代历史union-word-view run2已在当前469真实完成canonical全门/内核/交付，并正常退出。**
不是SHA256成功；SHA256保持原业务语义时的协议不相容已由closed Qed独立封存。
没有启动真实Flash或其它真实业务模型；语义裁决和人判是显式Mock，不冒充真人。

| 项 | 当前实际事实 |
|---|---|
| 候选 | `469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01`，严格干净clone执行 |
| 最终正场景 | `s2-union-canonical`，原三targets、三函数、原全域extra_goal_1 |
| 实际终点 | `full-run.exit=0`；实际V_DELIVER生成新cert/report；随后原生exit_fsm到inactive |
| 新cert SHA256 | `914e5d9a8583750fecd4c32c04d6621aa37f34f80a1a6487f33db2b8bbc0c75d` |
| 内核 | 当前15模块contract/22模块proof增量与终边真正clean重编；0admit、实际公理⊆当前基线、C/Clight绑定真 |
| 软门协议 | 未改canonical client/hook执行resolve artifacts→evidence→judge→校验/聚合→review-log→commit |
| 实际Mock进程 | 11次本地judge，7个review.pass；contract/proof原N3/阈2，summary数与实际进程数吻合 |
| 负证据 | 首次SourceAuthMissing真实拒绝保留，未通过旧PASS或raw commit代替 |
| 保留原件 | rep/spec/lemmas/goal_claims/goals及3个body Qed共8份逐字相等；最终.i逐字相等；0源变换 |
| 收尾 | 主/子FSM正常退出；自有OC端口63212及FSM socket关闭，精确owned PID不再运行 |
| 输入冻结 | 22份实际运行adapter/control源的mtime早于真实作业开始，哈希及native binaries/skill tree已冻结 |

主证据：`results/s2-union-canonical/{full-run.exit,validation.json,canonical-history.json,cert.json,verify-report.md,cleanup-verification.json}`；
源码/二进制绑定：`canonical-run-source-binding.json`；实际Mock调用：同case `canonical-review-captures/`。
这些是本轮真实生成件，不是历史toolResult或PASS播放。

## 历史主件层级

union历史是**完整FSM交付的归档**，不是只跑过kernel的实验：
`verifications/union-word-view-memory_safety_leak_freedom_lifecycle-2026-09-11/collection-summary.json`
把原cert/report/确认绑定workspace commit `0cccc8e848c8e9578062f3995d20637e73e34df7`；
`logs/fsm-summary.json`记录deliver_end `2026-09-11T06:44:43.435214744+00:00`、7个
transition.commit.success、server_log_corroborated=true；原user-feedback-confirm还在归档。
远端raw agent/FSM日志未归档，不冒称当前能读它们。

原lifecycle目标因**原C有main**在原cert即为N/A；本轮保留该原三targets与同一N/A原因，
没有删除失败目标。全域extra_goal的原文、原C宽写后重叠窄读及原WITH/PRE/POST保持；
不将main样例或模算术代替程序行为。main_post和整程序semax_prog的原deferred边界保留。

## SHA256阻塞与自治改选

SHA25625函数/21API历史主件已核源，NL从原证明/C/cert逐项重建，真实当前分析链到V_CONTRACT。
`compat/borrow_alignment.v`证明：原116B、align4客户ctx在offset4的raw配置真实sat；
当前统一wf_addr对任意size均要求malloc对齐8；任意保留完整原sat域及根指针/借入ownership的编码
不能同时满足当前WF（`no_full_domain_borrow_embedding`）。真正--clean八模块kernel rc0，
不可能性基础定理Closed under global context；没有加强public PRE或循环定义lib_pure。

详情与边界见`compat/COUNTEREXAMPLE.md`、`compat/full-embedding-clean.log`。
这是根指针/ownership保持编码的不相容证据，不声称一切当前模型都不可满足。
`protocol-scope-comparison.json`证明c7/469三份lifecycle协议字节相等，归类共同协议兼容问题，
不归咎SQL reader/journal候选变更；旧c7没有作为本轮受验代码运行。

## 分层与残余边界

旧`s2-union`也真实hard-gates/kernel/cert V_DELIVER（cert `8b9f9a…6969ce`）并已原生退出停服务，
但其review只是本地文字，**不计canonical软门层**；首轮ledger/次轮旧公理短名失败与所有attempt保留。
新`s2-union-canonical`才计本次canonical完整Mock协议成功，两者不混证据。

`oc_model_host_full_chain_proved=false`：本套件不背书真实OC模型宿主全链或语义审查质量。
Mock人判并非真人签字，cert内user_confirmed按该显式Mock解释。
原已初始化对象域不扩成未初始化安全域；原ledger偏宽措辞在原确认文档已经披露。
macOS缺cgroup/per-process硬内存守护，本轮使用原coq_make预算与cap1/2，不放宽门或预算。
源码归档仅本子目录，results/auth/env/cache/vo不入提交；不push、不绕hooks、不动共享daemon。
