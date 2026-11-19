# AFFINE is scoped to each Response

```user
- exact: begin
```

```say
first response
```

```call bash
command: printf first
```

```toolResult
- otherwise: true
  pass:
    to: AFTER_FIRST
```

```label
AFTER_FIRST
```

```say
second response
```

```call bash
command: printf second
```

```toolResult
- otherwise: true
  pass:
    to: AFTER_SECOND
```

```label
AFTER_SECOND
```

```say
finished
```
