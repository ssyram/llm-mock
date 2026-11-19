"""节点 id 权威表：同一 C 源布局在任意 workspace 经真实 init 得到相同相对 id。

id 形如 p0/g0.c:L1::t0（file:line::name，相对 source root，不含绝对路径）。本模块在
scratch workspace 跑一次真实 state_preparation.prepare_workspace（真实 cca_state.py
init 子进程），从私有 DB 只读抽出 name→id 映射；entries/桥边的 id 因此来自产品输出，
不由测试伪造。lane 侧 Main init 落同一布局，case body 复核两处映射一致，不一致即
fail loud（id 假设失效，不得静默继续）。
"""
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

from cca_bench import state_preparation, unit_host


def identity_map(home, artifact, batch, para=2, session="pilot-identity"):
    """真实 init 一次，返回 {"by_name": {name: id}, "ids": [id...]}。"""
    home = Path(home)
    scratch = Path(tempfile.mkdtemp(prefix="pilot-idmap-"))
    workspace = scratch / "ws"
    config = state_preparation.sandbox_config(home, workspace, workspace / "src", session, para, batch)
    sandbox = unit_host.start_fsm(scratch / "fsm", config)
    try:
        state_preparation.prepare_workspace(home, workspace, artifact, scratch / "fsm",
                                            session=session, para=para, max_in_one_batch=batch)
        connection = sqlite3.connect("file:%s?mode=ro" % (workspace / "_cca_analysis/callgraph.db"), uri=True)
        try:
            rows = connection.execute("SELECT node_id, node_json FROM graph_nodes ORDER BY ordinal").fetchall()
        finally:
            connection.close()
    finally:
        sandbox.stop()
        shutil.rmtree(scratch, ignore_errors=True)
    by_name = {}
    for node_id, blob in rows:
        name = json.loads(blob)["content"]["name"]
        if name in by_name:
            raise RuntimeError("duplicate function name in identity map: %s" % name)
        by_name[name] = node_id
    if len(by_name) != len(artifact.nodes):
        raise RuntimeError("identity map %d != artifact nodes %d" % (len(by_name), len(artifact.nodes)))
    return {"by_name": by_name, "ids": [by_name[name] for name in artifact.nodes]}


def lane_identity_map(workspace):
    """lane 侧真实 init 后的 name→id（只读私有 DB）；DB 尚不存在（init 未发生）返回空表，
    不抢在机器 fault 之前抛错掩首错。"""
    database = Path(workspace) / "_cca_analysis" / "callgraph.db"
    if not database.is_file():
        return {}
    connection = sqlite3.connect("file:%s?mode=ro" % database, uri=True)
    try:
        rows = connection.execute("SELECT node_id, node_json FROM graph_nodes ORDER BY ordinal").fetchall()
    finally:
        connection.close()
    return {json.loads(blob)["content"]["name"]: node_id for node_id, blob in rows}
