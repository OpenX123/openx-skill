"""离线验收。在临时目录创建全部安装和 Git 样本。"""
import csv
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import yaml
from live_triggers import main as live_main, observe

ROOT = Path(__file__).resolve().parents[1]
GROUPS = json.loads((ROOT / "skills/openx/references/release.json").read_bytes())
ENTRIES = {n for group in GROUPS.values() for n in group}
COUNT = len(ENTRIES)
sys.path.insert(0, str(ROOT / "scripts"))
from catalog import catalog, check_skill, SOURCE
from install import deploy, digest, link

CLI = ROOT / "scripts/openx.py"
CREATE = SOURCE / "openx-verify/scripts/create.py"
STATE = SOURCE / "openx-handoff/scripts/state.py"
TASK = SOURCE / "openx-tickets/scripts/check.py"
AUTO = {"openx-" + name for name in ("grill", "spec", "tickets", "handoff", "bro", "review", "reflect")}


class OpenX(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.dest = self.home / "skills"

    def run_py(self, *args, ok=True):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", *args], cwd=self.home,
                                capture_output=True, encoding="utf-8", timeout=45)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout if ok else result.stderr

    def test_catalog_and_generated_policy(self):
        items = catalog()
        self.assertEqual(set(items), ENTRIES)
        self.assertIn("openx-debug", items)
        self.assertNotIn("openx-correct", items)
        self.assertEqual({k for k, v in items.items() if v["metadata"]["trigger"] == "intent"}, AUTO)
        self.assertIn("references/workflow.md", (SOURCE / "openx/SKILL.md").read_text("utf-8"))
        self.assertIn("否定", (SOURCE / "openx-bro/SKILL.md").read_text("utf-8"))

    def assert_balanced(self, root):
        codex, claude = set(), set()
        for folder in root.glob("openx*"):
            skill = check_skill(folder, distributed=True)
            ui = yaml.safe_load((folder / "agents/openai.yaml").read_text(encoding="utf-8"))
            self.assertEqual(ui["interface"]["display_name"], folder.name)
            self.assertEqual(ui["interface"]["short_description"], skill["metadata"].get("short", skill["description"]))
            if ui["policy"]["allow_implicit_invocation"]:
                codex.add(folder.name)
            if not skill.get("disable-model-invocation"):
                claude.add(folder.name)
        self.assertEqual(codex, AUTO)
        self.assertEqual(claude, AUTO)

    def test_balanced_links_and_update(self):
        deploy("install", [self.dest], catalog(), "link")
        self.assert_balanced(self.dest)
        self.assertTrue(link(self.dest / "openx"))
        deploy("update", [self.dest], catalog())
        self.assert_balanced(self.dest)

    def test_debug_replaces_only_owned_entry_and_rolls_back(self):
        old = self.dest / "openx-correct"
        new = self.dest / "openx-debug"
        old.mkdir(parents=True)
        (old / "SKILL.md").write_bytes(b"old")
        manifest = self.dest / ".openx-install.json"
        manifest.write_text(json.dumps({old.name: dict(mode="copy", sha256=digest(old), github="v1.2.2")}))
        saved = manifest.read_bytes()

        def update(finish=None):
            deploy("update", [self.dest], [new.name], github_version="test", finish=finish)

        def fail():
            raise RuntimeError("activation")

        with self.assertRaisesRegex(RuntimeError, "activation"):
            update(fail)
        self.assertTrue(old.exists())
        self.assertFalse(new.exists())
        self.assertEqual(saved, manifest.read_bytes())
        (old / "SKILL.md").write_bytes(b"edited")
        with self.assertRaisesRegex(ValueError, "本地修改"):
            update()
        (old / "SKILL.md").write_bytes(b"old")
        new.mkdir()
        with self.assertRaisesRegex(ValueError, "同名冲突"):
            update()
        new.rmdir()
        update()
        self.assertFalse(old.exists())
        self.assertEqual(list(json.loads(manifest.read_bytes())), [new.name])
        self.assertTrue(check_skill(new, distributed=True)["disable-model-invocation"])

    def test_observer_distinguishes_cache_path_from_skill(self):
        item = {"type": "command_execution", "command":
                r"Get-Content C:\github\openx-skill\.openx\cache\linked\hash\openx-tdd\SKILL.md"}
        _, selected, _, _ = observe("codex", json.dumps({"type": "item.completed", "item": item}))
        self.assertEqual(selected, ["openx-tdd"])
        item["command"] = "cat /skills/openx-maintain-verify/SKILL.md"
        _, selected, _, _ = observe("codex", json.dumps({"type": "item.completed", "item": item}))
        self.assertEqual(selected, ["openx-maintain-verify"])
        event = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"skill": "openx-review"}},
            {"type": "tool_use", "name": "Read", "input": {"file_path": "/skills/openx-review/references/risk.md"}},
            {"type": "tool_use", "name": "Skill", "input": {"skill": "openx-reflect"}},
        ]}}
        _, selected, _, _ = observe("claude", json.dumps(event))
        self.assertEqual(selected, ["openx-reflect", "openx-review"])

    def test_live_probe_reports_missed_intent(self):
        with patch.object(sys, "argv", ["live_triggers.py", "codex", "grill", "manual"]), \
                patch("live_triggers.probe") as probe, patch("builtins.print"):
            probe.side_effect = [{"verdict": "未观测到指定技能"}, {"verdict": "符合调用预期"}]
            self.assertEqual(live_main(), 1)
            probe.side_effect = [{"verdict": "符合调用预期"}, {"verdict": "点名请核对响应"}]
            self.assertEqual(live_main(), 0)

    def test_previous_copy_moves_to_balanced(self):
        # 模拟旧版已允许自动选择 TDD 的独立副本，按常规 update 迁移。
        checkout = self.home / "old"
        old = checkout / "openx-tdd"
        shutil.copytree(SOURCE / old.name, old)
        md = old / "SKILL.md"
        md.write_text(md.read_text(encoding="utf-8").replace("trigger: context", "trigger: intent"),
                      encoding="utf-8")
        config = old / "agents/openai.yaml"
        config.write_text(config.read_text(encoding="utf-8").replace("invocation: false", "invocation: true"),
                          encoding="utf-8")
        deploy("install", [self.dest], [old.name], "copy", checkout)
        self.assertNotIn("disable-model-invocation", check_skill(self.dest / old.name))
        deploy("update", [self.dest], [old.name])
        self.assertTrue(check_skill(self.dest / old.name, distributed=True)["disable-model-invocation"])

    def test_manual_flag_missing_from_distribution(self):
        deploy("install", [self.dest], ["openx-tdd"], "copy")
        md = self.dest / "openx-tdd/SKILL.md"
        md.write_text(md.read_text(encoding="utf-8").replace("disable-model-invocation: true\n", ""), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "手动触发策略错误"):
            check_skill(md.parent, distributed=True)

    def test_source_and_interface_language(self):
        for path, key in (("SKILL.md", "description"), ("agents/openai.yaml", "short_description"),
                          ("agents/openai.yaml", "default_prompt"), ("agents/openai.yaml", "display_name")):
            with self.subTest(key=key):
                folder = self.home / key / "openx-bro"
                shutil.copytree(SOURCE / folder.name, folder)
                f = folder / path
                if key == "description":
                    data, body = f.read_text(encoding="utf-8").rsplit("---", 1)
                    header = yaml.safe_load(data)
                    header[key] = "English placeholder 中"
                    text = "---\n" + yaml.safe_dump(header, allow_unicode=True) + "---" + body
                else:
                    ui = yaml.safe_load(f.read_text(encoding="utf-8"))
                    ui["interface"][key] = "English placeholder 中"
                    text = yaml.safe_dump(ui, allow_unicode=True)
                f.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, key):
                    check_skill(folder)

    def test_portable_client_copy(self):
        self.run_py(CLI, "install", "--all", "--mode", "copy", "--client", "codex",
                    "--client", "cursor", "--client", "claude", "--home", self.home)
        for parent in (".agents", ".claude"):
            installed = self.home / parent / "skills"
            self.assertEqual(len(list(installed.glob("*/SKILL.md"))), COUNT)
            self.assert_balanced(installed)
            for folder in installed.glob("openx*"):
                self.assertFalse(link(folder))
                check_skill(folder, distributed=True)
            self.assertIn("给定条件", (installed / "openx-spec/assets/spec.md").read_text(encoding="utf-8"))
        self.assertFalse((self.home / ".cursor").exists())

    def test_copy_without_checkout(self):
        checkout = self.home / "checkout"
        shutil.copytree(SOURCE, checkout)
        deploy("install", [self.dest], ["openx-spec", "openx-grill"], "copy", checkout)
        checkout.rename(self.home / "hidden")
        for name in ("openx-spec", "openx-grill"):
            check_skill(self.dest / name)

    def test_archive(self):
        path = self.home / "portable.zip"
        self.run_py(CLI, "pack", path)
        with ZipFile(path) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("LICENSE"), (ROOT / "LICENSE").read_bytes())
            self.assertTrue(all(x == "LICENSE" or x.startswith("skills/openx") for x in archive.namelist()))
            self.assertFalse(any("__pycache__" in x or ".openx-install" in x for x in archive.namelist()))
            archive.extractall(self.home)
        folders = list(self.dest.iterdir())
        self.assertEqual(len(folders), COUNT)
        self.assert_balanced(self.dest)
        for folder in folders:
            check_skill(folder, distributed=True)
        self.run_py(CLI, "pack", path, ok=False)

    def test_legacy_client_and_lost_link(self):
        prior = self.home / ".cursor/skills/openx-grill"
        prior.mkdir(parents=True)
        self.assertIn("同名", self.run_py(CLI, "install", "openx-grill", "--client", "codex",
                                         "--home", self.home, ok=False))
        deploy("install", [self.dest], ["openx-grill"], "link")
        path = self.dest / "openx-grill"
        path.rename(self.home / "saved-link")
        path.mkdir()
        with self.assertRaisesRegex(ValueError, "链接已被替换"):
            deploy("remove", [self.dest], ["openx-grill"])
        self.assertTrue(path.is_dir())

    def test_group_link_update_and_removal(self):
        self.run_py(CLI, "install", "--group", "design", "--target", self.dest)
        folders = list(self.dest.glob("openx*"))
        self.assertEqual(len(folders), len(GROUPS["design"]))
        self.assertTrue(all(link(d) for d in folders))
        self.run_py(CLI, "update", "--target", self.dest)
        self.run_py(CLI, "remove", "--all", "--target", self.dest)
        self.assertEqual(list(self.dest.iterdir()), [])
        for folder in folders:
            self.assertTrue((SOURCE / folder.name / "SKILL.md").is_file())

    def test_selected_update_and_conflict(self):
        source = self.home / "repo"
        names = ["openx-bro", "openx-grill"]
        for name in names:
            shutil.copytree(SOURCE / name, source / name)
        deploy("install", [self.dest], names, "copy", source)
        mine = self.dest / names[1] / "my.md"
        mine.write_text("keep")
        for name in names:
            (source / name / "references/change.md").write_text("next")
        before = digest(self.dest)
        with self.assertRaisesRegex(ValueError, "本地修改"):
            deploy("update", [self.dest], names, source=source)
        self.assertEqual(before, digest(self.dest))
        deploy("update", [self.dest], names[:1], source=source)
        self.assertTrue((self.dest / names[0] / "references/change.md").is_file())
        self.assertFalse((self.dest / names[1] / "references/change.md").exists())
        self.assertEqual(mine.read_text(), "keep")
        with self.assertRaisesRegex(ValueError, "本地修改"):
            deploy("remove", [self.dest], names)

    def test_refuse_existing_unmanaged_and_traversal(self):
        (self.dest / "openx-review").mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "冲突"):
            deploy("install", [self.dest], ["openx-review"])
        self.assertIn("未知技能", self.run_py(CLI, "install", "../outside", "--target", self.dest, ok=False))
        self.assertFalse((self.home / "outside").exists())

    def test_rollback_across_clients(self):
        other = self.home / "z"
        names = ["openx-bro", "openx-grill"]
        deploy("install", [self.dest, other], names, "copy")
        original = [digest(p) for p in (self.dest, other)]
        rename = Path.rename

        def interrupted(path, to):
            if to == other / "openx-grill" and path.name == "openx-grill":
                raise OSError("模拟中断")
            return rename(path, to)

        with patch.object(Path, "rename", interrupted), self.assertRaisesRegex(OSError, "模拟中断"):
            deploy("install", [self.dest, other], names, "link")
        self.assertEqual(original, [digest(p) for p in (self.dest, other)])

    def test_create_verify_skill(self):
        data = dict(slug="orders", app="订单", surface="CSV 下载", launch="运行 python app.py",
                    ready="确认首行包含 id", drive="从第二页导出", evidence="核对全部二十三条", cleanup="关闭本次实例")
        src = self.home / "input.json"
        src.write_text(json.dumps(data))
        self.run_py(CREATE, src, self.dest)
        folder = self.dest / "verify-orders"
        fields = check_skill(folder)
        self.assertIn("CSV", fields["description"])
        self.run_py(CREATE, src, self.dest, ok=False)
        path = folder / "SKILL.md"
        path.write_text(path.read_text(encoding="utf-8").replace(fields["description"], "English only"),
                        encoding="utf-8")
        self.assertIn("description", self.run_py(CLI, "check", folder, ok=False))
        data.update(slug="other", ready="检查 token=pretend")
        src.write_text(json.dumps(data))
        self.assertIn("凭据", self.run_py(CREATE, src, self.dest, ok=False))
        self.assertFalse((self.dest / "verify-other").exists())

    def test_task_graph(self):
        file = self.home / "tasks.json"
        jobs = [{"id": "T1", "depends": [], "covers": ["A1"]},
                {"id": "T2", "depends": ["T1"], "covers": ["A2"]}]
        data = dict(tasks=jobs, acceptance=["A1", "A2"])
        file.write_text(json.dumps(data))
        self.assertIn("第 2 批 T2", self.run_py(TASK, file))
        for key, message in (("T2", "循环"), ("T3", "缺少")):
            jobs[0]["depends"] = [key]
            file.write_text(json.dumps(data))
            self.assertIn(message, self.run_py(TASK, file, ok=False))
        data["acceptance"].append("A3")
        file.write_text(json.dumps(data))
        self.assertIn("遗漏", self.run_py(TASK, file, ok=False))

    def test_handoff_unborn_and_dirty(self):
        def git(*args):
            return subprocess.run(["git", *args], cwd=self.home, capture_output=True, check=True)
        git("init", "-b", "main")
        file = self.home / "work.txt"
        file.write_text("private-value")
        first = self.run_py(STATE)
        self.assertNotIn("private-value", first)
        git("add", "work.txt")
        staged = json.loads(self.run_py(STATE))
        self.assertNotEqual(json.loads(first)["改动指纹"], staged["改动指纹"])
        file.write_text("other")
        current = json.loads(self.run_py(STATE))
        self.assertNotEqual(current["改动指纹"], staged["改动指纹"])
        self.assertEqual(current["分支"], "main")
        self.assertEqual(current["提交"], "无提交")
        self.assertEqual(file.read_text(), "other")

    def test_real_csv_counterexample(self):
        app = self.home / "export.py"
        bad = (ROOT / "tests/fixtures/export.py").read_text(encoding="utf-8")
        def page(num):
            rows = list(csv.reader(io.StringIO(self.run_py(app, str(num)))))
            self.assertEqual(rows[0], ["id"])
            return [int(r[0]) for r in rows[1:]]
        app.write_text(bad, encoding="utf-8")
        self.assertEqual(page(2), list(range(11, 21)))
        app.write_text(bad.replace("eligible[(page - 1) * 10:page * 10]", "eligible"), encoding="utf-8")
        for i in (1, 2, 3, 99):
            self.assertEqual(page(i), list(range(1, 24)))


if __name__ == "__main__":
    unittest.main()
