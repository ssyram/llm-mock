"""停本 run 自有的常驻图服务：marker pid + ps 命令行核实 + SIGTERM，绝不碰共享进程。

与 bench controller.stop_owned_service 同一语义（marker 指向、命令行含 cca_service.py
才动手）；作为 mock_stop.stop_processes 需要的 case_controller 适配器。
"""
import json
import os
import signal
import subprocess
import time
from pathlib import Path


def _marker_path(workspace):
    return Path(workspace) / "_cca_analysis" / "service.json"


class ServiceStopper:
    def __init__(self, workspace):
        self.workspace = workspace

    def stop_owned_service(self, workspace=None, deadline_s=6.0):
        target = Path(workspace or self.workspace)
        marker = _marker_path(target)
        if not marker.is_file():
            return {"service": "no-marker"}
        try:
            pid = json.loads(marker.read_text(encoding="utf-8")).get("pid")
        except (OSError, ValueError):
            return {"service": "bad-marker"}
        if not isinstance(pid, int):
            return {"service": "bad-marker"}
        try:
            command = subprocess.run(["ps", "-o", "command=", "-p", str(pid)],
                                     capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired):
            return {"service": "ps-failed", "pid": pid}
        if "cca_service.py" not in command:
            return {"service": "unknown-pid-left-alone", "pid": pid}
        try:
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError) as error:
            return {"service": "stop-failed", "pid": pid, "error": str(error)}
        deadline = time.monotonic() + deadline_s
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
                time.sleep(0.05)
            except ProcessLookupError:
                return {"service": "stopped", "pid": pid}
        return {"service": "stop-unconfirmed", "pid": pid}
