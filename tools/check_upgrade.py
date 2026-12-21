"""用固定 1.2.3 和真实 ZIP 离线演练管理器升级，只写临时用户和指定输出目录。"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
BASE = "7a1c7e7eaa3f75b7dc9ae37ddc83d81cd0655b57"
PY = [sys.executable, "-B", "-X", "utf8"]
UPDATE = """
import sys, hashlib, json
from pathlib import Path
from zipfile import ZipFile
app, home, bundle = map(Path, sys.argv[1:4])
extra = sys.argv[4:]
sys.path.insert(0, str(app / 'scripts'))
import github_source, setup
data = bundle.read_bytes()
with ZipFile(bundle) as z:
    revision = 'v' + json.loads(z.read('package.json'))['version']
github_source.resolve = lambda channel: (revision, 'fixture', 'sha256:' + hashlib.sha256(data).hexdigest(), None)
github_source.fetch = lambda url: data
sys.argv = ['setup.py', '--github', 'update', '--home', str(home), '--no-hook', *extra]
sys.exit(setup.main())
"""


def run(temp, *args, reject=False):
    result = subprocess.run([*PY, *args], cwd=temp, capture_output=True, encoding="utf8")
    text = result.stdout + result.stderr
    if reject:
        if not result.returncode or "1+6+4+5" not in text:
            raise RuntimeError(f"未命中旧版限制 {text}")
        print("旧版直接更新被拒绝，原安装保持不变")
    elif result.returncode:
        raise RuntimeError(text)


def contents(home):
    return {str(p.relative_to(home)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in home.rglob("*") if p.is_file()}


def check(temp, out):
    previous = temp / "previous"
    data = subprocess.check_output(["git", "archive", "--format=zip", BASE], cwd=ROOT)
    with ZipFile(io.BytesIO(data)) as z:
        z.extractall(previous)
    bridge = temp / "bridge"
    shutil.copytree(previous, bridge)
    for file in (ROOT / "scripts").glob("*.py"):
        shutil.copyfile(file, bridge / "scripts" / file.name)
    package = bridge / "package.json"
    old = json.loads(package.read_bytes())
    if old["version"] != "1.2.3":
        raise ValueError("历史基线版本不符")
    old["version"] = "1.2.4-dev.1"
    package.write_text(json.dumps(old, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    transition = out / "bridge-1.2.4-dev.1.zip"
    current = out / "openx-installer.zip"
    run(temp, bridge / "scripts/openx.py", "pack", "--installer", transition)
    home = temp / "隔离 用户"
    app = home / ".config/openx/cli/app"
    skills = home / ".agents/skills"
    manifest = skills / ".openx-install.json"
    run(temp, previous / "scripts/setup.py", "--github", "--home", home, "--client", "codex", "--local", "--no-hook")
    original = contents(home)
    if len(json.loads(manifest.read_bytes())) != 16:
        raise ValueError("没有装入完整旧版")
    run(temp, "-c", UPDATE, app, home, current, reject=True)
    if original != contents(home):
        raise ValueError("拒绝升级后原安装发生变化")
    run(temp, "-c", UPDATE, app, home, transition, "--scheduled")
    if len(json.loads(manifest.read_bytes())) != 16:
        raise ValueError("过渡版应保留原目录")
    run(temp, "-c", UPDATE, app, home, current)
    names = json.loads(manifest.read_bytes())
    groups = json.loads((ROOT / "skills/openx/references/release.json").read_bytes())
    if set(names) != {n for group in groups.values() for n in group}:
        raise ValueError("更新没有补齐发布清单")
    with ZipFile(current) as z, ZipFile(out / "openx-skills.zip") as portable:
        for file in (ROOT / "skills").rglob("*"):
            if not file.is_file() or "__pycache__" in file.parts:
                continue
            rel = file.relative_to(ROOT).as_posix()
            target = home / ".agents" / rel
            if z.read(rel) != file.read_bytes() or (app / rel).read_bytes() != z.read(rel):
                raise ValueError(f"运行时出现差异 {rel}")
            if target.read_bytes() != portable.read(rel):
                raise ValueError(f"独立包与实际安装不一致 {rel}")
    run(temp, app / "scripts/setup.py", "--github", "doctor", "--home", home)
    print(f"隔离升级 1.2.3 → 过渡包 → 开发版，16 → 16 → {len(names)}，运行时和客户端逐文件核验通过")

    # 旧版用户可能错过过渡包。重新用新安装器更新旧登记，保留选择。
    direct = temp / "跳过过渡版本"
    run(temp, previous / "scripts/setup.py", "--github", "--home", direct,
        "--client", "codex", "--local", "--no-hook")
    new = temp / "installer"
    with ZipFile(current) as z:
        z.extractall(new)
    run(temp, new / "scripts/setup.py", "--github", "update", "--local", "--home", direct, "--no-hook")
    direct_dir = direct / ".agents/skills"
    direct_manifest = direct_dir / ".openx-install.json"
    if set(json.loads(direct_manifest.read_bytes())) != set(names):
        raise ValueError("新安装器未能直接更新旧版")
    for name in names:
        if contents(skills / name) != contents(direct_dir / name):
            raise ValueError(f"两种升级路径内容不一致 {name}")
    run(temp, direct / ".config/openx/cli/app/scripts/setup.py", "--github", "doctor", "--home", direct)
    print("跳过过渡版，使用新安装器 update --local 直接更新，内容与分步升级一致")

    # 仅在临时安装上练习按所有权退回旧版。先验证未修改，再只移除本轮新增项。
    rollback = """
import json, sys
from pathlib import Path
app, dest = map(Path, sys.argv[1:])
sys.path.insert(0, str(app / "scripts"))
from catalog import LEGACY_NAMES
from install import deploy, ownership
records = json.loads((dest / ".openx-install.json").read_bytes())
for name, record in records.items():
    ownership(dest / name, record)
deploy("remove", [dest], set(records) - LEGACY_NAMES, github_version="remove")
"""
    run(temp, "-c", rollback, new, direct_dir)
    run(temp, previous / "scripts/setup.py", "--github", "--home", direct,
        "--client", "codex", "--local", "--no-hook")
    original_skills = {k: v for k, v in original.items() if Path(k).parts[:2] == (".agents", "skills")}
    restored = {k: v for k, v in contents(direct).items() if Path(k).parts[:2] == (".agents", "skills")}
    if restored != original_skills:
        raise ValueError("旧版技能及登记未完全还原")
    print("隔离回退到 1.2.3，16 个入口及登记文件与升级前逐字节一致")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="放置本轮两个 ZIP 的目录，不覆盖已有过渡包")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="openx upgrade ") as directory:
        check(Path(directory), args.output.resolve())
