# Compaction is an explicit classification, not history recovery

```user
- any: true
```

```match compaction
- judge: node ../programs/compaction-classifier.mjs
  pass:
    to: CLASSIFIED
- otherwise: true
  pass:
    to: ORDINARY
```

```label
CLASSIFIED
```

```internal
command: node ../programs/branch-observer.mjs
with:
  file: compaction-branch.txt
  mode: classified
cases:
  - otherwise: true
    pass:
      to: DONE
```

```label
ORDINARY
```

```internal
command: node ../programs/branch-observer.mjs
with:
  file: compaction-branch.txt
  mode: ordinary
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
