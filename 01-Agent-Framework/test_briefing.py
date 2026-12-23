"""V3.2-B offline integration tests. Each test uses a disposable project."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_workflow as fixture
import main as flow
import briefing as b
import replay_briefing
import test_usage
import usage

b.flow = flow


class BriefTests(unittest.TestCase):
    tearDown = fixture.HarnessFixture.tearDown
    cli = fixture.HarnessFixture.cli

    def setUp(self):
        fixture.HarnessFixture.setUp(self)
        self.cli("start", "demo", "--goal", "quality")
        self.folder = self.root/"deliveries"/"demo"
        self.folder.mkdir(parents=True)
        self.log = self.folder/"train.log"
        self.watch = ["watch", "demo", "--log", "train.log"]
        self.peek = ["peek", "demo", "train.log"]
        self.note = ["note", "demo", "--rev", "0", "--summary", "summary", "--next", "step"]

    def test_middle_error_and_late_success(self):
        self.log.write_bytes(b"epoch 1\n"*5500 + b"ValueError: bad\n" + b"epoch 2\n"*5500
                             + b"0 failed\nWORKFLOW_EXIT one 0\n")
        original = self.log.read_bytes()
        out = self.cli(*self.watch, "--run", "one")
        self.assertEqual((out["event"], out["errors"], out["signals"][0][0]), ("error_signal",1,5501))
        self.assertLess(len(json.dumps(out)), 1000)
        self.assertEqual(self.log.read_bytes(), original)
        self.assertEqual(self.cli(*self.peek, "--lines","5500:5502")["sample"][1][1], "ValueError: bad")
        self.assertEqual(self.cli(*self.peek, "--find", "ValueError")["hits"], [5501])

    def test_exit_timeout_decision_and_replay(self):
        self.assertEqual(self.cli(*self.watch, "--run","one","--timeout","0")["event"],"timeout")
        for body, expected in [("epoch 1\nWORKFLOW_EXIT one 0\n","completed"),
                               ("WORKFLOW_EXIT one 7\n","failed"), ("WORKFLOW_DECISION stop?\n","decision"),
                               ("WORKFLOW_EXIT old 0\n","recheck"), ("WORKFLOW_EXIT one 0\nextra\n","recheck"),
                               ("WORKFLOW_EXIT one 0","timeout"), ("0 failed, 1 passed\n","timeout")]:
            self.log.write_text(body, encoding="utf8")
            self.assertEqual(self.cli(*self.watch,"--run","one","--timeout","0")["event"], expected)
        self.assertEqual(self.cli(*self.watch)["event"],"snapshot")

    def test_partial_utf8_and_changed_prefix(self):
        self.log.write_bytes("结果".encode()[:2])
        log = b.Log()
        log.poll(self.log)
        self.assertEqual(log.lines,0)
        with self.log.open("ab") as f:
            f.write("结果\n".encode()[2:])
        log.poll(self.log)
        self.assertEqual(log.latest,[[1,"结果"]])
        self.log.write_bytes(b"")
        log.poll(self.log)
        self.assertEqual(log.problem,"log_replaced_or_truncated")
        self.log.write_bytes(b"epoch 1\n")
        log = b.Log()
        log.poll(self.log)
        self.log.write_bytes(b"epoch 2\nWORKFLOW_EXIT one 0\n")
        self.assertEqual(log.result(type("Args",(),dict(log="train.log",run="one")),self.log)["event"],"recheck")

    def test_binary_and_long_line(self):
        for data in (b"\xff\n", b"x"*(b.MAX_LINE_BYTES+1)+b"\n"):
            self.log.write_bytes(data+b"WORKFLOW_EXIT one 0\n")
            self.assertEqual(self.cli(*self.watch,"--run","one")["event"],"recheck")
            self.assertEqual(self.cli(*self.peek)["sample"],[])
        self.log.write_bytes(b"x"*600+b" FATAL abc\n")
        self.assertIn("FATAL",self.cli(*self.watch)["signals"][0][1])
        self.assertIn("FATAL",self.cli(*self.peek,"--lines","1:1","--column","601")["sample"][0][1])

    def test_diff_deletion_and_cache_privacy(self):
        self.log.write_bytes(b"private\nold\nother\n")
        self.assertEqual(self.cli(*self.peek)["state"],"first")
        self.assertEqual(self.cli(*self.peek)["state"],"unchanged")
        cache, = (self.root/"brief-cache"/"demo").glob("*.json")
        self.assertNotIn(b"private",cache.read_bytes())
        self.log.write_bytes(b"private\nnew\nother\n")
        self.cli(*self.peek,"--find","new")
        out=self.cli(*self.peek)
        self.assertEqual(out["changes"],[dict(old_start=2,removed=1,new_start=2,added=1)])
        self.assertEqual(out["sample"][1], [2,"new"])
        self.log.write_bytes(b"")
        self.assertEqual(self.cli(*self.peek)["changes"][0]["removed"],3)
        self.cli(*self.peek,"--lines","1:50",fail=True)

    def test_large_preview_and_change(self):
        self.log.write_bytes(b"abc\n"*12000)
        first = self.cli(*self.peek)
        self.assertTrue(first["preview_only"])
        self.assertEqual(first["sample"][-1][0],12000)
        self.log.write_bytes(b"abc\n"*5500+b"def\n"+b"abc\n"*6499)
        diff = self.cli(*self.peek)
        self.assertEqual(diff["changed_blocks"],1)
        self.assertEqual(diff["ranges"],[[5377,5504]])

    def test_scoped_files_and_tasks(self):
        self.cli("start", "other", "--goal", "other")
        self.cli("init","demo-job","--project","demo")
        for path in ("../other/result.txt",r"C:\Windows\win.ini","train.log:stream",".. /foo"):
            self.cli("peek","demo",path,fail=True)
        self.cli("watch","other","--task","demo-job",fail=True)
        self.cli("peek","demo","task.md","--task","demo-job",fail=True)
        self.assertEqual(self.cli("watch","demo","--task","demo-job")["event"],"decision")
        d=flow.job("demo-job")
        (d/"diagnostics.log").write_bytes(b"ok\nError: EPERM\n")
        (d/"status.json").write_text(json.dumps(dict(id=d.name,state="failed")),encoding="utf8")
        out=self.cli("watch","demo","--task",d.name)
        self.assertEqual(out["event"], "failed")
        self.assertEqual(out["tasks"][0]["signals"][0][0],2)
        self.assertEqual(self.cli("peek","demo","diagnostics.log","--task",d.name,"--find","EPERM")["hits"],[2])

    def test_wait_multiple_registered_tasks(self):
        for name in ("one","two"):
            self.cli("init",name,"--project","demo")
        def put(name, state):
            flow.save(flow.job(name)/"status.json", flow.dumps(dict(id=name,state=state)))
        put("one","review")
        put("two","running")
        args=type("Args",(),dict(project="demo",task=["one","two"],timeout=8,run=None))
        with patch.object(b.time,"sleep",side_effect=lambda _:put("two","review")):
            out=b.watch(args)
        self.assertEqual(out["event"],"review")
        self.assertEqual(out["tasks"][1]["states"],["running","review"])
        self.assertEqual(out["local_checks"],2)

    def resume(self):
        return self.cli("context","--project","demo")["resume"]

    def test_recovery_changed_and_missing(self):
        self.log.write_bytes(b"model")
        paper=self.folder/"draft.txt"
        paper.write_bytes(b"paper")
        self.cli(*self.note,"--checkpoint","train.log","--artifact","draft.txt",
                 "--accepted","v1","--constraints","quality","--interface","csv","--unresolved","test")
        self.assertEqual(self.resume()["issues"],[])
        old=self.log.stat().st_mtime_ns
        self.log.write_bytes(b"MODEL")
        os.utime(self.log,ns=(old,old))
        paper.rename(self.folder/"moved.txt")
        result=self.resume()
        self.assertEqual(result["action"],"recheck")
        self.assertEqual(result["issues"],["artifact_missing_or_unreadable","checkpoint_changed"])
        self.assertEqual(result["accepted"],"v1")
        self.cli(*self.note,fail=True)
        self.cli("note","demo","--rev","1","--summary","new","--next","later")
        self.assertIn("older_note",self.resume()["issues"])

    def test_stale_dependency(self):
        source=self.folder/"data.csv"
        self.log.write_bytes(b"model")
        source.write_bytes(b"data")
        os.utime(self.log,(1000000000,1000000000))
        self.cli(*self.note,"--checkpoint","train.log","--source","data.csv")
        self.assertIn("checkpoint_empty_or_older_than_source",self.resume()["issues"])
        source.write_bytes(b"shifted")
        self.assertIn("recheck_dependent_outputs",self.resume()["issues"])

    def test_invalid_capture_and_disabling(self):
        self.cli(*self.note,"--checkpoint","missing",fail=True)
        self.assertEqual(self.cli("context","--project","demo")["rev"],0)
        with patch.dict(os.environ,WORKFLOW_BRIEF="0"):
            self.cli(*self.watch,fail=True)
            self.cli(*self.note,"--accepted","v1",fail=True)
            self.assertEqual(self.cli(*self.note)["rev"],1)
            self.assertEqual(self.cli("usage","demo")["ds"]["metrics"]["tasks"],0)

    def test_compare_includes_handoff_and_reload(self):
        usage.flow=flow
        load_module=flow.local_module
        fixture_cls=test_usage.UsageTests
        with patch.object(usage,"CODEX_ROOT",self.root):
            for i, (label,n) in enumerate([("continue",10),("handoff",2),("reload",6)]):
                item, lines=fixture_cls.source(self,[test_usage.event(i+1,n,n)],start=i+1,until=i+2)
                item["label"]=label
                fixture_cls.store_session(self,item,lines)
                usage.attach("demo",**item)
                with patch.object(flow,"local_module",side_effect=lambda name: usage if name=="usage" else load_module(name)):
                    if i<2:
                        with self.assertRaises(ValueError):
                            replay_briefing.compare("demo")
                    else:
                        result=replay_briefing.compare("demo")
                        self.assertEqual(result["including_reload"]["total"],80)
                        self.assertEqual(result["token_difference"],-20)


if __name__ == "__main__":
    unittest.main(verbosity=2)
