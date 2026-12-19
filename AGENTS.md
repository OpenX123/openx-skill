# 参考仓库维护

- 每周检查一次两个上游仓库。开始项目工作时，如果距上次成功检查已满 7 天，或无法确认上次检查时间，先执行检查。每次采用或改写参考 Skill 前，即使本周已检查，也要重新检查。
- 按 [README.md 的定期检查步骤](README.md#定期检查更新) 分别执行 `git fetch origin`，成功后比较 `HEAD` 与 `origin/main`。对 `references/cursor-plugins/` 只检查 `pstack/skills/`，对 `references/mattpocock-skills/` 检查整个仓库。获取失败时说明原因，不得将失败视为没有更新。
- 发现变化时，先查看具体差异，确认后在对应参考仓库执行 `git pull --ff-only`。如果 Skill 名称或用法发生变化，同步修订本地笔记 `参考.md`。
- `references/` 仅供本地参考，不得将其中的文件或仓库提交到主项目，也不得添加为 Git 子模块。

## Git 提交与推送

- 仅在明确需要提交或推送时检查。先核对任务范围，只暂存必要的改动，保留其他已有更改。提交前在仓库根运行 `python -ISB -X utf8 skills/openx-review/scripts/prepush.py --staged --only 本次涉及的路径`，按实际文件替换路径。
- 推送时由已启用的全局或项目级 OpenX 钩子检查一次。可用 `git hook list --show-scope pre-push` 核对。未安装时手动运行同一脚本，去掉 `--staged`，必要时用 `--base` 指明推送目标。只核实命中项，不跳过已有钩子，不自动清理或改写提交。
