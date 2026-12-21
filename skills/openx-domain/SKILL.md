---
name: openx-domain
description: 点名梳理项目领域术语、业务关系或记录架构决策时使用。只查询词义时无需修改项目文档。
metadata:
  title: 领域建模
  group: design
  trigger: manual
---

# 领域建模

用简体中文。既可独立核对业务模型，也可配合需求访谈。按[领域约定](references/methods/domain.md)处理每一个影响实现的术语和关系，先找当前业务上下文，再用能区分两种解释的场景查证。

用户只要求梳理时展示冲突、建议定义、证据位置和仍需决定的关系。授权维护文档后，决定一项就更新对应位置，沿用项目格式，缺少约定时使用[记录示例](assets/records.md)。检查跨文档引用、同名词的边界和已有决策。最终列出实际改动与未解决项。

获准保存时按[项目目录约定](references/methods/workspace.md)在 `.openx/domain/` 维护术语，决策归 `.openx/decisions/`。
