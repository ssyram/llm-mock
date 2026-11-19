# System matching is not restricted to the first step

```user
- exact: begin
```

```say
before import
```

```import
path: ./system-import-child.md
with: {}
```

```match system
- contains: local-policy
  pass:
    to: MATCHED
- otherwise: true
  pass:
    to: UNMATCHED
```

```label
MATCHED
```

```internal
command: node ../programs/branch-observer.mjs
with:
  file: system-branch.txt
  mode: matched
cases:
  - otherwise: true
    pass:
      to: DONE
```

```label
UNMATCHED
```

```internal
command: node ../programs/branch-observer.mjs
with:
  file: system-branch.txt
  mode: unmatched
cases:
  - otherwise: true
    pass:
      to: DONE
```

```label
DONE
```

```say
finished
```
