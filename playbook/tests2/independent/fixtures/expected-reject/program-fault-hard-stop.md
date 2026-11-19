# A program fault cannot fall through to otherwise

```user
- any: true
```

```internal
command: node ../programs/fault-program.mjs
cases:
  - otherwise: true
    pass:
      to: ILLEGAL_FALLTHROUGH
```

```label
ILLEGAL_FALLTHROUGH
```

```call bash
command: printf side-effect > must-not-exist.txt
```
