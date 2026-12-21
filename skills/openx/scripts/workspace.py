"""管理项目的 .openx 工作目录。缺省只读，目录按需创建。"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from urllib.parse import quote

SHARED = {"specs": "需求规格", "tickets": "开发任务", "decisions": "设计决定",
          "domain": "领域用语", "research": "研究资料", "verification": "验证手册"}
LOCAL = ("handoffs", "reviews", "prototypes", "retrospectives", "output", "scratch", "cache")
AREAS = {name: name for name in (*SHARED, *LOCAL)}
AREAS.update(evidence="verification/evidence", logs="verification/logs")
IGNORE = [f"/{name}/" for name in LOCAL] + [
    "/verification/**", "!/verification/**/", "!/verification/**/README.md",
    "/verification/**/evidence/", "/verification/**/logs/",
]
LEGACY = {"specs": "docs/specs", "tickets": "docs/tickets", "decisions": "docs/adr"}


def git(root, *args, data=None):
    return subprocess.run(["git", "--no-optional-locks", *args], cwd=root, capture_output=True, input=data,
                          env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"), timeout=10)


def project(root=None):
    if root is not None:
        return root.resolve(strict=True)
    cwd = Path.cwd()
    if shutil.which("git"):
        found = git(cwd, "rev-parse", "--show-toplevel")
        if not found.returncode:
            return Path(os.fsdecode(found.stdout.rstrip(b"\r\n"))).resolve(strict=True)
    return cwd


def linked(path):
    if not os.path.lexists(path):
        return False
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0)
                                             & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def check(root, path):
    current = root
    for part in path.relative_to(root).parts:
        current /= part
        if part == ".." or linked(current):
            raise ValueError(f"保留链接或越界路径，未写入 {current}")
    return path


def managed(path, start, end, lines, title=""):
    """只替换带标记的区段。保留原有正文、换行和 BOM，拒绝不完整或重复标记。"""
    if path.exists() and (not path.is_file() or path.stat().st_nlink > 1):
        raise ValueError(f"保留特殊文件 {path}")
    original = path.read_bytes() if path.exists() else b""
    text = original.decode("utf8")
    newline = "\r\n" if "\r\n" in text else "\n"
    block = newline.join([start, *lines, end])
    if start in text or end in text:
        if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
            raise ValueError(f"请先核实管理标记 {path}")
        left, rest = text.split(start)
        _, right = rest.split(end)
        if (left and left != "\ufeff" and not left.endswith("\n")) or (right and not right.startswith(("\r\n", "\n"))):
            raise ValueError(f"管理标记需单独成行 {path}")
        updated = left + block + right
    else:
        prefix = text or title
        if prefix and not prefix.endswith("\n"):
            prefix += newline
        updated = prefix + (newline if prefix else "") + block + newline
    if updated != text:
        path.parent.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(updated.encode("utf8"))
        try:
            if path.exists():
                if linked(path) or path.read_bytes() != original:
                    raise ValueError(f"文件已被其他操作更改 {path}")
                tmp.chmod(stat.S_IMODE(path.stat().st_mode))
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def progress(path):
    if path.name != "tasks.json":
        return ""
    try:
        tasks = json.loads(path.read_text("utf-8-sig"))["tasks"]
        if not isinstance(tasks, list) or not tasks or not all(isinstance(t, dict) for t in tasks):
            return "（任务表待核实）"
        if all(t.get("status") in ("pending", "in_progress", "blocked", "done") for t in tasks):
            return f"（标记完成 {sum(t['status'] == 'done' for t in tasks)}/{len(tasks)}）"
        return f"（{len(tasks)} 项）"
    except (ValueError, KeyError, TypeError):
        return "（任务表待核实）"


def records(root, area):
    """只列约定的共享文档，不遍历本地资料、不读取正文生成摘要。"""
    folders = [root / ".openx" / area]
    if area in LEGACY:
        folders.append(root / LEGACY[area])
    if area == "domain":
        for name in ("GLOSSARY.md", "GLOSSARY-MAP.md"):
            path = root / name
            if not linked(path) and path.is_file():
                yield path
    for base in folders:
        if any(linked(p) for p in (base.parent, base)) or not base.is_dir():
            continue
        for folder, dirs, files in os.walk(base):
            here = Path(folder)
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in ("evidence", "logs")
                             and not linked(here / d))
            for name in sorted(files):
                if name.startswith("."):
                    continue
                if area == "tickets":
                    include = name == "tasks.json"
                elif area == "verification":
                    include = name == "README.md"
                else:
                    include = name.endswith(".md")
                path = here / name
                if include and not linked(path) and path.is_file():
                    yield path


def shared_files(root):
    files = [(title, path) for area, title in SHARED.items() for path in records(root, area)]
    if not files or not in_git(root):
        return files
    # 目录约定之外，尊重项目和本地自定义忽略规则。一次传完路径，不逐个启动 Git。
    paths = [os.fsencode(path.relative_to(root).as_posix()) for _, path in files]
    result = git(root, "check-ignore", "--stdin", "-z", data=b"\0".join(paths) + b"\0")
    if result.returncode not in (0, 1):
        raise ValueError("无法确认共享资料的忽略状态")
    ignored = set(result.stdout.split(b"\0"))
    return [item for item, rel in zip(files, paths) if rel not in ignored]


def index_lines(root, topic=None, files=None):
    lines = ["## 项目资料", ""]
    for title, path in (shared_files(root) if files is None else files):
        if topic and topic.casefold() not in path.relative_to(root).with_suffix("").as_posix().casefold():
            continue
        rel = Path(os.path.relpath(path, root / ".openx")).as_posix()
        if any(ord(c) < 32 for c in rel):
            continue
        label = re.sub(r"([\\\[\]<>*_&\x60])", r"\\\1", rel)
        lines.append(f"- {title} [{label}]({quote(rel)}){progress(path)}")
    if len(lines) == 2:
        lines.append("没有匹配的共享资料。" if topic else "尚无可索引的共享资料。")
    return lines


def in_git(root):
    if shutil.which("git") and git(root, "rev-parse", "--is-inside-work-tree").returncode == 0:
        return True
    if any(os.path.lexists(p / ".git") for p in [root, *root.parents]):
        raise ValueError("无法确认 Git 工作区和忽略状态")
    return False


def verify_local(root, target):
    if not in_git(root):
        return
    rel = target.relative_to(root).as_posix()
    tracked = git(root, "ls-files", "-z", "--", rel)
    if tracked.returncode or tracked.stdout or git(root, "check-ignore", "-q", "--", rel + "/").returncode:
        raise ValueError(f"本地目录已被跟踪或未被忽略，请先核实 {rel}")


def audit_workspace(root, home):
    """只读复核自动区段、项目工单和本地目录保护，不重写索引。"""
    page = check(root, home / "README.md")
    if not page.is_file():
        raise ValueError("没有共享索引，需先核实项目是否采用 OpenX 索引")
    text = page.read_text("utf-8-sig")
    start, end = "<!-- openx begin -->", "<!-- openx end -->"
    issues = []
    files = shared_files(root)
    if (text.count(start) != 1 or text.count(end) != 1 or
            "\n".join([start, *index_lines(root, files=files), end]) not in text):
        issues.append("共享索引过期或标记有误，核实后运行 workspace index")
    tracked_project = in_git(root)
    if tracked_project:
        local = [check(root, home / rel).relative_to(root).as_posix() for name, rel in AREAS.items()
                 if name not in SHARED]
        folders = [os.fsencode(rel + "/") for rel in local]
        ignored = git(root, "check-ignore", "--stdin", "-z", data=b"\0".join(folders) + b"\0")
        if ignored.returncode not in (0, 1) or not set(folders) <= set(ignored.stdout.split(b"\0")):
            issues.append("本地目录忽略规则不完整，请核实 .openx/.gitignore")
        tracked = git(root, "ls-files", "-z", "--", *local, ".openx/verification")
        if tracked.returncode:
            raise ValueError("无法核对本地资料的跟踪状态")
        for raw in filter(None, tracked.stdout.split(b"\0")):
            path = Path(os.fsdecode(raw))
            if (path.parts[:2] != (".openx", "verification") or path.name != "README.md"
                    or set(path.parts[2:-1]) & {"logs", "evidence"}):
                issues.append("本地资料已被跟踪，请核实已暂存或提交的路径")
                break
    # 只校验 OpenX 原生工单。历史 docs/tickets 可能使用另一种格式。
    graphs = [p for _, p in files if p.name == "tasks.json"
              and p.is_relative_to(home / "tickets")]
    for graph in graphs:
        checker = Path(__file__).with_name("tasks.py")
        if not checker.is_file():
            raise ValueError("当前副本缺少随包工单检查器")
        result = subprocess.run([sys.executable, "-ISB", "-X", "utf8", checker, graph.parent],
                                encoding="utf8", capture_output=True, timeout=15)
        if result.returncode:
            issues.append(f"{graph.relative_to(root)} · {result.stderr.strip()}")
    if issues:
        raise ValueError("\n".join(issues))
    print(f"共享索引与 {len(graphs)} 份任务图一致，实际完成情况仍需核对验收证据")
    if not tracked_project:
        print("无 Git 工作区，未验证忽略规则")


def workspace(root, action, area=None, topic=None):
    if not root.is_dir():
        raise ValueError("请指定已有项目目录")
    home = check(root, root / ".openx")
    if action == "check":
        return audit_workspace(root, home)
    if action == "status":
        print(f"项目 {root}")
        print("索引", "已有" if check(root, home / "README.md").is_file() else "尚未建立")
        print("\n".join(index_lines(root, topic)))
        for name, rel in AREAS.items():
            if name not in SHARED and check(root, home / rel).is_dir():
                print("本地目录", rel)
        if (root / ".output").is_dir():
            print("保留旧输出 .output/，未迁移")
        return
    target = home
    if action == "prepare":
        target = check(root, home / AREAS[area])
        if target.exists() and not target.is_dir():
            raise ValueError(f"目标已被文件占用 {target}")
    if action == "index":
        check(root, home / "README.md")
    managed(check(root, home / ".gitignore"), "# openx begin", "# openx end", IGNORE)
    if action == "prepare":
        if area not in SHARED:
            verify_local(root, target)
        target.mkdir(parents=True, exist_ok=True)
    if action == "index":
        target = home / "README.md"
        managed(target, "<!-- openx begin -->", "<!-- openx end -->", index_lines(root),
                "# OpenX 项目工作索引")
    print(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "init", "index", "prepare", "check"), default="status", nargs="?")
    parser.add_argument("area", choices=AREAS, nargs="?")
    parser.add_argument("--root", type=Path, help="项目根目录，默认取当前 Git 仓库根目录")
    parser.add_argument("--topic", help="只列出相对路径含该主题的共享资料，仅限 status")
    args = parser.parse_args()
    if args.topic and args.action != "status":
        parser.error("--topic 仅用于只读查询，不能生成局部索引")
    if (args.action == "prepare") != bool(args.area):
        parser.error("仅 prepare 需要指定一个目录类别")
    try:
        workspace(project(args.root), args.action, args.area, args.topic)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"工作目录操作失败 · {exc}\n")


if __name__ == "__main__":
    main()
