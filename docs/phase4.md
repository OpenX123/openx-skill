# 第四阶段 · 项目工作目录

从目标项目根的 `.openx/README.md` 查工作进度。只需要看状态时运行 `openx workspace`，没有写入。显式指定目录、项目已有规则、同一主题已有记录都优先于下表。除非用户要求，普通会话、草案、只读检查和自动自检都留在对话里。

## 文件放在哪里

以下路径均相对项目根的 `.openx/`，按实际需要创建。触发方式和现有 22 个技能名保持不变。

| 入口 | 获准保存时的默认位置 |
| --- | --- |
| openx | `README.md` 作为共享工作索引，决策记录放 `decisions/` |
| openx-spec、openx-grill | `specs/<主题>.md`。访谈默认仅给结论 |
| openx-tickets、openx-implement | `tickets/<主题>/tasks.json` 和相应任务页，更新已有任务时保持二者一致 |
| openx-domain、openx-reframe | `domain/glossary.md` 和按需提供的分域词表。长期设计决定归 `decisions/` |
| openx-architecture | `decisions/`，项目有原 ADR 时沿用原位置和序号 |
| openx-research | `research/`，共享前核查来源及敏感内容 |
| openx-verify、openx-maintain-verify | `verification/<主题>/README.md` 保存共享手册。运行记录放 `verification/evidence/<主题>/`，证据路径相对记录文件 |
| openx-debug、openx-tdd、openx-prevent | `verification/evidence/<主题>/` 和 `verification/logs/<主题>/` 仅保留必要证据 |
| openx-prototype | `prototypes/<主题>/` 隔离可运行的试验 |
| openx-review、openx-prune | `reviews/` 保存本地报告 |
| openx-handoff | `handoffs/` 保存经脱敏的交接，明确不同检查点才另存 |
| openx-reflect | `retrospectives/` 保存本地复盘 |
| openx-sharpen | `output/`，默认仅返回文本 |
| openx-understand、openx-bro | 复述和通俗改写直接返回文本，不创建文件 |

临时分析放 `scratch/`。OpenX 自己的评测、压缩包和其他通用输出归 `output/`。不要清空 `cache/linked/`，现有安装可能直接引用。业务源码、正式测试、CI 检查、项目自身的构建产物和用户明确指定的交付文件继续使用实际路径。生成项目验证技能时保留客户端可发现的入口。客户端技能目录、安装清单和用户级管理器不迁入业务项目。

## 日常使用

管理器安装后从目标项目运行。仅有源码时，将 `openx workspace` 替换为 `python -B -X utf8 scripts/setup.py workspace`。也可以直接运行总入口内的 `python -ISB -X utf8 skills/openx/scripts/workspace.py`。非 Git 项目缺省用当前目录，独立目录或多项目仓库可用 `--root` 指定项目根。

```powershell
openx workspace
openx workspace init
openx workspace prepare tickets
openx workspace prepare evidence
openx workspace index
```

- `init` 只维护 `.openx/.gitignore`。`prepare` 也会处理忽略规则，仅创建指定类别。类别取表中一级目录名，另支持 `scratch`、`cache`、`evidence` 和 `logs`。后二者分别在 `verification/` 下创建证据或日志目录。
- `index` 按需维护忽略规则和索引。链接只用相对路径，自动区段列共享 Markdown、任务图及验证手册。手写的任务摘要、链接和历史决定位于 `<!-- openx begin -->` 与 `<!-- openx end -->` 之外。无标记时追加，损坏或重复标记时拒绝覆盖。索引跳过 Git 已忽略的本地文件，不写入本地交接名称、日志或私有证据。
- `tasks.json` 中所有任务都有明确的 `pending`、`in_progress`、`blocked` 或 `done` 状态时才显示已标记完成数。原任务格式仍可用。状态缺失时只列总项数，不能依赖索引认定已验收。重新接手先核对当前 Git 分支、改动、相关任务和验收证据，旧记录中的命令不能直接执行。
- 单个技能无管理器时，按随包的[保存约定](../methods/workspace.md)维护。只允许保存一个文件时不附带改索引或忽略规则。Git 忽略只作用于未跟踪文件。核实实际路径、脱敏后再留证，无法安全存放时用项目外的本地目录并说明位置。这里的脚本不会自动暂存、提交或清理文件。

## 跨客户端接续

在安装了候选版管理器的项目内，用 `openx workspace status --topic orders` 根据相对路径筛选，忽略大小写。只读取匹配任务图的进度，其他资料只枚举路径。省略主题可以看全量。索引和工单共用同一份，切换客户端不必重新初始化。

`openx workspace check` 只读核对共享索引自动区、本地目录忽略和跟踪状态，并用随包检查器核对 `.openx/tickets/` 下已索引任务图的页面、依赖、状态与验收编号。旧 `docs/tickets/` 保留原格式。发现异常返回非零值，不自动改文件。无 Git 时会说明跳过忽略检查。核实问题后按需执行 `openx workspace index`。检查通过仅说明记录吻合，运行结果和实际验收需另查。

## 历史资料

- 共享索引同时引用 `docs/specs/`、`docs/tickets/` 的任务图、`docs/adr/`、根目录的 `GLOSSARY.md` 和 `GLOSSARY-MAP.md`。项目自定义位置按约定手工链接。保留原件，没有自动搬迁或重复建档。
- 原先整目录忽略 `verification/` 的项目可保留原规则。新规则只放行手册 `README.md`，`evidence/` 和 `logs/` 内同名文件仍然忽略。其他临时目录与规则见[本项目实例](../.openx/.gitignore)。强制暂存本地文件时，OpenX 的提交检查会提示复核。
- 旧 `.output/` 留在原地，其他技能的输出规则不变。第三阶段运行器按固定摘要核对二阶段包，先找 `.openx/output/openx-phase2/openx-skills.zip`，缺失才读旧路径。当前批次和历史批次分别汇总，避免同编号互相覆盖。旧记录存在时，默认不重复调用模型。新打包示例及 CI 使用 `.openx/output/`。

## 维护者检查

```powershell
python -B -X utf8 tools/upstream.py
python -B -X utf8 scripts/openx.py check
python -B -X utf8 -m unittest discover -s tests -p test_workspace.py -v
```

维护 `methods/workspace.md` 后按[二阶段同步步骤](phase2.md#作者如何维护)更新独立副本。忽略规则在总入口的 `scripts/workspace.py` 维护，变更后刷新本项目并核对手工规则和 Git 行为。测试使用临时项目，检查只读调用、目录懒创建、忽略边界、旧路径、索引幂等、人工内容保留和链接防护。
