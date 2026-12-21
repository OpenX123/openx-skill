"""GitHub 安装、更新和卸载。客户端副本和管理器均独立于 npx 缓存。"""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from zipfile import BadZipFile

import github_source
import launcher
from doctor import hook, registered, report, targets


def installations():
    result = {}
    for root in registered():
        manifest = root / ".openx-install.json"
        entries = json.loads(manifest.read_text(encoding="utf8"))
        if not isinstance(entries, dict) or not all(isinstance(item, dict) for item in entries.values()):
            raise ValueError(f"登记格式无效，保留原状 {manifest}")
        # 兼容早期 GitHub npx 入口写入的 npm 字段，不接管其他安装工具的副本。
        owned = {name: item for name, item in entries.items() if item.get("github") or item.get("npm")}
        if owned:
            result[root] = owned
    return result


def read_state(cli, isolated):
    state = {}
    if os.path.lexists(cli):
        from install import digest, link
        if (link(cli) or not cli.is_dir() or {p.name for p in cli.iterdir()} != {"app", "state.json"}
                or link(cli / "state.json") or link(cli / "app")):
            raise ValueError(f"管理目录有未登记内容，保留原状 {cli}")
        state = json.loads((cli / "state.json").read_text("utf8"))
        if (not isinstance(state, dict) or state.get("channel") not in ("stable", "latest")
                or state.get("digest") != digest(cli / "app")):
            raise ValueError(f"管理器有本地修改，保留原状 {cli}")
    launcher.check(state, isolated)
    return state


def switch(cli, stage, old, state, isolated, finish):
    """在技能替换的回滚范围内切换命令和管理器。同卷备份仅保留至本次成功。"""
    from install import digest
    path = launcher.command_path()
    backup = stage.parent / "previous"
    launcher.check(old, isolated)
    with ExitStack() as rollback:
        if old:
            cli.rename(backup)
            rollback.callback(backup.rename, cli)
        if state:
            body = launcher.body(isolated)
            if not old:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as stream:
                    rollback.callback(path.unlink)
                    stream.write(body)
                path.chmod(0o755)
            elif body != path.read_bytes():
                raise ValueError("Python 路径或用户目录已改变，请用原命令管理安装")
            state.update(launcher=hashlib.sha256(body).hexdigest(), digest=digest(stage / "app"))
            if not isolated and not old:
                state["profile"] = launcher.configure_path()
                rollback.callback(launcher.configure_path, state["profile"], True)
            (stage / "state.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf8")
            stage.rename(cli)
            rollback.callback(cli.rename, stage)
        elif old:
            saved = path.read_bytes()
            path.unlink()
            rollback.callback(path.chmod, 0o755)
            rollback.callback(path.write_bytes, saved)
        finish()
        rollback.pop_all()
    if old and not state and not isolated:
        try:
            launcher.configure_path(old.get("profile"), remove=True)
        except (OSError, ValueError) as exc:
            print("请检查原 PATH 配置 ·", exc)


def trial_ahead(local, release):
    """只比较明确的本地三段版本与正式标签，不给 main 提交或预发布版推断顺序。"""
    current = re.fullmatch(r"local-(\d+)\.(\d+)\.(\d+)", local)
    stable = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", release)
    if not current or not stable:
        return False
    return tuple(map(int, current.groups())) > tuple(map(int, stable.groups()))


def run(args):
    from setup import ensure_yaml, select_roots, check_duplicates
    cli = Path.home() / ".config/openx/cli"
    isolated = bool(args.home)
    if args.mode == "link":
        raise ValueError("不能链接到 npx 缓存，GitHub 安装只使用独立副本")
    if args.action == "doctor":
        code = report()
        if not code:
            state = read_state(cli, isolated)
            if state:
                print("更新渠道 ·", state["channel"], state["revision"], "·", launcher.command_path())
            else:
                print("未安装全局 openx 命令")
        return code
    installs = installations()
    if args.action in ("schedule", "unschedule"):
        from schedule import configure
        if isolated or args.no_hook or args.client or args.mode or args.local or args.channel:
            raise ValueError("定时任务仅管理当前用户已登记的 GitHub 安装")
        if args.action == "schedule":
            if not installs:
                raise ValueError("请先使用 npx -y github:OpenX123/openx-skill 安装")
            ensure_yaml()
            if not read_state(cli, False):
                raise ValueError("请先安装全局 openx 命令")
        return configure(args.action == "unschedule", github=True)

    removing = args.action == "uninstall"
    updating = args.action == "update"
    if removing or updating:
        roots = set(installs)
        if args.client:
            roots &= targets(args.client)
        if not roots:
            if removing:
                print("没有 GitHub 登记的技能，无需卸载")
                return
            raise ValueError("请先使用 npx -y github:OpenX123/openx-skill 安装")
    else:
        roots = select_roots(args)
    ensure_yaml()
    from catalog import catalog, yaml
    from install import confirm_migration, deploy
    migration = None
    if args.action == "install":
        migration = confirm_migration(roots, getattr(args, "migrate_links", False))
        if migration is None:
            return 0
    old = read_state(cli, isolated)
    channel = args.channel or old.get("channel", "stable")
    owns_hook = old.get("owns_hook", False) or any(
        v.get("npmHook") for entries in installs.values() for v in entries.values())
    if set(installs) - roots and old and channel != old["channel"]:
        raise ValueError("渠道由所有客户端共享，请用 openx update --channel 切换")

    cli.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".stage-", dir=cli.parent) as temp:
        stage = Path(temp) / "next"
        app = stage / "app"
        if removing:
            from schedule import configure
            last = not (set(installs) - roots)
            if last and owns_hook and not args.no_hook:
                hook("check")

            def cleanup():
                if old and not isolated:
                    configure(True, github=True)
                if owns_hook and not args.no_hook:
                    if old:
                        hook("uninstall", stage.parent / "previous/app/skills/openx-review/scripts/prepush.py")
                    else:
                        hook("uninstall")

            names = set().union(*(installs[root] for root in roots))
            deploy("remove", roots, names, github_version="remove",
                   finish=(lambda: switch(cli, stage, old, None, isolated, cleanup)) if last else None)
            return

        app.mkdir(parents=True)
        if args.local:
            revision = github_source.local_copy(app)
        else:
            try:
                revision, url, checksum, runtime = github_source.resolve(channel)
                if (updating and channel == old.get("channel") == "stable"
                        and trial_ahead(old.get("revision", ""), revision)):
                    print(f"保留本地试用版 {old['revision'].removeprefix('local-')}，当前正式版为 {revision}")
                    return 0 if args.scheduled else report()
                if (updating and old.get("revision") == revision and channel == old.get("channel")
                        and all(item.get("github") == revision for root in roots for item in installs[root].values())):
                    print("已是最新版本 ·", channel, revision)
                    return 0 if args.scheduled else report()
                if not github_source.reuse(app, revision, runtime):
                    print("获取 GitHub 版本 ·", channel, revision, flush=True)
                    github_source.extract(github_source.fetch(url), app, revision, checksum)
            except github_source.NetworkError as exc:
                if updating or args.scheduled or channel != "stable":
                    raise
                print(f"{exc}。尝试通过 GitHub 正式版清单核验本地文件")
                revision = github_source.recover_install(app, exc)
            except BadZipFile as exc:
                raise ValueError("GitHub 压缩包损坏，保留原安装") from exc

        source = app / "skills"
        try:
            items = catalog(source)
        except yaml.YAMLError as exc:
            raise ValueError(f"技能元数据格式错误 · {exc}") from exc
        if not updating:
            check_duplicates(roots, items)
        enabled = not args.no_hook and (not updating or old.get("hook", True))
        manage = enabled and shutil.which("git")
        if manage:
            missing = "未安装" in hook("check")
            if missing and updating:
                manage = False
            elif missing:
                owns_hook = True
        elif enabled:
            print("未检测到 Git，仅安装技能")
        state = dict(channel=channel, revision=revision, owns_hook=owns_hook,
                     profile=old.get("profile"), hook=enabled if not updating else old.get("hook", enabled))

        def finish():
            if manage:
                hook("install", cli / "app/skills/openx-review/scripts/prepush.py")

        deploy(args.action, roots, items, mode="copy", source=source, github_version=revision,
               finish=lambda: switch(cli, stage, old, state, isolated, finish), migration=migration)
        print("OpenX ·", channel, revision, "·", launcher.command_path())
        if not isolated and not shutil.which("openx"):
            print("请重新打开终端后运行 openx doctor")
