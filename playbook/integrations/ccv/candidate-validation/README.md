# candidate-validation：未来修复候选的真实重绑入口

目的：CCV writer（e5da7656）产出新修复 commit 后，父会话用一个 scriptTask 对该候选**真实重跑**
21 随机（7 轴 × seed1 × size8/16/32）、29 慢材料矩阵、N1-d 同图 seed17（Fn16/node19/edge28/SCC1）。
此前 N0/21/29/N1-d 的通过绑定在 `c7f8feab9`；N1-d 发现的 PRWAL/Git 回执 rev1/0 vs rev37/18 缺陷
意味着新代码必须重测，**旧回执一律不复用**。本目录只准备入口与做短测，不启动长测试。

**当前状态：候选 SHA 未定（pending）。父给定完整 SHA 后才可运行；未运行不得声称任何候选已测。**

## 唯一入口（父会话 scriptTask）

```bash
bash playbook/integrations/ccv/candidate-validation/run-acceptance.sh \
  --candidate <父给定的完整SHA> --run-id <唯一run-id>
```

参数只有这两个；`--run-id` 必须唯一（结果目录 `results/<run-id>` 已存在即拒绝）。脚本顺序执行并
逐层记录 rc 到 `results/<run-id>/run-report.json`，任一层失败则总退出码非零；层间不中止（各层独立
计失败）。脚本内无 nohup/sleep/轮询；长跑登记由父会话负责。

各层与来源绑定：

| 层 | 命令内核 | 受测源 | 材料 | 输出 |
|---|---|---|---|---|
| 原生快照 | `ccv-env.sh` `snapshot_ensure`（`CCV_MOCK_CANDIDATE` 覆盖后 `CCV_HEAD`=候选） | 干净候选 clone，无材料改动 | — | `~/.ccv-mock/snap-<SHA>` |
| 21 随机 | `fuzz/run-fuzz-wave.sh --execute --seeds 1 --sizes "8 16 32"` | 原生快照 | 计划即时生成 | `results/<id>/wave/` |
| 29 材料 | `fuzz/run-transfer.py --snapshot <overlay> --production-commit <SHA> --overlay-report …` | overlay（=候选+仅材料差异） | c7 固定 29 份 + 必要被删闭包 | `results/<id>/transfer/` |
| N1-d seed17 | `CCV_N1_OUT=… fuzz/complex-n1/run-n1.sh <id>-n1d 17` | 原生快照（无材料改动） | seed17 生成图 | `results/<id>/n1d/` |
| 绑定汇总 | `collect_binding.py` | 交叉核对全部层 commit | — | `results/<id>/binding.json` |

## 三重身份（不要混淆）

- `production_commit`：受测产品 = 父给定的候选 SHA。21 随机、N1-d、overlay 的全部非材料文件都来自它。
- `material_commit`：29 份慢材料 + 被删必要闭包的字节来源 = `c7f8feab9…`（plan `source_sha256` 锁定）。
- `overlay_commit`：`~/.ccv-mock/overlay-<run-id>` 里候选之上**只含材料恢复**的本机提交。它不是候选
  SHA，也不得被报告成候选 SHA。

`overlay_build.py` 从 CCV 仓干净 clone 候选，恢复且仅恢复：29 份材料 + 真实 import 闭包中**在候选里
已被删除**的 helper。候选保留的当前 helper（即使与 c7 字节不同，如 `_scc_test_runner.py`）一律用候选
版本，冲突（同名不同字节且被材料需要）直接报错拒绝 overlay。恢复集 = `git diff <候选>..<overlay>`
的全集，即逐文件证明没有任何产品文件被换回旧版。材料不写回官方仓，不 fake `__file__`/git HEAD。

**与任务书"已知4个"的实测差异**：以真实 import 为准，被材料需要且候选已删的闭包只有
`_analysis_fixed_contract_fixture.py`、`_analysis_reentry_fixture.py`；`_scc_e2e_host_run.py` 与
`_scc_private_runtime_probe.py` 在 c7 全树无任何代码引用（独立慢脚本，非 29 材料依赖），不予恢复。
报告字段 `closure_files`/`closure_matches_known4`/`known4_unreferenced` 显式记录该差异。

## ccv-env 显式来源选择

`CCV_MOCK_CANDIDATE=<完整SHA>`（环境变量）→ 该次会话 `CCV_HEAD`、`SNAPSHOT_DIR` 重绑到候选，
callgraph 包不再强等 c7 的 `de62775d` pin，而是把实际包 commit 记入导出变量
`CCV_CALLGRAPH_PACKAGE_ACTUAL`。不设该变量时一切保持 c7 旧入口语义（含包 pin 强校验），旧命令
可原样复现。模式参数是来源选择，不是新防御 guard；没有匿名回退，错 SHA 直接失败。

`fuzz/run-transfer.py` 新增（旧默认完全不变）：
- `--production-commit SHA --overlay-report PATH`（必须成对）：candidate-overlay 模式。执行前逐项校验
  overlay 干净、HEAD=报告的 overlay_commit、parent=production、`git diff` 恰等于恢复集、29 材料
  hash=plan pin；每份回执与 summary 记 `binding{mode,production_commit,material_commit,overlay_commit}`。
- `--validate-only`：只做上述绑定校验并打印 binding JSON，不执行任何测试（本目录短测用）。

`fuzz/complex-n1/run-n1.sh` 新增 `CCV_N1_OUT`（可选）：默认仍写 `complex-n1/results/native-lane`；
入口脚本用它在候选 run 下另立新目录，不改旧结果。

## 复用 vs 新跑（入口语义）

- 21 随机、29 材料、N1-d：**全部新跑**，源=候选；旧 21/29/N1 通过（含 b 的 26 绿、a 的 21/21、
  527.9s reentry）不复用、不合并、不改写。旧 `collect_results.py`/旧合并器不动。
- 旧 N1 两函数 smoke、startup probe（`CCV_NATIVE_STARTUP_PROBE`）无独立必要，入口不跑；
  probe 的 exit0 或 L2/启动层**不是**原生通过。
- 官方树快测由父/CCV writer 负责，不混入 Mock。

## 读结果

先读 `results/<run-id>/run-report.json`（各层 rc），再逐层看：
`wave/wave.json` + 每 case `verdict.json`（`source.commit` 必须=候选；events/skipped/required_missing/
budget_exhausted/first_failure）；`transfer/summary.json`（`binding` + 逐文件 exit/tests/skip/budget；
预算耗尽记 exit124 不得记 pass；publish_final_read 仍只做已确认的 60→180 预算适配）；
`n1d/<id>-n1d/`（`analysis-exit.json` 真 SYNTH 出口、`n1-graph-evidence.json` 各时点 Fn16/19/28/SCC1、
owned 进程/PID/birth/socket）；`binding.json`（跨层 commit 交叉核对，发现 c7 污染即 rc1）。

## 短测（本机已跑，均为廉价 wiring 验证，不算任何候选已测）

```bash
python3 candidate-validation/test_overlay_binding.py   # 6 tests, rc=0
python3 candidate-validation/test_entry_wiring.py      # 10 tests, rc=0
```

以已提交 `cb855d477` 为伪候选覆盖：三身份机械核验、diff 恰等于恢复集、29 材料 hash、保留 helper 未被
覆盖、子进程 cold 路径（cwd/sys.path 解析）落在 overlay 且能区分 c7 快照、ccv-env 默认/覆盖两态、
run-transfer legacy 正例 + candidate 正例 + 错 production/dirty/legacy 拒 overlay 反例、
collect_binding 对 c7 旧 commit 的污染反例。工作目录在 `/private/tmp`（避开 x86 prep 的长 TMPDIR）。

## 未运行清单（设计内不在本目录跑）

29 长矩阵、21 wave、N1 全链、官方树快测、任何未来修复候选的实际执行。运行环境约束沿用现行约定：
helper `/Users/ssyram/.local/bin/ccv-clight-inspector` + `CCV_REQUIRE_CLIGHT_HELPER=1`，OPAMROOT 用
x86 `fcil`（`prep/env.sh` 只读 source，其中 `LC_ALL=C`），测试自有 socket 用 `/private/tmp`。

## 已知边界

- 闭包按真实 import 计算；材料若以非 import 方式依赖其它已删文件，会以矩阵真实失败呈现（那是证据，
  不在此预恢复）。`test_analysis_present_count.py`（候选已删但不在 29 计划）不恢复。
- overlay clone 用 `--shared`（对象借用 CCV 仓，只读）；overlay 提交只存在于本机
  `~/.ccv-mock/overlay-<run-id>`，不 push、不写回官方仓。
- 候选必须已提交到 CCV 仓（`.local/MAIN-cca-to-ccv`）；工作树未提交内容与本入口无关，不会被测到。

## 单文件材料重测（stale fixture 前提适配）与显式 sidecar

git-handoff-1e1d8cdb4-a 首轮 29=28绿/1取10秒文件失败：`test_analysis_project_boundaries.py` 的
`test_readonly_store_rejects_writes_and_reads_current_wal` 假设项目库必有 WAL；生产 1e1d8cdb4 合同改为
项目库 journal=delete（Git 交接自包含），独立 service 仍默认 WAL。属材料 fixture 前提陈旧，不改生产。
适配方式（与 publish 预算适配同一机制）：`fuzz/wal_reader_retest.py` 持有锚点/前提守护/替换块，
`transfer_fixture_entry.py` 仅替换该方法块（675B），新 fixture 用生产 `GraphService`+默认
`SQLiteStore` 建独立真 WAL（writer 存活未 checkpoint，init 后再写新逻辑状态），保留全部原语义断言：
WAL 非空、readonly 读到当前 WAL 最新逻辑态（rev2+新增节点，与 writer 快照全等）、readonly 拒写
（OperationalError readonly）、项目工作区快照不变。原文/执行文/逐项理由存于回执 `source.json`
`adaptations` 并同步 `fuzz/transfer-scenarios.json` `adaptations`；overlay 材料/c7 pin 不动。

重测命令（约10秒，环境同 run-n1 约定：外仓 prep/env.sh、恢复实际 HOME、LC_ALL=C、OPAMROOT x86、
helper REQUIRE1、TMP=/private/tmp、私有 FSM bin；--output 必须绝对路径）：

```bash
python3 fuzz/run-transfer.py --snapshot ~/.ccv-mock/overlay-<run-id> \
  --fsm-bin <x86>/oi/bin/mcp-server-fsm --output <绝对新目录> \
  --production-commit <候选SHA> --overlay-report <原run>/overlay-report.json \
  --only test_analysis_project_boundaries.py --jobs 1
```

实测（git-handoff-1e1d8cdb4-a）：8 tests/0 skip/exit0，binding 三重=production 1e1d8cdb4/
material c7/overlay 004cba39；执行文 sha d0b233c6…。合并证据：

```bash
python3 candidate-validation/transfer_retest_sidecar.py \
  --original-summary <run>/transfer/summary.json --retest-summary <retest>/summary.json \
  --file test_analysis_project_boundaries.py --out <run>/transfer-retest-sidecar-b1.json
```

sidecar 保留原28绿逐字引用 + 被换文件 previous_attempt（原败8测）+ 重测行，merged 29文件/171测/0skip
显式可得；原 `run-report.json`（failed=true）与原 summary/receipt 不改写。`collect_binding` 只证源绑定
rc0，不当测试 pass。
