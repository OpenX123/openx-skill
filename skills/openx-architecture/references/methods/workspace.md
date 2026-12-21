# 保存与恢复 OpenX 项目资料

只读、聊天、草案和普通自检不创建目录、索引或记录。保存范围以当前授权为准。先找用户指定位置、项目约定、已有同主题资料，缺省才用目标项目根的 `.openx/`。只建需要的目录。复用同一主题，不覆盖他人的内容。路径使用项目相对路径，主题不含路径分隔符和上级跳转。拒绝通过链接或目录联接写到项目外。

## 保存

- 团队资料放在 `specs/`、`tickets/`、`decisions/`、`domain/`、`research/` 或 `verification/` 下。业务代码、正式测试、CI 规则和客户端技能保留在项目要求的实际入口。
- 本地资料先脱敏。已安装支持工作目录的管理器且允许维护忽略规则时，从项目根运行 `openx workspace prepare 类别`，类别取下面的目录名去掉斜杠，验证证据和日志分别用 `evidence`、`logs`。不依赖管理器。单独使用时按需在 `.openx/.gitignore` 保留以下规则，不删除原有条目。

```gitignore
/handoffs/
/reviews/
/prototypes/
/retrospectives/
/output/
/scratch/
/cache/
/verification/**
!/verification/**/
!/verification/**/README.md
/verification/**/evidence/
/verification/**/logs/
```

- 写入本地资料前用 `git check-ignore -q -- 目标相对路径` 确认命中，用 `git ls-files -- 目标相对路径` 核实没有跟踪。缺少授权或无法保证安全时用项目外的本地目录，告知实际位置。验证目录仅放行手册 `README.md`，历史散落的证据文件仍忽略。不得将本地日志、交接内容、敏感值或机器路径写入共享索引。不要清空 `cache/linked/`，安装链接可能仍在使用。
- 保存团队资料且范围允许时刷新 `.openx/README.md`。可用 `openx workspace index`，或手工维护简短的相对链接。保留人工内容，任务状态以原工单为准。仅指定单文件时不要附带写索引或改忽略规则。

## 继续旧工作

优先按主题取资料，例如 `openx workspace status --topic orders`，不重读无关历史。需要核实索引、目录保护及工单关系时运行只读的 `openx workspace check`。复核当前分支、改动、前置任务和验证结果。没有索引就沿用原路径，如 `docs/specs/`、`docs/adr/`、根词表及 `.output/` 中的旧成果。只引用，不自动搬迁、复制或重放旧命令。仅恢复状态时报告差异后停止。
