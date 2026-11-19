# 教程 input-1 / 小环 / batch2 与固定 seed 耦合准备计划（未执行，不另造状态机）

目标形态（用户 L12351 原话的继承）：tmux 真 OC 中输入 `1` 逐段推进；每段展示实际命令、应如何返回、如何解释、如何确认；覆盖 2 点环/3 点环/自环/无环/加边成环/partial kill 后 live-SCC 重组、`max_in_one_batch=2`；Main 每段停供看图；体现 refresh 等 incidental。

## 复用面（唯一事件/断言源，不建第二控制器）

- 断言/事件源：`mock-ledger.jsonl`（逐请求决策）+ `terminal-receipt.json`/`product_state`（终态闭合）——与 fuzz 波同一来源，人工观看样本与自动 fuzz 样本**分账**。
- 驱动：仍由现有 `ScenarioMachine.decide()` 经 mock-with-pi reply 脚本真 OC 拓扑执行；本包不为教程新写状态机。

## 三件准备的现实路径

| 项 | 现有支持 | 缺口（具体对象） | 归属 |
|---|---|---|---|
| input-1 逐段推进 | controller/machine 为整 case 自动推进 | **下一最小实现点**：`scripts/cca_bench/mock_protocol.py start_controller(machine_factory=…)` 加可选门控包装（decide 前等外部步进文件如 `<run>/step-<n>` 出现），或在 `mock_run.start` factory 处注入包装器；产品树 bench 代码一处、不动 ScenarioMachine 本体 | 主 lane/Mock owner |
| 2/3 环/自环图 | `graph_catalog` 现以 V/K/density/seed 参数化 | 小环/自环**形态**是否可参数化构造未确认（对象：`scripts/cca_bench/graph_catalog.py` 图形态枚举） | callgraph/bench owner 确认；不能则列 graph_catalog 缺口 |
| max_in_one_batch=2 | `mock_run.start` 已支持 `params.level_overrides` | **已备：`tutorial/case-batch2.json`**（产品 matrix_plan 展开只读生成 + level_overrides={"max_in_one_batch":2}，case_id 后缀 .batch2）；亲跑命令：`python3 /tmp/oc-mock-sut-new/current-sut/scripts/cca_bench.py run-case --case-file <repo>/.pi/research/oc-mock-playbook/tutorial/case-batch2.json --out <全新短out>`（未执行，待窗口） | 本线（已落）/执行待窗口 |

## 固定 seed 耦合计划（等 a688 事件包）

S 在途合环拆 A/B、operation-id replay 恢复、result_ref 分页：接入方式 = 各自成为 `fuzz-plan.json` 新 case（完整参数/预期/witness/预算），经 `run-fuzz-wave.sh --mode new-qual` 执行；断言复用 ledger/receipt；不做每条数学轨迹穿 OC。

## 未完边界（明确不冒充）

交互暂停钩子未落（产品树）；小环形态未确认；a688 固定 seed 事件未到；教程 case 未生成；本文件仅为准备计划，无任何执行。
