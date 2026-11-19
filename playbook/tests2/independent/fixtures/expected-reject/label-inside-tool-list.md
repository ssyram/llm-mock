# A label cannot split adjacent calls in one Response

```user
- exact: begin
```

```say
batch
```

```call bash
command: printf left
```

```label
ILLEGAL_MIDDLE
```

```call bash
command: printf right
```

```say
must not compile
```
