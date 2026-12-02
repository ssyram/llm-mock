---
vars:
  done: false
---
# Judge sessions (stop gate and soft review): both are answerable from the
# request alone. The stop judge's verdict follows the authoritative stop facts
# in its system prompt; the soft reviewer reads the real artifact and verdicts
# on its actual content.

```user
- any: true
```

```segment
$label: streak
command: node programs/judge-step.mjs
save:
  done: done
cases:
  - exact: terminal
```
