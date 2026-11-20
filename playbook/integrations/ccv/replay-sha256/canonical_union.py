#!/usr/bin/env python3
"""Same fixed historical business, routed through native canonical transition tools."""
import sys

import canonical_driver
import canonical_result
import union_result
from union_walk import walk


def main():
    canonical_driver.install()
    union_result.validate = canonical_result.validate
    return walk(sys.argv[1] if len(sys.argv) > 1 else "s2-union-canonical",
                sys.argv[2] if len(sys.argv) > 2 else "V_CONTRACT")


if __name__ == "__main__":
    raise SystemExit(main())
