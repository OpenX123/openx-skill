---
name: openx-review
description: 用户要求代码评审、审核已提交的变更、审查分支或 PR、根据需求和规范找出代码差异中的问题时使用。也处理明确的 Git 提交或推送前检查。只看 diff、解释 Git、查询状态、普通修改时跳过。
metadata:
  short: 审核已提交的变更、评审分支或 PR，分别核对项目规范和需求。也可做提交前检查。
  title: 代码审核
  group: review
  trigger: intent
---

# 代码审核

先区分审核对象与操作意图。“审核已提交的变更”走只读评审。只有明确要提交、推送或检查提交范围时才读[提交检查](references/git.md)，不能从“已提交”推断操作授权。

审核时读[评审方法](references/methods/review.md)。从指定基准开始，按工程质量、需求符合度分别给结论。两遍都要独立核对证据，发现一项后仍须查完另一项。范围外文件不计入。遇到权限、迁移、计费、异步和接口变化再看[高风险对照](references/risk.md)。未授权不改文件或发送评论。

仅明确要求保存审核报告时按[项目目录约定](references/methods/workspace.md)写入 `.openx/reviews/`。
