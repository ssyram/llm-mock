"""Migrate the historical six names using the current actual Rocq identity resolver."""
import json
import sys
from pathlib import Path


def migrate(formal, original, output):
    sys.path.insert(0, str(formal))
    import axiom_audit
    historical = {line.split("#", 1)[0].strip() for line in original.read_text().splitlines()
                  if line.split("#", 1)[0].strip()}
    requires = "link goal_results"
    identities = axiom_audit.resolve_kernel_names("proof/vst", requires, historical)
    allowed = set(identities.values())
    used = set()
    roots = {}
    for name in ("link.wholeVSU", "goal_results.goal_extra_goal_1"):
        printed = axiom_audit.run_print_assumptions("proof/vst", requires, name)
        actual = axiom_audit.resolve_kernel_names("proof/vst", requires, axiom_audit.parse_axioms(printed))
        roots[name] = {"print_assumptions": printed, "identities": actual}
        used.update(actual.values())
    baseline = axiom_audit.load_whitelist(formal.parents[2] / "skills/config/known_safe_axioms.txt")
    if not used <= allowed:
        raise RuntimeError(f"current actual axioms exceed the historical identities: {sorted(used - allowed)}")
    if not allowed <= baseline:
        raise RuntimeError(f"historical identities exceed current frozen baseline: {sorted(allowed - baseline)}")
    destination = Path("proof/vst/axiom-whitelist.txt")
    destination.read_bytes()
    destination.write_text("# format=kernel-names-v1\n# Historical six identities, resolved by actual Locate Term; no added axiom.\n" +
                           "\n".join(sorted(allowed)) + "\n")
    report = {"historical_printed_names": sorted(historical), "actual_locate_mapping": identities,
              "current_actual_root_axioms": sorted(used), "roots": roots,
              "historical_identity_set_preserved": True, "new_axioms_added": [],
              "current_frozen_baseline_subset": True}
    if output.exists():
        output.read_bytes()
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


def install(session):
    from sha_proofs import FORMAL
    from union_sources import PROOF
    result = session.lane.cli([sys.executable, str(Path(__file__).resolve()), str(FORMAL),
                               str(PROOF / "axiom-whitelist.txt"),
                               str(session.lane.out / "axiom-name-migration.json")], check=False)
    session.note(op="real-axiom-identity-migration", rc=result.returncode,
                 stdout=result.stdout, stderr=result.stderr)
    if result.returncode:
        raise RuntimeError(f"real Rocq axiom name migration failed: {result.stderr}")


if __name__ == "__main__":
    migrate(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
