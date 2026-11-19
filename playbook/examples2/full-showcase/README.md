# Full showcase：一份剧本，三个宿主

> 版本状态：本目录仍是当前已部署的演示。三管理单元、首行 `$label` 与自然边界的简化版正在隔离副本实现，尚未替换本文件或现有 TUI。目标规范见 `../../docs/next-language/language.md`；发布后才更新这里的实际样例与验收依据。

这是一个**本地玩具修复演练**，不是真实 fuzz 引擎或真实模型。请阅读 `showcase.md`：唯一主文件和唯一被 import 的 `functions/round.md` 对 Pi、OpenCode、Claude Code 完全相同。`transport/` 只绑定工具名及宿主 schema 所需的参数，不生成宿主专用剧本，也不改回复文本、控制流或断言。

启动器先显示宿主名和全新的私有工作目录。输入 `1` 后，同一个 assistant Response 发出两个 shell 工具调用：创建 `baseline.txt` 和 `sample.txt`。第二个回执由 judge 核对；aggregator 在两个回执齐全后才继续。三个函数调用分别写入含不同 payload 的 `trace.txt`；每次都验证函数局部变量是新帧，外部 counter 只用传入的局部值计算下一值。空 `say` 分出下一批并写 `boundary.txt`。一个普通 segment 被条件跳过；另一个 segment 发起真实工具读取，收到回执后返回 reader 和局部值。计数、
条件和帧检查同样使用 segment，纯计算只返回 result/values；不返回 reader
时保持原值。

第二轮输入 `2` 修复样本并写 `status=FIXED`；输入 `3` 则保留样本并写 `status=KEPT`。也可输入带“修复 / fix / repair”的简短自然语言；未识别或明确否定的输入保守地保留失败。最后一个工具调用读取五份文件，judge 检查基线、三轮 trace、批边界及样本/状态是否一致。自然语言 judge 只是简短关键词规则，不是完整语义理解；有歧义时请用 `2` 或 `3`。

## 本轮本地启动

在仓库根目录，本轮的 `target/playbook-three-harness-ZXUCNo/launch-server.sh` 前台启动独立 mock 服务；保持运行后，在三个独立终端或 tmux 中分别启动同目录下的 `launch-pi.sh`、`launch-oc.sh`、`launch-cc.sh`。每个启动器会打印工作目录并创建独立 HOME、配置、缓存和 session；输入 `1` 和任何原生权限确认都由人完成。启动器不关闭权限，不连接真实模型。`Ctrl-C` 停掉前台 server 包装进程及它自己启动的子服务，不会操作别的 tmux 或 daemon。

默认绑定 `127.0.0.1:47861`，端口被占用时服务会失败而不是抢占或终止其他进程。启动依赖本机真实 CLI、Node 和已构建的 `target/debug/mock-llm-server`；路径是本轮机器上的绝对路径，迁移到其他机器需调整启动器。

## 独立自动 Pi 与本地测试

从仓库根目录运行 `node playbook/tests2/run-local-suite.mjs` 可执行 playbook
完整本地选择；`node playbook/tests2/independent/jobs/run-full-showcase-pi.mjs`
仅运行本例独立真实 Pi 对偶。后者为 `2`、`3`、自然语言修复、否定修复、
otherwise 和非法首输入分别创建私有 headless 会话，使用本目录同一份物理
`showcase.md`，记录 session、原始 provider captures、逐请求冷/热重放和
变造工件。详细轨迹预期、已知缓存命中问题及结果依据见
`../../docs/next-language/subplans/pb-2-pi-duality-suite.md`。

独立自动 Pi 只用随机端口本地 mock 和 `target/` 私有 HOME/配置/会话/缓存；
`--approve` 只针对这些 headless 测试的固定 bash 工具。现有 adapter 的 pin
兼容性回归只在新建测试私有目录生成合成夹具，不对人工会话设置 pin。
`tests/http-mounts.test.mjs` 的 Pi/OC/CC 请求是合成 HTTP 接线检查，仍不
代替三路人工验收。

## 边界和证据

- 启动器的权限提示、三宿主真实工具执行和 transcript 投影必须由验收者实际观察；本轮没有自动运行三宿主验收轨迹。用户要求更新后，`pb-showcase-pi`、`pb-showcase-oc`、`pb-showcase-cc` 与专用服务已重新启动，三路使用本目录同一份最新版剧本和统一后的 segment 实现，不再绑定旧快照。旧会话目录和快照仅保留为历史记录；验收输入与权限确认仍由人完成。
- `bash` 是剧本的 canonical 工具；adapter 从本次请求的 model-visible schema 验证 Pi/OpenCode 的 `bash` 与 Claude Code 的 `Bash` 都存在、且有字符串 `command`。本例只接受 canonical `command`，拒绝包括 sandbox 绕过开关在内的额外参数；只有 schema 强制要求字符串 `description` 时才补该字段，未知必需字段硬停。入站回放只还原 adapter 注入的名称/字段，其他内容和工具 ID 不改。
- 本轮 `target/playbook-three-harness-ZXUCNo/coverage.json` 将每项语言/缓存能力映射到实际执行的本地测试和日志；schema 探针来自真实 CLI，但本地 shell/HTTP 回放不是宿主验收。失败分支、非法语法和五分钟 TTL 使用真实目标测试，不要求在 TUI 中等待。
- 测试中的观察文件、trace 和 provider capture 不是业务计数真源；重放缓存可能重复运行外接程序，不能把这些观察副作用当作 exactly-once。
