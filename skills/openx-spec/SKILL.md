---
name: openx-spec
description: 用户明确要求编写或更新需求规格文档时使用。查找、阅读、解释已有文档或口头讨论时跳过。
metadata:
  title: 规格编写
  group: design
  trigger: intent
---

# 规格编写

用简体中文。只查找、阅读或解释规格时直接答。编写时先读[共识整理步骤](references/methods/spec.md)，沿用已有取舍和验收编号。正式文档采用[规格模板](assets/spec.md)，删除不相关章节。需要辨认业务词义或确认决策依据时参考[领域约定](references/methods/domain.md)。

只读、草案或要求聊天输出时直接给正文。正式文件按[项目目录约定](references/methods/workspace.md)保存，缺省为 `.openx/specs/<主题>.md`。更新时只改相关章节，同名不同主题另取文件名。交付路径、关键决定和未决项，停在规格。
