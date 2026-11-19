#!/usr/bin/env python3
"""EV3 consumer obligation: actually read result_ref bytes and verify sha256.

Hard-error contract: exit 2 on any mismatch (bytes count, sha256, unreadable
path, envelope missing fields). Never repairs, never retries, never exits 0 on
a corrupted reference. This is the consumer the EV3 lane uses inside the real
OC chain and the standalone verifier for offline recomputation.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path


def verify(path, sha_expected, bytes_expected):
    data = Path(path).read_bytes()
    sha_actual = hashlib.sha256(data).hexdigest()
    problems = []
    if sha_expected and sha_actual != sha_expected:
        problems.append(f"sha256 mismatch: file={sha_actual} envelope={sha_expected}")
    if bytes_expected and len(data) != bytes_expected:
        problems.append(f"byte count mismatch: file={len(data)} envelope={bytes_expected}")
    return data, sha_actual, problems


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--envelope", help="envelope JSON file produced by a production CLI stdout")
    ap.add_argument("--path", help="direct mode: reference file path")
    ap.add_argument("--sha256")
    ap.add_argument("--bytes", type=int)
    a = ap.parse_args()
    if a.envelope:
        envelope = json.loads(Path(a.envelope).read_text(encoding="utf-8"))
        ref = envelope.get("result_ref")
        if not ref or not all(ref.get(k) for k in ("path", "sha256", "bytes")):
            print("result-ref-verify: envelope missing result_ref{path,sha256,bytes}", file=sys.stderr)
            return 2
        path, sha_expected, bytes_expected = ref["path"], ref["sha256"], int(ref["bytes"])
    elif a.path:
        if not a.sha256:
            print("result-ref-verify: --sha256 required with --path", file=sys.stderr)
            return 2
        path, sha_expected, bytes_expected = a.path, a.sha256, a.bytes
    else:
        print("result-ref-verify: need --envelope or --path+--sha256", file=sys.stderr)
        return 2
    try:
        data, sha_actual, problems = verify(path, sha_expected, bytes_expected)
    except OSError as exc:
        print(f"result-ref-verify: unreadable reference {path}: {exc}", file=sys.stderr)
        return 2
    if problems:
        for problem in problems:
            print(f"result-ref-verify: {problem}", file=sys.stderr)
        return 2
    verdict = {"path": path, "bytes": len(data), "sha256": sha_actual, "verified": True}
    print(json.dumps(verdict, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
