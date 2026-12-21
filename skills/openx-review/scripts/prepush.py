"""在仓库根目录核对暂存区或待推送提交。只使用 Git 和 Python 标准库。"""
import argparse
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

START = time.monotonic()
LIMIT = 50
ENV = dict(os.environ, LC_ALL="C", GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1")
FLAGS = ["--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "--no-relative"]
JUNK = re.compile(r"(^|/)(node_modules|__pycache__|\.pytest_cache|\.venv|\.idea|dist|build|\.output|coverage)/"
                  r"|(^|/)\.openx/(cache|scratch|output|prototypes|reviews|retrospectives|handoffs)/"
                  r"|(^|/)\.openx/verification/(?:(?:[^/]+/)*(?:logs|evidence)/|(?!.*\bREADME\.md$))"
                  r"|(^|/)(\.DS_Store|Thumbs\.db|~\$[^/]+)$|\.(log|pyc|tmp|bak|swp|orig|rej)$|~$", re.I)
PRIVATE = re.compile(r"(\.env(?:\..+)?|id_rsa|id_ed25519|id_ecdsa|id_dsa|credentials\.json)", re.I)
DRAFT = re.compile(r"^(wip\b|fixup!|squash!|amend!|临时提交)|^(update|test|changes?|修改|更新|修复|\d*|\.+)$", re.I)


def git(*args, codes=(0,)):
    run = subprocess.run(["git", "-c", "core.quotePath=false", *args], env=ENV, capture_output=True,
                         timeout=max(0.01, 2 - (time.monotonic() - START)))
    if run.returncode not in codes:
        if args[0] == "config":
            raise ValueError("无法读写 Git 配置，请检查权限或配置文件锁")
        raise ValueError(f"git {args[0]} 失败，请核对仓库及比较基准。无上游时请指定 --base")
    return run.stdout.decode("utf-8", "backslashreplace")


def install(remove):
    if not remove and git("config", "--get", "hook.openx-prepush.event", codes=(0, 1)) == "pre-push\n":
        raise ValueError("已配置具名 OpenX 钩子，不重复安装。用 git hook list --show-scope pre-push 检查")
    if git("config", "--get", "core.hooksPath", codes=(0, 1)):
        raise ValueError("已配置 core.hooksPath，保留原有钩子。可在现有钩子中调用 --hook")
    hook = Path(git("rev-parse", "--git-common-dir").rstrip("\n")) / "hooks/pre-push"
    python, script = (shlex.quote(Path(s).absolute().as_posix()) for s in (sys.executable, __file__))
    body = f'#!/bin/sh\n# OpenX pre-push\nexec {python} -ISB -X utf8 {script} --hook "$1"\n'.encode()
    if os.path.lexists(hook):
        if hook.is_symlink() or not hook.is_file() or hook.read_bytes() != body:
            raise ValueError("已有其他或已修改的 pre-push，保留原状")
        if remove:
            hook.unlink()
    elif not remove:
        hook.parent.mkdir(exist_ok=True)
        with hook.open("xb") as out:
            out.write(body)
        hook.chmod(0o755)
    print("已移除" if remove else "已启用", hook)


def legacy_files(command):
    """旧 Git 的兼容目录。非推送事件只转发，不启动 Python。"""
    events = """applypatch-msg pre-applypatch post-applypatch pre-commit pre-merge-commit
        prepare-commit-msg commit-msg post-commit pre-rebase post-checkout post-merge
        pre-auto-gc post-rewrite sendemail-validate post-index-change reference-transaction
        pre-receive update post-receive post-update""".split()
    common = b'''#!/bin/sh
if test -d .git; then
    root=.git
else
    root=$(git rev-parse --git-common-dir) || exit 1
fi
original="$root/hooks/${0##*/}"
'''
    forward = common + b'if test -x "$original"; then exec "$original" "$@"; fi\nexit 0\n'
    push = common + f'''if ! test -x "$original"; then exec {command} "$@"; fi
input=$(mktemp) || exit 1
trap 'rm -f "$input"' EXIT
cat > "$input" || exit 1
{command} "$@" < "$input" || exit $?
"$original" "$@" < "$input"
'''.encode()
    return {**dict.fromkeys(events, forward), "pre-push": push}


def hook_commands(target):
    """安装和诊断可能分别使用 python3 和 python。只接受同目录、同一文件的别名。"""
    current = Path(sys.executable)
    names = (current.name, "python3", "python", f"python3.{sys.version_info.minor}")
    for name in dict.fromkeys(names):
        exe = current.with_name(name)
        if exe == current or (exe.is_file() and exe.samefile(current)):
            yield shlex.join([exe.as_posix(), "-ISB", "-X", "utf8", target.as_posix(), "--hook"])


def global_hook(remove, check=False):
    """优先使用具名钩子。只管理本工具登记的配置和内容未变的副本。"""
    import hashlib
    import tempfile

    target = Path.home() / ".config/openx/git/prepush.py"
    hooks = target.parent / "hooks"
    key = "hook.openx-prepush"
    cfg = ["config", "--global"]
    paths = git(*cfg, "--includes", "--get-all", "core.hooksPath", codes=(0, 1)).splitlines()
    legacy = paths == [hooks.as_posix()]
    entries = git(*cfg, "--includes", "--get-regexp", r"^hook\.openx-prepush\.", codes=(0, 1)).splitlines()
    if entries and (legacy or not any(sorted(entries) == [f"{key}.command {cmd}", f"{key}.event pre-push"]
                                      for cmd in hook_commands(target))):
        raise ValueError("已有其他或已修改的全局 openx-prepush 配置，保留原状")
    try:
        git("hook", "list", "pre-push", codes=(0, 1))
        native = True
    except ValueError:
        native = False
    if entries and not native and not remove:
        raise ValueError("当前 Git 无法执行已有具名钩子，请使用支持 git hook list 的 Git")
    bridge = legacy or not native
    effective = git("config", "--get", "core.hooksPath", codes=(0, 1)).rstrip("\n")
    if bridge and not legacy and not remove and (paths or effective):
        raise ValueError("已有 core.hooksPath，保留原状。请升级 Git 或使用 --no-hook 并手动检查")
    command = next(hook_commands(target))
    files = legacy_files(command) if bridge else {}
    if legacy:
        if (hooks.is_symlink() or not hooks.is_dir() or {p.name for p in hooks.iterdir()} != set(files)
                or any(p.is_symlink() or not p.is_file() or not os.access(p, os.X_OK) for p in hooks.iterdir())):
            raise ValueError(f"兼容钩子有本地变更，保留原状 {hooks}")
        installed = {p.name: p.read_bytes() for p in hooks.iterdir()}
        if not any(installed == legacy_files(cmd) for cmd in hook_commands(target)):
            raise ValueError(f"兼容钩子有本地变更，保留原状 {hooks}")
    elif bridge and not remove and os.path.lexists(hooks):
        raise ValueError(f"存在未登记的兼容钩子目录，保留原状 {hooks}")

    def snapshot(data):
        return b"# OpenX " + hashlib.sha256(data).hexdigest().encode() + b"\n" + data

    previous = None
    if os.path.lexists(target):
        if target.is_symlink() or not target.is_file() or not (entries or legacy):
            raise ValueError(f"保留未登记的文件 {target}")
        previous = target.read_bytes()
        if previous != snapshot(previous.partition(b"\n")[2]):
            raise ValueError(f"运行副本已被修改，保留原状 {target}")
    source = Path(__file__)
    data = snapshot(source.read_bytes()) if source != target else previous
    kind = "兼容转发" if bridge else "具名钩子"
    if check:
        state = "未安装" if not (entries or legacy) else "已同步" if previous == data else "待更新"
        print(f"Git 全局推送检查 · {kind} · {state}")
        if legacy and effective != hooks.as_posix():
            raise ValueError("当前仓库设置了 core.hooksPath，全局兼容钩子在此仓库不生效")
        if entries and git("config", "--bool", "--get", key + ".enabled", codes=(0, 1)).strip() == "false":
            raise ValueError("当前仓库的具名钩子已停用，保留原设置")
        return
    if remove:
        if entries:
            git(*cfg, "--remove-section", key)
        if legacy:
            git(*cfg, "--fixed-value", "--unset", "core.hooksPath", hooks.as_posix())
            for name in files:
                (hooks / name).unlink()
            hooks.rmdir()
        if previous is not None:
            target.unlink()
        print("已移除全局 OpenX 推送检查")
        return

    if previous != data:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as stage:
            temp = Path(stage) / target.name
            temp.write_bytes(data)
            temp.replace(target)
    if not entries and not legacy:
        try:
            if bridge:
                with tempfile.TemporaryDirectory(dir=target.parent) as stage:
                    folder = Path(stage) / "hooks"
                    folder.mkdir()
                    for name, body in files.items():
                        (folder / name).write_bytes(body)
                        (folder / name).chmod(0o755)
                    folder.rename(hooks)
                    try:
                        git(*cfg, "--add", "core.hooksPath", hooks.as_posix())
                    except BaseException:
                        hooks.rename(folder)
                        raise
            else:
                git(*cfg, "--add", key + ".command", command)
                try:
                    git(*cfg, "--add", key + ".event", "pre-push")
                except BaseException:
                    git(*cfg, "--fixed-value", "--unset", key + ".command", command)
                    raise
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    print("已启用全局 OpenX 推送检查", kind, target)


def audit(revs, only, hook):
    staged = revs is None
    cmd = (["diff", "--cached"] if staged else
           ["log", "--no-show-signature", "--diff-merges=first-parent", f"-{LIMIT + 1}"])
    fmt = [] if staged else ["--format=%x00%H%x00%s"]
    tail = [*(revs or []), "--"]
    raw = git(*cmd, *FLAGS, *fmt, "--raw", "-z", "--no-abbrev", *tail)
    if not raw:
        if not hook:
            print("暂存区无改动" if staged else "指定范围无新增提交")
        return False

    errors, notes, paths = [], [], {}
    commit, count, changes = "暂存", 0, 0
    # -z 保留空格和换行。每个提交以空字段开头，文件元数据和路径分别占一个字段。
    fields = iter(raw[:-1].split("\0"))
    for entry in fields:
        if not entry:
            count += 1
            if count > LIMIT:
                (errors if only else notes).append(f"仅检查最近 {LIMIT} 个提交，未覆盖更早的范围")
                break
            commit, title = next(fields)[:9], next(fields).strip()
            if DRAFT.search(title):
                notes.append(f"{commit} 提交标题像草稿或未说明改动")
            continue
        old, new, before, after, status = entry.split()
        path = next(fields)
        paths.setdefault(path, set()).add(status)
        changes += 1
        label = f"{commit} {path!r}"
        if only and not any(path == p or path.startswith(p + "/") for p in only):
            errors.append(f"{label} 超出任务范围")
        if status == "U":
            errors.append(f"{label} 尚未解决合并冲突")
        if status == "D":
            continue
        name = path.split("/")[-1]
        if PRIVATE.fullmatch(name) and not name.lower().endswith((".example", ".sample", ".template", ".dist")):
            errors.append(f"{label} 疑似本地凭据文件")
        if JUNK.search(path):
            notes.append(f"{label} 核对是否需要提交产物或临时文件")
        if old[1:] != new and before == after:
            notes.append(f"{label} 只有文件模式变更")

    if changes > 500 or count > LIMIT:
        notes.append("大批量变更，已跳过逐行检查")
    else:
        # Git 自己识别冲突标记和空白错误。绝不回显它附带的源码行。
        issues = git(*cmd, *FLAGS, *([] if staged else ["--format="]), "--check", *tail, codes=(0, 2))
        lines = iter(issues.split("\n"))
        for line in lines:
            if line.startswith("+") or not re.search(r":\d+: ", line):
                continue
            where, _, reason = line.rpartition(": ")
            if reason == "leftover conflict marker":
                errors.append(f"{where} 残留冲突标记")
            else:
                if reason == "trailing whitespace.":
                    added = next(lines, "")
                    # 未启用换行转换时，Git 会把 Windows 换行本身也报成尾随空白。
                    if added.endswith("\r") and not added.endswith((" \r", "\t\r")):
                        continue
                notes.append(f"{where} 检查空白字符")
    if not hook:
        print("暂存区" if staged else f"{min(count, LIMIT)} 个提交", f"涉及 {len(paths)} 个路径")
        for path, statuses in list(paths.items())[:20]:
            print(f"  {'/'.join(sorted(statuses))} {path!r}")
        if len(paths) > 20:
            print(f"  另有 {len(paths)-20} 个路径，需核对完整清单")
    for prefix, findings in (("阻止", errors), ("提醒", notes)):
        for item in findings[:6]:
            print(f"OpenX {prefix} · {item}", file=sys.stderr)
        if len(findings) > 6:
            print(f"OpenX {prefix} · 另有 {len(findings)-6} 项", file=sys.stderr)
    return bool(errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="只检查暂存区")
    mode.add_argument("--base", help="检查此基准至 HEAD 的提交，默认使用上游")
    mode.add_argument("--hook", nargs="+", metavar="REMOTE", help="读取 Git pre-push 提供的更新列表")
    mode.add_argument("--install-global", action="store_true", help="为当前用户安装或更新全局推送检查")
    mode.add_argument("--check-global", action="store_true", help="只读检查全局钩子和当前 Git 的兼容性")
    mode.add_argument("--uninstall-global", action="store_true", help="移除当前用户的全局推送检查")
    mode.add_argument("--install", action="store_true", help="仅在当前仓库安装钩子")
    mode.add_argument("--uninstall", action="store_true", help="移除本脚本安装的钩子")
    parser.add_argument("--only", nargs="+", help="本次任务允许的仓库相对文件或目录")
    args = parser.parse_args()
    if args.install_global or args.uninstall_global or args.check_global:
        return global_hook(args.uninstall_global, args.check_global)
    if args.install or args.uninstall:
        return install(args.uninstall)
    only = [Path(p).as_posix().rstrip("/") for p in args.only or []]
    if args.hook is None:
        return audit(None if args.staged else ["--end-of-options", f"{args.base or '@{u}'}..HEAD"], only, False)
    # Git 直接调用具名钩子时还会附加远端地址。只使用第一个参数，避免输出地址中的凭据。
    remote = args.hook[0]
    blocked, seen = False, set()
    for line in sys.stdin.buffer:
        _, new, dest, old = line.split()
        if not dest.startswith(b"refs/heads/") or not new.strip(b"0"):
            continue
        if (new, old) in seen:
            continue
        seen.add((new, old))
        if not all(re.fullmatch(b"[0-9a-f]{40}|[0-9a-f]{64}", oid) for oid in (new, old)):
            raise ValueError("无效提交编号")
        revs = ([old.decode() + ".." + new.decode()] if old.strip(b"0") else
                [new.decode(), "--not", "--remotes=" + remote])
        blocked |= audit(revs, only, True)
    return blocked


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        print("OpenX 检查未完成 ·", "超过 2 秒" if isinstance(exc, subprocess.TimeoutExpired) else exc,
              file=sys.stderr)
        sys.exit(2)
