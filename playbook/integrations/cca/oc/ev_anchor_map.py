#!/usr/bin/env python3
"""Dynamic EV1 role mapping from a real init response (id_policy rule).

Roles come ONLY from the response nodes[] of the run being executed, sorted by
source anchor (file, line, name): S = first 3, A = middle 2, B = last 2.
Literal IDs from any prior run (e.g. a76 f0..f6) are never accepted as input;
this tool takes no ID arguments at all.
"""
import argparse
import json
import sys
from pathlib import Path


def anchor(node):
    # 5829 real init response shape: file/line/name are TOP-LEVEL node fields
    # (verified on the live ev1-v1 run: {"file": "input.c", "line": 1, ...});
    # a nested node["source"] dict is not part of this contract.
    return (str(node.get("file", "")), int(node.get("line", 0)), str(node.get("name", node.get("id", ""))))


def map_roles(response):
    nodes = [n for n in response.get("nodes", []) if n.get("kind") == "function"]
    if len(nodes) < 7:
        raise ValueError(f"need >=7 function nodes for S3/A2/B2, got {len(nodes)}")
    ordered = sorted(nodes, key=anchor)
    anchors = [(anchor(n)[0], anchor(n)[1]) for n in ordered[:7]]
    if len(set(anchors)) != 7:
        raise ValueError(f"duplicate source anchors among first 7: {anchors}")
    pick = lambda rows: [n["id"] for n in rows]
    return {"S": pick(ordered[0:3]), "A": pick(ordered[3:5]), "B": pick(ordered[5:7]),
            "names": {"S": [n.get("name") for n in ordered[0:3]], "A": [n.get("name") for n in ordered[3:5]],
                      "B": [n.get("name") for n in ordered[5:7]]},
            "anchors": [{"id": n["id"], "name": n.get("name"), "file": anchor(n)[0], "line": anchor(n)[1]}
                        for n in ordered[:7]]}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True, help="init response JSON file (real run output; '-'=stdin)")
    ap.add_argument("--out", help="write role mapping JSON here (default stdout)")
    a = ap.parse_args()
    raw = sys.stdin.read() if a.input == "-" else Path(a.input).read_text(encoding="utf-8")
    response = json.loads(raw)
    if "result_ref" in response:
        raise ValueError("input is an envelope; feed the dereferenced init response instead")
    roles = map_roles(response)
    text = json.dumps(roles, ensure_ascii=False, indent=1)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
