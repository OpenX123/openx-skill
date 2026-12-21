"""离线检查独立包、升级、功能地图和任务图，不访问真实用户目录。"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from catalog import LEGACY_NAMES, SOURCE, catalog, check_skill
from install import deploy, digest, full_install

NEW = {"openx-" + name for name in ("domain", "research", "prototype", "implement", "maintain-verify", "prevent")}
CREATE = SOURCE / "openx-verify/scripts/create.py"
AUDIT = SOURCE / "openx-maintain-verify/scripts/audit.py"
TASKS = SOURCE / "openx-tickets/scripts/check.py"


class PhaseTwo(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="OpenX 中文 "))).resolve()
        self.dest = self.home / ".agents/skills"
        self.manifest = self.dest / ".openx-install.json"

    def call(self, *args, fails=False):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", *args],
                                cwd=self.home, capture_output=True, encoding="utf8", timeout=60)
        text = result.stdout + result.stderr
        self.assertEqual(result.returncode != 0, fails, text)
        return text

    def test_catalog_sources_and_copy(self):
        items = catalog()
        self.assertEqual(set(items), LEGACY_NAMES | NEW)
        self.assertTrue(all(items[n]["metadata"]["trigger"] == "manual" for n in NEW))
        self.call(ROOT / "tools/upstream.py")
        dest = self.dest / "openx"
        shutil.copytree(SOURCE / "openx", dest)
        check_skill(dest)
        page = dest / "references/methods/tdd.md"
        page.write_text("[失效链接](missing.md#test)", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "无效引用"):
            check_skill(dest)
        outside = dest.parent / "outside.md"
        outside.touch()
        page.write_text("[越界](../../../outside.md)", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "无效引用"):
            check_skill(dest)
        page.write_text("已恢复", encoding="utf8")
        (dest / "lost.md").touch()
        with self.assertRaisesRegex(ValueError, "未声明"):
            check_skill(dest)

    def test_upgrade_conflict_rollback_and_subset(self):
        current = catalog()
        deploy("install", [self.dest], LEGACY_NAMES, "copy")
        records = json.loads(self.manifest.read_bytes())
        self.assertFalse(full_install(records, False))  # 明确逐项挑选，恰好 16 项
        records["openx"].pop("suite")
        self.assertTrue(full_install(records, False))
        self.assertFalse(full_install(records, True))
        self.manifest.write_text(json.dumps(records), encoding="utf8")
        original = digest(self.dest)
        other = self.home / ".cursor/skills/openx-domain"
        other.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "同名"):
            deploy("update", [self.dest], current)
        self.assertEqual(digest(self.dest), original)
        other.rmdir()

        def fail():
            raise RuntimeError("模拟激活失败")

        with self.assertRaisesRegex(RuntimeError, "激活"):
            deploy("update", [self.dest], current, finish=fail)
        self.assertEqual(digest(self.dest), original)
        deploy("update", [self.dest], current)
        self.assertEqual(json.loads(self.manifest.read_bytes())["openx"]["suite"], sorted(current))
        with self.assertRaisesRegex(ValueError, "降级"):
            deploy("install", [self.dest], dict.fromkeys(LEGACY_NAMES))
        deploy("remove", [self.dest], NEW)
        deploy("update", [self.dest], current)
        self.assertEqual(set(json.loads(self.manifest.read_bytes())), LEGACY_NAMES)

    def test_map_requires_full_evidence(self):
        data = json.loads((SOURCE / "openx-verify/references/example.json").read_bytes())
        src = self.home / "input.json"
        src.write_text(json.dumps(data), encoding="utf8")
        self.call(CREATE, src, self.dest)
        folder = self.dest / "verify-orders"
        check_skill(folder)
        self.assertIn("未验证行为", self.call(AUDIT, folder))
        run = self.home / "run.json"
        records = json.loads((SOURCE / "openx-maintain-verify/references/run.json").read_bytes())
        run.write_text(json.dumps(records))
        self.assertIn("证据缺失", self.call(AUDIT, folder, run, fails=True))
        (self.home / "evidence").mkdir()
        (self.home / "evidence/list.txt").write_text("a,b")
        self.assertIn("受阻 1", self.call(AUDIT, folder, run, fails=True))
        run.write_text(json.dumps(records[:1]))
        self.assertIn("未跑", self.call(AUDIT, folder, run, fails=True))
        (self.home / "evidence/export.txt").write_text("a,b")
        records[1] = dict(id="export", status="passed", evidence="evidence/export.txt")
        run.write_text(json.dumps(records))
        self.assertIn("通过 2", self.call(AUDIT, folder, run))
        run.write_text(json.dumps(records * 2))
        self.assertIn("重复", self.call(AUDIT, folder, run, fails=True))
        page = folder / "features/export.md"
        page.write_text("# 空白", encoding="utf8")
        self.assertIn("不完整", self.call(AUDIT, folder, fails=True))
        page.unlink()
        self.assertIn("不符", self.call(AUDIT, folder, fails=True))

    def test_map_rejects_invalid_before_writing(self):
        data = json.loads((SOURCE / "openx-verify/references/example.json").read_bytes())
        src = self.home / "input.json"
        for key, value in (("id", "list"), ("id", "../escape"), ("id", "con"), ("id", "readme"),
                           ("expected", "检查 password=pretend"), ("title", "链接](bad)")):
            item = data["features"][1]
            old, item[key] = item[key], value
            src.write_text(json.dumps(data), encoding="utf8")
            self.call(CREATE, src, self.dest, fails=True)
            self.assertFalse(self.dest.exists())
            item[key] = old

    def test_ticket_directory(self):
        row = dict(id="T01", depends=[], covers=["A1"])
        graph = self.home / "tasks.json"
        graph.write_text(json.dumps(dict(acceptance=["A1"], tasks=[row])))
        self.call(TASKS, self.home, fails=True)
        page = self.home / "T01.md"
        shutil.copyfile(SOURCE / "openx-tickets/assets/ticket.md", page)
        self.assertIn("第 1 批 T01", self.call(TASKS, self.home))
        page.write_text(page.read_text("utf8").replace("A1", "A2"), encoding="utf8")
        self.assertIn("元数据", self.call(TASKS, self.home, fails=True))
        for field in ("depends", "covers"):
            graph.write_text(json.dumps(dict(acceptance=["A1"], tasks=[dict(row, **{field: ["A1", "A1"]})])))
            self.assertIn("重复", self.call(TASKS, graph, fails=True))
