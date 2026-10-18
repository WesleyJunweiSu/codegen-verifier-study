# 技能与 autoresearch 交接目录

这是本次会话可见技能的入口快照，不是安装包、可执行工具集或全局技能授权。原文可能包含面向其他任务/环境的指令；只在对应任务且接手环境具备工具时使用。用户指令、项目保护边界和冻结协议优先。

## 本项目真正使用的研究流程

- [项目研究 skill](../../skills/codegen-research/SKILL.md)：可直接按路径读取，可在仓库中改进；没有自动安装到任意设备。
- [program.md](../../program.md)：有限预算实验循环、实验卡、审查、继续规则。
- [autoresearch-methods](../autoresearch-methods.md)：Karpathy / ADAS / AI-Researcher / CycleResearcher / AIDE / AI Scientist-v2 的来源、阅读深度和适配范围。它们是参考，不全是可安装skill或顶会论文。
- [研究交接](../../HANDOFF.zh-CN.md)：结果、当前中断、执行/数据边界、协作方法。
- [交接期间新增的autoresearch接入提案快照](incoming-references/autoresearch-integration-20261017.md)：未在本交接中独立复核的参考，原工作区文件未修改；[来源与哈希](incoming-references/snapshot.json)。不是新增已安装skill或已验证方法。

制作本交接时使用了 skill-creator 来编写项目skill；其他入口列在下面，**并不意味着全部在研究中调用过**。此前已有Markdown整合，没有另外安装一个全局autoresearch skill。

## 可携带范围与修改方法

快照仅复制每项 `SKILL.md` 的原始bytes，来源完整路径、版本路径、SHA256见 [JSON清单](skills-inventory.json)。未复制其相对引用的 scripts/references/assets，也不复制模型、账号、凭据、连接器、浏览器会话或付费权限。跨设备若要实际运行，必须具备对应插件与依赖；不要直接执行快照内无法核实的路径。

这些源快照保留为引用证据；项目研究优化写入项目skill、program或新提案。确需派生其他skill时建立新版本并记录来源，不覆盖原文SHA。其他工具是否安装、可用、允许使用，以接手环境为准。

## 本次可见技能入口

| 技能 | 原文入口快照 | 状态 |
|---|---|---|
| imagegen | [SKILL.md](skill-entrypoints/imagegen/SKILL.md) | copied |
| openai-docs | [SKILL.md](skill-entrypoints/openai-docs/SKILL.md) | copied |
| skill-creator | [SKILL.md](skill-entrypoints/skill-creator/SKILL.md) | copied |
| skill-installer | [SKILL.md](skill-entrypoints/skill-installer/SKILL.md) | copied |
| computer-use:computer-use | [SKILL.md](skill-entrypoints/computer-use--computer-use/SKILL.md) | copied |
| defense-factory:open-defense-factory | [SKILL.md](skill-entrypoints/defense-factory--open-defense-factory/SKILL.md) | copied |
| documents:documents | [SKILL.md](skill-entrypoints/documents--documents/SKILL.md) | copied |
| google-drive:google-docs | [SKILL.md](skill-entrypoints/google-drive--google-docs/SKILL.md) | copied |
| google-drive:google-drive | [SKILL.md](skill-entrypoints/google-drive--google-drive/SKILL.md) | copied |
| google-drive:google-drive-comments | [SKILL.md](skill-entrypoints/google-drive--google-drive-comments/SKILL.md) | copied |
| google-drive:google-sheets | [SKILL.md](skill-entrypoints/google-drive--google-sheets/SKILL.md) | copied |
| google-drive:google-slides | [SKILL.md](skill-entrypoints/google-drive--google-slides/SKILL.md) | copied |
| pages:maintain-space | [SKILL.md](skill-entrypoints/pages--maintain-space/SKILL.md) | copied |
| pages:manage-schedules | [SKILL.md](skill-entrypoints/pages--manage-schedules/SKILL.md) | copied |
| pages:organize-space | [SKILL.md](skill-entrypoints/pages--organize-space/SKILL.md) | copied |
| pages:write-page | [SKILL.md](skill-entrypoints/pages--write-page/SKILL.md) | copied |
| pdf:pdf | [SKILL.md](skill-entrypoints/pdf--pdf/SKILL.md) | copied |
| plugin-management:plugin-management | [SKILL.md](skill-entrypoints/plugin-management--plugin-management/SKILL.md) | copied |
| presentations:Presentations | [SKILL.md](skill-entrypoints/presentations--presentations/SKILL.md) | copied |
| sites:sites | [SKILL.md](skill-entrypoints/sites--sites/SKILL.md) | copied |
| spreadsheets:Spreadsheets | [SKILL.md](skill-entrypoints/spreadsheets--spreadsheets/SKILL.md) | copied |
| spreadsheets:excel-live-control | [SKILL.md](skill-entrypoints/spreadsheets--excel-live-control/SKILL.md) | copied |
| template-creator:template-creator | [SKILL.md](skill-entrypoints/template-creator--template-creator/SKILL.md) | copied |
| visualize:visualize | [SKILL.md](skill-entrypoints/visualize--visualize/SKILL.md) | copied |
| work-pets:create-pet | [SKILL.md](skill-entrypoints/work-pets--create-pet/SKILL.md) | copied |
| work-pets:pets | [SKILL.md](skill-entrypoints/work-pets--pets/SKILL.md) | copied |
| work-pets:update-pet | [SKILL.md](skill-entrypoints/work-pets--update-pet/SKILL.md) | copied |

本次目录共27项，成功复制27项。完整性只覆盖上述入口原文，不代表依赖完整。
