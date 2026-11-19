# N1：真实代表性源图，原生 Analyze → SYNTH 出口

这是批准计划第四节第二步的正常图覆盖，不是额外审查。N0的两函数输入继续只算宿主smoke；a/b/c已有真实首败均保留。**尚无N1/SYNTH出口绿回执：b虽全图complete/synthesis仍被blocker硬门拒，c在LOOP因Mock协议错误退出3。** 本轮修复仅做只读短测，没有启动新的原生长run。CLI wave、startup probe和直接检查都不能替代本义务。

## 给父会话的一次执行入口

```bash
bash playbook/integrations/ccv/fuzz/complex-n1/run-n1.sh n1-s17-d 17
```

新 run-id 必须未使用，第二参数是 seed。父会话可用单次 scriptTask，总 timeout 建议4500秒；本脚本不 schedule、nohup、固定 sleep 或后台轮询。

- 固定实际源：干净 `c7f8feab9dab020cf447b257f820a349a7e60ce1` snapshot。没有修改 CCV 源，也不把最终 cb 的 tests/docs 变动冒称本次实跑源。
- 真实宿主：既有 beta14 OC、私有 FSM/HOME/XDG/socket、真实生产工具/graph/Git/门；LLM 决策及文字才是 Mock。
- 停点：持久 FSM 实际接受 **`V_A_SYNTH→V_TRANSFORM`** 后即停，不消费人审/Contract/Proof。
- 结果：`results/native-lane/n1-s17-d/{provenance.json,n1-source-plan.json,ext_b50.c,captures,rounds.jsonl,n1-graph-evidence.json,analysis-exit.json,validation.json,owned-processes.json,stop-evidence.json}`。原harness要求新output/isolation目录，无原生continue入口；c的自有服务已停，不植旧session/FSM身份，d会创建新的真实OC session。
- `analysis-exit.json` 只有在真实成功边、实际图一致、当前稿/回执闭合后才写；`scenario=N1-real-source`，包含实际图数、seed及源hash。缺回执、预算耗尽或先失败均不算通过。

## 预算为什么是这个数

计划有16份函数发布、1份真实SCC联合过程稿、1份普通provider稿，共 **18个接受工作单元**；固定malloc/free不发可变稿。原controller一批选择一个真实ready task，保留原 **24批硬上限**，不自动增大。

此新场景给3600秒Analysis业务预算，按18批的context/读取/写稿/交稿/子FSM退出和冷typed/SYNTH门预留。它是首次代表性规模的上限，不是已测耗时承诺；N0的1200秒没有被抬高，旧失败也没有被改名重试。本轮协议修复子会话未启动新native；已归档c只完成前6个worker、未到综合。新的d仍为待父执行，不能以短测记18单元覆盖。若N1耗尽则保留失败和实际已接受批数，再按具体回执定位，不自动加预算。

## 单元故事

### 1. 起点与目标

从 `source_graph.generate(seed)` 生成真实有效 C，不手写图状态。仍叫 `ext_b50.c/.i` 只是为了复用原 intake 文件接线，内容不是旧两函数。

实际包含16个定义函数：

`api, combine, dispatch, left, right, merge, inc, leaf_a, leaf_b, leaf_c, leaf_d, rec_start, rec_even, rec_odd, provider_path, alloc_path`。

只有api公开，其余15个static。另有真实外部声明及调用：普通 `provider`、固定 `malloc/free`。直接真实CompCert与typed helper对seed17得到：

| 项 | 实际值 |
|---|---|
| 定义Fn | 16 |
| 总节点 | 19（16Fn + provider + malloc + free） |
| 唯一有向边 | 28 |
| 调用类别边数 | internal25 / fixed2 / ordinary-external1 |
| 非平凡SCC | 恰一组 `[rec_even,rec_odd]` |
| 分支/汇合 | dispatch→left/right；left/right→merge；merge再调两叶 |
| heap路径 | alloc_path实际malloc(1)，NULL不解引用；成功写/读一字节后free |

SCC是工作种类，不额外伪造一个源函数节点。图上的所有节点和边来自真实源与typed Clight，不通过submission加源外边。

### 2. 正常应发生什么

官方建区与真实预处理后，真实 intake 产出库存/Clight/图。Main按实际16 FunctionID写intent，以生产`get-callgraph-info`读取DB而不是旧JSON文件。进入LOOP后原controller逐真实ready task reserve、派发真实worker；worker读本批context和当前intent/登记Git版本，按当前kind写fn、SCC联合或provider稿，经生产self-check/transition交稿与Git回执闭合。

malloc/free保持固定基线、无submitted可变external稿；provider必须有实际external接受回执；16函数各有当前接受稿，SCC有真实联合回执。随后真实LIFECYCLE/SYNTH/软硬出口门执行，成功到V_TRANSFORM即停。

### 3. 这里最容易测错

- 只沿用inc/api两函数的intent/goal，或把source里没有的反向边注入图。
- 普通external被误用函数稿标题；固定malloc/free被误派可变稿。
- 用图JSON/schema存在、CLI完成或首模型请求，冒充真实OC/SYNTH全链。
- 在legacy `callgraph.json` 上读空结果，仍声称消费当前DB。
- 最终只看complete，漏掉源图是否被合成补边改写。

本目录只在独立N1进程适配：实际库存intent/goal、无额外requests/edge_proposals的member、provider专用稿、当前graph-info读取。继续复用公共 `normal_worker.py` 的身份/context/collection/真实finish与退出、原controller、真实门。**不改正在执行的normal_*.py、ccv-env、collector或其它公共文件。**

### 4. 有哪些可复现角度与范围

- seed决定四个叶子的分配/边连接及unsigned常量；同seed字节/计划一致，不用墙钟选动作。
- 全部uchar输入0..255，覆盖零、奇偶与递归入口分支；互递归只在n非零时用uchar(n-1U)调用同伴。
- 主机直接检查分别模拟malloc成功/NULL两种外部返回，共512个API用例；成功分支有精确分配/释放检查。
- 原生N1不注入非法稿、不增加合成边，不随机门结论；它是正常图完整链，故障冲撞仍由既有U/T承担。

seed17的C源sha256：`d3d465712e36e1779f22cee99695232217bf7165cb33055c516f7727a7c283c1`。生成器版本 `ccv-n1-source/1`；计划保存真实源码、参数和选边。实际worker顺序/动态身份由当轮真实ready/context/transcript记录，不承诺墙钟重现。

### 5. 明确动作

1. 生成源与计划，官方建区/预处理后真实产机械图；Main在进LOOP时对实际Fn/edge/SCC/callkind与源计划逐项比较。
2. 复用controller最多24批，按照实际context执行18个计划工作单元；不跳worker身份或交稿门。
3. 完成时再次核图未漂移、无活writer/requests、普通provider真回执、固定provider无可变发布。
4. 根据实际16库存渲染goal，记录分支、SCC和heap模型；生产SYNTH门真正执行。
5. 原生成功边与实际图证据齐全后才写N1出口回执并停服。

### 6. 预期、拒绝与合法恢复

正常预期是18个接受工作单元闭合并通过SYNTH出口；不是只“进SYNTH”。预算/首错均失败。若源图和真实图不一致、provider错路由或缺稿，原门/场景断言必须拒绝，保留draft/receipt/首错；不篡改图、不放宽门、不把未走步骤算覆盖。

恢复方式是按具体错误修N1局部接线或上报真实产品问题，换新的run-id复测相应部分；不自动重派无限冲门，不清理共享daemon。所有停止只用本lane manifest/PID/birth/socket所有权。

### 7. 怎样看证据

先看 `validation.json.exit_code`、stop是否全部精确关闭，再看 `analysis-exit.json` 是否有N1场景标识和真实V_A_SYNTH→V_TRANSFORM成功边。`n1-graph-evidence.json` 保存初始化、完成、综合与出口的实际图；各时点Fn16/节点19/边28/SCC1应一致。`rounds.jsonl`、真实captures、当前Git/receipts提供实际事件与交稿。只有直接检查时，明确看 `native_exit_passed=false`，不可拿其passed字段给原生背书。

### 8. 不证明什么

这是机械工具/门路径验收。NL合同/goal/软审回复是Mock，不证明provider实际语义，不证明数学结论，不证明完整Proof，不消费真实人签。主机测试的provider/allocator是显式可控环境；其成功不替代原生helper、FSM或出口。

## n1-s17-b 首败：transform 硬门拒绝 blockers.md 非结构化 NONE（已修）

`n1-s17-b` 走完 18 接受单元与全部 Main 动作到 `tr_transform`（`call_smoke_80`，`fsm_fsm_try_transition V_TRANSFORM`），真实 FSM 返回 `status: reject`：六个 hard check 中 `analysis_present.py proof/vst proof/nl-analysis input/targets.yaml` 失败，错误行 `proof/nl-analysis/blockers.md: 至少需要一行结构化 BLOCKER 记录`（材料：`results/native-lane/n1-s17-b/captures/req-000346-openai-completions.json` 内 call_smoke_80 的真实 toolResult；另见 `error.jsonl`）。其余五项（state_integrity/ref_intact/toolchain_intact/analysis_state complete/no-live-writers）均通过。

根因是本目录接线而非产品门：生产 `analysis_present.py:validate_blocker_records` 的规则是「blockers.md 不存在则合法；存在则必须有 6 列结构化 BLOCKER 行」。本目录适配曾把继承的人审 fixture 步骤 `write_review_trigger` 改写为无结构 `# blockers\n\nNONE\n`，被门正确拒绝。N1 正常路径本无 review blocker，该步骤在 N1 没有职责：修复直接把 `write_review_trigger` 从 N1 动作序列裁掉，fresh lane 自然不会产生该文件；不用 `rm -f` 去清除潜在真实记录，不伪造 BLOCKER 行、不删生产断言、不放宽门。当前正常尾序为 write_goal→commit_synth→sc_transform→tr_transform；a/b 首败与 lane 原样保留。

## n1-s17-c：跨日显示导致真实回执失配，随后owned error通知被误分类（已修，未长跑）

本次不是预算或产品gate拒绝。按OC DB的`message.session_id`列归属：第一条422属于child7 `ses_e0b76c63affez05cuwejxdoXeq`，message创建16:00:02.078Z、错误更新16:00:03.224Z，报historical assistant无live receipt；第二条属于root `ses_e0b7a7c5bffePhwNDaS06HiDr9`，16:01:58.774Z创建/16:02:00.060Z更新，报通知unknown/duplicate/malformed。不能从没有sessionID的error.data猜归属或把先后倒置。

真实时序：worker6已在15:59:50.595Z完成FSM exit，Main wait6于51.679Z返回，req125在51.981Z已发出；worker6完成文本52.443Z、完成通知52.630Z才落库。该通知被打包到reserve7之后的req126中，是合法迟到、非重复；原完成通知检查对此仍通过。worker7 15:59:56.336Z派发，依次get_state/get_var/get_task_context，req131于16:00:02.189Z请求下一步时首先失败。root在16:00:03.243Z已收到其真实state=error通知，但当时仍在wait7，直到120秒shell结束后的req132才交模型处理。

req130→131完整旧前缀中，除第一个system的`<env>`内一行外全部不变：

```text
-  Today's date: Thu Nov 19 2026
+  Today's date: Fri Nov 20 2026
```

这是本地午夜的宿主显示更新。无compaction part，session.time_compacting全空；旧assistant/toolResult均保留，不预设或修复compaction。按c冻结依赖和稳定0a缓存键精确重算，req129命中前缀2，req130命中前缀4（距保存252/237ms），req131/132没有可用前缀。缓存按真实原始输入冷重放是正确行为，非TTL或共享core回执损坏。

原fixture的ledger以完整system显示字节绑定旧回复，因而在冷回放中错误拒绝已经真实签发的三个历史toolCall。N1局部`dated_receipts.py`先保留原始prefix/content精确匹配；只有失败时，才允许第一system唯一host `<env>`内、日历格式有效、**当前和旧值均在同session/API/model真实captures中见过**的Today's date别名。仅临时计算候选hash，必须命中原真实ledger与原assistant内容；返回原记录，不修改当前请求、FSM anchor、历史toolResult，不生成/补写live receipt。不放宽其它metadata，也不处理摘要/丢前缀。

root的后续事件是已登记worker7的真实error，不是重复completed。`owned_notifications.py`保留原completed检查；只有精确error形状、原agent工具的Started回执所有权及对应roster一致时，才明确报`owned worker failed`并继续失败。未知/损坏/重复通知仍拒绝，不吞异常继续正常链。

最小直接重放：

```bash
bash complex-n1/check-protocol.sh protocol-short-new
```

`results/protocol-short-b/result.json`记录8/8通过（7.2s），`native_exit_passed=false`：稳定0a引擎`--no-cache`对真实req131旧逻辑必报422，新局部适配消费三条原真实回执后到只读EOF；未签发回复/改历史toolResult/FSM anchor/model/session/未观察日期均拒绝，未知/损坏/重复通知亦拒绝；真实owned error仍失败而非转绿。另用全新`python3 n1_segment.py`实际入口验证三个历史边界2→4→6→8，非只测专用函数。c原rounds hash前后恒为`66a704ece38c78441594d39722380ce01fefd12cb5715fb281ac26a7d65be929`。

根因/原始session、工具/通知时序、缓存键与freeze依赖见`results/protocol-cause-c/{evidence.json,timeline.json,captured-script-inputs.json,scope-and-sources.json}`。其中保存了hash与c provenance精确相同的pre-fix n1_segment.py；a/b/c原目录不改。共同normal、CCV snapshot、0a core及GLM已修的blocker适配字节未改，没有采用未经native验证的CCA候选。父只需新ID d单次运行，Fn16/node19/edge28/SCC1、seed17、18单元、3600秒保持不变。

## 冷进程入口依赖边界（n1-s17-a 首败根因与修复）

`n1-s17-a` 在 `write_intent` 首败：producer 的真实冷子进程 `n1_segment.py`（mock2.mjs 按 playbook segment 以 `python3 n1_segment.py` 拉起）只把 `fuzz/` 与 `<snapshot>/tests/mocker` 放进 sys.path，缺少生产 formatter 真实所在的 `<snapshot>/scripts/checks/formal`；`analysis_text.intent()` 的延迟导入 `from _analysis_intent_format import ...` 因此抛 `ModuleNotFoundError`，被 `scenario_callgraph_integration.respond` 写入 status（`t=CG`）。这不是产品门拒绝；首败证据原样保留。

修复只做准确入口依赖初始化：入口 `n1_entry.py`（按自身 `--snapshot` 实参）与 producer 冷子进程 `n1_segment.py`（按 `CCV_FUZZ_SNAPSHOT`）都把各自真实 snapshot 的 `scripts/checks/formal` 加入 sys.path，拿到同一份生产 formatter。不造同名假模块、不改生产 formatter、不写宽松替代、不把 sys.path 指向活工作树；固定干净 c7 snapshot（`c7f8feab`，ccv-env.sh 钉住，不伪改版本）不变。

`check-wiring.sh` 曾绿是因为它在自身进程内 install（formal 恰在其 sys.path）；该类偶然绿由 `check-cold-entry.sh` 排除：全部阶段用全新 `python3` 冷进程（无 PYTHONPATH 继承），负对照先用旧初始化复现同一 `ModuleNotFoundError`，再经 `n1_segment` 真实安装路径渲染 write_intent 边界、17 份稿过生产 `record_sections`/`contract_shape_lint`、生产 `analysis_intent.py check` CLI 冷跑，并记录 formatter 来源路径与 sha256。snapshot 仍为 c7f8feab。

## 已完成的有限直接功能检查（不是native通过）

```bash
bash complex-n1/check-source.sh direct-s17-new 17
bash complex-n1/check-wiring.sh wiring-s17-new direct-s17-new
```

以上相对命令从 `fuzz/` 执行；输出必须新建。

- `results/direct-s17-a/result.json`：真实cc预处理→CompCert clightgen→生产typed helper→生产库存/初图，实际16Fn/19节点/28边/真实SCC/三类调用；512 API用例在AddressSanitizer/UBSan下与独立公式一致，成功/NULL两条分配分支无未释放对象。
- 同一直接case生产intent initialize/check通过；17份函数/provider稿经实际生产record/contract校验。生产reserve/context→submission→Git settle接受真实api稿，剩图仍incomplete。**这个有限packet检查的host身份/dispatch使用原测试mock_host seam，不是OC/FSM全链，未把它计成N1完成。**
- `results/wiring-s17-c/result.json`：原严格mount校验+真实私有Mock HTTP/SSE返回Main两次read、worker的FSM首调用；controller实际渲染16个FunctionID、无旧api/inc合成请求/补边；provider稿经生产validator；生产get-callgraph-info实际读取DB和剩余任务。
- `wiring-s17-a`保留了直接探针误按JSON读取SSE的失败；修复仅限本目录探针，`wiring-s17-b/c`通过。没有改公共运行器或抹掉失败。
- Python编译、shell语法、源码行数检查通过；已有a/b/c首败，不存在成功native N1出口回执。
