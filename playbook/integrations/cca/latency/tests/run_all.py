"""跑全部短直接功能测试并汇总退出码（CI/父级一次执行入口）。"""
import subprocess
import sys
import time
from pathlib import Path

TESTS = ("test_graph_determinism.py", "test_bridge_plan.py", "test_worker_wait_overlap.py",
         "test_fsm_slot_policy.py", "test_fsm_slot_guard.py", "test_fsm_fifo_queue.py", "test_associate_negative.py", "test_cli_finish_receipt.py", "test_entries_bridge_cli.py",
         "test_run_pilot_negative.py", "test_rework_negative.py", "test_f1_rework.py", "test_f2_rework.py", "test_f3_rework.py", "test_f4_rework.py", "test_f5_rework.py",
         "test_b8_watch_race.py")


def main():
    results = {}
    for name in TESTS:
        started = time.monotonic()
        done = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / name)],
                              capture_output=True, text=True, timeout=600)
        results[name] = {"exitcode": done.returncode, "wall_s": round(time.monotonic() - started, 1),
                         "stdout_tail": (done.stdout or "").strip().splitlines()[-6:],
                         "stderr_tail": (done.stderr or "").strip().splitlines()[-6:]}
        print("[%s] exit=%d wall=%.1fs" % (name, done.returncode, results[name]["wall_s"]))
        for line in results[name]["stdout_tail"]:
            print("   " + line)
        for line in results[name]["stderr_tail"]:
            print("   E " + line)
    failures = [name for name, row in results.items() if row["exitcode"] != 0]
    print(json_summary(results, failures))
    return 1 if failures else 0


def json_summary(results, failures):
    import json
    return json.dumps({"tests": {name: {"exitcode": row["exitcode"], "wall_s": row["wall_s"]}
                                 for name, row in results.items()},
                       "failures": failures}, ensure_ascii=False)


if __name__ == "__main__":
    raise SystemExit(main())
