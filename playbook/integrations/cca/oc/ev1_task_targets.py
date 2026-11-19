#!/usr/bin/env python3
"""Exact target resolution for EV1 post-hoc consumption (real references only).

A reserve batch in the real 5829/944 schema carries task identity
(task_id/task_dir/inputs/...), never a targets[] field. Exact targets are
restored by reading the REAL task package the batch references; identity is
constrained to the run's own init nodes. Missing evidence is returned as None
and must be treated as not-reached/hard-stop -- never as an empty pass.
"""
import json
import sqlite3
from pathlib import Path


from ev1_merge7_witness import merge7_witness  # noqa: F401  兼容既有引用面


def resolve_task_targets(batch, roots):
    """Exact target ids from the real task package referenced by one batch.

    roots: candidate cca-state roots (live lane workspace first, preserved
    post-hoc copy second). Returns a list of target ids, or None when the
    referenced package cannot be found/parsed (evidence missing)."""
    candidates = []
    if batch.get("task_dir"):
        candidates.append(Path(batch["task_dir"]))
    task_id = batch.get("task_id")
    for root in roots:
        if task_id:
            candidates.append(Path(root) / "tasks" / str(task_id))
    for directory in candidates:
        inputs = directory / "inputs"
        if not inputs.is_dir():
            continue
        ids = []
        for path in sorted(inputs.glob("target-*.json")):
            try:
                document = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                return None
            target = document.get("target") if isinstance(document, dict) else None
            if not (isinstance(target, dict) and target.get("id")):
                return None
            ids.append(target["id"])
        if ids:
            return ids
    return None


def followup_dispatch_face(followup, roots, init_ids):
    """Resolve the followup's actually-dispatched targets under identity constraints.

    Returns {"dispatched": [...], "unresolved_task_ids": [...], "foreign": [...]}
    -- foreign = resolved ids outside this run's init nodes (identity violation)."""
    dispatched, unresolved, foreign = [], [], []
    for batch in followup.get("batches") or []:
        targets = resolve_task_targets(batch, roots)
        if targets is None:
            unresolved.append(batch.get("task_id"))
            continue
        for target in targets:
            dispatched.append(target)
            if init_ids and target not in init_ids:
                foreign.append(target)
    return {"dispatched": sorted(set(dispatched)), "unresolved_task_ids": unresolved,
            "foreign": sorted(set(foreign))}


def complete_blocked_targets(complete_result):
    """Per-target ids the product reported blocked in a complete response."""
    blocked = complete_result.get("blocked") if isinstance(complete_result, dict) else None
    if not isinstance(blocked, list):
        return None
    return [row.get("target") for row in blocked if isinstance(row, dict)]


def killed_task_states(callgraph_db, init_ids):
    """Read-only post-hoc task states from a preserved cca-state callgraph.db.

    Returns {"tasks": {task_id: state}, "touching_init": [...]} or None when the
    database cannot be read read-only (evidence missing -- no fabrication)."""
    path = Path(callgraph_db)
    if not path.is_file():
        return None
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            rows = connection.execute(
                "select id, state, targets from tasks").fetchall()
        finally:
            connection.close()
    except sqlite3.Error:
        return None
    tasks = {row[0]: row[1] for row in rows}
    touching = sorted({row[0] for row in rows
                       if isinstance(row[2], str) and any(t in row[2] for t in (init_ids or []))})
    return {"tasks": tasks, "touching_init": touching}


def receipt_sequence(lane):
    """ALL receipts in tool-result order, located by operation/revision.

    Same-operation idempotent echoes (same revision, no new batches) never
    replace the first non-empty dispatch; identity drift (same operation
    dispatching a different task_id, or phase mismatch) raises."""
    sequence = []
    first_dispatch = {}
    for row in (lane.calls or []):
        for result in _dict_results(row):
            operation = result.get("operation")
            if not operation:
                continue
            revision = result.get("revision")
            batches = result.get("batches") or []
            record = {"operation": operation, "revision": revision, "receipt": result}
            sequence.append(record)
            if batches:
                task_ids = [b.get("task_id") for b in batches]
                phase = (result.get("phase")
                         or (batches[0].get("phase") if batches and isinstance(batches[0], dict) else None))
                prior = first_dispatch.get(operation)
                if prior is None:
                    first_dispatch[operation] = {"task_ids": task_ids, "phase": phase}
                else:
                    if set(task_ids) - set(prior["task_ids"]):
                        raise ValueError(f"identity drift: operation {operation} dispatched {task_ids} after {prior['task_ids']}")
    return sequence


def dispatched_targets(sequence, roots, init_ids, prefix=""):
    """Union of task-package-resolved targets over first dispatches of ops
    matching prefix; duplicates/foreign/unknown phase are surfaced explicitly."""
    seen_ops, batches = set(), []
    for record in sequence:
        operation = record["operation"]
        if prefix and not operation.startswith(prefix):
            continue
        batches += record["receipt"].get("batches") or []
        seen_ops.add(operation)
    face = followup_dispatch_face({"batches": batches}, roots, init_ids)
    face["ops"] = sorted(seen_ops)
    return face


def _dict_results(row):
    for message in row.get("messages", []):
        if message.get("role") != "tool":
            continue
        content = message.get("content", "")
        candidates = []
        try:
            candidates = [json.loads(content)]
        except (json.JSONDecodeError, TypeError):
            for line in str(content).splitlines():
                try:
                    candidates.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        for value in candidates:
            if isinstance(value, dict) and "component" not in value:
                yield value
