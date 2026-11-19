"""Offline runner prompt and tool transaction behavior for the full-loop regression."""
import json
import re
import subprocess
from pathlib import Path

from ev1_scenario_helpers import StepRejected


def make_runner_prompt(fixture, observed, child_tx, child_task, completed, echo_ops,
                       sabotage, env, state_cli, gate_cli, counter, echo_pending, lane_holder):
    def _receipts(transcript):
        for call in transcript:
            for message in call["messages"]:
                if message.get("role") != "tool":
                    continue
                try:
                    row = json.loads(message["content"])
                except ValueError:
                    continue
                if isinstance(row, dict):
                    yield row

    def _main_task_dirs():
        return {row["batches"][0].get("task_id"): row["batches"][0].get("task_dir")
                for row in _receipts(observed["calls"]) if row.get("batches")}

    def _current_task_dir():
        for row in reversed(list(_receipts(observed["calls"]))):
            if row.get("batches"):
                return row["batches"][0].get("task_dir")
        return None

    def _latest_batch_cwd():
        for row in reversed(list(_receipts(observed["calls"]))):
            if row.get("batches"):
                return row["batches"][0].get("cwd")
        return None

    def _state_receipt(session):
        if session == "root":
            const = {"session_id": "test-root", "agent_id": "main",
                     "task_dir": _current_task_dir(), "cca_workspace": str(fixture.workspace)}
        else:
            task_id = child_task.get(session)
            const = {} if sabotage.get("empty_const_at") == session else {
                "session_id": "test-root", "agent_id": session, "task_dir": _main_task_dirs().get(task_id),
                "cca_workspace": str(fixture.workspace)}
        return {"available_transitions": ["A_LOOP", "B_EXIT"], "const_vars": const}

    def _translate(command, op):
        keep, skip_next = [], False
        for token in command.split():
            if skip_next:
                skip_next = False
                continue
            if token in ("python3", '"$CCV_HOME/scripts/cca_state.py"') or token.startswith("$CCV_HOME"):
                continue
            if token == op:
                keep.append(op)
                continue
            keep.append(token)
        return keep

    def execute_step(step, session):
        tool = step["tool"]
        args = step.get("arguments") or {}
        sink = observed["calls"] if session == "root" else child_tx[session]
        if tool == "bash":
            command = args.get("command", "")
            m = re.search(r"cca_state\.py\"? (init|update|reserve|complete|callgraph|get-task-status|recover)", command)
            if not m:
                return f'{{"status": "error", "error": "offline lane cannot run: {command[:80]}"}}'
            proc = subprocess.run(state_cli + _translate(command, m.group(1)), capture_output=True, text=True,
                                  env={**env, "FSM_AGENT_ID": "main"}, timeout=120)
            result = proc.stdout.strip() or json.dumps({"status": "error", "error": proc.stderr[-200:]})
            try:
                receipt = json.loads(result)
            except ValueError:
                receipt = None
            if m.group(1) == "reserve":
                if isinstance(receipt, dict) and receipt.get("batches"):
                    echo_pending[receipt["operation"]] = receipt
            if m.group(1) == "get-task-status" and echo_pending:
                operation, original = echo_pending.popitem()
                if operation in echo_ops:  # replay echo lands after the spawn, never between reserve and spawn
                    sink.append({"messages": [{"role": "user", "content": "label"},
                                              {"role": "assistant", "content": ""},
                                              {"role": "tool", "content": json.dumps(
                                                  {"operation": operation, "revision": original.get("revision"),
                                                   "status": "reserved", "batches": [], "replayed": True})}],
                                 "tools": [{"name": "bash"}]})
            return result
        if tool == "write":
            path = Path(args.get("filePath", ""))
            if not path.is_absolute():
                path = fixture.workspace / path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(args.get("content", ""))
            return "Wrote file successfully."
        if tool == "fsm_fsm_get_state":
            return json.dumps(_state_receipt(session))
        if tool in ("agent", "Agent"):
            shaped = bool(args.get("description")) and bool(args.get("prompt")) and args.get("subagent_type") == "general"
            call_cwd = str(args.get("cwd", ""))
            if sabotage.get("bad_cwd_at") == len(observed["agents"]) + 1:
                call_cwd += "-corrupted"
            if not shaped or call_cwd != str(_latest_batch_cwd()):
                return json.dumps({"status": "error",
                                   "error": f"agent spawn refused: malformed args or cwd mismatch: cwd={call_cwd!r}"})
            if sabotage.get("agent_refuse_at") == len(observed["agents"]) + 1:
                return json.dumps({"status": "error", "error": "agent dispatch refused by host"})
            child = lane_holder["lane"].request("POST", "/session")
            sid = child["id"]
            spawn_task = re.search(r" task=(\S+)", args.get("prompt", ""))
            child_task[sid] = spawn_task.group(1) if spawn_task else None
            child_tx[sid] = []
            observed["agents"].append({"nth": len(observed["agents"]) + 1, "session": sid, "cwd": call_cwd,
                                       "prompt": args.get("prompt"), "batch_task": child_task[sid]})
            observed["claims"].append({"session": sid, "task_id": fixture.consume(sid)})
            observed["events"].append(f"claim:{sid}")
            spawn_label = "CCA_ANALYSIS_CHILD_WRITE" if args.get("prompt", "").startswith("CCA_ANALYSIS_CHILD_WRITE") else None
            if spawn_label:  # the real first model request of the new child, driven immediately
                drive(scenario_holder["scenario"], sid, spawn_label, child_tx[sid], first_user=args.get("prompt"))
            if sabotage.get("complete_after_spawn") == sid:
                completed.add(sid)  # host reaped it right after its spawn conversation
            return json.dumps({"session_id": sid})
        if tool == "fsm_fsm_try_transition" and args.get("target") == "B_EXIT" and session != "root":
            if sabotage.get("skip_gates_after") is not None and counter["gate_runs"] >= sabotage["skip_gates_after"]:
                observed["events"].append(f"gate-skipped:{session}")
                return json.dumps({"fsm": tool, "ok": True, "gate": "not-executed"})
            counter["gate_runs"] += 1
            proc = subprocess.run(gate_cli + ["batch", "--workspace", str(fixture.workspace)],
                                  capture_output=True, text=True,
                                  env={**env, "FSM_SESSION_ID": "test-root", "FSM_AGENT_ID": session}, timeout=120)
            receipt = json.loads(proc.stdout or "{}")
            observed["gates"].append({"session": session, "rc": proc.returncode, "receipt": receipt})
            observed["events"].append(f"gate:{session}:rc{proc.returncode}")
            return proc.stdout.strip()
        if tool.startswith("fsm_") or tool == "fsm_exit_fsm":
            return json.dumps({"fsm": tool, "ok": True})
        return json.dumps({"agent": tool})

    scenario_holder = {}

    def drive(scenario, session, label, transcript, first_user=None):
        if first_user is None and session in completed:
            transcript.append({"messages": [{"role": "user", "content": "You have not completed the task. Continue your work and return."}],
                               "tools": []})
            return "nudge-no-tools"
        prefix = ([{"role": "user", "content": first_user}] if first_user
                  else [{"role": "user", "content": "label"}])
        if first_user is None:
            transcript.append({"messages": [{"role": "user", "content": "label"},
                                            {"role": "assistant", "content": ""},
                                            {"role": "tool", "content": json.dumps(_state_receipt(session))}],
                               "tools": [{"name": "fsm"}]})
        if first_user is not None:
            transcript.append({"messages": [{"role": "user", "content": first_user}], "tools": []})
        for _ in range(112):
            tools = [] if session in completed else [{"name": "bash"}, {"name": "write"}]
            messages = []
            for call in transcript:
                messages += call["messages"]
            messages += [{"role": "user", "content": label if first_user is None else first_user}]
            value = scenario({"messages": messages, "tools": tools})
            if isinstance(value, str):
                return value
            result = execute_step(value, session)
            sink = observed["calls"] if session == "root" else child_tx[session]
            sink.append({"messages": [{"role": "user", "content": "label"},
                                      {"role": "assistant", "content": ""},
                                      {"role": "tool", "content": result}],
                         "tools": [{"name": value["tool"]}]})
        return "EXHAUSTED"

    def fake_prompt_bounded(lane, sc, session, label, timeout_s):
        observed["events"].append(f"bounded:{session}:{label}")
        sc.lane = lane
        lane_holder["lane"] = lane
        scenario_holder["scenario"] = sc
        transcript = observed["calls"] if session == "root" else child_tx.get(session, [])
        try:
            reply = drive(sc, session, label, transcript)
        except StepRejected as exc:
            return False, str(exc)  # provider-side first error surfaces to the runner
        if reply in ("phase script complete", "CCA campaign", "no scripted CCA action"):
            sc.done[label].set()
            return True, None
        return False, reply

    return fake_prompt_bounded
