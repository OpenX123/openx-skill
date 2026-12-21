"""在隔离用户目录里通过真正的 npx 离线安装 npm pack 产物。"""
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
GROUPS = json.loads((ROOT / "skills/openx/references/release.json").read_bytes())
ENTRIES = {n for group in GROUPS.values() for n in group}
COUNT = len(ENTRIES)
sys.path.insert(0, str(ROOT / "scripts"))
import schedule

NPM, NPX = (shutil.which(tool + (".cmd" if os.name == "nt" else "")) for tool in ("npm", "npx"))


@unittest.skipUnless(NPM and NPX, "npm CLI 测试需要 Node.js 和 npm")
class Npm(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="OpenX npm ")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.project = self.tmp / "empty"
        self.project.mkdir()
        self.home = self.tmp / "用户 A"
        self.env = dict(os.environ, HOME=str(self.tmp), USERPROFILE=str(self.tmp),
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(self.tmp / "empty.gitconfig"),
                        npm_config_cache=str(self.tmp / "cache"), npm_config_offline="true",
                        npm_config_userconfig=str(self.tmp / "npmrc"), npm_config_update_notifier="false")

    def cmd(self, *argv, cwd=None, ok=True):
        result = subprocess.run(argv, env=self.env, cwd=cwd or self.project, timeout=90,
                                capture_output=True, encoding="utf8", errors="replace")
        text = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, ok, text)
        return result.stdout if ok else text

    def pack(self, source=ROOT):
        data, = json.loads(self.cmd(NPM, "pack", "--json", "--ignore-scripts",
                                    "--pack-destination", self.tmp, cwd=source))
        self.package = self.tmp / data["filename"]
        return data

    def cli(self, *args, ok=True):
        return self.cmd(NPX, "--offline", "--yes", "--package=" + str(self.package), "--",
                        "openx-skill", *args, "--local", "--home", self.home, ok=ok)

    def installed(self, *args, ok=True):
        return self.cmd(self.home / ".local/bin" / ("openx.cmd" if os.name == "nt" else "openx"),
                        *args, ok=ok)

    def test_migrate_links(self):
        self.pack()
        self.cmd(sys.executable, "-B", "-X", "utf8", ROOT / "scripts/setup.py", "--mode", "link",
                 "--client", "codex", "--client", "claude", "--no-hook", "--home", self.home)
        manifests = [self.home / name / "skills/.openx-install.json" for name in (".agents", ".claude")]
        before = [path.read_bytes() for path in manifests]
        self.assertIn("--migrate-links", self.cli("--no-hook", ok=False))
        self.assertEqual(before, [path.read_bytes() for path in manifests])
        self.assertIn("备份", self.cli("--no-hook", "--migrate-links"))
        backups = (self.home / ".config/openx").glob("migration-*/*.json")
        self.assertCountEqual(before, [path.read_bytes() for path in backups])
        for path in manifests:
            records = json.loads(path.read_bytes())
            self.assertEqual(len(records), COUNT)
            self.assertTrue(all(item["mode"] == "copy" and item["github"] for item in records.values()))
        self.assertEqual(self.installed("doctor").count(f"{COUNT}/{COUNT}"), 2)
        self.installed("uninstall")

    def test_pack_and_lifecycle(self):
        data = self.pack()
        files = {item["path"] for item in data["files"]}
        expected = {"LICENSE", "README.md", "package.json", "adapters/clients.json",
                    "requirements.txt", "bin/openx-skill.cjs"}
        expected.update(f"scripts/{s}.py" for s in ("setup", "openx", "catalog", "doctor", "install",
                                          "schedule", "manager", "github_source", "launcher"))
        for pattern in ("*/SKILL.md", "*/agents/openai.yaml", "*/scripts/**/*.py", "*/assets/**/*.md",
                        "*/references/**/*.md", "*/references/**/*.json", "*/references/**/*.tsv"):
            expected.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "skills").glob(pattern))
        self.assertEqual(files, expected)
        self.assertEqual(self.cli("--version").strip(), data["version"])
        self.assertIn("定时更新", self.cli("--help"))
        self.assertFalse(self.home.exists())
        self.cli("--client", "codex", "--client", "cursor", "--client", "claude")
        runtime = self.home / ".config/openx/git/prepush.py"
        self.assertTrue(runtime.is_file())
        # 清空 npx 缓存之后，本地管理器仍应工作。
        shutil.rmtree(self.tmp / "cache")
        self.assertEqual(self.installed("doctor").count(f"{COUNT}/{COUNT}"), 2)
        self.assertIn(data["version"], self.installed("--version"))
        self.assertIn("定时任务", self.installed("schedule", ok=False))
        self.assertIn("缓存", self.cli("--mode", "link", ok=False))
        for name in (".agents", ".claude"):
            folder = self.home / name / "skills"
            docs = list(folder.glob("openx*/SKILL.md"))
            self.assertEqual(len(docs), COUNT)
            self.assertEqual(sum("disable-model-invocation: true" in f.read_text("utf8") for f in docs), COUNT - 7)
            self.assertTrue(all(not f.parent.is_symlink() for f in docs))
        self.installed("uninstall", "--client", "claude")
        self.assertTrue(runtime.is_file())
        self.assertFalse((self.home / ".claude/skills/openx").exists())
        self.installed("uninstall")
        self.assertFalse((self.home / ".config/openx/cli").exists())
        self.assertFalse(list((self.home / ".local/bin").glob("openx*")))
        self.assertFalse(runtime.exists())
        self.assertFalse((self.home / ".agents/skills/openx").exists())
        self.assertIn("无需卸载", self.cli("uninstall"))
        self.assertFalse(list(self.project.iterdir()))

    def test_upgrade_from_another_tarball_and_protect_changes(self):
        self.pack()
        current = self.package
        old = self.tmp / "old"
        with tarfile.open(current) as archive:
            for member in archive:
                self.assertTrue(member.isfile() and (old / member.name).resolve().is_relative_to(old))
                path = old / member.name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.extractfile(member).read())
        source = old / "package"
        manifest = source / "package.json"
        package = json.loads(manifest.read_text("utf8"))
        package["version"] = "0.0.1"
        manifest.write_text(json.dumps(package), encoding="utf8")
        rel = "skills/openx-bro/SKILL.md"
        with (source / rel).open("a", encoding="utf8") as stream:
            stream.write("\nold version\n")
        self.pack(source)
        self.cli("--client", "codex", "--no-hook")
        doc = self.home / ".agents" / rel
        self.assertIn("old version", doc.read_text("utf8"))
        self.package = current
        self.cli("update")
        self.assertNotIn("old version", doc.read_text("utf8"))
        self.assertFalse((self.home / ".config/openx/git/prepush.py").exists())
        doc.write_text("my changes")
        for action in ("update", "uninstall"):
            self.assertIn("本地修改", self.cli(action, ok=False))
            self.assertEqual(doc.read_text(), "my changes")
        self.assertFalse((self.tmp / ".gitconfig").exists())

    def test_preserve_independent_hook_and_unknown_skills(self):
        self.pack()
        self.home.mkdir()
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home),
                        GIT_CONFIG_GLOBAL=str(self.home / ".gitconfig"))
        hook = ROOT / "skills/openx-review/scripts/prepush.py"
        self.cmd(sys.executable, "-ISB", "-X", "utf8", hook, "--install-global",
                 cwd=self.home)
        # 已有的独立钩子和未登记的第三方同名技能均不属于本次安装。
        folder = self.home / ".agents/skills/openx"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("third party")
        self.assertIn("保留原状", self.cli("--client", "codex", ok=False))
        self.assertEqual((folder / "SKILL.md").read_text(), "third party")
        self.cli("--client", "claude")
        self.cli("uninstall")
        self.assertTrue((self.home / ".config/openx/git/prepush.py").is_file())

    def test_schedule_uses_installed_manager(self):
        with patch.object(Path, "home", return_value=self.home):
            name, cmd = schedule.description(github=True)
        self.assertTrue(name.startswith("openx-github-"))
        self.assertEqual(cmd[0], sys.executable)
        self.assertIn(str(self.home / ".config/openx/cli/app/scripts/setup.py"), cmd)
        self.assertEqual(cmd[-3:], ["--github", "update", "--scheduled"])
        self.assertNotIn("npx", " ".join(cmd))
        plist, = schedule.units(name, cmd, True).values()
        self.assertEqual(plistlib.loads(plist)["ProgramArguments"], cmd)
        service, timer = schedule.units(name, cmd, False).values()
        self.assertIn(b"--github", service)
        self.assertIn(b"10:00:00", timer)
        with patch.object(schedule, "run") as run:
            schedule.windows(name, cmd, False)
            env = run.call_args.kwargs["env"]
            self.assertEqual(env["OX_PY"], sys.executable)
            self.assertEqual(env["OX_ARGS"], subprocess.list2cmdline(cmd[1:]))
