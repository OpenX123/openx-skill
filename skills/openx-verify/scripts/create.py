"""从经过实测的步骤创建一个项目专属技能。"""
import argparse
import json
from pathlib import Path
import re


def create(data, parent):
    slug = data["slug"]
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or len(slug) > 57:
        raise ValueError("项目短名格式无效")
    app, surface = data["app"], data["surface"]
    for label in (app, surface):
        if not re.fullmatch(r"[\w .+()/·-]{1,48}", label) or not label.strip():
            raise ValueError("应用名或入口名格式无效")
    if not re.search("[一-鿿]", surface):
        raise ValueError("入口必须使用中文")
    name = "verify-" + slug
    desc = f"验证{app}的{surface}功能，按真实操作核对预期结果与副作用，记录证据并清理测试数据。"
    content = f"---\nname: {name}\ndescription: {json.dumps(desc, ensure_ascii=False)}\n---\n\n"
    content += f"# 验证{app}的{surface}\n\n用中文报告。先核对实例和操作授权，受阻时说明未验证项。只清理本轮测试资源。\n"
    for key, title in (("launch", "启动"), ("ready", "就绪与故障诊断"), ("drive", "实际操作"),
                       ("evidence", "检查结果与留证"), ("cleanup", "清理")):
        step = data[key].strip()
        if not re.search("[一-鿿]", step) or re.search(r"TODO|待填写|占位符", step, re.I):
            raise ValueError(f"{key} 必须是已实测的中文步骤")
        content += f"\n## {title}\n\n{step}\n"
    if re.search(r"(?i)(?:api[_-]?key|token|password|authorization)\s*[:=]\s*\S+|sk-[\w-]{16,}|PRIVATE KEY", content):
        raise ValueError("可能含有凭据，请先脱敏")
    target = parent / name
    target.mkdir(parents=True, exist_ok=False)
    (target / "SKILL.md").write_text(content, encoding="utf-8")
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
