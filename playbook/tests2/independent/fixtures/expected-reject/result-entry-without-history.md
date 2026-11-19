# A jump cannot invent an already-issued tool batch

```user
- otherwise: true
  pass:
    to: RESULTS
```

```say
batch
```

```call bash
command: printf value
```

```label
RESULTS
```

```toolResult
- otherwise: true
```

```say
must not execute
```
