"""mount 取证 wrapper：转存 stdin、以子进程执行冻结 reply、逐次记录结局。

动机（f2 首败）：reply 子进程对第 8 请求 52ms 退出且无 decide 调用，其 stdout 错误对象
只到达 OC（500→retry），本地无任何痕迹，真实输入（含 OC 系统提示 ~75KB）不可离线恢
复。本 wrapper 保持 mount 协议不变（stdout/exitcode 原样透传），失败时本地留全量证据：
stdin 原文、stdout 头、stderr 尾、exitcode。成功路径零行为差异。
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def main():
    trace_dir = os.environ.get("CCA_REPLY_TRACE_DIR")
    script = os.environ.get("CCA_REPLY_SCRIPT")
    data = sys.stdin.buffer.read()
    if not script:
        print(json.dumps({"error": {"status": 500, "code": "wrapper_no_reply_script",
                                    "message": "CCA_REPLY_SCRIPT unset"}}))
        return 3
    stamp = time.time_ns()
    if trace_dir:
        directory = Path(trace_dir)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / ("stdin-%d.json" % stamp)).write_bytes(data)
    started = time.monotonic()
    child = subprocess.run([sys.executable, script], input=data, capture_output=True)
    sys.stdout.buffer.write(child.stdout)
    sys.stderr.buffer.write(child.stderr)
    if trace_dir:
        (Path(trace_dir) / ("outcome-%d.json" % stamp)).write_text(json.dumps({
            "stamp_ns": stamp, "exit": child.returncode,
            "wall_s": round(time.monotonic() - started, 4),
            "stdin_bytes": len(data),
            "stdout_head": child.stdout[:400].decode("utf-8", "replace"),
            "stdout_len": len(child.stdout),
            "stderr_tail": child.stderr[-4000:].decode("utf-8", "replace")}, ensure_ascii=False), encoding="utf-8")
    return child.returncode


if __name__ == "__main__":
    raise SystemExit(main())
