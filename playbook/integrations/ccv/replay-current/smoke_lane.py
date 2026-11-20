#!/usr/bin/env python3
"""lane 搭建冒烟：私有 env + FSM server + install.py workspace，验证后干净停止。"""
import sys
import time

from rc_lane import Lane, snapshot_ensure

run_id = sys.argv[1] if len(sys.argv) > 1 else f"smoke-{time.strftime('%Y%m%dT%H%M%S')}"
snapshot_ensure()
lane = Lane(run_id, "lane-smoke").prepare()
print(lane.provenance())
print("workspace:", lane.workspace)
print(lane.cli(["git", "log", "--oneline"], check=False).stdout)
print("stop:", lane.stop()["stopped"])
