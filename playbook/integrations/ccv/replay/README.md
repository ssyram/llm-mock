# CCV 成功 run 非随机回放套件（任务B）

回答的问题：**以前真正成功过的完整证明路径，在当前工具链/候选下还能不能真实走通？**

## 原则

- 剧本步骤**固定可重复**；不随机扰动。
- 保留原 run 的业务/目标；路径、构建协议按当前版本适配（适配逐条记入 `adaptation.log`/本文件）。
- **不回放任何历史成功 toolResult**：当前运行真实执行 make/`coqchk`/`Print Assumptions`（kernel 编译执行）。
- 缺关键素材=明确阻塞，不冒充通过；禁止把当前门 mock 成 pass。

## 单元 R1：MLDSA 2026-07-06 完整证明 kernel 回放

- **原成功交付**：`verifications/mldsa2-memory_safety_leak_freedom-2026-07-06`（105/105 函数 0-admit，`coqchk` 通过，`verified_safe`，冻结 commit 3220eee）。原交付端点=归档 README「复现」三命令：全量重编→`coqchk -R . "" toplevel`→`Print Assumptions verified_safe` 恰白名单公理。
- **初态**：归档 `artifacts/`（自包含 `_CoqProject`+`Makefile`+全部 `.v`）拷贝到本仓 run 目录；原件只读。
- **目的**：当前 x86 `fcil` 工具链上原样源码能否达到原端点。
- **易错门**：VST/Rocq 版本漂移、loadpath 绑定、并行 make 的 deps 自举。
- **步骤**：`bash replay_kernel.sh <artifacts> verified_safe <run-id> 4`。
- **预期**：make 全绿→coqchk `Modules were successfully checked`→`Print Assumptions` 与 `axiom-whitelist.txt` 对账、无 admit。
- **已发生并保留的首败**：`results/mldsa-k1`——首轮 `make -j4` 在基础 TU 闭包未建立时并行编译即败（`Cannot find a physical path bound to logical path …`；`.Makefile.d` deps 自举为空）。归档自身复现步骤未含此环境差异，属**运行环境适配项**（非业务改动）：k2 起显式 `coqdep` 自举 deps。
- **不证明**：不重走 FSM 全状态链（V_ANALYZE…V_DELIVER 的 FSM/人审/cert 重生成不在本单元——归档无 native transcript 可驱动，见 R3 阻塞）；kernel 绿≠对当前候选产品行为的背书。

## 单元 R2：rbtree r20 完整证明 kernel 回放

- **原成功交付**：`~/ccv-verify/review-policy-rbtree-r20`（review commit a63b68ac；9 个 Clight 函数 `semax_body`，`proof/vst/link.v` 顶层 `wholeVSU`）。配套整仓快照 `.local/rbtree-full-proof-archive`（框架侧参照）。
- **适配**（记入 `adaptation.log`）：r20 工作区无 `_CoqProject/Makefile`（原构建走框架 `coq_make.sh` allowlist）→ 本套件合成 `_CoqProject`（`-R . CCVReplay` + 全部 `.v`）+ `coq_makefile`；业务 `.v` 逐字节原样。
- **初态/目的/预期**：同 R1（TOP=`wholeVSU`，经 `CCVReplay.link`）。
- **不证明**：同 R1；另不证明 `analysis_present`/cert 链（不在此层）。

## 单元 R3：FSM 全链回放（含 Analysis 阶段）——**明确阻塞**

- 原成功 run 的 native transcript（OC 会话库/消息流）不在两处归档内：rbtree r20 的 OC 运行日志按 AGENTS.md 存于该 run 的隔离 XDG 数据根（未随工作区/归档保存）；MLDSA 归档只含证明工件+报告。`.local/rbtree-full-proof-archive` 是框架快照，非运行轨迹。
- 无 transcript ⇒ 无法构造"保留原模型动作序列"的固定回放剧本；按"缺素材明确阻塞不冒充通过"处理。**不得**用合成动作冒充原 run。
- 可行的替代覆盖：Analysis 阶段行为已由任务A（N0 native lane + 七向 Layer-2）在当前候选上真实覆盖；kernel 端点由 R1/R2 覆盖。FSM 状态链的逐态回放留待 transcript 归档后。

## 运行

```bash
bash replay_kernel.sh <archive-artifacts-or-vst-dir> <toplevel-const> <run-id> [jobs]
```

## 本套件不证明什么

kernel 回放绿**只**证明：归档证明源在当前工具链下可全量重编、内核重查通过、公理面对账。不证明：原 run 的 FSM/门/人审流程在当前候选上等价（R3 阻塞）、证明内容对上游新版本仍成立（MLDSA 上游已重写，见归档 README）、cert 会在当前框架下重新生成相同字节。
