# f4 两项收尾修（新增文件；f1–f4 原件与控制稿未动）

## 项 1：worker-records 真实 phase（生产者落盘＋硬错）

- **断点**：冻结 `WorkerBook._compile` 把真实任务包 `package["phase"]` 落在 `state.meta`，但 record 从未携带——此前 checker 改成按 `(phase,target)` 而 producer 没跟（返工 #2 的补完），f4 全部 7 条 record `phase=null`，判重只报 4/10 且全是跨 phase 误报。
- **修复**：`PilotWorkerBook._compile`（本域子类）把 `state.meta["phase"]`（真实任务包来源）拷入 `record["phase"]`；`pilot_checks._dispatch_checks` 对缺 phase 记录直接 `record_missing_phase` 硬错（不默认、不按 label 猜）。
- **全路径负测**（真实 controller 驱动真实任务包→保存 JSON→checker，非手造字典）：跨 phase 同目标（w1 analysis tA／w2 eqclass tA）**通过**；同一真实 analysis 记录复制新 label（同 phase 真重复）**红**；删除 phase 键**硬错**；同 task 回放（同 record 两份）**不重计**。

## 项 2：计时关联 7/7 缺失（纯匹配器缺陷，观测面本来就通）

- **证据**：f4 probe 目录里 7 个 worker 提交子进程**全部在**——形状为 `cca_gate.py batch`（FSM 守卫；argv 无 `--task-id/--agent`，env `FSM_AGENT_ID`＝worker 会话 id；各含 2 fsm span＋1 rpc span 带 wire request_id）；Main 侧 `analysis-functions/analysis-final/eqclass-final/reserve×12/init/complete` 也全被 probe。`service.log` 有 **27 条 `request_end`**（`method=gate` 带 `duration/lock_hold/lock_wait`+`request_id`）——CCA_DEBUG 经 lane env→bash→gate→常驻服务全链继承有效。两层 missing 全因我的 `load_probes` 只认 `cca_state.py finish --task-id` argv 形态。
- **修复（本域）**：`_argv_fields/load_probes` 认两类提交子进程——`cca_state.py finish`（argv flag 身份）与 `cca_gate.py` worker 模式（`batch` 等；env agent＝worker actor 匹配，task_id=None 不猜）；probe 改记**全量 argv**（含脚本名，旧 args-only 形状兼容）；`attempt_rows` 按 (task_id,agent) 精确或 agent-only 匹配，进程序列按 entry 时间排序全保留；`max_finish_exit_ns` 增 agents 匹配（entries 桥上界）。CPU（进程内差值）与 wall（unix）域分列不变，残差不叫 IO 不变，ID 配对不按行序不变。
- **真实数据验证（不手造 json）**：f4 真实 run 副本（probe/service.log/worker-records 原样 copy，原件只读）经修复后关联：**7/7 行 `finish_processes` 非空**（mode=batch、CPU 非空）、rpc request_id 与 `service_ends` 逐条接通（duration/lock_wait/lock_hold 非空、method=gate、request_id 一致）、`probe_missing_count=0、service_debug_missing_count=0`、`finish_rpc_client/finish_service_wall/finish_cpu` 各 7 条全正。计时入口仍挂真实生成命令（gate/finish），guard 顺序未替换。

## 测试与 SHA

`tests/test_f4_rework.py` 两项＋`tests/run_all.py` **十二组 exit 0**；全 py_compile；每文件≤200 非空非注释 LOC。SHA256 前 16：`attempt_associate.py` e71d8658d5a39192 · `worker_wait.py` fed6f01149619a7a · `pilot_checks.py` fa41dcd1f6a32c77 · `case_body.py` 0d7dde28847c12d7 · `probe/sitecustomize.py` 46620a721b2dc651 · `test_f4_rework.py` 8338979662e5fe66。

## 未跑边界

不自动 f5/entries（a688 唯一调度：fresh 短 OUT 同 fullset 单次，绿后才 entries）；f4 的 attempt-timing 重关联可由 f5 新 run 直接产出全量分项；sandbox fixture 计时不冒充 OC 层已证——OC 层由 f5 实跑落盘。
