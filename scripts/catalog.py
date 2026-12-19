"""中文入口、资源和生成内容的校验。"""
from collections import Counter
import json
from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "skills"
GROUPS = {"main": "总入口", "design": "需求设计", "implementation": "计划实施", "review": "复盘审核"}
TRIGGERS = {"manual": "仅点名", "intent": "明确意图", "context": "点名或总入口内按需处理"}


def allow_implicit(fields):
    """均衡模式只让明确的专项意图参与客户端自动选择。"""
    return fields["metadata"]["trigger"] == "intent"


def require(condition, file, message):
    if not condition:
        raise ValueError(f"{file} · {message}")


def chinese(file, key, text, min_count=8):
    require(isinstance(text, str) and len(re.findall("[一-鿿]", text)) >= min_count
            and not re.search(r"TODO|TBD|待填写|占位符|模板描述|…$|\.\.\.$", text, re.I),
            file, f"{key} 缺少有效中文或仍有占位内容")


def read_skill(folder):
    path = folder / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    match = re.fullmatch(r"---\n(.*?)\n---\n(.*)", text, re.S)
    require(match, path, "缺少 YAML 元数据")
    fields = yaml.safe_load(match[1])
    require(isinstance(fields, dict) and fields.get("name") == folder.name
            and re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", folder.name)
            and len(folder.name) <= 64, path, "名称与目录不符")
    chinese(path, "description", fields.get("description"))
    require(len(fields["description"]) <= 1024, path, "描述过长")
    chinese(path, "正文", match[2])
    for ref in re.findall(r"\]\(([^)]+)\)", match[2]):
        if not ref.startswith(("https://", "#")):
            target = (folder / ref).resolve()
            require(target.is_relative_to(folder.resolve()) and target.is_file(), path, f"无效引用 {ref}")
    for script in re.findall(r"<本技能目录>/(scripts/[\w.-]+\.py)", match[2]):
        require((folder / script).is_file(), path, f"缺少辅助脚本 {script}")
    return fields


def interface(fields):
    name = fields["name"]
    meta = fields["metadata"]
    return {"interface": {
        "display_name": name,
        "short_description": fields["description"],
        "default_prompt": f"使用 ${name} 帮我完成{meta['title']}，请用中文说明结果。"
    }, "policy": {"allow_implicit_invocation": allow_implicit(fields)}}


def check_skill(folder, distributed=False):
    fields = read_skill(folder)
    path = folder / "agents/openai.yaml"
    if not folder.name.startswith("openx") and not path.exists():
        return fields
    ui = yaml.safe_load(path.read_text(encoding="utf-8"))
    require(isinstance(ui, dict) and isinstance(ui.get("interface"), dict), path, "界面配置格式错误")
    if folder.name.startswith("openx"):
        require(ui["interface"].get("display_name") == fields["name"], path, "display_name 必须与技能名一致")
    else:
        chinese(path, "display_name", ui["interface"].get("display_name"), 2)
    for key, count in (("short_description", 8), ("default_prompt", 6)):
        chinese(path, key, ui["interface"].get(key), count)
    require(25 <= len(ui["interface"]["short_description"]) <= 64, path, "short_description 需要 25～64 字符")
    if folder.name.startswith("openx"):
        require(ui == interface(fields), path, "展示或调用策略过期，请运行 sync")
        if distributed:
            manual = not allow_implicit(fields)
            require(fields.get("disable-model-invocation", False) is manual, folder, "手动触发策略错误")
    return fields


def catalog(source=SOURCE, sync=False):
    items = {}
    for path in sorted(source.glob("*/SKILL.md")):
        fields = read_skill(path.parent)
        name, meta = fields["name"], fields["metadata"]
        require(name == "openx" or name.startswith("openx-"), path, "入口前缀错误")
        require(meta["group"] in GROUPS and meta["trigger"] in TRIGGERS, path, "分组或触发条件无效")
        chinese(path, "title", meta["title"], 2)
        items[name] = fields
    counts = Counter(f["metadata"]["group"] for f in items.values())
    require(counts == dict(main=1, design=6, implementation=4, review=5)
            and items["openx"]["metadata"]["group"] == "main", source, "请检查 1+6+4+5 个入口")
    lines = ["<!-- catalog -->", "| 技能 | 分组 | 使用条件 | 适用请求 |", "| --- | --- | --- | --- |"]
    for group, title in GROUPS.items():
        for name, f in items.items():
            meta = f["metadata"]
            if group == meta["group"] and group != "main":
                lines.append(f"| {name} | {title} | {TRIGGERS[meta['trigger']]} | {f['description']} |")
    lines.append("<!-- /catalog -->")
    home = source / "openx/references/catalog.md"
    old = home.read_text(encoding="utf-8")
    new, count = re.subn("<!-- catalog -->.*?<!-- /catalog -->", lambda _: "\n".join(lines), old, flags=re.S)
    require(count == 1, home, "需要一对目录标记")
    if sync:
        home.write_text(new, encoding="utf-8")
        for name, fields in items.items():
            path = source / name / "agents/openai.yaml"
            path.parent.mkdir(exist_ok=True)
            ui = interface(fields)
            rows = [f"{section}:\n" + "".join(
                f"  {field}: {json.dumps(value, ensure_ascii=False)}\n" for field, value in values.items()
            ) for section, values in ui.items()]
            path.write_text("".join(rows), encoding="utf-8")
    require(sync or new == old, home, "目录过期，请运行 sync")
    for name in items:
        check_skill(source / name)
    return items
