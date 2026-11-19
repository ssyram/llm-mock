"""artifact 预算走查的瞬态删除竞态容忍面（b8 首因，f6）。

冻结 directory_bytes 对 run 树先 rglob 枚举、后逐项 stat：活 OC 的快照存储在索引
写入窗口内创建并删除 index.lock，条目在枚举与 stat 之间消失时 os.stat 抛 ENOENT
（b8 原件 traceback 精确首错链：case_body._watch → resources.py:60 genexpr）。
本面只把该竞态分列记录（路径+ns，封顶采样），本拍跳过、下个 0.5s 轮询重测：真实
预算超额持续存在，单拍跳过最多延迟一拍发现，不构成掩盖；其余 OSError（权限等
真实文件系统故障）原样上抛，不计入竞态。
"""
import time

RACE_SAMPLE_CAP = 8


class ArtifactWalk:
    """单 case 生命周期的预算走查器；measure 返回 None 表示本拍因竞态跳过。"""

    def __init__(self, path, budget_bytes):
        self.path = path
        self.budget_bytes = int(budget_bytes)
        self.total = 0
        self.samples = []

    def measure(self):
        from cca_bench.resources import directory_bytes
        try:
            return directory_bytes(self.path)
        except FileNotFoundError as error:
            self.total += 1
            if len(self.samples) < RACE_SAMPLE_CAP:
                self.samples.append({"path": str(getattr(error, "filename", None) or error),
                                     "at_ns": time.time_ns()})
            return None

    def over_budget(self, used):
        return used is not None and used > self.budget_bytes

    def report(self):
        return {"tolerated_walk_races": self.total, "race_samples": list(self.samples)}
