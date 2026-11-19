#!/usr/bin/env python3
"""Fixture test for ev1_state_snapshot: WAL-uncheckpointed consistency.

Real product flow builds the DB (init/reserve/update), then a live writer
connection commits an extra edge WITHOUT closing (uncheckpointed WAL frames).
The module snapshot must see it (read-only SQL transaction reads committed WAL
frames); a crude file copy of callgraph.db alone must NOT -- reproducing the
attempt9 nodes7/edges0 failure mode honestly. A false witness is saved
verbatim; permissions/secret rules match the existing modules.
"""
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SUT = Path("/tmp/oc944/current-sut")
sys.path.insert(0, str(SUT / "scripts/tests"))
sys.path.insert(0, str(SUT / "scripts"))
from cca_v2_fixture import Fixture  # noqa: E402
from ev_fixture_gen import EV1_SOURCE  # noqa: E402
from ev1_state_snapshot import consistency_state, save_failure_snapshot  # noqa: E402

checks, failures = [], 0


def ok(name, condition, detail=""):
    global failures
    checks.append({"name": name, "ok": bool(condition), "detail": str(detail)[:200]})
    if not condition:
        failures += 1


def main():
    fixture = Fixture(functions=7, capacity=1, cap=3)
    ctrl = Path(tempfile.mkdtemp(prefix="ev1-snap-")) / "run"
    try:
        fixture.source.joinpath("input.c").write_text(EV1_SOURCE)
        env = {**fixture.env, "CCV_HOME": str(SUT)}
        state_cli = ["/opt/homebrew/bin/python3.11", str(SUT / "scripts/cca_state.py")]
        for args in (
                ["init", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                 "--source-root", str(fixture.source), "--operation", "snap-init"],
                ["reserve", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                 "--phase", "analysis", "--operation", "snap-s", "--max-in-one-batch", "3"]):
            proc = subprocess.run(state_cli + args, capture_output=True, text=True, env=env, timeout=60)
            ok(f"product CLI step ok: {args[0]}", proc.returncode == 0, proc.stderr[-120:])
        database = fixture.workspace / "_cca_analysis" / "callgraph.db"

        baseline = consistency_state(fixture.workspace)
        ok("consistent snapshot sees nodes/edges/tasks + revision after real writes",
           baseline.get("revision", 0) >= 2 and len(baseline.get("nodes") or []) == 7
           and len(baseline.get("edges") or []) == 9 and isinstance(baseline.get("tasks"), dict)
           and "unobserved" not in baseline,
           {k: baseline.get(k) for k in ("revision", "unobserved")})

        writer = sqlite3.connect(str(database), isolation_level=None)
        writer.execute("PRAGMA busy_timeout=10000")
        node_id, ordinal, payload = writer.execute(
            "SELECT node_id, ordinal, node_json FROM graph_nodes ORDER BY ordinal LIMIT 1").fetchone()
        next_ordinal = 1 + writer.execute("SELECT MAX(ordinal) FROM graph_nodes").fetchone()[0]
        writer.execute("BEGIN")
        writer.execute("INSERT INTO graph_nodes VALUES (?,?,?)",
                       (node_id + "-walprobe", next_ordinal, payload))
        writer.execute("COMMIT")
        wal = database.with_name(database.name + "-wal")
        ok("uncheckpointed WAL frame exists while the writer stays open",
           wal.is_file() and wal.stat().st_size > 0, wal.stat().st_size if wal.is_file() else 0)

        live = consistency_state(fixture.workspace)
        ok("module snapshot (ro SQL tx) SEES the uncheckpointed node",
           len(live.get("nodes") or []) == 8 and node_id + "-walprobe" in live.get("nodes"),
           len(live.get("nodes") or []))

        crude = Path(tempfile.mkdtemp(prefix="ev1-crude-")) / "callgraph.db"
        shutil.copyfile(database, crude)
        copied = sqlite3.connect(f"file:{crude}?mode=ro", uri=True)
        copied_rows = copied.execute("SELECT COUNT(*) FROM graph_nodes").fetchone()[0]
        copied.close()
        ok("crude db-file copy MISSES the WAL frame (the attempt9 failure mode)",
           copied_rows == 7, copied_rows)
        writer.close()

        missing = consistency_state(ctrl / "nowhere")
        ok("missing owner DB stays unobserved, never fabricated",
           missing.get("unobserved") and "nodes" not in missing, missing.get("unobserved"))

        witness = {"one_scc_seven_at_merge": False, "segments": [{"scc_sizes": [7], "coverage_complete": False}]}
        saved = save_failure_snapshot(ctrl, fixture.workspace, witness=witness)
        document = json.loads(Path(saved["file"]).read_text())
        ok("failure snapshot saved with the FALSE witness kept verbatim",
           document["merge_witness"] == witness and document["snapshot"].get("revision") is not None,
           document["merge_witness"])
        ok("snapshot dir/file permissions 0700/0600",
           (Path(saved["dir"]).stat().st_mode & 0o777) == 0o700
           and (Path(saved["file"]).stat().st_mode & 0o777) == 0o600)
        ok("no secret material inside the snapshot",
           "synthetic-test-credential" not in Path(saved["file"]).read_text())
    finally:
        fixture.close()
    print(json.dumps({"checks": checks, "failures": failures}, indent=1, ensure_ascii=False))
    print(f"ev1-state-snapshot: PASS={len(checks) - failures} FAIL={failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
