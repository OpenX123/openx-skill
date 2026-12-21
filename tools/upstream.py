"""维护者工具。离线生成中文方法副本，显式核对两份已获取的参考树。"""
import argparse
from collections import defaultdict
import hashlib
import json
import re
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "upstream"
LOCK = DATA / "sources.json"
REPOS = {"pstack": "cursor-plugins", "matt": "mattpocock-skills"}


def git(key, *args):
    return subprocess.check_output(["git", "-C", ROOT / "references" / REPOS[key], *args])


def pinned_files(key, source, revision):
    raw = git(key, "ls-tree", "-rz", revision, "--", source["license"], source["scope"])
    return {p.decode(): info.split()[2].decode()
            for info, p in (entry.split(b"\t", 1) for entry in raw.split(b"\0") if entry)}


def verify(data, current=False):
    for key, source in data["sources"].items():
        ref = "origin/main" if current else source["commit"]
        actual = pinned_files(key, source, ref)
        changed = sorted(p for p, blob in source["files"].items() if actual.get(p) != blob)
        for path in changed:
            affected = [name for name, entry in data["entries"].items()
                        if path in entry["inputs"].get(key, []) or path == source["license"]]
            print(key, path, "→", ", ".join(affected))
        if key == "pstack":
            template = "pstack/skills/show-me-your-work/references/decision-log-template.tsv"
            copy = ROOT / "skills/openx/references/decision-log-template.tsv"
            if template not in changed and git(key, "show", f"{ref}:{template}").decode().splitlines() != (
                    copy.read_text("utf8").splitlines()):
                raise ValueError("决策表头与固定来源不一致")
        if changed:
            raise ValueError(f"{key} 有 {len(changed)} 个来源变更，先核实差异及验收场景")
        if git(key, "show", f"{ref}:{source['license']}").decode().splitlines() != (
                DATA / f"{key}.md").read_text("utf8").splitlines():
            raise ValueError(f"{key} 许可原文不一致")


def generated(data):
    skill_root = ROOT / "skills"
    keys = set(data["entries"])
    if keys != {s.parent.name for s in skill_root.glob("*/SKILL.md")}:
        raise ValueError("技能目录与来源映射不一致")
    # 总入口可独立安装，工作目录体检随包携带同一份工单校验逻辑。
    yield skill_root / "openx/scripts/tasks.py", (skill_root / "openx-tickets/scripts/check.py").read_text("utf8")
    used = defaultdict(set)
    scenarios = (ROOT / "docs/phase2.md").read_text("utf8")
    cases = set(re.findall(r"^\| (T\d+) \|", scenarios, re.M))
    if cases != {case for entry in data["entries"].values() for case in entry["cases"]}:
        raise ValueError("验收场景与来源映射不一致")
    canonical = {p.name for p in (ROOT / "methods").glob("*.md")}
    if canonical != {m for entry in data["entries"].values() for m in entry["methods"]}:
        raise ValueError("方法原文与来源映射不一致")
    for name, entry in data["entries"].items():
        dest = skill_root / name / "references"
        if not entry["difference"] or not entry["cases"] or not entry["inputs"]:
            raise ValueError(f"{name} 缺适配依据、来源或验收场景")
        guide = (dest.parent / "SKILL.md").read_text("utf8")
        if name == "openx":
            guide += (dest / "workflow.md").read_text("utf8")
        for filename in entry["methods"]:
            if "methods/" + filename + ")" not in guide:
                raise ValueError(f"{name} 缺少方法入口 {filename}")
            src = ROOT / "methods" / filename
            if src.name != filename or not src.is_file():
                raise ValueError(f"{name} 方法无效 {filename}")
            yield dest / "methods" / filename, src.read_text("utf8")
        notices = ["# 来源与许可", "", "本入口包含下列项目的中文翻译或改编。", ""]
        for key, files in entry["inputs"].items():
            source = data["sources"][key]
            if not files or not set(files) <= source["files"].keys():
                raise ValueError(f"{name} 来源缺少固定版本 {key}")
            used[key].update(files)
            license_text = (DATA / f"{key}.md").read_text("utf8")
            if hashlib.sha256(license_text.encode()).hexdigest() != source["license_sha256"]:
                raise ValueError(f"{key} 许可内容已变动")
            notices.extend([f"## {source['repo']}", "",
                            f"https://github.com/{source['repo']}/tree/{source['commit']}/{source['scope']}",
                            "", license_text.strip(), ""])
        yield dest / "NOTICE.md", "\n".join(notices)
    for key, src in data["sources"].items():
        if used[key] | {src["license"]} != src["files"].keys():
            raise ValueError(f"{key} 有未关联的来源")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync", action="store_true", help="仅写入声明的生成文件")
    parser.add_argument("--verify", action="store_true", help="核对固定 Git 对象和两份许可")
    parser.add_argument("--current", action="store_true", help="与已 fetch 的 origin/main 对比")
    args = parser.parse_args()
    data = json.loads(LOCK.read_text("utf8"))
    if args.verify or args.current:
        verify(data, args.current)
    expected = dict(generated(data))
    extras = set((ROOT / "skills").glob("*/references/methods/*")) - expected.keys()
    if extras:
        raise ValueError(f"方法不在清单中，请核对 {sorted(extras)}")
    for target, text in expected.items():
        if target.is_file() and target.read_text("utf8") == text:
            continue
        if not args.sync:
            raise ValueError(f"生成内容过期，请运行 tools/upstream.py --sync · {target}")
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_text(text, encoding="utf8", newline="\n")
    print(f"来源映射 {len(data['entries'])} 项，配套文件共 {len(expected)} 份")


if __name__ == "__main__":
    main()
