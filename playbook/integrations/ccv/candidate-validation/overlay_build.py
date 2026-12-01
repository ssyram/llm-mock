#!/usr/bin/env python3
"""Build a candidate overlay: clean candidate clone plus only the c7 transfer materials."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import time

TESTS = "scripts/checks/tests"
KNOWN_CLOSURE = {"_analysis_fixed_contract_fixture.py", "_analysis_reentry_fixture.py",
                 "_scc_e2e_host_run.py", "_scc_private_runtime_probe.py"}


def run(*command):
    result = subprocess.run(command, capture_output=True)
    if result.returncode != 0:
        raise ValueError(f"command failed: {' '.join(command)}\n{result.stderr.decode()}")
    return result.stdout


def git(repo, *parts):
    return run("git", "-C", str(repo), *parts)


def blob(repo, commit, path):
    return git(repo, "show", f"{commit}:{path}")


def imported_names(code):
    names = set()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def closure(materials, repo, material_commit, c7_names):
    seen = set(materials)
    frontier = list(materials)
    while frontier:
        name = frontier.pop()
        for module in imported_names(blob(repo, material_commit, f"{TESTS}/{name}")):
            sibling = f"{module}.py"
            if sibling in c7_names and sibling not in seen:
                seen.add(sibling)
                frontier.append(sibling)
    return seen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ccv-repo", type=Path, required=True)
    parser.add_argument("--candidate", required=True, help="受测产品commit(完整SHA)")
    parser.add_argument("--plan", type=Path, default=Path(__file__).resolve().parent.parent /
        "fuzz/transfer-scenarios.json")
    parser.add_argument("--material-commit", help="材料来源commit,默认取plan锁定的c7")
    parser.add_argument("--overlay-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--allow-helper-advance", action="store_true",
                        help="材料闭包 helper 在候选被有意修改时，记录差异并前推候选版（用于门禁变更后的全量重测），不拒绝",)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    materials = sorted({name for unit in plan["units"] for name in unit["files"]})
    material_commit = args.material_commit or plan["source_commit"]
    production = git(args.ccv_repo, "rev-parse", args.candidate + "^{commit}").decode().strip()
    c7_names = {Path(p).name for p in git(args.ccv_repo, "ls-tree", "-r", "--name-only",
                                          material_commit, TESTS).decode().splitlines() if p.endswith(".py")}
    cand_names = {Path(p).name for p in git(args.ccv_repo, "ls-tree", "-r", "--name-only",
                                            production, TESTS).decode().splitlines() if p.endswith(".py")}
    seen = closure(materials, args.ccv_repo, material_commit, c7_names)
    neighborhood = sorted(seen - set(materials))
    closure_files, restored, retained, conflicts = [], [], [], []
    for name in sorted(seen):
        material_bytes = blob(args.ccv_repo, material_commit, f"{TESTS}/{name}")
        if name in materials:
            if hashlib.sha256(material_bytes).hexdigest() != plan["source_sha256"][name]:
                raise ValueError("material hash differs from plan pin: " + name)
        if name in cand_names:
            candidate_bytes = blob(args.ccv_repo, production, f"{TESTS}/{name}")
            same = candidate_bytes == material_bytes
            retained.append({"file": name, "candidate_sha256": hashlib.sha256(candidate_bytes).hexdigest(),
                             "same_as_material": same})
            if not same:
                conflicts.append(name)
        else:
            restored.append(name)
            if name not in materials:
                closure_files.append(name)
    if conflicts and not args.allow_helper_advance:
        raise ValueError("retained current test helpers differ from material tree, refusing overlay: "
                         + str(conflicts))
    overlay = args.overlay_dir
    if overlay.exists():
        raise ValueError("overlay dir already exists: " + str(overlay))
    run("git", "clone", "--shared", "--no-checkout", str(args.ccv_repo), str(overlay))
    git(overlay, "checkout", "-q", production)
    for name in restored:
        (overlay / TESTS / name).write_bytes(blob(args.ccv_repo, material_commit, f"{TESTS}/{name}"))
    git(overlay, "add", "-A", "--", TESTS)
    git(overlay, "-c", "user.name=ccv-mock-overlay", "-c", "user.email=ccv-mock-overlay@localhost",
        "commit", "-q", "-m", f"candidate-validation overlay: production {production} "
        f"+ material {material_commit} (test materials only, no product files)")
    head = git(overlay, "rev-parse", "HEAD").decode().strip()
    changed = sorted(git(overlay, "diff", "--name-only", production, "HEAD").decode().splitlines())
    dirty = git(overlay, "status", "--porcelain").decode().strip()
    parent = git(overlay, "rev-parse", "HEAD^").decode().strip()
    package = json.loads((overlay / "third_party/callgraph/UPSTREAM.json").read_text())["commit"]
    if changed != sorted(f"{TESTS}/{name}" for name in restored) or dirty or parent != production:
        raise ValueError(f"overlay verification failed: changed={changed} dirty={dirty!r} parent={parent}")
    report = {"created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "builder_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "ccv_repo": str(args.ccv_repo), "overlay_dir": str(overlay),
              "production_commit": production, "material_commit": material_commit,
              "overlay_commit": head, "callgraph_package": package,
              "materials": {name: plan["source_sha256"][name] for name in materials},
              "closure_files": sorted(closure_files),
              "closure_matches_known4": set(closure_files) == KNOWN_CLOSURE,
              "known4_unreferenced": sorted(KNOWN_CLOSURE - set(closure_files)),
              "import_neighborhood": neighborhood,
              "restored_files": changed,
              "retained_current": retained,
              "helper_advance_conflicts": sorted(conflicts) if args.allow_helper_advance else [],
              "diff_equals_restored": True, "parent_is_production": True, "worktree_clean": True}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("production_commit", "material_commit", "overlay_commit",
                                             "closure_files", "closure_matches_known4")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
