# Codegen 研究 agent：项目级启动入口

这套配置保存在本仓库，可随 private repo 的 clone/pull 一起交接。它让现有 agent 使用研究 skills 和证据契约；不安装新的模型服务、不后台运行、不创建自动任务。

## 一次接手，按需加载

1. 从仓库根读 `AGENTS.md`、`HANDOFF.zh-CN.md`、`PROGRESS.md` 最新段和 `skills/codegen-research/SKILL.md`。
2. 读 [skills/registry.json](../../skills/registry.json)，按任务显式读取对应 `SKILL.md`。这是跨 agent 的文本加载契约，不依赖 `$skill` 命令或自动发现目录；文件存在不代表宿主已全局安装它。
3. 读 [task-queue.json](task-queue.json)，根据真实状态选择一个有界任务。队列是人工交接索引，不是 scheduler，不授予新实验、数据或费用权限。
4. 核对运行位置、Git/实际进程/Actions，并与现有 agent 或 heartbeat 明确唯一执行者。未取得执行所有权时，做只读研究或约定的独立文件工作。
5. 完成一项后记录产物、结论、局限和下一决策。更新 canonical PROGRESS/claim ledger 的实际变化及队列状态，提交核验后的有限文件；保持私有远端。

任何支持读取仓库文本的 agent 都能显式使用这套流程。代码执行、联网、Windows GPU、GitHub 权限来自实际宿主；没有这些能力时报告 `BLOCKED_REQUIRED_BACKEND` 或 `NOT_VERIFIED`，继续不依赖它们的工作。不会因为缺一个 MCP reviewer 就默认为通过。

## 五分钟状态重建（2026-10-18 起）

```bash
python -B scripts/run_state.py summary          # state/current.json + 当前 run 的实时分类
python -B scripts/run_state.py classify bigcode-trace-content-20261017
python -B scripts/run_tests.py                  # 192 个 CPU contract 测试
python -B scripts/check_research_setup.py       # skills/registry/队列/固定来源/state 静态校验
```

`classify` 只读 JSON，把冻结 schedule 分成 complete / attempted_lost / never_started 并汇总成本；`running` 字符串、heartbeat 年龄和进程存活分别报告，不互相推断。中断 run 的处置走 [interruption-recovery](../../skills/interruption-recovery/SKILL.md)。

## 已可用的六个研究 skills

| 工作 | 入口 | 交付物 |
|---|---|---|
| 接手/恢复状态 | [codegen-research](../../skills/codegen-research/SKILL.md) | 证据边界、runtime owner、选定的有界任务 |
| 中断处置 | [interruption-recovery](../../skills/interruption-recovery/SKILL.md) | 分类结果、interruption-seal、recovery-review、owner 命令序列 |
| 定位方法与最强基线 | [research-landscape](../../skills/research-landscape/SKILL.md) | 主源、版本、方法差异、复现深度、会影响实验的对照 |
| 实验/中断处理设计 | [experiment-design](../../skills/experiment-design/SKILL.md) | 原有格式实验卡，或单独 recovery 设计；预算、替代解释与判定规则 |
| 核查证据与主张 | [evidence-review](../../skills/evidence-review/SKILL.md) | claim→artifact/hash→指标→未知/成本→允许的结论 |
| 写作 | [paper-synthesis](../../skills/paper-synthesis/SKILL.md) | 从已审结果生成的段落，缺证据处明确留空 |

六个文件是针对本项目写的适配层；共同限制集中在 `codegen-research` 和现有协议。用户不需要先安装 ARIS、DisCo、pi 或 AI-Scientist runtime 才能使用这些文本 skills。

## 当前第一项工作

October17 中断的处置方案已经写成文件，等待用户审阅：`runs/bigcode-trace-content-20261017/recovery-01/recovery-review.json`（状态 `proposed_pending_review`）。方案由 `scripts/trace_content_recovery.py propose` 生成，绑定 27 个原始文件哈希；51 次完整调用保留，1 次丢失调用（BigCodeBench/963 filler）按输出 0–1024 tokens 区间记成本，44 次未开始记为 missing。

用户把状态改为 `reviewed_interrupted_partial_seal` 并填 reviewer/authorization 后，runtime owner 在 Windows 上依次执行 `verify`、`seal`、可选 `replay`，提交，再用可重入的 `finish_trace_content.py --start` 做一次评分派发。缺失的对照在 scorer 中记为 `unknown`，保留在分母里。旧 `audit_seal()` 不变；`trace_content_score.verify_generation` 在 `generation_not_sealed` 时转到 recovery 的审计。仍然不要启动旧 generator、不重置过期预算、不重试丢失调用。

科学主线不变：完整 budgeted-iid 与外部效度仍是 P0；上游 harness 没有替代这一步，见 [autoresearch 景观](../autoresearch-landscape-20261018.md)。

## 上游固定来源与适配方式

[upstream-lock.json](upstream-lock.json) 记录公开仓库的完整 commit、文件 URL、许可证、字节数与 SHA256；选定原文和许可证在 `upstream/`。这些是静态来源快照，不是已安装上游技能或可运行的完整仓库，其未包含的相对依赖需要从固定 upstream 获取。

| 来源 | 本次取用 | 项目适配 |
|---|---|---|
| ARIS | experiment-bridge、ablation-planner、result-to-claim | 映射已有实验卡和 claim ledger；不继承无限循环、静默跳过 reviewer 或改变数据权限 |
| AREX/DisCo | verify-repo-skill | 区分真实验证、依赖阻塞与未验证；synthetic smoke 不是论文/GPU复现 |
| VeriHarness | resolve-patch、双调查 ledger 格式 | 参考证据记录；目前未接入内层代码 selector，函数生成适配与消融仍待设计 |
| AI-Scientist-v3 | evaluation evidence contract | 评估器计算值与候选自报值分开；不替换现有固定 scorer |

快照根许可证随各仓库保留；AREX CLI 的独立许可证范围尚未在这个最小快照中完整审计，当前不分发或安装 CLI。原文保持不动，项目行为修改在四个自写 skills 里进行。审查来源不意味着本项目复现了其论文结果或获得顶会录用保证。

## 本地校验

在仓库根，用任何已有可信 Python 3.10+ 执行：

```bash
python -B scripts/check_research_setup.py
```

检查技能入口/相对链接、手动队列依赖、固定来源哈希；只读，无网络、模型、评分或自动安装。退出0表示包装完整，不表示新实验已获许可、实际 runtime 空闲或研究结论被复现。需要审阅实验状态时，按 HANDOFF 中的实时检查流程执行。

所有目录均相对 repo，其他机器不依赖原 Windows 绝对路径。Mac/Linux 的 agent 可阅读与改进协议，但没有 Windows checkpoint/GPU 时不能假装已做本地模型验证。

本次配置记录：[静态校验与原始证据保全](validation.json)、[新 agent 的只读接手试跑](activation-audit.json)、[私有仓库与 Actions 状态快照](setup-status.json)。这些记录标明检查范围和时间；接手时仍需重查实时状态。

## 给接手 agent 的提示词

> 在现有私有仓库 codegen-verifier-study 中继续研究。先读 AGENTS.md、HANDOFF.zh-CN.md、PROGRESS.md 最新段和 docs/research-agent/START_HERE.zh-CN.md。按 skills/registry.json 显式读取 codegen-research 与当前需要的研究 skills，不把 upstream 快照当执行授权。先核对真实状态与唯一 runtime owner，从 task-queue.json 选择一个有界任务；当前优先审查 October17 中断的部分封存和缺失处理，不能重启旧 generator/helper 或伪造正常 seal。输出可审阅产物、证据和下一决策；不重复已完成 preflight，不触碰受保护集合。已有权限内推进实现与核验，将完成的有限改动同步到现有 private repo。

另一 agent 取得仓库访问后只需同步最新提交并读取该入口。此文没有向其他聊天发送消息，也没有迁移原 heartbeat；协调通过明确的执行所有权和同一仓库完成。
