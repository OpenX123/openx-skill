---
name: openx-architecture
description: 点名评估架构或模块改造方案时，比较迁移成本和收益。看架构图、解释现有模块时跳过。
metadata:
  title: 架构改进
  group: review
  trigger: context
---

# 架构改进

用简体中文。以一个具体变化为线索，按[架构候选与接口设计](references/methods/architecture.md)查历史、模块边界和测试代价。涉及业务含义时按[领域约定](references/methods/domain.md)核对。只读评估先给有证据的候选与建议，待用户选择后才细化接口。用户已选定对象可直接比较接口。

对选定问题提供结构上有差异的至少两种设计和最小验证路径，区分实测和预计收益。没有实施授权不重构。

获准记录时按[项目目录约定](references/methods/workspace.md)保存到 `.openx/decisions/`，沿用已有 ADR 编号。
