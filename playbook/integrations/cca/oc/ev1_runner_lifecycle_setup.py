"""Stubbed lane installation and pre-fix lifecycle control for the runner regression."""
import importlib.util
import json
import sys
import tempfile
import types
import urllib.error
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
from ev_offline_fixture import BATCH, ENVELOPE, FSM_STATE, INIT_RESPONSE


def install(module, fail_at=None, timeout_at=None):
    events = []

    def scenario_done_setter(label, scenario=None):
        holder = scenario or getattr(scenario_done_setter, "scenario", None)
        if holder is not None:
            holder.done[label].set()

    class FakeAuthority:
        def __init__(self, workspace):
            self.workspace = workspace

        @contextmanager
        def reading(self):
            lane = FakeLane.current
            events.append("authority:" + ("active" if lane and lane.active else "INACTIVE"))
            yield types.SimpleNamespace(state={"accepted": {"analysis": {}, "eqclass": {}, "analysis_final": {}, "eqclass_final": {}}, "tasks": {}})

    class FakeLane:
        current = None

        def __init__(self, output, respond):
            self.output, self.respond, self.calls = Path(output), respond, []
            self.active = False
            root = Path(output).parent
            self.workspace = root / "workspace"
            self.source = self.workspace / "src"
            self.source.mkdir(parents=True, exist_ok=True)
            task = self.workspace / "_cca_analysis" / "tasks" / "task-f1" / "inputs"
            task.mkdir(parents=True, exist_ok=True)
            (task / "target-0.json").write_text(json.dumps({"target": {"id": "input.c:L4::a1"}}))

        def __enter__(self):
            self.active = True
            FakeLane.current = self
            events.append("enter")
            return self

        def __exit__(self, exc_type, *_):
            self.active = False
            events.append(f"exit:{exc_type.__name__ if exc_type else 'None'}")
            return False

        def _body(self, payloads):
            messages = [{"role": "user", "content": "label"}]
            for payload in payloads:
                messages += [{"role": "assistant", "content": ""}, {"role": "tool", "content": json.dumps(payload)}]
            self.calls.append({"messages": messages, "tools": [{"name": "bash"}]})

        def prompt(self, session, label, agent="main"):
            if not self.active:
                events.append(f"VIOLATION-http-after-exit:{label}")
                return
            events.append(f"http:{label}")
            if label == fail_at:
                raise urllib.error.URLError(ConnectionRefusedError(61, "Connection refused"))
            if label == timeout_at:
                import threading
                threading.Timer(0.1, scenario_done_setter, args=(label,)).start()
                raise TimeoutError("timed out")
            bodies = {"CCA_ANALYSIS_START": [INIT_RESPONSE], "CCA_ANALYSIS_RESERVE": [FSM_STATE, BATCH],
                      "CCA_EV1_VERIFY": [FSM_STATE, {"operation": "ev1-followup", "status": "reserved",
                                                     "batches": [{"task_id": "task-f1", "task_dir": str(self.workspace / "_cca_analysis/tasks/task-f1")}]}]}.get(label)
            if bodies:
                self._body(bodies)
            if label == "CCA_EV1_VERIFY":
                self._body([{"phase": "analysis", "deliverable": "functions", "complete": False, "status": "blocked",
                             "blocked": [{"target": "input.c:L4::a1", "reason": "missing accepted report"}]}])

        def create_session(self):
            events.append("http:create_session")
            return "ses-fake-root"

        def request(self, method, path, payload=None):
            if not self.active:
                events.append(f"VIOLATION-http-after-exit:{path}")
            return [{"id": "child-1", "parentID": "ses-fake-root", "agent": "general"}] if path == "/session" else {}

    def fake_prompt_bounded(lane, scenario, session, label, timeout_s):
        events.append(f"bounded:{label}")
        scenario_done_setter.scenario = scenario
        lane.prompt(session, label)
        if label != timeout_at:
            scenario.done[label].set()
        return True, None

    home = Path(tempfile.mkdtemp(prefix="runnerlc-sut-"))
    fake_sut = home / "current-sut"
    fake_sut.mkdir()
    (fake_sut / ".version").write_text("2026.11.13-1")
    (home / "source-manifest.json").write_text("{}")
    saved = {name: getattr(module, name) for name in ("verify_sut", "add_sys_paths", "prompt_bounded")}
    module.verify_sut = lambda sut: Path(sut)
    module.add_sys_paths = lambda sut: None
    module.prompt_bounded = fake_prompt_bounded
    names = ("cca_v2_real_oc", "cca_runtime", "cca_runtime.storage")
    modules = {name: sys.modules.get(name) for name in names}
    stub_real = types.ModuleType("cca_v2_real_oc")
    stub_real.RealOcLane = FakeLane
    stub_storage = types.ModuleType("cca_runtime.storage")
    stub_storage.Authority = FakeAuthority
    stub_pkg = types.ModuleType("cca_runtime")
    stub_pkg.storage = stub_storage
    sys.modules.update({"cca_v2_real_oc": stub_real, "cca_runtime": stub_pkg, "cca_runtime.storage": stub_storage})

    def restore():
        for name, value in saved.items():
            setattr(module, name, value)
        for name, mod in modules.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod

    return events, fake_sut, restore


def run_main(module, fake_sut, extra=()):
    ctrl = Path(tempfile.mkdtemp(prefix="runnerlc-ctrl-")) / "ev1"
    argv = list(sys.argv)
    sys.argv = ["ev1_lane_run.py", "--sut", str(fake_sut), "--ctrl", str(ctrl), *extra]
    try:
        return module.main(), ctrl
    finally:
        sys.argv = argv


def pre_fix_module():
    source = (HERE / "ev1_lane_run.py").read_text().splitlines(keepends=True)
    start = next(i for i, l in enumerate(source) if l.startswith("            from ev_lane_common import tool_results"))
    end = next(i for i, l in enumerate(source) if l.startswith("    except _GuardStop:"))
    copy = [l[4:] if (start <= i < end and l.strip() and l.startswith("    ")) else l for i, l in enumerate(source)]
    path = Path(tempfile.mkdtemp(prefix="runnerlc-prefix-")) / "ev1_lane_run_prefix.py"
    path.write_text("".join(copy))
    spec = importlib.util.spec_from_file_location("ev1_lane_run_prefix", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


