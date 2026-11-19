# Imported system matcher

```match system
- contains: child-policy
  pass:
    to: CHILD_MATCHED
- otherwise: true
  pass:
    to: CHILD_RETURN
```

```label
CHILD_MATCHED
```

```internal
command: node ../programs/segment-decision.mjs
with:
  mode: child
cases:
  - otherwise: true
```

```label
CHILD_RETURN
```
