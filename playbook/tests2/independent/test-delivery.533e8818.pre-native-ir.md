# 独立测试缺陷修正版交付

## 范围与结论

仅修改 `target/playbook-next-QiJ8sY/independent-tests/`；未改 `playbook/` 实现，未运行真实 provider、旧 OC/FSM/矩阵或 tmux。

本次已修正 parent 指出的测试缺陷，并按冻结 `playbook/docs/next-language/` 对齐。独立 oracle 通过不再被描述为产品通过；真实 target 测试已单列并实际运行。当前不是新实现验收完成。

## 1. Counter、frame 与三轮工具迭代

- `fixtures/programs/counter-program.mjs` 现在只读取 `with.count`/`with.limit`，纯计算 `next=current+1`，返回 `values.next` 和 `again|done`。
- `observationFile` 只旁路记录 `{current,next}`，绝不参与 result、branch 或业务状态；预置 99 次观察也不改变计算结果。
- `label-loop-dynamic-id.md`、`external-counter.md`、`representative-pi-flow.md` 都显式传 `{{ vars.count }}`/`{{ vars.loopCount }}` 并 `save` 回当前 frame。
- 冷重建允许重复执行确定性外接程序，因此不再断言旁路观察总次数恒定；只断言输出等价、单步转移纯函数和最终业务结果。
- `pi-loop-child.md` 每次 import 都从 `local: unset` 开始，经 `frame-observer` 保存 `seen:<token>`，再发一个真实 bash call。
- 独立 oracle 与真实 `mock2` target 都精确验证三轮命令：
  - `echo '0|seen:0' >> loop-tools.txt`
  - `echo '1|seen:1' >> loop-tools.txt`
  - `echo '2|seen:2' >> loop-tools.txt`
- 代表轨迹要求共 6 个动态 tool ID：首批 2 个、import 循环 3 个、最终验证 1 个，全部唯一。

## 2. 冻结语法对齐

- 所有 system 样本改为 `match system`。
- compaction 样本改为 `match compaction`，使用冻结 `judge:` matcher。
- `goto` 保留冻结形式 `to: <label>`。
- result-entry label 保留冻结位置：call 已发出后的结果匹配入口；无历史工具事实应为运行期 `playbook_state`。
- front matter 默认值全部改为合法标量；移除 `null`/对象默认值。
- 冻结 spec 没有 required param：
  - 新正例 `import-default-param-main.md` 覆盖省略 binding 使用默认值；
  - 新负例 `import-unknown-with-key.md` 覆盖未知 `with` 键；
  - 新负例 `missing-reference.md` 覆盖缺 frame 引用 `playbook_ref_error`。
- 旧 required-param 假设移至 `fixtures/retired/missing-import-param-assumption.md`，不再作为 active DSL 输入。
- `value-reference.md` 由真实 external `values` 把结构化对象写入 var，再验证整值引用保类型；不再用非法结构化 front default。

## 3. Provider request frontier 与真实 Pi job

`jobs/run-real-pi.mjs` 不再遍历每条 session message 前缀调用 runtime。

- 独立 trace 将事件前缀分成 `waiting`、`awaitingUser`、`ready`、`complete`。
- 两工具只到一个结果的事件前缀是 `waiting`；若宿主此时真的发 provider request，预期为 `playbook_state`，不是可预测下一 response 的成功请求。
- job 只 replay `mock-llm-server` 捕获的完整 raw provider request。
- 每条 replay 都使用该请求自己的完整 `request`，保留 system、tools、options、compaction 和 messages；不再拿首请求 `modelContext` 覆盖后续请求。
- Pi session JSONL 只投影 user/assistant/toolResult 业务轨迹；完整 model-visible 上下文以 raw provider captures 为准。
- 每个真实 request 的 expected-next 同时由独立 scenario 和 Pi session 中该 business prefix 后的下一条 assistant 定位，不采用 runtime 自报期待。
- mutation 直接修改 raw request 中的 assistant text、tool arguments、tool ID、result-sensitive 验证结果；必须返回结构化错误，并且不会执行后续真实 host tool。
- project side-effect snapshot 不包含 external observation 日志，因为外接副作用不承诺 exactly-once。
- `schemas/pi-run.schema.json` 已由 `prefixReplay` 改为逐 request 的 `requestReplay`。

## 4. Segment / aggregator 修正

`segment-aggregator.md` 的跳转目标现在是完整 Response 的 `BATCH` 起点：

- `run`：先执行普通 segment，再进入完整两工具批次和 aggregator；
- `skip`：跳过 segment，仍从 `BATCH` 开始发出同一完整两工具批次，再进入 aggregator。

不再把“无原 call/results 直接运行 aggregator”写成合法语义。真实 target tests 分别执行 run/skip 两条轨迹，并断言只有 run 产生 segment 观察文件。

代表 Pi flow 也把 segment 移到 Response 之前，最终 call 后紧接 toolResult matcher 和 aggregator。

## 5. Cache 覆盖层次

- `tests/prefix-cache.test.mjs` 明确标成 `reference oracle`，不算产品覆盖。
- 新 `cache-hit-probe.md` 只有在两个请求共享同一 `cacheDir` 且第二请求是完整续行时，才断言 deterministic probe 不重复。
- 无 cache 的冷重建允许观察计数增加，但回复必须等价。
- volatile 观察与业务 counter 分离，只验证跨屏障会重执行且不驱动业务分支。
- `adapters/target-cache-operation.mjs` 只 import/call 真实 `lang2/cache.mjs` 导出，不实现自己的 TTL、lease 或 single-flight。
- 实际 target cache 已覆盖并通过：
  - restore 在空闲 300000ms 边界拒绝；
  - cleanup 在 300000ms 边界删除；
  - `acquire/release`、busy lease；
  - active expired entry 不被 cleanup；
  - 两个真实并发 cleanup 通过目标 `.cleanup-lock` single-flight。
- 精确目标案例列于 `contract/cache-target-cases.json`。

## 关键新增/更新文件

- `contract/expectations.json`
- `contract/expected-parse-observations.json`
- `contract/reference-scenario.json`
- `contract/cache-target-cases.json`
- `fixtures/expected-parse/`：20 个 active 正例。
- `fixtures/expected-reject/`：16 个 active 负例 + 1 个 imported support fixture。
- `fixtures/programs/`：13 个程序。
- `oracle/reference-trace.mjs`
- `oracle/business-trace.mjs`
- `tests/counter-program.test.mjs`
- `tests/target-runtime.test.mjs`
- `tests/target-errors.test.mjs`
- `tests/target-cache.test.mjs`
- `support/run-mock2-request.mjs`
- `support/mutate-provider-request.mjs`
- `adapters/target-cache-operation.mjs`
- `adapters/compile-observation-command.mjs`
- `jobs/run-real-pi.mjs`
- `schemas/pi-run.schema.json`
- `README.md`

旧消息级 replay/normalized mutation/required-param 假设均移入 `retired/`，不参与测试。

## 真实自测结果

### 独立 oracle

```sh
npm test
```

Exit 0：19 tests，19 pass，0 fail。该结果只证明 fixtures/oracle 自洽。

### 真实 target

```sh
PLAYBOOK_ROOT=/Users/ssyram/workspace/ai-tools/mock-with-pi/playbook npm run test:target
```

Exit 1：20 tests，16 pass，4 fail。

真实通过包括：纯 frame counter、三轮动态工具 ID、默认参数、缺引用、reader/stack 协议拒绝、dead goto budget、program fault、冷热 cache、volatile、TTL 边界、active lease、cleanup single-flight、代表三轮 import 轨迹。

剩余 4 个精确产品红：

1. unknown import `with` 键：target 返回 `playbook_ref_error`，冻结/parent 要求 `playbook_invalid`。
2. resultEntry 无历史负例：target 在编译期把合法结果入口 label 当成工具列表内部，返回 `playbook_invalid`；期望是可编译，非法补造历史时运行期 `playbook_state`。
3. segment run 轨迹：target 在发出两工具 Response 前提前执行 aggregator，报 `aggregator ... 无本批 results`。
4. segment skip 轨迹：同样提前执行 aggregator；应先发完整工具批次。

测试未为迎合以上行为改期望。

### Compile observations

```sh
PLAYBOOK_ROOT=/Users/ssyram/workspace/ai-tools/mock-with-pi/playbook npm run test:api
```

Exit 1：仅因 `PLAYBOOK_COMPILE_COMMAND_JSON` 尚未冻结/提供。runtime 与 cache 已不依赖该 adapter。

### 静态验证

- 所有 `.mjs` `node --check`：Exit 0。
- 所有 JSON 解析：Exit 0。
- 所有 `.mjs` ≤200 非空非注释 LOC：通过。
- 本域无 staged file。

### 真实 Pi

`npm run test:pi` 未运行。原因不是缺测试架构，而是当前真实 target 的 aggregator 发射顺序已知红；此时跑 Pi 只会重复同一根因。target 修复后可直接使用 README 中的一条命令运行。

## 仍待 GLM 接口/实现

- 仍缺 compile IR observation adapter：需绑定 `PLAYBOOK_COMPILE_COMMAND_JSON`，从真实 compiled IR 生成 `expected-parse-observations.json` 指定字段。
- cache active/TTL/single-flight 导出已冻结并完成真实绑定，不再待接口。
- goto、resultEntry、match system/compaction、param default 语法均已由正式 spec 冻结，不再是测试假设。
- 真实 Pi job 已就绪，但需上述 4 个 target 红至少修复 aggregator/resultEntry 后再运行。
