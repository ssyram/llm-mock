# Programs can advance their reader without touching execution state

```user
- exact: begin
```

```segment
command: node ../programs/reader-advance.mjs
with:
  amount: 1
cases:
  - exact: advanced
```

```say
finished
```
