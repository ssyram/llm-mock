"""case 异常路径落盘：原首错＋traceback 尾段＋首个机器 fault＋fsm 槽尾迹＋cleanup 回执。"""
import json
import traceback
from pathlib import Path


def dump_failure(run_dir, error, machine_box):
    """异常路径落盘：原首错＋traceback 尾段＋首个机器 fault＋真实 cleanup 回执。"""
    machine = (machine_box or {}).get("machine")
    fault = machine.faults[0] if machine is not None and getattr(machine, "faults", None) else None
    slots = machine.fsm_slot_summary() if machine is not None and hasattr(machine, "fsm_slot_summary") else None
    slot_tail = list(getattr(machine, "fsm_slot_events", []))[-64:] if machine is not None else []
    chained = "".join(traceback.format_exception(type(error), error, error.__traceback__))[-4000:]
    document = {"primary_error": "%s: %s" % (type(error).__name__, error),
                "traceback_tail": chained,
                "first_machine_fault": fault,
                "fsm_slots": slots, "fsm_slot_events_tail": slot_tail,
                "watch_walk": getattr(machine, "watch_walk", None),
                "cleanup": getattr(error, "cleanup", None)}
    _write_cleanup(run_dir, document)
    return document


def _write_cleanup(run_dir, document):
    try:
        directory = Path(run_dir)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "cleanup.json").write_text(json.dumps(document, ensure_ascii=False, indent=1),
                                                 encoding="utf-8")
    except OSError:
        pass
