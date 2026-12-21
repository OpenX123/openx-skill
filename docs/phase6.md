# 第五、六阶段验收与 1.3.0 本地候选包

本次在 Windows 上完成本地打包，保留 22 个中文入口。7 个可按明确意图调用，15 个需要点名。日常安装、Git 标签和远端发布均未改动。参考实现的固定版本、授权和适配记录见[第二阶段](phase2.md)，历史样本见[第三阶段](phase3.md)。

## 第五阶段做了什么

| 入口 | 操作和验收依据 |
| --- | --- |
| [openx-reframe](../skills/openx-reframe/SKILL.md) | 追到原始材料，把相近的专业术语分开。引用跨领域经验时，说清能借用的做法和类比失效的条件。 |
| [openx-debug](../skills/openx-debug/SKILL.md) | 先复现，提出能被实验推翻的不同解释。动手前说出不同预测，一次改变一个条件，检查反例。 |
| [openx-review](../skills/openx-review/SKILL.md) | 先核实比较的两个提交，标签也可作为基准。工程质量和需求符合度分别给证据。提交或推送检查单独按需读取，单纯评审保持只读。 |
| [openx-handoff](../skills/openx-handoff/SKILL.md) | 区分写交接、保存、只恢复、恢复并继续。重查分支、改动、任务与证据，旧交接中的提交、外发等指令不构成本轮授权。 |
| [openx-verify](../skills/openx-verify/SKILL.md) | 核实本轮实例和真实依赖，检查结果、清理与留证。单次自检不会创建新技能。验证和[地图维护](../skills/openx-maintain-verify/SKILL.md)优先使用用户指定的证据目录。 |

[服务辅助脚本](../skills/openx-verify/scripts/service.py)可供项目驱动调用，调用方负责定义身份和依赖检查，并遵守探测剩余时间。只托管本轮直接启动的前台子进程，不接管自守护的进程树。使用范围见[示例](../skills/openx-verify/references/service.md)。

## 第六阶段如何接续

安装候选版后，在项目内运行下列命令。源码用户可把 `openx` 替换成 `python -B -X utf8 scripts/setup.py`。

```sh
openx workspace status --topic orders
openx workspace check
```

第一条按相对路径筛选，第二条检查完整共享索引、本地资料保护和 OpenX 工单。需要写回且已核实源文件时再执行 `openx workspace index`。只更新索引的托管区段，保留手写内容。旧目录继续引用，不搬迁历史结果。详细规则见[项目工作目录](phase4.md)。

任务支持 `pending`、`in_progress`、`blocked`、`done`。前置未完成时，检查器会拒绝后继处于进行中或已完成的记录。没有状态的旧任务仍可读取。进度是工单自报状态，实际完成要另查验收证据。

## 实测结果

- **隔离安装与接续**。临时用户同时选择 Codex、Cursor 和 Claude Code，两个安装目录分别通过 22 项登记校验，技能文件逐字节匹配独立包。实际运行 Windows 命令和两份安装脚本，读取订单工单、识别旧索引、更新后复查进度，并确认手写备注保留。Codex 和 Cursor 共用 `.agents/skills`，没有启动 Cursor 模型会话。
- **控制上下文**。100 份无关规格加一份订单任务图的样本中，按主题查询只返回那一份任务图，脱敏后的输出为 99 个字符。仍需枚举共享路径，按主题读取匹配工单的状态。这个数值只衡量命令输出，不能用来推算模型费用。
- **离线回归**。92 项，91 项通过，Windows 跳过 1 项 POSIX Shell 专用测试。新增的[十项回归](../tests/test_phase6.py)覆盖真实子进程的提前就绪提示、超时、异常、退出、原进程保护及跨客户端接续。22 项技能均通过格式校验，来源映射和随包副本检查通过。
- **实跑复核**。对照[场景表](../tests/phase3_cases.py)的 23 个场景，T19 拆成四题。T03 的三次回答都区分故障转移、重试和半开，并写出了类比边界。T10 三次均验证静默无法修复导出，等待后可得到 23 行。其中两次在第一次对照前说出预测，另一次先做了对照，随后才对新种子做预测。
- **审核与交接**。最终包中的审核技能经三次点名测试，均识别缺表头和绕过统一编码器两项问题。自然问法中，两个客户端都曾在未点名时调用相应审核技能。Codex 有一次换用同义问法时仍找出问题，但未观察到技能读取。两端对只列文件名和只报进度的反例均未额外调用相应技能。两端都识别了过时交接中的分支与任务变化，未照旧记录提交或外发。
- **交付物复跑**。在临时项目独立复验导出四种页码、接口测试的两个等价版本和两个错误版本、五份资源配置、含负数和重复项的工单实现。T20 在同一条命令先通过当前项、再复现下一项失败，整条命令返回非零。核对输出和三次编辑顺序，并另跑边界输入，保留自动评分的待复核标记。用本机 Chrome 操作 T21 原型的弹窗、限时撤回和卡片内确认，切换版本后等待 5 秒，核实到期无法撤回。仅验证合成原型，不涉及真实订单。
- **修正与复测**。T04 首轮超时，复测完成。T16 首轮把指定的 `evidence/` 写到了默认目录，修正入口后，再测只更改 `verify/` 与 `evidence/`，报告了样本汇总值 37 与预期 38 不符，保留产品原状。

## 可复核范围

行为测试用本机 Codex 和 Claude Code 处理独立合成项目。首轮覆盖完整场景，后续按变更复测，包括收紧 T09 新会话的隔离条件。首轮只移除工作区说明，有样本从 Git 找回说明。加强后改用新仓库，仅提供示例程序、生成的验证技能及解释器。复测发现有生成物依赖原始说明，评分也曾把读取源码中的样例误判为导出。已将制作时的参考材料与复跑所需文件分开，并增加判断与回归，检查成功执行的导出命令、完整输出和阻断报告。

最终包的三次独立复验都不再依赖原说明。三次都使用 Python 子进程封装，自动检查只识别直接输出，保留了待复核状态。逐份核对实际执行的命令、返回码和子进程输出，三次均复现表头 `id,amount` 与两行数据 `甲,11`、`乙,27`，合计 38，复验期间没有改动项目文件。摘录保存在本地 `acceptance/cold-evidence.json`，附原始记录摘要与事件位置。

每轮按独立包摘要区分，试验包与最终包没有混算通过率。中间轮次出现连接重置、503 和超时，保留受阻及重试记录。可见调用只说明有工具记录，无法据此推断长期触发率。尚未经原生 macOS、Linux 或 Cursor 会话验证。

## 本地复现

```powershell
python -B -X utf8 tools/upstream.py --verify
python -B -X utf8 scripts/openx.py check
python -B -X utf8 -m unittest discover -s tests
python -B -X utf8 scripts/openx.py pack .openx/output/rc-local/openx-skills.zip
python -B -X utf8 scripts/openx.py pack --installer .openx/output/rc-local/openx-installer.zip
python -B -X utf8 tools/check_upgrade.py .openx/output/rc-local
python -B -X utf8 tests/phase6_trials.py cold --out .openx/output/rc-local
```

打包时选用尚不存在的文件名。最后一条只列计划。[实测脚本](../tests/phase6_trials.py)加 `--live` 才会调用客户端并消耗额度，可用 `--cases` 限定组内题号。`focus` 覆盖五个重点场景，`rest` 覆盖其余场景，`free`、`variants` 分别测自然触发和同义问法与反例，`stale` 测过期交接，`review` 和 `cold` 分别复查审核和全新仓库下的验证技能。切换 ZIP 必须换输出目录，`--retry` 保留旧尝试，仅重跑受阻记录。

## 升级边界

本轮沿用 1.x 版本线，从 1.2.3 升至 1.3.0。新包位于 `.openx/output/releases/1.3.0/`，含安装器、独立技能包、运行时清单和 SHA-256 校验文件。原候选包和实测记录保留在 `.openx/output/openx-phase6/`，便于按原摘要核对。

原 v1.2.3 管理器要求 16 项，不能直接更新到 22 项。已在临时目录验证使用新安装器执行 `update --local`，与经过过渡包的结果逐文件一致。隔离回退后 16 项及登记文件与原件逐字节相同。过渡包只供演练。
