# 148 pilot 收尾契约报告（d9107187；补 bfa3091e 收尾四项）

本轮只做启动/收尾契约最小修复＋真实 main() 负测；无新实验、无完整 OC pilot、无产品/权限改动。域：`.pi/research/gate-latency-mock-148/`。

## 四项修复（均真实 main()/真实入口验证）

1. **启动期源身份**：新增 `pilot/source_verify.py`＋`--source-manifest`。声明面重建为冻结 scripts 全部 Python 模块（`frozen-source-manifest.json` 现 **236 文件**逐 SHA，含 scope 声明"不含 tests/third_party/skills，非全仓"——此前 26 文件只是旧观测依赖面，已如实升级标注）。`run_pilot.main` 启动顺序：freshOUT→home→manifest 逐一核对→binaries→**之后才建 OUT**；源不符 exit 2 零副作用（拒绝报文带 mismatch 文件与双方 SHA 前 16 位）。N/C 同源保证由此前置成立（两次 argv 启动期核同一 manifest），不再只靠运行后 hash。唯一核验点在 main；`case_body` 只消费不重复核。
2. **收尾契约**：`write_timing`/manifest 采集各自独立 try；任何已建 OUT 必得 `pilot-summary.json`；采集/关联失败入 `collection_errors`（独立计、不可绿、不抹原 case 失败，`case_status` 与 `problems` 分列）。真实清理仍在 case_body owned（lane 出生进程＋marker 核实服务）。
3. **退出码统一**：真实现 **3=外部 binary 缺失**（报缺失清单，不建 OUT）；2=argv/freshOUT/源 manifest 不符；1=断言/冻结/采集失败；0=全绿＋采集无错。job/spec 同步。
4. **真实 main() 负测**（`tests/test_run_pilot_negative.py`，未启完整 OC）：未知 flag→SystemExit 2；freshOUT 冲突 exit 2 且目录零改动；篡改/缺失 manifest→exit 2 不建 OUT；`MOCK_LLM_SERVER` 指空→exit 3 不建 OUT；注入关联器异常→exit 1、`case_status=ok` 但 `status=failed`、`collection_errors` 在；case 失败＋采集失败并存互不抹；真实 manifest 对真实 home 核验干净。

## 最终测试

`python3 tests/run_all.py` → **exit 0**，七组（原六组＋负测组）全绿：graph_determinism / bridge_plan / worker_wait_overlap（5.4s 真实 controller HTTP 双等待重叠）/ associate_negative / cli_finish_receipt（真实 finish 回执消费）/ entries_bridge_cli（真实 init(entries)+桥前后派发/接受全链）/ run_pilot_negative。全部文件 py_compile 通过、≤200 非空非注释 LOC。另修复 case_body.py:49 早前编辑造成的两行合并语法错（此前六组测试不导入该文件故未暴露）。

## a688 可调度 job（唯一调度 owner＝a688 图 owner；协调者只收抄送）

单次 scriptTask 按序列执行两条 argv（前者未终态不启后者，防双启；均为 freshOUT，存在即 2 零副作用）：

```
python3 .pi/research/gate-latency-mock-148/pilot/run_pilot.py --home /Users/ssyram/workspace/work-fv/c-code-verify/.local/analysis-decouple/.local/cca-e2e-99-glm-20261113-bdeb9cb4 --out <freshOUT1> --mode fullset --seed 1 --workers 2 --graph-n 10 --deadline-s 900
python3 .pi/research/gate-latency-mock-148/pilot/run_pilot.py --home <同上> --out <freshOUT2> --mode entries  --seed 1 --workers 2 --graph-n 10 --deadline-s 900
```

全规格：`pilot-job-spec.json`（前提/预算 max_new_nodes 2·max_new_facts 4·requests=tasks*40+400/首败冻结+abort+静止确认/清理 OC→Mock→自有服务→FSM/终态 pilot-summary.json·final-state.json·manifest.json·attempt-timing.jsonl/退出码 0-3）。**background_load 已注明**：同机协调者授权自分析 tmux cca-self-20261116（OC pid 54168、privateFSM /private/tmp/cca-self-261116/fsm、944/SunFlash para4batch16，未持 performance.lock）不停不连；pilot 输出需带 background_load；性能锁≠机器无其他负载。

## 未运行边界（不变，如实）

完整 OC lane 双 pilot 未运行（a688 调度）：lane 内 FSM B_EXIT 触发的真实生成命令形状、probe 在 OC bash 子进程落盘、request_end 覆盖率、2 路真实并发区间仍待 pilot 实证。旧 E2v3 观测维持 compile-only；旧 2400 gate 分项维持 null；a688 旧 FSM 2400/2400 与 reserve 219 关联按原层级不替 gate 归因、不重跑。
