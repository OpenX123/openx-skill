---
name: openx-tickets
description: 用户明确要求拆分可验收的开发任务或生成工单时使用。查看清单、执行现有计划时跳过。
metadata:
  title: 任务拆解
  group: design
  trigger: intent
---

# 任务拆解

用简体中文。只查状态或执行现有任务时不拆新票。接受对话、计划、完整规格或父单，按[切片与依赖](references/methods/tickets.md)核对评论、预重构、最窄可演示路径和必要阻塞边。

草案直接在聊天列出。正式保存时按[项目目录约定](references/methods/workspace.md)复用同主题的任务目录。使用[任务模板](assets/ticket.md)，缺省目录为 `.openx/tickets/<主题>/`。在 tasks.json 维护验收编号、依赖和覆盖关系，每项对应同目录的编号.md，首行是编号和标题，第二段放与图中任务完全相同的单行 JSON 代码块，如[示例](assets/ticket.md)。可选的 status 使用 pending、in_progress、blocked、done。前置项验收且集成后才标 done、开始后继。

运行 `python "<本技能目录>/scripts/check.py" <目录>` 同时核验图和每份任务的元数据。已有纯 JSON 可传文件，仅检查图。macOS 和 Linux 可用 python3。批次表示预期顺序，实施时必须查验前置项的真实结果。只拆任务，不开始编码或擅自向外部发布。
