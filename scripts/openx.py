"""OpenX 技能管理。"""
import argparse
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

from doctor import dependencies
if dependencies().is_dir():
    sys.path.insert(0, str(dependencies()))
import yaml

from catalog import ROOT, GROUPS, SOURCE, allow_implicit, catalog, check_skill
from install import adapted, deploy, digest, link


def pack(items, path, installer=False):
    """只打包可独立分发的技能，不带本机安装记录、临时数据或上游源码。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    files = []
    for name in sorted(items):
        folder = SOURCE / name
        if link(folder):
            raise ValueError(f"不可打包外部链接 {folder}")
        digest(folder)
        if not installer:
            folder = adapted(folder)
        check_skill(folder, distributed=not installer)
        for file in sorted(folder.rglob("*")):
            rel = file.relative_to(folder)
            if (file.is_file() and (rel.as_posix() == "SKILL.md" or
                    rel.parts[0] in ("agents", "scripts", "assets", "references"))
                    and not any(part.startswith(".") or part == "__pycache__" for part in rel.parts)
                    and file.suffix != ".pyc"):
                files.append((file, f"skills/{name}/{rel.as_posix()}"))
    extras = ["LICENSE"]
    if installer:
        extras.extend(["install.sh", "install.ps1", "requirements.txt", "README.md", "adapters/clients.json",
                       "scripts/openx.py", "scripts/catalog.py", "scripts/install.py", "scripts/setup.py",
                       "scripts/doctor.py", "scripts/schedule.py", "scripts/manager.py",
                       "scripts/github_source.py", "scripts/launcher.py", "package.json"])
    for name in extras:
        file = ROOT / name
        if not file.is_file() or link(file) or not file.resolve().is_relative_to(ROOT):
            raise ValueError(f"打包文件缺失或为链接 {file}")
        files.append((file, name))
    with ZipFile(path, "x", compression=ZIP_DEFLATED) as archive:
        for file, target in files:
            archive.write(file, target)
    print(f"{path} · 已打包 {len(items)} 项")


def main():
    clients = json.loads((ROOT / "adapters/clients.json").read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("sync", help="从入口元数据生成能力索引与中文界面字段")
    commands.add_parser("list", help="列出分组、入口与按需加载的正文字符数")
    bundle = commands.add_parser("pack", help="生成独立技能压缩包，不覆盖已有文件")
    bundle.add_argument("zip", type=Path)
    bundle.add_argument("--installer", action="store_true", help="包含跨平台安装器和技能源码")
    commands.add_parser("check", help="验证全部源码或指定的独立技能").add_argument("folder", nargs="?", type=Path)
    for action, help_text in (("install", "安装"), ("update", "更新已安装项"), ("remove", "移除已登记项"),
                              ("status", "核实安装归属和元数据")):
        cmd = commands.add_parser(action, help=help_text)
        cmd.add_argument("names", nargs="*", help="技能名，可多个")
        cmd.add_argument("--group", choices=GROUPS)
        cmd.add_argument("--all", action="store_true", help="选择整套")
        targets = cmd.add_mutually_exclusive_group(required=True)
        targets.add_argument("--target", type=Path, help="自定义 skills 父目录")
        targets.add_argument("--client", action="append", choices=clients, help="客户端，可重复指定")
        cmd.add_argument("--home", type=Path, default=Path.home(), help="用户主目录或隔离测试根目录")
        if action == "install":
            cmd.add_argument("--mode", choices=["link", "copy"], default="link")
    args = parser.parse_args()
    if args.action == "check" and args.folder:
        check_skill(args.folder)
        print(f"校验通过 {args.folder}")
        return
    items = catalog(sync=args.action == "sync")
    if args.action == "pack":
        pack(items, args.zip, args.installer)
        return
    if args.action == "list":
        for name, fields in items.items():
            length = len((SOURCE / name / "SKILL.md").read_text(encoding="utf-8"))
            trigger = "明确意图" if allow_implicit(fields) else "仅点名"
            print(f"{GROUPS[fields['metadata']['group']]} {name} · {trigger} · {length} 字符 · {fields['description']}")
        return
    if args.action in ("sync", "check"):
        auto = sum(allow_implicit(item) for item in items.values())
        print(f"均衡模式 · {len(items)} 个中文入口 · 明确意图 {auto} 个 · 仅点名 {len(items) - auto} 个")
        return
    selections = sum(map(bool, (args.names, args.group, args.all)))
    if selections > 1 or (not selections and args.action not in ("status", "update")):
        parser.error("请选择技能名、--group 或 --all 三者之一")
    missing = set(args.names) - items.keys()
    if missing:
        parser.error("未知技能 " + ", ".join(sorted(missing)))
    selected = args.names or [name for name, fields in items.items()
                              if not args.group or fields["metadata"]["group"] == args.group]
    roots = [args.target] if args.target else [args.home / clients[client] for client in args.client]
    if args.client and args.action == "install":
        for root in roots:
            if root.name == "skills" and root.parent.name == ".agents":
                for other in (".codex", ".cursor"):
                    for name in selected:
                        path = args.home / other / "skills" / name
                        if os.path.lexists(path) and path.parent.resolve() != root.resolve():
                            parser.error(f"其他发现目录存在同名技能 {path}，请先核实归属")
    deploy(args.action, roots, selected, getattr(args, "mode", "link"))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError, RuntimeError, yaml.YAMLError) as exc:
        sys.exit(f"OpenX 操作失败 · {exc}")
