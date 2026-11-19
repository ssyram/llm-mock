---
params:
  remaining: 3
vars:
  next: 0
---
# Finite recursive function call

```internal
command: node ../programs/recursion-step.mjs
with:
  remaining: "{{ params.remaining }}"
save:
  next: next
cases:
  - exact: recurse
    pass:
      to: RECURSE
  - exact: done
    pass:
      to: RETURN
```

```label
RECURSE
```

```import
path: ./recursive-import.md
with:
  remaining: "{{ vars.next }}"
```

```label
RETURN
```
