---
vars:
  workerDone: ""
---
# Sum42: a real FSM workflow end to end (Pi + fsm-compatible, real daemon)

The user asks for a gated computation. The model enters the Sum42 workflow on
the real FSM daemon, prepares the artifact, tries an impossible transition and
an impossible stop, passes the hard-check gate into Review, dispatches a
SumWorker subagent and inspects it while it runs, reads its report from the
worktree, passes the soft-review gate into Done, and exits the FSM through
`_fsm_exit`.

Every `call` is one real tool the host exposes, in its own Response (same-batch
calls may be reordered by the host, so ordering-sensitive steps are never
batched). Every `toolResult` case states what the real daemon must answer.

```user
- contains: Sum42
```

## Phase 1 — enter and prepare

```say
$label: enter
Entering the Sum42 workflow with base 35.
```

```call fsm_fsm_enter
name: Sum42
vars:
  base: "35"
```

```toolResult
- contains: '"base": "35"'
```

```say
$label: write-artifact
Writing the arithmetic artifact the gates will inspect.
```

```call bash
command: "printf 42 > arithmetic.txt"
description: "Write the arithmetic artifact"
```

```toolResult
- contains: "(no output)"
```

## Phase 2 — the gate rejects what is not ready

The workflow only allows Compute→Review. Asking for Done first must be blocked
with `transition_unavailable`, and the blocked receipt must show the available
target instead.

```say
$label: probe-blocked
Before preparing the var, I probe the Done target to record the refusal.
```

```call fsm_fsm_try_transition
target: Done
evidence: "Negative probe: target must be unavailable from Compute"
```

```toolResult
- contains: '"reason_code": "transition_unavailable"'
```

```say
$label: commit-var
The refusal is on record. Now I make the amount a const var so the hard check
can read it from the committed view.
```

```call fsm_fsm_set_const_var
key: amount
value: "42"
```

```toolResult
- contains: '"ok": true'
```

```say
$label: self-check-review
Submitting the self-check for the Review target.
```

```call fsm_fsm_submit_self_check
target: Review
checks:
  - property: "arithmetic artifact prepared"
    satisfied: true
    evidence: "arithmetic.txt written with 42 and amount committed as const"
```

```toolResult
- contains: '"status": "ready"'
```

## Phase 3 — a stop the gate must refuse

A pure say ends the turn, which triggers the Stop gate. The workflow is at
Compute, a non-exit state, so the stop judge must block it and its reason must
come back as the next user message.

```say
$label: pause-attempt
I will pause here before the hard gate.
```

```user
$label: stop-blocked
- contains: "FSM Stop"
  pass:
    to: hard-gate
```

```say
$label: hard-gate
The stop was refused with the judge's reason. Trying the Review transition:
the daemon runs the hard check against the committed amount, and the finish
script commits the finished flag.
```

```call fsm_fsm_try_transition
target: Review
evidence: "Hard check reads committed amount 42 from arithmetic.txt"
```

```toolResult
- contains: '"current_state": "Review"'
```

```say
$label: state-after-gate
Confirming the new state and the committed vars.
```

```call fsm_fsm_get_state
```

```toolResult
- contains: '"fsm_name": "Sum42"'
- contains: '"amount": "42"'
```

## Phase 4 — dispatch and run the worker

The worker claims the dispatched SumWorker, passes its own hard gate, exits
its FSM, publishes product.txt and worker.sent in its worktree, and then
holds alive: per the mock protocol (DESIGN.md Step 4), no message may be
steered into the busy root and its completion notice must not fire mid-run.
The root reads the report from the worktree files.

```say
$label: dispatch
Now I dispatch a SumWorker subagent through the FSM dispatch queue.
```

```call fsm_fsm_dispatch_subagent
fsm: SumWorker
vars:
  ticket: first
```

```toolResult
- contains: '"ok": true'
```

```say
$label: start-worker
The dispatch entry is queued. Starting the worker session with the host
agent tool.
```

```call agent
description: "SumWorker product"
prompt: "WORKER_MARKER\nRun the SumWorker workflow: compute 6*7, write product.txt in your working directory, set the product var, pass your gates, exit your FSM, then touch worker.sent and hold."
subagent_type: general
name: worker
```

```toolResult
- contains: 'Started general agent "worker"'
```

```say
$label: inspect-roster
The worker is running in the background. Listing the agent roster.
```

```call agent_list
```

```toolResult
- contains: "\tself\trunning"
```

```say
$label: inspect-worker
Inspecting the live worker: the status must show it as a running child.
```

```call agent_status
target: worker
```

```toolResult
- contains: 'relation: child'
```

```say
$label: await-report
The worker is alive. Waiting until it publishes worker.sent in its worktree.
```

```call bash
command: "while ! ls .opencode/worktrees/*/worker.sent >/dev/null 2>&1; do sleep 0.1; done; printf worker-reported"
description: "Wait for the worker's report marker"
```

```toolResult
- contains: "worker-reported"
```

```say
$label: read-report
Reading the product the worker published in its worktree.
```

```call bash
command: "cat .opencode/worktrees/*/product.txt"
description: "Read the worker's product"
```

```toolResult
- contains: "42"
```

## Phase 5 — the soft-review gate

```say
$label: review
The worker's product is in. Submitting the self-check for Done.
```

```call fsm_fsm_submit_self_check
target: Done
checks:
  - property: "review feedback consumed"
    satisfied: true
    evidence: "arithmetic.txt contains 42; worker product read back as 42"
```

```toolResult
- contains: '"status": "ready"'
```

```say
$label: soft-gate
Trying the Done transition: the soft reviewer reads arithmetic.txt and
returns a structured verdict before the state may advance.
```

```call fsm_fsm_try_transition
target: Done
evidence: "Soft review of arithmetic.txt requested"
```

```toolResult
- contains: '"current_state": "Done"'
```

```say
$label: finished-flag
Reading the flag the finish script committed when the hard gate passed.
```

```call fsm_fsm_get_var_committed
key: finished
```

```toolResult
- contains: '"value": "yes"'
```

## Phase 6 — exit the FSM and wrap up

The FSM is exited first; the wrap-up message to the worker happens after the
frame is popped, where its side effects cannot disturb the gated flow. The
worker is left holding (it dies with the process at run end; an agent_stop
would emit a cancellation notice that arrives adjacent to its own receipt,
which the mock protocol cannot absorb — see DESIGN.md Step 4).

```say
$label: exit-check
Both gates accepted. Self-checking the implicit exit target.
```

```call fsm_fsm_submit_self_check
target: _fsm_exit
checks:
  - property: "committed result verified"
    satisfied: true
    evidence: "finished flag committed as yes"
```

```toolResult
- contains: '"status": "ready"'
```

```say
$label: exit
Popping the frame through the implicit exit transition.
```

```call fsm_fsm_try_transition
target: _fsm_exit
evidence: "Terminal state reached with both gates accepted"
```

```toolResult
- contains: '"current_state": "S_default"'
```

```say
$label: message-worker
The FSM is exited. Sending the holding worker a wrap-up message it will
consume after this run ends.
```

```call agent_send
target: worker
message: "Wrap up: the run is complete."
```

```toolResult
- contains: "Accepted for"
```

```say
$label: final
Computed result: 42; worker product 42. The FSM is exited and the run is complete.
```
