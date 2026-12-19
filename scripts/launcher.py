"""安装用户级命令。只维护自己的启动文件和可识别的 PATH 配置。"""
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import sys

PROFILES = (".zshrc", ".bashrc", ".bash_profile", ".profile", ".config/fish/config.fish")


def command_path():
    return Path.home() / ".local/bin" / ("openx.cmd" if os.name == "nt" else "openx")


def command(home=None):
    args = [sys.executable, "-B", "-X", "utf8",
            str(Path.home() / ".config/openx/cli/app/scripts/setup.py"), "--github"]
    if home:
        args += ["--home", str(Path.home())]
    return args


def body(isolated):
    argv = command(isolated)
    if os.name == "nt":
        # cmd.exe 的批处理文件使用系统代码页。用 %~dp0 定位带非 ASCII 字符的用户目录。
        entry = r"%~dp0..\..\.config\openx\cli\app\scripts\setup.py"
        exe = argv[0].replace("%", "%%")
        if Path(argv[0]).is_relative_to(Path.home()):
            exe = "%~dp0..\\..\\" + str(Path(argv[0]).relative_to(Path.home())).replace("%", "%%")
        home = r' --home "%~dp0..\.."' if isolated else ""
        # 先结束批处理上下文，卸载删除自身后 cmd 无需再读取文件，退出码交给 Python。
        return f'@(goto) 2>nul & "{exe}" -B -X utf8 "{entry}" --github{home} %*\r\n'.encode("mbcs")
    return ('#!/bin/sh\nexec ' + shlex.join(argv) + ' "$@"\n').encode()


def check(state, isolated):
    path = command_path()
    if os.path.lexists(path):
        if (path.is_symlink() or not path.is_file() or
                hashlib.sha256(path.read_bytes()).hexdigest() != state.get("launcher")):
            raise ValueError(f"已有其他或修改过的命令，保留原状 {path}")
    elif state:
        raise ValueError(f"已登记的启动文件丢失 {path}")
    if not isolated:
        other = shutil.which("openx")
        if other and Path(other).resolve() != path.resolve():
            raise ValueError(f"已有其他 openx 命令，保留原状 {other}")


def windows_path(folder, remove):
    import winreg
    import ctypes
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        try:
            value, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            value, kind = "", winreg.REG_EXPAND_SZ
        parts = value.split(";") if value else []
        if remove:
            if folder not in parts:
                return
            parts.remove(folder)
        elif any(Path(os.path.expandvars(p)) == Path(folder) for p in parts):
            return
        else:
            parts.append(folder)
        winreg.SetValueEx(key, "Path", 0, kind, ";".join(parts))
    ctypes.windll.user32.SendMessageTimeoutW(0xffff, 0x1a, 0, "Environment", 2, 1000, None)
    return "windows"


def shell_path(profile, remove):
    if profile not in PROFILES:
        raise ValueError("无法确认 shell 配置文件")
    file = Path.home() / profile
    line = ('fish_add_path -g --append "$HOME/.local/bin"' if profile.endswith(".fish")
            else 'export PATH="$PATH:$HOME/.local/bin"')
    block = ("\n# OpenX Skills · PATH\n" + line + "\n").encode()
    if file.is_symlink():
        raise ValueError(f"请自行维护链接的 shell 配置 {file}")
    data = file.read_bytes() if file.exists() else b""
    if remove:
        if data.count(block) == 1:
            file.write_bytes(data.replace(block, b"", 1))
    elif block not in data:
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open("ab") as out:
            out.write(block)
        return profile


def configure_path(previous=None, remove=False):
    folder = command_path().parent
    if remove and not previous:
        return
    if not remove and previous:
        return previous
    if os.name == "nt":
        # 当前进程可能临时注入了命令目录，持久配置以用户和系统 PATH 为准。
        if not remove:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment") as key:
                machine = winreg.QueryValueEx(key, "Path")[0]
            if folder in map(Path, os.path.expandvars(machine).split(";")):
                return None
        return windows_path(str(folder), remove)
    if not remove and folder in map(Path, os.get_exec_path()):
        return None
    shell = Path(os.environ.get("SHELL", "")).name
    default = ".bash_profile" if sys.platform == "darwin" else ".bashrc"
    profile = {"zsh": ".zshrc", "bash": default, "fish": ".config/fish/config.fish"}.get(shell, ".profile")
    return shell_path(previous or profile, remove)
