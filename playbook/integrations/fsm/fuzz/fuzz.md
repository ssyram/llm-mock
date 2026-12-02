---
vars:
  probeCount: 0
---
# Sum42 fuzz lane: invalid operations must be rejected with the FSM-documented
# shapes and must never change the state.

The model enters the real workflow, then probes each invalid operation in its
own Response. After every rejection it reads the state back: the state must
still be Compute (rejections have no side effects). The lane ends with the
regular gated completion.

```user
- contains: Sum42
```

```say
$label: enter
Entering Sum42 to fuzz its rejection behavior.
```

```call fsm_fsm_enter
name: Sum42
vars:
  base: "35"
```

```toolResult
- contains: '"fsm_name": "Sum42"'
```

## Fuzz probes — each rejection is validated, then the state is re-read

```say
$label: f1
Probe 1: a transition to a state that does not exist anywhere.
```

```call fsm_fsm_try_transition
target: Bogus
evidence: "Fuzz probe"
```

```toolResult
- contains: '"reason_code": "transition_unavailable"'
```

```call fsm_fsm_get_state
```

```toolResult
- contains: '"state_id": "Compute"'
```

```say
$label: f2
Probe 2: an available target without a fresh self-check token.
```

```call fsm_fsm_try_transition
target: Review
evidence: "Fuzz probe: no self-check submitted"
```

```toolResult
- contains: '"reason_code": "self_check_required"'
```

```call fsm_fsm_get_state
```

```toolResult
- contains: '"state_id": "Compute"'
```

```say
$label: f3
Probe 3: a self-check for a target that is not available.
```

```call fsm_fsm_submit_self_check
target: Bogus
checks:
  - property: "fuzz"
    satisfied: true
    evidence: "Fuzz probe"
```

```toolResult
- contains: '"status": "invalid_target"'
```

```call fsm_fsm_get_state
```

```toolResult
- contains: '"state_id": "Compute"'
```

```say
$label: f4
Probe 4: a const var on a reserved intrinsic key.
```

```call fsm_fsm_set_const_var
key: session_id
value: "evil"
```

```toolResult
- contains: "session_id"
```

```call fsm_fsm_get_state
```

```toolResult
- contains: '"state_id": "Compute"'
```

```say
$label: f5
Probe 5: a mutable var on a const key.
```

```call fsm_fsm_set_var
key: base
value: "99"
```

```toolResult
- contains: "base"
```

```call fsm_fsm_get_state
```

```toolResult
- contains: '"base": "35"'
```

```say
$label: f6
Probe 6: entering a workflow that was never registered.
```

```call fsm_fsm_enter
name: DoesNotExist
```

```toolResult
- contains: "DoesNotExist"
```

```call fsm_fsm_get_state
```

```toolResult
- contains: '"state_id": "Compute"'
```

```say
$label: f7
Probe 7: a subagent of an unknown type.
```

```call agent
description: "Fuzz probe"
prompt: "Must not start."
subagent_type: bogus
```

```toolResult
- contains: "bogus"
```

```say
$label: f8
Probe 8: a message to an unknown agent.
```

```call agent_send
target: nobody
message: "Fuzz probe"
```

```toolResult
- contains: "nobody"
```

```say
$label: f9
Probe 9: the status of an unknown agent.
```

```call agent_status
target: nobody
```

```toolResult
- contains: "nobody"
```

```say
$label: f10
Probe 10: a committed var that was never set.
```

```call fsm_fsm_get_var_committed
key: missing
```

```toolResult
- contains: '"value": null'
```

## The workflow still completes after all the rejections

```say
$label: legit
All rejections behaved. Writing the artifact now.
```

```call bash
command: "printf 42 > arithmetic.txt"
description: "Write the arithmetic artifact"
```

```toolResult
- contains: "(no output)"
```

```say
$label: legit-const
Committing the amount as a const var.
```

```call fsm_fsm_set_const_var
key: amount
value: "42"
```

```toolResult
- contains: '"ok": true'
```

```say
$label: legit-confirm
Confirming the const var landed before the gate.
```

```call fsm_fsm_get_state
```

```toolResult
- contains: '"amount": "42"'
```

```say
$label: legit-check
Submitting the self-check for Review.
```

```call fsm_fsm_submit_self_check
target: Review
checks:
  - property: "arithmetic artifact prepared"
    satisfied: true
    evidence: "arithmetic.txt written with 42"
```

```toolResult
- contains: '"status": "ready"'
```

```say
$label: legit-hard-gate
Trying the hard-gated transition.
```

```call fsm_fsm_try_transition
target: Review
evidence: "Hard check verified"
```

```toolResult
- contains: '"current_state": "Review"'
```

```say
$label: legit-soft-check
Submitting the self-check for Done.
```

```call fsm_fsm_submit_self_check
target: Done
checks:
  - property: "review feedback consumed"
    satisfied: true
    evidence: "arithmetic.txt contains 42"
```

```toolResult
- contains: '"status": "ready"'
```

```say
$label: legit-soft-gate
Trying the soft-gated transition.
```

```call fsm_fsm_try_transition
target: Done
evidence: "Soft review requested"
```

```toolResult
- contains: '"current_state": "Done"'
```

```say
$label: legit-exit-check
Submitting the exit self-check.
```

```call fsm_fsm_submit_self_check
target: _fsm_exit
checks:
  - property: "done"
    satisfied: true
    evidence: "All fuzz probes rejected without side effects"
```

```toolResult
- contains: '"status": "ready"'
```

```say
$label: legit-exit
Popping the frame.
```

```call fsm_fsm_try_transition
target: _fsm_exit
evidence: "Terminal state reached"
```

```toolResult
- contains: '"current_state": "S_default"'
```

```say
$label: final
Fuzz lane complete: every invalid operation was rejected and the workflow still finished.
```
