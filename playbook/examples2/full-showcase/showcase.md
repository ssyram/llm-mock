---
vars:
  count: 0
  reading: pending
---
# Full showcase: 小型 fuzz 修复演练

标题和说明只是人类可读文档，不会发送给宿主。第一批两个调用属于同一个 Response；第一个省略预测，第二个由 judge 验证，aggregator 等两个真实回执齐全后才裁决。

```user
- exact: "1"
```

```assistant
Full showcase / 本地 fuzz 修复演练：准备基线和一个有缺陷的样本。当前宿主名在启动器中显示。两个工具调用属于同一批，宿主自行决定执行顺序。
```

```call bash
command: "printf 'baseline=PASS\\n' > baseline.txt"
```

```call bash
command: "printf 'sample=buggy\\n' | tee sample.txt"
```

```toolResult
- judge: node programs/sample-judge.mjs
```

```aggregator
command: node programs/aggregate.mjs
cases:
  - exact: complete
    pass:
      to: rounds
```

```label
rounds
```

每次 import 都创建独立函数帧；每轮在宿主落下一条不同的 trace，外接 counter 只根据当前 vars 算下一值。

```import
path: functions/round.md
with:
  index: "{{ vars.count }}"
```

```segment
command: node programs/counter.mjs
with:
  current: "{{ vars.count }}"
  limit: 3
save:
  count: next
cases:
  - exact: again
    pass:
      to: rounds
  - exact: done
```

空 say 明确开启新的一批。接下来的纯条件跳过普通 segment，随后另一个 segment 真正执行阅读与续行。

```say
```

```call bash
command: "printf 'batch=separated\\n' > boundary.txt"
```

```segment
command: node programs/skip.mjs
cases:
  - exact: skip
    pass:
      to: read-segment
```

```segment
command: node programs/skipped-segment.mjs
cases:
  - otherwise: true
```

```label
read-segment
```

```segment
command: node programs/read-segment.mjs
with:
  shell: bash
save:
  reading: summary
cases:
  - exact: read-ok
```

```segment
command: node programs/check-reader.mjs
cases:
  - exact: reader-ok
```

```say
读取片段结果：{{ vars.reading }}。请输入 2 修复并验证，或输入 3 保留失败并结束；也可用自然语言要求修复。
```

```user
- exact: "2"
  pass:
    to: fix
- exact: "3"
  pass:
    to: keep
- judger: node programs/choice-judge.mjs
  pass:
    to: fix
- otherwise: true
  pass:
    to: keep
```

```label
fix
```

```say
选择修复：修复样本并记录 FIXED，然后读取全部产物并验证。
```

```call bash
command: "printf 'sample=FIXED\\n' > sample.txt; printf 'status=FIXED\\n' > status.txt"
```

```goto
to: verify
```

```label
keep
```

```say
选择保留失败：记录 KEPT，然后读取全部产物并验证。
```

```call bash
command: "printf 'status=KEPT\\n' > status.txt"
```

```goto
to: verify
```

```label
verify
```

```say
```

```call bash
command: cat baseline.txt sample.txt trace.txt boundary.txt status.txt
```

```toolResult
- judge: node programs/final-judge.mjs
```

```assistant
演练完成。请查看当前工作目录的 baseline.txt、sample.txt、trace.txt、boundary.txt 和 status.txt；工具回执已经过外接验证。
```

```end
```
