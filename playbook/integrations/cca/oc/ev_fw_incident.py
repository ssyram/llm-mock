#!/usr/bin/env python3
"""Failure-scene preservation for EV framework lanes (first-error duty, secret-safe).

Capture runs BEFORE any teardown and writes a minimal readable scene into the
attempt's ctrl dir. SECURITY: nothing is copied verbatim — the FSM service
marker is reduced to a non-sensitive field whitelist; argv, logs, listings and
exception reprs pass a credential scrubber (token/apiKey/Authorization/secret/
password/Bearer shapes). auth.token/*.sock files are never read. Dir 0700,
files 0600. Best-effort: capture errors land in the scene (or a fallback note)
and are swallowed so the original exception always propagates unchanged.
"""
import json
import os
import re
import time
from pathlib import Path

SECRET_NAMES = ("auth.token",)
SECRET_SUFFIXES = (".sock",)
SERVICE_WHITELIST = ("pid", "port", "status", "authority", "loads", "version",
                     "name", "started_at", "fsm", "session_id")
_CREDENTIAL = re.compile(
    r"(?i)(token|api[_-]?key|authorization|secret|password)"
    r"(\s*[\"'=:]\s*)([^\s\"',}]+)")
_BEARER = re.compile(r"(?i)\bbearer\s+[^\s\"',}]+")


def scrub(text):
    text = _BEARER.sub("Bearer <redacted>", str(text))
    return _CREDENTIAL.sub(lambda m: m.group(1) + m.group(2) + "<redacted>", text)


def _is_secret(path):
    name = Path(path).name
    return name in SECRET_NAMES or name.endswith(SECRET_SUFFIXES)


def _owned_processes(lane):
    records = []
    for process in getattr(lane, "processes", []) or []:
        argv = getattr(process, "args", None) or []
        if isinstance(argv, (list, tuple)):
            argv = [scrub(part)[:120] for part in argv[:4]]
        try:
            poll = process.poll()
        except Exception as exc:  # noqa: BLE001 - record, never raise
            poll = f"poll-error:{type(exc).__name__}"
        records.append({"pid": getattr(process, "pid", None), "argv_head": argv, "poll": poll})
    return records


def _tree_listing(root, limit=400):
    entries = []
    root = Path(root)
    if not root.exists():
        return entries
    for path in sorted(root.rglob("*")):
        if len(entries) >= limit:
            entries.append("...truncated...")
            break
        rel = str(path.relative_to(root))
        entries.append((rel + "/") if path.is_dir() else rel)
    return entries


def _service_marker(source):
    try:
        document = json.loads(Path(source).read_text(errors="replace"))
    except Exception as exc:  # noqa: BLE001
        return {"parse_error": f"{type(exc).__name__}: {exc}"}
    if not isinstance(document, dict):
        return {"unexpected_shape": type(document).__name__}
    return {key: document[key] for key in SERVICE_WHITELIST if key in document}


def capture_incident(lane, ctrl, stage, exception=None):
    """Best-effort secret-safe scene capture; returns incident dir or None; never raises."""
    try:
        incident = Path(ctrl) / f"incident-{time.time_ns()}"
        incident.mkdir(parents=True, mode=0o700)
        os.chmod(incident, 0o700)
        scene = {"stage": stage,
                 "captured_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "exception": scrub(repr(exception)) if exception is not None else None,
                 "owned_processes": _owned_processes(lane),
                 "clocks": {"capture_start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                 "errors": []}

        def keep(relpath, text):
            target = incident / relpath
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(scrub(text)[-20000:])
            os.chmod(target, 0o600)

        root = getattr(lane, "root", None)
        if root is not None:
            scene["tempdir_listing"] = _tree_listing(root)
            service = Path(root) / "fsm" / "service.json"
            if service.is_file():
                keep("fsm-service-marker.json", json.dumps(_service_marker(service), indent=1))
        for name in ("oc.log", "fsm.log", "hook-stderr.log", "hook-calls.log"):
            source = Path(getattr(lane, "output", ".")) / name
            if source.is_file():
                keep(f"logs/{name}", source.read_text(errors="replace"))
        server = getattr(lane, "mock_server", None)
        if server is not None:
            try:
                scene["mock_server_poll"] = server.poll()
            except Exception as exc:  # noqa: BLE001
                scene["mock_server_poll"] = f"poll-error:{type(exc).__name__}"
        scene["clocks"]["capture_end_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        (incident / "scene.json").write_text(json.dumps(scene, indent=1, ensure_ascii=False))
        os.chmod(incident / "scene.json", 0o600)
        return incident
    except Exception as exc:  # noqa: BLE001 - never mask the original exception
        try:
            fallback = Path(ctrl) / "incident-capture-failed.txt"
            fallback.write_text(f"{type(exc).__name__}: {exc}\n")
            os.chmod(fallback, 0o600)
        except Exception:  # noqa: BLE001
            pass
        return None
