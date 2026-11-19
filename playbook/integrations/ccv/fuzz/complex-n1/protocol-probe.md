# Read-only captured protocol replay probe (not native acceptance)

```user
- otherwise: true
```

```segment
$label: reply
command: python3 protocol_probe_segment.py
with:
  scenario: callgraph
cases:
  - exact: advance
    pass:
      to: reply
```

```user
- otherwise: true
  pass:
    to: reply
```
