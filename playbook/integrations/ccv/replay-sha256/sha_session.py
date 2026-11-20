"""Real isolated FSM session and append-only current execution receipts."""
import json
import sqlite3
import time

from rc_fsm import FsmClient
from rc_lane import Lane, snapshot_ensure


class Session:
    def __init__(self, run_id, story="SHA256 archival business, reconstructed NL, current gates"):
        snapshot_ensure()
        self.lane = Lane(run_id, story).prepare()
        self.ws = self.lane.workspace
        self.id = run_id
        self.story = story
        self.log = (self.lane.out / "events.jsonl").open("a")
        self.fsm = FsmClient(self.lane.data_dir, self.lane.out / "events.jsonl",
                             timeout=14400, check_env=self.lane.env)

    def note(self, **row):
        self.log.write(json.dumps({"t": time.time(), **row}, ensure_ascii=False, default=str) + "\n")
        self.log.flush()

    def state(self):
        self.fsm.identity(self.id, "main", "fsm_get_state", self.ws)
        payload = self.fsm.expect("GET", "/state")
        nav = payload.get("navigation", payload)
        return nav.get("fsm_name") or payload.get("fsm_name"), nav.get("current_state") or payload.get("state_id")

    def step(self, target):
        result = self.fsm.transition_ok(self.id, "main", target,
            self.story + "; fixed Mock reconstruction; actual current hard checks", cwd=self.ws)
        self.note(op="transition-success", target=target, response=result["response"])
        return target

    def write(self, path, text):
        target = self.ws / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def commit(self, message):
        database = self.ws / "proof/nl-analysis/callgraph.db"
        if database.is_file() and self.state()[1] in {"V_A_INTENT", "V_A_LOOP", "V_A_LIFECYCLE", "V_A_SYNTH"}:
            with sqlite3.connect(database) as db:
                busy, _, _ = db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                if busy:
                    raise RuntimeError("live analysis reader; no transition with WAL tail")
        if self.lane.cli(["git", "status", "--porcelain"]).stdout.strip():
            self.lane.cli(["git", "add", "-A"])
            self.lane.cli(["git", "commit", "-m", message])

    def close(self):
        result = {"state": self.state(), "stopped_owned_processes": self.lane.stop()}
        (self.lane.out / "checkpoint.json").write_text(json.dumps(result, indent=2, default=str) + "\n")
        (self.lane.out / "workspace-ledger.txt").write_text(self.lane.cli(["git", "log", "--oneline"]).stdout)
        self.log.close()
