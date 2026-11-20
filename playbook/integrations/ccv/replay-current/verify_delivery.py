"""Read-only verification of the completed R20 episode; never starts services or acquires actors."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess

ROOT = Path(__file__).resolve().parent
RUN = "rc1-rbtree-469d9982-fixed"
PREFIX = "469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01"
SUFFIX = "54d8cc04bc30ef2d009dfd1f31ce3f12bba2e03b"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(output):
    manifest_path = ROOT / "SOURCE-MANIFEST.json"
    source_tree = None
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        actual = {relative: sha(ROOT / relative) for relative in manifest["source_files_sha256"]}
        assert actual == manifest["source_files_sha256"], "frozen replay source changed"
        payload = "".join(f"{name}\0{digest}\n" for name, digest in sorted(actual.items())).encode()
        source_tree = hashlib.sha256(payload).hexdigest()
        assert source_tree == manifest["source_tree_sha256"]
    validation = json.loads((output / "delivery-validation.json").read_text())
    assert validation["result"] == "V_DELIVER"
    assert validation["native_terminal_exit"] == "_default/S_default"
    assert validation["prefix_framework_head"] == PREFIX
    assert validation["delivery_suffix_commit"] == SUFFIX
    assert validation["protected_bytes_unchanged"] is True
    assert validation["delivered_transition"]["native_result"]["state"]["state_id"] == "V_DELIVER"
    assert validation["exit_transition"]["native_result"]["state"]["state_id"] == "S_default"
    env = json.loads((output / "lane-env.json").read_text())
    workspace = Path(env["CCV_VERIFY_ROOT"]) / RUN
    cert_path = workspace / "proof/vst/cert.json"
    report_path = workspace / "proof/verify-report.md"
    assert cert_path.read_bytes() == (output / "cert.json").read_bytes()
    assert report_path.read_bytes() == (output / "verify-report.md").read_bytes()
    cert = json.loads(cert_path.read_text())
    scope = cert["scope"]
    expected = {"memory_safety", "leak_freedom", "lifecycle"}
    assert set(scope["requested_targets"]) == expected
    assert set(scope["properties_verified"]) == expected
    assert len(scope["functions_verified"]) == 9
    assert len(scope["goals"]) == 1 and scope["goals"][0]["id"] == "extra_goal_1"
    assert scope["goals"][0]["status"] == "proved"
    binding = json.loads((output / "delivery-overlay/pre-native-binding.json").read_text())
    for relative, digest in binding["protected_hashes_before"].items():
        assert sha(workspace / relative) == digest, relative
    source_binding = validation["source_binding"]
    assert source_binding["snapshot_git_head"] == PREFIX
    assert len(source_binding["overlay_files"]) == 3
    for item in source_binding["overlay_files"]:
        assert item["after_sha256"] == item["committed_sha256"]
    stop = json.loads((output / "delivery-suffix-stop.json").read_text())
    assert stop["stopped"] and stop["fsm_socket_closed"]
    for process in stop["processes"]:
        assert process["stopped"] and process["returncode"] is not None
        birth = subprocess.run(["ps", "-p", str(process["pid"]), "-o", "lstart="],
                               capture_output=True, text=True).stdout.strip()
        assert not birth or birth != process["birth"], process["pid"]
    database = sqlite3.connect(f"file:{Path(env['FSM_DATA_DIR'])}/store.db?mode=ro", uri=True)
    try:
        row = database.execute("SELECT stack_json FROM stacks WHERE session_id=? AND agent_id='main'",
                               (env["RC_REPLAY_SESSION"],)).fetchone()
        current = json.loads(row[0])[-1]
        assert (current["name"], current["current_state"]) == ("_default", "S_default")
        history = []
        for ident, content in database.execute("SELECT id,content FROM history WHERE emit='transition.commit.success'"):
            event = json.loads(content)
            if event.get("fsm_name") == "CCodeVerify" and event.get("from") == "V_VERIFIED" and event.get("to") == "V_DELIVER":
                history.append(ident)
        assert history, "no real delivery history commit"
    finally:
        database.close()
    audit = json.loads((workspace / "proof/evidence/axiom-audit.json").read_text())["payload"]
    assert audit["outside_allowed"] == [] and len(audit["actual_axioms_union"]) == 7
    targets = json.loads((workspace / "proof/evidence/target-evidence.json").read_text())["payload"]
    assert len(targets["entries"]) == 4
    assert all(item["status"] == "mechanically_proved" for item in targets["entries"])
    clean = subprocess.check_output(["git", "-C", str(workspace), "status", "--porcelain"], text=True)
    assert not clean, clean
    return {"result": "verified", "business_endpoint": "V_DELIVER", "post_exit": "_default/S_default",
            "delivery_history_ids": history, "prefix_framework": PREFIX, "delivery_suffix": SUFFIX,
            "cert_sha256": sha(cert_path), "report_sha256": sha(report_path),
            "protected_files_unchanged": len(binding["protected_hashes_before"]),
            "functions": 9, "proved_targets": sorted(expected), "extra_goal": "extra_goal_1",
            "actual_axioms": audit["actual_axioms_union"], "services_stopped": True,
            "mock_human_and_provider": True, "frozen_source_tree_sha256": source_tree,
            "scope": "external fixed phase driver plus real native transition/reviewer transport"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, default=ROOT / "results" / RUN)
    print(json.dumps(verify(parser.parse_args().results), ensure_ascii=False, indent=2))
