"""Build the per-case manifest: frozen-source SHAs, binary paths/versions, resolved params.

Only identity facts land here — interpreter and shell actually used by the run,
frozen v3 package hashes (same file set as the original source-hashes.json),
plus the observation-critical frozen modules the associator depends on.
"""
import hashlib
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

CRITICAL_FROZEN = ("scripts/cca_e2e99_v3/gate_exec.py", "scripts/cca_e2e99_v3/run_context.py",
                   "scripts/cca_e2e99_v3/op_metrics.py", "scripts/cca_e2e99_v3/material.py",
                   "scripts/cca_bench/unit_env.py", "scripts/cca_bench/unit_runner.py",
                   "scripts/cca_bench/unit_tables.py", "scripts/cca_bench/unit_fixtures.py",
                   "scripts/cca_runtime/resident_authority.py", "scripts/cca_runtime/service_http.py",
                   "scripts/cca_runtime/service_client.py", "scripts/cca_runtime/fsm_transport.py",
                   "scripts/cca_runtime/publication.py", "scripts/cca_runtime/debug_log.py",
                   "scripts/cca_runtime/service_start.py", "cca_gate.py", "scripts/cca_state.py")


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def frozen_hashes(home):
    hashes = {}
    for name in list(Path(home, "scripts/cca_e2e99_v3").glob("*.py")):
        hashes["scripts/cca_e2e99_v3/" + name.name] = _sha256(name)
    for relative in CRITICAL_FROZEN:
        candidate = Path(home, relative)
        if candidate.is_file():
            hashes[relative] = _sha256(candidate)
    return hashes


def binary_identity():
    shell = shutil.which("sh")
    shell_version = ""
    if shell:
        try:
            shell_version = subprocess.run([shell, "--version"], capture_output=True, text=True,
                                           timeout=10).stdout.strip().splitlines()[0]
        except (OSError, subprocess.SubprocessError, IndexError):
            shell_version = ""
    return {"python": sys.executable, "python_version": sys.version.split()[0],
            "sh": shell, "sh_version": shell_version,
            "platform": platform.platform(), "machine": platform.machine()}


def build_manifest(home, case_params, outcome, observation):
    return {"frozen_home": str(Path(home).resolve()), "frozen_sha256": frozen_hashes(home),
            "binaries": binary_identity(), "case": case_params, "outcome": outcome,
            "observation": observation}
