"""用临时用户、克隆及本地裸仓库验收安装与更新，不访问远端服务。"""
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
GROUPS = json.loads((ROOT / "skills/openx/references/release.json").read_bytes())
ENTRIES = {n for group in GROUPS.values() for n in group}
COUNT = len(ENTRIES)
sys.path.insert(0, str(ROOT / "scripts"))
from schedule import units


class Setup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="OpenX setup ")
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name).resolve()
        self.home = self.tmp / "用户 A"
        self.env = dict(os.environ, HOME=str(self.tmp), USERPROFILE=str(self.tmp),
                        GIT_CONFIG_GLOBAL=str(self.tmp / "empty"), GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test",
                        GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid")
        self.cli = ROOT / "scripts/openx.py"

    def cmd(self, *cmd, cwd=None, ok=True):
        p = subprocess.run(cmd, cwd=cwd or self.tmp, env=self.env, capture_output=True, timeout=90,
                           encoding="utf8", errors="replace")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode == 0, ok, out)
        return out

    def setup(self, src, *args, home=None, ok=True, wrapper=False):
        if wrapper:
            command = (["powershell.exe", "-NoProfile", "-NonInteractive", "-File", src / "install.ps1"]
                       if os.name == "nt" else ["sh", src / "install.sh"])
        else:
            command = [sys.executable, "-B", "-X", "utf8", src / "scripts/setup.py"]
        return self.cmd(*command, *args, "--home", home or self.home, ok=ok)

    def extract(self):
        bundle = self.tmp / "installer.zip"
        self.cmd(sys.executable, "-B", "-X", "utf8", self.cli, "pack", "--installer", bundle)
        folder = self.tmp / "安装 package"
        with ZipFile(bundle) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("LICENSE"), (ROOT / "LICENSE").read_bytes())
            self.assertFalse(any(s.startswith((".git/", "references/", ".openx/")) for s in archive.namelist()))
            archive.extractall(folder)
        return folder

    def test_native_wrapper_and_bundle(self):
        src = self.extract()
        self.setup(src, "doctor", wrapper=True)
        self.assertFalse(self.home.exists())
        self.setup(src, "--client", "codex", "--client", "cursor", "--client", "claude", wrapper=True)
        report = self.setup(src, "doctor")
        self.assertIn("已同步", report)
        self.assertEqual(report.count(f"{COUNT}/{COUNT}"), 2)
        self.assertFalse((self.tmp / ".config/openx/git/prepush.py").exists())
        self.assertFalse((self.tmp / ".gitconfig").exists())
        self.assertIn("仅从本地包", self.setup(src, "update"))
        src.rename(self.tmp / "moved")
        for target in (".agents", ".claude"):
            path = self.home / target / "skills"
            self.assertEqual(len(list(path.glob("openx*/SKILL.md"))), COUNT)
            records = json.loads((path / ".openx-install.json").read_text(encoding="utf8"))
            self.assertEqual({v["mode"] for v in records.values()}, {"copy"})
        self.assertTrue((self.home / ".config/openx/git/prepush.py").is_file())

    def test_detect_clients_and_keep_local_changes(self):
        src = self.extract()
        self.setup(src, "--client", "claude", "--no-hook")
        target = self.home / ".claude/skills/openx-review/SKILL.md"
        self.assertTrue(target.exists())
        self.assertFalse((self.home / ".agents").exists())
        self.setup(src, "update", "--local")
        self.assertFalse((self.home / ".config/openx/git/prepush.py").exists())
        target.write_text("local work", encoding="utf8")
        self.assertIn("本地修改", self.setup(src, "doctor", ok=False))
        self.assertIn("本地修改", self.setup(src, "update", "--local", ok=False))
        self.assertEqual(target.read_text(encoding="utf8"), "local work")

    def test_hook_conflict_before_install(self):
        src = self.extract()
        self.home.mkdir()
        self.cmd("git", "config", "--file", self.home / ".gitconfig", "hook.openx-prepush.command", "leave")
        self.assertIn("保留原状", self.setup(src, "--client", "codex", ok=False))
        self.assertFalse((self.home / ".agents/skills/openx").exists())

    def test_update_two_machines_and_dirty_tree(self):
        source = self.extract()
        origin = self.tmp / "origin.git"
        def git(folder, *args):
            return self.cmd("git", *args, cwd=folder)
        git(self.tmp, "init", "-q", "--bare", "-b", "main", origin)
        git(source, "init", "-q", "-b", "main")
        git(source, "add", "--", "skills", "scripts", "adapters", "README.md", "LICENSE",
            "requirements.txt", "install.sh", "install.ps1")
        git(source, "commit", "-qm", "test: base")
        git(source, "push", "-q", origin, "main")
        machines = [(self.tmp / f"clone {i}", self.tmp / f"machine {i}") for i in range(2)]
        for clone, home in machines:
            git(self.tmp, "clone", "-q", origin, clone)
            self.setup(clone, "--client", "codex", home=home)
        md = "openx-bro/SKILL.md"
        py = "openx-review/scripts/prepush.py"
        for rel, text in ((md, "\n新增测试说明\n"), (py, "\n# next version\n")):
            with (source / "skills" / rel).open("a", encoding="utf8") as stream:
                stream.write(text)
        git(source, "commit", "-qam", "test: second version")
        git(source, "push", "-q", origin, "main")
        for clone, home in machines:
            self.assertIn("已快进", self.setup(clone, "update", "--scheduled", home=home))
            self.assertIn("新增测试说明", (home / ".agents/skills" / md).read_text(encoding="utf8"))
            self.assertIn("next version", (home / ".config/openx/git/prepush.py").read_text(encoding="utf8"))
        clone, home = machines[0]
        (clone / "README.md").write_text("uncommitted")
        self.assertIn("未提交", self.setup(clone, "update", home=home, ok=False))
        self.assertEqual((clone / "README.md").read_text(), "uncommitted")
        git(clone, "commit", "-qam", "test: own work")
        self.assertIn("本地领先", self.setup(clone, "update", home=home, ok=False))

    def test_timer_path_and_plist(self):
        command = ["/path/Python 3", "/tools/a b%$/setup.py", "update", "--scheduled"]
        plist, = units("openx-test", command, True).values()
        self.assertEqual(plistlib.loads(plist)["ProgramArguments"], command)
        service, timer = units("openx-test", command, False).values()
        self.assertIn(b'"/tools/a b%%$$/setup.py"', service)
        self.assertIn(b"10:00:00", timer)
