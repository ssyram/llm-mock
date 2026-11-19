---
vars:
  caller: root
---
# Each import gets a fresh local frame

```user
- exact: begin
```

```import
path: ./import-frame-child.md
with:
  token: first
```

```import
path: ./import-frame-child.md
with:
  token: second
```

```say
imports returned
```
