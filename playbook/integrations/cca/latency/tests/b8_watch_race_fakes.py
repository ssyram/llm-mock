"""b8 竞态测试的确定性替身与现场树构建（从 test_b8_watch_race.py 按自然缝提取）。

FakeMain/FakeMachine/FakeLane 驱动生产 _watch 走查；VanishOnFirstStat/
RejectSecondStat 在 Path.stat 边界注入确定性事件（真实 unlink / 真实
PermissionError），不 sleep 赌时序；build_tree 建与 b8 traceback 同构的
snapshot index.lock + 稳定源码树。
"""
import pathlib
import time
from pathlib import Path


class FakeMain:
    def __init__(self, done_after_polls):
        self.polls = 0
        self.done_after = done_after_polls

    @property
    def done(self):
        self.polls += 1
        return self.polls > self.done_after


class FakeMachine:
    def __init__(self, done_after):
        self.frozen_ns = None
        self.main = FakeMain(done_after)
        self.freezes = []
        self.watch_walk = None
        self.deadline_clock_ns = None

    def bind_deadline_clock(self, ns):
        self.deadline_clock_ns = ns

    def freeze(self, kind, reason):
        self.frozen_ns = time.time_ns()
        self.freezes.append((kind, reason))


class FakeLane:
    def __init__(self):
        self.processes = {}
        self.status_calls = 0

    def status(self):
        self.status_calls += 1
        return {}


class VanishOnFirstStat:
    """锁文件首次 stat 成功后真实删除：下一次 stat 得到真实 ENOENT（b8 同构链）。"""

    def __init__(self, target):
        self.target = target
        self.fired = False
        self.real_stat = pathlib.Path.stat

    def _stat(self, probe, **kwargs):
        result = self.real_stat(probe, **kwargs)
        if probe == self.target and not self.fired:
            self.fired = True
            probe.unlink()
        return result

    def __enter__(self):
        owner = self

        def path_stat(probe, **kwargs):
            return owner._stat(probe, **kwargs)

        pathlib.Path.stat = path_stat
        return self

    def __exit__(self, *exc):
        pathlib.Path.stat = self.real_stat
        return False


class RejectSecondStat:
    """锁文件第二次 stat 抛真实 PermissionError：非 ENOENT 故障必须原样穿透。"""

    def __init__(self, target):
        self.target = target
        self.calls = 0
        self.real_stat = pathlib.Path.stat

    def _stat(self, probe, **kwargs):
        if probe == self.target:
            self.calls += 1
            if self.calls >= 2:
                raise PermissionError(13, "Permission denied", str(probe))
        return self.real_stat(probe, **kwargs)

    def __enter__(self):
        owner = self

        def path_stat(probe, **kwargs):
            return owner._stat(probe, **kwargs)

        pathlib.Path.stat = path_stat
        return self

    def __exit__(self, *exc):
        pathlib.Path.stat = self.real_stat
        return False


def build_tree(root):
    snap = root / "l" / "xdg" / "data" / "opencode" / "snapshot" / "global" / "16d8124e"
    snap.mkdir(parents=True)
    (snap / "index.lock").write_bytes(b"")
    stable = root / "l" / "w" / "src"
    stable.mkdir(parents=True)
    (stable / "graph.c").write_bytes(b"x" * 1024)
    return snap / "index.lock"
