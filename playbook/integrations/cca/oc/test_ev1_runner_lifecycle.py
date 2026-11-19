#!/usr/bin/env python3
"""Root-cause lifecycle regression for ev1_lane_run (REAL main entry, no OC/model).

diag5 root cause: the with-block was dedented after the START label, so
teardown ran before RESERVE. This test drives the REAL runner control function
with stubbed lane/context/prompt dependencies (real-schema bodies) and asserts:
ordering enter<START<RESERVE<VERIFY<exit; RESERVE/VERIFY/Authority happen while
the context is alive; teardown only after completion/exception; injected
real-shape URLError propagates unmasksed with exactly one exit; the REAL
framework __exit__ gate captures the incident scene before cleanup; and the
PRE-FIX structure (temporary dedented copy) FAILS these invariants — proving
the test discriminates the actual bug. No OC/HTTP claims are made.
"""
import importlib.util
import json
import sys
import tempfile
import types
import urllib.error
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ev1_lane_run  # noqa: E402
from ev1_runner_lifecycle_setup import install, pre_fix_module, run_main  # noqa: E402

checks, failures = [], 0


def ok(name, condition, detail=""):
    global failures
    checks.append({"name": name, "ok": bool(condition), "detail": str(detail)[:160]})
    if not condition:
        failures += 1


def main():
    events, fake_sut, restore = install(ev1_lane_run)
    try:
        rc, ctrl = run_main(ev1_lane_run, fake_sut)
        ok("A ordering enter<START<RESERVE<VERIFY<exit",
           events[0] == "enter" and events[-1] == "exit:None"
           and events.index("http:CCA_ANALYSIS_START") < events.index("bounded:CCA_ANALYSIS_RESERVE")
           < events.index("http:CCA_EV1_VERIFY") < len(events) - 1, events)
        ok("A RESERVE/VERIFY/Authority while context alive",
           "authority:active" in events and "authority:INACTIVE" not in events
           and not any(e.startswith("VIOLATION") for e in events))
        ok("A teardown only after completion (exit last, once)",
           sum(1 for e in events if e.startswith("exit:")) == 1)
        ok("A witness written by real runner", (ctrl / "witness.json").is_file())
        ok("A verdict exit code", rc in (0, 5), rc)
    finally:
        restore()

    for fail_at in ("CCA_ANALYSIS_START", "CCA_ANALYSIS_RESERVE"):
        events, fake_sut, restore = install(ev1_lane_run, fail_at=fail_at)
        try:
            try:
                run_main(ev1_lane_run, fake_sut)
                ok(f"B/{fail_at} original error propagates", False, "no exception")
            except urllib.error.URLError as exc:
                ok(f"B/{fail_at} original error propagates unmasksed", "Connection refused" in str(exc))
            exits = [e for e in events if e.startswith("exit:")]
            ok(f"B/{fail_at} exactly one exit with original type", exits == ["exit:URLError"], exits)
            ok(f"B/{fail_at} no HTTP after exit", not any(e.startswith("VIOLATION") for e in events))
        finally:
            restore()

    events, fake_sut, restore = install(ev1_lane_run)
    try:
        from ev_fw_adapter import framework_lane
        ctrl = Path(tempfile.mkdtemp(prefix="runnerlc-fw-")) / "ev1"
        ctrl.mkdir(parents=True)
        with framework_lane(ctrl / "output", lambda body: "stub", ctrl / "fw") as lane:
            try:
                raise RuntimeError("fw-gate-original")
            except RuntimeError as exc:
                raise exc
    except RuntimeError:
        pass
    finally:
        restore()
    incidents = list((ctrl / "fw").glob("incident-*"))
    scene_text = (incidents[0] / "scene.json").read_text() if incidents and (incidents[0] / "scene.json").is_file() else ""
    ok("C real framework gate captures scene before cleanup",
       bool(incidents) and "fw-gate-original" in scene_text,
       {"incidents": [p.name for p in incidents], "scene_head": scene_text[:120]})

    prefix = pre_fix_module()
    events, fake_sut, restore = install(prefix)
    try:
        rc, ctrl = run_main(prefix, fake_sut)
        ok("D pre-fix structure FAILS invariants (discriminating proof)",
           any(e.startswith("VIOLATION-http-after-exit:CCA_ANALYSIS_RESERVE") for e in events)
           and events.index("exit:None") < events.index("bounded:CCA_ANALYSIS_RESERVE"), events[:6])
    finally:
        restore()

    events, fake_sut, restore = install(ev1_lane_run, timeout_at="CCA_ANALYSIS_RESERVE")
    try:
        rc, ctrl = run_main(ev1_lane_run, fake_sut)
        ok("E HTTP timeout tolerated: turn completes, business continues",
           "http:CCA_EV1_VERIFY" in events and events[-1] == "exit:None"
           and not any(e.startswith("VIOLATION") for e in events), events[-4:])
    finally:
        restore()

    print(json.dumps({"checks": checks, "failures": failures}, indent=1, ensure_ascii=False))
    print(f"ev1-runner-lifecycle: PASS={len(checks) - failures} FAIL={failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
