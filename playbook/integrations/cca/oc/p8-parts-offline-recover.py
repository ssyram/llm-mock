#!/usr/bin/env python3
"""P8 离线恢复：从已停 run 的 OC db+WAL 只读副本恢复真实 completed tool parts / state.time。

- 输入取证目录含 pristine 三件套(opencode.db/-wal/-shm 的字节副本)；绝不触碰原库、不启服务；
- 解析前在临时目录再复制一份工作副本(sqlite 打开会改 -shm)，pristine 保持与原件逐字节一致；
- 若目录内有 provenance.json 则先校验 pristine hash 一致(篡改=exit 2)；
- schema 从副本实读(sqlite_master + PRAGMA table_info)，不硬编码猜表。真实形状(实测)：
  part.data JSON 的 state 为对象 {status,...,time:{start,end}}，时间=epoch 毫秒(UTC wall)；
- 输出标注离线来源/时钟域；不宣称实时 HTTP 采集成功(实时 probe 失败事实保留在侧车原件里)。
"""
import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def iso_ms(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def copy_intact(pristine, work):
    work.mkdir(parents=True)
    for name in ("opencode.db", "opencode.db-wal", "opencode.db-shm"):
        src = pristine / name
        if src.is_file():
            shutil.copy2(src, work / name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--forensics-dir", required=True)
    ap.add_argument("--session", action="append", help="可多次；缺省=全部 session")
    ap.add_argument("--verify-source", help="可选：原始 db 目录仍存在时校验原件 hash 未变")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    fd = Path(a.forensics_dir)
    pristine = fd / "pristine"
    if not (pristine / "opencode.db").is_file():
        return sys_exit(a, {"error": f"pristine db 不存在: {pristine}"}, 3)

    prov = {}
    if (fd / "provenance.json").is_file():
        prov = json.loads((fd / "provenance.json").read_text(encoding="utf-8"))
        for name, meta in (prov.get("files") or {}).items():
            if sha256(pristine / name) != meta.get("sha256"):
                return sys_exit(a, {"error": f"pristine/{name} hash 与 provenance 不符(取证副本被改动)"}, 2)
    if a.verify_source:
        src = Path(a.verify_source)
        for name in ("opencode.db", "opencode.db-wal", "opencode.db-shm"):
            if (src / name).is_file() and sha256(src / name) != sha256(pristine / name):
                return sys_exit(a, {"error": f"原始 {name} 与取证副本不一致(原库被改动?)"}, 2)

    with tempfile.TemporaryDirectory(prefix="p8-oc-") as tmp:
        work = Path(tmp) / "w"
        copy_intact(pristine, work)
        con = sqlite3.connect(f"file:{work}/opencode.db?mode=ro", uri=True)
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"part", "session"} <= tables:
            return sys_exit(a, {"error": f"副本缺 part/session 表: {sorted(tables)}"}, 3)
        schema = {t: [c[1] for c in con.execute(f"PRAGMA table_info({t})")] for t in {"part", "message", "session"} & tables}
        sessions = con.execute("SELECT id, title, directory, time_created, time_updated FROM session").fetchall()
        wanted = set(a.session or [s[0] for s in sessions])
        out_sessions = {}
        for sid, title, directory, tc, tu in sessions:
            if sid not in wanted:
                continue
            rows = con.execute("SELECT id, time_updated, data FROM part WHERE session_id=? ORDER BY time_updated", (sid,)).fetchall()
            stats, completed = {}, []
            for pid, ptu, data in rows:
                try:
                    d = json.loads(data)
                except ValueError:
                    continue
                state = d.get("state")
                status = state.get("status") if isinstance(state, dict) else state
                key = f"{d.get('type')}/{status}"
                stats[key] = stats.get(key, 0) + 1
                if d.get("type") == "tool" and status in ("completed", "success"):
                    t = (state.get("time") or {}) if isinstance(state, dict) else {}
                    end = t.get("end") if isinstance(t, dict) else t
                    completed.append({"part_id": pid, "time_end_ms": end, "part_updated_ms": ptu})
            last = max((c for c in completed if c["time_end_ms"] is not None),
                       key=lambda c: c["time_end_ms"], default=None)
            if last:
                last["iso"] = iso_ms(last["time_end_ms"])
            out_sessions[sid] = {"title": title, "directory": directory,
                                 "time_created_ms": tc, "time_updated_ms": tu, "iso_updated": iso_ms(tu),
                                 "parts_total": len(rows), "by_type_status": stats,
                                 "completed_tool_parts": len(completed),
                                 "last_completed_tool_part": last}
        con.close()

    result = {"offline_recovery": True,
              "source": prov.get("source") or {"forensics_dir": str(fd)},
              "copy_integrity": "pristine hash 与 provenance 校验一致" if prov else "无 provenance.json, 跳过校验",
              "schema": {"tables": schema, "part_data_shape": "state 对象{status,time{start,end}}; 时间=epoch 毫秒 UTC wall"},
              "clock_domain": "OC db 原生整数毫秒 epoch(UTC wall); 与侧车采样 wall_ns 分列; 不与 receipt 单调钟混算",
              "sessions": out_sessions,
              "notes": ["离线副本恢复，非实时HTTP采集；本次实时 probe 未取得(endpoint unreachable/shape unknown)是独立事实，保留在侧车原件"]}
    sys_exit(a, result, 0)


def sys_exit(a, doc, code):
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: doc[k] for k in doc if k != "sessions"} if "sessions" in doc else doc, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
