"""只读的环境和安装检查，缺少 PyYAML 时也能启动。"""
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CLIENTS = json.loads((ROOT / "adapters/clients.json").read_text(encoding="utf8"))
CHECK = ROOT / "skills/openx-review/scripts/prepush.py"


def dependencies():
    return Path.home() / ".config/openx/deps" / sys.implementation.cache_tag


def yaml_version():
    if dependencies().is_dir() and str(dependencies()) not in sys.path:
        sys.path.insert(0, str(dependencies()))
    try:
        import yaml
        return yaml.__version__ if yaml.__version__.startswith("6.") else None
    except (ImportError, AttributeError):
        return None


def detected():
    clients = []
    for name in ("codex", "cursor", "claude"):
        if shutil.which(name) or (Path.home() / ("." + name)).is_dir():
            clients.append(name)
    return clients


def registered():
    return {path for path in targets(CLIENTS) if (path / ".openx-install.json").is_file()}


def targets(clients):
    return {Path.home() / CLIENTS[c] for c in clients}


def hook(action, script=CHECK):
    cmd = [sys.executable, "-ISB", "-X", "utf8", str(script), "--" + action + "-global"]
    result = subprocess.run(cmd, capture_output=True, encoding="utf8", errors="replace", timeout=12)
    if result.returncode:
        raise ValueError(result.stderr.strip() or "推送检查配置失败")
    print(result.stdout.strip())
    return result.stdout


def report():
    machine = platform.machine() or os.environ.get("PROCESSOR_ARCHITECTURE", "")
    print(f"{platform.system()} {machine} · Python {platform.python_version()} · {sys.executable}")
    print("检测到客户端命令或目录 ·", "、".join(detected()) or "未发现")
    ready = sys.version_info >= (3, 11)
    if not ready:
        print("需要 Python 3.11 或更高版本")
    ver = yaml_version()
    print("PyYAML ·", ver or "缺少 6.x，安装时将尝试独立安装")
    if shutil.which("git"):
        print(subprocess.check_output(["git", "--version"], text=True).strip())
        try:
            hook("check")
        except ValueError as exc:
            print(exc)
            ready = False
    else:
        print("未找到 Git，无法启用推送检查")
        ready = False
    if ver:
        from catalog import catalog, check_skill, yaml
        from install import ownership
        try:
            skills = catalog()
            print(f"源码校验 · {len(skills)} 个中文入口")
            for root in sorted(targets(CLIENTS)):
                manifest = root / ".openx-install.json"
                records = json.loads(manifest.read_text(encoding="utf8")) if manifest.exists() else {}
                installed = 0
                for name in skills:
                    path = root / name
                    if name in records or os.path.lexists(path):
                        ownership(path, records.get(name))
                        check_skill(path, distributed=True)
                        installed += 1
                print(f"{root} · 已登记并校验 {installed}/{len(skills)}")
                versions = sorted({entry["github"] for entry in records.values() if entry.get("github")})
                if versions:
                    print("已安装的 GitHub 版本 ·", "、".join(versions))
        except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
            print("安装异常 ·", exc)
            ready = False
    return 0 if ready and ver else 1


if __name__ == "__main__":
    sys.exit(report())
