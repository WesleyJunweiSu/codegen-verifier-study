# 交接说明（公开期间的占位版）

完整的中文交接说明在仓库公开期间暂不放出（见提交 8208acf，回滚该提交即可恢复原文）。这个占位文件只为让入口链接和 `scripts/check_research_setup.py` 有目标。

当前状态以这些文件为准：

- [state/current.json](state/current.json)：现在有没有在跑的实验、谁是运行负责人、下一道关口。
- [AGENTS.md](AGENTS.md) 的硬性规则，以及 [PROGRESS.md](PROGRESS.md) 的最新一段。
- [skills/registry.json](skills/registry.json) 和 [docs/research-agent/task-queue.json](docs/research-agent/task-queue.json)。

不变的规则：不重启中断的实验，不重置过期预算，不重试丢失的调用，不碰 MBPP reserve78、BigCodeBench final100 和 confirmation180，哈希绑定的文件不原地修改。
