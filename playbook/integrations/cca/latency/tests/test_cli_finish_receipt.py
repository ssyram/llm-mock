"""真实生成提交命令的直接功能测试（无 OC 层）：真 init→reserve→真实任务包→最小稿→真 finish。

证明可独立验证的最小链：finish 回执的 accepted 消费（reports 逐目标）、任务完成与
session 退出区分（不带 --close-fsm 也接受）、生产 CLI 的 flags 冲突首错（entries 替换与
add_entries 互斥）与未知任务首错原样上浮。reserve/finish 全走真实常驻服务与 SQLite。
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap, FROZEN_HOME  # noqa: E402

bootstrap()
from cca_bench.unit_env import UnitEnv  # noqa: E402
from cca_bench.worker_material import worker_prepare  # noqa: E402
from cca_bench.unit_fixtures import Builder  # noqa: E402
from pilot.service_stop import ServiceStopper  # noqa: E402


class RunShim:
    def __init__(self, home, run_dir):
        self.home, self.run_dir = Path(home), Path(run_dir)
        self.case = {"params": {}}
        self.controller = ServiceStopper(self.run_dir)

    def own(self, item):
        return item


def test_real_finish_accepts_and_receipt_is_consumable(tmp):
    builder = Builder("cli-finish", 1)
    builder.singles(6)
    artifact = builder.build()
    run = RunShim(FROZEN_HOME, Path(tmp) / "run")
    env = UnitEnv(run, artifact, para=2, max_in_one_batch=4).start()
    try:
        record = env.reserve("t-reserve", batch=4, new=2)
        batches = record["payload"]["batches"]
        assert batches, "reserve 必须返回真实批次"
        batch = batches[0]
        agent = env.bind(batch)
        package, findings_path = worker_prepare(env.cli, batch["task_id"], agent)
        assert package["task_dir"] and package["targets"], "真实任务包必须可读"
        finish = env.finish(batch["task_id"], agent, findings_path)
        payload = finish["payload"] or {}
        assert payload.get("status") == "accepted", json.dumps(payload)[:400]
        reports = payload.get("reports")
        rows = reports if isinstance(reports, list) else list((reports or {}).values())
        assert rows and all(row.get("status") == "accepted" for row in rows), \
            "回执逐目标必须可消费且全接受: %s" % json.dumps(reports)[:300]
        accepted_ids = {row.get("target") or row.get("id") for row in rows}
        batch_ids = {target["id"] if isinstance(target, dict) else target
                     for target in (batch.get("targets") or [])}
        if batch_ids:
            assert accepted_ids == batch_ids, "回执目标集＝批次目标集"
        state = env.state()
        assert state["tasks"][batch["task_id"]]["state"] == "finished", "任务完成不依赖 --close-fsm（session 退出另算）"
        return {"task_id": batch["task_id"], "agent": agent, "env": env}
    except BaseException:
        env.stop_service()
        raise


def test_flags_conflict_first_error(tmp, env=None, task=None):
    conflict = Path(tmp) / "conflict.json"
    conflict.write_text(json.dumps({"entries": [], "add_entries": []}), encoding="utf-8")
    record = env.cli.run("update", ["--input", str(conflict)], operation="t-conflict",
                         expected_outcome="expected_rejection")
    error_text = str(record.get("error") or record.get("payload") or "")
    assert record["actual_outcome"] != "success" and "add_entries cannot be combined" in error_text, \
        "flags 冲突必须首错原样上浮: %s" % error_text[:300]


def test_unknown_task_first_error(tmp, env=None, task=None):
    bogus = Path(tmp) / "empty-findings.json"
    bogus.write_text('{"edges":[]}', encoding="utf-8")
    record = env.cli.run("finish", ["--task-id", "task-does-not-exist", "--input", str(bogus)],
                         agent="bw-404", operation="t-404", expected_outcome="expected_rejection")
    payload = record.get("payload") or {}
    assert record["actual_outcome"] != "success" and payload.get("status") == "error", "未知任务必须拒绝"
    assert "task-does-not-exist" in str(payload.get("error")), "首错必须原样保留在回执: %s" % payload.get("error")


def run():
    with tempfile.TemporaryDirectory(prefix="pilot-cli-test-") as tmp:
        context = test_real_finish_accepts_and_receipt_is_consumable(tmp)
        try:
            test_flags_conflict_first_error(tmp, env=context["env"])
            test_unknown_task_first_error(tmp, env=context["env"])
        finally:
            context["env"].stop_service()
        print("PASS test_real_finish_accepts_and_receipt_is_consumable")
        print("PASS test_flags_conflict_first_error")
        print("PASS test_unknown_task_first_error")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
