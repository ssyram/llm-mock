"""Observation-only GateRunner subclass: enables CCA_DEBUG + probe PYTHONPATH in the
generated gate command's environment. The frozen RTT boundary (subprocess.run
before spawn -> return with output read back) and the verbatim skills-YAML
command are inherited unchanged; nothing is appended to the command itself.
"""
from pathlib import Path

from cca_e2e99_v3.gate_exec import GateRunner as FrozenGateRunner

PROBE_SOURCE_DIR = Path(__file__).resolve().parents[1] / "probe"


class InstrumentedGateRunner(FrozenGateRunner):
    """Adds probe env vars only; submit()/RTT accounting untouched."""

    def __init__(self, commands, cli_environment, session, home, clock_resolution_ns):
        super().__init__(commands, cli_environment, session, home, clock_resolution_ns)
        run_dir = Path(cli_environment["TMPDIR"]).resolve().parent
        probe_dir = run_dir / "probe"
        probe_dir.mkdir(parents=True, exist_ok=True)
        self.probe_dir = probe_dir
        self.environment["CCA_GATE_PROBE_DIR"] = str(probe_dir)
        self.environment["CCA_DEBUG"] = "1"
        existing = self.environment.get("PYTHONPATH")
        self.environment["PYTHONPATH"] = "%s%s%s" % (PROBE_SOURCE_DIR, ":" if existing else "", existing or "")
        self.observation_arm = "probe"


def install(run_context_module, arm="probe"):
    """Point run_context.open_case at the instrumented runner (module-attribute swap
    in this process only; frozen source files are never edited)."""
    if arm == "probe":
        run_context_module.GateRunner = InstrumentedGateRunner
    else:
        run_context_module.GateRunner = FrozenGateRunner
    return run_context_module.GateRunner
