# 已有分项可用性表（旧 E2v3 原件，只读盘点）

范围：`.pi/research/cca-e2e99-final-v3/`（证据原件）与冻结实现 `.local/cca-e2e-99-glm-20261113-bdeb9cb4/`（源码 SHA 见各 run 的 `source-hashes.json`，driver 版本 `cca_e2e99_v3/1`）。本表回答 plan-148 第 1 步：旧产物里哪些 CPU/wall/排队/通信/提交分项可恢复、用什么关联键与时钟、缺值一律为 null（不填 0）、各数字的层次适用域。本目录 `evidence/` 内为只读副本，原件未改动。

## 总判定

1303/2916 ms 的 gate RTT 数字本身可复核（分布、命令身份、退出码、字节数、accepted 判定、committed operation id 均在），但其**服务端排队/持锁/子进程/CPU 分项在旧原件中不可恢复**：服务 metrics 只存在于常驻服务进程内存的环形缓冲（`deque(maxlen=2000)`，见 `cca_runtime/resident_authority.py`），run 结束即随进程消失；`CCA_DEBUG` 当时未开启（各 run `ws/_cca_analysis/service.log` 仅 1 行启动行）；`attach_service_stats` 只按 `(command, operation)` 对 CLI 记录回填，gate RPC 在 wire 上 method=`"gate"`、无 command/operation，即便当时 dump 也无法按该键关联 gate。结论：gate 分项需要新隔离采样（同冻结版本），见本域 `tools/`。

## 逐面可用性

| 计时面 | 旧件可恢复 | 来源与关联键 | 时钟域 | 缺值语义 / 适用域 |
|---|---|---|---|---|
| gate 完整 RTT | ✅ | `timing/ops.jsonl` 与每 run `ops/ops.jsonl` 的 `rtt_ns`（GateRunner `subprocess.run` 前→返回，stdout/stderr 已读回）；父侧 JSON 解析在其后，不在 RTT 内 | `py_mono_perf`（跨进程单调） | 原样保留；仅适用于"真实生成门禁子进程+resident SQLite+瞬时协议 FSM"层，不是实际 OC 完整链 |
| gate 命令身份/退出/字节/accepted | ✅ | 同上：`command=gate-batch`、`response_code`、`response_bytes`、`accepted`、`committed_gate_op`（`gate-<task>-1`，由 `gate_operation_rows` 从私有 DB 读出） | — | 每 gate 行一票 |
| gate per-op 时间窗 | ✅ | `actual_start_ns`/`full_response_ns` | `py_mono_perf` | 可与同域其它窗口求交叠（旧 summary 已有 reserve↔gate 重叠段） |
| gate 服务端 wall/排队(lock_wait)/持锁(lock_hold) | ❌ | 环形缓冲未持久化；`ops.jsonl` 中 gate 行 `service_elapsed_ns/lock_wait_ns/lock_held_ns` 全为 null | — | null 即缺测，非 0 |
| gate 子进程启动/初始化/CPU | ❌ | 无子进程内观测；RUSAGE_CHILDREN 差值在并发下不可归属（plan 禁止），旧件亦未记 | — | 同上 |
| gate FSM 调用（服务端墙钟） | ✅（服务端侧） | `fsm/calls.jsonl`：每调用 `duration_ns`+`start_perf_ns`+`end_perf_ns`+`method/path/body`；committed_var 以 path 内 `session_id&agent_id&key` 关联（gate 子进程为 `bw-N`+`task_cwd`） | `py_mono_perf` + `time.monotonic_ns`，与 runner 同域 | 这是沙盒 FSM 服务端处理墙钟，非客户端 UDS 往返全壁；老 B16 seed1 run 共 671 条 |
| 服务对 FSM 的 host 观察（dispatch_register 等） | ✅（服务端侧） | 同上 `calls.jsonl`（POST 类）+ reserve 富 phases 中的 `caller_host_dispatch_register` | 同上 | 只覆盖沙盒应答侧 |
| CLI reserve 服务端分项 | ✅ | `events/requests.csv`（182 行 CLI：22 reserve + 160 get-task-context）`service_elapsed_ns/lock_wait_ns/lock_held_ns/host_wait_ns`；`attach_service_stats` 在 case 末按 `(command, operation)` 一次性回填后由 `write_requests` 落盘 | 服务端 `time.perf_counter`（秒→ns 换算） | ring 覆盖则全量；`service_metrics_missing` 计数在 result.json quality |
| CLI reserve 服务端子阶段 | ✅（reserve 22 条富 phases） | `payloads/phases-req-*`（span_ref 指向）：`commit_apply_s/commit_detect_s/package_*_s/live_*_init_s/live_ready_calls/components/artifact_hash_s/pretty_python_s/response_encode_s` 等 | 服务端 perf_counter 秒 | get-task-context 的 phases 仅 `response_encode_s/response_bytes`（该路径只计这两项），属正常薄观测而非缺测 |
| gate 的存储/提交边界 | ❌ | 服务端执行 `execute_batch`（finish_manifest/finish_task/publish_task/tx.commit）发生在常驻服务进程内，旧件无该层记录 | — | — |
| 服务进程 CPU/RSS | 部分 | end-of-case metrics 的 `cpu_s`（瞬时 process_time）与 `peak_rss_bytes_macos` 经 quality 落入 `result.json`；只有聚合计数，无 per-request CPU | — | 不可分摊到单个 gate |
| CPU（任何 per-request） | ❌ | 旧件无 | — | 不把 wall−CPU 当 IO 证据（plan） |
| 服务排队（CLI）| ✅ | `requests.csv` `lock_wait_ns`（服务开始等锁→取得） | 服务端 | 适用于 reserve/context，不适用于 gate |

## 层次适用域提醒（同源原则）

- 上表全部数字属于"脚本端到端"层（真实生成门禁子进程＋私有 resident/SQLite＋瞬时协议 FSM 沙盒，模型与 FSM 外部应答合成）。不可用于解释"实际 OC＋Mock LLM"层或核心计算层的数字，反之亦然。
- 旧 B16/B32（640/1280 obligations、batch4、160/320 gates×5 seeds）的 RTT 分布已在 `evidence/old-b16b32-stats.json` 备份；本轮新矩阵必须重新整组同源采样，不得用新源数字补写旧源行。
