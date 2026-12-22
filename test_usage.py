"""Isolated V3.2-A tests. No real model or private session data is required."""
from pathlib import Path
import json
import os
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_workflow as fixture
import main
import usage

usage.flow = main
DAY = "2026-11-01"


def when(second):
    return f"{DAY}T00:00:{second:02d}+00:00"


def values(n):
    return dict(input_tokens=9*n,cached_input_tokens=6*n,output_tokens=n,
                reasoning_output_tokens=0,total_tokens=10*n)


def event(i, value, last=1):
    payload = dict(type="token_count", info=dict(total_token_usage=values(value),
                   last_token_usage=values(last)), rate_limits=dict(limit_id="codex",
                   primary=dict(used_percent=i,window_minutes=300,resets_at=1800000000)))
    return dict(timestamp=when(i),type="event_msg",payload=payload)


class UsageTests(unittest.TestCase):
    setUp = fixture.HarnessFixture.setUp
    tearDown = fixture.HarnessFixture.tearDown
    cli = fixture.HarnessFixture.cli

    def source(self, events, start=0, until=50, parent=False, sid=None):
        sid = sid or str(uuid4())
        header = dict(type="session_meta",payload=dict(id=sid,cwd=str(self.root)))
        if parent:
            header["payload"]["forked_from_id"]=str(uuid4())
        item = dict(session=sid,day=DAY,start=when(start),until=when(until),label="work")
        return item, [json.dumps(r) for r in [header,*events]]

    def parse(self, *args, **kwargs):
        item, lines = self.source(*args, **kwargs)
        return usage.codex_slice(iter(lines),item,[])

    def test_history_repeat_reset_new_requests(self):
        part=self.parse([event(1,50,50),event(2,50,50),event(3,51),event(4,52),
                         event(5,1),event(6,2)],start=2,until=6)
        self.assertEqual(part["metrics"]["total"],30)
        self.assertEqual(part["metrics"]["duplicate_snapshots"],1)
        self.assertEqual(part["warnings"],{"counter_reset":1})
        self.assertEqual(part["metrics"]["cached_input"],18)

    def test_fork_and_siblings(self):
        # Synthetic analogue of ccusage issue_2046 and issue_2184. No vendor dependency.
        a=[event(1,100000,100000),event(1,101010,1010),event(1,102020,1010)]
        for e in a[1:]:
            for name in ("last_token_usage","total_token_usage"):
                n = 1 if name=="last_token_usage" else a.index(e)
                inherited=0 if name=="last_token_usage" else 990000
                e["payload"]["info"][name]=dict(input_tokens=inherited+10000*n,
                    output_tokens=inherited//99+100*n,cached_input_tokens=2000*n,
                    reasoning_output_tokens=0,total_tokens=inherited+inherited//99+10100*n)
        a[0]["payload"]["info"]["total_token_usage"].update(input_tokens=990000,
                                    cached_input_tokens=0, output_tokens=10000)
        with patch.object(usage,"CODEX_ROOT",self.root):
            items=[]
            for _ in range(2):
                item,lines=self.source(a,parent=True)
                self.store_session(item,lines)
                items.append(item)
            stats=usage.codex_report(items)
            self.assertEqual(stats["metrics"]["total"],40400)
            self.assertEqual(stats["metrics"]["new_input"],32000)
            self.assertEqual(stats["metrics"]["cached_input"],8000)
            self.assertEqual(stats["metrics"]["output"],400)
            self.assertEqual(len(stats["account_5h_windows"]),1)

    def store_session(self,item,lines):
        d=self.root/"2026/11/01"
        d.mkdir(parents=True,exist_ok=True)
        (d/f"rollout-test-{item['session']}.jsonl").write_text("\n".join(lines),encoding="utf8")

    def test_binding_idempotent_wrong_session_overlap_and_redaction(self):
        self.cli("start","p","--goal","sample")
        self.cli("start","q","--goal","other")
        secret="SENSITIVE_OUTPUT"
        tool=dict(type="response_item",timestamp=when(2),payload=dict(
            type="custom_tool_call_output",output=[dict(type="input_text",text=secret)]))
        item, lines=self.source([event(1,1),tool,tool,event(3,2)])
        with patch.object(usage,"CODEX_ROOT",self.root):
            self.store_session(item,lines)
            self.assertTrue(usage.attach("p",**item))
            self.assertFalse(usage.attach("p",**item))
            with self.assertRaises(ValueError):usage.attach("q",**item)
            with self.assertRaises(ValueError):usage.attach("p",**dict(item,start=when(2)))
            self.assertTrue(usage.attach("q",**dict(item,start=when(50),until=when(55))))
            doc=usage.report("p")
            self.assertEqual(doc,usage.report("p"))
            self.assertNotIn(secret,json.dumps(doc))
            self.assertEqual(doc["codex"]["metrics"]["duplicate_text_bytes"],len(secret))
            self.assertIsNone(usage.report("q")["codex"]["metrics"])
            self.store_session(item,[lines[0].replace(item["session"],str(uuid4())),*lines[1:]])
            self.assertIsNone(usage.report("p")["codex"]["metrics"])

    def test_bad_or_missing_usage(self):
        broken=event(1,1)
        del broken["payload"]["info"]["total_token_usage"]["cached_input_tokens"]
        part=self.parse([broken,event(2,2)])
        self.assertIn("missing_or_bad_total",part["warnings"])
        self.assertEqual(part["metrics"]["total"],10)
        item,_=self.source([])
        with patch.object(usage,"CODEX_ROOT",self.root):
            data=usage.codex_report([item])
            self.assertIsNone(data["metrics"])
            self.assertEqual(data["coverage"]["with_warnings"],1)
        empty=self.parse([event(1,50,50),event(2,50,50)],start=2)
        self.assertNotIn("total",empty["metrics"])

    def test_active_project_mixed_attempts_and_automatic_link(self):
        self.cli("plan","t","--goal","sample")
        (self.root/"brief.md").write_text("partial-write")
        self.cli("prepare","t","build","--brief","brief.md","--employee","worker")
        self.cli("dispatch","t-build","--mode","write")
        self.cli("review","t-build","pass","verified")
        self.cli("init","side","--project","t","--module","code","--employee","worker")
        d=main.job("side")
        main.save(d/"status.json",main.dumps(dict(id="side",state="failed",mode="write",inputs={},
                  tokens=0,step=0,channel="cmd")))
        main.save(d/"diagnostics.log","EPERM cordis.yml")
        self.cli("retry","side","side-r2","fix")
        state=dict(id="side-r2",mode="write",state="passed",session="session-"+str(uuid4()),
                   channel="mcp",tokens=100,step=1,usage_steps=1,
                   usage_split=dict(new_input=2,cached_input=97,cache_write=0,output=1,total=100))
        main.save(main.job("side-r2")/"status.json",main.dumps(state))
        self.cli("init","t-foreign")
        r=self.cli("usage","t","--format","json","--no-ds-logs")
        m=r["ds"]["metrics"]
        self.assertEqual((m["tasks"],m["attempts"],m["startup_retries"]),(2,3,1))
        self.assertEqual((m["first_started"],m["passed"],m["planned_passed"]),(1,2,1))
        self.assertEqual(r["ds"]["split"]["total"],100)
        self.assertEqual([v["employee"] for v in r["ds"]["rows"]],["worker"]*3)
        self.assertEqual([v["channel"] for v in r["ds"]["rows"]],["cmd","cmd","mcp"])
        self.assertNotIn("t-foreign",str(r))
        self.cli("usage-bind","t","--task","t-build",fail=True)
        self.cli("init","conflict","--project","t","--module","code",fail=True)
        self.assertFalse(main.job("conflict").exists())

    def test_independent_task_registration(self):
        for p in ("p","other"):
            self.cli("start",p,"--goal","sample")
        self.cli("init","old")
        args=["--task","old","--label","module","--channel","mcp"]
        self.assertTrue(self.cli("usage-bind","p",*args)["changed"])
        self.assertFalse(self.cli("usage-bind","p",*args)["changed"])
        self.cli("usage-bind","other",*args,fail=True)
        self.assertEqual(self.cli("usage","p")["ds"]["metrics"]["drafts"],1)
        self.assertEqual(self.cli("usage","other")["ds"]["metrics"]["drafts"],0)
        self.cli("usage","../other",fail=True)
        self.cli("usage-bind","p","--session","invalid","--day",DAY,
                 "--from",when(0),"--until",when(20),fail=True)

    def test_conflicting_or_missing_ds_log(self):
        self.cli("start","sample","--goal","local")
        self.cli("init","test","--project","sample")
        main.save(main.job("test")/"status.json",main.dumps(dict(id="test",state="passed",
            tokens=100,session="session-"+str(uuid4()),step=2)))
        with patch.object(usage,"session_details",return_value=dict(total=99,steps=2,missing=0)):
            ds=usage.ds_report("sample")
            self.assertIsNone(ds["split"])
            self.assertIn("ds_usage_mismatch",ds["rows"][0]["warnings"])
        with patch.object(usage,"session_details",side_effect=FileNotFoundError):
            ds=usage.ds_report("sample")
            self.assertEqual(ds["metrics"]["reported_total"],100)
            self.assertEqual(ds["metrics"]["warning_rows"],1)
            self.assertIsNone(ds["tools"])

    def test_disabled_keeps_basic_cli(self):
        with patch.dict(os.environ, {"WORKFLOW_USAGE":"0"}):
            self.cli("usage","demo",fail=True)
            self.cli("init","legacy")
            self.assertEqual(self.cli("status","legacy")["state"],"draft")
            self.assertFalse((self.root/"usage-index").exists())

    def test_new_usage_fallback_and_repeated_read(self):
        self.cli("start","pr","--goal","test")
        fake=self.root/"fake.py"
        original=fake.read_text()
        usage_event=dict(type="status",phase="step_end",step=1,usage=dict(
            inputTokens=20,outputTokens=8,cacheReadTokens=100,cacheWriteTokens=0,totalTokens=128))
        fake.write_text(original.replace('print(json.dumps(dict(type="final"',
            'print('+repr(json.dumps(usage_event))+')\nprint(json.dumps(dict(type="final"'))
        (self.root/"brief.md").write_text("test")
        self.cli("create","side","brief.md","--project","pr","--module","extra")
        self.cli("dispatch","side")
        before=(main.job("side")/"status.json").read_bytes()
        a=self.cli("usage","pr","--no-ds-logs")
        b=self.cli("usage","pr","--no-ds-logs")
        self.assertEqual(a,b)
        self.assertEqual(before,(main.job("side")/"status.json").read_bytes())
        self.assertEqual(a["ds"]["split"]["total"],128)
        self.assertEqual(a["ds"]["split"]["cached_input"],100)
        self.assertEqual(a["ds"]["metrics"]["tool_sessions"],0)

    def test_window_resets_and_time_bounds(self):
        e=[event(i,i) for i in (1,2,3,4)]
        for row in e[2:]:
            row["payload"]["rate_limits"]["primary"]["resets_at"]+=18000
        item,lines=self.source(e,start=2,until=4)
        with patch.object(usage,"CODEX_ROOT",self.root):
            self.store_session(item,lines)
            doc=usage.codex_report([item])
            self.assertEqual(doc["metrics"]["total"],20)
            self.assertEqual([v["first_percent"] for v in doc["account_5h_windows"]],[2,3])
            turn = doc["ranges"][0]["turns"][0]
            self.assertTrue(turn["account_multiple_windows"])
            self.assertNotIn("account_first_percent", turn)
            self.assertNotIn("account_last_percent", turn)
            with self.assertRaises(ValueError):
                usage.codex_report([item,item])
            with self.assertRaises(ValueError):
                usage.instant("2026-11-01T00:00:02")


if __name__ == "__main__":
    unittest.main(verbosity=2)
