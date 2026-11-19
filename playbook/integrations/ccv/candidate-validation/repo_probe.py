#!/usr/bin/env python3
"""Record git snapshot consistency facts for one repository checkout."""
import argparse
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    def git(*parts):
        return subprocess.check_output(["git", "-C", str(args.repo), *parts], text=True).strip()

    facts = {"label": args.label, "path": str(args.repo.resolve()), "head": git("rev-parse", "HEAD"),
             "tree": git("rev-parse", "HEAD^{tree}"),
             "subject": git("log", "-1", "--format=%s"),
             "porcelain_clean": git("status", "--porcelain") == "",
             "origin": git("remote", "get-url", "origin")}
    upstream = args.repo / "third_party/callgraph/UPSTREAM.json"
    if upstream.is_file():
        facts["callgraph_package"] = json.loads(upstream.read_text())["commit"]
    text = json.dumps(facts, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
