---
vars:
  count: 0
---
# A backward label loop executes the same call dynamically

```user
- exact: begin
```

```label
LOOP
```

```say
probe
```

```call bash
command: printf loop
```

```internal
command: node ../programs/counter-program.mjs
with:
  count: "{{ vars.count }}"
  limit: 3
  observationFile: label-loop-observations.json
save:
  count: next
cases:
  - exact: again
    pass:
      to: LOOP
  - exact: done
    pass:
      to: DONE
```

```label
DONE
```

```say
finished
```
