"""Retain actual semantic/body Qed sources; never copy an archival .vo/result."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

from rc_lane import ARCHIVE, SNAPSHOT_DIR

FORMAL = SNAPSHOT_DIR / "scripts/checks/formal"


def install_semantics(session, bodies=False):
    source = ARCHIVE / "proof/vst"
    destination = session.ws / "proof/vst"
    excluded = json.loads((ARCHIVE / "proof/proof-build-evidence.json").read_text())["unimported_tracked_sources"]
    excluded = {Path(row["path"]).name for row in excluded}
    prefixes = ("rep_", "spec_", "lemmas_")
    if bodies:
        prefixes += ("verif_noasm_sha256_", "verif_sha2_256_")
    copied = []
    for path in sorted(source.glob("*.v")):
        if path.name not in excluded and path.name.startswith(prefixes):
            target = destination / path.name
            if target.exists():
                target.read_bytes()
            shutil.copyfile(path, target)
            copied.append({"source": str(path), "destination": str(target),
                           "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    for path in sorted((source / "contract_extern").glob("*.v")):
        target = destination / "contract_extern" / path.name
        if target.exists():
            target.read_bytes()
        shutil.copyfile(path, target)
        copied.append({"source": str(path), "destination": str(target),
                       "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    session.note(op="retained-archival-closed-sources", copied=copied,
                 note="Unchanged inherited proof modules may exceed 200 lines; authored adapters do not")


def compile_selected(session, files, label):
    result = session.lane.cli(["bash", str(FORMAL / "coq_make.sh"), "proof/vst", "--incr", *files],
                               timeout=14400, check=False,
                               extra_env={"CCV_COQ_MAX_JOBS": "2"})
    output = session.lane.out / (label + ".log")
    output.write_text(result.stdout + result.stderr)
    session.note(op="current-kernel-compile", label=label, files=files,
                 rc=result.returncode, output=str(output), tail=(result.stdout + result.stderr)[-3000:])
    return result.returncode


def regenerate(session):
    for command, arguments in (("gen_vsu.py", ["proof/vst"]),
                              ("gen_goals.py", ["input/targets.yaml", "proof/vst"]),
                              ("gen_lifecycle.py", ["proof/vst", "input/targets.yaml", "proof/nl-analysis"])):
        result = session.lane.cli([sys.executable, str(FORMAL / command), *arguments], check=False)
        session.note(op="current-producer", command=command, rc=result.returncode,
                     stdout=result.stdout, stderr=result.stderr)
        if result.returncode:
            raise RuntimeError(f"{command} rc={result.returncode}: {result.stderr}")


if __name__ == "__main__":
    from sha_session import Session
    session = Session(sys.argv[1] if len(sys.argv) > 1 else "s2-sha2")
    try:
        install_semantics(session, bodies=True)
        regenerate(session)
        session.commit("V_CONTRACT: retain original SHA256 spec/rep/extern/25 body Qed")
        selected = sorted(p.name for p in (session.ws / "proof/vst").glob("spec_*.v"))
        raise SystemExit(compile_selected(session, selected, "semantic-compile"))
    finally:
        session.close()
