# R20 固定成功业务回放

**结果：真实 `V_DELIVER`，随后 canonical `_fsm_exit` 回 `_default/S_default`，自有服务已停止。**
不是播放旧 toolResult/PASS，也不是重新让业务模型证明 C。

## 已发生的来源与层级

| 阶段 | 实际来源与结果 |
|---|---|
| Analysis、合同、67文件证明与强制clean、Mock确认 | `469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01`，真实到 V_VERIFIED |
| 首次交付策略修复 | `44256af803d98fdb9ec116f8409a2b8c0d503c19` 两文件overlay（代码同42e20b647），final_evidence真通过，gen_cert重复三件集合真拒绝 |
| 最终交付后缀 | `54d8cc04bc30ef2d009dfd1f31ce3f12bba2e03b` 精确 `_evidence.py` / `final_evidence.py` / `gen_cert.py` 三文件，真实 V_DELIVER 与原生退出 |

snapshot目录和 git HEAD仍469，实际overlay见 `delivery-overlay/committed-*.json` 的提交blob/sha256；
**不把整轮重贴54，不声称snapshot为纯469或整树54。** 旧 c7 失败来源另存，不改名、不计本轮通过。

层级：**外部固定 phase driver + 实际 OpenCode transition/reviewer transport**。
driver准备/提交业务工件；真实OpenCode经生产PreToolUse hook交接身份，由安装出的canonical
MCP client实际执行硬门、软判/投票与commit。私有loopback provider与人审裁决都是明确Mock。
每个工具结果后对自有OC session的boundary abort全部记账，不称OC模型自主业务、真实模型语义质量或真人批准。

## 核验入口与本轮结果

```bash
python3 verify_delivery.py
```

此命令只读，不启动服务、不获取FSM actor、不重编或重试已交付frame。

- Run：`rc1-rbtree-469d9982-fixed`；结果目录 `results/rc1-rbtree-469d9982-fixed/`（不提交Git）。
- 私有lane：`~/.ccv-mock-replay-current/lanes-replay-current/rc1-rbtree-469d9982-fixed/`。
- 最终父单次后缀作业 `a0a06af6-6309-401c-9dfe-e5ef1cdfe55f` 实际exit0；`delivery-validation.json`
  记录canonical V_DELIVER accept及原生exit，真实交付history #58。
- 当前cert：9定义函数，memory_safety + leak_freedom + lifecycle + `extra_goal_1`，全部proved。
- cert SHA256：`fd61e9b4335c00db5e872e0a1ff4684a3c2dd9cbf37b04cd23122ef2c9ff9925`。
- report SHA256：`14d1a2a2d3667fae45e5bc753de2dfe0db7c3c382c8bcdf46e71c67f492d3bf4`。
- 实际axioms union只有原7类canonical逻辑公理，outside_allowed=[]；未扩可信基线。
- 72个proof/evidence/workspace-ref保护文件在交付overlay前后及交付后字节不变；没有盲bump ref。
  START/source-baseline在部署时不变，随后只由真实gate commit合法推进；不raw promote。
- `delivery-suffix-stop.json` 对确切PID/birth/命令记录自有服务stopped、socket关闭；不按名kill。

旧 `validation.json` 的真实失败不覆盖为成功；最终结果读 `delivery-validation.json`。
所有首败、修前字节、canonical工具parts与provider当前请求hash保留。

## 固定业务与闭合适配

素材：`~/ccv-verify/review-policy-rbtree-r20`，真实成功交付commit
`5799281bc10a6d4538f114f6a3b7653ede24b479`（不是目录名当成功）。
原输入/targets/spec/rep/goal_claims/goals及9份C bodies逐字节绑定该commit，当前manifest复核；
`lifecycle_brs.v` 的原state-st/pre-props/branches标记块exact-match，不加强公开PRE/不弱化目标。

当前GA/node_sat协议由17个≤200非注释行Coq模块适配：

1. 原node_rep只加未用GA，原资源含义不变；Live/Poison精确展平为token/data cells。
2. 旧有效allocator heap蕴含显式shape：field_compatible/value_fits、区间全对不重叠、原token的
   malloc_compatible；证明 `old_heap = !!shape && old_heap`。
3. 任意有限cells真实可满足性保留非零偏移和Vundef；份额来自Ews真实补份额，模型为框架原alloc_min。
4. 新lib_pure只加旧heap已蕴含的内部shape，**不把sat结论塞pure**；完整新旧Iassert相等、五API
   edge funspec相等，旧真实六事件witness映射与资源运输闭合。
5. 复用旧Qed基座与原C bodies；当前transient_sat/cell_ident/gs_sat/node_sat/exit_ok/init_grounded/
   automaton_wf/lifecycle_safe/lifecycle_witness全Qed；实际合同54文件50.2秒、证明67文件674秒
   增量kernel rc0，再经生产强制clean边及所有审计/软门后进入V_CONFIRM。

无新增admit/Admitted/Axiom/Parameter/Abort；所有新模块与Python各≤200非注释行。
原账本7列到当前6列只改序列化、保留全部文字。witness marker中是实际旧六事件trace及构造式证明，
不是空标记。相同.v不重写，避免重复触碰已编译桥/基座。

## 可读执行顺序

1. 当前installer私有建区；真实FSM、OpenCode和loopback固定Mock provider。
2. 原input → V_INTAKE；保留dirty-tree负门，然后真intake/clightgen → V_A_INTENT。
3. 原intent → V_A_LOOP；生产get-next/reserve、真实OC child、子FSM collect/finish/exit、真实交稿/结算。
4. lifecycle/goal当前格式回填 → V_A_SYNTH → V_TRANSFORM，实际canonical软判。
5. 分析人审显式Mock → V_TRANSFORM → 真实lock_finalize → V_CONTRACT。
6. 原合同/Qed与闭合兼容模块 → 真增量编译/当前合同硬软门 → V_PROVE。
7. 原C bodies/Qed → 真增量及生产门内完整clean/axiom等审计/软判 → V_CONFIRM。
8. 明确Mock确认 → 真确认硬软门 → V_VERIFIED；合法已提交交付策略后缀 → 当前cert/report/
   deliver_check/report_check → V_DELIVER → canonical原生exit。

## 最短历史分层复现

仅用于**全新、独占**的该lane与prefix snapshot，且具备下列本机材料/工具链；
不要对已交付frame重跑，当前已归档机器只用 `verify_delivery.py` 核验。

```bash
/bin/bash run_rc1_current.sh rc1-rbtree-469d9982-fixed
# 469纯产品会在交付证据集合处exit1，真实保留V_VERIFIED；不是预期业务绿。
python3 rc_delivery_suffix.py --fix-commit 44256af803d98fdb9ec116f8409a2b8c0d503c19
# 历史中间后缀：final_evidence过、gen_cert重复集合exit1；不重复clean。
python3 rc_delivery_suffix.py --fix-commit 54d8cc04bc30ef2d009dfd1f31ce3f12bba2e03b
python3 verify_delivery.py
```

可省中间442失败命令，直接从真实V_VERIFIED用54精确三blob完成交付；该简化不是本轮已发生的来源历史。
前提：`rc_lane.py`列出的本机CCV repo、R20原材料、x86 fcil runtime、opencode和三个已提交Git对象。
长prefix/clean由父scheduled单次执行；不得与同identity并行。后缀只恢复既有V_VERIFIED，不enter、不编译，
详见 `DELIVERY-SUFFIX.md`。

## 源码冻结

`SOURCE-MANIFEST.json` 固定本目录源码hash（不含自身/results/auth/cache/vo）与本轮观察到的证书hash。
`verify_delivery.py` 同时核对源码树hash；Git源码提交不含运行输出或凭据，原始证据保留在本地results/私有lane。
`run_rc1.sh`、`smoke_lane.py`、`rc_legacy.py` 保留旧诊断来源，不是本轮测量入口；不要用于已交付frame。

## 回归与不证明什么

- 本地9项单测真实通过；`verify_delivery.py`真实通过。
- 父新增产品16assert真实rc0，但其题面是fixture字符串，不是调用confirm_sheet生产者；
  本轮实际sheet来源由生产gate66704f5原blob及纯canonical重派生hash闭合，不能混淆两层证据。
- 产品442全163回归为161pass/2平台失败（Linux /proc假设、大小写不敏感FS冲突；父核DEV同blob），
  **不称产品全绿**。Flash的469/DEV实跑独立，不属于本R20结果。
- 本目录仅负责R20，不代表另一SHA256路径完成；不修改其目录、Flash/Fuzz或根索引，不push。
- Mock软判/人审不背书语义模型质量或真人审批；C层/契约相对保证不延伸为二进制/汇编安全。
