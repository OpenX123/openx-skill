"""项目资料与本地证据的隔离回归，所有写入都在临时目录。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from phase3_cases import candidate, report_dirs

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/setup.py"
WORKSPACE = ROOT / "skills/openx/scripts/workspace.py"
PREPUSH = ROOT / "skills/openx-review/scripts/prepush.py"
PY = [sys.executable, "-ISB", "-X", "utf8"]


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="OpenX 项目 ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.repo = self.base / "项目"
        self.repo.mkdir()
        self.home = self.repo / ".openx"
        self.env = dict(os.environ, HOME=tmp.name, USERPROFILE=tmp.name, GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=str(self.base / "empty.gitconfig"))
        self.git("init", "-q", "-b", "main")

    def call(self, *args, cwd=None, ok=True):
        proc = subprocess.run(args, cwd=cwd or self.repo, env=self.env, capture_output=True,
                              encoding="utf8", errors="replace", timeout=20)
        self.assertEqual(proc.returncode == 0, ok, proc.stdout + proc.stderr)
        return proc.stdout + proc.stderr

    def cli(self, *args, **options):
        return self.call(*PY, WORKSPACE, *args, **options)

    def git(self, *args, **options):
        return self.call("git", *args, **options)

    def put(self, rel, body=""):
        file = self.repo / rel
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(body, encoding="utf8", newline="\n")
        return file

    def test_status_has_no_side_effects_and_init_is_lazy(self):
        sub = self.repo / "app"
        sub.mkdir()
        self.assertIn("尚未建立", self.cli(cwd=sub))
        self.cli("prepare", "../outside", ok=False)
        self.assertFalse(self.home.exists())
        self.cli("init", cwd=sub)
        self.assertEqual([p.name for p in self.home.iterdir()], [".gitignore"])
        self.assertFalse((sub / ".openx").exists())
        self.cli("prepare", "specs")
        self.assertEqual({p.name for p in self.home.iterdir()}, {".gitignore", "specs"})

    def test_cli_uses_project_instead_of_installed_home(self):
        # setup.py 使用同目录里的管理模块，按真实命令方式启动。
        cmd = [sys.executable, "-B", "-X", "utf8", CLI, "--github", "--home", self.base, "workspace"]
        self.call(*cmd, "prepare", "handoffs")
        self.assertTrue((self.home / "handoffs").is_dir())
        self.assertFalse((self.base / ".openx").exists())
        self.assertIn("handoffs", self.call(*cmd))
        self.assertFalse((self.base / ".config/openx").exists())

    def test_ignore_private_only(self):
        custom = self.put(".gitignore", "user-data/\n")
        self.cli("prepare", "evidence")
        self.assertTrue((self.home / "verification/evidence").is_dir())
        for path in ["handoffs", "reviews", "retrospectives", "cache/linked", "output", "scratch",
                     "prototypes", "verification/logs", "verification/topic/evidence", "verification/evidence", "verification/old"]:
            self.git("check-ignore", "-q", "--", f".openx/{path}/item.txt")
        self.git("check-ignore", "-q", "--", ".openx/verification/evidence/README.md")
        for path in ["specs/x.md", "verification/topic/README.md", "domain/glossary.md", "README.md",
                     "decisions/x.md", "tickets/test/tasks.json", "research/report.md", ".gitignore"]:
            self.git("check-ignore", "-q", "--", ".openx/" + path, ok=False)
        self.assertEqual(custom.read_text(), "user-data/\n")
        self.assertEqual(self.git("ls-files"), "")

    def test_index_preserves_manual_content_and_hides_local_data(self):
        old = self.put(".openx/.gitignore", "/extras/\n")
        page = self.put(".openx/README.md", "# 人工索引\n")
        ticket = self.put(".openx/tickets/demo/tasks.json", json.dumps(
            {"tasks": [{"status": "done"}, {"status": "blocked"}]}))
        self.put(".openx/specs/中文 (v2)#.md", "私有正文")
        self.put(".openx/verification/topic/README.md")
        for item in ["handoffs/secret.md", "verification/topic/evidence/README.md",
                     "verification/logs/README.md", "prototypes/secret.md"]:
            self.put(".openx/" + item, "敏感资料")
        self.cli("index")
        self.assertTrue(old.read_text().startswith("/extras/\n"))
        first = page.read_text("utf8")
        self.assertIn("1/2", first)
        self.assertIn("specs/%E4%B8%AD%E6%96%87%20%28v2%29%23.md", first)
        self.assertIn("verification/topic/README.md", first)
        for part in ["私有正文", "敏感资料", "secret", "evidence", "logs"]:
            self.assertNotIn(part, first)
        page.write_text(first + "人工备注\n", encoding="utf8")
        before = (old.read_bytes(), page.read_bytes(), page.stat().st_mtime_ns)
        self.cli("index")
        self.assertEqual(before, (old.read_bytes(), page.read_bytes(), page.stat().st_mtime_ns))
        ticket.write_text('{"tasks":[{"id":"a"}]}', encoding="utf8")
        self.cli("index")
        result = page.read_text("utf8")
        self.assertIn("人工索引", result)
        self.assertIn("人工备注", result)
        self.assertNotIn("1/2", result)
        self.assertIn("1 项", result)

    def test_user_ignored_notes_stay_out_of_shared_index(self):
        self.put(".gitignore", ".openx/research/local-*.md\n")
        self.put(".openx/research/local-私有笔记.md")
        self.put(".openx/research/公开报告.md")
        self.cli("index")
        for text in [self.cli(), (self.home / "README.md").read_text("utf8")]:
            self.assertNotIn("私有笔记", text)
            self.assertIn("公开报告", text)

    def test_old_paths_referenced_without_copy(self):
        old = ["docs/specs/plan.md", "docs/adr/0001-record.md", "GLOSSARY.md", "docs/tickets/x/tasks.json"]
        for rel in old:
            self.put(rel, "{}")
        self.put(".output/secret.md")
        self.cli("index")
        text = (self.home / "README.md").read_text("utf8")
        for rel in old:
            self.assertIn("../" + rel, text)
            self.assertEqual((self.repo / rel).read_text(), "{}")
        self.assertNotIn("secret.md", text)
        self.assertEqual({p.name for p in self.home.iterdir()}, {".gitignore", "README.md"})

    def test_incomplete_markers_and_tracked_files_fail_closed(self):
        ignore = self.put(".openx/.gitignore", "# openx begin\n/custom/\n")
        self.cli("init", ok=False)
        self.assertEqual(ignore.read_text(), "# openx begin\n/custom/\n")
        ignore.write_text("/custom/\n")
        self.put(".openx/handoffs/already-tracked.md")
        self.git("add", "--", ".openx/handoffs/already-tracked.md")
        self.cli("prepare", "handoffs", ok=False)
        self.assertIn("already-tracked", self.git("ls-files"))

    def test_refuse_directory_redirect(self):
        outside = self.base / "outside"
        outside.mkdir()
        if os.name == "nt":
            self.call("cmd.exe", "/d", "/c", "mklink", "/J", self.home, outside)
        else:
            self.home.symlink_to(outside, target_is_directory=True)
        self.cli("index", ok=False)
        self.cli("prepare", "scratch", ok=False)
        self.assertEqual(list(outside.iterdir()), [])

    def test_index_does_not_replace_hardlinks(self):
        other = self.put("notes.md", "outside")
        self.home.mkdir()
        os.link(other, self.home / "README.md")
        self.cli("index", ok=False)
        self.assertEqual(other.read_text(), "outside")

    def test_plain_directory_and_standalone_script(self):
        other = self.base / "without-git"
        other.mkdir()
        tool = self.base / "workspace.py"
        shutil.copyfile(WORKSPACE, tool)
        self.call(*PY, tool, "prepare", "research", "--root", other)
        self.assertTrue((other / ".openx/research").is_dir())
        self.assertFalse(self.home.exists())

    def test_precommit_check_flags_forced_private_evidence(self):
        self.cli("init")
        paths = [".openx/verification/example/evidence/proof.txt", ".openx/verification/example/README.md"]
        for path in paths:
            self.put(path, "sample\n")
        self.git("add", "-f", "--", *paths)
        result = self.call(*PY, PREPUSH, "--staged", "--only", *paths)
        notices = [line for line in result.splitlines() if "临时文件" in line]
        self.assertEqual(len(notices), 1)
        self.assertIn(paths[0], notices[0])
        self.assertNotIn(paths[1], notices[0])

    def test_legacy_inputs_remain_read_only_and_batches_do_not_mix(self):
        old = self.put(".output/openx-phase2/openx-skills.zip")
        self.assertEqual(candidate(self.repo), old)
        new = self.put(".openx/output/openx-phase2/openx-skills.zip")
        self.assertEqual(candidate(self.repo), new)
        prior = self.put(".output/openx-phase3/runs/a.json")
        origin, dest = report_dirs(self.repo)
        self.assertEqual(origin, prior.parents[1])
        self.assertEqual(dest, self.home / "output/openx-phase3/historical")
        current = self.put(".openx/output/openx-phase3/runs/b.json")
        self.assertEqual(report_dirs(self.repo), (current.parents[1], current.parents[1]))

    def test_independent_skills_have_consistent_fallback(self):
        text = (ROOT / "methods/workspace.md").read_text("utf8")
        self.cli("init")
        for rule in (self.home / ".gitignore").read_text().splitlines()[1:-1]:
            self.assertIn(rule + "\n", text)
        self.assertEqual((ROOT / ".openx/.gitignore").read_text(), (self.home / ".gitignore").read_text())
        for entry in (ROOT / "skills").glob("*/SKILL.md"):
            if entry.parent.name not in ("openx-bro", "openx-understand"):
                self.assertEqual((entry.parent / "references/methods/workspace.md").read_text("utf8"), text)
