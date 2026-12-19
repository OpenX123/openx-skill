"""用真实 ZIP、隔离用户和替代的 HTTP 响应验证两个更新渠道。"""
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import github_source as github
import launcher
import manager
import setup


def archive(prefix="", text="stable", version="1.2.0"):
    data = BytesIO()
    with ZipFile(data, "w", compression=ZIP_DEFLATED) as z:
        for name in github.TOOLS:
            if name == "package.json":
                z.writestr(prefix + name, json.dumps({"version": version}))
            else:
                z.write(ROOT / name, prefix + name)
        for path in sorted((ROOT / "skills").rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            name = path.relative_to(ROOT).as_posix()
            body = path.read_bytes()
            if name == "skills/openx-bro/SKILL.md":
                body += ("\n" + text + "\n").encode()
            z.writestr(prefix + name, body)
    return data.getvalue()


class Github(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="openx-test ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "用户 A"
        self.state = self.home / ".config/openx/cli/state.json"
        self.skill = self.home / ".agents/skills/openx-bro/SKILL.md"
        self.version = "v1.2.0"
        self.sha = "a" * 40
        self.zip = archive()
        self.digest = "sha256:" + hashlib.sha256(self.zip).hexdigest()
        self.requests = []
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)))
        self.enterContext(patch.object(github, "urlopen", self.respond))

    def respond(self, request, timeout):
        url = request.full_url
        headers = {key.lower(): value for key, value in request.header_items()}
        expected = "no-cache" if url.startswith(github.API + "/") else None
        self.assertEqual(headers.get("cache-control"), expected)
        response = BytesIO(self.fetch(url))
        response.geturl = lambda: url
        return response

    def fetch(self, url):
        self.requests.append(url)
        if url == github.API + "/releases/latest":
            return json.dumps(dict(tag_name=self.version, assets=[
                dict(name="openx-installer.zip", digest=self.digest)])).encode()
        if url == github.API + "/git/ref/heads/main":
            return json.dumps({"object": {"sha": self.sha, "type": "commit"}}).encode()
        if url == f"https://codeload.github.com/{github.REPO}/zip/{self.sha}":
            return archive(f"openx-skill-{self.sha}/", text="main")
        if url == f"https://github.com/{github.REPO}/releases/download/{self.version}/openx-installer.zip":
            return self.zip
        raise AssertionError(url)

    def run_cli(self, action="install", channel=None, no_hook=True, scheduled=False):
        return setup.run(SimpleNamespace(action=action, channel=channel, mode=None, no_hook=no_hook,
                         home=self.home, github=True, client=["codex"] if action == "install" else None,
                         local=False, scheduled=scheduled))

    def test_persistent_channels_and_unchanged_timer(self):
        self.run_cli()
        self.assertTrue(self.skill.read_text("utf8").endswith("stable\n"))
        self.assertIn("v1.2.0", self.state.read_text("utf8"))
        self.run_cli("update", "latest")
        self.assertTrue(self.skill.read_text("utf8").endswith("main\n"))
        self.assertIn(self.sha, self.state.read_text("utf8"))
        self.requests.clear()
        self.run_cli("update", scheduled=True)
        self.assertEqual(self.requests, [github.API + "/git/ref/heads/main"])
        self.sha = "b" * 40
        self.run_cli("update", scheduled=True)
        self.assertIn(self.sha, self.state.read_text("utf8"))
        self.run_cli("update", "stable")
        self.assertTrue(self.skill.read_text("utf8").endswith("stable\n"))
        self.assertFalse((self.home / ".config/openx/git/prepush.py").exists())

    def test_first_release_keeps_current_manager(self):
        self.version = "v1.0.0"
        legacy = BytesIO()
        with ZipFile(BytesIO(self.zip)) as package, ZipFile(legacy, "w") as old:
            for name in package.namelist():
                if name.startswith("skills/"):
                    old.writestr(name, package.read(name))
        self.zip = legacy.getvalue()
        self.digest = "sha256:" + hashlib.sha256(self.zip).hexdigest()
        self.run_cli()
        self.assertEqual((self.state.parent / "app/scripts/manager.py").read_bytes(),
                         (ROOT / "scripts/manager.py").read_bytes())
        self.assertTrue(self.skill.read_text("utf8").endswith("stable\n"))

    @unittest.skipIf(os.name == "nt", "POSIX shell")
    def test_real_shell_command_and_profile_cleanup(self):
        env = dict(os.environ, SHELL="/bin/sh")
        env["PATH"] = os.pathsep.join(p for p in os.get_exec_path() if p != str(self.home / ".local/bin"))
        subprocess.run([sys.executable, "-B", "-X", "utf8", ROOT / "scripts/setup.py",
                        "--github", "--local", "--client", "claude", "--no-hook"], env=env, check=True)
        profile = self.home / ".profile"
        self.assertIn(".local/bin", profile.read_text())
        subprocess.run(["/bin/sh", "-ec", '. "$HOME/.profile"; openx doctor; openx uninstall'],
                       env=env, cwd=self.home, check=True)
        self.assertFalse(launcher.command_path().exists())
        self.assertNotIn(".local/bin", profile.read_text())

    def test_bad_digest_and_failed_activation_roll_back(self):
        self.run_cli(channel="latest")
        saved = (self.state.read_bytes(), self.skill.read_bytes(), launcher.command_path().read_bytes())
        self.zip += b"tampered"
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.run_cli("update", "stable")
        self.zip = archive()
        self.digest = "sha256:" + hashlib.sha256(self.zip).hexdigest()
        with patch.object(manager, "hook", side_effect=["未安装", ValueError("hook failed")]), \
                patch.object(manager.shutil, "which", return_value="git"):
            with self.assertRaisesRegex(ValueError, "hook failed"):
                self.run_cli("install", "stable", no_hook=False)
        self.assertEqual(saved, (self.state.read_bytes(), self.skill.read_bytes(), launcher.command_path().read_bytes()))
        with patch.object(github, "fetch", side_effect=OSError("offline")):
            with self.assertRaisesRegex(OSError, "offline"):
                self.run_cli("update")
        self.assertEqual(self.state.read_bytes(), saved[0])

    def test_refuse_unowned_or_changed_command(self):
        path = launcher.command_path()
        path.parent.mkdir(parents=True)
        path.write_bytes(b"other tool")
        with self.assertRaisesRegex(ValueError, "保留原状"):
            self.run_cli()
        self.assertFalse(self.skill.exists())
        self.assertEqual(path.read_bytes(), b"other tool")
        path.unlink()
        self.run_cli()
        path.write_bytes(b"my edit")
        with self.assertRaisesRegex(ValueError, "保留原状"):
            self.run_cli("uninstall")
        self.assertTrue(self.skill.exists())
        self.assertEqual(path.read_bytes(), b"my edit")

    def test_reject_traversal_and_invalid_release(self):
        data = BytesIO()
        with ZipFile(data, "w") as z:
            z.writestr("skills/../../outside", b"no")
        raw = data.getvalue()
        with self.assertRaisesRegex(ValueError, "路径"):
            github.extract(raw, self.home, self.version, "sha256:" + hashlib.sha256(raw).hexdigest())
        self.assertFalse((self.home.parent / "outside").exists())
        self.version = "v1.2.0-beta"
        with self.assertRaisesRegex(ValueError, "正式"):
            self.run_cli()

    def test_shell_path_preserves_user_edits(self):
        file = self.home / ".zshrc"
        file.parent.mkdir()
        file.write_bytes(b"# before")
        self.assertEqual(launcher.shell_path(".zshrc", False), ".zshrc")
        self.assertIsNone(launcher.shell_path(".zshrc", False))
        with file.open("ab") as stream:
            stream.write(b"\n# after\n")
        launcher.shell_path(".zshrc", True)
        self.assertEqual(file.read_bytes(), b"# before\n# after\n")
