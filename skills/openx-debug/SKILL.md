---
name: openx-debug
description: 点名排查报错或异常行为时，复现问题、定位根因并验证修复，必要时预防同类错误。普通问答和口头纠正时跳过。
metadata:
  title: 故障排查
  group: review
  trigger: context
---

# 故障排查

用简体中文。先读[故障诊断](references/methods/debug.md)。先复现，记录失败特征。对有竞争解释的故障，在做区分实验前向用户简短说明各假设的可观察预测。一次只改一个条件。交付时保留“假设、预测、实测、判断”的对照和复跑条件。只排查时不改产品。

性能问题结合[测量检查](references/methods/benchmark.md)。获准修复时用[回归方法](references/methods/tdd.md)证明同因失败到通过，再重放用户原场景、清掉临时探针。单个故障不升级为跨项目规则。

需要留证时按[项目目录约定](references/methods/workspace.md)保存到 `.openx/verification/evidence/`，日志放入 `.openx/verification/logs/`。
