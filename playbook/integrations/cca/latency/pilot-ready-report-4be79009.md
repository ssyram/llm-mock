# f5 谓词修复收尾（4be79009）

**修复（一处谓词，`pilot/attempt_associate.py`）**：`is_gate_submit` 原只认旧 args-only 形态（`command=="gate"`），f5 新全量 argv probe 产 `command="cca_gate.py batch"` 被丢弃。改为 `mode∈WORKER_GATE_MODES and (script名=="cca_gate.py" or 旧 command=="gate")`——两形态命中、非 worker mode（analysis-functions 等）/Main CLI/reply 仍精确排除，无宽正则。

**测试（不重跑 pilot）**：`tests/test_f5_rework.py` 两项 exit 0——全量 argv 与 args-only 两形态命中＋非 worker mode/CLI/reply 排除；**f5 原件离线关联**（probe/service.log/worker-records 只读 copy）：7 worker `actor_id → probe.entry.agent → rpc request_id → service request_end` 逐对接通，CPU/RPC client wall/service wall 7/7 非空，`probe_missing=0、service_debug_missing=0`，phase 全真实（analysis/eqclass）。身份匹配乱序/重复/缺项负测保留（test_associate_negative 仍绿）。复算结果写**新文件** `f5-attempt-timing-recomputed.json`（7 attempts/7 waits，最大等待重叠 1.034569s 与运行时实测一致）；f5 原 summary/raw 未动、服务未重启。`tests/run_all.py` 十三组一次 **exit 0**。

**SHA256 前 16**：`pilot/attempt_associate.py` 25af0da1d243e4ef · `tests/test_f5_rework.py` 7533c7374fbc6285。

**边界**：本轮不启 entries/f6/正式矩阵（a688 唯一随后安排 entries，fresh 短 OUT 同 verify 规则含桥接必发/不可达前后覆盖）；f1–f5 原件与控制稿全保；self-analysis 未动；不扩 scope。
