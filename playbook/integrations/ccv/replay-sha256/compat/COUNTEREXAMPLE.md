# SHA256 原可满足配置与当前统一地址协议的闭合反例

**不是 SHA256 全链通过。不是“尚欠 node_sat 证明”。不声称所有当前模型都不可满足。**
此处证明：若要求保留原可满足 `Iassert` 的客户对象根指针/所有权，而非删去合法状态，
SHA256旧模型无法忠实嵌入当前统一cell地址协议。故按授权改选另一个完整历史成功业务；
SHA256当前现场真实停于V_CONTRACT，未核交付。

## 原件与当前协议逐项对应

- 原归档 `proof/vst/rep_sha2_256.v:93-101`：`ctxrep_st`与`ctx_raw`；raw为
  `data_at_ sh (Tstruct _CryptSha256Ctx noattr) p`，没有malloc token或malloc对齐要求。
- 原件 `rep_sha2_256.v:260-282` 的已证 `fc_Tctx_intro`：4对齐且116B在界即足够。
- 本轮实际重生 `sha2_256.v:1789-1794`：同一实际结构的h[8]、block[16]、五uint32字段；
  `actual_ctx_layout`在真实CompSpecs下闭合 `sizeof=116 /\ alignof=4`。
- 原归档 `lifecycle.v:279-298`：`slot_res (Sobj p ORaw)=ctx_raw Ews p`，
  `Iassert (Cfg (Sobj p ORaw) Sabs MBNone)`直接展开为
  `ctx_raw Ews p * (emp * emp)`，正是本证明的`archived_raw_configuration_resources`。
  原对象槽还区分没有heap token的ORaw/OLive和有token的OHeap/OHeapRaw，不可把客户资源伪装成堆分配。
- 当前469生产 `scripts/checks/formal/coqlib/lifecycle_core.v:113-143`：
  `cells_of`包含borrow与node，`all_addrs`统一折叠；`wf_addr`对非NULL资源一律要求
  `malloc_compatible`，不区分客户借入对象与malloc对象。
- 当前本轮机械 `proof/vst/lifecycle_edges.v:99-101`：
  `wf_cfg i := Forall wf_addr (all_addrs i) /\ NoDup (nonnull_ptrs ...)`。
- 真实当前VST `floyd/field_at.v:1819-1825`：`natural_alignment=8`；
  `malloc_compatible n (Vptr b ofs)`蕴含`8 | unsigned ofs`。

## 闭合的具体实例

令`p = Vptr 1 (Ptrofs.repr 4)`。它是合法、4对齐、可承载116B客户ctx的地址，
不是伪造运行身份，不要求它来自malloc。`archived_raw_configuration_is_satisfiable`
通过当前固定库`sat_at_data_at_`与`sat_at_sat`证明原配置资源在任意level的真实juicy调用状态
（含wsat相容与保留ghost纪律）可满足，不仅是`field_compatible`的纯算术可行。

另一方面`client_pointer_has_no_protocol_size`证明**任意size**都无法满足当前`wf_addr(p,size)`，
因为`8`不整除`4`。`no_pointer_preserving_borrow_encoding`进一步对**任意GS/BT/ST、任意配置、
任意借入抽象状态/size**量化：只要该真实根指针仍在借入表，就不可能满足当前`Forall wf_addr`。
因此改size、补内部取值不变量、换ST、补node_sat引理都不能忠实恢复这一原可满足状态；
新增“客户地址须8对齐”或直接删原raw配置会收紧合法域，本回放不这样做。

进一步的`no_full_domain_borrow_embedding`对**任意编码函数**量化：若编码对每个原sat的ctx_raw
保留客户根指针/借入ownership，且对这些原sat输入都满足当前地址WF，则导出False。
这是“保留完整原可满足域”与当前协议的直接不相容定理，不仅是一个不合法metadata例子。

## 实际核验

- `compat/borrow_alignment.v`全部真实Qed，无Admitted、无新增Axiom/Parameter。
- 当前469的`coq_make.sh --incr`，cap1，300s句预算/1800s文件预算，8文件真实kernel接受，rc0；
  证据`compat/kernel-build.log`；另已执行`run-counterexample.sh`真实**--clean**重编rc0，
  最强完整编码定理的clean回执为`compat/full-embedding-clean.log`。
  生成vo位于独立`compat/kernel/`，不复用归档vo。
- `compat/assumptions.log`为本轮真实`Print Assumptions`：可满足性定理仅标准逻辑公理；
  两条不可能性定理均`Closed under the global context`。
- 编译输入的原件只读链接；没有修改当前core、生成件、原PRE或C。

## 自治替代（不是偷偷换绿）

选择`union-word-view-memory_safety_leak_freedom_lifecycle-2026-09-11`第二轮真实完整成功归档：
3个实际函数、现代AllocatorModel/VSU、18文件闭包，并保留原用户的全域extra_goal_1与宽写后重叠窄读。
其原C本来有main，原cert明确lifecycle为N/A；本轮仍保留三targets和原extra_goal，不是删除失败目标。
替代run单独记账，不将它标成SHA256通过。其当前完整交付结果另见主README与results。
