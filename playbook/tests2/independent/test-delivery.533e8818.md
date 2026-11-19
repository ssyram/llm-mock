# 独立测试最终交付（通用 IR / 动态义务 / cache rework）

## 结论

本轮只修改 `target/playbook-next-QiJ8sY/independent-tests/`，未改 `playbook/` 产品实现，未调用真实 provider、旧 OC/FSM/矩阵或 tmux。测试已按真实通用 compile API 重写；不再把动态程序结果塞进 compile expected，也不再信任 adapter 自报 arbitrary observations。

当前状态不是产品验收完成：独立 oracle、通用 compile IR、cache rework 均绿；扩展真实 target 为 31 cases 后有 1 个明确产品红（`match compaction judge`）。真实 Pi 本轮未跑，parent 仍需亲读、亲跑、亲判。

## 1. 通用 compile IR 静态 expected

真实入口：

```sh
node "$PLAYBOOK_ROOT/mock2.mjs" --compile-observations <playbook.md>
```

成功返回固定 native shape：

```json
{
  "accepted": true,
  "ir": {
    "schemaVersion": 1,
    "root": "/absolute/root.md",
    "units": [
      {
        "path": "/absolute/unit.md",
        "front": {"params": {}, "vars": {}},
        "blocks": [],
        "groups": [],
        "labels": {}
      }
    ]
  }
}
```

失败返回：

```json
{"accepted":false,"error":{"class":"playbook_invalid","message":"..."}}
```

交付变化：

- `adapters/compile-observation-command.mjs` 默认直接调用真实 `mock2.mjs --compile-observations`；环境 command 仅作为薄 RPC override，且同样必须返回上述 schema。
- `oracle/project-static-ir.mjs` 只从 native blocks/groups/labels/front 派生通用结构事实，不按 fixture 名分支。
- `contract/expected-static-ir.json` 覆盖全部 20 个正例，且只写静态义务：
  - block 顺序/kind；
  - Response 边界、say、call tool/params；
  - explicit/default result mode；
  - AFFINE 每 Response holder 数；
  - label 位置及 `responseStart`/`resultEntry`；
  - import/goto/program、refs/save/cases/matcher order。
- 旧的 `expected-parse-observations.json` 已移到 `contract/retired/`，不会再把 counter transition、script 输出、运行次数、fresh frame、EOF return、cache/volatile delta、compaction 恢复等动态事实伪装成 compile 结果。
- `tests/api-conformance.test.mjs` 会把 representative roots 复制到 artifact、重命名 root 文件，并要求完整 path-neutral projection 相同，防 fixture 文件名特判。
- 每个 compile 都使用唯一 artifact cwd，并检查目录在 compile 前后无任何新文件；正例/负例均执行此守卫。

## 2. Compile 负例补齐

新增：

- `fixtures/expected-reject/internal-unknown-case-target.md`
- `fixtures/expected-reject/segment-unknown-case-target.md`

API cases 现在精确覆盖：

- unknown import `with` key：必须 `playbook_invalid`，message 必须包含实际参数名 `unknown`，不得出现误导性 `not defined`；
- `internal case.pass.to` 指向未知 label；
- `segment case.pass.to` 指向未知 label；
- 原 AFFINE、工具组/agg 内 label、unknown label、duplicate label、cross-frame target、算术模板、缺 command、unsupported selector 等负例。

所有 compile 负例均同时断言无外部副作用。

## 3. 静态→动态义务映射

`contract/static-dynamic-obligation-map.json` 为每个原 parse case 明确列出静态 IR 证据与真实 runtime/cache/Pi 证据。动态断言不是删除，而是迁移到真实 target：

- 结构化 whole-value ref 保持对象；mixed ref 变为字符串；
- recursive imported function 经 EOF 正常返回 caller；
- imported 与中间位置 `match system` 复用 context，不消耗 user reader；
- reader 更新持久化到 continuation，frame stack 仍完整；
- ordered cases 只执行第一个匹配分支；
- 纯 frame counter 三轮、局部 params/vars、动态 tool ID；
- segment run/skip 都先产生完整批次再 aggregate；
- result-entry 缺历史、reader/stack 非法返回、budget/program fault 等结构化错误。

新增 `tests/target-language.test.mjs` 与 `fixtures/runtime/recursive-main.md` 承担上述真实行为；compile expected 不再自证这些动态结论。

## 4. Cache rework 真实产品回归

`adapters/target-cache-operation.mjs` 只调用真实 `lang2/cache.mjs` exports；未在测试 adapter 中实现 TTL、namespace、lease 或 cleanup 语义。

新增/修正的真实回归：

- request `system` 改变必须 cold；
- request `tools` 改变必须 cold；
- request `options` 改变必须 cold；
- 在本次 run artifact 内生成 playbook/program，先执行 v1，再修改外接 program 内容为 v2；同 cache 下必须真实执行 v2，观察值精确为 `["v1","v2"]`；
- 两个不同 `requestId` 可同时持有同一 key 的独立 lease；
- live request 即使超过 TTL 仍保护 entry；
- release 第一租约后第二租约仍保护；只有两者都 release 后 cleanup 才删除；
- `scheduleCleanup` 真实派发独立 worker，测试观察真实 `.cleanup-lock`，锁内再次 schedule 必须安全 single-flight，最终清理完成。

shared fixture/program 不在 cache 版本测试中被修改；所有生成依赖均位于唯一 artifact run 目录。

`contract/cache-target-cases.json` 已同步列出产品绑定范围。`tests/prefix-cache.test.mjs` 仍明确只是 reference oracle，不算产品覆盖。

## 5. 唯一剩余真实 target 红

`fixtures/expected-parse/compaction-classifier.md` 使用冻结语法：

```text
user -> match compaction (judge / otherwise) -> branch
```

动态 case 向 request 提供显式 `compaction: "explicit-compaction-marker"`，外接 judge 只依据收到的当前 subject 分类，不恢复历史。

实际 target：

- ordinary case 通过；
- explicit marker case 未进入 `CLASSIFIED`，而是落入 `ORDINARY`；观察文件实际为 `ordinary`。

因此 `npm run test:target` 保留该 case 红，未改成 `contains` 或删除 judge 来绕过冻结的“外部 judgment”义务。该红需产品 writer 恢复后处理；本测试域不接管产品修改，也不等待/轮询 writer。

## 6. 精确自测结果

### 独立 oracle

```sh
npm test
```

Exit 0：19 tests，19 pass，0 fail。只证明 fixture/oracle 自洽。

### 通用 compile API

```sh
PLAYBOOK_ROOT=/Users/ssyram/workspace/ai-tools/mock-with-pi/playbook npm run test:api
```

Exit 0：37 tests，37 pass，0 fail。

包括 20 个通用静态 IR 正例、13 个 compile 负例、4 个重命名完整 IR 等价 cases；全部带 compile 零副作用检查。

### 真实 target/runtime/cache

```sh
PLAYBOOK_ROOT=/Users/ssyram/workspace/ai-tools/mock-with-pi/playbook npm run test:target
```

Exit 1：31 tests，30 pass，1 fail。

唯一 failure：`match compaction selects classified without reconstructing history`，实际 branch 为 `ordinary`。其余新增 namespace、外接版本、双租约、worker、structured value、EOF return、system、reader、ordered cases 及既有 runtime/segment cases 全部通过。

### 静态验证

- `find . -name '*.mjs' ... node --check`：Exit 0。
- JSON：8 files 全部解析成功。
- 所有 `.mjs` ≤200 非空非注释 LOC。
- `git diff --cached --name-only -- .`：空；本域无 staged files。

### 真实 Pi

`npm run test:pi` 未运行。真实 Pi job/产物 schema 保持就绪，但最终 duality 应在上述 compaction 产品红修复并由 parent 重跑 direct target 后执行；本轮未把已知 target 红重复放大到 Pi 层。

## 7. 可供 GLM 一次集成的关键文件

通用 IR：

- `adapters/compile-observation-command.mjs`
- `oracle/project-static-ir.mjs`
- `contract/expected-static-ir.json`
- `contract/retired/expected-parse-observations.json`
- `tests/api-conformance.test.mjs`

动态义务：

- `contract/static-dynamic-obligation-map.json`
- `tests/target-language.test.mjs`
- `fixtures/runtime/recursive-main.md`
- `fixtures/expected-parse/compaction-classifier.md`
- `fixtures/programs/compaction-classifier.mjs`

Compile negatives：

- `fixtures/expected-reject/internal-unknown-case-target.md`
- `fixtures/expected-reject/segment-unknown-case-target.md`
- `tests/target-errors.test.mjs`

Cache rework：

- `tests/target-cache-rework.test.mjs`
- `tests/target-cache.test.mjs`
- `adapters/target-cache-operation.mjs`
- `support/run-target-cache-operation.mjs`
- `contract/cache-target-cases.json`

入口/说明：

- `package.json`
- `README.md`
- `test-delivery.533e8818.md`

## 8. 待 parent/产品 writer

- 产品 writer 修复 `match compaction judge` 当前 subject 传递/分类，使 explicit marker 进入 `CLASSIFIED`。
- parent 在产品改动稳定后亲跑上述三条命令；不能把本报告当验收替代。
- direct target 全绿后再按 README 命令运行真实 Pi duality，并亲读 captures/session/requestReplay artifacts。
- 产品 source 在本测试期间曾并发更新；最终集成必须以 parent 的稳定 revision 重跑为准。
