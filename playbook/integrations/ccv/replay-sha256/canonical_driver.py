"""Replace only transport calls with the installed canonical FSM tool implementation."""
import hashlib
import json
import os
from pathlib import Path

from canonical_mcp import CLIENT, CanonicalMcp


def mock_env(fsm, cwd):
    out = fsm.log_path.parent
    bindir = out / "mock-reviewer-bin"
    bindir.mkdir(parents=True, exist_ok=True)
    shim = bindir / "claude"
    source = Path(__file__).resolve().parent / "mock_reviewer.py"
    content = f'#!/usr/bin/env bash\nexec python3 "{source}" "$@"\n'
    if shim.exists():
        shim.read_bytes()
    shim.write_text(content)
    shim.chmod(0o755)
    env = dict(fsm.check_env or os.environ)
    env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", os.defpath)
    env["CCV_FIXED_MOCK_REVIEW_DIR"] = str(out / "canonical-review-captures")
    env["CCV_COQ_MAX_JOBS"] = "2"
    env["FSM_CLIENT_LOG"] = str(out / "canonical-client.log")
    for key in list(env):
        if key.startswith(("ANTHROPIC_", "OPENAI_", "OPENROUTER_", "ZHIPU_")):
            env.pop(key)
    return env


def transition(fsm, session, agent, target, evidence, tool="fsm_try_transition", cwd=None):
    import canonical_host
    env = mock_env(fsm, cwd)
    canonical_host.register(fsm, session, cwd, env)
    transport = CanonicalMcp(Path(cwd), env, fsm.log_path.parent / "canonical-stderr.log")
    try:
        canonical_host.tool(fsm, transport, session, agent, "fsm_submit_self_check",
                            {"target": target, "checks": []}, cwd, env)
        result = canonical_host.tool(fsm, transport, session, agent, "fsm_try_transition",
                                     {"target": target, "evidence": evidence}, cwd, env)
        fsm._note(op="canonical-transition", target=target, session=session, agent=agent,
                  canonical_client=CLIENT, client_sha256=hashlib.sha256(Path(CLIENT).read_bytes()).hexdigest(),
                  client_pid=transport.process.pid, result=result,
                  reviewer_backend="real canonical Claude judge, local explicit Mock CLI")
        accepted = result.get("status") == "accept"
        return {"stage": "done" if accepted else "canonical-reject", "status": 200 if accepted else 422,
                "response": json.dumps(result, ensure_ascii=False)}
    finally:
        transport.close()


def exit(fsm, session, agent, cwd):
    import canonical_host
    env = mock_env(fsm, cwd)
    canonical_host.register(fsm, session, cwd, env)
    transport = CanonicalMcp(Path(cwd), env, fsm.log_path.parent / "canonical-stderr.log")
    try:
        canonical_host.tool(fsm, transport, session, agent, "fsm_submit_self_check",
                            {"target": "_fsm_exit", "checks": []}, cwd, env)
        result = canonical_host.tool(fsm, transport, session, agent, "exit_fsm", {}, cwd, env)
        fsm._note(op="canonical-exit", session=session, agent=agent, result=result)
        return result
    finally:
        transport.close()


def install():
    from rc_fsm import FsmClient
    FsmClient.transition = transition
    FsmClient.exit = exit
