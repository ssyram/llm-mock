# LLM Mock (with Pi-Message)

**[English](README.md)**

**一个稳定、可靠、可信的 LLM Mock 服务器：一切 manipulation 只需要管 [Pi-Message](https://github.com/earendil-works/pi)（统一 Message 格式），厂商协议翻译全部由服务器承担。**

任意 Harness 以厂商原生协议调用（改 baseURL 即接入），server 解码为统一 Message 交给你的 mock 脚本，脚本产出再编码回同协议回复——**你写的每个脚本只面对一种格式，却同时服务 10 种协议；不需要任何真实模型凭据。**

## 为什么可靠可信

- **锁定参照**：固定官方 pi-ai 和逐协议合同（`docs/design/mock-llm-server/`）；升级须重跑矩阵，按新版源码解决差异。
- **可重试实证**：`cargo test` 统一运行 Rust 及依赖具备的对偶、fuzz、流、工具轨迹和真实 Pi/OpenCode harness 检查。结果只属于记录的版本和用例，不证明任意输入。私有捕获不随仓库发布，缺失会话明确跳过。
- **明确损失**：逐条声明不可逆字段与确定投影。多数厂商历史消息不带时间戳，pi-messages 保留；预期拒绝、缺环境跳过和真实失败分别报告。

## 核心 idea

pi-ai 在客户端方向维护「统一 Message ⇄ 各厂商 wire」的全部脏活；本仓库实现它的**对偶端**，在声明输入域中对照固定参照测试：`decode(convert(C)) ≡ canonical(C)`、`parse(encode(A)) ≡ providerFill(A)`（oracle = 锁定版本 pi-ai 适配器）。

问题意识、前提与根设计义务：[principles](docs/design/mock-llm-server/principles.md) → [architecture](docs/design/mock-llm-server/architecture.md)。测试证据对照这些义务，不反过来定义义务。

> 🚀 **新手从这里开始**：[hands-on-tutorial.md](docs/design/mock-llm-server/hands-on-tutorial.md) —— 从零到多轮/工具/错误路径的全流程实测教程（每步真实命令＋输出，经新用户盲测校验）。

## 支持的协议

| 家族 | harness 侧 baseURL | 说明 |
|---|---|---|
| OpenAI Chat Completions | `http://127.0.0.1:18000/<name>/v1` | 27+ 兼容 provider 的通用格式 |
| OpenAI Responses | 同上 `/v1` | |
| Anthropic Messages | `http://127.0.0.1:18000/<name>` | |
| Google Generative AI | `http://127.0.0.1:18000/<name>/v1beta` | |
| pi-messages | `http://127.0.0.1:18000/<name>` | |
| azure / codex / vertex / mistral | 见 `docs/design/mock-llm-server/mount-routing.md` | Vertex 接纳 publisher 资源路径 |
| Bedrock | `http://127.0.0.1:18000`（legacy registry 根路由） | `/model/{id}/converse-stream`，二进制 EventStream；不属于通用挂载 |

## 运行时依赖

- 不新增顶层运行时 Cargo 依赖；Codex WebSocket 仅开启现有 axum 的 `ws` feature，`Cargo.lock` 记录该 feature 的传递项。
- `zstd` CLI 是可选系统依赖：仅接收 `Content-Encoding: zstd` 请求时需要（锁定 pi-ai 的 Codex HTTP/SSE 会优先压缩）。server 通过 `which zstd` 探查并用进程管道解压；请将其放入 `PATH`。安装指引：<https://facebook.github.io/zstd/>。缺失、损坏或解压后超过 2 MiB 时返回协议形状的 400 错误；未压缩 HTTP 与 WebSocket 不依赖它。
- Vertex 本地 ADC 不必使用真云凭据：测试可生成临时 RSA service-account 文件，设置 `universe_domain: "mock.invalid"`，通过 `GOOGLE_APPLICATION_CREDENTIALS` 配合 project/location 与本地 baseUrl 使用；SDK 本地签发 JWT，server 只取 KeyID、不验签。详见 `docs/design/mock-llm-server/transport-unblock.md`；不要将测试凭据用于云服务。

## 使用教程

> 完整版（含 pi/OpenCode 接入、工具往返、挂载生命周期、故障排查）：[hands-on-tutorial.md](docs/design/mock-llm-server/hands-on-tutorial.md)

```sh
cargo build

# 1. 起常驻 server（挂载表落盘 mounts.json，重启自动恢复）
./target/debug/mock-llm-server --port 18000 --capture-dir captures

# 2. 挂载脚本（得到专属 URL；--port 可选钉死专属端口兜底个别 SDK 剥路径前缀）
./target/debug/mock-llm-server add scripts/mock-scripts/round-counter.mjs --name demo
#   script `demo` added, visitable at http://127.0.0.1:18000/demo

# 3. 让 harness 指过去（以 OpenCode / pi 为例，任意兼容 SDK 同理）
#    provider.baseURL = http://127.0.0.1:18000/demo/v1   apiKey 随便填

# 4. 管理
./target/debug/mock-llm-server list      # name + url + command
./target/debug/mock-llm-server remove demo
```

行为契约：`/<name>/…` 路径前缀 → 脚本直绑；未挂载 404；挂载路由（含专属端口）不要求认证，KeyID 仅作脚本可选输入，缺省为空串；缺凭据的 `401 missing_key` 仅用于 legacy registry 路由；`--capture-dir` 把每次解码出的统一请求落盘（`req-NNNNNN-<api>.json`）供调试与对偶测试。mistral 与 openai 共享路径时按请求形状判别，可用挂载项显式钉死解码器。`v1`/`v1beta`/`openai`/`__admin` 等为保留字。

## Mock 脚本编写指南

脚本是任意可执行程序（node/python/shell…），**每次请求独立进程调用**——不要依赖进程内状态，连续性从 transcript 推导。

**输入**（stdin，单条 JSON）：

```json
{
  "api": "openai-completions",
  "keyId": "whatever-harness-sent",
  "model": "demo-model",
  "sessionSignal": null,
  "request": {
    "model": "demo-model",
    "context": { "messages": [ /* 统一 Message，见下 */ ] },
    "options": { "maxTokens": 64, "temperature": 0.5 }
  }
}
```

**输出**（stdout，单条 JSON，二者选一）：

```json
// 正常回复：AssistantMessage（camelCase；usage 全字段必填）
{ "content": [ { "type": "text", "text": "hello" } ],
  "api": "openai-completions", "provider": "demo", "model": "demo-model",
  "usage": { "input": 1, "output": 1, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 2,
             "cost": { "input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 0 } },
  "stopReason": "stop", "timestamp": 0 }

// 错误路径（协议内可见错误）
{ "error": { "status": 429, "code": "rate_limited", "message": "boom" } }
```

**统一 Message 形状**：`role` ∈ `system|user|assistant|toolResult`；user content 为字符串或 `[{type:"text",text}|{type:"image",data,mimeType}]` 块数组；assistant content 为 `text|thinking|toolCall` 块（toolCall：`{type:"toolCall",id,name,arguments}`）；toolResult 带 `toolCallId/toolName/content/isError`。完整定义：`src/model/`（与 pi-ai JSON 逐字段对齐）。

**技巧（范式示例见 `scripts/mock-scripts/round-counter.mjs`）**：

1. **无状态多轮**：`round = context.messages 里 assistant 条数 + 1`，按 round 出不同回复——harness 每轮重发全量 transcript，天然携带轮次信息。
2. **工具往返**：第 1 轮回 `toolCall` 块（`stopReason:"toolUse"`，arguments 给参数）；harness 真执行工具并以 `toolResult` 回填；第 ≥2 轮收尾文本。脚本不关心协议——encoder 负责把 toolCall 编码成各厂商形状。
3. **读用户输入**：取最后一条 user 消息，content 可能是字符串或块数组，都要处理。
4. **区分协议分支**：`input.api` 可用则按协议微调内容（一般不需要，统一内容即可）。
5. **测错误路径**：输出 `{"error":{...}}` 而不是非零退出；stderr 只用于人读诊断。
6. **确定性**：同输入同输出，测试才可重复。

## 测试与语料

`cargo build` 和普通服务端使用不要求 Node、pi-ai、Pi 或 OpenCode。开发推荐安装 **Node 24 LTS**（见 `.nvmrc`），递归克隆：

```sh
git clone --recursive https://github.com/ssyram/llm-mock.git
cd llm-mock
# 已有克隆：git submodule update --init --recursive
sh tests/setup.sh  # 可选：安装参照源码的锁定 npm 依赖
cargo test
```

- `cargo test` 始终运行不依赖 Python 的 Rust 核心单测；可选入口先独立探测并运行 Python 脚本路由组，再探测 Node，条件具备时运行 Node 单测、对偶矩阵、transport、完整 800-seed fuzz、property，以及教程约定的 Pi／OpenCode CLI 往返。只跑 Python 组用 `cargo test --test optional_suites -- python`；只跑 Node 组用 `cargo test --test optional_suites -- node`。测试命令本身不安装依赖或下载 submodule。
- Python、zstd 及客户端有各自的依赖要求，不作为无依赖核心单测的隐含前提。缺 Python、Node（最低 23）、pi-ai 源码或依赖、Pi、OpenCode 时，对受影响的测试组明确输出 `WARNING: SKIP ... NOT VERIFIED`；缺 zstd CLI／Node 原生 zstd API 只跳受影响的 Codex HTTP 用例，其他协议与无压缩 WS／ADC 继续；Node 原生压缩与系统 CLI 分别门控。无关测试继续运行；已安装工具损坏、参照版本不符／被修改及断言失败均使 `cargo test` 失败。跳过不等于证明对偶，正式开发仍须取得约定的协议对偶证据。
- 官方参照是 `vendor/pi-mono` Git submodule：[earendil-works/pi](https://github.com/earendil-works/pi)，**v1.2.0**，固定 commit **`06a466935536f8c9bcacb2d5efc0fc021be1bdff`**。pi-messages 属于同一源码树。Git gitlink 锁源码，submodule 内的 `package-lock.json` 锁 npm 依赖；setup 记录实际安装及编译产物内容，SDK 加载前检查漂移，不只相信版本号或 import 成功；升级后须重跑矩阵。旧 fork commit `371cc25` 的历史报告不证明此官方版本已通过。
- 日志和新生成证据统一写入 `target/test-artifacts/`（可用 `MOCK_TEST_ARTIFACTS` 指定），不覆盖历史报告。独立 Node 命令可用 `MOCK_SERVER_BIN` 选择服务端；Cargo 自动传入本轮构建的可执行文件，兼容自定义 target 目录。缺私有语料时明确跳过对应会话，仍运行合成用例。
- 十个 typed provider 契约生成 canonical 期待，各自的 options 声明包含可执行的精确变换。独立字段扰动、流分片／取消、小域工具轨迹及定向故障实验随依赖组自动运行；参照准备了 TypeScript 编译器时自动检查类型，缺失则明确 NOT VERIFIED，见[实验合同与边界](docs/design/mock-llm-server/duality-experiments.md)。
- `tests/fixtures/corpus-discovery/` 的公开脱敏片段携带来源进入双方向矩阵和property，不伪造完整会话。Property逐次对照独立canonical；原始帧／投影变化仍记录为观察，不假定有损转换天然不动，见[性质合同](docs/design/mock-llm-server/property-tests.md)。
- 矩阵分别统计成功 `matched`、严格断言的 `expected rejections` 和失败；预期拒绝不计为成功对偶。Codex `instructions` 的孤立 surrogate 在服务端按 canonical 删除，净化为空时用默认系统提示；合法 emoji、U+FFFD、字面 `\\ud800` 和其他 JSON 字段不受此净化影响，详见 `api/family-variants.md`。
- 语料捕获插件 `extensions/llm-corpus-capture.ts`：挂到真实会话即存统一 Message 语料（采语料才需要真模型凭据；mock 本身永远不需要）
- [严格 CCA 轨迹重放与实时录制](docs/design/mock-llm-server/cca-replay.md)：复用统一脚本协议，经显式选择的本机Pi provider采集真实完整system/tools上下文，按精确分支组装fixture，再用真实宿主Bash重放。录制需要合法凭据，重放不需要；真实CCA业务覆盖仍须真实CCA run和操作映射，不能由设施自测代替。

## 目录

`src/model` 统一类型 · `src/api/<api>` per-API 对偶模块 · `src/mounts` 挂载路由 · `scripts/mock-scripts` 脚本范式 · `docs/design/mock-llm-server` 规格、实测记录与总账 · `tests` 对偶与 fuzz

## 注意

语料/捕获目录（`.pi/mock-corpus`、`.tmp-*`、`captures`）及私有生成证据由 `.gitignore` 排除，切勿强制加入。发布版历史报告按需使用匿名路径、标识与合成正文；详见[发布脱敏审计](docs/design/mock-llm-server/release-sanitize.md)。锁定参照：`vendor/pi-mono` 内的官方 pi-ai v1.2.0，升级须整批重跑对偶矩阵。
