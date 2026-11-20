"""Check only this lane's saved service listeners and owned process evidence."""
import json
import socket
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent


def record(run_id):
    out = HERE / "results" / run_id
    checkpoint = json.loads((out / "checkpoint.json").read_text())
    env = json.loads((out / "lane-env.json").read_text())
    endpoint = urlparse(env["OPENCODE_SERVER_URL"])
    with socket.socket() as stream:
        stream.settimeout(2)
        tcp_closed = stream.connect_ex((endpoint.hostname, endpoint.port)) != 0
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
        stream.settimeout(2)
        fsm_closed = stream.connect_ex(str(Path(env["FSM_DATA_DIR"]) / "server.sock")) != 0
    statuses = []
    for process in checkpoint["stopped_owned_processes"]["processes"]:
        probe = subprocess.run(["ps", "-p", str(process["pid"]), "-o", "command="],
                               capture_output=True, text=True, timeout=5)
        command = probe.stdout
        owned_still_alive = ("mcp-server-fsm" in command and env["FSM_DATA_DIR"] in command) or (
            "opencode" in command and str(endpoint.port) in command)
        statuses.append({"pid": process["pid"], "birth": process["birth"],
                         "exact_owned_process_still_running": owned_still_alive})
    result = {"run_id": run_id, "final_state": checkpoint["state"],
              "owned_stop_report_passed": checkpoint["stopped_owned_processes"]["stopped"],
              "owned_oc_port": endpoint.port, "owned_oc_listener_closed": tcp_closed,
              "owned_fsm_socket_closed": fsm_closed, "owned_processes": statuses}
    result["passed"] = (result["owned_stop_report_passed"] and tcp_closed and fsm_closed
                        and not any(r["exact_owned_process_still_running"] for r in statuses))
    target = out / "cleanup-verification.json"
    if target.exists():
        target.read_bytes()
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if not result["passed"]:
        raise RuntimeError("owned cleanup not complete")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    record(sys.argv[1])
