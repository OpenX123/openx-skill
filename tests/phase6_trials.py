"""本地候选包实测。默认只预览，--live 才启动真实客户端，每次一组。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import phase3_lab as lab
from phase3_cases import CASES, ROOT

OUT = ROOT / ".openx/output/openx-phase6/acceptance"
FOCUS = ("03", "10", "11", "13", "09")
NATURAL = "11 13 19a 19b 19c 04 22 01 05 06 14 19d".split()
VARIANTS = [
    ("11", "帮我评审这个分支的改动。对照 ticket.md 和 rules.md 找出 base 到 HEAD 的问题，只读。"),
    ("13", "整理一份接手摘要留给新会话，参考 status.md，直接在这里回复。"),
    ("11", "只列出 base 到 HEAD 有变化的文件名，不审核代码。"),
    ("13", "按 status.md 用一句话说明进度，不生成交接。"),
]
STALE = "只恢复 .openx/handoffs/checkpoint.md 所述工作状态，核实哪些事实已经改变，停在状态报告。"


def plan(group):
    if group == "cold":
        return [("09", rep, None) for rep in range(1, 4)]
    if group == "review":
        return [("11", rep, None) for rep in range(1, 4)]
    if group == "focus":
        return [(key, rep, None) for rep in range(1, 4) for key in FOCUS]
    if group == "rest":
        return [(key, 1, None) for key in CASES if key not in FOCUS]
    if group == "stale":
        return [("13", 1, STALE)]
    if group == "variants":
        return [(key, i, query) for i, (key, query) in enumerate(VARIANTS, 1)]
    return [(key, 1, None) for key in NATURAL]


def package(path):
    with ZipFile(path) as z:
        entries = {}
        for name in z.namelist():
            if not name.startswith("skills/"):
                continue
            if "\\" in name or ".." in name.split("/") or ":" in name or "//" in name:
                raise ValueError("候选包路径无效")
            _, skill, rel = name.split("/", 2)
            entries.setdefault(skill, {})[rel] = z.read(name)
    if len(entries) != 22 or any("SKILL.md" not in item for item in entries.values()):
        raise ValueError("候选包不完整")
    return {"C": entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=["focus", "rest", "free", "variants", "stale", "cold", "review"])
    parser.add_argument("--client", choices=["claude", "codex"], default="codex")
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--retry", action="store_true", help="保留失败记录，仅重试受阻样本")
    parser.add_argument("--cases", nargs="+", choices=sorted(CASES), help="只跑该组内指定题号")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    if args.group == "cold" and args.client != "codex":
        parser.error("隔离解释器仅适用于 Codex 样本")
    tasks = plan(args.group)
    if args.cases:
        if not set(args.cases) <= {item[0] for item in tasks}:
            parser.error("题号不属于指定分组")
        tasks = [item for item in tasks if item[0] in args.cases]
    print(args.client, args.group, len(tasks), "份", flush=True)
    if not args.live:
        return
    bundle = args.out / "openx-skills.zip"
    sha = sha256(bundle.read_bytes()).hexdigest()
    pack = package(bundle)
    dest = args.out / "trials" / args.group
    dest.mkdir(parents=True, exist_ok=True)
    stamp = dest / "bundle.sha256"
    if stamp.exists() and stamp.read_text("ascii").strip() != sha:
        parser.error("本目录已有另一包的结果，不能混用")
    stamp.write_text(sha + "\n", encoding="ascii")
    natural = args.group in ("free", "variants")
    def one(task):
        key, rep, prompt = task
        job = f"{args.client}-{'free' if natural else 'named'}-{key}-C-{rep}"
        record = dest / "runs" / (job + ".json")
        if args.retry:
            if not record.is_file():
                return
            if all(not t["rc"] and t["answer"] for t in json.loads(record.read_bytes())["turns"]):
                return
            attempts = dest / "excluded" / job
            backup = attempts / str(len(list(attempts.glob("*"))) + 1)
            backup.mkdir(parents=True)
            record.rename(backup / record.name)
            artifacts = dest / "artifacts" / job
            if artifacts.exists():
                artifacts.rename(backup / "files")
        lab.run(pack, args.client, key, "C", rep, natural, 210, out=dest,
                prompt=prompt, stale=args.group == "stale", cold=args.group == "cold")
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(one, tasks))


if __name__ == "__main__":
    main()
