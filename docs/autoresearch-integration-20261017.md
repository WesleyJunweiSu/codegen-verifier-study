# Auto-research skills / harness 核验与 Codegen Verifier 接入方案

后续实施更新（同日）：本文件保留首轮选型/设计记录。四个外层项目 skills、显式加载注册表、手动任务队列及固定来源快照现已建立，参见 [项目启动入口](research-agent/START_HERE.zh-CN.md)。下文“本轮未安装/拟建”指原调研轮次；内层 evidence_verifier、完整上游 runtime 和实验恢复 adapter 仍未实现。当前中断状态以 HANDOFF/PROGRESS 为准。

检索基准日期：2026-10-17（America/New_York）。范围：公开一手仓库、实际源文件、作者论文/项目页，以及本项目当前代码。本文是选型和实现设计，不是新实验协议，不改变 `program.md`、历史冻结源码或数据权限。

**建议组合：ARIS 的研究流程 skills + AREX/DisCo 的复现验证契约 + VeriHarness 的证据式验证设计，继续使用本项目已有执行、冻结和评分 harness。** AI-Scientist-v3 用作完整流水线参考；Meta-Harness / ShinkaEvolve 用作以后开发集搜索的候选基线。不要一次引入多个调度框架。

本轮核查了公开代码和本地结构，未安装依赖、运行上游项目、启动模型/评分、触碰封存评估集或复制外部 skills。因此以下“可本地运行”表示有公开实现及运行入口，不表示已在这台机器复现论文结果。上游多数链接指向可变 main/master；实际引入前还须记录完整 commit SHA、文件哈希和许可证。本轮终端公共 GitHub API DNS 不可用，未完成所有仓库的最新 SHA 固定；不能把网页抓取时间当作 commit 时间。

## 1. 值得优先看的新增项目

| 项目 | 时间/材料状态 | 对本项目的用途 | 本地前提与判定 |
|---|---|---|---|
| [google-research/veriharness](https://github.com/google-research/veriharness) | [论文 2026-10-01](https://arxiv.org/abs/2610.00972)，Apache-2.0；有 driver、prompts、skills、materializers | 最贴近内层 verifier：分别调查候选分歧与共同错误，再依据证据选取/修改结果 | 官方完整栈需 Linux user namespaces、Python≥3.10、Node≥22.19、pi runtime；评分/原生环境用 Docker。支持多 provider，但本地端点兼容不等于小模型已验证有效。Windows 本项目宜移植窄接口，不直接引入其运行栈 |
| [VectorSpaceLab/AREX-Skill](https://github.com/VectorSpaceLab/AREX-Skill) / DisCo | [Repo-To-Skill，2026-09-02](https://arxiv.org/abs/2609.02749)；库 Apache-2.0、CLI MIT，具体来源另核许可 | 把 repo/论文的方法变成有验证步骤的 skills；明确区分技能缺陷、原生失败和硬件阻塞 | CLI 需要 Node≥22.19 与模型接入；仅取技能文本无需运行完整 DisCo。作者有固定模型/预算的基准消融，尚不是本项目复现 |
| [qiancheng-apodex/MetaSkill-AI4AI](https://github.com/qiancheng-apodex/MetaSkill-AI4AI) | [首稿 09-29、v2 10-01](https://arxiv.org/abs/2609.38143)；公开 Builder/Target/runtime | 研究“把经验编译进 harness”与冻结技能库后的泛化 | 公开材料缺完整实验 scheduler / BM25 retrieval；未核到明确根许可证。列观察项，暂不作为可直接复制依赖 |
| [MESH-Harness 论文](https://arxiv.org/abs/2610.05300) | 2026-10-04；模块组合与预算受限搜索 | 新近 harness 搜索相关工作，后续做方法差异表 | 本轮未核实官方可运行 repo；不列入本地即用清单，同名 TON 项目不是它 |

VeriHarness 的结果来自长流程工作区任务和两种前沿模型，并非 Qwen3-4B 的 MBPP/BigCode 结果。其当前技能库包含从论文评估任务失败中整理的后加技能，README 自行说明这部分不构成技能库的 held-out 评估；不能直接拿其当前 main 重跑就称严格复现论文条件。[项目说明](https://github.com/google-research/veriharness#skills)

## 2. Skills：选具体模块，不按数量选

| 仓库 | 建议取用 | 本地方式 / 许可 | 优先级 |
|---|---|---|---|
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) | experiment-bridge、ablation-planner、result-to-claim、auto-review-loop；有 skills-codex 镜像 | Markdown skills，可由现有研究 agent 使用；MIT。跨模型审查依赖其所配置模型/桥接，并非默认离线 | P0：外层流程 |
| [AREX-Skill](https://github.com/VectorSpaceLab/AREX-Skill) | create-repo-skill、verify-repo-skill、recover-paper-result、analyze-paper-recovery | 按方法检索少量技能；保留上游来源和各 skill 许可 | P0：复现判定 |
| [Orchestra AI-Research-SKILLs](https://github.com/Orchestra-Research/AI-Research-SKILLs) | autoresearch 流程；BigCode evaluation、实验记录和写作相关项 | MIT；各技能依赖不同，按需读取。已有 runs/journals 足够，当前无须加 MLflow 服务 | P1：工程补充 |
| [Imbad ARS-Codex](https://github.com/Imbad0202/academic-research-skills-codex) | academic-research-suite 的文献、写作、引用和审查部分 | CC-BY-NC 4.0；是原项目的 Codex 适配仓库。非商业限制使它不宜默认进入可商业复用的 Codegen 分发包 | 可选写作层 |
| [K-Dense scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills) | statistical-analysis、scientific-critical-thinking、scientific-writing | 根仓库 MIT，具体 skill 许可与环境另核；统计技能注明 Python≥3.12，应与现有冻结环境隔离 | 按需补充 |

具体可审阅的入口：

- ARIS [experiment-bridge](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/experiment-bridge/SKILL.md)、[ablation-planner](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/ablation-planner/SKILL.md)、[result-to-claim](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/result-to-claim/SKILL.md)、[auto-review-loop](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/auto-review-loop/SKILL.md)。应映射到本项目的实验卡、对照设计、claim ledger 和批判审查，不覆盖已有协议。桥接缺失时的静默跳过审查应改为显式 `NOT_VERIFIED`；审查分数不作为研究目标。
- AREX [verify-repo-skill](https://github.com/VectorSpaceLab/AREX-Skill/blob/main/cli/packages/coding-agent/src/disco/skills/verify-repo-skill/SKILL.md) 和 [meta-skills 索引](https://github.com/VectorSpaceLab/AREX-Skill/blob/main/docs/disco-meta-skills.md)。借鉴 `PASS / SKILL_GAP / NATIVE_FAIL / BLOCKED_REQUIRED_BACKEND / SKIP_UNSAFE / SKIP_NOT_SELECTED`，保留本项目已有科学 outcome 分类；import/synthetic smoke 不能代替真实 GPU 或方法结果复现。
- Orchestra [autoresearch](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/main/0-autoresearch-skill/SKILL.md)、[BigCode evaluation](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/main/11-evaluation/bigcode-evaluation-harness/SKILL.md)。后者是工具使用参考，不等于当前 BigCodeBench-Hard scorer 的直接替代。其 loop/heartbeat 指令不能自动创建无限任务或覆盖本项目 bounded batch。
- K-Dense [statistical-analysis](https://github.com/K-Dense-AI/scientific-agent-skills/blob/main/skills/statistical-analysis/SKILL.md)、[critical-thinking](https://github.com/K-Dense-AI/scientific-agent-skills/blob/main/skills/scientific-critical-thinking/SKILL.md)。适合审查统计假设；本项目 task-level paired design 和 unknown accounting 仍以冻结协议为准。
- VeriHarness [resolve-patch](https://github.com/google-research/veriharness/blob/main/harness/skills/resolve-patch/SKILL.md) 以规范和实际执行区分代码候选，但它针对 patch；当前函数生成任务需要独立改写为 `resolve-code-behavior`。其 [falsify-answer](https://github.com/google-research/veriharness/blob/main/harness/skills/falsify-answer/SKILL.md) 主要面向文档答案，取“挑战共同遗漏”的原则，不直接把领域检查条目塞入代码任务。

两项原清单证据需要纠正：K-Dense 的[论文](https://arxiv.org/abs/2609.00065)明确没有 task-level evaluation，不能据此声称显著降低工具调用错误；ARS 的[原版 README](https://github.com/Imbad0202/academic-research-skills)明确不负责运行实验，其 provenance 审计和模拟 review 不等于实验正确或正式同行评审。AREX 的[作者基准结果](https://arxiv.org/abs/2609.02749)有实证支撑，但不是 Codegen 增益保证。

## 3. Pipelines / harness：完整可运行与适合接入是两件事

| 仓库 | 值得借鉴 | 本地运行前提 | 本项目处置 |
|---|---|---|---|
| [SakanaAI/AI-Scientist-v3](https://github.com/SakanaAI/AI-Scientist-v3) | 六阶段、baseline/ablation、封存 final evaluation、结果到文章的记录 | Apache-2.0；Python≥3.11、uv、Docker、coding-agent 凭据；circpack 示例 CPU 可运行，但 agent 仍需模型服务 | 最优完整 pipeline 参考。抽取阶段契约，不接管既有 run |
| [aiming-lab/AutoResearchClaw](https://github.com/aiming-lab/AutoResearchClaw) | 文献→实验→审查→论文的多阶段编排 | MIT；Python pipeline，模型服务、本地/Docker/SSH 执行配置。README 的 sandbox 不是自动等同本项目 restricted Docker | 备选完整系统；需禁止 simulated 结果进入科学链路，并更换执行边界 |
| [stanford-iris-lab/meta-harness](https://github.com/stanford-iris-lab/meta-harness) | 固定 base model，对周边 harness 代码做外层搜索；archive + traces + proposer | MIT；参考示例使用 Claude Code；TB2 默认后端含 Runloop/Modal，不能当零成本纯本地 | 将来开发集上的 harness-search 对照，不马上增加搜索调度器 |
| [SakanaAI/ShinkaEvolve](https://github.com/SakanaAI/ShinkaEvolve) | 有可执行 evaluator 时的程序演化、候选档案与探索策略 | Apache-2.0；Python + 模型服务，CPU/GPU 取决于被优化程序；有 coding-agent skills | 以后优化窄 policy 的可选 harness；不是论文全流水线 |
| [SamuelSchmidgall/AgentLaboratory](https://github.com/SamuelSchmidgall/AgentLaboratory) | 文献、实验、报告和人类反馈流程 | MIT；Python、LLM API，实验环境和论文编译依赖另配 | 历史/HITL 设计参考，不比已有执行器更轻 |
| [dualverse-ai/station](https://github.com/dualverse-ai/station) | 多 agent 共享研究环境、历史材料与实验任务 | Apache-2.0；v2.0.0 公开 CLI/deploy 和 evaluator，Linux/WSL 类部署、模型凭据；默认多 agent 有资源开销 | 适合开放研究环境，不适合直接替换本项目轻量 runner |
| [karpathy/autoresearch](https://github.com/karpathy/autoresearch) | 极小改动范围、固定评价、有限时长实验和 keep/discard | MIT；官方训练例需 NVIDIA GPU，README 测试 H100；Python≥3.10、uv | 已在 program.md 取用原则；无需将 nanochat 训练项目引入推理研究 |

最新不等于成熟：Meta-Harness 官方 README 自述代码仅做过可运行性验证。Self-Harness 的[官方仓库](https://github.com/qzzqzzb/Self-Harness)有 failure diagnosis / proposer / acceptance 等代码，但本轮未核到明确许可证及完整安装材料；先读[论文](https://arxiv.org/abs/2606.09498)，暂不 vendor。AutoResearchClaw 上游 `simulated` 是调试假数据模式，接入时必须显式拒绝，不得失败后自动降级为论文实验；核对[配置](https://github.com/aiming-lab/AutoResearchClaw/blob/main/config.researchclaw.example.yaml)及其执行实现后才能接入。

作者报告 AI-Scientist-v3 开发版参与了人类验证的 ALIFE 2026 oral；这不是 ICLR/ICML/NeurIPS/AAAI 主会录用证明。[官方项目页](https://pub.sakana.ai/agentic-scientist/) ShinkaEvolve 自身有 [ICLR 2026 正式论文](https://openreview.net/pdf?id=lKEdGCoDNC)，但“方法论文被录用”也不等于用它自动生成的论文能被录用。AgentLaboratory 的发表记录是 [EMNLP 2025 Findings](https://aclanthology.org/2025.findings-emnlp.320/)。上述工具的质量应与最终研究的贡献和证据分开评估。

建议额外读三个直接可移植的契约：AI-Scientist-v3 的 [evaluation_evidence.md](https://github.com/SakanaAI/AI-Scientist-v3/blob/main/docs/evaluation_evidence.md)把 evaluator 计算的指标与候选自报 diagnostics 分开；Meta-Harness 的 [ONBOARDING.md](https://github.com/stanford-iris-lab/meta-harness/blob/main/ONBOARDING.md)区分可供搜索的开发 traces 与不可访问的 final test；Shinka 的 [skills](https://github.com/SakanaAI/ShinkaEvolve/tree/main/skills)提供 shinka-setup / shinka-convert / shinka-run / shinka-inspect。它们分别对应证据信任边界、搜索数据边界和窄程序搜索流程。

本轮可核到的版本锚点包括 AutoResearchClaw [v0.5.0，2026-05-20](https://github.com/aiming-lab/AutoResearchClaw/releases/tag/v0.5.0) 和 ShinkaEvolve [releases 页面上的 v0.0.7，2026-06-02](https://github.com/SakanaAI/ShinkaEvolve/releases)。这是本轮看到的 release 锚点，不保证其后无更新，也不能替代集成时固定实际代码 SHA。

## 4. 本地复现应分三层

1. **仓库入口验证**：安装、配置检查、CPU/literal demo；确认程序能运行。
2. **方法复现**：相同任务、模型、预算、selector/evaluator 与报告指标的重现，保留差异和失败。
3. **迁移实验**：接到 Qwen3-4B / MBPP+ / BigCode 后重新冻结并评价。迁移成功不等于上游论文复现成功，迁移失败也不直接否定上游方法。

本项目当前硬件文档记录为 RTX 5070 Ti Laptop、12227 MiB 显存；不能因为名字是 5070 Ti 就按桌面卡容量规划。冻结模型为 Qwen3-4B BF16，继续保留 9216 MiB 空闲门槛。完整 ReVeal RL 或大模型自演化不是此配置下的轻量扩展。[本项目路线](research-direction-v3.md)

以下为上游入口示例，供未来隔离目录中验证；本轮未执行，未获得任何新 API/GPU 支出额度：

```bash
# AI-Scientist-v3：已克隆到独立参考目录、安装 uv/Docker 后
uv sync
docker build -t agentic-scientist/agent-cli:latest -f src/docker/agent-cli/Dockerfile .
uv run agsci doctor
uv run agsci run examples/circpack --dry-run

# VeriHarness：Linux、Node/Python、pi runtime 和模型接入已配置后
# task-dir 必须由仅含公开任务和候选代码的 adapter 构造
python3 -m harness.driver <task-dir> --provider <provider> --model <model> --contract pick-only --no-skills
```

命令依据 [AI-Scientist-v3 README](https://github.com/SakanaAI/AI-Scientist-v3) 和 [VeriHarness driver](https://github.com/google-research/veriharness/blob/main/harness/driver.py)。尖括号是需要实际配置的占位符，不是可直接运行值。VeriHarness 完整官方隔离基于 Linux namespaces；这里展示的是上游用法，不能在本项目 Windows host 直接运行候选代码。完整推理会消耗所配置模型的资源，`dry-run` 与真实实验必须区分。

Skills 先读取指定 `SKILL.md`、审查许可证/依赖并固定 SHA，再做项目级适配。无需先全局安装大合集，也无需重建当前冻结 Python 环境。可本地保存代码和执行实验、可接本地模型、可完全离线复现，是三个分别需要验证的条件。

## 5. 当前项目的真实接入位置

本次读取的 HEAD 为 `80f2bc0`，工作树已有 10/17 run 的未提交日志/状态。保存快照显示 51/96 calls，但不据此判断原机器此刻仍在运行或已完成。本轮不续跑/重启/提交这些证据。已有 harness 很完整，主要缺少项目级 skills 打包、系统化近期方法比较与更充分的科学对照。

| 层 | 现有文件/函数 | 建议 |
|---|---|---|
| 研究 operator | `program.md` 实验卡和 bounded loop；`docs/claim-ledger.md` | 接文献定位、实验设计、证据审查和写作 skills |
| 本地生成 | `src/verifier_study/generation.py:LocalCausalLM`；`reasoning_generation.py:ReasoningLM` | 继续复用，不为了 skills 更换 serving 框架 |
| 候选选择 | `selection.py`、`repair.py`、`routing_v2.py`、`matched_budget.py` | 历史 selector 保留；新 verifier 作为独立实验 policy |
| BigCode visible policy | `src/verifier_study/bigcode_budget.py` 的调用/预算/selection | first-eligible 控制不是已完成 best-of-N；新 policy 不可混改旧 run |
| 决策封存 | `scripts/freeze_score_inputs.py`、`src/verifier_study/frozen_decisions.py` | 继续先封存选择，后 hidden scoring |
| 隔离评分 | `scripts/bigcode_selected_scorer.py`、`bigcode_score_batch.py` 与已有 workflows | 复用确定性、受限 Linux 容器路径；保持 unknown 与 full-cohort 分母 |
| 当前 run | `scripts/trace_content.py`、`finish_trace_content.py` | 已有 source binding、lock、seal、单次 dispatch；不能为整齐重构 |
| 分析/主张 | `scripts/analyze_trace_content.py`、`bigcode_scoring.py`、claim ledger | 输出事实、误差和成本，写作层只消费可追溯结果 |

外层 research agent 与内层 candidate verifier 的输入必须区分。外层可以读被允许的已暴露开发结果来设计后续实验；内层在选择当前候选时，只能看到题面、候选和允许的可见执行证据。不能因为它是“研究 agent”就把全 repo、历史答案、hidden cache 或 final labels 都挂载进去。

```mermaid
flowchart TD
  A[问题与已保存开发证据] --> B[文献定位与实验设计 skills]
  B --> C[现有 experiment card 与协议审查]
  C --> D[固定源码 输入 模型 预算]
  D --> E[既有生成器或独立新 policy]
  E --> F[仅可见证据的候选验证与选择]
  F --> G[选择与成本封存]
  G --> H[既有隔离 hidden scorer]
  H --> I[完整队列分析与证据审查]
  I --> J[claim ledger 与论文草稿]
  I --> B
```

## 6. 最小改造设计：先外层，后实验性内层

### 6.1 外层四个项目 skills

下面是拟建的技能源码目录，不是已安装能力。真正接入时需使用所选 agent 支持的项目技能发现目录，或由项目 guide/adapter 显式加载；仅创建这些文件不会自动使 agent 发现或执行它们：

```text
skills/research-landscape/SKILL.md
skills/experiment-design/SKILL.md
skills/evidence-review/SKILL.md
skills/paper-synthesis/SKILL.md
```

- `research-landscape`：输入研究问题和已有相关工作，输出 `method-comparison`，包括最近邻、是否有代码、可复现部分、方法差异和未证实的 novelty。参考 ARIS 的发现/审查与 AREX 的 repo-to-skill。
- `experiment-design`：只输出已有格式的 experiment card 和可审阅协议。覆盖 estimand、最强替代解释、对照、独立任务数、预算、停止条件与 split exposure。沿用 `runs/<id>/`，不建第二个实验注册表。
- `evidence-review`：消费保存产物，给出逐条 claim→metric→artifact→source-hash 映射，以及遗漏、冲突、unknown 和反例；基础设施通过、开发改善、独立复现分别分类。
- `paper-synthesis`：仅根据审过的账本写方法、结果和局限。缺结果时标记缺口，不能生成看似合理的数字。跨模型 critic 可以补充审查，但仍不是独立同行评审。

建议每个 skill 记录来源 URL、commit、许可、适用输入、允许工具、输出格式、失败状态及版本。一次仅载入当前阶段所需的少量技能。缺 provider/backend 的状态显式记录，不隐式跳过。

### 6.2 可选的薄 adapter

若后续需要统一命令，仅新增对既有脚本的 `plan / validate / status / analyze` allowlist 映射。`run` 必须继承某个具体已冻结协议，而不是接收任意 shell 字符串。当前 `program.md` 已明确不新建 search orchestrator；没有必要把每个上游的 scheduler、memory、数据库全部复制过来。

拟定结构化产物：

```text
ResearchProposal = hypothesis + estimand + alternatives + controls + required_evidence
                   + split_exposure + budgets + allowed_edit_paths
EvidenceAudit    = claim_id + artifact_refs + metric_recompute + limitations
                   + verdict + unresolved_items
```

这两个契约应映射现有实验卡/审查文件，避免平行的事实来源。边界验证只需针对新增接口的实际风险：protected IDs、未封存输入、重复 dispatch、超预算、无依据 claim 等；不重复已完成依赖和容器 preflight。

### 6.3 内层 verifier 的独立实验 policy

建议新增而非覆盖历史 `selection.py`：例如 `src/verifier_study/evidence_verifier.py`，由一个新 run-specific 入口调用。此路径现在尚不存在。

拟定数据流：

```text
固定候选池 + PublicTaskView
  -> 分歧调查：找能区分候选行为的合法输入
  -> 共识挑战：找所有候选可能共有的边界/规范遗漏
  -> RestrictedExecutor：执行允许的可见测试，保存证据
  -> 固定决策 policy：选择候选，或按预先指定规则保留 baseline
  -> SelectionRecord + EvidenceRecord + CostRecord
```

借鉴 [VeriHarness 的双调查/新上下文 adjudication](https://github.com/google-research/veriharness/blob/main/harness/driver.py)，但将 runtime、无限制 bash、provider retries、可修改输出等行为改成本项目契约。上游有 transient retry 和缺文件 nudge，不能直接继承进本项目无自动重试的预算计划。两个调查应各有只读公共输入与独立可写目录，adjudicator 仅在结束后读各自签定记录；仅换两个 prompt/session 不等于强制文件隔离。

第一版建议只选择、不修复。修复会新增候选及生成预算，必须作为另一实验 arm 分开计费；也不能在选择指标与修复后准确率之间混算。两个调查可逻辑分离、串行调用同一 GPU，避免在 12GB 卡上同时装两个模型。

每条 evidence 至少包含：task/candidate IDs、来源规范、输入和测试哈希、有效性检查、实际输出、timeout/crash、执行环境、成本、推断范围。每个模型调用保存 checkpoint/prompt/skill hashes、seed、输入输出 tokens 和 wall time。

**分歧本身不是正确性标签。** 生成的预期输出可能错误，候选多数也可能共同错误；缺可信 oracle 时记录行为差异/未决，不能据此声称另一候选正确。可从公开规范推导的性质、有效 metamorphic relation 或独立小规模 oracle 也需验证适用条件，并独立记录；不得用 benchmark hidden reference 来指导选择。

## 7. 面向 ICLR / ICML / NeurIPS / AAAI 的证据计划

以下是针对本项目的研究建议，不是会议官方统一门槛，也不保证录用。当前主线仍是“serial reasoning 的内容是否在计算之外提供帮助”；引入新 verifier 是候选研究条件，不能无声替换主问题。

本项目已确认 MBPP 118/180 对 107/180，但单模型/单 benchmark 且计算不等；外部 BigCode 已暴露开发集的 reserved 与 no-trace 尚未建立优势，成本 audit 显示约 7.45 倍输出 tokens。当前最需要的是强对照和外部验证，而非增加写作自动化。[报告](../reports/technical-report-v0.9.md)、[外部结果](answer-budget-results.md)、[成本分析](answer-budget-cost-audit.md)

推荐顺序：

1. **最近邻方法差异表**：除 CodeT / execution agreement / self-repair 外，加入 [ReVeal（ICLR 2026，官方代码）](https://github.com/Shimly-2/ReVeal)、[Scaling Agentic Verifier](https://arxiv.org/abs/2602.04254)、VeriHarness、Meta-Harness。ReVeal 是多轮 RL 方法，不是装几个 prompt 就复现；Scaling Agentic Verifier 本轮核到论文，未核到官方可运行仓库，不能放在已可复现列表。
2. **先补完整预算对照**：预算匹配 independent sampling 在 BigCode 仍未完整完成；single-shot direct-answer 不得标成 best-of-N。包括 generation、verification、execution 和所有失败成本。相同 token 上限不等于相同实际计算。
3. **固定候选池上的 selector 消融**：原 selector、仅分歧调查、仅共识挑战、两者、去 skills、固定/开发集演化 skills。先固定生成池以识别选择作用；再单独做相同总资源下的 end-to-end 比较。消融数量和任务规模需受资源约束，不能列了就默认全量启动。
4. **跨任务与模型**：先冻结可行的另一模型/家族和外部比较条件。12GB/BF16 下先核内存和上下文，不默认 8B 或 32B 能跑；量化/模型变化要作为显式因素。外部已暴露 development48 不再是新 held-out。
5. **泛化与不确定性**：paired task-level 统计，报告 full-cohort success/failure/unknown、救回/退化、成本曲线、coverage、bootstrap/区间与预先定义 contrast。skill 从 development 学，最终库和 selector 在 final 评分前冻结；开发集多次挑选不能包装为确认性显著性。
6. **稿件贡献**：研究问题、机制/方法区别、强 baseline、结果可重复性、局限、失败与成本共同支撑贡献。仅把 ARIS、VeriHarness 和若干 agent 拼起来属于工程集成；需要说明相对它们究竟解决了什么尚未解决的问题。

一种值得比较、尚未经 novelty 验证的切口是：在固定小模型与总计算预算下，哪些可执行证据值得花费验证预算，何时继续采样比继续推理/验证更划算？它能接上现有 content-vs-compute 主线，但必须与既有 agentic verification / adaptive sampling 文献作方法级比较。

原 confirmation180 是历史已用证据；BigCode final100 与 MBPP reserve78 保持原协议。reserve78 仅在已有政策的最终冻结、外部复现与精度/功效条件满足时使用。skills 或 meta-search 不会新增隐藏集使用授权。

## 8. 本轮交付与下一步

本轮交付是这份可审阅的选型与接口设计；未安装全局 skill、改变自动化、引入 runtime、运行论文复现或修改科学结论。`docs/autoresearch-methods.md` 的 9 月记录继续作为历史来源映射保留。

下一实现单位应是四个外层 project skills 的最小适配、来源固定与一份 saved-artifact evidence audit；再决定是否把独立 `evidence_verifier` 作为新的开发实验。完整上游 pipeline 的端到端演示可以放在隔离参考目录，但不是当前 codegen 科学结果的替代品。
