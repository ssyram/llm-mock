# LEARNINGS：attempt4 归因与失败保全教训（2026-11-14）

1. 缺失证据不能当排除证据：无CrashReporter/空oc.log ≠ 非崩溃；某条路径fail-open ≠ 所有运行期路径不会退出。"已排除"必须逐项有正向证据，否则只说"未证"。
2. 只报告已建立的事实层：attempt4 已证=「先前ready且8轮往返的本地OC端点在该时点不可达」+首异常为URLError（无先行私有异常，teardown在后）；根因未闭合，不升级为产品/OC缺陷也不缩小为随机事件。
3. hook子命令退出码（stop 101）只归属到"我们的wrapper调起mcp-server-fsm-hook stop返回101"；它不等于FSM server HTTP、OC主进程panic或任何组件的退出——pid/stderr未记即不可归属。
4. teardown必须在失败时先保现场再清理：owned进程poll/退出码、hook wrapper pid+stderr尾、清理前后时钟、最小文件现场（排除auth.token/*.sock，目录0700/文件0600）。已实现于 ev_fw_incident.py + FrameworkOcLane.__exit__ 失败门 + wrapper pid/stderr 增强。
5. 端点查询失败不得覆盖原异常：现场捕获全程best-effort吞错，原异常原样传播（T3测试锚定）。
6. 同版native绿（oc_campaign 38.616s×2）只证其自身输入路径，不代EV1、不排adapter环境/生命周期（协调者口径）。
7. 配对先于归因：guard冻结必须先用transcript逐toolCall配对定对象（attempt6: 14/14配对零歧义→首个意外拒=RESERVE残留的scc-members步，guard正确非误归因）；真实reserve/update回执只证边写入，SCC合7/filter/kill需独立图/SQL witness。
8. 冻结态要有界：首个StepRejected进ledger后，后续请求返回terminal标记（EV1-STOPPED-FIRST-ERROR）而非重复raise——否则宿主OC 500重试环无界；HTTP超时容错仅在无首错时等done，有首错必须failfast。
9. 多段edit批是原子的且失败不落盘：同批内任一oldText未命中即整批拒绝（本轮三次重发同批失败实证）；重发前必须先read目标小范围核对当前原文，改用短唯一oldText分离修，禁止凭旧记忆重发整批。
10. 背板transcript必须保真两条OC语义，否则状态隔离测试自欺：(a)当前label提示是"最新"user消息（追加在transcript末尾，不是头部）——放头部会让历史spawn prompt劫持_label扫描；(b)spawn prompt要持久存入子会话transcript——否则再驱动时scope身份不可从transcript重建、退化为全局key共享position（attempt11真因在离线背板同样复现）。
11. 每drive种子的FSM const回执不可省：scenario的_state()在有json结果但无有效const时直接断言崩，冷启动序列（先get_state后依赖步骤）与"空const不算有效状态"守卫要成对存在。
