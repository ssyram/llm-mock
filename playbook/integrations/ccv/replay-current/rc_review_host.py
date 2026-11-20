"""Private real OpenCode service backed only by the local fixed model provider."""
import json
from pathlib import Path
import socket
import sys
import time
import urllib.request


def request(url, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    message = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(message, timeout=90) as response:
        return json.load(response)


def port():
    with socket.socket() as stream:
        stream.bind(("127.0.0.1", 0))
        return stream.getsockname()[1]


def ready(process, url):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"owned review service exited: {process.returncode}")
        try:
            request(url)
            return
        except OSError:
            time.sleep(0.2)
    raise TimeoutError(f"owned review service did not become ready: {url}")


def save(path, value):
    if path.exists():
        path.read_text()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def worker_session(lane, batch):
    path = lane.out / "worker-sessions.json"
    sessions = json.loads(path.read_text()) if path.exists() else {}
    if batch not in sessions:
        response = request(f"{lane.env['OPENCODE_SERVER_URL']}/session?directory={lane.workspace}",
            {"parentID": lane.env["RC_REPLAY_SESSION"], "title": f"Fixed R20 worker {batch}"})
        sessions[batch] = response["id"]
        save(path, sessions)
    return sessions[batch]


def start(lane):
    provider_url = lane.env.get("RC_REPLAY_PROVIDER_URL")
    oc_url = lane.env.get("OPENCODE_SERVER_URL")
    live = False
    if provider_url and oc_url:
        try:
            request(provider_url + "/v1/models")
            request(oc_url + "/global/health")
            live = True
        except OSError:
            pass
    if not live:
        provider_port, oc_port = port(), port()
        provider = lane.processes.start(f"review-provider-{time.time_ns()}",
            [sys.executable, str(Path(__file__).with_name("rc_provider.py")),
             "--port", str(provider_port), "--output", str(lane.out / "review-provider"),
             "--workspace", str(lane.workspace)])
        provider_url = f"http://127.0.0.1:{provider_port}"
        ready(provider, provider_url + "/v1/models")
        config_path = Path(lane.env["XDG_CONFIG_HOME"]) / "opencode/opencode.json"
        config = json.loads(config_path.read_text()) if config_path.exists() else {}
        config.update(model="r20mock/r20-fixed-mock", provider={"r20mock": {
            "npm": "@ai-sdk/openai-compatible", "name": "R20 fixed Mock (simulation)",
            "options": {"baseURL": provider_url + "/v1"},
            "models": {"r20-fixed-mock": {"name": "R20 fixed Mock"}}}})
        save(config_path, config)
        auth = Path(lane.env["XDG_DATA_HOME"]) / "opencode/auth.json"
        save(auth, {"r20mock": {"type": "api", "key": "mock-only-no-credential"}})
        oc_url = f"http://127.0.0.1:{oc_port}"
        lane.env.update(OPENCODE_SERVER_URL=oc_url, RC_REPLAY_PROVIDER_URL=provider_url)
        oc = lane.processes.start(f"review-opencode-{time.time_ns()}",
            ["bash", "-c", 'set -e; source "$1"; export LC_ALL=C; exec "$2" serve --hostname 127.0.0.1 --port "$3"',
             "_", str(lane.workspace / ".ccv-config/env.sh"), "/Users/ssyram/bin/opencode", str(oc_port)],
            lane.workspace)
        ready(oc, oc_url + "/global/health")
    session = lane.env.get("RC_REPLAY_SESSION")
    if session:
        actual = request(f"{oc_url}/session/{session}?directory={lane.workspace}")
        if actual.get("id") != session:
            raise RuntimeError("saved real OpenCode evidence session is unavailable")
    else:
        actual = request(f"{oc_url}/session?directory={lane.workspace}",
                         {"title": "R20 fixed command-layer replay; Mock model/human nodes"})
        session = actual["id"]
        lane.env["RC_REPLAY_SESSION"] = session
        save(lane.out / "lane-env.json", lane.env)
        reply = request(f"{oc_url}/session/{session}/message?directory={lane.workspace}",
            {"parts": [{"type": "text", "text":
                "R20 fixed command-layer replay. Commands are driven externally; this session anchors "
                "canonical review evidence. All model verdicts and human nodes are Mock simulation. "
                "Do not execute business tools or claim genuine human approval."}]})
        save(lane.out / "review-root-message.json", reply)
    save(lane.out / "lane-env.json", lane.env)
    return lane
