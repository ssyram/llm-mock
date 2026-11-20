"""Capture only public source and kernel evidence bindings, never private env/token."""
import hashlib
import json
from pathlib import Path

from rc_lane import CCV_HEAD, SNAPSHOT_DIR

HERE = Path(__file__).resolve().parent


def capture():
    paths = sorted(HERE.glob("*.py")) + sorted(HERE.glob("*.sh"))
    paths += sorted((HERE / "compat").glob("*.v"))
    bindings = [{"path": str(path.relative_to(HERE)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                for path in paths]
    kernel = HERE / "compat/kernel"
    dependencies = []
    for path in sorted(kernel.glob("*.v")):
        dependencies.append({"logical_source": path.name, "real_source": str(path.resolve()),
                             "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    protocol = ["scripts/checks/formal/gen_lifecycle.py", "scripts/checks/formal/coqlib/lifecycle_core.v",
                "scripts/checks/formal/coqlib/lifecycle_sat.v"]
    proof = kernel / "borrow_alignment.vo"
    result = {"current_candidate": CCV_HEAD, "adapters": bindings, "counterexample_sources": dependencies,
              "current_protocol": [{"path": path, "sha256": hashlib.sha256((SNAPSHOT_DIR / path).read_bytes()).hexdigest()}
                                   for path in protocol],
              "counterexample_kernel_artifact": {"path": str(proof), "bytes": proof.stat().st_size,
                  "sha256": hashlib.sha256(proof.read_bytes()).hexdigest()},
              "counterexample_compile_log": "compat/kernel-build.log",
              "counterexample_assumptions_log": "compat/assumptions.log",
              "raw_private_environment_or_token_included": False}
    destination = HERE / "source-bindings.json"
    if destination.exists():
        destination.read_bytes()
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    capture()
