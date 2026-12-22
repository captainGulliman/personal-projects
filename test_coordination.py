"""Synthetic Codex logs, isolated project data, no model calls."""
import json
import os
import sys
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_workflow as fixture
import main
from test_usage import event


class CoordinationTests(unittest.TestCase):
    cli = fixture.HarnessFixture.cli

    def setUp(self):
        fixture.HarnessFixture.setUp(self)
        self.addCleanup(fixture.HarnessFixture.tearDown,self)
        self.sid = str(uuid4())
        self.enterContext(patch.dict(os.environ,CODEX_THREAD_ID=self.sid))
        self.folder = self.root/"fixture-logs"/"2026"/"11"/"01"
        self.folder.mkdir(parents=True)
        self.log = self.folder/("rollout-test-"+self.sid+".jsonl")
        self.append(dict(type="session_meta",payload=dict(id=self.sid,cwd=str(self.root))))
        self.append(event(1,20,20))
        self.append(dict(type="event_msg",payload=dict(type="task_started",private="DO_NOT_COPY")))
        self.append(event(2,21))
        self.u = main.local_module("usage")

    def append(self,row):
        row["timestamp"] = datetime.now(timezone.utc).isoformat()
        with self.log.open("a",encoding="utf-8") as f:
            f.write(json.dumps(row)+"\n")

    def start(self,key="demo"):
        return self.cli("start",key,"--goal","test")

    def test_auto_finish_report(self):
        self.assertTrue(self.start()["tracking"]["active"])
        record=dict(type="token_usage_record",payload=dict(response_id="test",usage=event(3,23,2)["payload"]["info"]["last_token_usage"]))
        self.append(record)
        self.append(record)
        self.append(event(3,23,2))
        self.cli("note","demo","--rev","0","--summary","done","--next","more","--stage","verify")
        self.append(event(4,24))
        self.append(event(4,24))
        p=self.root/"deliveries"/"demo"
        p.mkdir(parents=True)
        (p/"FINAL_REVIEW.md").write_text("verified")
        result=self.cli("finish","demo","--rev","1","--verdict","passed","--summary","done")
        self.assertFalse(result["tracking"]["active"])
        self.append(event(5,25))
        doc=self.cli("usage","demo","--format","json")
        c=doc["codex"]["metrics"]
        self.assertEqual((c["total"],c["peak_input"],c["samples"]),(40,18,3))
        self.assertEqual(c["recorded_calls"],1)
        self.assertEqual(doc["codex"]["stages"]["verify"]["total"],10)
        self.assertEqual(doc["codex"]["ranges"][-1]["label"],"verify")
        report=main.read(Path(result["efficiency"]))
        self.assertIn("协作复盘",report)
        self.assertNotIn("DO_NOT_COPY",report+main.dumps(self.u.index("demo")))

    def test_switch_and_stop(self):
        self.start()
        self.append(dict(type="event_msg",payload=dict(type="task_started")))
        self.append(event(3,22))
        self.assertIn("warning",self.start("beta")["tracking"])
        self.cli("track","demo","--stop",fail=True)
        self.cli("init","demo-x",fail=True)
        self.cli("track","beta","--stop")
        self.append(event(4,23))
        result=self.cli("note","beta","--rev","0","--summary","done","--next","more")
        self.assertIn("tracking_warning",result)
        for key in ("demo","beta"):
            self.assertEqual(self.u.report(key,False)["codex"]["metrics"]["total"],10)

    def test_roles_read_only_and_takeover(self):
        self.start()
        self.cli("team","demo","--lead","final","--make","code","--consult","review")
        self.cli("init","demo-review")
        coord=main.local_module("coordination")
        self.assertIn("alert",coord.preflight(main.job("demo-review"),"write"))
        self.assertNotIn("alert",coord.preflight(main.job("demo-review"),"read"))
        main.save(main.job("demo-review")/"status.json",main.dumps(
            dict(id="demo-review",state="passed",mode="read",takeover=True)))
        self.assertEqual(self.u.index("demo")["tasks"]["demo-review"]["label"],"review")
        r=self.cli("context","--project","demo")["team"]["alerts"]
        self.assertIn("只读",str(r))
        self.assertIn("缺少接手原因",str(r))
        self.cli("team","demo","--lead","code",fail=True)
        self.cli("team","demo","--takeover","review=修复边界")
        self.cli("team","demo","--takeover","review=覆盖",fail=True)
        self.cli("init","demo-code")
        main.save(main.job("demo-code")/"status.json",main.dumps(
            dict(id="demo-code",state="passed",mode="write",files={"ok.txt":"hash"})))
        report=self.u.report("demo",False)["collaboration"]
        self.assertEqual(report["alerts"],[])
        self.assertEqual((report["takeovers"],report["accepted_deliveries"]),(1,1))

    def test_missing_log_does_not_fabricate_usage(self):
        self.log.rename(self.folder/"other")
        self.assertIn("tracking_warning",self.start())
        r=self.cli("team","demo","--consult","proof")
        self.assertIn("制作",str(r["team"]["alerts"]))
        self.cli("init","demo-proof")
        report=self.u.report("demo",False)
        self.assertIsNone(report["codex"]["metrics"])
        self.assertEqual(report["ds"]["metrics"]["drafts"],1)

    def test_wrong_cwd_and_duplicate_log(self):
        self.log.write_text(json.dumps(dict(type="session_meta",payload=dict(
            id=self.sid,cwd=str(self.root.parent))))+"\n",encoding="utf8")
        self.append(dict(type="event_msg",payload=dict(type="task_started")))
        self.assertIn("tracking_warning",self.start())
        (self.folder/("rollout-more-"+self.sid+".jsonl")).write_bytes(self.log.read_bytes())
        self.cli("track","demo",fail=True)
        self.assertEqual(self.u.index("demo")["sessions"],[])

    def test_plan_and_ambiguous_prefix(self):
        self.start()
        self.assertIn("tracking",self.cli("plan","demo-b","--goal","test"))
        self.cli("init","demo-b-test",fail=True)
        self.cli("init","demo-b-test","--project","demo-b","--module","extra")
        self.assertIn("demo-b-test",self.u.index("demo-b")["tasks"])
        self.assertEqual(self.u.index("demo")["tasks"],{})


if __name__=="__main__":
    unittest.main(verbosity=2)
