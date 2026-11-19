# Native CCV Analysis stop

Only the model's decisions are mocked. The committed CCV harness runs all tools and gates.

```user
- otherwise: true
```

```segment
$label: reply
command: python3 normal_segment.py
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
