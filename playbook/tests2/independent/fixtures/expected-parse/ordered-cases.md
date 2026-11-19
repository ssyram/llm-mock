# Ordered matcher selects the first successful case

```user
- contains: begin
  pass:
    to: FIRST
- any: true
  pass:
    to: SECOND
- otherwise: true
  pass:
    to: THIRD
```

```label
FIRST
```

```internal
command: node ../programs/branch-observer.mjs
with:
  file: ordered-branch.txt
  mode: first
cases:
  - otherwise: true
    pass:
      to: DONE
```

```label
SECOND
```

```internal
command: node ../programs/branch-observer.mjs
with:
  file: ordered-branch.txt
  mode: second
cases:
  - otherwise: true
    pass:
      to: DONE
```

```label
THIRD
```

```internal
command: node ../programs/branch-observer.mjs
with:
  file: ordered-branch.txt
  mode: third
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
