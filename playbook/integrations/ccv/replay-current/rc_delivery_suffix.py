"""Resume only the lawful V_VERIFIED delivery suffix with committed source binding."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3

os.environ["CCV_REPLAY_HEAD"] = "469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01"
from rc_lane import CCV_REPO, SNAPSHOT_DIR, Lane
from rc_fsm import FsmClient
from rc_gate_overlay import PREFIX, apply, git

RUN = "rc1-rbtree-469d9982-fixed"


def frame(lane):
    database = sqlite3.connect(f"file:{lane.data_dir}/store.db?mode=ro", uri=True)
    try:
        row = database.execute("SELECT stack_json FROM stacks WHERE session_id=? AND agent_id='main'",
                               (lane.env["RC_REPLAY_SESSION"],)).fetchone()
        return json.loads(row[0])[-1]
    finally:
        database.close()


def protected(lane):
    paths = [*sorted((lane.workspace / "proof/vst").rglob("*.v")),
             *sorted((lane.workspace / "proof/evidence").iterdir()),
             lane.workspace / ".ccv-config/ref-baseline"]
    return {str(path.relative_to(lane.workspace)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in paths if path.is_file()}


def save(path, value):
    if path.exists():
        old = path.read_bytes()
        prior = path.with_name(path.name + ".prior-" + hashlib.sha256(old).hexdigest())
        if prior.exists():
            prior.read_bytes()
        prior.write_bytes(old)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main(commit):
    lane = Lane(RUN, "R20 committed delivery-policy suffix; no proof replay")
    if not lane.workspace.is_dir():
        raise RuntimeError("existing verified R20 workspace is required; never re-enter")
    before = frame(lane)
    if (before.get("name"), before.get("current_state")) != ("CCodeVerify", "V_VERIFIED"):
        raise RuntimeError("delivery overlay requires the exact existing V_VERIFIED frame")
    if git(lane.workspace, "status", "--porcelain").strip():
        raise RuntimeError("verified workspace must be clean before the suffix")
    hashes = protected(lane)
    old_head = git(lane.workspace, "rev-parse", "HEAD").decode().strip()
    overlay = apply(lane, SNAPSHOT_DIR, CCV_REPO, commit)
    if frame(lane) != before or protected(lane) != hashes:
        raise RuntimeError("overlay unexpectedly changed frame/anchors/proof/evidence/ref copies")
    save(lane.out / "delivery-overlay/pre-native-binding.json", {
        "workspace_head_before": old_head, "frame_before": before,
        "protected_hashes_before": hashes, "protected_hashes_after_overlay": protected(lane),
        "ref_baseline_not_bumped": True, "source_binding": overlay})
    for name in ("owned-processes.json", "stop-evidence.json"):
        old = lane.out / "native-fsm" / name
        if old.exists():
            data = old.read_bytes()
            archive = lane.out / ("pre-suffix-native-" + name + "-" + hashlib.sha256(data).hexdigest())
            if archive.exists():
                archive.read_bytes()
            archive.write_bytes(data)
    try:
        lane.prepare()
        fsm = FsmClient(lane.data_dir, lane.out / "events.jsonl", timeout=3600, check_env=lane.env)
        session = lane.env["RC_REPLAY_SESSION"]
        delivered = fsm.transition_ok(session, "main", "V_DELIVER",
            f"real delivery suffix from committed {commit}; proof prefix {PREFIX}; no new assumptions", cwd=lane.workspace)
        after = frame(lane)
        if after.get("current_state") != "V_DELIVER" or protected(lane) != hashes:
            raise RuntimeError("delivery did not preserve the verified proof/evidence/ref bytes")
        for source, target in ((lane.workspace / "proof/vst/cert.json", lane.out / "cert.json"),
                               (lane.workspace / "proof/verify-report.md", lane.out / "verify-report.md")):
            data = source.read_bytes()
            if target.exists():
                target.read_bytes()
            target.write_bytes(data)
        exited = fsm.exit(session, "main", lane.workspace)
        current = frame(lane)
        if (current.get("name"), current.get("current_state")) != ("_default", "S_default"):
            raise RuntimeError("native canonical terminal exit did not pop the completed frame")
        report = {"result": "V_DELIVER", "native_terminal_exit": "_default/S_default",
                  "prefix_framework_head": PREFIX, "delivery_suffix_commit": commit,
                  "source_binding": overlay, "delivered_transition": delivered,
                  "exit_transition": exited, "protected_bytes_unchanged": True,
                  "mock_human_and_provider": True,
                  "evidence_level": "fixed command driver; real OpenCode hook/client/hard/soft/kernel/delivery"}
        save(lane.out / "delivery-validation.json", report)
        print(json.dumps({"result": "V_DELIVER", "native_exit": "_default", "source_suffix": commit}), flush=True)
        return 0
    except Exception as exc:
        save(lane.out / "delivery-suffix-failure.json", {"error": str(exc), "source_binding": overlay})
        raise
    finally:
        for name in ("owned-processes.json", "stop-evidence.json"):
            old = lane.out / "native-fsm" / name
            if old.exists():
                data = old.read_bytes()
                archive = lane.out / ("prior-native-" + name + "-" + hashlib.sha256(data).hexdigest())
                if archive.exists():
                    archive.read_bytes()
                archive.write_bytes(data)
        stopped = lane.stop()
        save(lane.out / "delivery-suffix-stop.json", stopped)
        save(lane.out / "workspace-ledger-final.json", {
            "log": git(lane.workspace, "log", "--oneline").decode(),
            "head": git(lane.workspace, "rev-parse", "HEAD").decode().strip()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fix-commit", required=True)
    raise SystemExit(main(parser.parse_args().fix_commit))
