"""Seeded, defined unsigned C: 16 functions, real diamond, recursion and three externals."""
import hashlib
import random

VERSION = "ccv-n1-source/1"


def generate(seed=17):
    rng = random.Random(f"{VERSION}:{seed}")
    leaves = ["leaf_a", "leaf_b", "leaf_c", "leaf_d"]
    rng.shuffle(leaves)
    constants = {name: rng.randint(1, 7) for name in leaves}
    a, b, c, d = leaves
    bodies = {"inc": "return n + 1U;"}
    bodies.update({name: f"return inc(n) + {constants[name]}U;" for name in leaves})
    bodies.update({
        "merge": f"return {c}(n) + {d}(n);",
        "left": f"return {a}(n) + merge(n);",
        "right": f"return {b}(n) + merge(n);",
        "dispatch": "if (n & 1U) return left(n); return right(n);",
        "rec_even": "if (n == 0U) return inc(0U); return rec_odd((unsigned char)(n - 1U)) + 1U;",
        "rec_odd": "if (n == 0U) return leaf_a(0U); return rec_even((unsigned char)(n - 1U)) + 1U;",
        "rec_start": "if (n & 2U) return rec_odd(n); return rec_even(n);",
        "provider_path": "return provider(n) + inc(n);",
        "alloc_path": "unsigned value; unsigned char *p = (unsigned char *)malloc(1UL);\n"
                      "  if (p == (void *)0) return provider_path(n);\n"
                      "  *p = (unsigned char)(provider_path(n) & 255U); value = (unsigned)*p; free(p); return value;",
        "combine": "return dispatch(n) + rec_start(n) + alloc_path(n);",
        "api": "if (n == 0U) return combine(n); return combine(n) + provider_path(n);"})
    edges = {"inc": [], **{name: ["inc"] for name in leaves}, "merge": [c, d],
             "left": [a, "merge"], "right": [b, "merge"], "dispatch": ["left", "right"],
             "rec_even": ["inc", "rec_odd"], "rec_odd": ["leaf_a", "rec_even"],
             "rec_start": ["rec_even", "rec_odd"], "provider_path": ["inc", "provider"],
             "alloc_path": ["free", "malloc", "provider_path"],
             "combine": ["alloc_path", "dispatch", "rec_start"], "api": ["combine", "provider_path"]}
    source = "extern unsigned provider(unsigned char n);\nextern void *malloc(unsigned long n);\nextern void free(void *p);\n"
    for name in bodies:
        prefix = "" if name == "api" else "static "
        argument = "unsigned n" if name == "inc" else "unsigned char n"
        source += f"{prefix}unsigned {name}({argument});\n"
    for name, body in bodies.items():
        prefix = "" if name == "api" else "static "
        argument = "unsigned n" if name == "inc" else "unsigned char n"
        source += f"{prefix}unsigned {name}({argument}) {{ {body} }}\n"
    plan = {"generator": VERSION, "seed": seed, "functions": sorted(bodies), "public": ["api"],
            "edges": sorted([owner, callee] for owner, callees in edges.items() for callee in callees),
            "externals": ["free", "malloc", "provider"], "fixed": ["free", "malloc"],
            "scc": [["rec_even", "rec_odd"]], "choices": {"leaves": leaves, "constants": constants},
            "source_sha256": hashlib.sha256(source.encode()).hexdigest()}
    return source, plan


def expected_api(n, failure, plan):
    a, b, c, d = plan["choices"]["leaves"]
    constants = plan["choices"]["constants"]
    leaf = lambda name: n + 1 + constants[name]
    branch = leaf(a if n & 1 else b) + leaf(c) + leaf(d)
    odd = bool(n & 2)
    base_is_odd = odd != bool(n & 1)
    recursion = n + (1 + constants["leaf_a"] if base_is_odd else 1)
    provider = 4 * n + 6
    allocation = provider if failure else provider & 255
    return branch + recursion + allocation + (provider if n else 0)
