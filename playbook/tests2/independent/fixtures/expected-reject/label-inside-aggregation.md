# A label cannot enter after local results but before mandatory aggregation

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
```

```label
ILLEGAL_AGGREGATION_MIDDLE
```

```aggregator
command: node ../programs/aggregate-results.mjs
cases:
  - otherwise: true
```

```say
must not compile
```
