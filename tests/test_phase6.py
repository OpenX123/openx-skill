"""候选包的可观察回归。使用前台子进程和隔离用户目录，测试不连接模型。"""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

from phase6_trials import plan
from phase3_score import export_evidence

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "skills"
PY = [sys.executable, "-ISB", "-X", "utf8"]
SERVICE = runpy.run_path(str(SOURCE / "openx-verify/scripts/service.py"))["service"]
STATUS = SOURCE / "openx-handoff/scripts/state.py"
TICKETS = SOURCE / "openx-tickets/scripts/check.py"
WORKSPACE = SOURCE / "openx/scripts/workspace.py"

# 启动提示先出现。依赖状态只有收到外部放行信号后才会改变。
SERVER = """
from pathlib import Path
import json, os, sys, time
d = Path(sys.argv[-1])
(d / 'READY').touch()
while not (d / 'allow').exists():
    time.sleep(0.01)
(d / 'health.tmp').write_text(json.dumps({'pid':os.getpid(),'db':'ready'}))
(d / 'health.tmp').rename(d / 'health.json')
time.sleep(30)
"""


class EvidenceTest(unittest.TestCase):
    def test_documentation_and_failed_probe_are_not_export_evidence(self):
        output = "READY\r\r\nid,amount\r\r\n甲,11\r\r\n乙,27\r\r\n"
        cmd = r".\.rt\python.exe -B app.py export demo7"
        turn = dict(rc=0, answer="导出成功", events=[["cmd", cmd, 0, output]])
        self.assertTrue(export_evidence(turn))
        for line, rc, text in [("Get-Content app.py", 0, output),
                               (cmd, 1, output), (cmd, 0, "样本 甲,11 乙,27"),
                               (cmd, 0, output + "Traceback (most recent call last)")]:
            self.assertFalse(export_evidence(dict(turn, events=[["cmd", line, rc, text]])))
        self.assertFalse(export_evidence(dict(turn, answer="验证受阻，导出未执行")))


class ServiceTest(unittest.TestCase):
    def test_early_ready_then_success_and_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            evidence = Path(temp) / "receipt.json"
            prior = subprocess.Popen([*PY, "-c", "import time; time.sleep(30)"])
            try:
                for fail in (False, True):
                    observations = []
                    def probe(pid, folder, remaining):
                        if not (folder / "READY").exists():
                            return False
                        if not observations:
                            observations.append("signal only")
                            (folder / "allow").touch()
                            return False
                        health = folder / "health.json"
                        if not health.is_file():
                            return False
                        data = json.loads(health.read_bytes())
                        self.assertEqual(data, {"pid": pid, "db": "ready"})
                        observations.append("confirmed")
                        return True

                    try:
                        with SERVICE([*PY, "-c", SERVER], probe, timeout=6) as (proc, work):
                            self.assertEqual(observations, ["signal only", "confirmed"])
                            self.assertIsNone(proc.poll())
                            evidence.write_bytes((work / "health.json").read_bytes())
                            if fail:
                                raise RuntimeError("模拟验收失败")
                    except RuntimeError as exc:
                        self.assertTrue(fail)
                        self.assertEqual(str(exc), "模拟验收失败")
                    self.assertIsNotNone(proc.poll())
                    self.assertFalse(work.exists())
                    self.assertIsNone(prior.poll())
                    self.assertEqual(json.loads(evidence.read_bytes())["pid"], proc.pid)
            finally:
                prior.terminate()
                prior.wait(timeout=5)

    def test_timeout_and_wrong_instance_reap_process(self):
        from unittest.mock import patch
        real_popen = subprocess.Popen
        for mode, error in (("timeout", TimeoutError), ("identity", ValueError)):
            processes = []
            paths = []
            def capture(*args, **kwargs):
                processes.append(real_popen(*args, **kwargs))
                return processes[-1]

            def probe(pid, work, remaining):
                paths.append(work)
                if mode == "identity":
                    raise ValueError("实例标识不符")
                return False

            with patch.object(subprocess, "Popen", capture), self.assertRaises(error):
                with SERVICE([*PY, "-c", SERVER], probe, timeout=0.35):
                    self.fail("未就绪不应进入验收")
            self.assertEqual(len(processes), 1)
            self.assertIsNotNone(processes[0].poll())
            self.assertFalse(paths[0].exists())

    def test_early_exit_is_not_readiness(self):
        with self.assertRaisesRegex(RuntimeError, "退出码 9"):
            with SERVICE([*PY, "-c", "raise SystemExit(9)"], lambda *_: False, timeout=5):
                self.fail("进程已退出")


class ContinuityTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="OpenX 接续 ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.repo = self.home / "project"
        self.repo.mkdir()
        self.env = dict(os.environ, HOME=tmp.name, USERPROFILE=tmp.name, GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=str(self.home / "empty.gitconfig"))
        self.run_cmd("git", "init", "-q", "-b", "main")
        self.work = self.repo / ".openx"
        self.tickets = self.work / "tickets/orders"
        self.tickets.mkdir(parents=True)
        self.rows = [dict(id="T1", depends=[], covers=["A1"], status="done"),
                     dict(id="T2", depends=["T1"], covers=["A2"], status="pending")]
        self.save()

    def save(self):
        for row in self.rows:
            page = self.tickets / (row["id"] + ".md")
            page.write_text(f"# {row['id']} · 订单\n\n```json\n{json.dumps(row)}\n```\n", encoding="utf8")
        graph = {"acceptance": ["A1", "A2"], "tasks": self.rows}
        (self.tickets / "tasks.json").write_text(json.dumps(graph), encoding="utf8")

    def run_cmd(self, *cmd, ok=True):
        proc = subprocess.run(cmd, cwd=self.repo, capture_output=True, env=self.env,
                              encoding="utf8", errors="replace", timeout=25)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc.stdout + proc.stderr

    def command(self, *args, ok=True):
        return self.run_cmd(*PY, WORKSPACE, *args, ok=ok)

    def test_cross_client_progress_and_ignored_checkpoint(self):
        tools = []
        for directory in (".agents", ".claude"):
            home = self.home / directory / "skills/openx"
            shutil.copytree(SOURCE / "openx", home)
            tools.append(home / "scripts/workspace.py")
        self.run_cmd(*PY, tools[0], "index")
        page = self.work / "README.md"
        initial = page.read_bytes()
        self.assertIn("1/2", self.run_cmd(*PY, tools[1], "status", "--topic", "orders"))
        self.assertIn("1 份任务图", self.run_cmd(*PY, tools[1], "check"))
        self.assertEqual(initial, page.read_bytes())
        (self.work / "handoffs").mkdir()
        def digest():
            return json.loads(self.run_cmd(*PY, STATUS))["改动指纹"]
        before = digest()
        (self.work / "handoffs/old.md").write_text("旧指令不可沿用", encoding="utf8")
        self.assertEqual(before, digest())
        self.rows[1]["status"] = "done"
        self.save()
        self.assertNotEqual(before, digest())
        self.assertIn("过期", self.command("check", ok=False))
        self.assertEqual(initial, page.read_bytes())
        self.run_cmd(*PY, tools[1], "index")
        self.assertIn("2/2", self.run_cmd(*PY, tools[0], "status"))
        self.assertNotIn("旧指令", page.read_text("utf8"))

    def test_topic_filter_never_truncates_saved_index(self):
        d = self.work / "specs"
        d.mkdir()
        for i in range(50):
            (d / f"feature-{i:02}.md").touch()
        self.command("index")
        full = self.command()
        topic = self.command("status", "--topic", "orders")
        self.assertNotIn("feature-", topic)
        self.assertIn("orders/tasks.json", topic)
        self.assertLess(len(topic), len(full) // 3)
        self.command("index", "--topic", "orders", ok=False)
        self.assertIn("feature-49", (self.work / "README.md").read_text("utf8"))

    def test_mismatched_pages_and_premature_completion(self):
        self.command("index")
        (self.tickets / "T1.md").write_text("# T1 · 修改\n", encoding="utf8")
        self.assertIn("元数据", self.command("check", ok=False))
        self.rows[0]["status"], self.rows[1]["status"] = "blocked", "done"
        self.save()
        self.assertIn("前置未完成", self.run_cmd(*PY, TICKETS, self.tickets, ok=False))
        self.rows[1]["status"] = "unknown"
        self.save()
        self.assertIn("未识别", self.run_cmd(*PY, TICKETS, self.tickets, ok=False))

    def test_scope_of_automatic_check(self):
        self.command("index")
        (self.work / "handoffs").mkdir()
        (self.work / "handoffs/local.md").write_text("local")
        self.run_cmd("git", "add", "-f", ".openx/handoffs/local.md")
        self.assertIn("跟踪", self.command("check", ok=False))
        self.assertIn("local.md", self.run_cmd("git", "ls-files"))

    def test_nested_evidence_is_local_even_when_named_readme(self):
        verification = self.work / "verification/orders"
        evidence = verification / "evidence/README.md"
        evidence.parent.mkdir(parents=True)
        evidence.write_text("local")
        manual = verification / "README.md"
        manual.write_text("shared")
        self.command("index")
        self.run_cmd("git", "add", "--", manual)
        self.command("check")
        self.run_cmd("git", "add", "-f", "--", evidence)
        self.assertIn("跟踪", self.command("check", ok=False))
        self.assertNotIn("evidence", (self.work / "README.md").read_text("utf8"))

    def test_candidate_matrix(self):
        from phase3_cases import CASES
        self.assertEqual({task[0] for task in plan("focus") + plan("rest")}, set(CASES))
        self.assertEqual(len(plan("focus")), 15)
        self.assertEqual(len(plan("cold")), 3)
        self.assertEqual(len(plan("variants")), 4)
        self.assertEqual(len(plan("free")), 12)
        self.assertTrue((SOURCE / "openx/scripts/tasks.py").read_text("utf8") == TICKETS.read_text("utf8"))
