#!/usr/bin/env python3
"""EV fixture source generator (deterministic; parser-compatible C).

kinds:
  ev1    7-function S3/A2/B2 topology by source line order; baseline call edges
         form THREE real SCCs: s1->s2->s3->s1 (S3), a1<->a2 (A2), b1<->b2 (B2).
         EV1 updates later add a2->s1 / b2->s1 to merge ONE live SCC of 7
         (the original premise: S3 is a real in-flight SCC, not singletons).
  chain  N independent functions f0..f(N-1), no edges (EV3 sizing: response
         bytes grow with N; pick minimal N whose init stdout exceeds 24576).
"""
import argparse
import hashlib
import json
from pathlib import Path

EV1_SOURCE = """int s1(int n) { return s2(n); }
int s2(int n) { return s3(n); }
int s3(int n) { int r = s1(n); r += a1(n); r += b1(n); return r; }
int a1(int n) { return a2(n); }
int a2(int n) { return a1(n); }
int b1(int n) { return b2(n); }
int b2(int n) { return b1(n); }
"""

EV1_ROLES = {"S": ["s1", "s2", "s3"], "A": ["a1", "a2"], "B": ["b1", "b2"]}


def chain_source(functions):
    return "\n".join(f"int f{i}(int n) {{ return n + {i}; }}" for i in range(functions)) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kind", choices=("ev1", "chain"), required=True)
    ap.add_argument("--functions", type=int, default=7, help="chain kind only")
    ap.add_argument("--out", required=True, help="directory to write input.c into (created if missing)")
    a = ap.parse_args()
    if a.kind == "chain":
        if a.functions < 1:
            raise SystemExit("ev-fixture-gen: --functions must be >= 1")
        text, roles = chain_source(a.functions), None
    else:
        text, roles = EV1_SOURCE, EV1_ROLES
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "input.c"
    path.write_text(text, encoding="utf-8")
    print(json.dumps({"kind": a.kind, "functions": a.functions if a.kind == "chain" else 7,
                      "file": str(path), "sha256": hashlib.sha256(text.encode()).hexdigest(),
                      "bytes": len(text.encode()), "roles": roles}, ensure_ascii=False))


if __name__ == "__main__":
    main()
