# f2 定点返工收尾（8c9cc205）

完整取证与排除链：`f2-first-failure-analysis.md`（新增；`.pi/r/f2`、`.pi/r/148ctl-f2` 原件与 SHA 未动；OC DB 只读副本含 WAL 入 `f2-forensics/`，权限 0600，token 不入打印）。

**已证排除**：执行位/env/mount 形态（req1-7 同路径成功）；86038＝`cca_service.py`（产品 CLI，其退出＝清理 SIGTERM 与 stop 回执吻合）；脚本/协议形状崩溃（f2 原文消息重构 8 请求：直连统一形状与经**真实 mock-llm-server** 全序列重放均 req1-7 与 f2 逐条一致、**req8 正常决策 reserve bash**）；服务器解码（reply 子进程确被 spawn）。

**未证如实**：真实 req8 输入含 ~34KB OC 系统提示原文，不可离线恢复（无 capture、oc.log 尾部随 SIGTERM 缓冲丢失）。触发器剩两假设（真实输入内容触发的脚本早错→500→retry；或瞬时 controller 连接失败——原 probe 连接失败无痕）。不以疑似当已证。

**最小修复（本域）**：mount 改挂 `pilot/reply_trace.py` wrapper（协议透传零行为变化；逐次落 stdin 原文＋outcome/exit/stdout_head/stderr_tail——f3 首现即抓精确原文与首错）；probe 补 `http_span_error` 失败戳并修两个真实缺陷（atexit 无守卫、http 包装 headers 默认误为 None）。

**测试**：`tests/test_f2_rework.py` 三项全绿（真实 server 全序列重放＋req8 决策＋8 份 outcome；wrapper 失败本地留首错；probe 失败戳）；`tests/run_all.py` 十组 exit 0；全 py_compile、LOC≤200。

**新 SHA256 前 16**：`case_body.py` b4860f6e08c3389f· `reply_trace.py` c6364dc06451c4a9 · `probe_env.py` 6d8110402d30051c · `probe/sitecustomize.py` cd0c71f5eeaa2a2c · `test_f2_rework.py` 425f33cf59abd71d。job-spec/manifest 不变。

**调度**：a688 唯一后续——f3（fresh 短 OUT 同参数 fullset 单次）；若复发，`run/reply-trace/`＋`probe http_span_error` 将直接给出精确原文与错误类别。entries 仍未跑；本轮未启动任何完整 OC/FSM pilot，self-analysis 未动。
