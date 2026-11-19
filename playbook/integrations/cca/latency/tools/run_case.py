"""Single-case CLI entry: fresh-OUT run of one instrumented latency case.

Usage:
  python3 run_case.py --out OUT --home FROZEN_HOME [--workers 4] [--batch 4]
      [--factor 2] [--background 0] [--seed 1] [--arm probe|plain]

Runs the case in a short /tmp root (AF_UNIX socket path limit), mirrors the
finished run verbatim into OUT/runs (secrets removed: service.json marker and
sandbox auth.token are dropped from the copy — originals in /tmp are cleaned),
associates gate stages, and writes manifest.json + case-summary.json. Exit 0
only when the case completed with no violations and every gate row is present
in the stage table.
"""
import argparse
import json
import shutil
import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
FROZEN_SCRIPTS = None


def prepare_paths(home):
    global FROZEN_SCRIPTS
    FROZEN_SCRIPTS = str(Path(home).resolve() / "scripts")
    sys.path.insert(0, FROZEN_SCRIPTS)


SECRET_NAMES = ("service.json", "auth.token")


def mirror_without_secrets(run_dir, out_root):
    target = Path(out_root) / "runs" / Path(run_dir).name
    if target.exists():
        raise SystemExit("mirror target already exists: %s" % target)
    shutil.copytree(run_dir, target)
    for secret in list(target.rglob(SECRET_NAMES[0])) + list(target.rglob(SECRET_NAMES[1])):
        secret.unlink()
    return target


def main():
    parser = argparse.ArgumentParser(description="one instrumented gate-latency case, fresh OUT only")
    parser.add_argument("--out", required=True)
    parser.add_argument("--home", required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--factor", type=int, default=2)
    parser.add_argument("--background", type=int, default=0, help="background ring pairs (2 nodes each)")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--arm", choices=("probe", "plain"), default="probe")
    args = parser.parse_args()
    out_root = Path(args.out).resolve()
    if out_root.exists():
        print(json.dumps({"refused": str(out_root), "reason": "fresh OUT required"}))
        return 2
    prepare_paths(args.home)
    from cca_e2e99_v3 import paths
    from latency_scenario import run_latency_case
    from manifest_build import build_manifest
    import stage_associate
    import instrumented_gate

    out_root.mkdir(parents=True)
    started = time.monotonic()
    short_root = paths.new_short_root(prefix="gate-latency-148-")
    try:
        outcome = run_latency_case(short_root, str(Path(args.home).resolve()), args.seed, args.workers,
                                   args.batch, args.factor, args.background, arm=args.arm)
        run_dir = (outcome.get("receipt") or {}).get("run_dir")
        mirrored = mirror_without_secrets(run_dir, out_root) if run_dir else None
        stages = stage_associate.write_stages(mirrored, out_root / "stages") if mirrored else None
    finally:
        shutil.rmtree(short_root, ignore_errors=True)
    params = {"workers": args.workers, "batch": args.batch, "factor": args.factor,
              "background_pairs": args.background, "seed": args.seed, "arm": args.arm}
    manifest = build_manifest(args.home, params,
                              {"status": "failed" if "error" in outcome else "completed",
                               "error": outcome.get("error"), "wall_s": round(time.monotonic() - started, 3)},
                              {"probe_module": str(instrumented_gate.PROBE_SOURCE_DIR / "sitecustomize.py"),
                               "arm": args.arm})
    manifest["run_dir"] = str(mirrored) if mirrored else None
    (out_root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    counts = (outcome.get("receipt") or outcome).get("counts") or {}
    gate_rows = stages["meta"]["gate_rows"] if stages else None
    summary = {"params": params, "counts": counts, "outcome": manifest["outcome"],
               "stages": stages["summary"] if stages else None, "manifest": "manifest.json"}
    (out_root / "case-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = "error" not in outcome and stages is not None and gate_rows == counts.get("gate_submissions")
    print(json.dumps({"ok": ok, "out": str(out_root), "counts": counts,
                      "gate_stage_rows": gate_rows}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
