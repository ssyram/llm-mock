# implementation-report — 并发门禁耗时诊断基础设施（gate-latency-mock-148）

## 运行依据与经过

- 委托来源：a688 经 parent（01a1d3f3）转交，权威规格 `.pi/research/cca-98-99-dispatch/gate-latency-diagnostic-plan-148.md`，信箱归档 `.pi/01a1d3f3-c0fd-7416-9e8a-2748d5c6b010/received/1794795918667596000.md`。
- 本轮中途两次 steering（`received/1794797018363640000.md`、`received/1794797476979435000.md`）：用户目标改为**先共同讨论"真OC+真FSM+每subagent随机0.5–3s延迟"全链剧本设计**，不启动新正式采样/nativeEV、不按旧局部门禁矩阵开长测、不再完善旧观测实现。本报告如实区分：已完成并核实的只读盘点、已写未运行的停驻代码、已交付的设计结论。

## 交付一：旧件分项可用性表（完成，只读）

`availability-old-artifacts.md`（本域）。核心结论：
- 1303/2916 ms 的 gate RTT 数字可复核（分布/命令身份/退出码/字节/accepted/committed op id 均在 `timing/ops.jsonl` 与每 run `ops/ops.jsonl`，时钟 `py_mono_perf`），但 **gate 服务端排队/持锁/子进程/CPU 分项不可恢复**：服务 metrics 只在常驻进程内存 `deque(maxlen=2000)`（`cca_runtime/resident_authority.py`）随进程消失；`CCA_DEBUG` 当时未开（各 run `service.log` 仅 1 行启动行）；gate RPC wire 上 method="gate" 无 command/operation，`attach_service_stats` 的键关联不到 gate。
- 可恢复面：CLI reserve 22 条/case 的服务端 wall/lock_wait/lock_hold/host_wait + 富 phases（`events/requests.csv` + `payloads/phases-req-*`：commit_apply/commit_detect/package_*/live_*_init/caller_host_dispatch_register 等）；FSM 沙盒服务端每调用墙钟（`fsm/calls.jsonl`，path 内 session_id+agent_id 关联）。
- 旧证据只读副本入 `evidence/`（B16 seed1 run 的 ops/requests/calls + B16B32 合并 timing 与 stats），原件未动。

## 交付二：门禁分项观测基础设施（已写、未运行、停驻）

冻结实现 `.local/cca-e2e-99-glm-20261113-bdeb9cb4/` 只读复用（sys.path 引入，不改任何冻结源码）。代码全部 `py_compile` 通过、每文件 ≤200 非空非注释 LOC：
- `probe/sitecustomize.py`（64 行）：gate 子进程内探针——解释器 entry/exit 戳、自身 RUSAGE CPU、http.client 双向 span（服务 RPC 提取 wire request_id；FSM UDS 同为 http.client 子类可 hook）。经 PYTHONPATH 注入，纯观测。
- `tools/instrumented_gate.py`（29 行）：GateRunner 观测子类，仅向子进程 env 加 `CCA_DEBUG=1`+probe PYTHONPATH；RTT 边界与 verbatim 生成命令不动。`CCA_DEBUG` 经 RPC body `debug=true` 逐请求开启服务端 `request_end`（带 request_id/duration/lock_hold/lock_wait，`service_http.py` REQUEST_ID 自 wire）——gate 服务端分项的关联键由此解决，无需改源码。
- `tools/latency_scenario.py`（158 行）：scenario-b 形状的仪器化场景（并发×图规模×背景环参数化；保留原断言集：accepted==obligations、无重复派发、终局 witness 排空、committed op 身份、背景不被派发）。
- `tools/stage_associate.py`（162 行）：probe spans + service.log + ring dump + calls.jsonl → 每 gate 分项表（spawn→entry / child init / FSM client / 服务RPC client / 服务 wall / lock_wait / lock_held / host / exit tail / child CPU / child local / 通信残差；缺测=null 计数，不填 0；重叠面并列不求和）。
- `tools/manifest_build.py`（47）/ `tools/run_case.py`（85）：fresh-OUT 单 case 入口、镜像去密（service.json/auth.token 不入证据）、冻结 SHA+binary 绝对路径/版本 manifest。
- **状态：未运行任何 run（含无争用极小 fixture 功能测试与负测），按 steering 停驻。** 使用前需先补 `negative_checks.py` 并在极小 fixture 上验证探针/关联链。

## 交付三：设计阶段结论（已交 parent，设计非实测）

两轮 contact_supervisor + 一轮三点结论：
1. **0.5–3s wait 真实位置**：抽样 `suites/mock_delta.py:31 DeltaBook.sleep_seconds`＝`Random(f"{seed}:sleep:{logical_label}").uniform(0.5,3.0)`（logical_label=phase:kind:cycle:sha256(sorted targets)，每 task 一次、确定性）；执行＝`scenarios/worker_scripts.py _sleep_step()` 为 OC agent 真实 bash 工具 `sleep {s}; echo rc=$?`——非 controller/Mock 锁内 sleep、不在主线程串行（`mock_protocol.py:45-47` decide 仅短临界区计算）；记录 `mock_worker.py:115-139`（planned/start/`script_start_epoch_ns`）。
2. **决定性新发现——现行权限不允许该 bash sleep**：`skills/analyze-batch.yaml:19-21` bash 白名单命令正则不含 `sleep` 且参数禁 `;&|<>$()`；白名单内等价真 child sleep＝写 `fn-*.md`（Write 白名单 170-176 行允许）内含 `time.sleep` 后 `python3 .../fn-sleep.md`（yaml 171-173 行注释明示 py-in-md 为既有模式），零权限改动。
3. **工具同步性/补位形态**：sleep 步 `expect r"rc=0"` 匹配工具结果文本＝OC 工具等 child 结束；Main＝`_reserve_rule`(free_slots>0 才 reserve)+`_wait_rule`(active_workers>0 只等真实返回)（`main_playbook.py:44-52`+NO_PROGRESS_RULES）＝受 para 上限的异步持续 refill，非满发波次；派发一次性纪律 `DeliveryOnce`/prompt_async（`native_lane.py:109-118`）。
4. **attempt 语义**：生产无数值 attempt 字段，仅 `launch.status` 转移（`launch_records.py:5-6`）；按 a688 已定规则：真实新 worker/新 claim 重执行=新 attempt，adapter ledger 键=(task_id, phase, 真实 spawn/claim 执行 id)，sleep 一次态存测试 adapter；同会话 HTTP 重入由 per-session 步骤机 index 前进去重。
5. 真分歧已收敛：不换提交入口（保现行 finish/生成 guard 顺序只观测）；动态变更沿用 DeltaBook worker findings/extern/type_mismatch 路径；FSM 面 native lane 计 null 不阻全链。

## 缺口与风险

- 全部观测代码**未经任何实际运行验证**（steering 停驻）；关联链的 ring↔debug 行序配对假设（同序 append/emit）需首次小 fixture 实测确认。
- mock-with-pi 二进制自身线程模型未读（另一项目文件未定位）——若延迟挂 reply 脚本层需先补此证据。
- 正式对照矩阵（1/16/32×小/10k/100k×3 seeds、performance.lock、窗口）未开始；图规模与并发贡献**没有任何新源测量数字**，不作归因。
- 旧 1303/2916 ms 的 gate 分项缺口已明示不可恢复；新全链剧本的计时将挂真实提交链（设计已含），sleep 单列、不做 wall−sum。

## 本域文件清单

`availability-old-artifacts.md`；`evidence/`（旧件只读副本）；`probe/sitecustomize.py`；`tools/{instrumented_gate,latency_scenario,stage_associate,manifest_build,run_case}.py`；本报告。未 commit；未改产品/prompt/OCFSM 源码/共享 daemon/历史 DB/两项目目录/旧 EV 包；未发远程模型 API；无 token/密钥入证据。
