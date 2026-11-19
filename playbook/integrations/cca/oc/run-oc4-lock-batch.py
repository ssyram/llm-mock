#!/usr/bin/env python3
"""One-shot lock batch for wave-5829-batch1 pending entries (EV1-V1/V3, EV3, fault).

Script-only event waiting (no model polling): (1) waits for the D1 default-policy
record to reach terminal status passed/failed, (2) takes the shared
performance.lock with fcntl.flock LOCK_EX (same pattern as the cca-98-99-dispatch
runners), (3) runs the pending manifest entries sequentially with real exit
codes, first failure stops (no runner-level kill: budgets are declared pre-start
bounds; the fault wrapper owns its own case deadline), (4) sends exactly ONE
completion notification to the a688 and coordinator mailboxes. Queue time
(D1 wait + lock wait) and execution time are accounted separately; queued is
never reported as started."""
import fcntl
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RECORD = ROOT / ".pi/research/cca-default-policy-110/formal-100k-default-policy.record.json"
LOCK = ROOT / ".pi/research/cca-98-99-dispatch/performance.lock"
MANIFEST = Path(os.environ.get("OC4_MANIFEST", HERE / "wave-5829-batch1.json"))
OUT = Path(os.environ.get("OC4_OUT", "/tmp/oc-ev5829-batch1-oc4"))
SENDERS = [ROOT / ".pi/01a1a688-aca6-712b-a5f1-3517aad7d308/send.py",
           ROOT / ".pi/01a1d3f2-5f3a-7261-b468-e1ae39ce31a7/send.py"]
POLL_S = 30
state = {"script": "run-oc4-lock-batch.py", "manifest": str(MANIFEST), "out": str(OUT)}


def phase(name, **extra):
    state.update(extra, phase=name, utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    (OUT / "lock-batch-state.json").write_text(json.dumps(state, indent=1) + "\n")


def notify(text):
    for sender in SENDERS:
        done = subprocess.run([sys.executable, str(sender)], input=text, text=True, capture_output=True)
        print(f"[lock-batch] notify {sender.parent.name}: rc={done.returncode}", flush=True)


def main():
    if OUT.exists() and any(OUT.iterdir()):
        print(f"run-oc4-lock-batch: OUT non-empty, refusing: {OUT}", file=sys.stderr)
        return 2
    OUT.mkdir(parents=True)
    phase("waiting-d1-terminal")
    t0 = time.perf_counter_ns()
    while True:
        status = json.loads(RECORD.read_text()).get("status") if RECORD.exists() else None
        if status in ("passed", "failed"):
            break
        time.sleep(POLL_S)
    d1_wait_ns = time.perf_counter_ns() - t0
    phase("waiting-performance-lock", d1_status=status, d1_wait_ns=d1_wait_ns)
    entries = [e for e in json.loads(MANIFEST.read_text())["entries"] if "executed" not in e]
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    t1 = time.perf_counter_ns()
    with LOCK.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lock_wait_ns = time.perf_counter_ns() - t1
        phase("running", lock_wait_ns=lock_wait_ns)
        rows, overall, t2 = [], 0, time.perf_counter_ns()
        environment = {**os.environ, "TMPDIR": "/tmp", "PYTHONDONTWRITEBYTECODE": "1"}
        for entry in entries:
            eid = entry["id"]
            phase(f"running:{eid}", current=eid)
            start = time.perf_counter_ns()
            with (OUT / f"{eid}.log").open("w") as log:
                code = subprocess.run(["bash", "-c", entry["command"]], cwd=str(ROOT), env=environment,
                                      stdout=log, stderr=subprocess.STDOUT).returncode
            row = {"id": eid, "exit": code, "budget_s": entry["budget_s"],
                   "wall_s": round((time.perf_counter_ns() - start) / 1e9, 3)}
            rows.append(row)
            with (OUT / "lock-batch-status.jsonl").open("a") as stream:
                stream.write(json.dumps(row) + "\n")
            print(f"[lock-batch] {eid} exit={code} wall={row['wall_s']}s", flush=True)
            if code != 0:
                overall = code
                break
        execution_ns = time.perf_counter_ns() - t2
    state.update(ran=rows, overall_exit=overall, execution_wall_ns=execution_ns,
                 stopped_early=len(rows) < len(entries))
    phase("done")
    lines = [f"wave-5829-batch1 lock batch DONE overall_exit={overall}",
             f"d1_status={status} d1_wait_s={round(d1_wait_ns / 1e9)} lock_wait_s={round(lock_wait_ns / 1e9)}",
             f"execution_wall_s={round(execution_ns / 1e9)} entries_ran={len(rows)}/{len(entries)}",
             "per-entry: " + "; ".join(f"{r['id']} exit={r['exit']} wall={r['wall_s']}s" for r in rows),
             f"logs/status: {OUT} (lock-batch-state.json / lock-batch-status.jsonl / <id>.log)"]
    if overall != 0 and rows:
        tail = (OUT / f"{rows[-1]['id']}.log").read_text(errors="replace").splitlines()[-3:]
        lines.append("first-failure tail: " + " | ".join(tail))
    notify("\n".join(lines))
    return overall


if __name__ == "__main__":
    sys.exit(main())
