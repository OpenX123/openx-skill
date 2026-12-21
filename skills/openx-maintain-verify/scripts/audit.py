"""只读核对生成的功能地图及可选实跑记录，不能替代真实操作。"""
import argparse
import json
from pathlib import Path
import re


def audit(root, run=None):
    root = root.resolve()

    def read(rel):
        path = (root / rel).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"缺少文件或路径越界 {rel}")
        return path.read_text("utf-8-sig")

    skill = read("SKILL.md")
    if ("(doctor.md)" not in skill or "(features/README.md)" not in skill
            or not read("doctor.md").strip().partition("\n")[2].strip()):
        raise ValueError("就绪检查或功能地图入口缺失")
    index = read("features/README.md")
    links = re.findall(r"\]\(([^)]*)\)", index)
    if not links or len(set(links)) != len(links):
        raise ValueError("功能索引为空或有重复项")
    actual = {p.name for p in (root / "features").glob("*.md")} - {"README.md"}
    if actual != set(links):
        raise ValueError(f"索引和功能文件不符 {sorted(actual ^ set(links))}")
    for filename in links:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*\.md", filename):
            raise ValueError(f"无效功能名 {filename}")
        text = read("features/" + filename)
        sections = re.split(r"^## (.+)$", text, flags=re.M)
        if sections[1::2] != ["前提", "操作", "预期", "证据"] or not all(t.strip() for t in sections[2::2]):
            raise ValueError(f"功能步骤不完整 {filename}")
    print(f"地图 {len(links)} 项，文件结构有效")
    if run is None:
        print("未提供运行记录，未验证行为")
        return
    records = json.loads(run.read_text("utf-8-sig"))
    remaining = {Path(s).stem for s in links}
    counts = dict(passed=0, failed=0, blocked=0)
    for row in records:
        ident, status = row["id"], row["status"]
        if ident not in remaining or status not in counts:
            raise ValueError(f"未知或重复记录 {ident} {status}")
        remaining.remove(ident)
        counts[status] += 1
        if status == "blocked":
            if not row.get("reason", "").strip():
                raise ValueError(f"{ident} 缺具体受阻原因与尝试路线")
        else:
            path = (run.parent / row["evidence"]).resolve()
            if (not path.is_relative_to(run.parent.resolve()) or not path.is_file()
                    or path == run.resolve() or not path.stat().st_size):
                raise ValueError(f"{ident} 证据缺失、为空或越界")
    print(f"通过 {counts['passed']}，失败 {counts['failed']}，受阻 {counts['blocked']}，未跑 {sorted(remaining)}")
    if remaining or counts["failed"] or counts["blocked"]:
        raise ValueError("仍有未通过项")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("run", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        audit(args.root, args.run)
    except (KeyError, ValueError, OSError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
