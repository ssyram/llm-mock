#!/usr/bin/env python3
"""Runner-level full task-loop test: REAL ev1_lane_run.main + REAL CLI state.

Per-session transcripts mirror the OC: main and every spawned child keep
their OWN conversation; the agent executor immediately drives the new child's
REAL first model request (spawn prompt only, empty tool transcript), so the
scenario must cold-start each child through fsm_fsm_get_state into that
child's own constants, and S/A/B never share label positions. Child B_EXIT
transitions execute the REAL production gate under the child's identity after
the real claim face. No OC native process runs; nothing claims real OC
passage. Counterexamples (production shapes): shared-position scope break
(the attempt11 bug), empty child constants, a completed session's nudge,
dropped/refused/bad-cwd spawns, skipped gate, replay echo, identity drift
all stay red; transition greens require real toolResults, not done/nudges.
"""
import json
import re
import subprocess
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SUT = Path("/tmp/oc944/current-sut")
sys.path.insert(0, str(SUT / "scripts/tests"))
sys.path.insert(0, str(SUT / "scripts"))
import ev1_lane_run  # noqa: E402
from cca_v2_fixture import Fixture  # noqa: E402
from ev_fixture_gen import EV1_SOURCE  # noqa: E402
from ev1_runner_loop_checks import run_checks  # noqa: E402
from ev1_runner_loop_prompt import make_runner_prompt  # noqa: E402

checks, failures = [], 0


def run_full_loop(sabotage=None):
    sabotage = sabotage or {}
    fixture = Fixture(functions=7, capacity=1, cap=3)
    observed = {"events": [], "gates": [], "claims": [], "calls": [], "agents": [],
                "witness": None, "rc": None}
    child_tx, child_task, completed = {}, {}, set()
    echo_ops = sabotage.get("echo_ops", () if sabotage else ("ev1-followup-1",))
    try:
        fixture.source.joinpath("input.c").write_text(EV1_SOURCE)
        env = {**fixture.env, "CCV_HOME": str(SUT), "PYTHONDONTWRITEBYTECODE": "1",
               "FSM_SESSION_ID": "test-root", "FSM_AGENT_ID": "main"}
        state_cli = ["/opt/homebrew/bin/python3.11", str(SUT / "scripts/cca_state.py")]
        gate_cli = ["/opt/homebrew/bin/python3.11", str(SUT / "scripts/cca_gate.py")]
        counter = {"gate_runs": 0}
        echo_pending = {}

        class CLILane:
            def __init__(self, output, respond):
                self.output, self.respond = Path(output), respond
                self.calls = observed["calls"]
                self.active = False
                self.workspace = fixture.workspace
                self.source = fixture.source
                self.roster = []
                self.deployment = {"names": {"CCodeAnalyze-decoupled": "fsm-an",
                                             "CCodeEqClass-decoupled": "fsm-eq",
                                             "analyze-batch-decoupled": "fsm-ab"},
                                   "initial_vars": {"para_default": "1", "max_in_one_batch": "3"}}
                self.mock_server = None

            def __enter__(self):
                self.active = True
                observed["events"].append("enter")
                return self

            def __exit__(self, exc_type, *_):
                self.active = False
                observed["events"].append(f"exit:{exc_type.__name__ if exc_type else 'None'}")
                return False

            def create_session(self):
                return "root"

            def request(self, method, path, payload=None):
                if path == "/session" and method == "POST":
                    self.roster.append({"id": f"child-{len(self.roster) + 1}", "parentID": "root", "agent": "general"})
                    return dict(self.roster[-1])
                if path == "/session":
                    return [dict(row) for row in self.roster]
                return []

            def prompt(self, session, label, agent="main"):
                if not self.active:
                    observed["events"].append(f"VIOLATION:{label}")
                    return
                observed["events"].append(f"prompt:{session}:{label}")

        lane_holder = {}

        fake_prompt_bounded = make_runner_prompt(
            fixture, observed, child_tx, child_task, completed, echo_ops, sabotage,
            env, state_cli, gate_cli, counter, echo_pending, lane_holder)

        import ev1_merge_kill_scenario as scenario_module
        saved = {n: getattr(ev1_lane_run, n) for n in ("verify_sut", "add_sys_paths", "prompt_bounded")}
        home = Path(tempfile.mkdtemp(prefix="runner-loop-sut-"))
        fake_sut = home / "current-sut"
        fake_sut.mkdir()
        (fake_sut / ".version").write_text("2026.11.13-1")
        (home / "source-manifest.json").write_text("{}")
        ev1_lane_run.verify_sut = lambda sut: fake_sut
        ev1_lane_run.add_sys_paths = lambda sut: None
        ev1_lane_run.prompt_bounded = fake_prompt_bounded
        import cca_v2_real_oc
        saved_real = cca_v2_real_oc.RealOcLane
        cca_v2_real_oc.RealOcLane = CLILane
        patched = []
        if sabotage.get("drop_spawns"):
            dropped = set(sabotage["drop_spawns"])
            real_spawn = scenario_module.Ev1Scenario._spawn_once
            patched.append((scenario_module.Ev1Scenario, "_spawn_once", real_spawn))

            def spawn_or_skip(self, request, label, operation):
                if operation in dropped:  # the generated step list lacks the agent call
                    return self._tool("fsm_fsm_get_state", {})
                return real_spawn(self, request, label, operation)
            scenario_module.Ev1Scenario._spawn_once = spawn_or_skip
        if sabotage.get("scope_break"):
            patched.append((scenario_module.Ev1Scenario, "_scope", scenario_module.Ev1Scenario._scope))
            scenario_module.Ev1Scenario._scope = lambda self, request: None  # the attempt11 global-position bug
        ctrl = Path(tempfile.mkdtemp(prefix="runner-loop-ctrl-")) / "ev1"
        argv = list(sys.argv)
        sys.argv = ["ev1_lane_run.py", "--sut", str(fake_sut), "--ctrl", str(ctrl)]
        try:
            observed["rc"] = ev1_lane_run.main()
        finally:
            sys.argv = argv
            cca_v2_real_oc.RealOcLane = saved_real
            for n, v in saved.items():
                setattr(ev1_lane_run, n, v)
            for cls, name, original in patched:
                setattr(cls, name, original)
        observed["ctrl"] = ctrl
        observed["child_tx"] = child_tx
        observed["witness"] = json.loads((ctrl / "witness.json").read_text())
    finally:
        fixture.close()
    return observed


def main():
    return run_checks(run_full_loop)


if __name__ == "__main__":
    sys.exit(main())
