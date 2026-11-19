# 148 pilot 准备就绪报告（gate-latency-mock-148 / 748ecb70 收尾）

依据：random-graph-full-fsm-design-150 + 裁决 1794801537037439000 + 委托 1794801949224150000 + steering 1794802166057713000（N/C 独立，勿复用旧 workers*factor*batch 公式）。写域仅本目录；冻结源 `.local/cca-e2e-99-glm-20261113-bdeb9cb4/`（analysis-decouple 下）只读 sys.path 复用，原件未动；未改生产逻辑/权限/OCFSM/共享 daemon/旧 DB/旧 EV；无真实 provider API；无 commit。

## 测试（实际执行，exit 码为真）

`python3 tests/run_all.py` → **exit 0**，六组全绿：

| 组 | exit | 覆盖层 |
|---|---|---|
| test_graph_determinism.py | 0 | 同 (mode,seed,N) 异 workers 同初图 sha/义务/逐标签 sleep+delta 抽样；旧公式不复用；attempt 重抽/同 attempt 重放同值；预算裁剪记账 |
| test_bridge_plan.py | 0 | 桥确定性恰好一次、到达序无关、预算不足显式 refused 不静默、非 normal/非 analysis 不触发 |
| test_worker_wait_overlap.py | 0（5.4s） | **真实 controller HTTP /decide**：两 worker 会话 0.5–3s 等待实测重叠（不被决策锁串行）、planned∈[0.5,3]s、同指纹传输重放不重睡、新会话同任务=新 attempt 再等、剧本无 bash sleep 步、首写稿步前等待 |
| test_associate_negative.py | 0 | 关联器乱序/重复 request_end 全序列保留/缺 probe→null+计数（非 0）/无关 ID 不串/时钟域不混算、无 IO 命名 |
| test_cli_finish_receipt.py | 0 | **真实生成提交命令**：真 init→reserve→真实任务包→最小稿→真 finish 回执 accepted 逐目标消费；任务完成不依赖 --close-fsm（与 session 退出区分）；flags 冲突（add_entries+entries 替换互斥）与未知任务首错原样上浮 |
| test_entries_bridge_cli.py | 0（3.0s） | **entries 桥前后义务真实 CLI 依据**：真 init(scope.entries) 落权威→桥前 reserve 真实任务包目标全不含不可达侧→指定闭包任务经真实 finish findings 通道（含真实门禁要求的 self_check[caller]）提交桥边→桥后 reserve 实际派发原不可达目标→真实 finish 接受→快照接受集含桥 callee、无凭空接受 |

## 两个唯一启动命令（父级 scheduled_wakeup 一次性执行；本轮未运行）

```
python3 .pi/research/gate-latency-mock-148/pilot/run_pilot.py --home <FROZEN> --out <OUT1> --mode fullset --seed 1 --workers 2 --graph-n 10
python3 .pi/research/gate-latency-mock-148/pilot/run_pilot.py --home <FROZEN> --out <OUT2> --mode entries  --seed 1 --workers 2 --graph-n 10
```
`<FROZEN>`＝`/Users/ssyram/workspace/work-fv/c-code-verify/.local/analysis-decouple/.local/cca-e2e-99-glm-20261113-bdeb9cb4`。规格全档：`pilot-job-spec.json`（argv/前提/预算/首败/清理/终态 JSON 路径/退出码 0-3）。预算：deadline 900s、max_new_nodes 2、max_new_facts 4、requests=tasks*40+400；freshOUT 存在即退出 2；首异常冻结→abort+静止确认→停本 lane 出生进程与 marker 核实自有服务（OC→Mock→service→FSM）→pilot-summary.json/final-state.json/manifest.json/attempt-timing.jsonl。冻结源逐文件 SHA＋binary 身份：`frozen-source-manifest.json`（26 文件）；外部 binary 现机全可得（opencode/mcp-server-fsm/mock-llm-server/fsm-plugin，run_pilot 启动时再核实）。

## 实体交付（用户仓新域 .pi/research/gate-latency-mock-148/）

`pilot/`：graph_spec（N/C 独立图+entries/桥）、worker_wait（PilotDeltaBook 桥+attempt 键睡眠、PilotWorkerBook 去 bash-sleep 改 hold 延迟）、machine（PilotMachine：hold 锁外等待+entries 模式 Main 真 init 带 --scope-file）、probe_env（lane 注入 probe PYTHONPATH+CCA_DEBUG）、node_identity（真实 init 出 name→id 权威表，跨 workspace 相对 id 已实测）、case_body（lane 组装/观察/停止/落盘）、pilot_checks（终局/桥前后/不重开/重叠断言，全用真实回执）、attempt_associate（逐次计时 ID 配对，缺项 null）、service_stop、run_pilot（CLI 入口）、job_spec；`probe/sitecustomize.py`（argv 全量+decide 通道）；`tests/`×6+run_all；`pilot-job-spec.json`、`frozen-source-manifest.json`。全部 py_compile 通过、每文件≤200 非空非注释 LOC、无 utils 桶。

## 未运行边界（如实）

- 完整 OC lane 双 pilot 未运行（本轮边界；a688 调度）：lane 内 FSM B_EXIT 转移触发的真实生成提交命令形状、probe 在 OC bash 子进程环境的实际落盘、service.log request_end 覆盖率、workers 2 路真实并发区间——这些只能 pilot 证，不用单测绿冒 fullchain。
- 旧 E2v3 观测（instrumented_gate/latency_scenario/stage_associate/run_case）维持 compile-only 未运行，不作功能依据；旧 2400 gate 分项缺值维持 null。
- 校准信息已知悉：a688 恢复旧 FSM 两 GET var/committed 2400/2400 与 Main reserve 219 条关联（old-fsm-processing-coverage-148 / old-cli-service-components-148.json），按原层级保留，不替 gate 归因、不重跑旧数据。

## 卡点

无硬阻断。唯一待办＝由 a688 调度上述两条 argv；若 lane 首跑暴露 FSM 转移/生成命令形状与 PRODUCT_TAIL 预期不符，按 run_pilot 退出码 1 的 pilot-summary.json 首错回传即可。
