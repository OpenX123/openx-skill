"""用真实 ZIP、隔离用户和替代的 HTTP 响应验证两个更新渠道。"""
from contextlib import redirect_stderr
import hashlib
from io import BytesIO, StringIO
import json
import os
import shutil
import ssl
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import github_source as github
import install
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
        # 公共样本走模拟的 urllib，避免在 macOS 测试机上发出真实网络请求。
        self.enterContext(patch.object(github, "sys", SimpleNamespace(platform="linux")))
        self.enterContext(patch.object(github, "urlopen", self.respond))

    def respond(self, request, timeout):
        url, _, query = request.full_url.partition("?")
        if url.startswith(github.API + "/"):
            self.assertRegex(query, r"^_=\d+$")
        else:
            self.assertFalse(query)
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

    def run_cli(self, action="install", channel=None, no_hook=True, scheduled=False, local=False):
        return setup.run(SimpleNamespace(action=action, channel=channel, mode=None, no_hook=no_hook,
                         home=self.home, github=True, client=["codex"] if action == "install" else None,
                         local=local, scheduled=scheduled))

    def test_newer_local_trial_waits_for_matching_stable_release(self):
        fixture = self.home / "trial"
        github.local_copy(fixture)
        (fixture / "package.json").write_text(json.dumps({"version": "1.10.0"}), encoding="utf8")
        with patch.object(github, "ROOT", fixture):
            self.run_cli(local=True)
        before = self.state.read_bytes(), self.skill.read_bytes()
        self.version = "v1.9.9"
        with patch.object(manager, "report", return_value=0):
            for scheduled in (False, True):
                self.requests.clear()
                self.assertEqual(self.run_cli("update", scheduled=scheduled), 0)
                self.assertEqual(self.requests, [github.API + "/releases/latest"])
                self.assertEqual(before, (self.state.read_bytes(), self.skill.read_bytes()))

        self.version = "v1.10.0"
        self.zip = archive(version=self.version[1:])
        self.digest = "sha256:" + hashlib.sha256(self.zip).hexdigest()
        self.run_cli("update")
        self.assertEqual(json.loads(self.state.read_bytes())["revision"], self.version)
        self.assertTrue(self.skill.read_text("utf8").endswith("stable\n"))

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

    def manifest(self):
        app = self.home / "package"
        github.local_copy(app)
        return github.runtime_manifest(app)

    def test_release_manifest_avoids_zip_only_when_matching(self):
        # 开发版也要验证正式版路径，使用隔离副本提供合法正式标签。
        fixture = self.home / "stable"
        github.local_copy(fixture)
        (fixture / "package.json").write_text(json.dumps({"version": "2.0.0"}), encoding="utf8")
        self.enterContext(patch.object(github, "ROOT", fixture))
        manifest = self.manifest()
        tag = "v" + json.loads(manifest)["version"]
        release = dict(tag_name=tag, assets=[
            dict(name="openx-installer.zip", digest=self.digest),
            dict(name="openx-runtime.json", digest="sha256:" + hashlib.sha256(manifest).hexdigest())])
        with patch.object(github, "fetch", return_value=json.dumps(release).encode()) as fetch:
            self.run_cli()
            fetch.assert_called_once_with(github.API + "/releases/latest")
        self.assertEqual(json.loads(self.state.read_bytes())["revision"], tag)
        release["assets"][1]["digest"] = "sha256:" + "0" * 64
        with patch.object(github, "fetch", side_effect=[json.dumps(release).encode(), b"invalid"]) as fetch:
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                self.run_cli()
            self.assertTrue(fetch.call_args.args[0].endswith("openx-installer.zip"))

    def test_api_unavailable_requires_verified_install(self):
        failure = github.NetworkError("限额")
        with patch.object(github, "fetch", side_effect=[failure, b"wrong"]):
            with self.assertRaisesRegex(ValueError, "不一致"):
                self.run_cli()
        self.assertFalse(self.state.exists())
        with patch.object(github, "fetch", side_effect=[failure, self.manifest()]):
            self.run_cli()
        saved = self.state.read_bytes()
        for scheduled in (False, True):
            with patch.object(github, "fetch", side_effect=failure) as fetch:
                with self.assertRaises(github.NetworkError):
                    self.run_cli("update", scheduled=scheduled)
                self.assertEqual(fetch.call_count, 1)
                self.assertEqual(saved, self.state.read_bytes())

    def test_macos_uses_system_curl_first_without_retry_noise(self):
        def curl(args, **kwargs):
            self.assertEqual(args[:2], ["/usr/bin/curl", "--disable"])
            self.assertNotIn("--insecure", args)
            self.assertNotIn("-k", args)
            for key in ("--proto", "--proto-redir"):
                self.assertEqual(args[args.index(key) + 1], "=https")
            self.assertEqual(args[args.index("--max-filesize") + 1], str(github.LIMIT))
            url, _, query = args[-1].partition("?")
            if url.startswith(github.API + "/"):
                self.assertRegex(query, r"^_=\d+$")
            else:
                self.assertFalse(query)
            Path(args[args.index("--output") + 1]).write_bytes(self.fetch(url))
            return SimpleNamespace(returncode=0)
        with patch.object(github.sys, "platform", "darwin"), \
                patch.object(github, "urlopen", side_effect=AssertionError("不应先调用 Python 下载")), \
                patch.object(github.subprocess, "run", side_effect=curl), redirect_stderr(StringIO()) as err:
            self.run_cli()
            with patch.object(manager, "report", return_value=0):
                self.assertEqual(self.run_cli("update"), 0)
            self.run_cli("update", scheduled=True)
            self.assertEqual(len(self.requests), 4)
            self.run_cli("update", "latest")
            self.assertEqual(len(self.requests), 6)
            self.assertEqual(err.getvalue(), "")

    def test_macos_download_errors_are_not_retried_or_hidden(self):
        with patch.object(github.sys, "platform", "darwin"), \
                patch.object(github, "urlopen", side_effect=AssertionError("不能绕过系统校验")), \
                patch.object(github.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "HTTPS"):
                github.fetch("http://example.invalid")
            run.assert_not_called()
            for code, status, message in [(60, b"000", "macOS 证书校验失败"), (77, b"000", "证书"),
                                          (28, b"000", "超时"), (22, b"429", "限额"),
                                          (22, b"404", "HTTP 404"), (63, b"200", "大小限制")]:
                run.return_value = SimpleNamespace(returncode=code, stdout=status)
                with self.assertRaisesRegex(ValueError if code == 63 else github.NetworkError, message):
                    github.fetch(github.API)

    def test_macos_rate_limit_only_uses_final_response(self):
        def curl(args, **kwargs):
            path = Path(args[args.index("--dump-header") + 1])
            path.write_bytes(b"HTTP/2 302\r\nRetry-After: 3\r\n\r\nHTTP/2 403\r\n" + last + b"\r\n\r\n")
            return SimpleNamespace(returncode=22, stdout=b"403")
        with patch.object(github.sys, "platform", "darwin"), \
                patch.object(github.subprocess, "run", side_effect=curl):
            for last, message in [(b"x-ratelimit-remaining: 0", "限额"), (b"Retry-After: 60", "限额"),
                                  (b"x-ratelimit-remaining: 10", "HTTP 403")]:
                with self.assertRaisesRegex(github.NetworkError, message):
                    github.fetch(github.API)

    def test_macos_missing_curl_uses_verified_python(self):
        with patch.object(github.sys, "platform", "darwin"), \
                patch.object(github.subprocess, "run", side_effect=FileNotFoundError()):
            self.assertEqual(github.resolve("stable")[0], self.version)
            with patch.object(github, "urlopen", side_effect=URLError(ssl.SSLCertVerificationError())):
                with self.assertRaisesRegex(github.NetworkError, "证书校验失败"):
                    github.fetch(github.API)

    def test_network_diagnostics(self):
        for error, message in [(URLError(TimeoutError()), "超时"), (URLError("offline"), "DNS"),
                               (HTTPError("", 429, "", {}, None), "限额"),
                               (HTTPError("", 403, "", {"X-RateLimit-Remaining": "0"}, None), "限额"),
                               (HTTPError("", 403, "", {}, None), "HTTP 403"),
                               (URLError(ssl.SSLCertVerificationError()), "证书")]:
            with patch.object(github, "urlopen", side_effect=error):
                with self.assertRaisesRegex(github.NetworkError, message):
                    github.fetch(github.API)
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            github.fetch("http://example.invalid")

    def dev_link(self):
        root = self.skill.parent.parent
        dev = self.home / "dev"
        for name in ("scripts/install.py", "adapters/clients.json"):
            (dev / name).parent.mkdir(parents=True)
            shutil.copyfile(ROOT / name, dev / name)
        name = "openx-grill"
        source = dev / "skills" / name
        shutil.copytree(ROOT / "skills" / name, source)
        install.deploy("install", [root], [name], source=source.parent, mode="link")
        return root / name, root / ".openx-install.json"

    def interactive(self, answer, **kwargs):
        with patch.object(sys.stdin, "isatty", return_value=True), \
                patch.object(sys.stdout, "isatty", return_value=True), patch("builtins.input", return_value=answer):
            return self.run_cli(**kwargs)

    def test_keep_cancel_and_confirm(self):
        path, manifest = self.dev_link()
        saved = manifest.read_bytes()
        for answer in ("", "2", "3", "invalid"):
            self.interactive(answer)
            self.assertEqual(saved, manifest.read_bytes())
            self.assertTrue(install.link(path))
            self.assertFalse(self.state.exists())
            self.assertFalse(self.requests)
        self.interactive("1")
        self.assertFalse(install.link(path))
        self.assertTrue(self.state.exists())

    def test_protect_modified_or_replaced_link(self):
        path, manifest = self.dev_link()
        extra = path / "notes.txt"
        extra.write_bytes(b"local")
        with self.assertRaisesRegex(ValueError, "本地修改"):
            self.interactive("1")
        self.assertEqual(extra.read_bytes(), b"local")
        extra.unlink()
        entry = json.loads(manifest.read_bytes())
        entry[path.name]["target"] = str(self.home)
        manifest.write_text(json.dumps(entry), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "链接已被替换"):
            self.interactive("1")
        self.assertTrue(install.link(path))
        self.assertFalse(self.requests)

    def test_migration_activation_failure_restores_links(self):
        path, manifest = self.dev_link()
        saved = path.resolve(), manifest.read_bytes()
        with patch.object(manager, "hook", side_effect=["未安装", ValueError("hook failed")]), \
                patch.object(manager.shutil, "which", return_value="git"):
            with self.assertRaisesRegex(ValueError, "hook failed"):
                self.interactive("1", no_hook=False)
        self.assertTrue(install.link(path))
        self.assertEqual(saved, (path.resolve(), manifest.read_bytes()))
        self.assertFalse(self.state.exists())
        self.assertFalse(self.skill.exists())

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

    @unittest.skipUnless(os.name == "nt", "Windows PATH")
    def test_transient_path_does_not_hide_missing_user_path(self):
        folder = str(launcher.command_path().parent)
        with patch.dict(os.environ, PATH=folder), patch.object(launcher, "windows_path") as persist:
            launcher.configure_path()
            persist.assert_called_once_with(folder, False)
