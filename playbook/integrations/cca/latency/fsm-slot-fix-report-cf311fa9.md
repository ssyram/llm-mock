# fsm-slot-fix-report.cf311fa9 — guard exit1 定点修 + d16 真实首因定性（不粉饰版）

## 写入声明（steering 合规）

resume 至冻结令到达期间**零写入**（仅 task 登记，未改文件/未启测试）；解冻后本轮仅改 2 文件：`pilot/machine.py`（hold 围栏）、`tests/test_fsm_slot_guard.py`（test3 定点重写）。`.pi/r/d16` 全程只读，旧 raw/冻结源/产品未动，未启动 d16/x32/pilot。

## Parent 发现的 exit1（我的 v1 测试 bug，照实认）

`test_fsm_slot_guard` line82 `summary["busy"][SUBMIT]` KeyError：v1 用 `time.sleep(0.3)` 赌"orphan 必在 freeze 前 acquire"——实际合法分叉有两支（orphan 先 acquire→holder=ses_w2；freeze 先到→orphan 走冻结门**不获取**→槽保持空或原 owner），sleep 赌输即 KeyError。**契约答案：空 busy 合法**＝"released / no owner"（或等待者被冻结门拒绝后无人可再获取）；**不构成失保护**——保护不变量是"至多一持槽者＋释放只认持槽者该次 call_id 真实结果＋冻结门拒绝一切新获取"，空＝零持槽者。未用 `.get` 默认掩掉：新测试显式枚举合法态并断言。

双释放/释放-获取竞态（a688 最可疑面）逐条排除：释放只在控制器全局锁内的 decide 且谓词 (holder.session==session ∧ holder.call_id==result_id)，重放同 id 幂等（已删即无操作）；冻结机的按 session 字符串释放循环对元组值恒 False（inert）；acquire/park/判定全在 `fsm_cv` 临界区内原子。裸下标读 busy 仅存在于我的测试代码，生产路径无此模式。

## 真实 d16 首因（raw 证据；KeyError 同构候选被排除）

- 被_retry_ session `ses_e1c5…8g0YT`(w8)：seq122 t=567.18 决定 `w8.s8 submit_self_check` → **排队 30.27s 从未 acquired**，597.448 frozen_wake——handler 全程活着在 wait_for，不是崩溃断连。
- ledger **0 个 controller_handler_error**（decide 围栏会把任何 decide 侧异常落成首错 fault）；calls/ledger 一致 188；11 个 frozen_wake 全是 submit 等待者经冻结门退出、零偷槽。
- 首因链：串行队列等待 30.27s > OC 客户端耐心（界为 (12.667s, 30.27s]：12.667s acquire 者回执已送达、w8 30.27s 未送达）→ OC 标 retry → watcher `client_retry_observed` 冻结（wall 55.2s）；冻结后 burst 的 retry POST（597.5+）撞停机中的 controller 未入 ledger。
- **新证据（公平性）**：3 个后入队者（+0.87s/+2.31s/+4.47s）先于 w8 获槽；w8 入队后 submit 总服务量仅 14.114s（7 次释放）。CV `notify_all` 唤醒无 FIFO——饿死尾巴是**不公平唤醒放大**，非纯需求超载（14.1s < ~30s 耐心，FIFO 下 w8 大概率存活）。

**闭合状态：d16 首因未闭合。**本轮修的是测试缺陷与 hold 可见性；队列 vs OC 耐心是下一真实边界，选项归 a688：①最小修＝槽等待改 FIFO ticket（不动身份单槽/释放语义/真实延迟，直接压饿死尾巴）；②守卫显式绑"客户端耐心上界"（仍会冻结但协议可见非裸断）；③OC 客户端超时属产品域不可动。不擅改，等决策。

## 本轮改动（2 文件，槽策略/等待/身份/延迟零改动）

- `pilot/machine.py`：`hold` 补异常围栏（v1 新增的锁外缝，裸异常会断连被 OC retry 掩成 client_retry）→ `controller_hold_error` 首错+协议可见。d16 无此异常（0 记录），属预防性可见性，非 d16 修复。
  SHA `47d2b63d7feb4e33f57ac699c7dee1e063c079d6575200ed20e7a1f26c762bb8`（原 8678f89b…）
- `tests/test_fsm_slot_guard.py`：test3 重写为 4 契约子场景（空槽/owner 未变+冻结不偷槽/合法下一 owner/伪造 id），全部 `await_event` 已落账槽事件做同步屏障，无 sleep 赌时序。
  SHA `ee346503813e90dfa49a3a6325045389fa6893600d49404ff3307e50f4173f21`
- 未变：fsm_slots ce73fe5a…/failure_dump b7d87558…/case_body 9c0c48cd…/test_fsm_slot_policy 4305283e…/run_all 3510f297…
- 新 jobSHA（7 文件串联）：`1f206fe624dc9e21eaf0ba43ff5cad57bed60930d75dd7da084341692d863282`（原 6c3b742e…）

## 测试（真实 HTTP 同路径）

`test_fsm_slot_guard.py` 6/6 ×3 次全 exit 0（同 race 受控不复现）；`test_fsm_slot_policy.py` exit 0；`run_all.py` 15/15 exit 0。BrokenPipe 噪音仅中止场景孤儿 handler 回写死 socket，预期。

## 口径纠正（替换上版"门禁RTT结论不受槽策略影响"全称）

旧 C2/C8 门禁 RTT（87.090/86.267ms×35）**原域原值保留**；新策略域数值与旧域**不可无条件混算**；槽策略对门禁 RTT 的实际 C 效应**待新域数据**，不推定无影响。排队/延迟真实值不改不抹：d16 实测 59 queued/48 acquired/47 released、acquired 等待 p50 293ms/max 12.667s、max 排队 30.27s，如实引用。d16+x32 单次重跑由 a688 安排。
