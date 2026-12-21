"""把实测中文步骤整理为带功能地图的项目验证技能，不执行输入内容。"""
import argparse
import json
from pathlib import Path
import re
import shutil


def step(data, key):
    text = data[key].strip()
    if not re.search("[一-鿿]", text) or re.search(r"TODO|待填写|占位符", text, re.I):
        raise ValueError(f"{key} 必须是已实测的中文步骤")
    if re.search(r"(?i)(?:api[_-]?key|token|password|authorization)\s*[:=]\s*\S+|"
                 r"sk-[\w-]{16,}|PRIVATE KEY|https?://[^/\s]+:[^/\s]+@", text):
        raise ValueError("可能含有凭据，请先脱敏")
    return text


def valid_id(value):
    return (isinstance(value, str) and len(value) <= 57
            and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value)
            and not re.fullmatch(r"readme|con|prn|aux|nul|(?:com|lpt)[0-9]", value))


def create(data, parent):
    slug = data["slug"]
    if not isinstance(slug, str) or len(slug) > 57 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("项目短名格式无效")
    app, surface = data["app"], step(data, "surface")
    for label in (app, surface):
        if not re.fullmatch(r"[\w .+()/·-]{1,48}", label) or not label.strip():
            raise ValueError("应用名或入口名格式无效")
    name = "verify-" + slug
    desc = f"验证{app}的{surface}功能，按真实操作核对预期结果与副作用，记录证据并清理测试数据。"
    content = f"---\nname: {name}\ndescription: {json.dumps(desc, ensure_ascii=False)}\n---\n\n"
    content += f"# 验证{app}的{surface}\n\n用中文报告。先核实授权、版本和隔离数据，只清理本轮资源。\n"
    content += "复验直接使用本技能中的步骤和当前程序，不依赖编写时的说明、草稿、历史证据或对话。\n"
    content += f"\n## 启动\n\n{step(data, 'launch')}\n\n"
    content += "首次、每次新会话和异常后先做[就绪检查](doctor.md)，按[功能地图](features/README.md)选项。\n"
    content += "逐项记录预期、实际、证据位置和受阻原因。每轮清理后核对证据仍存在。\n"
    content += f"沿用明确指定的证据路径，缺省使用项目根下 .openx/verification/evidence/{slug}/。"
    content += "仅保留脱敏证据，写入前检查目标未被跟踪且已忽略。无安全位置时用项目外本地目录。\n"
    content += f"\n## 清理\n\n{step(data, 'cleanup')}\n"
    content += "出现异常、超时或断言失败也要回收本轮资源，逐项确认退出、原有实例和已存证据。\n"
    doctor = "# 就绪检查\n\n" + step(data, "ready") + "\n"
    doctor += "若需启动常驻服务，限时核实本轮实例身份与关键依赖。启动提示不能替代实测。身份不符或超时即停止并清理。\n"
    pages = {"SKILL.md": content, "doctor.md": doctor}
    features = data.get("features")
    if "features" not in data:
        features = [dict(id="main", title=surface, precondition="实例通过就绪检查", drive=data["drive"],
                         expected=data["evidence"], evidence=data["evidence"])]
    if not isinstance(features, list) or not features:
        raise ValueError("功能列表不能为空")
    lines = ["# 功能地图", ""]
    for item in features:
        ident = item["id"]
        path = f"features/{ident}.md"
        if not valid_id(ident) or path in pages:
            raise ValueError(f"无效或重复的功能编号 {ident}")
        title = step(item, "title")
        if re.search(r"[\[\]\r\n]", title):
            raise ValueError("功能名必须是单行纯文本")
        lines.append(f"- [{title}]({ident}.md)")
        page = f"# {title}\n"
        for key, label in (("precondition", "前提"), ("drive", "操作"), ("expected", "预期"), ("evidence", "证据")):
            page += f"\n## {label}\n\n{step(item, key)}\n"
        pages[path] = page
    pages["features/README.md"] = "\n".join(lines) + "\n"
    target = parent / name
    target.mkdir(parents=True, exist_ok=False)
    try:
        (target / "features").mkdir()
        for path, text in pages.items():
            (target / path).write_text(text, encoding="utf-8")
    except BaseException:
        shutil.rmtree(target)
        raise
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("parent", type=Path)
    args = parser.parse_args()
    try:
        print(create(json.loads(args.input.read_text(encoding="utf-8-sig")), args.parent))
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
