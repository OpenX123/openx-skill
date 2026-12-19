"""使用本地裸仓库真实推送，不依赖登录或网络。"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CHECK = Path(__file__).resolve().parents[1] / "skills/openx-review/scripts/prepush.py"


class PrePush(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="openx git ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        home = self.root / "isolated user"
        home.mkdir()
        self.env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=str(home / ".gitconfig"))
        self.runtime = home / ".config/openx/git/prepush.py"
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("init", "-q", "--bare", "../remote.git")
        self.git("remote", "add", "origin", "../remote.git")
        self.hook = self.repo / ".git/hooks/pre-push"
        self.native = subprocess.run(["git", "hook", "list", "pre-push"], env=self.env, cwd=self.repo,
                                     capture_output=True).returncode in (0, 1)

    def cmd(self, *args, success=True, data=""):
        p = subprocess.run(args, cwd=self.repo, env=self.env, capture_output=True, input=data,
                           encoding="utf8", errors="replace", timeout=12)
        self.assertEqual(p.returncode == 0, success, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def git(self, *args, **opts):
        return self.cmd("git", *args, **opts)

    def check(self, *args, **opts):
        return self.cmd(sys.executable, "-ISB", "-X", "utf8", CHECK, *args, **opts)

    def stage(self, path, body="sample\n"):
        (self.repo / path).write_text(body, encoding="utf8", newline="\n")
        self.git("add", "--", path)

    def test_staged_only_scope_and_whitespace(self):
        self.stage("订单 导出.txt", "only-sample  \n")
        self.stage("other.tmp")
        (self.repo / ".env").write_text("ignored")
        before = self.git("diff", "--cached")
        out = self.check("--staged", "--only", "订单 导出.txt", success=False)
        for expected in ("超出任务范围", "other.tmp", "空白", "订单 导出.txt", "临时文件"):
            self.assertIn(expected, out)
        for hidden in (".env", "only-sample"):
            self.assertNotIn(hidden, out)
        self.assertEqual(self.git("diff", "--cached"), before)
        self.check("--staged", "--only", "订单 导出.txt", "other.tmp")

    def test_installed_hook_first_push_and_outgoing_only(self):
        self.stage(".env.example")
        self.git("commit", "-qm", "docs: 添加样例")
        self.check("--install")
        self.check("--install")
        self.git("push", "-u", "origin", "main")
        base = self.git("rev-parse", "HEAD").strip()
        self.stage("debug.log")
        self.git("commit", "-qm", "WIP")
        self.stage(".env", "not-for-display\n")
        out = self.check()
        self.assertIn("草稿", out)
        self.assertNotIn(".env", out)
        out = self.git("push")
        self.assertIn("debug.log", out)
        self.assertNotIn("not-for-display", out)
        self.assertIn("无新增提交", self.check())
        self.assertIn("debug.log", self.check("--base", base))
        self.git("commit", "-qm", "test: 误加本地配置")
        self.git("rm", "-q", ".env")
        self.git("commit", "-qm", "test: 又移除")
        before = self.git("ls-remote", "origin", "refs/heads/main")
        self.assertIn("凭据", self.git("push", success=False))
        self.assertEqual(before, self.git("ls-remote", "origin", "refs/heads/main"))
        self.check("--uninstall")
        self.assertFalse(self.hook.exists())

    def test_crlf_alone_does_not_hide_real_whitespace(self):
        self.git("config", "core.autocrlf", "false")
        self.stage("config.txt", "ok\r\nspace \r\ntab\t\r\nend\r\n")
        out = self.check("--staged")
        self.assertEqual(out.count("检查空白字符"), 2)
        self.assertIn("config.txt:2", out)
        self.assertIn("config.txt:3", out)

    def test_new_branch_conflict_and_multiple_refs(self):
        self.stage("file", "ok\n")
        self.git("commit", "-qm", "docs: 新增文件")
        self.check("--install")
        self.git("push", "origin", "main")
        self.git("switch", "-qc", "topic")
        self.stage("conflict", "<<<<<<< HEAD\n")
        self.assertIn("冲突标记", self.check("--staged", success=False))
        self.git("commit", "-qm", "fix: 演示冲突")
        out = self.git("push", "origin", "main:refs/heads/second", "topic", success=False)
        self.assertIn("冲突标记", out)
        self.assertFalse(self.git("ls-remote", "origin", "refs/heads/topic", "refs/heads/second"))
        zero = "0" * 40
        self.check("--hook", "origin", data=f"(delete) {zero} refs/heads/topic {'a'*40}\n")

    def test_large_stage_and_scope(self):
        self.assertIn("暂存区无改动", self.check("--staged"))
        src = self.repo / "src"
        src.mkdir()
        for n in range(501):
            (src / str(n)).touch()
        self.git("add", "src")
        out = self.check("--staged", "--only", "src")
        self.assertIn("跳过逐行检查", out)
        self.assertLess(len(out.splitlines()), 26)
        self.stage("src-other")
        self.assertIn("超出任务范围", self.check("--staged", "--only", "src", success=False))

    def test_new_branch_excludes_existing_remote_history(self):
        self.stage("old.tmp")
        self.git("commit", "-qm", "docs: base")
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-qc", "topic")
        self.stage("current.txt")
        self.git("commit", "-qm", "docs: new")
        self.check("--install")
        self.assertNotIn("old.tmp", self.git("push", "origin", "topic"))
        self.assertIn("无上游", self.check(success=False))
        self.check("--base", "origin/main", "--only", "current.txt")

    def test_existing_hook_or_redirect_preserved(self):
        self.hook.parent.mkdir(exist_ok=True)
        self.hook.write_bytes(b"existing")
        for option in ("--install", "--uninstall"):
            self.assertIn("保留原状", self.check(option, success=False))
        self.assertEqual(self.hook.read_bytes(), b"existing")
        self.git("config", "core.hooksPath", "../shared")
        self.assertIn("core.hooksPath", self.check("--install", success=False))
        self.assertFalse((self.root / "shared").exists())

    def test_global_existing_and_new_repo(self):
        self.git("config", "--global", "user.name", "Keep me")
        self.check("--install-global")
        self.check("--install-global")
        self.assertFalse(self.hook.exists())
        if self.native:
            self.assertIn("global\topenx-prepush", self.git("hook", "list", "--show-scope", "pre-push"))
            self.assertIn("不重复", self.check("--install", success=False))
        else:
            self.assertIn("兼容转发", self.check("--check-global"))
            self.assertIn("core.hooksPath", self.check("--install", success=False))
        self.stage("debug.log")
        self.git("commit", "-qm", "test: warning")
        self.assertEqual(self.git("push", "origin", "main").count("debug.log"), 1)
        self.git("clone", "-q", "-b", "main", "../remote.git", "../new")
        self.repo = self.root / "new"
        self.git("config", "user.email", "test@example.invalid")
        self.stage(".env")
        self.git("commit", "-qm", "test: private")
        before = self.git("ls-remote", "origin", "refs/heads/main")
        self.assertIn("凭据", self.git("push", success=False))
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/main"), before)
        self.check("--uninstall-global")
        self.check("--uninstall-global")
        self.assertFalse(self.runtime.exists())
        self.assertEqual(self.git("config", "--global", "user.name").strip(), "Keep me")
        self.git("config", "--global", "--get-regexp", r"^hook\.openx-prepush\.", success=False)
        self.git("config", "--global", "--get", "core.hooksPath", success=False)

    def test_global_preserves_hook_input_and_veto(self):
        self.git("config", "core.hooksPath", ".husky")
        hook = self.repo / ".husky/pre-push"
        hook.parent.mkdir()
        body = b'#!/bin/sh\necho "$1" > arguments\ncat > input\necho project-veto >&2\nexit 1\n'
        hook.write_bytes(body)
        hook.chmod(0o755)
        if not self.native:
            self.assertIn("core.hooksPath", self.check("--install-global", success=False))
            self.assertFalse(self.runtime.exists())
            self.assertEqual(hook.read_bytes(), body)
            return
        self.check("--install-global")
        self.stage("debug.log")
        self.git("commit", "-qm", "test: custom hook")
        out = self.git("push", "origin", "main", success=False)
        self.assertIn("debug.log", out)
        self.assertIn("project-veto", out)
        self.assertEqual((self.repo / "arguments").read_text().strip(), "origin")
        self.assertIn(self.git("rev-parse", "HEAD").strip(), (self.repo / "input").read_text())
        self.assertFalse(self.git("ls-remote", "origin", "refs/heads/main"))
        self.check("--uninstall-global")
        self.assertEqual(hook.read_bytes(), body)
        self.assertEqual(self.git("config", "core.hooksPath").strip(), ".husky")

    def test_original_hooks_receive_input_and_preserve_exit_status(self):
        self.hook.parent.mkdir(exist_ok=True)
        before = self.hook.with_name("pre-commit")
        before.write_bytes(b'#!/bin/sh\necho ran > precommit\n')
        self.hook.write_bytes(b'#!/bin/sh\necho "$1" > remote\ncat > refs-sent\nexit 1\n')
        for path in (before, self.hook):
            path.chmod(0o755)
        self.check("--install-global")
        self.stage("debug.log")
        self.git("commit", "-qm", "test: existing")
        self.assertTrue((self.repo / "precommit").exists())
        out = self.git("push", "origin", "main", success=False)
        self.assertIn("debug.log", out)
        self.assertIn(self.git("rev-parse", "HEAD").strip(), (self.repo / "refs-sent").read_text())
        self.assertEqual((self.repo / "remote").read_text().strip(), "origin")
        self.assertFalse(self.git("ls-remote", "origin", "refs/heads/main"))
        self.check("--uninstall-global")
        self.assertTrue(self.hook.exists() and before.exists())

    def test_global_preserves_unmanaged_configuration_and_runtime(self):
        self.git("config", "--global", "hook.openx-prepush.command", "keep")
        for action in ("--install-global", "--uninstall-global"):
            self.assertIn("保留原状", self.check(action, success=False))
        self.assertEqual(self.git("config", "--global", "hook.openx-prepush.command").strip(), "keep")
        self.git("config", "--global", "--unset", "hook.openx-prepush.command")
        self.check("--install-global")
        self.runtime.write_bytes(b"changed")
        for action in ("--install-global", "--uninstall-global"):
            self.assertIn("保留原状", self.check(action, success=False))
            self.assertEqual(self.runtime.read_bytes(), b"changed")

    def test_global_python_aliases_require_same_file(self):
        # 模拟安装入口用 python3，诊断用 python。只替换配置中记录的解释器路径。
        entry = ("import runpy, sys\n"
                 "sys.executable = sys.argv[1]\n"
                 "sys.argv = sys.argv[2:]\n"
                 "runpy.run_path(sys.argv[0], run_name='__main__')")

        def via(path, action, **opts):
            return self.cmd(sys.executable, "-ISB", "-X", "utf8", "-c", entry, path, CHECK, action, **opts)

        python, python3 = self.root / "python", self.root / "python3"
        python3.touch()
        python.hardlink_to(python3)
        via(python3, "--install-global")
        self.assertIn("已同步", via(python, "--check-global"))
        python.unlink()
        python.touch()
        self.assertIn("保留原状", via(python, "--uninstall-global", success=False))
        self.assertTrue(self.runtime.exists())
        via(python3, "--uninstall-global")
