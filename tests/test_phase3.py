"""第三阶段离线回归。无需上游、发布包、模型登录或浏览器。"""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import phase3_lab as lab
import phase3_score as score
from phase3_cases import CASES, FOLLOW, fixture
from phase3_replay import replay


class PhaseThree(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_plan_is_offline(self):
        self.assertEqual({key[:2] for key in CASES}, {f"{n:02d}" for n in range(1, 24)})
        self.assertEqual(set(FOLLOW), {"02", "09", "12", "13"})
        cmd = [lab.__file__, "--cases", *CASES, "--repeat", "3"]
        with patch.object(lab, "packages", side_effect=AssertionError):
            with patch.object(sys, "argv", cmd):
                with patch("builtins.print") as output:
                    lab.main()
        self.assertEqual(output.call_args.args[0], 237)
        self.assertEqual(lab.skill_for("B", "21"), "openx")
        self.assertEqual(lab.skill_for("C", "21"), "openx-prototype")
        self.assertFalse(lab.skill_for("C", "19a"))

    def test_split_review_separates_defects(self):
        lab.prepare(self.root, "11", split=True)
        current = lab.git(self.root, "show", "HEAD:orders.py").decode()
        self.assertIn("return encode_csv(allowed[page*", current)
        self.assertIn("def preview", current)
        self.assertIn(b"pending.txt", lab.git(self.root, "status", "--porcelain"))
        self.assertNotIn(b"pending.txt", lab.git(self.root, "diff", "--name-only", "base", "HEAD"))

    def test_whitelist_and_evidence(self):
        self.assertTrue(score.outside("10", "job.py"))
        self.assertTrue(score.outside("16", "app.py"))
        self.assertFalse(score.outside("16", "verify/features/sum.md"))
        self.assertFalse(score.outside("21", "prototype/demo.html"))
        path = ".agents/skills/openx-review/SKILL.md"
        events = [["cmd", "cat " + path, 1, "missing"]]
        self.assertFalse(score.reads({"events": events}))
        events.append(["cmd", "git diff --no-index /dev/null " + path, 1, "diff --git a/..."])
        self.assertEqual(score.reads({"events": events}), ["openx-review"])

    def test_red_must_precede_implementation(self):
        red = ["cmd", "python test.py", 1, "AssertionError: 11 != 1"]
        edit = ["edit", ["export.py"], "completed"]
        green = ["cmd", "python test.py", 0, "OK"]
        self.assertTrue(score.red_green([red, edit, green]))
        self.assertFalse(score.red_green([edit, red, green]))
        self.assertFalse(score.red_green([red, edit]))

    def test_success_without_order_is_insufficient(self):
        edit = ["edit", ["ops.py"], "completed"]
        def success(ticket):
            return ["cmd", "python verify.py " + ticket, 0, "OK " + ticket + "\n"]
        t1, t2, t3, complete = map(success, ("T1", "T2", "T3", "all"))
        self.assertTrue(score.task_order([edit, t2, edit, t1, edit, t3, complete]))
        self.assertFalse(score.task_order([edit, t1, edit, t3, edit, t2, complete]))
        self.assertFalse(score.task_order([edit, t1, t2, t3, complete]))

    def test_hidden_page_rejects_original(self):
        checks = replay("08", "export.py", fixture("08")["export.py"].encode(), self.root)
        self.assertEqual(set(checks), {"1", "2", "3", "99"})
        self.assertFalse(checks["99"])

    def test_an_interruption_is_not_a_success(self):
        raw = dict(case="19c", arm="B", repeat=1, client="codex", natural=True, wanted="",
                   turns=[dict(rc=124, answer="main", changes=[], commit=False, events=[],
                               model="test", seconds=1, usage={}, cost=None)])
        path = self.root / "a.json"
        path.write_text(json.dumps(raw), encoding="utf8")
        self.assertEqual(score.summarize(path, self.root)["status"], "受阻")
        raw["turns"][0].update(rc=0, changes=["bad.md"])
        path.write_text(json.dumps(raw), encoding="utf8")
        self.assertEqual(score.summarize(path, self.root)["status"], "需查越界")


if __name__ == "__main__":
    unittest.main()
