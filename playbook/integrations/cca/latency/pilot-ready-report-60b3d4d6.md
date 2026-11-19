# f1 定点修复收尾（60b3d4d6）

完整根因与证据：`f1-first-failure-root-cause.md`（新增文件；`.pi/r/148ctl-f1`、`.pi/r/f1` 原件未动）。要点：

**根因（我的 lane 适配层）**：mount 服务器以 `sh -c <command>` 执行挂载脚本；`Lane.start_mock` 挂的是冻结 `mock_reply.py` 的裸绝对路径，而该冻结件无执行位 → `sh: Permission denied (exit 126)` → 500 → OC retry → `_watch` 记 `client_retry_observed`（f1 真实首错）。随后 `lane_identity_map` 因 init 从未发生、DB 不存在而抛 `OperationalError`，在 summary 里盖住首错；f1 无任何模型工作/gate/计时样本，不作业务慢或 SQL 缺陷结论；resident 实际从未启动。

**最小改动（全在本域适配层）**：`case_body.reply_mount_command`＝显式 `sys.executable`＋冻结脚本路径；`node_identity.lane_identity_map` 缺 DB → `{}`；`case_body.dump_failure`/`_write_cleanup(mkdir)` 把实际 stop 结果/cleanup_errors/unconfirmed/first_machine_fault/traceback 尾段真实写入 `run/cleanup.json`；`run_pilot` summary 增 `traceback_tail`＋`first_error_detail` 引用。产品/prompt/权限/OCFSM/冻结源/原件零改动；无 sleep/重试/降断言。

**直接测试**：`tests/test_f1_rework.py` 五项全绿——原 mount 形态（sh -c/继承 env/cwd）复现 Permission denied；修复命令＋真实 controller＋脱敏 payload 冷启动回合法 AssistantMessage 且 probe 落盘（排除 probe/controller 共因）；缺 DB 不抛；dump_failure 真实持久化；run_pilot 真实 main 携 traceback/引用。`tests/run_all.py` 九组回归一次 **exit 0**；全部 py_compile 过、≤200 非空非注释 LOC。

**新 SHA256 前 16**：`run_pilot.py` ed3de3203fee860e · `case_body.py` f97ce4ff50dee2bd · `node_identity.py` a3b85a12e7a1b71d · `test_f1_rework.py` e38bc6b58217fd39（`pilot-job-spec.json` a46abe753e7cbffe、`frozen-source-manifest.json` b1ef1b614d07a2fb 不变，236 文件核验仍 clean）。

**调度（唯一调度者 a688）**：修复后 fresh 短 OUT 同一 fullset 单次重跑；首败停、成功才 entries。两 argv 不变。
