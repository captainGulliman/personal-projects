"""Isolated D fixtures. Fixed paths, PNGs and compressed logs are real; the model is simulated."""
import argparse
import json
import os
import re
import sys
import subprocess
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parent))
import main as flow
import test_workflow as fixture


# Only deployed in a disposable fixture. No model, config or real session access.
DOUBLE = r'''
import json,re,sys,subprocess,uuid
from pathlib import Path
from PIL import Image, ImageDraw
text=sys.stdin.buffer.read().decode()
cwd=Path.cwd()
root=Path(__file__).resolve().parent
assert cwd.parent.parent.parent.parent==root and cwd.name=="workspace"
assert not list(Path("deliverables").iterdir())
nonce=re.search(r"值为 ([a-f0-9]{32})",text)[1]
task=re.search(r"任务编号 (\S+)",text)[1]
assert "DO_NOT_FORWARD" not in text
resume=len(sys.argv)>1
sid=sys.argv[2] if resume else "session-"+str(uuid.uuid4())
if resume:assert sys.argv[1]=="--session-id"
if "wrong-id" in text:sid="session-"+str(uuid.uuid4())
print(json.dumps(dict(type="session",sessionId=sid)),flush=True)
key="--"+re.sub(r"[^a-zA-Z0-9_-]+","-",str(cwd)).strip("-")+"--"
folder=root/"mock-sessions"/key/sid
folder.mkdir(parents=True,exist_ok=True)
stored=folder/"fixture.json"
if resume:
    history=json.loads(stored.read_text())
else:
    history=[dict(type="session",id=sid,cwd=str(cwd))]
history.append(dict(type="fixture",prompt=text))
all_text="\n".join(r["prompt"] for r in history if r["type"]=="fixture")
colors=re.findall(r"palette=(#[0-9a-f]{6})",all_text)
labels=re.findall(r"labels=(above|inside)",all_text)
img=Image.new("RGB",(320,180),"white")
draw=ImageDraw.Draw(img)
values=[int(v) for v in Path("input/values.txt").read_text().split()]
for x,value in zip([40,130,220],values):
    y=155-value
    draw.rectangle((x,y,x+55,155),fill=colors[-1] if colors else "#444444")
    inside=bool(labels and labels[-1]=="inside")
    draw.text((x+18,y+6 if inside else y-16),str(value),fill="white" if inside else "black")
img.save("deliverables/plot.png")
Path("deliverables/test_plot.py").write_text("from PIL import Image\nassert Image.open('plot.png').size == (320,180)\n")
# Synthetic counters deliberately differ across turns to catch cumulative overbilling.
n=len([r for r in history if r["type"]=="fixture"])
u=dict(inputTokens=10*n,cacheReadTokens=0,cacheWriteTokens=0,outputTokens=2,totalTokens=10*n+2)
history.extend([dict(type="assistant/message",data=dict(usage=u)),dict(type="step/end")])
stored.write_text(json.dumps(history))
data="\n".join(map(json.dumps,history)).encode()
code="const f=require('node:fs');f.writeFileSync(process.argv[1],require('node:zlib').zstdCompressSync(f.readFileSync(0)))"
subprocess.run(["node.exe","-e",code,str(folder/"session.v4.jsonl.zstd")],input=data,check=True)
print(json.dumps(dict(type="status",phase="step_end",step=n,usage=u)))
body=dict(summary="已制图",checks=["尺寸已核对"],questions=[],skipped=[],reproduce="python test_plot.py",turn=nonce)
if "old-response" in text:body["turn"]="previous"
print(json.dumps(dict(type="final",sessionId=sid,text=json.dumps(body),reason=dict(kind="completed"))))
'''

BASE="palette=#126a78 labels=above"
FINAL="palette=#126a78 labels=inside"


class EmployeeTests(unittest.TestCase):
    tearDown=fixture.HarnessFixture.tearDown
    cli=fixture.HarnessFixture.cli

    def setUp(self):
        fixture.HarnessFixture.setUp(self)
        flow.save(self.root/"fake.py",DOUBLE)
        runner=lambda mode,full=False,employee=False,session=None: [
            sys.executable,"-I","-B",str(self.root/"fake.py"),*(["--session-id",session] if session else [])]
        flow.command=runner
        path=self.root/"usage.py"
        flow.save(path,flow.read(path).replace('Path.home()/".dsh"/"sessions"',
                                             'Path(__file__).resolve().parent/"mock-sessions"'))
        self.staff=flow.local_module("employees")
        self.usage=flow.local_module("usage")
        self.parser=argparse.ArgumentParser()
        self.staff.commands(self.parser.add_subparsers(dest="op"))
        self.cli("start","demo","--goal","plot")
        self.employee("add")
        self.dir=self.staff.root("demo","artist")
        self.rules=dict(files=["plot.png","test_plot.py"],module=dict(tests=["test_plot.py"],
                         figures=[dict(path="plot.png",width=320,height=180)]))

    def employee(self,op,*args):
        return self.staff.run(self.parser.parse_args(["employee-"+op,"demo","artist",*args]))

    def draft(self,name,brief=BASE,project="demo",employee="artist"):
        values=self.root/"values.txt"
        values.write_text("72 117 88" if name!="three" else "120 64 90")
        flow.create(name,brief,[values],self.rules)
        self.usage.attach(project,task=name,employee=employee)

    def task(self,name,strategy="fresh",after=None,feedback=None):
        args=["--strategy",strategy]
        if after:args+=["--after",after]
        if feedback:args+=["--feedback",feedback]
        return self.employee("queue",name,*args)

    def dispatch(self,name):
        return flow.dispatch([name],"write",15,1)[0]

    def finish(self,name):
        s=self.dispatch(name)
        self.assertEqual(s["state"],"review",s.get("error"))
        self.assertIn("staff_journal",s)
        d=flow.job(name)
        self.assertEqual(flow.inventory(d/"workspace"),s["staff_snapshot"])
        pic=d/"workspace"/"deliverables"/"plot.png"
        with Image.open(pic) as im:
            self.assertEqual(im.getpixel((45,140)),(18,106,120))
            self.assertEqual(im.getpixel((45,52)),(18,106,120) if name=="three" else (255,255,255))
            y=35 if name=="three" else 83
            self.assertEqual(im.crop((40,y-21,96,y)).getextrema()[0][0]<100,name=="one")
            self.assertEqual(im.crop((40,y,96,y+21)).getextrema()[0][1]>180,name!="one")
        quality=flow.local_module("quality")
        proof=quality.template(quality.audit(d,s))
        proof.update(takeover=False,verification=dict(method="核对像素",tests="确定标签位置",results="配色与数据相符"))
        evidence=self.root/"review.json"
        flow.save(evidence,flow.dumps(proof))
        return flow.review(name,"pass","DO_NOT_FORWARD",evidence)

    def first(self):
        self.draft("one")
        self.task("one")
        return self.finish("one")

    def note(self,task="one",rev=0,summary=BASE):
        return self.employee("note",task,"--rev",str(rev),"--summary",summary)

    def replay(self,strategy):
        outputs,rows=[],[]
        last=None
        for i,name in enumerate(["one","two","three"]):
            brief=["Draw A. ","Revise A. ","Draw B. "][i]
            if not i or strategy=="fresh":
                brief+=BASE if i<2 else FINAL
            self.draft(name,brief)
            self.task(name,strategy if i else "fresh",last if strategy=="resume" else None,
                      "labels=inside" if i==1 else None)
            start=time.monotonic()
            s=self.finish(name)
            duration=round((time.monotonic()-start)*1000)
            if strategy=="summary" and i<2:
                self.note(name,i,FINAL if i else BASE)
            last=name
            outputs.append(s["files"]["plot.png"])
            rows.append(dict(task=name,prompt_bytes=s["staff"]["prompt_bytes"],fixture_ms=duration,
                             fixture_tokens=s["tokens"],snapshot=outputs[-1][:12]))
        for task,digest in zip(["one","two","three"],outputs):
            self.assertEqual(flow.inventory(self.dir/"snapshots"/task)["deliverables/plot.png"],digest)
        self.assertEqual(len(set(outputs)),3)
        stats=self.usage.ds_report("demo")
        m=stats["metrics"]
        self.assertEqual((m["turns"],m["duplicates"],m["passed"]),(3,0,3))
        self.assertEqual(m["sessions"],1 if strategy=="resume" else 3)
        self.assertEqual(m["reported_total"],66 if strategy=="resume" else 36)
        self.assertEqual(stats["split"]["total"],m["reported_total"])
        self.assertEqual(m["warning_rows"],0)
        self.assertEqual(self.employee("status")["rev"],2 if strategy=="summary" else 0)
        return dict(strategy=strategy,turns=rows,sessions=m["sessions"],retries=m["retries"],
                    approvals=3,feedback=1,summary_notes=2 if strategy=="summary" else 0,
                    prompt_bytes=sum(x["prompt_bytes"] for x in rows),fixture_tokens=m["reported_total"])

    def test_resume(self):
        self.replay("resume")

    def test_fresh(self):
        self.replay("fresh")

    def test_summary(self):
        self.replay("summary")

    def test_exclusion(self):
        self.draft("one")
        self.draft("two")
        self.task("one")
        self.task("two","resume","one")
        pair=flow.reserve("one","write",10)
        with self.assertRaises(ValueError):flow.reserve("two","write",10)
        with self.assertRaises(ValueError):flow.reserve("one","write",10)
        self.assertFalse((flow.job("two")/"started.lock").exists())
        self.assertEqual(flow.execute(pair)["state"],"review")
        with self.assertRaises(ValueError):self.note()
        with self.assertRaises(ValueError):flow.reserve("two","write",10)

    def test_isolation_and_permissions(self):
        self.cli("start","other","--goal","other")
        self.cli("employee-add","other","artist")
        self.draft("one")
        self.cli("employee-queue","other","artist","one",fail=True)
        self.cli("employee-add","demo","../wrong",fail=True)
        self.draft("audit","review",employee="critic")
        with self.assertRaises(ValueError):self.task("audit")
        self.task("one")
        with self.assertRaises(ValueError):flow.reserve("one","read",10)
        with self.assertRaises(ValueError):flow.reserve("one","write",10,True)
        with self.assertRaises(ValueError):flow.dispatch(["one"],"write",10,1,True)
        with patch.object(flow,"EMPLOYEES_ENABLED",False):
            with self.assertRaises(ValueError):flow.reserve("one","write",10)
        self.assertEqual(self.cli("employee-status","other","artist")["queue"],[])

    def test_invalid_session_and_explicit_fallback(self):
        one=self.first()
        self.note()
        self.draft("two","Revise A.")
        self.task("two","resume","one","labels=inside")
        path=self.usage.session_file(self.dir,one["session"])
        path.rename(path.with_suffix(".absent"))
        with self.assertRaises(ValueError):flow.reserve("two","write",10)
        self.assertFalse((flow.job("two")/"started.lock").exists())
        self.task("two","summary",feedback="labels=inside")
        self.assertNotEqual(self.finish("two")["session"],one["session"])

    def test_modified_log_and_wrong_cwd(self):
        one=self.first()
        self.draft("two")
        self.task("two","resume","one")
        path=self.usage.session_file(self.dir,one["session"])
        original=path.read_bytes()
        path.write_bytes(b"bad")
        with self.assertRaises((ValueError,subprocess.SubprocessError)):flow.reserve("two","write",10)
        path.write_bytes(original)
        doc=flow.load(self.dir/"profile.json")
        doc["cwd"]=str(self.root/"other")
        flow.save(self.dir/"profile.json",flow.dumps(doc))
        with self.assertRaises(ValueError):flow.reserve("two","write",10)

    def test_stale_reply(self):
        self.first()
        self.draft("two","old-response")
        self.task("two","resume","one")
        result=self.dispatch("two")
        self.assertEqual(result["state"],"needs_fix")
        self.assertIn("历史回执",result["error"])

    def test_wrong_returned_session(self):
        self.first()
        self.draft("two","wrong-id")
        self.task("two","resume","one")
        out=self.dispatch("two")
        self.assertEqual(out["state"],"failed")
        self.assertIn("会话",out["error"])

    def test_changed_snapshot_or_memory(self):
        self.first()
        self.note()
        with self.assertRaises(ValueError):self.note()
        self.draft("two")
        self.task("two","summary")
        (self.dir/"snapshots"/"one"/"deliverables"/"plot.png").write_bytes(b"changed")
        with self.assertRaises(ValueError):flow.reserve("two","write",10)

    def test_cli_parameters_and_orphan_directory(self):
        sid="session-9ee06051-5bcc-4911-9938-8d3d91bc28c1"
        cmd=self.old("write",employee=True,session=sid)
        self.assertIn("--session-id "+sid,cmd)
        self.assertIn("..\\..\\..\\..\\account.yml",cmd)
        with self.assertRaises(ValueError):self.old("write",employee=True,session="bad id")
        self.draft("one")
        self.task("one")
        (self.dir/"workspace").mkdir()
        with self.assertRaises(ValueError):flow.reserve("one","write",10)

    def test_preflight_and_lost_link(self):
        self.draft("one")
        self.task("one")
        report=self.cli("precheck","one","--mode","write")
        self.assertEqual((report["ready"],report["employee"],report["strategy"]),(True,"artist","fresh"))
        d=flow.job("one")
        self.assertEqual(flow.load(d/"checks.json")["employee_turn"],"one")
        (d/"employee-link.json").rename(d/"orphan.json")
        with self.assertRaises(ValueError):flow.reserve("one","write",10)
        self.assertFalse((d/"started.lock").exists())


if __name__=="__main__":
    unittest.main(verbosity=2)
