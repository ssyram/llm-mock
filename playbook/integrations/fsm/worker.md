---
vars:
  done: false
---
# SumWorker child session: claim the dispatched workflow, pass its gate,
# report to the root, and exit. The step program derives every decision from
# the transcript alone (deterministic per prefix).

```user
- any: true
```

```segment
$label: streak
command: node programs/worker-step.mjs
save:
  done: done
cases:
  - exact: terminal
    pass:
      to: finish
  - exact: idle
    pass:
      to: wait
```

```say
$label: wait
worker idle
```

```user
- any: true
  pass:
    to: streak
```

```say
$label: finish
Worker done: product 42 computed and reported to the root session.
```
