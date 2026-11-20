"""Attest only freshly generated current delivery facts, not archival PASS text."""
import hashlib
import json
import shutil

from rc_lane import CCV_HEAD, SNAPSHOT_DIR
from union_sources import ARCHIVE, FUNCTIONS, PROPERTY


def validate(session):
    ws, out = session.ws, session.lane.out
    if session.state() != ("CCodeVerify", "V_DELIVER"):
        raise AssertionError("actual FSM not at delivery endpoint")
    cert_path = ws / "proof/vst/cert.json"
    report_path = ws / "proof/verify-report.md"
    if not report_path.is_file():
        report_path = ws / "verify-report.md"
    cert = json.loads(cert_path.read_text())
    scope = cert["scope"]
    if sorted(scope["functions_verified"]) != sorted(FUNCTIONS):
        raise AssertionError("current cert function exact-set mismatch")
    if scope["goals"][0]["property"] != PROPERTY:
        raise AssertionError("original full-domain property changed")
    if sorted(scope["requested_targets"]) != ["leak_freedom", "lifecycle", "memory_safety"]:
        raise AssertionError("original target set changed")
    if {row["id"] for row in scope["not_applicable"]} != {"lifecycle"}:
        raise AssertionError("original main lifecycle N/A changed")
    retained = {}
    for name in ("rep_word_view.v", "spec_word_view.v", "lemmas_word_view.v", "goal_claims.v", "goals.v",
                 "verif_word_view_main.v", "verif_word_view_word_view_store_low.v", "verif_word_view_word_view_update.v"):
        same = (ws / "proof/vst" / name).read_bytes() == (ARCHIVE / "proof/vst" / name).read_bytes()
        if not same:
            raise AssertionError(f"original semantic/body source changed: {name}")
        retained[name] = same
    input_equal = (ws / "input/src/word_view.i").read_bytes() == (ARCHIVE / "source-chain/run/input/src/word_view.i").read_bytes()
    if not input_equal:
        raise AssertionError("original input bytes changed")
    status = session.lane.cli(["git", "status", "--porcelain"]).stdout
    if status.strip():
        raise AssertionError(f"delivered workspace is dirty: {status}")
    events = [json.loads(line) for line in (out / "events.jsonl").read_text().splitlines()]
    positives = [row for row in events if row.get("op") == "transition-success"]
    targets = [row["target"] for row in positives]
    if targets[-3:] != ["V_CONFIRM", "V_VERIFIED", "V_DELIVER"]:
        raise AssertionError("current successful delivery tail missing")
    for target in ("V_PROVE", "V_CONFIRM", "V_VERIFIED", "V_DELIVER"):
        matching = [row for row in events if row.get("op") == "hard-checks" and row["target"] == target]
        if not matching or not all(check["passed"] for check in matching[-1]["results"]):
            raise AssertionError(f"actual current successful hard check receipt missing: {target}")
    head = session.lane.cli(["git", "rev-parse", "HEAD"]).stdout.strip()
    result = {"result": "V_DELIVER", "scenario": "union-word-view historical run2 autonomous fallback",
              "sha256_result": "BLOCKED: kernel-closed original-borrow/current-wf incompatibility",
              "candidate": CCV_HEAD, "snapshot": str(SNAPSHOT_DIR), "workspace_head": head,
              "input_byte_equal": input_equal, "retained_original_proof_bytes": retained,
              "current_successful_transitions": targets, "historical_tool_results_replayed": False,
              "human_approval_simulated": True, "live_business_model_started": False,
              "evidence_level": "real-command-layer-FSM/current-hard-gates/kernel/cert; fixed Mock semantic reviewers",
              "oc_model_host_full_chain_proved": False, "source_clean": not status.strip(),
              "current_cert_sha256": hashlib.sha256(cert_path.read_bytes()).hexdigest()}
    (out / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    shutil.copyfile(cert_path, out / "cert.json")
    if report_path.is_file():
        shutil.copyfile(report_path, out / "verify-report.md")
    session.note(op="validated-current-delivery", result=result)
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
