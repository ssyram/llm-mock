# Aggregation owns the sole successor

```user
- exact: begin
```

```say
batch
```

```call bash
command: printf left
```

```toolResult
- otherwise: true
  pass:
    to: LOCAL_TARGET
```

```aggregator
command: node ../programs/aggregate-results.mjs
cases:
  - otherwise: true
    pass:
      to: AGG_TARGET
```

```label
LOCAL_TARGET
```

```say
illegal local branch
```

```label
AGG_TARGET
```

```say
aggregate branch
```
