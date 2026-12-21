# OpenX Skills

用中文梳理需求、开发验证和复盘。OpenX 有一个总入口、21 个独立技能。既可以让 OpenX 选步骤，也可以只点名一个技能办一件事。

## 1.3.0 更新

保留原 16 个名字，新增业务梳理、调研、原型、计划执行、验证维护和防止重复犯错 6 个技能。macOS 更新优先用系统 curl 验证并下载。**从 v1.2.3 或更早的 GitHub 安装升级，请先用一次[新版更新命令](#从旧版升级)。**

[改动与验证场景](docs/phase2.md)列出各入口的具体做法与验收条件。[第三阶段实测](docs/phase3.md)记录两个上游、旧版和开发版在同一批任务中的表现。[第五、六阶段验收](docs/phase6.md)记录五个技能的改进、跨客户端接续和候选包限制。在本仓库试用源码时，可以先安装到隔离目录。

```powershell
python -B -X utf8 scripts/setup.py --github --local --home .openx/output/demo-home --client codex --no-hook
python -B -X utf8 scripts/setup.py --github doctor --home .openx/output/demo-home
```

## 项目工作目录

OpenX 默认把项目资料放在目标项目根的 `.openx/`。普通聊天、只读检查和单纯的状态查询不建目录。明确指定的文件、已有项目约定和同主题记录优先。需要恢复工作时，先看 [本项目索引](.openx/README.md)，再核对实际分支、工单和证据。

| 用途 | 安装 1.3.0 管理器后 | 源码目录下直接运行 |
| --- | --- | --- |
| 只读查看 | `openx workspace` | `python -B -X utf8 scripts/setup.py workspace` |
| 按相对路径筛选主题 | `openx workspace status --topic orders` | `python -B -X utf8 scripts/setup.py workspace status --topic orders` |
| 只读核对索引、工单与本地保护 | `openx workspace check` | `python -B -X utf8 scripts/setup.py workspace check` |
| 准备本地忽略规则 | `openx workspace init` | `python -B -X utf8 scripts/setup.py workspace init` |
| 只建所需的规格目录 | `openx workspace prepare specs` | `python -B -X utf8 scripts/setup.py workspace prepare specs` |
| 刷新共享索引 | `openx workspace index` | `python -B -X utf8 scripts/setup.py workspace index` |

换客户端时先筛出相关主题，核对当前分支和验收证据。`check` 报索引过期时先确认原始工单，再用 `index` 更新。筛选只影响显示，不会裁剪保存的索引。

在 Git 仓库子目录中运行会定位到仓库根。可追加 `--root 项目路径` 指定目标。目录分工、手工维护方式和旧项目兼容见[第四阶段说明](docs/phase4.md)。仅安装某个独立技能也可使用随包保存约定，无需安装全局命令。

## 一键安装

### 从旧版升级

通过 GitHub 安装且已有 `openx` 命令的用户，从 v1.2.3 或更早版本升级时，先用 1.3.0 管理器更新已登记的客户端。旧更新器只接受 16 项，直接运行旧的 `openx update` 无法完成这次升级。

```sh
npx -y "github:OpenX123/openx-skill#v1.3.0" update --channel stable
openx doctor
```

全套安装应显示每个目标目录已校验 22/22。已有按需安装保留原选择。重开客户端会话后即可使用新技能，以后正常运行 `openx update`。使用源码链接或手动复制的用户请沿用[原安装方式](#安装和维护)。

### 用 npx 从 GitHub 安装

Windows、macOS 和 Linux 使用同一条命令。首次安装需要 Node.js 20+（含 npx）、Git 和 Python 3.11+。只需能访问公开的 GitHub 仓库，无需手动克隆、登录 npm 或安装全局 npm 包。缺少 PyYAML 时会通过 pip 安装到用户独立目录。

```sh
npx -y github:OpenX123/openx-skill
```

安装器会根据已检测到的客户端安装对应版本的中文技能，并在 Git 可用时尝试启用全局推送检查。Windows PowerShell 禁止运行脚本时将 `npx` 换成 `npx.cmd`。只安装技能和管理器可加 `--no-hook`。要明确指定客户端，加 `--client codex --client cursor --client claude`。

**重新打开终端**，运行 `openx doctor` 核对版本和目录。再开一个客户端会话，从技能菜单选择 `openx`。平时在任意目录运行以下命令，不需要保留源码或 npx 缓存。

| 用途 | 命令 |
| --- | --- |
| 检查环境、渠道、安装版本和技能完整性 | `openx doctor` |
| 按已保存的渠道更新 | `openx update` |
| 切换到最新 GitHub 正式版（默认） | `openx update --channel stable` |
| 跟踪 GitHub 的 main 分支 | `openx update --channel latest` |
| 启用每天当地时间 10:00 更新 | `openx schedule` |
| 取消定时更新 | `openx unschedule` |
| 卸载 GitHub 管理的副本和配套工具 | `openx uninstall` |

- **版本选择**。首次安装可加 `--channel latest`。入口来自 GitHub 主分支，`stable` 使用最新正式 Release，`latest` 按本次解析到的 main 提交下载。所有客户端共用一个渠道，切换成功后才记录。定时更新默认关闭，启用后沿用同一渠道。只为信任的上游启用自动更新。
- **正式版校验**。从 v1.2.2 起，安装器根据本地文件生成清单，与 GitHub 发布的 `openx-runtime.json` 的 SHA-256 对照。版本和全部文件匹配时直接复用，其他情况下载 `openx-installer.zip` 并校验 ZIP 的 SHA-256。首次安装或重装遇到网络错误时，会尝试从 GitHub 正式版下载清单直接比对。无法核验就停止。手动和定时更新遇到网络错误会保留原安装并报错。
- **命令位置**。安装器使用当前用户的 `~/.local/bin/openx`（Windows 为 `openx.cmd`）及 `~/.config/openx/cli/`。必要时将命令目录添加到 Windows 用户 PATH 或当前 shell 的启动文件。新终端找不到命令时可用 `~/.local/bin/openx doctor`，Windows PowerShell 用 `& "$HOME/.local/bin/openx.cmd" doctor`。定时任务直接调用本地 Python，不依赖 Node、npx 或打开的终端。
- **卸载**。卸载最后一组受管技能时移除全局命令、管理器以及本安装器创建的 PATH 项、定时任务和推送钩子。独立安装的推送钩子会保留。修改过的副本和启动命令不会被强制覆盖。
- **隔离验证**。首次安装可加 `--home <临时目录>`。通过该目录下的 `.local/bin/openx` 或 `openx.cmd` 测试，安装和 Git 配置均保留在临时目录内。这种模式不改系统 PATH，不注册或删除系统定时任务。

### macOS 更新时的证书校验

旧版每次提示“Python 证书校验失败，改用 macOS 系统 curl 验证并下载”，随后显示“已是最新版本”，说明系统下载已成功。1.3.0 的 GitHub 安装器、手动更新和定时更新在 macOS 上优先使用 `/usr/bin/curl`，只在该程序缺失时改用 Python。若系统校验失败，仍会报告错误并停止该次下载。

已通过 GitHub 安装旧版的用户，可在新安装包的解压目录执行 `python3 -B -X utf8 scripts/setup.py --github update --local`，再运行 `openx doctor` 核对版本。请使用原安装时的 Python。若本地试用版高于当前正式版，`stable` 渠道更新会保留试用版，待相同或更新版本正式发布后再正常更新。

如果系统工具也无法验证，请核对系统时间、网络代理和钥匙串里的可信根证书。python.org 安装的 Python 可运行对应版本目录中的 `Install Certificates.command`。如错误发生在 pip 安装 PyYAML 时，请先解决该 Python 环境的依赖下载问题。不要关闭证书校验。

### 从开发链接迁移

如已启用旧版定时任务，先用原入口取消。运行上面的一键安装命令，检测到已登记的 OpenX 开发链接时，终端会列出目录和数量。输入 `1` 迁移到独立副本，输入 `2` 或直接回车保留开发模式，输入 `3` 取消。保留和取消都会结束本次安装。迁移后源码仍留在原处，修改源码不再直接改变客户端的技能。

非交互环境默认停止，`npx -y` 仅确认运行安装器。已决定迁移时，可直接运行下面的命令。

```sh
npx -y github:OpenX123/openx-skill --migrate-links
```

安装器检查登记记录、链接目标、适配缓存和源码内容。与安装包不一致时会保留原状，请先检查本地改动和版本差异。第三方同名技能请用原工具管理。替换前，原登记文件会备份到 `~/.config/openx/migration-*/`，安装失败会尝试恢复原链接。备份只包含登记信息，不包含开发源码。成功后可用 `openx doctor` 核对。

### 从 ZIP 或 Git 安装

首次使用，下载并解压[跨平台安装包](https://github.com/OpenX123/openx-skill/releases/latest/download/openx-installer.zip)，进入含 `install.ps1` 和 `install.sh` 的目录。只想手动挑选技能，可以下载[独立技能包](https://github.com/OpenX123/openx-skill/releases/latest/download/openx-skills.zip)。[发布页](https://github.com/OpenX123/openx-skill/releases/latest)提供版本说明和 SHA-256 校验文件。

开发技能或需要本地源码时，可以克隆仓库。

```sh
git clone https://github.com/OpenX123/openx-skill.git
cd openx-skill
```

每台电脑只需给当前用户安装一次。建议使用 Python 3.11 或更新版本和 Git 2.54 或更新版本。安装器会寻找可用的 Python，无法找到时给出提示，不替换系统解释器。默认安装会尝试启用全局 Git 推送前检查，只安装技能时加 `--no-hook`。

| 操作 | Windows PowerShell | macOS / Linux |
| --- | --- | --- |
| 安装或重新校验并安装 | `.\install.ps1` | `bash install.sh` |
| 只读诊断 | `.\install.ps1 doctor` | `bash install.sh doctor` |
| 从上游更新 | `.\install.ps1 update` | `bash install.sh update` |
| 只同步本地包 | `.\install.ps1 update --local` | `bash install.sh update --local` |
| 启用定时更新 | `.\install.ps1 schedule` | `bash install.sh schedule` |
| 取消定时更新 | `.\install.ps1 unschedule` | `bash install.sh unschedule` |

当系统禁止运行 PowerShell 脚本时，也可以使用 `py -3 -B -X utf8 scripts/setup.py` 加同样的参数。macOS 和 Linux 可使用 `python3 -B -X utf8 scripts/setup.py`。以下说明中的 `python` 指相同的 Python 3.11+ 解释器。

- **客户端与安装位置**。按已登记目录、客户端命令或用户目录选择目标。Codex 和 Cursor 共享 `~/.agents/skills`，Claude Code 使用 `~/.claude/skills`。没有任何线索时准备两个目录。可显式传 `--client codex --client cursor --client claude` 或选择其中一项。检测到目录只说明可以放置技能，客户端发现和对话调用需在新会话确认。
- **依赖和权限**。缺少 PyYAML 6.x 时，安装器通过当前 Python 的 pip 将二进制包安装到 `~/.config/openx/deps/` 下的独立目录。离线电脑可提前准备依赖。诊断不写入配置，不安装依赖。没有 Git 时仍能安装技能。只需安装技能可用 `--no-hook`。
- **已有文件保护**。新安装默认使用独立副本，解压目录可以移动。已有安装保留原方式。固定开发目录可指定 `--mode link`。同名文件、被改过的副本或钩子会被保留。传 `--home 绝对路径` 可在临时用户目录隔离测试技能、依赖和 Git 配置。

## 统一更新

使用 GitHub 直装的电脑按[上表](#用-npx-从-github-安装)运行 `openx update`。下文的跟踪分支和快进规则适用于 Git 克隆。

每台电脑克隆同一可信仓库并跟踪同一发布分支。首次安装后，`update` 检查源码工作区，获取跟踪分支，只接受快进，重新运行新版本的管理脚本，按下文的全套或按需规则更新技能和已启用的全局钩子。未提交、分叉、领先和网络错误会中止远端更新。Git 快进和客户端部署分两步进行，部署失败会回滚这一批客户端变更，保留已快进的源码供检查。ZIP 和无跟踪分支的目录只从当前本地文件更新。使用 ZIP 时，在新版解压目录执行 `update --local` 即可。

定时更新需显式启用，要求已有安装和跟踪分支。只为信任的仓库启用，因为快进后会执行更新的脚本。每天当地时间 10:00 由 Windows 任务计划程序、macOS 用户 LaunchAgent 或 Linux 的 systemd 用户定时器运行。定时任务需有非交互式读取上游的权限。移动仓库、切换解释器或卸载前，先用原目录的入口取消定时更新。没有用户定时器的环境可以手动运行 `update`。推送检查和日常问答都不会触发联网更新。

## 快速上手

在 Codex 中输入 `$openx`，在 Claude Code 中输入 `/openx`。其他客户端用实际技能选择器点名。比如在新项目里试试下面几句。

```text
$openx 我想让用户能导出筛选后的订单，先梳理需求，给我验收标准
$openx-grill 针对导出范围深入追问，已定的条件不用再问
$openx 先整理规格，再拆成可以逐个验收的任务
$openx 按刚才的方案开始实现，做完实际验证并审核改动
$openx-handoff 保存工作进度，给下一次会话接手
$openx-bro 刚才到底改好了什么，还有哪些没验证
```

| 需求设计 | 计划实施 | 复盘审核 |
| --- | --- | --- |
| [需求复述](skills/openx-understand/SKILL.md) | [验证机制](skills/openx-verify/SKILL.md) | [代码审核](skills/openx-review/SKILL.md) |
| [深度追问](skills/openx-grill/SKILL.md) | [测试驱动](skills/openx-tdd/SKILL.md) | [故障排查](skills/openx-debug/SKILL.md) |
| [术语提炼](skills/openx-reframe/SKILL.md) | [工作交接](skills/openx-handoff/SKILL.md) | [工作复盘](skills/openx-reflect/SKILL.md) |
| [需求深化](skills/openx-sharpen/SKILL.md) | [说人话](skills/openx-bro/SKILL.md) | [规则精简](skills/openx-prune/SKILL.md) |
| [规格编写](skills/openx-spec/SKILL.md) | [任务实施](skills/openx-implement/SKILL.md) | [架构改进](skills/openx-architecture/SKILL.md) |
| [任务拆解](skills/openx-tickets/SKILL.md) | [验证地图维护](skills/openx-maintain-verify/SKILL.md) | [重复错误治理](skills/openx-prevent/SKILL.md) |
| [领域建模](skills/openx-domain/SKILL.md) | | |
| [一手资料调研](skills/openx-research/SKILL.md) | | |
| [原型实验](skills/openx-prototype/SKILL.md) | | |

## 均衡模式

默认让日常工作直接完成。查分支、复制文件、改错字、看报错、解释 TDD 或定位规格文件，不需要启用 OpenX。即使主动点名总入口做小事，也只做相关操作和检查，避免生成文档、发起访谈和派生子 Agent。

| 客户端选择方式 | 入口 | 什么时候用 |
| --- | --- | --- |
| 仅点名 | `openx` | 明确希望协调多个步骤。只问方案时停在方案和验收条件 |
| 仅点名 | `understand`、`reframe`、`sharpen`、`tdd`、`verify`、`debug`、`prune`、`architecture`、`domain`、`research`、`prototype`、`implement`、`maintain-verify`、`prevent` | 加上 `openx-` 前缀单独调用。总入口在需要时也能直接完成相应的方法，不依赖嵌套调用 |
| 明确意图可自动选择 | `grill`、`spec`、`tickets`、`handoff`、`bro`、`review`、`reflect` | 直接要求深入追问、写规格、拆工单、交接、通俗重述、代码审核、Git 提交或推送前检查、工作复盘 |

[总入口](skills/openx/SKILL.md)按用户要的结果决定何时停止。单项技能完成即停，不自动进入下一阶段。高风险的一行修改只增加针对性的检查。跨模块工作需要协调时才按需加载[复杂任务方法](skills/openx/references/workflow.md)。有授权、明确独立产出、可分离的写入范围且并行或独立复核有实际收益时才考虑多个 Agent。

自动选择受宿主和模型影响，不能保证每句自然语言都命中。只想做某件事建议点名。这里的开关只约束 OpenX，自带工具或其他已安装技能有各自的策略。全套 22 个入口仍在菜单里，不能用自动候选数推算实际词元消耗。

## Git 提交与推送前的轻量检查

[代码审核](skills/openx-review/SKILL.md)借鉴 Ponytail 的做法，只保留完成目标必需的改动。提交前由 Agent 核对暂存范围，推送时由 Git 直接运行[检查脚本](skills/openx-review/scripts/prepush.py)。钩子不启动模型、不联网、不跑测试套件。每个不同的分支更新范围通常只调用两次 Git，通过时静默。

**一键安装默认包含全局检查**。以下命令用于单独维护钩子。示例使用共享安装，直接使用源码时在本项目根目录把第一行改为 `$check = "skills/openx-review/scripts/prepush.py"`。

```powershell
$check = "$HOME/.agents/skills/openx-review/scripts/prepush.py"
python -ISB -X utf8 $check --install-global

# 当前仓库的生效情况。第二条仅适用于支持具名钩子的 Git
python -ISB -X utf8 $check --check-global
git hook list --show-scope pre-push

# 可选的手动检查。把两个示例路径换成本次任务涉及的文件或目录
python -ISB -X utf8 $check --staged --only src/orders.py tests/test_orders.py
python -ISB -X utf8 $check                 # 本地上游至 HEAD
python -ISB -X utf8 $check --base origin/main  # 指定比较起点
```

- **Git 2.54 及以上**。优先使用[具名钩子](https://git-scm.com/docs/git-hook/2.54.0)，注册 `hook.openx-prepush.command` 和 `hook.openx-prepush.event`，保留 Git LFS、项目钩子及自定义 `core.hooksPath`。使用其他 Git 实现或独立用户配置的客户端需单独核实。
- **旧版 Git**。在 Git 2.39.5 验证了兼容转发。没有自定义钩子目录时，会设置当前用户的 `core.hooksPath`，将常用事件转发给仓库原有的 Git 钩子。仅推送时运行 Python，检查通过后再向原推送钩子传递参数和完整输入。旧版依赖 POSIX Shell 和 `mktemp`，未覆盖特殊服务端钩子或任意自定义事件。已有自定义目录时安装器拒绝覆盖，可用 `--no-hook` 安装技能。仓库局部设置会优先于用户级目录，应在目标仓库执行 `--check-global` 确认。在 Git 升级后可先卸载兼容转发，再安装具名钩子。
- **更新和卸载**。运行副本位于 `~/.config/openx/git/prepush.py`，独立于工作区及技能链接。更新检查脚本后再运行一次 `--install-global`，无需进入各个项目。卸载用 `python -ISB -X utf8 $check --uninstall-global`。已修改的副本或同名配置会保留并报错。使用原 Python 解释器执行维护命令。
- **仅本仓库**。未启用全局检查时，仍可在仓库内使用 `--install`。迁移时用原路径和解释器执行 `--uninstall`，只删除本工具创建且内容未变的仓库钩子，避免重复执行。
- **提交前**。按需求列出路径后传给 `--only`，包含必要测试和配置。暂存清单之外的本地文件不会参与检查。混在同一文件中的无关代码需由 Agent 看差异块判断。脚本不会暂存、删除、修复、提交或推送。
- **推送前**。按 Git 传入的远端旧提交到本地新提交检查历史，包含中途加入又删除的文件。新分支排除本地已知的该远端历史，跟踪引用过期时范围可能不准确。跳过标签和删除分支。手动检查使用本地引用，需确保基准正确。
- **阻止和提醒**。冲突标记、未解决冲突、疑似本地凭据文件名及显式限定范围外的路径返回 1。构建产物、临时文件、草稿标题、纯文件模式变更和空白问题只提醒。项目自己的提交规范优先，不强制统一前缀。无法执行或 Git 命令超时返回 2，钩子会停止这次推送。脚本不扫描凭据内容，文件名判断可能误报。
- **耗时上限**。Git 子进程共用约 2 秒预算。每个范围最多取最近 50 个提交，超过 50 个提交或 500 次文件变更会提示并跳过逐行检查。显式限定路径时，提交范围不完整也会阻止。重命名按删除和新增检查。通过仅说明已检查部分未发现阻止项。

## 安装和维护

在仓库根目录使用 Python 3.11 或更高版本及 PyYAML。技能正文和附带的小工具不需要 PyYAML。建议开发机用链接，独立分发用副本。

```powershell
python -m pip install -r requirements.txt
python scripts/openx.py check
python scripts/openx.py list

# 安装到当前用户，使用共享链接
python scripts/openx.py install --all --client codex --client claude --client cursor

# 查看或更新登记在这两个目标目录的技能
python scripts/openx.py status --client codex --client claude
python scripts/openx.py update --client codex --client claude

# 独立安装一项或一个分组到指定技能父目录，以下是可选示例
python scripts/openx.py install openx-grill --target .openx/output/demo/skills --mode copy
python scripts/openx.py install --group design --target .openx/output/demo/skills --mode copy

# 仅移除已登记的 OpenX 项，保留源码
python scripts/openx.py remove --all --client codex --client claude
```

分组名为 `main`、`design`、`implementation`、`review`。安装与移除需要指明技能名、分组或 `--all`。用 `--home <目录>` 在项目或隔离环境中安装。避免在用户级和项目级重复安装。安装后用新会话检查列表和调用。

- [Codex](https://developers.openai.com/codex/skills/) 与 [Cursor 的技能文档](https://cursor.com/docs/context/skills)均列出 `.agents/skills`。本项目将 `codex`、`cursor`、`agents` 映射到该共同目录，选择其一就会影响共用它的客户端。若目标版本只读 `.cursor/skills`，使用 `--target` 指向其专用目录并避免重复安装。
- [Claude Code](https://code.claude.com/docs/en/skills) 使用 `.claude/skills`。分发时为 15 个仅点名入口补充 `disable-model-invocation: true`。Codex 的界面与选择策略由各入口的 `agents/openai.yaml` 给出。请使用安装工具或分发包，直接复制开发目录会缺少部分客户端的开关。
- 每个目标的 `.openx-install.json` 登记副本摘要或链接归属。遇到未登记的同名项、修改过的副本、替换过的链接时会停止。全套安装跟随发布清单补齐新增项。按名称、分组安装或单项移除后仅更新已登记项。未记录选择的旧安装只有在归属一致、模式相同、精确匹配旧 16 项时才视作全套。切换链接与副本用 `install --mode`。更新从当前本地源码读取，不自动访问网络。
- 链接模式在 Windows 上使用目录联接，其他系统使用符号链接。7 个自动候选直接共享源码，15 个仅点名入口链接到 `.openx/cache/linked/` 下按内容生成的版本。保留仓库和该目录，修改后执行 `sync` 和 `update`，再开新会话。移动仓库或清理之前先移除链接，或切换成副本。

## 开发与验收

每个入口的 `SKILL.md` 维护中文描述、分组、触发类型及正文。菜单显示名与英文技能名一致，例如 `openx-debug`，说明和默认提示使用中文。修改后运行以下命令，生成总入口索引和展示配置，再执行检查。生成的资源随技能分发，无需安装上游项目。

```powershell
python -B -X utf8 tools/upstream.py --sync
python scripts/openx.py sync
python -B -X utf8 tools/upstream.py
python scripts/openx.py check
python -B -X utf8 -m unittest discover -s tests -v
python scripts/openx.py pack .openx/output/openx-skills.zip
python scripts/openx.py pack --installer .openx/output/openx-installer.zip
```

以上命令生成的两个压缩包都在根目录附带 `LICENSE`。带安装器的包包含技能源码、客户端映射和安装工具，使用上面的一键安装命令。独立技能包将已适配客户端的技能放在 `skills/` 下。解压后将需要的技能子目录放入目标客户端的技能父目录，保留同名项并先检查归属。手动解压不会登记到安装器，后续需自行管理。打包命令拒绝覆盖同名压缩包。

仓库的 [GitHub Actions 工作流](.github/workflows/test.yml) 在推送、拉取请求和手动运行时，分别在 Windows、macOS、Linux 上执行目录校验、回归测试和两种打包检查。测试使用临时用户和本地裸仓库，避免影响开发机的 Git 配置。安装了 Node.js 和 npm 时，回归测试还会通过 `npm pack` 构建真实的 tar 包，并用离线 npx 验证升级、卸载和本地修改保护。

### GitHub 正式版

维护者先更新 `package.json` 的版本号，提交并确认三平台测试通过。推送匹配版本号的 `v主版本.次版本.修订号` 标签后，[发布工作流](.github/workflows/publish.yml) 重新执行三平台测试，核对标签与版本，生成两个 ZIP 和 `SHA256SUMS.txt` 并创建 GitHub Release。普通分支推送不会创建正式版。项目设为 npm 私有包以防误发布，`package.json` 仅用于 GitHub 直装和本地打包。

另有可选的[真实会话抽测](tests/live_triggers.py)，需要已登录的客户端，会消耗模型额度。它使用独立临时仓库，通过客户端事件检查技能选择、工具使用、耗时、输出词元和文件结果。`copy` 和 `typo` 会在临时仓库做有限的复制或编辑。自然语言专项未观测到预期技能、发生意外行为或测试受阻均返回非零退出码。点名加载可能没有独立的工具事件，要结合响应核对。

```powershell
python -B -X utf8 tests/live_triggers.py claude concept locate graph status progress typo copy bro grill review
python -B -X utf8 tests/live_triggers.py codex concept small manual risk workflow
```

使用 `python scripts/openx.py check <技能目录>` 检查生成的项目验证技能。任务依赖检查、工作区指纹、验证技能生成分别附在对应技能目录下。正式成果优先依照项目现有规则保存。当前路径见[工作目录](docs/phase4.md)。初始设计与历史验收记录见[产品设计](.openx/specs/openx-skills-v1.md)及[实测报告](docs/acceptance.md)。

## 参考来源

第二阶段在 [methods](methods) 维护共享中文方法，[固定来源与差异](upstream/sources.json)记录 Git 对象、适配理由和验收编号。每个入口携带所需材料与完整上游许可，核对[使用说明](docs/phase2.md)后再同步。两份上游检出仅供本地查阅，均保留独立的 Git 仓库。主仓库已忽略整个 `references/` 目录和本地笔记 `参考.md`，请勿强制添加或作为子模块提交。设计借鉴见[产品设计](.openx/specs/openx-skills-v1.md)。

| 上游 | 本地查阅目录 |
| --- | --- |
| [Cursor pstack](https://github.com/cursor/plugins/tree/main/pstack/skills) | `references/cursor-plugins/pstack/skills/` |
| [Matt Pocock Skills](https://github.com/mattpocock/skills) | `references/mattpocock-skills/skills/` |

## 定期检查更新

每周检查一次两个上游，在采用或改写 Skill 前再检查一次。在项目根目录运行以下 PowerShell 命令。检查只刷新远端分支信息，不改动本地工作区。

```powershell
git -C references/cursor-plugins fetch origin
if ($LASTEXITCODE -eq 0) { git -C references/cursor-plugins diff --stat HEAD origin/main -- pstack/skills }

git -C references/mattpocock-skills fetch origin
if ($LASTEXITCODE -eq 0) { git -C references/mattpocock-skills diff --stat HEAD origin/main }
```

命令成功且没有差异输出，表示对应范围内的文件没有变化。Cursor 只检查 pstack 的 Skills。发现变化后，去掉 `--stat` 查看具体差异，确认后在对应仓库运行 `git pull --ff-only`。如果用法或名称有变，同步修订参考笔记。

## 在新环境恢复参考资料

首次在项目根目录执行以下命令。Cursor 通过稀疏检出只展开指定目录，Matt Pocock 保留完整工作区。

```powershell
git clone --depth 1 --sparse https://github.com/cursor/plugins.git references/cursor-plugins
git -C references/cursor-plugins sparse-checkout set --no-cone '/pstack/skills/'
git clone --depth 1 https://github.com/mattpocock/skills.git references/mattpocock-skills
```

## 开源协议

OpenX Skills 采用 [MIT 许可证](LICENSE)。中文改编部分另附 [pstack 许可](upstream/pstack.md) 和 [Matt Pocock 许可](upstream/matt.md)。独立分发时保留入口内的 `references/NOTICE.md`。
