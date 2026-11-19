"""Full-loop and adversarial trajectory assertions."""
import json
import types

checks, failures = [], 0


def ok(name, condition, detail=""):
    global failures
    checks.append({"name": name, "ok": bool(condition), "detail": str(detail)[:200]})
    if not condition:
        failures += 1


def _reserve_receipts(observed):
    found = {}
    for call in observed["calls"]:
        for message in call.get("messages", []):
            if message.get("role") != "tool":
                continue
            try:
                row = json.loads(message["content"])
            except ValueError:
                continue
            if (isinstance(row, dict) and "batches" in row and not row.get("replayed")
                    and row.get("operation") in ("ev1-reserve-s", "ev1-followup-1", "ev1-followup-2", "ev1-final-probe")):
                found[row["operation"]] = row
    return found


def run_checks(run_full_loop):
    run = run_full_loop()
    reserves = _reserve_receipts(run)
    s_task = (reserves["ev1-reserve-s"]["batches"] or [{}])[0].get("task_id")
    a_task = (reserves["ev1-followup-1"]["batches"] or [{}])[0].get("task_id")
    b_task = (reserves["ev1-followup-2"]["batches"] or [{}])[0].get("task_id")
    ok("full loop green through the REAL runner main (exit 0)", run["rc"] == 0, run["rc"])
    ok("spawn prompts carry each dispatched batch's REAL task identity, in order",
       [a["batch_task"] for a in run["agents"]] == [s_task, a_task, b_task]
       and all(a["prompt"].startswith("CCA_ANALYSIS_CHILD") for a in run["agents"]),
       [a["batch_task"] for a in run["agents"]])
    ok("claims bound each child to the dispatched task in FIFO order",
       [c["task_id"] for c in run["claims"]] == [s_task, a_task, b_task], [c["task_id"] for c in run["claims"]])

    def child_facts(sid, task_id):
        tx = run["child_tx"].get(sid, [])
        first = next((m["content"] for call in tx[:3] for m in call["messages"] if m.get("role") == "tool"), None)
        const = None
        try:
            const = json.loads(first) if first else None
        except ValueError:
            pass
        writes = sum(1 for call in tx for m in call["messages"]
                     if m.get("role") == "tool" and "Wrote file successfully" in str(m.get("content")))
        transitions = sum(1 for call in tx for m in call["messages"]
                          if m.get("role") == "tool" and "task_id" in str(m.get("content")))
        return {"cold_get_state": bool(const and isinstance(const.get("const_vars"), dict)
                                       and const["const_vars"].get("agent_id") == sid
                                       and const["const_vars"].get("task_dir")),
                "task_dir_is_own": bool(const and const.get("const_vars", {}).get("task_dir")
                                        and str(_reserve_task_dir(run, task_id)) == const["const_vars"].get("task_dir")),
                "writes": writes, "gate_receipts": transitions}

    def _reserve_task_dir(observed, task_id):
        for call in observed["calls"]:
            for m in call["messages"]:
                if m.get("role") != "tool":
                    continue
                try:
                    row = json.loads(m["content"])
                except ValueError:
                    continue
                for b in (row.get("batches") or []) if isinstance(row, dict) else []:
                    if b.get("task_id") == task_id:
                        return b.get("task_dir")
        return None

    facts = {sid: child_facts(sid, run["agents"][i]["batch_task"]) for i, sid in enumerate(run["child_tx"])}
    ok("every child cold-started through get_state into ITS OWN constants/task_dir",
       all(f["cold_get_state"] and f["task_dir_is_own"] for f in facts.values()), facts)
    ok("S/A/B each really wrote its own task's drafts (isolated transcripts)",
       all(facts[sid]["writes"] >= 3 for sid in facts), {sid: f["writes"] for sid, f in facts.items()})
    ok("three REAL gate executions: S, A batch, B batch (all accepted)",
       len(run["gates"]) == 3 and [g["receipt"].get("task_id") for g in run["gates"]] == [s_task, a_task, b_task]
       and all(g["receipt"].get("accepted") and g["receipt"].get("complete") for g in run["gates"]),
       [{"task": g["receipt"].get("task_id"), "accepted": g["receipt"].get("accepted")} for g in run["gates"]])
    label_seq = [e for e in run["events"] if e.startswith("bounded:")]
    ok("three child write rounds in order and no lane use after exit",
       [e.split(":")[1] for e in label_seq if e.endswith(":CCA_ANALYSIS_CHILD_WRITE")] == ["child-1", "child-2", "child-3"]
       and not any(e.startswith("VIOLATION") for e in run["events"]), [e for e in label_seq if "CHILD_WRITE" in e])

    def check(name):
        row = next((c for c in run["witness"]["checks"] if c["name"] == name), None)
        return row is not None and row["ok"], row["detail"] if row else "missing"

    for name in ("s3-inflight-batch", "merge-witness-init-3-2-2", "merge-witness-after-first-update-2-and-5",
                 "merge-witness-one-scc-seven-before-s-kill", "s-accepted-3", "s-killed-exactly-one-task",
                 "no-active-task-touches-s", "followup-accumulated-excludes-s-covers-ab-exactly-once",
                 "eqclass-wrong-phase-refusal-recorded", "all-dispatched-batches-finished",
                 "final-reserve-empty-slot-rests", "cca_ev1_followup_1-child-exists",
                 "cca_ev1_followup_1-write", "cca_ev1_followup_1-transition",
                 "cca_ev1_followup_2-child-exists", "cca_ev1_followup_2-write", "cca_ev1_followup_2-transition"):
        passed, detail = check(name)
        ok(f"runner check green: {name}", passed, detail)
    ok("slot sequence: occupied during S and each followup, resting at the final probe",
       all(reserves[op].get("active") == 1 and reserves[op].get("free_slots") == 0
           for op in ("ev1-reserve-s", "ev1-followup-1", "ev1-followup-2"))
       and not (reserves["ev1-final-probe"].get("batches") or [])
       and reserves["ev1-final-probe"].get("status") == "complete"
       and reserves["ev1-final-probe"].get("free_slots") == 1,
       {op: {k: row.get(k) for k in ("status", "active", "free_slots")} for op, row in reserves.items()})
    saved_witness = json.loads((run["ctrl"] / "merge7-witness.json").read_text())
    ok("independent merge7 witness SAVED before the S kill: one covered 7-member SCC",
       saved_witness["one_scc_seven_at_merge"]
       and [s["scc_sizes"] for s in saved_witness["segments"]] == [[2, 2, 3], [2, 5], [7]],
       [s["scc_sizes"] for s in saved_witness["segments"]])
    def _tool_rows():
        for call in run["calls"]:
            for message in call["messages"]:
                if message.get("role") != "tool":
                    continue
                try:
                    row = json.loads(message["content"])
                except ValueError:
                    continue
                if isinstance(row, dict):
                    yield row
    echoes = [row for row in _tool_rows() if row.get("replayed") is True and not row.get("batches")]
    ok("injected replay echo did NOT re-spawn or re-dispatch (still 3 agents)",
       len(echoes) >= 1 and len(run["agents"]) == 3, len(run["agents"]))

    scope_bug = run_full_loop({"scope_break": True})
    bug_child_tx = scope_bug["child_tx"].get("child-2", [])
    bug_writes = sum(1 for call in bug_child_tx for m in call["messages"]
                     if m.get("role") == "tool" and "Wrote file" in str(m.get("content")))
    ok("attempt11 bug (shared global position) stays red: A child does no work, A2 stays active",
       scope_bug["rc"] == 5 and bug_writes == 0
       and any("all-dispatched-batches-finished" in p for p in scope_bug["witness"]["problems"]),
       {"rc": scope_bug["rc"], "a_child_writes": bug_writes})
    empty_const = run_full_loop({"empty_const_at": "child-2"})
    ok("empty child constants never bootstrap a green cycle (no fabricated drafts/gate)",
       empty_const["rc"] == 5 and any("all-dispatched-batches-finished" in p for p in empty_const["witness"]["problems"])
       and len(empty_const["gates"]) == 1,
       {"rc": empty_const["rc"], "gates": [(g["receipt"].get("task_id", "")[5:13], g["receipt"].get("accepted")) for g in empty_const["gates"]]})
    reaped = run_full_loop({"complete_after_spawn": "child-2"})
    ok("a completed session's nudge never greens the transition (real toolResult required)",
       reaped["rc"] == 5 and any("cca_ev1_followup_1-transition" in p for p in reaped["witness"]["problems"])
       and len(reaped["gates"]) == 1, {"rc": reaped["rc"], "gates": len(reaped["gates"])})
    drop_b = run_full_loop({"drop_spawns": ["ev1-followup-2"]})
    ok("missing B-batch agent spawn must end red with the child-exists first failure",
       drop_b["rc"] == 5 and any("cca_ev1_followup_2-child-exists" in p for p in drop_b["witness"]["problems"])
       and len(drop_b["agents"]) == 2, {"rc": drop_b["rc"], "agents": len(drop_b["agents"])})
    refused = run_full_loop({"agent_refuse_at": 2})
    ok("host-refused agent spawn is an unexpected first failure (red, not a skip)",
       refused["rc"] == 5 and len(refused["agents"]) == 1
       and any("step-guard-first-rejection" in p or "verify" in p or "child-exists" in p
               for p in refused["witness"]["problems"]), {"rc": refused["rc"], "agents": len(refused["agents"])})
    bad_cwd = run_full_loop({"bad_cwd_at": 2})
    ok("spawn with a cwd that is not the dispatched batch's own is refused and red",
       bad_cwd["rc"] == 5 and len(bad_cwd["agents"]) == 1, {"rc": bad_cwd["rc"], "agents": len(bad_cwd["agents"])})
    gate_skip = run_full_loop({"skip_gates_after": 2})
    ok("skipped B-batch child gate must end red (unfinished batch + slot unresting)",
       gate_skip["rc"] == 5 and any("all-dispatched-batches-finished" in p for p in gate_skip["witness"]["problems"])
       and any("final-reserve-empty-slot-rests" in p for p in gate_skip["witness"]["problems"])
       and (gate_skip["ctrl"] / "business-snapshot-consistent" / "consistent-state.json").is_file(),
       {"rc": gate_skip["rc"], "gates": len(gate_skip["gates"])})

    from ev1_task_targets import receipt_sequence, dispatched_targets
    from ev_offline_fixture import INIT_RESPONSE
    init_ids = {n["id"] for n in INIT_RESPONSE["nodes"]}
    empty_echo = types.SimpleNamespace(calls=[
        {"messages": [{"role": "tool", "content": json.dumps({"operation": "ev1-followup-1", "revision": 5,
                                                              "status": "reserved", "batches": [{"task_id": "t-a"}]})}]},
        {"messages": [{"role": "tool", "content": json.dumps({"operation": "ev1-followup-1", "revision": 5,
                                                              "status": "reserved", "batches": []})}]}])
    ok("R empty echo does not erase the first non-empty dispatch",
       len(receipt_sequence(empty_echo)) == 2
       and dispatched_targets(receipt_sequence(empty_echo), [], init_ids)["unresolved_task_ids"] == ["t-a"])
    drift = types.SimpleNamespace(calls=[
        {"messages": [{"role": "tool", "content": json.dumps({"operation": "ev1-followup-1", "batches": [{"task_id": "t-a"}]})}]},
        {"messages": [{"role": "tool", "content": json.dumps({"operation": "ev1-followup-1", "batches": [{"task_id": "t-b"}]})}]}])
    try:
        receipt_sequence(drift)
        ok("R identity drift hardfails", False, "no raise")
    except ValueError:
        ok("R identity drift hardfails", True)

    print(json.dumps({"checks": checks, "failures": failures}, indent=1, ensure_ascii=False))
    print(f"ev1-runner-full-loop: PASS={len(checks) - failures} FAIL={failures}")
    return 0 if not failures else 1


