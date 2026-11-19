#!/usr/bin/env python3
"""Fixture tests for failure-scene preservation (own processes/files only).

No real OC, no product case, nothing killed that we did not spawn:
T1 failure capture keeps owned-process polls (dead code + alive None), service
descriptor, log copies, tempdir listing; secrets (auth.token/*.sock) excluded;
dir 0700 / files 0600. T2 capture with unusable ctrl returns None without
raising. T3 embedding capture in an except-block never masks the original
exception. T4 the adapter's capture call is gated on failure only (source
assertion). T5 the generated hook wrapper records pid and hook stderr.
"""
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ev_fw_incident import capture_incident  # noqa: E402

checks, failures = [], 0


def ok(name, condition, detail=""):
    global failures
    checks.append({"name": name, "ok": bool(condition), "detail": str(detail)[:160]})
    if not condition:
        failures += 1


def fake_lane(base):
    root = Path(base) / "tempdir"
    (root / "fsm").mkdir(parents=True)
    (root / "fsm" / "service.json").write_text('{"pid": 1, "port": 1}\n')
    (root / "fsm" / "auth.token").write_text("secret-token\n")
    (root / "fsm" / "server.sock").write_text("")
    output = Path(base) / "output"
    output.mkdir()
    (output / "oc.log").write_text("listening\n" * 5)
    (output / "fsm.log").write_text("")
    dead = subprocess.Popen(["/bin/sleep", "0"])
    dead.wait()
    alive = subprocess.Popen(["/bin/sleep", "30"])
    server = subprocess.Popen(["/bin/sleep", "30"])
    lane = SimpleNamespace(root=root, output=output, processes=[dead, alive], mock_server=server)
    for proc in (alive, server):
        assert proc.poll() is None
    return lane, alive, server


def main():
    base = Path(tempfile.mkdtemp(prefix="incident-test-"))
    ctrl = base / "ctrl"
    ctrl.mkdir()
    lane, alive, server = fake_lane(base)
    incident = capture_incident(lane, ctrl, "test-failure", ValueError("boom"))
    ok("T1 capture returns incident dir", incident is not None and incident.is_dir())
    scene = json.loads((incident / "scene.json").read_text())
    polls = [record["poll"] for record in scene["owned_processes"]]
    ok("T1 dead process exit code recorded", 0 in polls, polls)
    ok("T1 alive process recorded as None", None in polls, polls)
    ok("T1 service marker copied (whitelist form)", (incident / "fsm-service-marker.json").is_file())
    present = {str(p.relative_to(incident)) for p in incident.rglob("*") if p.is_file()}
    leaked = [name for name in present if "auth.token" in name or name.endswith(".sock")]
    ok("T1 secrets excluded", not leaked, leaked)
    ok("T1 log copies present", "logs/oc.log" in present and "logs/fsm.log" in present)
    ok("T1 tempdir listing present", isinstance(scene.get("tempdir_listing"), list) and scene["tempdir_listing"])
    ok("T1 dir 0700", stat.S_IMODE(incident.stat().st_mode) == 0o700, oct(incident.stat().st_mode))
    modes = {stat.S_IMODE((incident / name).stat().st_mode) for name in present}
    ok("T1 files 0600", modes == {0o600}, [oct(m) for m in modes])

    broken = capture_incident(lane, incident / "scene.json" / "nested", "broken-ctrl")
    ok("T2 unusable ctrl returns None without raising", broken is None)

    try:
        try:
            raise RuntimeError("original-first-error")
        except RuntimeError as exc:
            capture_incident(lane, ctrl, "except-block", exc)
            raise
    except RuntimeError as exc:
        ok("T3 original exception propagates unchanged",
           str(exc) == "original-first-error" and type(exc).__name__ == "RuntimeError")

    source = (HERE / "ev_fw_adapter.py").read_text()
    gate = re.search(r"def __exit__\(self, \*exc\):\n(\s+)if exc\[0\] is not None:\n\s+from ev_fw_incident import capture_incident", source)
    ok("T4 capture gated on failure only, before teardown", bool(gate))
    ok("T5 wrapper records pid and hook stderr",
       "pid=%s" in source and "hook-stderr.log" in source and "2> \\\"$err\\\"" in source)

    for proc in (alive, server):
        proc.terminate()
        proc.wait(timeout=10)

    secret_lane_root = Path(base) / "sec-tempdir"
    (secret_lane_root / "fsm").mkdir(parents=True)
    secrets = {"api": "sk-neg-A1b2C3d4E5f6G7h8", "key": "AKIANEGTESTKEY123456",
               "bearer": "neg-bearer-Zz9Yy8Xx7", "argv": "neg-argv-secret-42",
               "logtok": "neg-log-token-77", "logbearer": "neg-log-bearer-88"}
    (secret_lane_root / "fsm" / "service.json").write_text(json.dumps(
        {"pid": 777, "port": 778, "status": "ready", "authority": "fsm-x",
         "token": secrets["api"], "apiKey": secrets["key"], "authorization": "Bearer " + secrets["bearer"]}))
    sec_output = Path(base) / "sec-output"
    sec_output.mkdir()
    (sec_output / "oc.log").write_text(
        f"Authorization: Bearer {secrets['logbearer']} token={secrets['logtok']}\nready\n")
    proc = subprocess.Popen(["/bin/sleep", "0"])
    proc.wait()
    secret_lane = SimpleNamespace(root=secret_lane_root, output=sec_output,
                                  processes=[subprocess.Popen(["/bin/sleep", "5", f"--api-key={secrets['argv']}"])], mock_server=None)
    sec_incident = capture_incident(secret_lane, ctrl, "secret-negative", RuntimeError("neg"))
    ok("T6 incident produced", sec_incident is not None and sec_incident.is_dir())
    blob = "\n".join(p.read_text(errors="replace") if p.is_file() else "" for p in sec_incident.rglob("*"))
    leaked = [name for name, value in secrets.items() if value in blob]
    ok("T6 no secret leaked into any produced file", not leaked, leaked)
    marker = json.loads((sec_incident / "fsm-service-marker.json").read_text())
    ok("T6 marker whitelist only (pid/port/status/authority)",
       marker.get("pid") == 777 and marker.get("port") == 778 and marker.get("status") == "ready"
       and not any(k in marker for k in ("token", "apiKey", "authorization")))
    secret_lane.processes[0].terminate()
    secret_lane.processes[0].wait(timeout=10)
    print(json.dumps({"checks": checks, "failures": failures}, indent=1, ensure_ascii=False))
    print(f"ev-fw-incident: PASS={len(checks) - failures} FAIL={failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
