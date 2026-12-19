"""Generate a local, read-only handoff fingerprint. Do not emit patch contents."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess


def git(*args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", *args], stderr=subprocess.DEVNULL
    )


def snapshot():
    root = Path(os.fsdecode(git("rev-parse", "--show-toplevel").rstrip()))
    # Include the index and working tree independently, including an unborn branch.
    def at_root(*args):
        return git("-C", str(root), *args)

    try:
        head = at_root("rev-parse", "--verify", "HEAD").decode().strip()
    except subprocess.CalledProcessError:
        head = "无提交"
    try:
        branch = at_root("symbolic-ref", "--short", "HEAD").decode().strip()
    except subprocess.CalledProcessError:
        branch = "游离状态"
    digest = hashlib.sha256()
    for options in (["--cached"], []):
        patch = at_root("diff", "--binary", "--no-ext-diff", "--no-textconv", *options)
        digest.update(hashlib.sha256(patch).digest())
    others = at_root("ls-files", "--others", "--exclude-standard", "-z").split(b"\0")
    for raw in sorted(filter(None, others)):
        path = root / os.fsdecode(raw)
        digest.update(raw + b"\0")
        if path.is_symlink():
            digest.update(hashlib.sha256(os.fsencode(os.readlink(path))).digest())
        elif path.is_file():
            with path.open("rb") as stream:
                digest.update(hashlib.file_digest(stream, "sha256").digest())
    return {"项目": root.name, "分支": branch, "提交": head,
            "改动指纹": digest.hexdigest(), "记录时间": datetime.now(timezone.utc).isoformat()}


if __name__ == "__main__":
    try:
        print(json.dumps(snapshot(), ensure_ascii=False, indent=2))
    except (OSError, subprocess.CalledProcessError):
        raise SystemExit("无法核实 Git 工作区，请检查项目位置及文件可读性，改用人工核对。")
