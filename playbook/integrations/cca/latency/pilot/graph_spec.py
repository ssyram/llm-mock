"""Pilot 输入图：fullset（无 entries 全集）与 entries（闭包外不可达子图＋必发桥边）。

确定性只依赖 (seed, n)：节点顺序、边集合、entries 选择、桥边 (caller→callee) 均由该
二元组唯一决定，与 workers/并发无关——新入口 N 与 C 独立，不复用旧 workers*factor*batch
公式。桥边由本模块预先指定（非随机碰撞），经指定 worker 的现行 findings 通道在实际任务
窗口提交；节点 id（相对 file:line::name）由真实 init 决定，不在本模块伪造。
"""
from cca_bench.unit_fixtures import Builder


def _shape(seed, n, label):
    if n < 6:
        raise ValueError("pilot graph needs n >= 6, got %r" % (n,))
    return Builder(label, seed)


def fullset_graph(seed, n):
    """无 entries：n 个注册函数全部即时 ready（全集义务，含一个小环供 SCC 形状）。"""
    builder = _shape(seed, n, "pilot-fullset")
    targets = builder.singles(n - 3, role="target")
    builder.ring(3, "r0_", "target")
    return {"mode": "fullset", "artifact": builder.build(), "entries": None, "bridge": None,
            "unreachable": [], "target_names": targets}


def entries_graph(seed, n):
    """有 entries：入口闭包与同范围注册的不可达子图各半，桥边＝闭包内 caller → 不可达子图头。

    闭包内：c* 单点 + c0→c1 内部边；不可达侧：u* 单点 + u0→u1 内部边与一个 2 环；
    两侧间初始无边。entries 取闭包内前两个单点（同一受析范围，非 scope 排除）。
    """
    builder = _shape(seed, n, "pilot-entries")
    closure = builder.singles(max(4, (n + 1) // 2), role="target", prefix="c")
    unreachable = builder.singles(max(3, n - len(closure) - 2), role="target", prefix="u")
    builder.edge(closure[0], closure[1])
    builder.edge(closure[1], closure[2])
    builder.edge(unreachable[0], unreachable[1])
    builder.ring(2, "ur_", "target")
    return {"mode": "entries", "artifact": builder.build(),
            "entries": [closure[0], closure[1]], "bridge": {"caller": closure[2], "callee": unreachable[0]},
            "unreachable": list(unreachable), "target_names": closure + unreachable}


def build_graph(mode, seed, n):
    builders = {"fullset": fullset_graph, "entries": entries_graph}
    if mode not in builders:
        raise ValueError("mode must be one of %s, got %r" % (sorted(builders), mode))
    spec = builders[mode](seed, n)
    spec["size_invariant"] = {"seed": seed, "n": n,
                              "registered_v": len(spec["artifact"].nodes),
                              "registered_e": len(spec["artifact"].edges)}
    return spec


def obligations(spec):
    """该图的本阶段义务集（按名字域）：fullset=全集；entries=入口闭包（不含不可达侧）。"""
    if spec["mode"] == "fullset":
        return set(spec["artifact"].nodes)
    reachable = {name for name in spec["entries"]}
    changed = True
    edges = spec["artifact"].edges
    while changed:
        changed = False
        for caller, callee in edges:
            if caller in reachable and callee not in reachable:
                reachable.add(callee)
                changed = True
    return reachable
