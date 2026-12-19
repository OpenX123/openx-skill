"""从固定的 GitHub 上游解析版本并准备可独立运行的 OpenX 目录。"""
import hashlib
from io import BytesIO
import json
import re
import shutil
import stat
import time
from urllib.request import Request, urlopen
from zipfile import ZipFile

from doctor import ROOT

REPO = "OpenX123/openx-skill"
API = f"https://api.github.com/repos/{REPO}"
LIMIT = 16 * 1024 * 1024
TOOLS = ("package.json", "requirements.txt", "LICENSE", "adapters/clients.json",
         "scripts/setup.py", "scripts/manager.py", "scripts/launcher.py", "scripts/github_source.py",
         "scripts/schedule.py", "scripts/install.py", "scripts/doctor.py", "scripts/catalog.py")


def fetch(url):
    if url.startswith(API + "/"):
        # GitHub 的共享缓存可能忽略 no-cache。仅刷新版本指针，ZIP 继续按提交或标签缓存。
        url += f"?_={int(time.time())}"
    request = Request(url, headers={"User-Agent": "OpenX-Skills"})
    with urlopen(request, timeout=30) as response:
        if not response.geturl().startswith("https://"):
            raise ValueError("下载地址不是 HTTPS")
        data = response.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("GitHub 响应超过大小限制")
    return data


def resolve(channel):
    if channel == "latest":
        target = json.loads(fetch(API + "/git/ref/heads/main"))["object"]
        sha = target["sha"]
        if target["type"] != "commit" or not re.fullmatch("[0-9a-f]{40}", sha):
            raise ValueError("无法确认 main 提交")
        return sha, f"https://codeload.github.com/{REPO}/zip/{sha}", None
    release = json.loads(fetch(API + "/releases/latest"))
    tag = release["tag_name"]
    if release.get("draft") or release.get("prerelease") or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("未找到正式发布的 GitHub 版本")
    assets = [item for item in release["assets"] if item["name"] == "openx-installer.zip"]
    if len(assets) != 1 or not re.fullmatch("sha256:[0-9a-f]{64}", assets[0].get("digest") or ""):
        raise ValueError("正式版缺少安装包或 SHA-256 摘要，未更新")
    url = f"https://github.com/{REPO}/releases/download/{tag}/openx-installer.zip"
    return tag, url, assets[0]["digest"]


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
