"""从固定的 GitHub 上游解析版本并准备可独立运行的 OpenX 目录。"""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import ssl
import stat
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

from doctor import ROOT

REPO = "OpenX123/openx-skill"
API = f"https://api.github.com/repos/{REPO}"
LIMIT = 16 * 1024 * 1024
TOOLS = ("package.json", "requirements.txt", "LICENSE", "adapters/clients.json",
         "scripts/setup.py", "scripts/manager.py", "scripts/launcher.py", "scripts/github_source.py",
         "scripts/schedule.py", "scripts/install.py", "scripts/doctor.py", "scripts/catalog.py")


class NetworkError(OSError):
    pass


def http_failure(code, headers):
    if code == 429 or (code == 403 and (headers.get("X-RateLimit-Remaining") == "0"
                                       or headers.get("Retry-After"))):
        return NetworkError("GitHub 请求达到限额，请稍后重试")
    return NetworkError(f"GitHub 返回 HTTP {code}，请检查访问权限或网络代理")


def mac_download(url):
    # 固定系统程序，忽略个人 curl 配置，重定向也只允许 HTTPS。
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "download"
        headers = Path(folder) / "headers"
        args = [
            "/usr/bin/curl", "--disable", "--silent", "--location", "--fail",
            "--proto", "=https", "--proto-redir", "=https", "--max-time", "30",
            "--user-agent", "OpenX-Skills", "--dump-header", str(headers),
            "--max-filesize", str(LIMIT), "--output", str(path), "--write-out", "%{http_code}", url
        ]
        try:
            response = subprocess.run(args, capture_output=True)
        except FileNotFoundError:
            # 只在系统程序缺失时换用 Python。证书或网络错误直接报告。
            return python_download(url)
        if response.returncode == 22 and response.stdout.isdigit():
            code = int(response.stdout)
            if code == 403 and headers.is_file():
                from email.parser import BytesHeaderParser
                # 仅解析最后一次重定向的响应，避免误用代理或中间跳转的限额。
                block = headers.read_bytes().replace(b"\r\n", b"\n").strip().split(b"\n\n")[-1]
                raise http_failure(code, BytesHeaderParser().parsebytes(block.partition(b"\n")[2]))
            raise http_failure(code, {})
        if response.returncode == 28:
            raise NetworkError("连接 GitHub 超时，请检查网络和代理后重试")
        if response.returncode == 63:
            raise ValueError("GitHub 响应超过大小限制")
        if response.returncode in (60, 77):
            raise NetworkError("macOS 证书校验失败，请检查钥匙串中的根证书、代理及系统时间")
        if response.returncode:
            raise NetworkError(f"系统 curl 请求失败（{response.returncode}），请检查网络、代理和证书信任设置")
        with path.open("rb") as stream:
            return stream.read(LIMIT + 1)


def python_download(url):
    request = Request(url, headers={"User-Agent": "OpenX-Skills"})
    try:
        with urlopen(request, timeout=30) as response:
            if not response.geturl().startswith("https://"):
                raise ValueError("下载地址不是 HTTPS")
            return response.read(LIMIT + 1)
    except HTTPError as exc:
        raise http_failure(exc.code, exc.headers or {}) from exc
    except OSError as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, ssl.SSLCertVerificationError):
            raise NetworkError("GitHub 证书校验失败，请检查 Python 信任的根证书及代理设置") from exc
        if isinstance(reason, TimeoutError):
            raise NetworkError("连接 GitHub 超时，请检查网络和代理后重试") from exc
        raise NetworkError("无法连接 GitHub，请检查网络、DNS 和代理设置") from exc


def fetch(url):
    if not url.startswith("https://"):
        raise ValueError("下载地址不是 HTTPS")
    if url.startswith(API + "/"):
        # GitHub 的共享缓存可能忽略 no-cache。仅刷新版本指针，ZIP 继续按提交或标签缓存。
        url += f"?_={int(time.time())}"
    data = mac_download(url) if sys.platform == "darwin" else python_download(url)
    if len(data) > LIMIT:
        raise ValueError("GitHub 响应超过大小限制")
    return data


def resolve(channel):
    if channel == "latest":
        target = json.loads(fetch(API + "/git/ref/heads/main"))["object"]
        sha = target["sha"]
        if target["type"] != "commit" or not re.fullmatch("[0-9a-f]{40}", sha):
            raise ValueError("无法确认 main 提交")
        return sha, f"https://codeload.github.com/{REPO}/zip/{sha}", None, None
    release = json.loads(fetch(API + "/releases/latest"))
    tag = release["tag_name"]
    if release.get("draft") or release.get("prerelease") or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("未找到正式发布的 GitHub 版本")
    assets = [item for item in release["assets"] if item["name"] == "openx-installer.zip"]
    if len(assets) != 1 or not re.fullmatch("sha256:[0-9a-f]{64}", assets[0].get("digest") or ""):
        raise ValueError("正式版缺少安装包或 SHA-256 摘要，未更新")
    url = f"https://github.com/{REPO}/releases/download/{tag}/openx-installer.zip"
    runtime = next((item.get("digest") for item in release["assets"]
                    if item["name"] == "openx-runtime.json"), None)
    return tag, url, assets[0]["digest"], runtime


def extract(data, dest, revision, checksum):
    if checksum and "sha256:" + hashlib.sha256(data).hexdigest() != checksum:
        raise ValueError("安装包 SHA-256 校验失败")
    prefix = "" if checksum else f"openx-skill-{revision}/"
    with ZipFile(BytesIO(data)) as archive:
        if not checksum and archive.comment and archive.comment != revision.encode("ascii"):
            raise ValueError("GitHub 快照提交与 main 不一致")
        if len(archive.filelist) > 2000 or sum(i.file_size for i in archive.filelist) > LIMIT:
            raise ValueError("压缩包内容超过大小限制")
        for item in archive.infolist():
            if item.is_dir():
                continue
            name = item.filename.removeprefix(prefix)
            if (not item.filename.startswith(prefix) or stat.S_ISLNK(item.external_attr >> 16)
                    or re.search(r"[\\:\x00-\x1f]", name) or any(
                        part in ("", ".", "..") or part.endswith(".") for part in name.split("/"))):
                raise ValueError("压缩包路径异常")
            if name not in TOOLS and not name.startswith("skills/"):
                continue
            path = dest / name
            if not path.resolve().is_relative_to(dest.resolve()):
                raise ValueError("压缩包文件超出目标目录")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(archive.read(item))
    # v1.0.0 先于全局管理器发布，只使用其技能，保留随入口分发的管理代码。
    if revision == "v1.0.0":
        copy_tools(dest)
    if not all((dest / file).is_file() for file in TOOLS):
        raise ValueError("版本缺少管理器文件")
    version = json.loads((dest / "package.json").read_text("utf8"))["version"]
    if checksum and revision != "v1.0.0" and "v" + version != revision:
        raise ValueError("安装包版本与标签不一致")


def copy_tools(dest):
    for name in TOOLS:
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, path)


def local_copy(dest):
    from install import digest
    copy_tools(dest)
    digest(ROOT / "skills")
    shutil.copytree(ROOT / "skills", dest / "skills", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return "local-" + json.loads((ROOT / "package.json").read_text("utf8"))["version"]


def runtime_manifest(app):
    """按跨平台一致的相对路径顺序校验所有将安装的文件。"""
    files = sorted(p.relative_to(app).as_posix() for p in app.rglob("*") if p.is_file())
    hashes = {name: hashlib.sha256((app / name).read_bytes()).hexdigest() for name in files}
    version = json.loads((app / "package.json").read_bytes())["version"]
    return (json.dumps({"version": version, "files": hashes}, separators=(",", ":")) + "\n").encode()


def build_manifest(folder):
    folder = Path(folder)
    data = (folder / "openx-installer.zip").read_bytes()
    version = json.loads((ROOT / "package.json").read_bytes())["version"]
    with tempfile.TemporaryDirectory() as tmp:
        extract(data, Path(tmp), "v" + version, "sha256:" + hashlib.sha256(data).hexdigest())
        (folder / "openx-runtime.json").write_bytes(runtime_manifest(Path(tmp)))


def reuse(app, revision, expected):
    if not expected or revision != "v" + json.loads((ROOT / "package.json").read_bytes())["version"]:
        return False
    with tempfile.TemporaryDirectory(dir=app.parent) as tmp:
        candidate = Path(tmp) / "app"
        local_copy(candidate)
        if "sha256:" + hashlib.sha256(runtime_manifest(candidate)).hexdigest() != expected:
            return False
        app.rmdir()
        candidate.rename(app)
    print("正式版文件校验通过，复用本地内容 ·", revision)
    return True


def recover_install(app, error):
    # API 不可用时只接受与公开最新正式版清单完全一致的副本。
    try:
        manifest = fetch(f"https://github.com/{REPO}/releases/latest/download/openx-runtime.json")
    except NetworkError as exc:
        raise NetworkError(f"{error}。备用清单获取失败 · {exc}。未能核验正式版，已停止安装") from exc
    version = json.loads((ROOT / "package.json").read_bytes())["version"]
    revision = "v" + version
    if not reuse(app, revision, "sha256:" + hashlib.sha256(manifest).hexdigest()):
        raise ValueError(f"{error}。本地文件与最新正式版不一致，已停止安装")
    return revision
