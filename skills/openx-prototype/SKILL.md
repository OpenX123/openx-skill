---
name: openx-prototype
description: 点名制作一次性原型、比较界面或验证状态与技术取舍时使用。先确定要回答的问题，避免直接转为正式开发。
metadata:
  title: 原型实验
  group: design
  trigger: manual
---

# 原型实验

用简体中文。先说明这个原型需要作出哪个决定、哪种观察会改变推荐。只要求评估方案时不要动项目。没有可通过原型解决的分歧时直接给依据。

读[实验方法](references/methods/prototype.md)，按状态逻辑、界面交互或技术测量三种情况选最小实验。把临时产物与业务代码隔离。涉及性能结论时再读[测量检查](references/methods/benchmark.md)。

交付可复现入口、试验输入、实际观察、建议与仍需用户选择的部分。保留可复查的样例与证据位置。原型不会自动成为正式实现，也不自动提交或发送。

交付文件按[项目目录约定](references/methods/workspace.md)放入本地 `.openx/prototypes/<主题>/`，同一实验复用目录。
