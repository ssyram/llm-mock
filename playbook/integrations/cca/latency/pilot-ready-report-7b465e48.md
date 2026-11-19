# 148 五项合并返工完成（7b465e48；对 a688 1794807656290611000 逐项）

同 owner 同写域一次修完；无完整 OC pilot、无正式矩阵、未动旧 SUT/产品/权限/原件。

## 逐项修复（全部有真实负测，非"代码已修"）

1. **生命周期**（case_body.py）：新增 `run_protected`——start_fsm/deploy/start_oc/create_root/controller/deliver/watch/read_final 全部受护；任何阶段异常先 `scene_preserve`（只读快照）保现场，再统一 finally 停 owned 链（`mock_stop.stop_processes`：出生身份复核，OC→Mock→marker+ps 核实自有服务→FSM；不按名/组 kill 他人）；cleanup 错误独立进 `cleanup_errors`/`unconfirmed`，并附在异常对象 `.cleanup` 上，**不掩首错**。负测：真实 Lane＋真实 sleep 子进程＋真实 stop 链——首错上抛/进程确停/零 cleanup 错；scene 与 stop 双炸只进 cleanup_errors。
2. **判重**（pilot_checks.py）：`_target_facts` 按 `(phase,target)`；重复项构造成**列表**再截断（dict[:4] TypeError 修复）。负测：A/E 同目标两 task 通过；同 phase 异 label 同目标红；异常分支返回问题列表不抛错。
3. **桥边界**：不再用 terminal 代 commit。窗口＝`桥 worker submit_start_ns`（pre-commit 下界）→ `桥任务真实 finish 子进程退出 unix_ns`（probe 证据，post-commit 上界；`attempt_associate.max_finish_exit_ns`）。commit 前派 U＝红；(下界,上界]＝`bridge_boundary_indeterminate` 未证；上界后合法通过；缺 probe＝`bridge_boundary_unproven` 红；`fired` 后无上界后派发＝红；图生效以最终权威闭包含桥 callee 为证（`bridge_edge_not_effective`）。负测四象限全过（commit 前 500 红 / exit 3000 后 4000 过 / 2000 未证 / 无证据红）。
4. **两 phase 逐对象义务**：`_final_obligations` 按最终权威快照动态算（entry 闭包内 active function；fullset=全部 active；extern 不入）。Analysis 与 EqClass 分别 `accepted ⊇ obligations`，final 记录存在不替代逐对象。负测：A 缺 n2/d3 红（d3 不在初始 spec 也核）；E 缺对象即使 E_final 在也红；补齐后过；extern 不误加。
5. **计时完整性**：`run_pilot` ok case 缺 `worker-records.json`＝collection error 不可绿（负测：stub ok 不落文件→exit 1、`case_status=ok`+`status=failed`）。每个 attempt 必有 wait(planned/start/end/mono)/submit_start/terminal_ns+accepted（缺＝`attempt_incomplete`，负测过）；planned∈[0.5,3]s（0.4 红）；实际持续时长用**单调时钟**（machine.hold 新增 `wait_actual_mono_ns`；wall 只作关联）；顺序校验 first_request≤wait_start≤wait_end≤terminal（乱序红）；**OS 超醒**（mono−planned>250ms）只记 `overshoots` 不算业务失败（负测：0.6→1.2s 过且保留）；mono≤0＝`no_actual_wait` 红；重叠仍实测。

## 最终测试（真实 exit）

`python3 tests/run_all.py` → **exit 0，八组全绿**（graph/bridge/wait-overlap 5.4s 真实 HTTP/assoc-neg/cli-finish/entries-bridge 真实链/run-pilot-neg/**rework-neg 0.3s 七项**）。全部 py_compile 过；每文件≤200 非空非注释 LOC。

## 交付身份（SHA256 前 16）

`pilot-job-spec.json` a46abe753e7cbffe · `frozen-source-manifest.json` b1ef1b614d07a2fb（236 文件，核验仍 clean）· `run_pilot.py` a34ed77fae86575d · `case_body.py` 4fc07df2f83e1c9d · `pilot_checks.py` 1578efd2926903d1 · `machine.py` 396bcb14b115088e。job spec 已注明：performance.lock 由父 wrapper 持有（case 不加第二锁）、OUT 短路径由父选、唯一调度 owner=a688（先 fullset 成功后 entries）。

## 两个 argv（不变）

`python3 .pi/research/gate-latency-mock-148/pilot/run_pilot.py --home <FROZEN> --out <freshOUT> --mode fullset|entries --seed 1 --workers 2 --graph-n 10 --deadline-s 900`

## 未运行边界（如实）

完整 OC lane 双 pilot 未运行（a688 挂 fullset→entries）；lane 内生成命令形状/probe 落盘/request_end 覆盖/真实并发区间待 pilot 实证；拿不到的分项 null+collection 标注不伪造。旧 E2v3 compile-only；旧数据不重跑不替 gate 归因。
