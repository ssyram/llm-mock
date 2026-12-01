#!/usr/bin/env python3
"""replay-sha256 私有 lane：干净 snapshot + 私有 HOME/FSM data-dir + install.py workspace。

只启动/停止自有进程（birth 校验），不触碰共享 daemon/挂载/注册目录。
"""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

CCV_MOCK_ROOT = Path(__file__).resolve().parents[1]
MOCK_ROOT = CCV_MOCK_ROOT.parents[2]
CCV_REPO = Path("/Users/ssyram/workspace/work-fv/c-code-verify/.local/MAIN-cca-to-ccv")
CCV_HEAD = os.environ.get("CCV_REPLAY_HEAD", "469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01")
X86_RUNTIME = Path("/Users/ssyram/workspace/work-fv/c-code-verify/.pi/"
                   "01a1e92d-d955-7243-865d-871702e1c484/rebase-x86-runtime-ready")
SNAPSHOT_ROOT = Path("/Users/ssyram/.ccv-mock-replay-sha256")
SNAPSHOT_DIR = SNAPSHOT_ROOT / f"snap-{CCV_HEAD}"
ARCHIVE = CCV_REPO / "verifications/sha256-memory_safety_leak_freedom_lifecycle-mcp-2026-09-28"



def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def snapshot_ensure():
    if not (SNAPSHOT_DIR / ".git").is_dir():
        SNAPSHOT_ROOT.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--shared", "--no-checkout", str(CCV_REPO), str(SNAPSHOT_DIR)],
                       check=True)
    subprocess.run(["git", "-C", str(SNAPSHOT_DIR), "checkout", "-q", CCV_HEAD], check=True)
    status = subprocess.run(["git", "-C", str(SNAPSHOT_DIR), "status", "--porcelain"],
                            capture_output=True, text=True, check=True).stdout
    # 未跟踪 .pi/ 是测试夹具临时 holder（tempdir），绑定只对 tracked 内容严格。
    dirty = [line for line in status.splitlines()
             if not (line.startswith("?? ") and line[3:].strip() == ".pi/")]
    if dirty:
        raise RuntimeError(f"snapshot dirty: {dirty[:5]}")
    head = subprocess.run(["git", "-C", str(SNAPSHOT_DIR), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    package = json.loads((SNAPSHOT_DIR / "third_party/callgraph/UPSTREAM.json").read_text())["commit"]
    if head != CCV_HEAD or package != "de62775daad88a6d5b19022c75269051c0a2319a":
        raise RuntimeError(f"snapshot binding mismatch: {head} {package}")


class Lane:
    def __init__(self, run_id, story):
        sys.path[:0] = [str(SNAPSHOT_DIR / "tests/mocker")]
        from integration_native_env import private_env
        from integration_native_process import Processes, wait_socket
        self.wait_socket = wait_socket
        self.run_id, self.story = run_id, story
        self.out = CCV_MOCK_ROOT / "replay-sha256" / "results" / run_id
        env_file = self.out / "lane-env.json"
        if self.out.is_dir() and env_file.is_file():
            self.env = json.loads(env_file.read_text())
        else:
            # 允许已存在的空目录（shell 重定向会预建）；非空目录拒绝，防覆盖旧证据。
            self.out.mkdir(parents=True, exist_ok=True)
            if any(self.out.iterdir()):
                raise RuntimeError(f"lane output dir not empty: {self.out}")
            self.root = SNAPSHOT_ROOT / "lanes" / run_id
            self.fsm_bin = X86_RUNTIME / "oi/bin/mcp-server-fsm"
            self.env = private_env(self.root, self.fsm_bin, X86_RUNTIME / "prep/env.sh")
            env_file.write_text(json.dumps(self.env, indent=1))
        self.env["LC_ALL"] = "C"
        self.env.pop("CCV_CLIGHT_INSPECTOR", None)
        self.env["CCV_REQUIRE_CLIGHT_INSPECTOR"] = "1"
        self.root = Path(self.env["CCV_INSTALL_CONFIG"]).parents[1]
        helper_record = Path(self.env["HOME"]) / ".ccv-clight-inspector/binary-install.json"
        helper_record.read_bytes()
        helper_record.write_bytes(Path("/Users/ssyram/.ccv-clight-inspector/binary-install.json").read_bytes())
        self.fsm_bin = X86_RUNTIME / "oi/bin/mcp-server-fsm"
        self.data_dir = Path(self.env["FSM_DATA_DIR"])
        self.workspace = Path(self.env["CCV_VERIFY_ROOT"]) / run_id
        self.processes = Processes(self.out / "native-fsm", self.env)

    def start_server(self):
        import socket as _socket
        import time as _time
        sock = self.data_dir / "server.sock"
        if sock.exists():
            probe = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
            try:
                if probe.connect_ex(str(sock)) == 0:
                    return self
            finally:
                probe.close()
        daemon = self.processes.start(f"fsm-server-{int(_time.time())}",
                                      [str(self.fsm_bin), "serve",
                                       "--data-dir", str(self.data_dir)])
        self.wait_socket(daemon, self.data_dir)
        return self

    def prepare(self):
        self.start_server()
        self.start_oc_host()
        if self.workspace.is_dir():
            return self
        command = [sys.executable, str(SNAPSHOT_DIR / "install.py"), "workspace", self.run_id,
                   "--agent", "opencode", "--switch", "fcil", "--arch", "x86_64"]
        result = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=1800)
        (self.out / "workspace-install.log").write_text(result.stdout + result.stderr)
        if result.returncode or not self.workspace.is_dir():
            raise RuntimeError(f"workspace install rc={result.returncode}; see workspace-install.log")
        return self

    def start_oc_host(self):
        """真 opencode serve（私有端口）：analysis 循环 CLI 用它查 worker 存活性。
        worker 本身仍是本剧本驱动，不宣称 OC 级 LLM 行为。"""
        import socket as _socket
        import urllib.request as _r
        import time as _time
        current = self.env.get("OPENCODE_SERVER_URL")
        if current:
            try:
                _r.urlopen(f"{current}/session/status", timeout=3)
                return self
            except Exception:
                pass
        with _socket.socket() as stream:
            stream.bind(("127.0.0.1", 0))
            port = stream.getsockname()[1]
        oc = "/Users/ssyram/bin/opencode"
        self.processes.start(f"oc-server-{int(_time.time())}",
                             ["bash", "-c",
                              f'set -e; exec "{oc}" serve --hostname 127.0.0.1 --port {port}'])
        deadline = _time.time() + 60
        while _time.time() < deadline:
            try:
                _r.urlopen(f"http://127.0.0.1:{port}/doc", timeout=2)
                break
            except Exception:
                try:
                    _r.urlopen(f"http://127.0.0.1:{port}/", timeout=2)
                    break
                except Exception:
                    _time.sleep(0.5)
        self.env["OPENCODE_SERVER_URL"] = f"http://127.0.0.1:{port}"
        (self.out / "lane-env.json").write_text(json.dumps(self.env, indent=1))
        return self

    def provenance(self):
        rows = {
            "run_id": self.run_id, "story": self.story, "t": time.time(),
            "snapshot_head": CCV_HEAD, "callgraph_package": "de62775daad88a6d5b19022c75269051c0a2319a",
            "toolchain": (self.workspace / ".ccv-config/toolchain").read_text(),
            "binary_sha256": {str(p): digest(p) for p in (
                self.fsm_bin, X86_RUNTIME / "prep/env.sh")},
            "evidence_level": "command-layer-fsm-real-gates-mock-llm",
        }
        (self.out / "provenance.json").write_text(json.dumps(rows, indent=2) + "\n")
        return rows

    def stop(self):
        return self.processes.stop()

    def cli(self, args, timeout=1800, check=True, extra_env=None):
        env = dict(self.env)
        if extra_env:
            env.update(extra_env)
        result = subprocess.run(args, cwd=str(self.workspace), env=env,
                                capture_output=True, timeout=timeout)
        for stream in ("stdout", "stderr"):
            raw = getattr(result, stream)
            try:
                decoded = raw.decode("utf-8")
            except UnicodeDecodeError:
                receipt = self.out / f"cli-{time.time_ns()}-{stream}.bin"
                receipt.write_bytes(raw)
                decoded = raw.decode("utf-8", errors="replace")
            setattr(result, stream, decoded)
        if check and result.returncode != 0:
            raise RuntimeError(f"cli rc={result.returncode}: {' '.join(map(str, args[:6]))}\n"
                               f"{result.stdout[-1500:]}\n{result.stderr[-1500:]}")
        return result
