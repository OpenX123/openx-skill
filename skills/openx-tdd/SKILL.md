---
name: openx-tdd
description: 点名要求测试驱动开发时，通过可重复的失败用例修复或实现行为。仅运行测试或解释概念时跳过。
metadata:
  title: 测试驱动
  group: implementation
  trigger: context
---

# 测试驱动

用简体中文。点名或已明确采用测试驱动时使用。找出公开行为、项目测试命令和可执行的最小目标。普通运行测试只执行指定范围。

先读[行为循环](references/methods/tdd.md)，区分新功能与故障修复。新行为先约定稳定接口，逐个经历真实红灯和最小绿灯。缺陷先重现相同失败。确定预期或需要替身时再读[断言与替身](references/methods/tests.md)。

收尾对照原始行为和失败分支。逐项报告执行命令、失败原因、修复后的结果与限制。测试无法运行时可以交付候选改动和待验步骤，不能声称已完成红绿循环。

正式测试沿用测试目录。需要保留实测证据时按[项目目录约定](references/methods/workspace.md)使用 `.openx/verification/evidence/`。
