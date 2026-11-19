#!/usr/bin/env python3
"""Shared bounded-driving primitives for the EV real-OC runners.

Identity is hard-bound to the 5829 frozen source (version + manifest sha);
every wait is bounded; nothing here starts anything on its own.
"""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

VERSION = "2026.11.13-1"
# Default binds the original frozen 5829 source; a different frozen SUT (e.g.
# git-archive 944a5a46) must pass its own manifest sha explicitly via
# EV_SUT_MANIFEST_SHA -- the check itself stays hard either way.
MANIFEST_SHA = os.environ.get("EV_SUT_MANIFEST_SHA", "0d678af686d2994388a7b9428dea7145ea1576d0984564c880f4d35c4cd34218")
DEFAULT_SUT = os.environ.get("OC_MOCK_PRODUCT", "/tmp/oc-ev5829-sut/current-sut")


class Refused(Exception):
    """Environment/identity refusal before any product process starts."""


def verify_sut(sut):
    root = Path(sut).resolve()
    version = root / ".version"
    manifest = root.parent / "source-manifest.json"
    if not version.is_file() or version.read_text(encoding="utf-8").strip() != VERSION:
        raise Refused(f"SUT .version != {VERSION}: {sut}")
    if not manifest.is_file() or hashlib.sha256(manifest.read_bytes()).hexdigest() != MANIFEST_SHA:
        raise Refused(f"SUT manifest sha mismatch: {manifest}")
    return root


def add_sys_paths(sut):
    sys.path.insert(0, str(Path(sut) / "scripts" / "tests"))
    sys.path.insert(0, str(Path(sut) / "scripts"))


def tool_results(lane):
    """Every JSON object the scripted provider saw in tool results, in order."""
    found = []
    for request in lane.calls:
        for message in request.get("messages", []):
            if message.get("role") != "tool":
                continue
            content = message.get("content", "")
            candidates = []
            try:
                candidates = [json.loads(content)]
            except (json.JSONDecodeError, TypeError):
                for line in str(content).splitlines():
                    try:
                        candidates.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
            found.extend(value for value in candidates if isinstance(value, dict)
                         and not ("component" in value and "event" in value))
    return found


def by_operation(lane):
    return {row.get("operation"): row for row in tool_results(lane) if row.get("operation")}


def prompt_bounded(lane, scenario, session, label, timeout_s):
    lane.prompt(session, label)
    done = scenario.done[label].wait(timeout_s)
    return done, getattr(lane, "provider_error", None)


def child_session(lane, root, known, wait_s=0.0):
    """First undiscovered general child of root; bounded host-listing wait
    (a freshly dispatched worker's session may lag the dispatch confirm)."""
    deadline = time.monotonic() + max(0.0, wait_s)
    while True:
        for row in lane.request("GET", "/session"):
            if row.get("parentID") == root and row.get("agent") == "general" and row["id"] not in known:
                known.add(row["id"])
                return row["id"]
        if time.monotonic() >= deadline:
            return None
        time.sleep(min(1.0, deadline - time.monotonic()))


class Verdict:
    def __init__(self, meta):
        self.meta, self.problems, self.checks = meta, [], []

    def check(self, name, ok, detail=""):
        self.checks.append({"name": name, "ok": bool(ok), "detail": str(detail)[:400]})
        if not ok:
            self.problems.append(f"{name}: {str(detail)[:400]}")

    def write(self, path):
        Path(path).write_text(json.dumps({**self.meta, "checks": self.checks,
                                          "problems": self.problems, "green": not self.problems},
                                         ensure_ascii=False, indent=1), encoding="utf-8")

    def exit_code(self):
        return 0 if not self.problems else 5
