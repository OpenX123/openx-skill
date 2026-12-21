---
name: openx-grill
description: 用户明确要求深入追问、分轮访谈或拷问需求时使用。普通咨询、排错和既定方案不启动访谈。
metadata:
  title: 深度追问
  group: design
  trigger: intent
---

# 深度追问

用简体中文。用户希望通过追问厘清设计时，读[访谈方法](references/methods/grill.md)，找出全部尚未解决且相互独立的选择，一轮一起问，依赖本轮答案的留到下一轮。每题都给推荐和理由。已有完整决定时直接总结，进度查询和普通执行请求不启动访谈。

先查项目，核对业务名词、状态和数量关系。遇到多义词、实现与用户理解冲突或值得长期保留的决定，再读[领域约定](references/methods/domain.md)。只有用户授权维护记录时才在确认后同步文档。单独访谈不生成规格、不实施、不把下一步建议视为授权。

只在获准保存结论时按[项目目录约定](references/methods/workspace.md)引用或更新 `.openx/specs/` 下的相关规格。
