---
name: openx-prune
description: 仅点名精简提示词或开发规则时，验证替代措施后给删改建议。阅读规则、缩短答复时跳过。
metadata:
  title: 规则精简
  group: review
  trigger: manual
---

# 规则精简

用简体中文。只在点名精简规则时读[规则审计和消融试验](references/methods/prune.md)。要求短答只影响当次回答。逐条检查规则所保护的行为和真实生效范围，已有等效替代时给出可验证的删改依据。

默认仅审计。短文档只剩必要约束时提前结束。普通前后对照不能声称完成三组盲评。缺少独立评分、干净环境或运行授权时，列明未测项并保留相应约束。

仅明确要求保存审计报告时按[项目目录约定](references/methods/workspace.md)使用 `.openx/reviews/`。
