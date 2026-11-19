# f4 两项收尾修报告（8521b724）

详情 `f4-checker-timing-fix.md`。要点：

**phase（项 1）**：断点＝冻结 `_compile` 把真实 `package["phase"]` 只落 meta 不落 record。修复＝本域 `PilotWorkerBook._compile` 拷入 record＋checker 缺 phase 硬错。全路径负测（真实 controller 驱动真实任务包→保存→checker）：跨 phase 同目标过、同 phase 真重复红、缺 phase 硬错、回放不重计。

**计时（项 2）**：probe/service 观测面 f4 本来全通（7×`cca_gate.py batch` 提交子进程带 rpc request_id＋env agent；service.log 27 条 `request_end` method=gate 带 duration/lock_hold/lock_wait）——缺失纯因我的 matcher 只认 `cca_state finish --task-id`。修复＝认 gate 形态（argv 身份或 agent=FSM_AGENT_ID 匹配 worker actor）＋probe 全量 argv。**真实 f4 数据副本验证**：7/7 行 finish_processes/service_ends 非空、request_id 逐条一致、rpc_client/service_wall/CPU 各 7 条全正、双 missing_count=0。计时入口仍挂真实生成命令，guard 顺序未动；CPU/wall 域分列、残差不叫 IO、ID 配对不按行序。

`tests/test_f4_rework.py` 两项＋`run_all` **十二组 exit 0**。SHA256 前 16：`attempt_associate` e71d8658d5a39192 · `worker_wait` fed6f01149619a7a · `pilot_checks` fa41dcd1f6a32c77 · `case_body` 0d7dde28847c12d7 · `sitecustomize` 46620a721b2dc651 · `test_f4_rework` 8338979662e5fe66。

未跑边界：不自动 f5/entries（a688 唯一调度，f5 fresh 短 OUT 同 fullset，绿后才 entries）；原件/输入记录未动；self-analysis 未动。
