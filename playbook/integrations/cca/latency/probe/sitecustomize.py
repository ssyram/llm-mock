"""Gate-subprocess child probe: interpreter entry/exit stamps, own CPU, http.client RPC spans.

Installed into the generated gate command's environment via PYTHONPATH by the
instrumented runner (observation only — no business behavior change). Spans go
to a per-process JSONL sidecar in $CCA_GATE_PROBE_DIR; a missing probe file is
reported by the associator as null, never zero.
"""
import atexit
import json
import os
import resource
import time

_DIR = os.environ.get("CCA_GATE_PROBE_DIR")


def _cpu_s():
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_utime + usage.ru_stime


def _stamp(event, **extra):
    row = {"event": event, "perf_ns": time.perf_counter_ns(), "unix_ns": time.time_ns(),
           "pid": os.getpid(), "agent": os.environ.get("FSM_AGENT_ID")}
    row.update(extra)
    with open(os.path.join(_DIR, "probe-%d.jsonl" % os.getpid()), "a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def _install_http_spans():
    import http.client
    pending = []
    original_request = http.client.HTTPConnection.request
    original_response = http.client.HTTPConnection.getresponse

    def request(self, method, url, body=None, headers={}, *, encode_chunked=False):
        span = {"channel": {"/rpc": "rpc", "/decide": "decide"}.get(str(url), "fsm"),
                "method": method, "url": str(url),
                "bytes": len(body) if isinstance(body, (str, bytes)) else 0,
                "send_ns": time.perf_counter_ns()}
        if isinstance(body, str) and body.startswith("{"):
            try:
                payload = json.loads(body)
                span["request_id"] = payload.get("request_id")
                span["rpc_method"] = payload.get("method")
            except ValueError:
                pass
        pending.append(span)
        try:
            return original_request(self, method, url, body, headers, encode_chunked=encode_chunked)
        except BaseException as error:
            pending.pop()
            span["error"] = "%s: %s" % (type(error).__name__, error)
            _stamp("http_span_error", **span)
            raise

    def getresponse(self):
        try:
            response = original_response(self)
        except BaseException as error:
            if pending:
                span = pending.pop()
                span["error"] = "%s: %s" % (type(error).__name__, error)
                _stamp("http_span_error", **span)
            raise
        if pending:
            span = pending[-1]
            span["status"] = response.status
            span["recv_ns"] = time.perf_counter_ns()
            span["resp_bytes"] = response.length if response.length is not None else -1
            _stamp("http_span", **span)
            pending.pop()
        return response

    http.client.HTTPConnection.request = request
    http.client.HTTPConnection.getresponse = getresponse


if _DIR:
    try:
        _stamp("entry", cpu_s=_cpu_s(), argv=json.dumps(os.sys.argv))
        _install_http_spans()

        def _exit_stamp():
            try:
                _stamp("exit", cpu_s=_cpu_s())
            except Exception:  # noqa: BLE001 - probe must never break the host
                pass
        atexit.register(_exit_stamp)
    except Exception as error:  # noqa: BLE001 - probe must never break the gate
        try:
            _stamp("probe_error", error="%s: %s" % (type(error).__name__, error))
        except Exception:
            pass
