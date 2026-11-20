# 固定场景步骤与证据索引

## 场景定义（不是随机，也不是新造demo）

历史union-word-view run2的`word_view.c/.h/.i`、原三targets和原extra_goal_1逐字使用。
main调用update，再调用store_low；store_low真实执行64位whole宽写后同址low32窄读。
两helper的原funspec对任意int64输入与任意初始whole值量化，POST保完整8B精确表示；
原3个body Qed、桥引理、Claim及goal证明原样复用，不把函数行为改写成算术替代。

## 当前完整固定步骤

1. 当前469严格干净clone；现有install.py建立新仓外私有HOME/XDG/FSM/Git工作区。
   用绝对x86 runtime env、LC_ALL=C、fcil/Rocq9.0和真实helper正式安装记录。
2. 灌原C/header/preprocess plan/targets；真实V_INTAKE重生Clight和函数图。
3. 重建intent（明确非旧原文），当前V_A_LOOP生产reserve/worker子FSM/稿件/finish/回执结算。
4. 有main，按原目标的lifecycle N/A通过该阶段；SYNTH保原全域extra_goal并过真实结构门。
5. 0变换、当前FunctionID exact-map与lock_finalize；必要人判明确Mock，不冒充历史人签。
6. 原spec/rep/lemma/Claim入V_CONTRACT，当前固定闭包真增量编译；旧ledger只按当前四节/三子节适配。
7. 原3 body和goal Qed入V_PROVE；原6公理名经真实Locate Term解析为当前kernel-names-v1，
   当前两根Print Assumptions的used不超原6身份且⊆冻结基线；没有授权新公理。
8. 当前canonical客户端执行真正clean kernel、admit/axiom/freshness/leak/goal等硬门；
   所有soft check由原native review/judge协议执行，Mock CLI提供固定裁决，票数/阈值不改。
9. 明确Mock确认；当前V_VERIFIED→V_DELIVER生成新cert/report并过deliver_check。
10. 原生self-check(_fsm_exit)/exit_fsm让主/子FSM正常退出；精确停自有服务并实probe端口/socket。

## 主结果与来源

| 项 | 入口 |
|---|---|
| 最终结论/边界 | `RESULT.md` |
| 当前实际全链 | `results/s2-union-canonical/full-run.exit`=`0`；`validation.json` |
| 实际canonical软门/状态链 | 同case `canonical-history.json`及私有FSM `store.db` history表 |
| 11次真实Mock judge调用 | 同case `canonical-review-captures/*.json`（argv/session-id/prompt hash/verdict） |
| 当前实际cert/report | 同case `cert.json`、`verify-report.md`；cert SHA `914e5d9a…0c75d` |
| 内核阶段输出 | 同case `union-contract-compile.log`、`union-proof-compile.log`；终边clean在canonical客户端实际运行 |
| 原6公理身份迁移 | 同case `axiom-name-migration.json`，真实Locate映射和两根Print原始输出 |
| 正常退出/精确清理 | 同case `validation.json.native_exit`、`checkpoint.json`、`cleanup-verification.json` |
| 实际运行源冻结 | `canonical-run-source-binding.json`：22文件hash/mtime、native binaries、skill tree hash、实际最后exit历史 |
| 其它adapter/反例源绑定 | `source-bindings.json`、`frozen-client-provenance.json` |
| 历史union来源清单 | 同case `union-source-inventory.json`；原归档collection-summary/fsm-summary/user-feedback-confirm |
| SHA原件/输入同字节 | `source-inventory.json`（25函数/21API、tests与archive两.i全等） |
| SHA完整域不相容证明 | `compat/borrow_alignment.v`、`COUNTEREXAMPLE.md`、`full-embedding-clean.log` |
| 非候选SQL变更所致 | `protocol-scope-comparison.json`（c7/469三份协议逐字相等，仅只读Git比较） |
| 首败与低层证据 | `results/s2-union/attempt1-*`、`attempt2-*`；该旧case只计命令层；canonical首个SourceAuthMissing拒绝在新case原history中 |

历史根：`CCV/verifications/union-word-view-memory_safety_leak_freedom_lifecycle-2026-09-11`。
原workspace交付commit=`0cccc8e848c8e9578062f3995d20637e73e34df7`。
归档包含完整旧FSM交付的原cert/report/确认与可核计量摘要，但不包含远端raw agent/FSM日志。
不可把这一来源层级说成当前直接读到了原始history。

## 入口与复验

`run-canonical-union.sh`是本次已执行且按hash冻结的单次父调度命令，不对成功case再次运行。
需要独立重放时使用新的case ID（长步仍交父单次调度）：

```bash
source '/Users/ssyram/workspace/work-fv/c-code-verify/.pi/01a1e92d-d955-7243-865d-871702e1c484/rebase-x86-runtime-ready/prep/env.sh'
python3 playbook/integrations/ccv/replay-sha256/canonical_union.py <fresh-case-id> V_DELIVER
```

反例重核：`bash playbook/integrations/ccv/replay-sha256/run-counterexample.sh`。
短测：`python3 -m unittest discover -s playbook/integrations/ccv/replay-sha256 -p 'test_*.py' -v`。
脚本依赖本机明确给出的runtime/Coq原件和私有工作区持久路径，不宣称跨机器零配置。

源码归档排除results、token/env、Mock捕获、运行库symlink、vo/glob/cache。原始现场持久保留在本机，
不把可能含会话细节的运行材料误打包到source commit。
