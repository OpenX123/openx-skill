---
name: openx-implement
description: 点名执行已经确定的规格、任务图或单项计划时使用。查询状态、只做规划或评审时跳过。
metadata:
  title: 任务实施
  group: implementation
  trigger: manual
---

# 任务实施

用简体中文。读[实施步骤](references/methods/implement.md)，先定位当前已同意的目标、实际基线与已完成证据。单项直做，多项从已经解除阻塞的任务开始。每次实际集成后重新判定哪些能开始，禁止把就绪当完成。

按需打开以下同包资料。

- 新行为或明确要求测试先行时读[行为循环](references/methods/tdd.md)，需要确定断言时读[测试依据](references/methods/tests.md)。
- 复现不稳定时先读[诊断](references/methods/debug.md)。涉及真实入口时按[验证](references/methods/verify.md)查副作用。
- 单项验收后按[整体审核](references/methods/review.md)核对跨项影响和全量范围，给出各项结论。没有获得外部操作授权时停在本地结果。

从 `.openx/README.md` 或已有任务图恢复任务时按[项目目录约定](references/methods/workspace.md)核实状态。获准回写时更新 `.openx/tickets/<主题>/` 的原工单及对应任务图，验收通过才标完成。
