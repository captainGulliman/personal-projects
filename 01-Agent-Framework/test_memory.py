"""V3.1 local integration tests. All writes and model fixtures are under a temporary root."""
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_workflow as fixture


class MemoryTests(unittest.TestCase):
    setUp = fixture.HarnessFixture.setUp
    tearDown = fixture.HarnessFixture.tearDown
    cli = fixture.HarnessFixture.cli

    def start(self, key):
        return self.cli("start", key, "--goal", "目标-"+key)

    def context(self, key):
        return self.cli("context", "--project", key)

    def test_isolation_and_history(self):
        self.assertEqual(self.cli("context")["projects"], 0)
        self.assertEqual(self.start("alpha")["rev"], 0)
        self.start("beta")
        self.cli("start", "ALPHA", "--goal", "占用", fail=True)
        self.cli("start", "../alpha", "--goal", "非法", fail=True)
        (self.root/"deliveries"/"archived").mkdir(parents=True)
        self.cli("start", "archived", "--goal", "误用", fail=True)
        self.cli("plan", "archived", "--goal", "误用", fail=True)
        self.cli("note", "alpha", "--rev", "0", "--summary", "仅甲知道", "--next", "检查",
                 "--decision", "使用甲", "--issue", "units")
        self.assertNotIn("仅甲知道", str(self.context("beta")))
        self.assertEqual(self.context("alpha")["decisions"], ["使用甲"])
        self.assertEqual(len(self.cli("projects")), 2)
        self.assertFalse((self.root/"tasks").exists())
        self.cli("plan", "alpha", "--goal", "不同项目", fail=True)
        self.cli("plan", "alpha", "--goal", "目标-alpha")
        self.assertEqual(self.context("alpha")["rev"], 1)
        self.assertEqual(self.cli("history", "alpha")[0]["summary"], "仅甲知道")

    def test_concurrent_handoff(self):
        self.start("race")
        def writer(summary):
            return subprocess.Popen([str(self.root/"workflow.cmd"), "note", "race", "--rev",
                                     "0", "--summary", summary, "--next", "test"],
                                    cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        procs = [writer("one"), writer("two")]
        results = [p.communicate(timeout=30) for p in procs]
        self.assertEqual(sorted(p.returncode for p in procs), [0, 1], results)
        self.assertIn("另一窗口", b"".join(r[1] for r in results).decode())
        self.assertEqual(self.context("race")["rev"], 1)
        self.cli("note", "race", "--rev", "1", "--summary", "合并", "--next", "测试")
        self.assertEqual(len(self.cli("history", "race")), 2)

    def test_lesson_gate(self):
        self.start("x")
        self.start("y")
        self.cli("plan", "z", "--goal", "独立")
        item = self.cli("lesson", "x", "unit", "--text", "核对单位", "--evidence", "测试样本")
        self.assertEqual(self.context("y")["lessons"], [])
        self.cli("decide", "unit", "approve", "--digest", "old", "--reason", "过期", fail=True)
        self.cli("decide", "unit", "approve", "--digest", item["digest"], "--reason", "核对样例")
        self.assertEqual(self.context("y")["lessons"][0]["text"], "核对单位")
        self.assertNotIn("测试样本", str(self.context("y")))
        self.assertEqual(self.context("z")["lessons"], [])
        self.cli("decide", "unit", "retire", "--digest", item["digest"], "--reason", "失效")
        self.assertEqual(self.context("y")["lessons"], [])
        p = self.root/"knowledge"/"entries"/"unit"/"lesson.json"
        p.write_text("{}", encoding="utf-8")
        self.assertEqual(self.cli("lessons")["invalid"], ["unit"])

    def test_signals(self):
        for key in ["p1", "p2", "p3"]:
            self.start(key)
            self.cli("note", key, "--rev", "0", "--summary", "检查", "--next", "修正",
                     "--issue", "units")
        self.cli("note", "p3", "--rev", "1", "--summary", "继续", "--next", "修正",
                 "--issue", "units")
        self.cli("plan", "other", "--goal", "不同流程")
        data = self.cli("evaluate")
        self.assertEqual(len(data["groups"]), 2)
        local = next(g for g in data["groups"] if g["workflow"] == "local")
        self.assertIsNone(local["first_pass_rate"])
        self.assertEqual(local["issue_projects"], {"units": 3})
        self.assertIn("units", local["recommendations"][0])
        self.assertNotIn("目标-p1", str(data))

    def test_final_evidence(self):
        self.start("paper")
        args = ["finish", "paper", "--rev", "0", "--verdict", "passed", "--summary", "复核通过"]
        self.cli(*args, fail=True)
        path = self.root/"deliveries"/"paper"/"FINAL_REVIEW.md"
        path.parent.mkdir(parents=True)
        path.write_text("verified")
        self.assertEqual(self.cli(*args)["metrics"]["conclusion"], "passed")
        path.write_text("changed")
        self.assertEqual(self.context("paper")["conclusion"], "recheck")
        self.cli("finish", "paper", "--rev", "1", "--verdict", "partial",
                 "--summary", "待复核", fail=True)
        self.cli("finish", "paper", "--rev", "1", "--verdict", "partial",
                 "--summary", "待复核", "--next", "复算")
        self.assertEqual(self.context("paper")["conclusion"], "partial")

    def test_metrics_and_changed_inputs(self):
        self.cli("plan", "trial", "--goal", "测试")
        path = self.root/"deliveries"/"trial"/"FINAL_REVIEW.md"
        path.parent.mkdir(parents=True)
        path.write_text("verified")
        args = ["finish", "trial", "--rev", "0", "--verdict", "passed", "--summary", "已核对"]
        self.cli(*args, fail=True)
        (self.root/"brief.md").write_text("partial-write")
        (self.root/"check.json").write_text('{"files":["ok.json"]}')
        self.cli("prepare", "trial", "build", "--brief", "brief.md", "--checks", "check.json")
        self.cli("dispatch", "trial-build", "--mode", "write", "--repair")
        self.cli("review", "trial-build-r2", "pass", "checked")
        (self.root/"brief.md").write_text("review")
        self.cli("prepare", "trial", "audit", "--brief", "brief.md")
        self.cli("dispatch", "trial-audit")
        self.cli("review", "trial-audit", "pass", "checked")
        data = self.cli(*args)["metrics"]
        self.assertEqual((data["attempts"], data["retries"], data["first_pass_rate"]), (3, 1, .5))
        self.assertEqual(data["timed_attempts"], 3)
        self.assertEqual(data["issues"], {"needs_fix": 1})
        self.assertEqual(self.context("trial")["conclusion"], "passed")
        (self.root/"tasks"/"trial-audit"/"reply.md").write_text("changed")
        self.assertEqual(self.context("trial")["conclusion"], "recheck")
        self.assertIn("upstream-changed", self.cli("evaluate", "--project", "trial")["metrics"]["issues"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
