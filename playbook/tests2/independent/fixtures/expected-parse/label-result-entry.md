# A result-entry label resumes only after the call exists in history

```user
- exact: begin
```

```label
RESPONSE_START
```

```say
batch
```

```call bash
command: printf value
```

```label
RESULT_ENTRY
```

```toolResult
- otherwise: true
```

```say
finished
```
