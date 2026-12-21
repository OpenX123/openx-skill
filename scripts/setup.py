"""OpenX 跨平台安装和更新入口。默认只在当前用户范围内操作。"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from doctor import ROOT, CLIENTS, dependencies, detected, hook, registered, report, targets, yaml_version


def ensure_yaml():
    if yaml_version():
        return
    dest = dependencies()
    if dest.exists():
        raise ValueError(f"已有依赖目录异常，保留原状 {dest}")
    print("安装 PyYAML 6.x 到用户独立目录", dest, flush=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp) / "packages"
        p = subprocess.run([sys.executable, "-m", "pip", "install", "--only-binary=:all:",
                            "--disable-pip-version-check", "--no-deps", "--target", str(stage),
                            "-r", str(ROOT / "requirements.txt")], timeout=150)
        if p.returncode:
            raise ValueError(f"无法安装 PyYAML，请检查 pip 网络和证书，或为 {sys.executable} 安装 PyYAML 6.x 后重试")
        stage.rename(dest)
    # 探测时如果已加载旧版，在导入安装代码前重新解析当前用户的依赖。
    for name in tuple(sys.modules):
        if name == "yaml" or name.startswith("yaml."):
            del sys.modules[name]
    if not yaml_version():
        raise ValueError("PyYAML 6.x 无法加载，请检查当前 Python 环境")


def git(*args, optional=False):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    result = subprocess.run(["git", "-C", str(ROOT), *args], env=env, capture_output=True,
                            encoding="utf8", errors="replace", timeout=90)
    if result.returncode:
        if optional:
            return ""
        raise ValueError(f"git {args[0]} 失败，请检查网络、仓库权限和分支状态")
    return result.stdout.strip()


def upstream():
    if not shutil.which("git") or not (ROOT / ".git").exists():
        return None
    if Path(git("rev-parse", "--show-toplevel")).resolve() != ROOT:
        raise ValueError("仓库根目录与 OpenX 源码不一致")
    branch = git("symbolic-ref", "--quiet", "--short", "HEAD", optional=True)
    if not branch:
        raise ValueError("当前为游离提交，未执行远端同步")
    remote = git("config", "--get", f"branch.{branch}.remote", optional=True)
    ref = git("config", "--get", f"branch.{branch}.merge", optional=True)
    if not remote or not ref or remote == ".":
        return None
    if remote.startswith("-") or not ref.startswith("refs/heads/"):
        raise ValueError("上游配置无效")
    return remote, ref


def refresh(required=False):
    origin = upstream()
    if not origin:
        if required:
            raise ValueError("定时更新需要有跟踪分支的 OpenX 克隆")
        print("此目录未配置上游，仅从本地包更新，未从远端获取新版本")
        return False
    if git("status", "--porcelain", "--untracked-files=normal"):
        raise ValueError("源码有未提交的改动，已停止远端更新并保留本地内容")
    head = git("rev-parse", "HEAD")
    git("fetch", "--no-tags", "--no-recurse-submodules", *origin)
    new = git("rev-parse", "--verify", "FETCH_HEAD^{commit}")
    if head == new:
        print("已是上游版本", head[:10])
        return False
    if git("merge-base", head, new) != head:
        raise ValueError("本地领先或已分叉，拒绝改写历史")
    git("merge", "--ff-only", "--no-autostash", new)
    print(f"已快进 {head[:10]} → {new[:10]}", flush=True)
    return True


def select_roots(args):
    if args.client:
        return targets(args.client)
    if args.action == "update":
        return registered()
    roots = targets(detected()) | registered()
    if not roots:
        print("未检测到客户端，准备两个标准技能目录")
        roots = targets(CLIENTS)
    return roots


def check_duplicates(roots, items):
    for root in roots:
        if root.parent.name == ".agents":
            for other in (".codex", ".cursor"):
                for name in items:
                    old = Path.home() / other / "skills" / name
                    if os.path.lexists(old) and old.parent.resolve() != root.resolve():
                        raise ValueError(f"其他发现目录存在同名技能，保留原状 {old}")


def run(args):
    if args.home:
        home = str(args.home.expanduser().resolve())
        os.environ.update(HOME=home, USERPROFILE=home, GIT_CONFIG_GLOBAL=str(Path(home) / ".gitconfig"),
                          GIT_CONFIG_NOSYSTEM="1", XDG_CONFIG_HOME=str(Path(home) / ".config"))
    if args.github:
        import manager
        return manager.run(args)
    if args.action == "doctor":
        return report()
    if args.action in ("schedule", "unschedule"):
        if args.home or args.no_hook or args.client or args.mode or args.local:
            raise ValueError("定时任务仅管理当前用户已登记的安装")
        if args.action == "schedule" and (not upstream() or not registered()):
            raise ValueError("请先从有跟踪分支的 OpenX 克隆完成安装，再启用定时更新")
        from schedule import configure
        return configure(args.action == "unschedule")
    updating = args.action == "update"
    if args.action == "uninstall":
        raise ValueError("请使用 openx uninstall 或 scripts/openx.py remove 移除指定技能")
    if updating and not args.local and refresh(args.scheduled):
        # 更新器本身也可能发生变化，快进后用同一 Python 重启一次。
        return subprocess.call([sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                                *sys.argv[1:], "--local"])
    roots = select_roots(args)
    if not roots:
        raise ValueError("没有已登记的安装，请先运行安装入口")
    ensure_yaml()
    from catalog import catalog, yaml
    from install import deploy
    try:
        items = catalog()
    except yaml.YAMLError as exc:
        raise ValueError(f"技能元数据格式错误 · {exc}") from exc
    if not updating:
        check_duplicates(roots, items)
    manage = not args.no_hook and shutil.which("git")
    if manage:
        status = hook("check")
        if updating and "未安装" in status:
            manage = False
    elif not args.no_hook:
        print("未检测到 Git，本次只安装技能")
    deploy("update" if updating else "install", roots, items, mode=args.mode,
           finish=(lambda: hook("install")) if manage else None)
    print("完成 · 技能已校验，客户端请在新会话使用")


def main():
    github = "--github" in sys.argv[1:]
    # 启动器在用户命令前加 --github，隔离安装还会加 --home 路径。
    argv = sys.argv[1:]
    if argv[:1] == ["--github"]:
        argv = argv[1:]
    if argv[:1] == ["--home"]:
        argv = argv[2:]
    if argv[:1] == ["workspace"]:
        script = ROOT / "skills/openx/scripts/workspace.py"
        return subprocess.call([sys.executable, "-ISB", "-X", "utf8", script, *argv[1:]])
    parser = argparse.ArgumentParser(prog="openx" if github else None, description=__doc__,
                                     epilog="工作目录 · openx workspace [status|check|init|index|prepare 类别]")
    parser.add_argument("--github", action="store_true", help=argparse.SUPPRESS)
    if github:
        version = json.loads((ROOT / "package.json").read_text("utf8"))["version"]
        parser.add_argument("-v", "--version", action="version", version="OpenX " + version)
        parser.add_argument("--channel", choices=["stable", "latest"], help="最新正式版或 main 分支")
        parser.add_argument("--migrate-links", action="store_true", help="确认将已核验的开发链接迁移为副本")

    parser.add_argument("action", nargs="?", default="install",
                        choices=["install", "doctor", "update", "uninstall", "schedule", "unschedule"])
    parser.add_argument("--client", choices=CLIENTS, action="append", help="指定客户端，可重复")
    parser.add_argument("--home", type=Path, help="隔离的用户主目录，Git 配置也写在其内")
    parser.add_argument("--mode", choices=["copy", "link"], help="新安装使用副本，已有安装默认保留原方式")
    parser.add_argument("--no-hook", action="store_true", help="只处理技能")
    parser.add_argument("--local", action="store_true", help="只用当前本地版本")
    parser.add_argument("--scheduled", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.error("需要 Python 3.11 或更高版本")
    if github and args.channel and args.action not in ("install", "update"):
        parser.error("请在 install 或 update 时选择渠道")
    if github and args.migrate_links and (args.action != "install" or args.scheduled):
        parser.error("--migrate-links 仅用于主动安装")
    if args.action == "update" and args.mode:
        parser.error("更新保留原安装方式，切换模式请使用 install")
    try:
        return run(args)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, KeyError, TypeError) as exc:
        print("OpenX 操作失败 ·", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
