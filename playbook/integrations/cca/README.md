# CCA 集成适配（oc / latency）

从 CCA 实验域迁入的可复用 Python 驱动：`oc/`（oc-mock-playbook 线：唯一入口/防
护/观测器/EV 场景与 runner）与 `latency/`（gate-latency-mock-148 线：并发门禁耗时
pilot/tools/probe）。两包按真实依赖边界组织：通用剧本能力在 playbook 根（Node 模块），
CCA 业务适配在此；**CCA 业务不是通用能力**，不反向宣称通用。

## 新版目标测试（开发中，未通过证明）

用户已指定原生 OC 的 moc18a 完整实验为最新三管理单元实现的代表性目标：同一份 Playbook 接受外部合法有限 callgraph，全量完成 Analysis→EqClass 和最终交付，不写死图形、N 或 seed。开局用户输入可包含 `para:XX`：未提供或小于 1 时，生成的调度命令不额外传 `--para`，直接沿用配置的有限并发；默认配置为 2。显式正整数才覆盖配置，不表示无限并发，不把 0/负数传给底层，也不静默钳成 1/2。

新旧对偶比较输入/权威初态、图节点/边/理由、任务接受拒绝、两阶段终态和实际交付内容；同 seed 不自动保证并发选择相同。归一规则和可回放选择必须明确，差异保留，不只比 status。新的专用测试 TUI 从 start 触发；旧 ready TUI/服务/证据只读，不改 OC/FSM 或共享系统。

现有 `.pi/moc18a` 小图记录仅为旧基线，不是新版已完成；新版源码与实验在隔离工作副本推进。总规范和实验义务见 `../../docs/next-language/overview.md`、`../../docs/next-language/expectations.md`。下文记录的是已有集成包和旧测试边界。

## 外部输入（全部显式，缺即硬拒）

- 冻结 CCA 产品（latency 测试/pilot）：`CCA_FROZEN_HOME=<cca-e2e-99 冻结 home>`（须含 `scripts/cca_state.py`）；`run_pilot.py --home` 同源。
- f3/f4/f5 历史证据复算：`CCA_F3_TRACE` / `CCA_F4_RUN` / `CCA_F5_RUN` 指向旧实验域可读副本（私有证据不随包迁移）。
- 5829 旧合同 SUT（oc）：`EV_SUT_SRC=<冻结源 home>`、`EV_SUT_GIT_DIR=<产品 .git>`（`ev-sut-prepare.sh`）。
- 944a5a46 SUT（oc EV 测试）：`EV_944_SUT`（可用 `git archive 944a5a46` 重建到 /tmp 默认位）。
- mock-llm-server 二进制：`MOCK_LLM_SERVER` 或从本仓 `target/debug/mock-llm-server` 按包位置推导。
- g2 新合同 SUT：`OC_MOCK_PRODUCT`（`fault-case-once.sh`/`test-fixed-seed-events.sh`）。

## 短测试（新位置真实执行过的命令）

```sh
# latency 全套（17 组，~25s）
cd playbook/integrations/cca/latency && CCA_FROZEN_HOME=... CCA_F3_TRACE=... CCA_F4_RUN=... CCA_F5_RUN=... python3 tests/run_all.py

# oc 防护/接线（无产品运行）
cd playbook/integrations/cca/oc && bash test-entry-guards.sh          # 9/9
EV_SUT_SRC=... EV_SUT_GIT_DIR=... bash test-ev-wiring.sh              # 29/29
bash test-ev-fw-adapter.sh                                            # 真实二进制冒烟 6/6
bash test-ev-scenario-construction.sh                                 # 离线构造面 ALL PASS
bash test-fixed-seed-events.sh                                        # 21/21（需 OC_MOCK_PRODUCT SUT）
```

## 已知 preexisting 失败（旧位置逐字复现同败，非迁移引起，断言未弱化）

`test-stop-chain-observer.sh` R1/R2 与 `test-fault-case-once.sh` 26 项、
`test_ev1_legal_commands.py`/`test_ev1_consumption.py`：依赖已消失的易失 /tmp 真实
run 证据与 g2 SUT manifest（运行期生成物），不可重建。原证据留在 CCA 旧实验域。

## 不迁入（留在旧实验域）

`attempts/`、`evidence/`、`f2-forensics/` 的 opencode.db 与取证脚本（运行输入是
不迁的私有 DB）、`stage-a3-*.log`、wave batch2..11 运行输出、dated 快照。
