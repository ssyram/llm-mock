# N1 real-source representative Analysis graph

Only model choices/text are mocked. Production tools and SYNTH gates remain live.

```user
- otherwise: true
```

```segment
$label: reply
command: python3 n1_segment.py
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
