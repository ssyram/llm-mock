#!/usr/bin/env python3
"""EV1 real-OC scenario: S3 in-flight, add A->S/B->S edges, live-SCC merges 7,
kill only the original S via the production accept pipeline.

Subclasses the SUT's own CampaignScenario (read-only import); every tool call is
issued by the real OC Main/worker agents against production CLIs. Edge targets
come from ev-anchor-map on this run's own init response -- never literals.
"""
import json
import os
import sys
import threading
from pathlib import Path

_SUT = os.environ.get("OC_MOCK_PRODUCT", "/tmp/oc-ev5829-sut/current-sut")
sys.path.insert(0, str(Path(_SUT) / "scripts" / "tests"))
sys.path.insert(0, str(Path(_SUT) / "scripts"))
from cca_v2_oc_scenario import ANALYSIS_REPORT, CampaignScenario  # noqa: E402
from ev1_child_scope import ChildScopeMixin  # noqa: E402

from ev1_scenario_helpers import (DECLARED_REFUSALS, GATE_REJECTION_MARKS,
                                   StepRejected, _last_tool_text, edge_input,
                                   scenario_identity, witness_queries)




class Ev1Scenario(ChildScopeMixin, CampaignScenario):
    def __init__(self):
        super().__init__()
        self.done["CCA_EV1_VERIFY"] = threading.Event()
        self.roles = None               # runner sets this from the run's init response
        self.order = "A-first"          # V1-order-A-first / V2-order-B-first
        self.replay_before_kill = False # V3-replay-before-kill: same op id + identical input re-send
        self.first_rejection = None     # verbatim first unexpected rejection (guard)
        self.refusals_observed = []     # declared refusals that legally continued
    def _last_action_command(self):
        action = self.actions[-1] if self.actions else None
        arguments = (action or {}).get("arguments") or {}
        return arguments.get("command", "") if (action or {}).get("tool") == "bash" else f"<{(action or {}).get('tool')}>"

    def _guard(self, request):
        """Result-aware bounded step gate: validate the newest real toolResult
        BEFORE any further step. Expected-success steps rejected or errored by
        the product stop the scenario permanently with the verbatim first error;
        declared-refusal steps record the refusal and continue (repair path).
        Evidence-only: reads the transcript; never edits commands or permissions."""
        if self.first_rejection is not None or not self.actions:
            return
        tool_count = sum(1 for m in request.get("messages", []) if m.get("role") == "tool")
        if tool_count <= getattr(self, "_guarded_tool_count", 0):
            return
        text = _last_tool_text(request)
        if text is None:
            return
        self._guarded_tool_count = tool_count
        rejected = all(mark in text for mark in GATE_REJECTION_MARKS[:2]) or GATE_REJECTION_MARKS[2] in text
        errored = False
        if not rejected and text.lstrip().startswith(("{", "[")):
            try:
                document = json.loads(text)
            except ValueError:
                document = None
            errored = isinstance(document, dict) and document.get("status") == "error"
        if not (rejected or errored):
            return
        command = self._last_action_command()
        # Expected refusals are legal ONLY at these explicit operation positions
        # (wrong-phase probes); the product refuses them either as a gate
        # rejection or as a policy error receipt -- both are the same refusal.
        if any(needle in command for needle in DECLARED_REFUSALS) and (rejected or errored):
            self.refusals_observed.append({"command": command, "verbatim": text[:1000]})
            return
        self.first_rejection = {"step_command": command, "verbatim": text[:1000],
                                "kind": "gate_rejection" if rejected else "product_error"}
        raise StepRejected(self.first_rejection["verbatim"])

    def _identity(self, request):
        return scenario_identity(self, request)

    def _witness_queries(self, request):
        return witness_queries(self, request)

    def _documents(self, request):
        """Parsed tool documents with result_ref envelopes followed -- the
        A_LOOP handbook's own consumption face (Read result_ref.path first)."""
        for result in self._json_results(request):
            ref = result.get("result_ref") if isinstance(result, dict) else None
            if isinstance(ref, dict) and ref.get("path"):
                try:
                    yield json.loads(Path(ref["path"]).read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
            else:
                yield result

    def _continuation(self, request, function, direction):
        token_key = direction[:-1] + "_next_after"
        for result in reversed(list(self._documents(request))):
            row = result.get("function") or {}
            if row.get("id") == function and result.get("direction") == direction and token_key in result:
                token = result.get(token_key)
                if token:
                    return self._state_command(
                        f"callgraph {self._identity(request)} --function {function} --direction {direction} --limit 2 --after {token}")
                break
        return self._tool("fsm_fsm_get_state", {})

    def _spawn_once(self, request, label, operation):
        """One production agent call per FIRST non-replay non-empty dispatch of
        this operation; the private prompt carries the batch's REAL task id so
        each child's dispatch scope reconstructs deterministically from its own
        transcript. Echoes/replays/empty batches never re-spawn."""
        spawned = self.__dict__.setdefault("spawned_tasks", set())
        for result in reversed(self._json_results(request)):
            if result.get("operation") != operation:
                continue
            batch = next((b for b in result.get("batches") or [] if b.get("task_id")), None)
            if (batch and not result.get("replayed") and batch["task_id"] not in spawned
                    and not spawned.add(batch["task_id"])):
                return self._tool("agent", {"description": "CCA scripted batch",
                                            "prompt": f"{label} task={batch['task_id']}", "subagent_type": "general",
                                            "cwd": batch.get("cwd") or str(self.lane.workspace)})
            break
        return self._tool("fsm_fsm_get_state", {})

    def _update_step(self, request, edge_id, caller, callee, operation):
        payload = json.dumps(edge_input(edge_id, caller, callee))
        # A_LOOP Write whitelist: only _cca_analysis/{intent,goal,self-check,
        # open-questions,prepare/*,incidents/*,local-playbook,tasks/*/draft/*};
        # incidents/ matches the owner's pre-verified update-input example.
        path = self.lane.workspace / "_cca_analysis" / "incidents" / f"{edge_id}.json"
        return [self._write(path, payload),
                self._state_command(f"update {self._identity(request)} --input {path} --operation {operation}")]

    def begin_task_cycle(self):
        """Reset the MAIN verify round only; child labels are scoped per real
        task identity (ev1_child_scope), so each spawned child starts fresh."""
        self.position.pop("CCA_EV1_VERIFY", None)
        self.done["CCA_EV1_VERIFY"] = threading.Event()

    def _steps(self, label, request):
        if label == "CCA_ANALYSIS_RESERVE" and self.roles:
            updates = (("ev1-a", self.roles["A"][1], "ev1-add-a"), ("ev1-b", self.roles["B"][1], "ev1-add-b"))
            if self.order == "B-first":
                updates = (updates[1], updates[0])
            merge = []
            for edge_id, member, operation in updates:
                merge += self._update_step(request, edge_id, member, self.roles["S"][0], operation)
                merge += self._witness_queries(request)
            if self.replay_before_kill:  # V3: same op id + identical input re-send
                merge += self._update_step(request, updates[0][0], updates[0][1], self.roles["S"][0], updates[0][2])
            return [self._tool("fsm_fsm_get_state", {}),
                    self._state_command(f"reserve {self._identity(request)} --phase:eqclass --operation ev1-blocked-x"),
                    self._state_command(f"reserve {self._identity(request)} --phase:analysis --operation ev1-reserve-s --max-in-one-batch 3"),
                    *merge,
                    lambda: self._spawn_once(request, "CCA_ANALYSIS_CHILD_WRITE", "ev1-reserve-s")]
        if label == "CCA_ANALYSIS_CHILD_WRITE" and self.roles:
            # cold start: a fresh child has NO FSM constants yet -- bootstrap
            # through the supported get_state; package-dependent steps are only
            # constructed once this child's own constants are in ITS transcript
            state = self._scoped_const(request)
            if state is None:
                return [self._tool("fsm_fsm_get_state", {})]
            task_dir = state["const_vars"].get("task_dir")
            prefix = (task_dir + "/") if task_dir else ""
            package = sorted((Path(task_dir) / "inputs").glob("target-*.json")) if task_dir else []
            steps = [self._tool("fsm_fsm_get_state", {})]
            for path in package:
                document = json.loads(path.read_text(encoding="utf-8"))
                steps.append(self._write(Path(prefix + document["draft_file"]),
                                         ANALYSIS_REPORT.replace("oc-fixture", document["target"]["name"])))
            steps.append(self._write(Path(prefix + "findings.json"), '{"edges":[]}'))
            # the real accept gate blocks without the ring's common draft at the
            # task root; production template face (cca_bench report_templates)
            from cca_bench.scenarios.report_templates import scc_invariant_yaml
            steps.append(self._write(Path(prefix + "scc-invariant.yaml"),
                                     scc_invariant_yaml(max(1, len(package)), Path(task_dir).name if task_dir else "task")))
            return steps
        if label == "CCA_EV1_VERIFY":
            # scc-members/get-next are NOT whitelisted for main in A_LOOP and are
            # not part of the EV1 obligation op_sequence; the legal merge
            # observation surface is the whitelisted callgraph command, and the
            # followup/complete receipts carry the filter/kill face.
            # slot1/batch3 cannot fit A|B (4 targets) in one task: the legal
            # accumulation is reserve -> (real child completion frees the slot)
            # -> reserve again; cumulative dispatches must exclude S, never
            # repeat, and together cover exactly A|B.
            # round is FROZEN at drive start from already-spawned followup
            # batches: deriving it from raw receipts mid-drive flips the branch
            # and eats the current round's spawn at the same position index
            if self.position.get("CCA_EV1_VERIFY", 0) == 0:
                spawned = self.__dict__.get("spawned_tasks", set())
                self.__dict__["_verify_round"] = sum(
                    1 for op in ("ev1-followup-1", "ev1-followup-2")
                    if any(r.get("operation") == op and not r.get("replayed")
                           and any(b.get("task_id") in spawned for b in r.get("batches") or [])
                           for r in self._json_results(request)))
            step = self.__dict__.get("_verify_round", 0)
            steps = [self._tool("fsm_fsm_get_state", {}),
                     self._state_command(f"callgraph {self._identity(request)} --function {self.roles['S'][0]} --direction callers --limit 16")]
            def _latest_task_id():
                for result in reversed(self._json_results(request)):
                    if result.get("batches"):
                        return result["batches"][0]["task_id"]
                return "unknown-task"

            if step == 0:
                steps.append(self._state_command(f"reserve {self._identity(request)} --phase:analysis --operation ev1-followup-1"))
                steps.append(lambda: self._spawn_once(request, "CCA_ANALYSIS_CHILD_WRITE", "ev1-followup-1"))
                steps.append(lambda: self._state_command(f"get-task-status {self._identity(request)} --task-id {_latest_task_id()}"))
            elif step == 1:
                steps.append(self._state_command(f"reserve {self._identity(request)} --phase:analysis --operation ev1-followup-2"))
                steps.append(lambda: self._spawn_once(request, "CCA_ANALYSIS_CHILD_WRITE", "ev1-followup-2"))
                steps.append(lambda: self._state_command(f"get-task-status {self._identity(request)} --task-id {_latest_task_id()}"))
            else:
                # final probe: with every batch finished the slot rests and the
                # reserve face must echo empty (no batches) -- the loop's terminal
                steps.append(self._state_command(f"reserve {self._identity(request)} --phase:analysis --operation ev1-final-probe"))
            steps.append(self._state_command(f"complete {self._identity(request)} --phase:analysis --deliverable functions"))
            return steps
        return super()._steps(label, request)
