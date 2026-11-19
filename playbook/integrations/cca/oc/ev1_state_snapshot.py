#!/usr/bin/env python3
"""Pre-exit consistency snapshot on the product's supported read surfaces.

The old crude file copy missed uncheckpointed WAL frames and could read the
wrong (empty) DB -- the attempt9 nodes7/edges0 inconsistency. This module reads
the OWNER workspace first, then the lane's preserved cca-state copy, each time
through a supported read-only SQL surface: service-owned (resident-shaped) DBs
via cca_runtime.committed_snapshot.read_snapshot, local DBs via
Authority.reading(). No CCA_RESIDENT_REQUIRED downgrade, no lock wait; missing
structure stays "unobserved" -- never fabricated. JSON summary only, 0700 dir/
0600 files, auth.token/sockets never read.
"""
import json
import os
import sqlite3
import time
from pathlib import Path


def _resident_shaped(database):
    connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    try:
        row = connection.execute(
            "SELECT 1 FROM graph_header WHERE key = 'cca_resident_shape'").fetchone()
        return row is not None
    except sqlite3.Error:
        return False
    finally:
        connection.close()


def consistency_state(roots):
    """First consistent nodes/edges/tasks+revision read across candidate roots."""
    roots = [roots] if isinstance(roots, (str, Path)) else list(roots or [])
    roots = [Path(root) for root in roots if root]
    record = {"workspace": str(roots[0]) if roots else None,
              "clock_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    for root in roots:
        for database in dict.fromkeys([root / "_cca_analysis" / "callgraph.db", root / "callgraph.db"]):
            if not database.is_file():
                continue
            wal = database.with_name(database.name + "-wal")
            entry = {"db": str(database),
                     "wal_present_bytes": wal.stat().st_size if wal.is_file() else 0}
            try:
                state, revision, source = _read_state(root, database)
                entry.update(revision=revision, source=source,
                             nodes=sorted(state.get("nodes") or {}),
                             edges=sorted(f"{edge.get('caller')}->{edge.get('callee')}"
                                          for edge in (state.get("raw_edges") or {}).values()
                                          if isinstance(edge, dict)),
                             tasks=({key: value.get("state") for key, value in state.get("tasks", {}).items()}
                                    if isinstance(state.get("tasks"), dict) else "unobserved"))
                record.update(entry)
                return record
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
                entry["unobserved"] = f"{type(exc).__name__}: {exc}"
                record.setdefault("attempted", []).append(entry)
    record.setdefault("unobserved", "no readable callgraph.db under any root")
    return record


def _read_state(root, database):
    if _resident_shaped(database):
        from cca_runtime import storage  # noqa: F401 -- binds third_party/callgraph on sys.path
        from cca_runtime.committed_snapshot import read_snapshot
        snapshot = read_snapshot(str(database))
        return snapshot["state"], snapshot["revision"], "cca_runtime.committed_snapshot.read_snapshot"
    from cca_runtime.storage import Authority
    workspace = root.parent if root.name in ("_cca_analysis", "cca-state") else root
    with Authority(workspace).reading() as tx:
        return tx.state, tx.revision, "cca_runtime.storage.Authority.reading"


def save_failure_snapshot(ctrl, roots, witness=None):
    """Write the consistent snapshot before exit; a false witness is kept as-is."""
    out = Path(ctrl) / "business-snapshot-consistent"
    out.mkdir(parents=True, mode=0o700)
    os.chmod(out, 0o700)
    payload = {"snapshot": consistency_state(roots), "merge_witness": witness}
    path = out / "consistent-state.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(path, 0o600)
    return {"dir": str(out), "file": str(path), "witness_saved": witness is not None}
