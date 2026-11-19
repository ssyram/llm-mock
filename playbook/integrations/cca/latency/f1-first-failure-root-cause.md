# f1（fullset 首轮）首败根因结论 — 新增文件，原件未动

原件：控制 `.pi/r/148ctl-f1/process.json`、OUT `.pi/r/f1`（267 输入无漂移、6.389s exit 1，均保持原样，未改未删）。本文件只新增结论；未补造任何原时刻未记录的状态。

## 根因链（逐跳证据）

1. **根因层＝我的 lane 适配挂载命令，不是产品/Mock 框架**：mock-with-pi 服务器对 mount 脚本以 `sh -c <command>`、继承 env、cwd=脚本目录执行（`src/registry/execute_script.rs`）；`add <file>` 经 `resolve_command` 把文件路径原样作为 command（`src/registry/mod.rs:32`）。冻结件 `scripts/cca_bench/mock_reply.py` 权限 `-rw-r--r--`（无执行位，冻结原件不可改）→ `sh -c /abs/mock_reply.py` → **`sh: Permission denied，exit 126`**（本机复现，非推断）。
2. 服务器 `execute_script` 收非零退出 → 500 `script_failed` → OC 将该模型请求置 retry（f1 中首个模型请求为 06:24:32Z 的 title 请求，`opencode.log` 有 stream 开始无完成；OC DB 中该会话仅有 user part，无任何 assistant part/error part）。
3. 我的 `_watch` 按协议在 ledger 记 `client_retry_observed` 冻结（mock-ledger.jsonl 首行，f1 里**最早的真实首错**）。
4. **掩错缺陷（已修）**：冻结后 body 继续走 `lane_identity_map`，此时 `callgraph.db` 尚不存在（init 从未发生）→ `sqlite3.OperationalError: unable to open database file` 成了 outcome 唯一 startup_error——第二错误盖住了第 3 步首错。resident 实际从未启动（无 service marker/probe 无 cca_state 进程），f1 的 SQLite 报错只是"库文件不存在"，**不能**当产品 SQL/业务缺陷结论；无 gate/计时样本，不作任何性能归因。
5. probe 旁证：probe 目录仅 setup(55610) 与 entry(55631) 两个进程戳——reply 子进程从未启动过，排除 probe 注入与 controller 不可达为共因（controller 在本机真实冷启动测试中可达且正确回包）。

## 最小修复（全在我的适配层；产品/权限/OCFSM/冻结源/原件零改动）

- **挂载命令**（case_body.py `reply_mount_command`）：`sys.executable + " " + 冻结脚本绝对路径`——显式解释器，不依赖执行位与 PATH；仍经原 `Lane.start_mock` 真实 add 流程与 `resolve_command` 规则（path token 仍被规范化）。
- **缺 DB 不掩首错**（node_identity.py）：lane `callgraph.db` 不存在 → 返回 `{}`（identity 分歧成为 problem、机器 fault 得以进入 evaluate 的 problems），不再抛 OperationalError 抢占首错。
- **cleanup.json 持久化**（case_body.py `dump_failure`+`_write_cleanup` mkdir）：异常路径真实落盘 `primary_error`＋traceback 尾段（`error.__traceback__`，except 外也真实）＋`first_machine_fault`＋`run_protected` 的实际 stop 结果/`cleanup_errors`/`unconfirmed`；不再写 `{cleanup:null,note}` 占位。
- **summary 引用**（run_pilot.py）：`traceback_tail` 入 summary、`first_error_detail` 指向 `run/cleanup.json`；快照读失败与采集错误单列不互相覆盖。

## 直接测试（真实入口，非手写等价）

`tests/test_f1_rework.py` 五项全绿（含于 run_all 九组 exit 0）：
- `sh -c` 裸路径＋原 mount 形态（继承 env/cwd/脚本目录）→ Permission denied 复现根因；
- 修复命令＋真实 controller（真实 PilotMachine/HTTP /decide）＋脱敏 title payload 冷启动 → 合法 AssistantMessage（`bench mock run`/stop），且 probe 随继承 env 落盘（排除 probe 共因）；
- 缺 DB → `{}` 不抛；`dump_failure` 真实持久化 cleanup/unconfirmed/首 fault/traceback；run_pilot 真实 main 携带 traceback_tail 与 first_error_detail 引用。

## 边界

本轮未重跑 fullset/未跑 entries（a688 调度：修复后 fresh 短 OUT 同一 fullset 一次，首败停、成功才 entries）；f1 的 owned 3 PID 由 a688 只读确认 absent，我不以事后 ps 充当原清理回执。
