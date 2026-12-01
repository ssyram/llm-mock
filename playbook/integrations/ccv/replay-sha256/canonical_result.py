"""Attest actual native canonical review/history/kernel/cert and normal exit."""
import hashlib
import json
import shutil
import sqlite3
from collections import Counter

from rc_lane import CCV_HEAD, SNAPSHOT_DIR
from union_sources import ARCHIVE, FUNCTIONS, PROPERTY


def validate(session):
    ws, out = session.ws, session.lane.out
    assert session.state() == ("CCodeVerify", "V_DELIVER")
    cert_path = ws / "proof/vst/cert.json"
    cert = json.loads(cert_path.read_text())
    assert sorted(cert["scope"]["functions_verified"]) == sorted(FUNCTIONS)
    assert cert["scope"]["goals"][0]["property"] == PROPERTY
    assert sorted(cert["scope"]["requested_targets"]) == ["leak_freedom", "lifecycle", "memory_safety"]
    assert cert["scope"]["not_applicable"] == [{"id": "lifecycle", "reason_code": "main_lifecycle_not_applicable"}]
    assert cert["trust_conditions"]["admit_count"] == 0
    assert cert["trust_conditions"]["axioms_subset_of_baseline"]
    assert cert["trust_conditions"]["clight_src_binding"]
    retained = {}
    for name in ("rep_word_view.v", "spec_word_view.v", "lemmas_word_view.v", "goal_claims.v", "goals.v",
                 "verif_word_view_main.v", "verif_word_view_word_view_store_low.v", "verif_word_view_word_view_update.v"):
        assert (ws / "proof/vst" / name).read_bytes() == (ARCHIVE / "proof/vst" / name).read_bytes(), name
        retained[name] = True
    assert (ws / "input/src/word_view.i").read_bytes() == (ARCHIVE / "source-chain/run/input/src/word_view.i").read_bytes()
    assert not session.lane.cli(["git", "status", "--porcelain"]).stdout.strip()
    database = session.lane.data_dir / "store.db"
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as db:
        history = [{"id": r[0], "agent": r[1], "emit": r[2], "content": json.loads(r[3])}
                   for r in db.execute("SELECT id,agent_id,emit,content FROM history WHERE session_id=? ORDER BY id", (session.id,))]
    passes = [row for row in history if row["emit"] == "review.pass"]
    assert passes, "no real canonical review history"
    assert not [r for r in history if r["emit"] == "review.skipped"]
    for target in ("V_PROVE", "V_CONFIRM"):
        assert any(r["content"]["target"] == target for r in passes), target
    commits = [r for r in history if r["emit"] == "transition.commit.success" and r["agent"] == "main"]
    assert commits[-1]["content"]["to"] == "V_DELIVER"
    captures = [json.loads(p.read_text()) for p in sorted((out / "canonical-review-captures").glob("*.json"))]
    assert captures and all(c["mock"] and c["canonical_judge_session_id"] for c in captures)
    assert all(not c["historical_tool_result_replayed"] for c in captures)
    slots = 0
    for row in passes:
        detail = row["content"]["detail"]
        summaries = json.loads(detail) if detail.startswith("[") else [detail]
        slots += len(summaries)
        if row["content"]["target"] in {"V_PROVE", "V_CONFIRM"}:
            assert len(summaries) == 3, "canonical 3-reviewer aggregation not exercised"
    # 978+引擎下同一票可重复请求 judge（同会话双记）；旧 1:1 精确相等不再成立。
    # 保留本质断言：每个 pass 槽都有真实 judge、每个 capture 绑真实会话、无重复会话伪造。
    assert len(captures) >= slots, "fewer judge processes than canonical review summary slots"
    judge_sessions = {c["canonical_judge_session_id"] for c in captures}
    assert len(judge_sessions) >= slots, "fewer distinct judge sessions than review slots"
    events = [json.loads(line) for line in (out / "events.jsonl").read_text().splitlines()]
    assert not any(r.get("op") in {"soft-checks-fixed-mock", "soft-checks-skipped"} for r in events)
    assert any(r.get("op") == "canonical-transition" and r["target"] == "V_DELIVER" for r in events)
    (out / "canonical-history.json").write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n")
    exit_result = session.fsm.exit(session.id, "main", ws)
    final_state = session.state()
    assert final_state == ("_default", "S_default"), final_state
    result = {"result": "V_DELIVER", "after_native_exit": final_state, "native_exit": exit_result,
        "candidate": CCV_HEAD, "snapshot": str(SNAPSHOT_DIR), "scenario": "historical union word-view run2",
        "input_byte_equal": True, "retained_original_proof_bytes": retained, "source_clean": True,
        "current_cert_sha256": hashlib.sha256(cert_path.read_bytes()).hexdigest(),
        "evidence_level": "native canonical FSM client/hook + real hard gates + real canonical soft-review protocol with explicit local Mock reviewer + clean kernel + new cert",
        "soft_review_protocol_executed": True, "canonical_review_event_counts": dict(Counter(r["emit"] for r in history)),
        "actual_local_mock_judge_calls": len(captures), "canonical_review_passes": len(passes),
        "canonical_review_aggregation_attested": True,
        "human_approval_simulated": True, "live_business_model_started": False,
        "oc_model_host_full_chain_proved": False, "historical_tool_results_replayed": False}
    (out / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    shutil.copyfile(cert_path, out / "cert.json")
    shutil.copyfile(ws / "proof/verify-report.md", out / "verify-report.md")
    session.note(op="validated-canonical-current-delivery", result=result)
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
