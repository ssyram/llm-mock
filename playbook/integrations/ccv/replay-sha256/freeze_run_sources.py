"""Freeze hashes of the actual finished canonical run without editing its inputs."""
import hashlib
import json
import sqlite3
from pathlib import Path

from canonical_host import HOOK
from canonical_mcp import CLIENT
from rc_lane import CCV_HEAD, SNAPSHOT_DIR, X86_RUNTIME

HERE = Path(__file__).resolve().parent
RUNTIME_FILES = (
    "run-canonical-union.sh", "canonical_union.py", "canonical_mcp.py", "canonical_driver.py",
    "canonical_host.py", "canonical_result.py", "mock_reviewer.py", "union_walk.py", "union_content.py",
    "union_summary.py", "union_sources.py", "union_contract.py", "union_finish.py", "union_axioms.py",
    "sha_session.py", "sha_proofs.py", "rc_lane.py", "rc_fsm.py", "rc_worker.py",
    "union_result.py", "rc_content.py", "sha_sources.py",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze():
    out = HERE / "results/s2-union-canonical"
    validation = json.loads((out / "validation.json").read_text())
    assert validation["result"] == "V_DELIVER" and validation["soft_review_protocol_executed"]
    assert (out / "full-run.exit").read_text().strip() == "0"
    start = (out / "full-run.log").stat().st_birthtime
    sources = []
    for name in RUNTIME_FILES:
        path = HERE / name
        assert path.stat().st_mtime <= start, f"runtime source changed after actual job started: {name}"
        sources.append({"path": name, "sha256": digest(path), "mtime": path.stat().st_mtime})
    data_dir = Path("/Users/ssyram/.ccv-mock-replay-sha256/lanes/s2-union-canonical/fsm")
    with sqlite3.connect(f"file:{data_dir/'store.db'}?mode=ro", uri=True) as db:
        last = db.execute("SELECT emit,content FROM history WHERE agent_id='main' ORDER BY id DESC LIMIT 1").fetchone()
        assert last[0] == "transition.commit.success" and json.loads(last[1])["to"] == "_fsm_exit"
        skills = [{"name": n, "registered_tree_hash": t} for n, t in db.execute("SELECT name,tree_hash FROM skills ORDER BY name")]
    result = {"candidate": CCV_HEAD, "snapshot": str(SNAPSHOT_DIR), "actual_job_log_created_at": start,
        "all_runtime_sources_unchanged_since_job_start": True, "runtime_sources": sources,
        "native_binaries": [{"path": str(p), "sha256": digest(p)} for p in
                            (Path(CLIENT), Path(HOOK), X86_RUNTIME / "oi/bin/mcp-server-fsm")],
        "registered_skills": skills, "actual_main_native_exit": json.loads(last[1]),
        "validation_sha256": digest(out / "validation.json"), "cert_sha256": digest(out / "cert.json"),
        "mock_reviewer_calls": validation["actual_local_mock_judge_calls"],
        "review_passes": validation["canonical_review_passes"]}
    target = HERE / "canonical-run-source-binding.json"
    if target.exists():
        target.read_bytes()
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print("Frozen", len(sources), "unchanged actual-run source hashes; actual native exit attested")


if __name__ == "__main__":
    freeze()
