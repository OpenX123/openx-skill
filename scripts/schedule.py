"""将已登记的克隆或 npm 安装交给当前用户的系统定时器。安装和推送均不注册任务。"""
import hashlib
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

from doctor import ROOT


def description(npm=False):
    if npm:
        node = Path(os.environ.get("OPENX_NODE", ""))
        cli = Path(os.environ.get("OPENX_NPX") or shutil.which("npx") or "").resolve()
        if not node.is_absolute() or not node.is_file() or cli.name != "npx-cli.js" or not cli.is_file():
            raise ValueError("未找到系统 npx，请使用 npx openx-skill@latest 调用定时任务")
        return "openx-update-npm", [str(node), str(cli), "--yes", "--prefer-online",
                                    "--registry=https://registry.npmjs.org/", "openx-skill@latest", "update"]
    name = "openx-update-" + hashlib.sha256(os.fsencode(ROOT)).hexdigest()[:12]
    command = [sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/setup.py"), "update", "--scheduled"]
    return name, command


def run(*args, **kwargs):
    subprocess.run(args, check=True, timeout=30, **kwargs)


def windows(name, command, remove):
    # 参数由环境传入，路径中的空格和引号不参与 PowerShell 源码解析。
    env = dict(os.environ, OX_TASK=name, OX_PY=command[0], OX_ARGS=subprocess.list2cmdline(command[1:]),
               OX_REMOVE="yes" if remove else "no")
    code = r"""
$ErrorActionPreference = 'Stop'
$task = Get-ScheduledTask -TaskName $env:OX_TASK -TaskPath '\' -ErrorAction SilentlyContinue
if ($task -and ($task.Actions.Count -ne 1 -or $task.Actions[0].Execute -ne $env:OX_PY -or
    $task.Actions[0].Arguments -ne $env:OX_ARGS)) { throw 'Existing task differs from OpenX' }
if ($env:OX_REMOVE -eq 'yes') {
    if ($task) { Unregister-ScheduledTask -InputObject $task -Confirm:$false }
} elseif (-not $task) {
    $action = New-ScheduledTaskAction -Execute $env:OX_PY -Argument $env:OX_ARGS
    $trigger = New-ScheduledTaskTrigger -Daily -At '10:00'
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
    Register-ScheduledTask -TaskName $env:OX_TASK -Action $action -Trigger $trigger -Settings $settings | Out-Null
}
"""
    run("powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", code, env=env)


def units(name, argv, mac):
    npm = name == "openx-update-npm"
    if npm:
        # 系统定时器没有用户终端的 PATH。仅保留本次找到的运行工具目录。
        dirs = [Path(argv[0]).parent, Path(sys.executable).parent,
                Path(shutil.which("git") or "/usr/bin/git").parent]
        path_env = ":".join(dict.fromkeys([*(str(p) for p in dirs), "/opt/homebrew/bin",
                                           "/usr/local/bin", "/usr/bin", "/bin"]))
    if mac:
        path = Path.home() / "Library/LaunchAgents" / (name + ".plist")
        git_dir = str(Path(shutil.which("git") or "/usr/bin/git").parent)
        return {path: plistlib.dumps(dict(Label=name, ProgramArguments=argv,
                    EnvironmentVariables={"PATH": path_env if npm else git_dir + ":/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"},
                    StartCalendarInterval={"Hour": 10, "Minute": 0}))}
    folder = Path.home() / ".config/systemd/user"
    def quote(arg):
        if "\n" in arg or "\r" in arg:
            raise ValueError("定时器路径含换行")
        return '"' + arg.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'
    exec_line = " ".join(map(quote, argv))
    if npm:
        exec_line = quote("/usr/bin/env") + " " + quote("PATH=" + path_env) + " " + exec_line
    return {folder / (name + ".service"): f"[Service]\nType=oneshot\nExecStart={exec_line}\n".encode(),
            folder / (name + ".timer"): b"[Timer]\nOnCalendar=*-*-* 10:00:00\nPersistent=true\n"
                                         b"[Install]\nWantedBy=timers.target\n"}


def configure(remove, npm=False):
    name, command = description(npm)
    if os.name == "nt":
        windows(name, command, remove)
    else:
        mac = sys.platform == "darwin"
        files = units(name, command, mac)
        for file, data in files.items():
            if file.is_symlink() or (file.exists() and file.read_bytes() != data):
                raise ValueError(f"同名定时任务已修改，保留原状 {file}")
        if remove and not any(f.exists() for f in files):
            return
        created = []
        try:
            if not remove:
                for file, data in files.items():
                    if not file.exists():
                        file.parent.mkdir(parents=True, exist_ok=True)
                        with file.open("xb") as out:
                            out.write(data)
                        created.append(file)
            if mac:
                domain = f"gui/{os.getuid()}"
                label = domain + "/" + name
                active = subprocess.run(["launchctl", "print", label], capture_output=True).returncode == 0
                if active and remove:
                    run("launchctl", "bootout", label)
                if not active and not remove:
                    run("launchctl", "bootstrap", domain, str(next(iter(files))))
            else:
                run("systemctl", "--user", "daemon-reload")
                run("systemctl", "--user", "disable" if remove else "enable", "--now", name + ".timer")
            if remove:
                for file in files:
                    file.unlink(missing_ok=True)
        except BaseException:
            for file in created:
                file.unlink(missing_ok=True)
            raise
    print("已取消" if remove else "已启用每天当地时间 10:00 更新", name)
