"""分发到已选目录。仅管理本工具登记且归属未改变的项。"""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile

from catalog import ROOT, SOURCE, allow_implicit, check_skill, require

RENAMED = {"openx-correct": "openx-debug"}
# v1.2.2 的 skills/ 全目录，统一换行和排序后校验，允许未修改的旧开发链接迁移。
LEGACY_SKILLS = "5d69353ab335aca0840c7cb710e4bd845319de99777001fd5031f260d006cc99"


def link(path):
    return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0)
                                    & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def digest(folder, *, normalize=False):
    h = hashlib.sha256()
    order = (lambda p: p.relative_to(folder).as_posix()) if normalize else None
    for path in sorted(folder.rglob("*"), key=order):
        require(not link(path), path, "包内含链接，拒绝递归处理")
        h.update(path.relative_to(folder).as_posix().encode() + b"\0")
        if path.is_file():
            data = path.read_bytes()
            if normalize:
                data = data.replace(b"\r\n", b"\n")
            h.update(hashlib.sha256(data).digest())
    return h.hexdigest()


def make_link(source, target):
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(source), str(target))
    else:
        target.symlink_to(source, target_is_directory=True)


def copy_skill(source, dest):
    """独立安装直接在目标临时目录适配，避免污染检出和便携包。"""
    shutil.copytree(source, dest)
    if not allow_implicit(check_skill(source)):
        md = dest / "SKILL.md"
        md.write_text(md.read_text(encoding="utf-8").replace("---\n", "---\ndisable-model-invocation: true\n", 1),
                      encoding="utf-8")


def adapted(source):
    fields = check_skill(source)
    if allow_implicit(fields):
        return source
    # 客户端读取的开关与 Codex 保持一致。复用同一份不可变的构建结果。
    cache = ROOT / ".openx/cache/linked"
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        work = Path(tmp) / source.name
        copy_skill(source, work)
        signature = digest(work)
        dest = cache / signature / source.name
        if not dest.exists():
            dest.parent.mkdir(exist_ok=True)
            work.rename(dest)
        require(not link(dest) and digest(dest) == signature, dest, "适配缓存被修改")
        return dest


def ownership(path, entry):
    require(entry and os.path.lexists(path), path, "未登记、同名冲突或已丢失，保留原状")
    if entry["mode"] == "link":
        require(link(path) and str(path.resolve()) == entry["target"], path, "链接已被替换")
    else:
        require(entry["mode"] == "copy" and path.is_dir() and not link(path)
                and digest(path) == entry["sha256"], path, "副本有本地修改，保留原状")


def development_links(roots, reference=SOURCE):
    """仅识别安装器登记的原始技能和按摘要生成的适配缓存。"""
    snapshots = {}
    verified_legacy = set()
    for root in sorted({p.resolve() for p in roots}):
        manifest = root / ".openx-install.json"
        if not os.path.lexists(manifest):
            continue
        require(not link(manifest) and manifest.is_file(), manifest, "登记文件异常")
        raw = manifest.read_bytes()
        names = []
        entries = json.loads(raw)
        require(isinstance(entries, dict), manifest, "登记格式无效")
        for name, entry in entries.items():
            require(isinstance(entry, dict), manifest, "登记格式无效")
            if entry.get("mode") != "link":
                continue
            current = RENAMED.get(name, name)
            require(name.startswith("openx") and Path(name).name == name and (reference / current).is_dir(),
                    manifest, "未知开发链接，保留原状")
            path = root / name
            ownership(path, entry)
            target = path.resolve(strict=True)
            base = target.parent.parent
            if target.parent.name != "skills":
                require(base.name == "linked" and base.parent.name == "cache"
                        and base.parent.parent.name == ".openx" and digest(target) == target.parent.name,
                        path, "适配缓存不匹配，保留原状")
                base = base.parents[2]
            require(target.name == name and (base / "scripts/install.py").is_file()
                    and (base / "adapters/clients.json").is_file(), path, "无法确认开发链接来源")
            legacy = base / "skills"
            if (legacy / "openx-correct").is_dir():
                if legacy not in verified_legacy:
                    require(legacy.resolve() == legacy and digest(legacy, normalize=True) == LEGACY_SKILLS,
                            path, "旧开发源码有差异，请检查本地修改，保留原状")
                    verified_legacy.add(legacy)
                names.append(name)
                continue
            dev = base / "skills" / current
            require(dev.is_dir() and dev.resolve() == dev
                    and digest(dev, normalize=True) == digest(reference / current, normalize=True),
                    path, "开发源码与安装器不同，请检查本地修改，保留原状")
            names.append(name)
        if names:
            snapshots[manifest] = (raw, names)
    return snapshots


def confirm_migration(roots, explicit):
    snapshots = development_links(roots)
    if not snapshots:
        return {}
    print("检测到 OpenX 开发链接，迁移后本地源码仍保留，修改源码不再直接生效。")
    for manifest, (_, names) in snapshots.items():
        print(f"{manifest.parent} · {len(names)} 个技能")
    if explicit:
        return snapshots
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("保留开发链接。确认迁移请在安装命令后加 --migrate-links")
    try:
        choice = input("1 迁移到 GitHub 管理的副本（推荐）  2 保留开发模式  3 取消安装\n请选择 [2] ").strip()
    except (KeyboardInterrupt, EOFError):
        choice = "3"
    if choice == "1":
        return snapshots
    print("已保留开发模式" if choice in ("", "2") else "已取消安装，保留原状")
    return None


def deploy(action, roots, names, mode="link", source=SOURCE, finish=None, github_version=None, migration=None):
    """预检整个批次，准备同卷临时目录，任一替换失败时回退所有已替换项。"""
    plans = []
    for root in sorted(set(p.resolve() for p in roots)):
        require(not root.is_relative_to(source.resolve()), root, "不可安装进源码目录")
        manifest = root / ".openx-install.json"
        records = {}
        if os.path.lexists(manifest):
            require(not link(manifest) and manifest.is_file(), manifest, "登记文件异常")
            records = json.loads(manifest.read_text(encoding="utf-8"))
            require(isinstance(records, dict), manifest, "登记格式无效")
        selected = []
        # 旧入口与新入口在同一批次替换，激活失败时连同登记文件一起恢复。
        renamed = {}
        if action in ("install", "update"):
            for previous, current in RENAMED.items():
                if current not in names or previous not in records:
                    continue
                entry = records[previous]
                if github_version and action == "update" and not (entry.get("github") or entry.get("npm")):
                    continue
                require(current not in records, root / current, "新旧名称同时登记，请核实归属，保留原状")
                ownership(root / previous, entry)
                if entry["mode"] == "link":
                    target = (root / previous).resolve()
                    require(target.name == previous and target.parent.parent.name == "linked"
                            and digest(target) == target.parent.name, target, "旧链接缓存有变化，保留原状")
                    if github_version:
                        require(migration and manifest in migration and previous in migration[manifest][1],
                                target, "开发链接未确认，保留原状")
                renamed[current] = entry
                selected.append((previous, None))
        for name in sorted(set(names)):
            require(Path(name).name == name and name.startswith("openx"), name, "无效路径")
            target = root / name
            old = records.get(name)
            if action in ("update", "remove", "status") and old is None and name not in renamed:
                continue
            if github_version and old:
                if action != "install" and not (old.get("github") or old.get("npm")):
                    continue
                if old["mode"] == "link":
                    require(action == "install" and migration and manifest in migration
                            and name in migration[manifest][1], target, "开发链接未确认，保留原状")
            if old is not None or os.path.lexists(target):
                ownership(target, old)
            prior = old or renamed.get(name)
            desired = (mode or (prior["mode"] if prior else "copy")) if action == "install" else prior["mode"]
            if action == "status":
                check_skill(target, distributed=True)
                print(f"{target}  {desired}  {target.resolve()}")
            else:
                selected.append((name, desired))
        if selected:
            plans.append((root, manifest, records, selected))
    if action == "status":
        return
    require(plans, "OpenX", "没有匹配的已安装项")

    swaps, applied = [], []
    with ExitStack() as stack:
        for root, manifest, records, selected in plans:
            root.mkdir(parents=True, exist_ok=True)
            work = Path(tempfile.mkdtemp(prefix=".openx-stage-", dir=root))
            stack.callback(shutil.rmtree, work)
            for name, desired in selected:
                stage = work / name
                if action == "remove" or desired is None:
                    del records[name]
                else:
                    src = source / name
                    require(not link(src), src, "源码项不能是外部链接")
                    digest(src)
                    if desired == "link":
                        src = adapted(src).resolve()
                        make_link(src, stage)
                        records[name] = {"mode": "link", "target": str(src)}
                    else:
                        copy_skill(src, stage)
                        records[name] = {"mode": "copy", "sha256": digest(stage)}
                        if github_version:
                            records[name]["github"] = github_version
                    check_skill(stage, distributed=True)
                swaps.append((root / name, stage, action == "remove" or desired is None))
            record = work / manifest.name
            record.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
            swaps.append((manifest, record, not records))
        if migration:
            require(development_links(roots, source) == migration and
                    all({RENAMED.get(n, n) for n in group} <= set(names) for _, group in migration.values()),
                    "OpenX", "迁移范围或链接已变化，保留原状")
            backup = Path(tempfile.mkdtemp(prefix="migration-", dir=Path.home() / ".config/openx"))
            for index, (manifest, (raw, _)) in enumerate(migration.items()):
                (backup / f"{index}-{manifest.parent.parent.name}.json").write_bytes(raw)
            print("原安装登记已备份 ·", backup)
        try:
            for dest, stage, delete in swaps:
                backup = stage.with_name("old-" + dest.name)
                if os.path.lexists(dest):
                    dest.rename(backup)
                applied.append((dest, stage, backup))
                if not delete:
                    stage.rename(dest)
                    if dest.name != ".openx-install.json":
                        check_skill(dest, distributed=True)
            if finish:
                finish()
        except BaseException:
            try:
                for dest, stage, backup in reversed(applied):
                    if os.path.lexists(dest):
                        dest.rename(stage)
                    if os.path.lexists(backup):
                        backup.rename(dest)
            except BaseException as exc:
                stack.pop_all()
                raise RuntimeError("恢复受阻，保留了 .openx-stage-* 中的备份") from exc
            raise
    for root, _, _, selected in plans:
        count = sum(desired is not None for _, desired in selected)
        print(f"{root} · {action} 完成，共 {count} 项")
