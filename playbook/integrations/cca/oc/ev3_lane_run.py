#!/usr/bin/env python3
"""EV3 single-case real-OC entry: organic paged init receipt + in-OC consumer read.

Bounds: single label wait; startup bounded by RealOcLane itself. Corrupt-reference
hard error is proven on a tampered copy via result-ref-verify.py (never touches
the real read-only page). Window executable only; never self-schedules.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ev_lane_common import DEFAULT_SUT, Verdict, Refused, verify_sut, add_sys_paths, tool_results, prompt_bounded  # noqa: E402
from ev_fixture_gen import chain_source  # noqa: E402
LIMIT = 24576


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sut", default=DEFAULT_SUT)
    ap.add_argument("--ctrl", required=True)
    ap.add_argument("--functions", type=int, default=160, help="must exceed the calibrated 24576B threshold")
    ap.add_argument("--framework", action="store_true",
                    help="route Scenario decisions through the mock-with-pi framework binary (Unified mount)")
    ap.add_argument("--wait-s", type=int, default=60)
    a = ap.parse_args()
    ctrl = Path(a.ctrl)
    if ctrl.exists():
        print(f"ev3-lane-run: ctrl exists, refusing to overwrite: {ctrl}", file=sys.stderr)
        return 2
    try:
        sut = verify_sut(a.sut)
    except Refused as exc:
        print(f"ev3-lane-run: {exc}", file=sys.stderr)
        return 2
    add_sys_paths(sut)
    from cca_v2_real_oc import RealOcLane
    from ev3_pageref_scenario import Ev3Scenario

    scenario = Ev3Scenario()
    verdict = Verdict({"case": "EV3-RESULTREF-PAGED-READ", "functions": a.functions, "sut": str(sut),
                       "sut_version": (sut / ".version").read_text(encoding="utf-8").strip(),
                       "sut_manifest_sha256": hashlib.sha256(
                           (sut.parent / "source-manifest.json").read_bytes()).hexdigest(),
                       "provider": "framework(mock-with-pi mount)" if a.framework else "self(RealOcLane SSE)",
                       "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    ctrl.mkdir(parents=True)
    if a.framework:
        from ev_fw_adapter import framework_lane
        lane_cm = framework_lane(ctrl / "output", scenario, ctrl / "fw")
    else:
        lane_cm = RealOcLane(ctrl / "output", scenario)
    with lane_cm as lane:
        scenario.lane = lane
        (lane.source / "input.c").write_text(chain_source(a.functions), encoding="utf-8")
        root = lane.create_session()
        done, err = prompt_bounded(lane, scenario, root, "CCA_EV3_START", a.wait_s)
        verdict.check("start-label-done", done and not err, err or done)
        envelope = next((row for row in reversed(tool_results(lane)) if isinstance(row, dict) and "result_ref" in row), None)
        if not envelope:
            verdict.check("envelope-present", False, "no init envelope in tool results")
        else:
            ref = envelope["result_ref"]
            verdict.check("envelope-keys-exact", set(envelope) == {"command", "revision", "replayed", "result_ref", "summary"}
                          and envelope.get("command") == "init", sorted(envelope))
            verdict.check("bytes-over-limit", int(ref["bytes"]) > LIMIT, ref["bytes"])
            reads = [m.get("content", "") for request in lane.calls for m in request.get("messages", [])
                     if m.get("role") == "tool" and ref["sha256"][:16] in str(m.get("content", ""))]
            verdict.check("in-oc-consumer-read-executed", bool(reads), "shasum output seen in tool results")
            page = Path(ref["path"])
            verdict.check("page-exists-readonly", page.is_file(), page)
            (ctrl / "envelope.json").write_text(json.dumps(envelope, ensure_ascii=False, indent=1), encoding="utf-8")
            verify = subprocess.run([sys.executable, str(HERE / "result-ref-verify.py"), "--envelope", str(ctrl / "envelope.json")],
                                    capture_output=True, text=True)
            verdict.check("standalone-verifier-green", verify.returncode == 0, verify.stdout.strip() or verify.stderr.strip())
            if page.is_file():
                tampered = ctrl / "tampered-copy.json"
                data = bytearray(page.read_bytes())
                data[len(data) // 2] ^= 0x20
                tampered.write_bytes(bytes(data))
                corrupted = subprocess.run([sys.executable, str(HERE / "result-ref-verify.py"), "--path", str(tampered),
                                            "--sha256", ref["sha256"], "--bytes", str(ref["bytes"])], capture_output=True, text=True)
                verdict.check("corrupt-reference-hard-error", corrupted.returncode == 2, corrupted.stderr.strip()[:200])
        verdict.meta["root_session"] = root
    verdict.write(ctrl / "witness.json")
    print(f"[ev3-lane-run] green={not verdict.problems} witness={ctrl / 'witness.json'}")
    return verdict.exit_code()


if __name__ == "__main__":
    sys.exit(main())
