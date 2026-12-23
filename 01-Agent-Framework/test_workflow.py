"""Offline end-to-end tests. Uses a local fixture instead of a model."""
import json, subprocess, tempfile, pathlib, shutil, sys, os, unittest, time, threading
from pathlib import Path
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
import main as flow
class HarnessFixture(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=base)
        root=Path(self.temp.name)
        flow.ROOT=root
        flow.TASKS=root/"tasks"
        self.root=root
        for f in ("main.py","planner.py","memory.py","briefing.py","quality.py","employees.py","usage.py","coordination.py","usage_ds.cjs","shell_workspace.py","board.template","workflow.cmd"):
            shutil.copyfile(base/f,root/f)
        (root/"account.yml").write_text("fixture")
        usage=root/"usage.py"
        usage.write_text(usage.read_text(encoding="utf-8").replace(
            'Path.home()/".codex"/"sessions"', 'Path(__file__).parent/"fixture-logs"'),encoding="utf-8")
        for folder in ("workflows","agents"):
            shutil.copytree(base/folder,root/folder)
        (root/"DS.md").write_text("fixture")
        # In the temporary copy only, bind command() to a fake model.
        (root/"fake.py").write_text('''import sys,time,json,pathlib
p=sys.stdin.buffer.read().decode()
print(json.dumps(dict(type="session",sessionId="fixture")), flush=True)
print(json.dumps(dict(type="status",phase="step_start",step=1)),flush=True)
if "wait-for-stop" in p:time.sleep(30)
if "fail-now" in p:sys.exit(7)
if "partial-write" in p:
    name="ok.json" if "-r2" in p else "wrong.json"
    pathlib.Path("deliverables",name).write_text("{}")
if "bad-input" in p:pathlib.Path("input","extra").write_text("no")
print(json.dumps(dict(type="final",sessionId="fixture",text="ok",reason={"kind":"completed"})))
''')
        self.old=flow.command
        self.old_stage=flow.SHELL_STAGE
        flow.SHELL_STAGE=False
        self.paths=flow.CLI,flow.PROFILE
        flow.CLI,flow.PROFILE=root/"fake.py",root/"fixture.yml"
        flow.command=lambda mode,full=False:[sys.executable,"-I",str(root/"fake.py")]
        f=root/"main.py"
        f.write_text(f.read_text(encoding="utf-8").replace('SHELL_STAGE = os.environ.get("WORKFLOW_SHELL_STAGE","1")!="0"','SHELL_STAGE = False'),encoding="utf-8")
        self.assertIn('if __name__=="__main__":',f.read_text(encoding="utf-8"))
        f.write_text(f.read_text(encoding="utf-8").replace('if __name__=="__main__":','CLI,PROFILE=ROOT/"fake.py",ROOT/"fixture.yml"\ncommand=lambda mode,full=False:[sys.executable,"-I",str(ROOT/"fake.py")]\nif __name__=="__main__":'),encoding="utf-8")
    def tearDown(self):
        flow.command=self.old
        flow.SHELL_STAGE=self.old_stage
        flow.CLI,flow.PROFILE=self.paths
        flow.ROOT=base
        flow.TASKS=base/"tasks"
        self.temp.cleanup()
    def cli(self,*args,fail=False):
        proc=subprocess.run([str(self.root/"workflow.cmd"),*args],cwd=self.root,
                            capture_output=True,encoding="utf-8",timeout=30)
        if fail:
            self.assertNotEqual(proc.returncode,0)
            return proc.stderr
        self.assertEqual(proc.returncode,0,proc.stderr)
        return json.loads(proc.stdout)
    def test_planning_cli(self):
        self.assertTrue({"general","academic_paper"} <= {x["flow"] for x in self.cli("flows")})
        p=self.cli("plan","trial","--flow","academic_paper","--goal","研究问题")
        self.assertEqual(p["ready"],["sources","methods"])
        self.assertFalse(flow.TASKS.exists())
        self.assertIn("研究问题",flow.read(Path(p["plan"])))
        self.assertIn("存在",self.cli("plan","trial","--goal","new",fail=True))
        flow.save(self.root/"brief.md","partial-write")
        self.assertIn("上游",self.cli("prepare","trial","draft","--brief","brief.md",fail=True))
        self.assertFalse(flow.job("trial-draft").exists())
        self.cli("prepare","trial","sources","--brief","brief.md")
        self.assertIn("证据整理",flow.read(flow.job("trial-sources")/"task.md"))
        self.assertIn("模式",self.cli("dispatch","trial-sources","--mode","read",fail=True))
        self.assertFalse((flow.job("trial-sources")/"started.lock").exists())
        flow.save(self.root/"brief.md","check the methods")
        self.cli("prepare","trial","methods","--brief","brief.md")
        self.cli("dispatch","trial-methods","--mode","read")
        self.cli("dispatch","trial-sources","--mode","write")
        self.cli("review","trial-methods","pass","checked")
        self.assertEqual(self.cli("next","trial")["ready"],[])
        self.cli("review","trial-sources","pass","checked")
        self.assertEqual(self.cli("next","trial")["ready"],["draft"])
        self.cli("prepare","trial","draft","--brief","brief.md")
        flow.save(flow.job("trial-methods")/"reply.md","changed")
        self.assertIn("上游",self.cli("dispatch","trial-draft","--mode","write",fail=True))
        self.assertEqual(self.cli("next","trial")["stages"][1]["state"],"changed")
    def test_plan_repair(self):
        self.cli("plan","p1","--goal","test")
        flow.save(self.root/"brief.md","partial-write")
        flow.save(self.root/"checks.json",'{"files":["ok.json"]}')
        self.cli("prepare","p1","build","--brief","brief.md","--checks","checks.json")
        self.cli("dispatch","p1-build","--mode","write","--repair")
        self.cli("review","p1-build-r2","pass","checked")
        self.assertEqual(self.cli("next","p1")["stages"][0]["attempts"],["p1-build","p1-build-r2"])
        flow.save(self.root/"brief.md","independent audit")
        self.cli("prepare","p1","audit","--brief","brief.md")
        self.cli("dispatch","p1-audit")
        self.cli("review","p1-audit","pass","checked")
        done=self.cli("next","p1")
        self.assertTrue(done["all_stages_passed"])
        self.assertFalse(done["final_review_recorded"])
        flow.save(flow.job("p1-build-r2")/"workspace/deliverables/ok.json",'{"edited":true}')
        done=self.cli("next","p1")
        self.assertFalse(done["all_stages_passed"])
        self.assertEqual([s["state"] for s in done["stages"]],["changed","blocked"])
    def test_plan_validation(self):
        p=flow.planner()
        spec=p.template("general")
        spec["stages"][0]["needs"]=["audit"]
        with self.assertRaises(ValueError):p.validate(spec)
        with self.assertRaises(ValueError):p.create_plan("../escape","general","test")
        p.create_plan("x","general","test")
        flow.save(self.root/"agents/writer.md","other role")
        self.assertNotEqual(p.snapshot("x")["stages"][0]["instructions"],"other role")
        self.assertFalse(flow.TASKS.exists())
    def test_retry(self):
        flow.create("first","partial-write",checks={"files":["ok.json"]})
        out=flow.dispatch(["first"],"write",10,1,True)[0]
        self.assertEqual(flow.state(flow.job("first"))["state"],"needs_fix")
        self.assertEqual(out["state"],"review")
        self.assertTrue((flow.job("first")/"workspace/deliverables/wrong.json").exists())
        self.assertEqual(out["id"],"first-r2")
        flow.review(out["id"],"pass","verified manually")
        self.assertIn("已通过",flow.read(self.root/"看板.html"))
        with self.assertRaises(ValueError):flow.dispatch(["first"],"write",10,1)
    def test_cancel(self):
        flow.create("slow","wait-for-stop")
        t=threading.Timer(1,flow.cancel,args=("slow",))
        start=time.monotonic()
        t.start()
        result=flow.dispatch(["slow"],"read",10,1)[0]
        t.join()
        self.assertEqual(result["state"],"cancelled")
        self.assertLess(time.monotonic()-start,7)
    def test_timeout(self):
        flow.create("slow","wait-for-stop")
        start=time.monotonic()
        self.assertEqual(flow.dispatch(["slow"],"read",5,1)[0]["state"],"timeout")
        self.assertLess(time.monotonic()-start,11)
    def test_input_error(self):
        flow.create("bad","bad-input")
        flow.create("bad2","fail-now")
        result=flow.dispatch(["bad","bad2"],"read",10,2,True)
        self.assertEqual([s["state"] for s in result],["needs_fix","failed"])
        self.assertFalse(flow.job("bad-r2").exists())
        self.assertFalse(flow.job("bad2-r2").exists())
    def test_validate(self):
        for key in ("..","CON","a/../../b","bad&dir","a.b"):
            with self.assertRaises(ValueError):flow.job(key)
        flow.create("unsafe","brief",checks={"files":["../oops"]})
        with self.assertRaises(ValueError):flow.dispatch(["unsafe"],"write",10,1)
    def test_permissions(self):
        self.assertEqual(flow.permission_for("write"),"workspace-write")
        self.assertIn("--permission-mode danger-full-access",self.old("write",True))
        flow.create("single","partial-write")
        with self.assertRaises(ValueError):flow.dispatch(["single"],"write",10,1,True,True)
        with self.assertRaises(ValueError):flow.dispatch(["single"],"read",10,1,False,True)
        self.assertEqual(flow.dispatch(["single"],"write",10,1,False,True)[0]["permission"],"danger-full-access")
        self.assertEqual(flow.permission_for("write"),"workspace-write")
    def test_mcp(self):
        flow.create("alpha","hello")
        r=subprocess.Popen([sys.executable,"-I",str(self.root/"main.py"),"mcp"],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        def call(method,params):
            r.stdin.write((json.dumps(dict(jsonrpc="2.0",id=1,method=method,params=params))+"\n").encode())
            r.stdin.flush()
            return json.loads(r.stdout.readline())["result"]
        def tool(n,**kw):return call("tools/call",dict(name=n,arguments=kw))
        try:
            self.assertEqual(call("initialize",{"protocolVersion":"2025-06-18"})["protocolVersion"],"2025-06-18")
            r.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
            self.assertIn("ds_preflight",{t["name"] for t in call("tools/list",{})["tools"]})
            probe=json.loads(tool("ds_preflight",id="alpha",mode="read")["content"][0]["text"])
            self.assertEqual((probe["channel"],probe["ready"]),("mcp",True))
            self.assertFalse((flow.job("alpha")/"started.lock").exists())
            self.assertFalse(tool("ds_submit",id="alpha",mode="read").get("isError",False))
            self.assertTrue(tool("ds_submit",id="alpha",mode="read")["isError"])
            for _ in range(60):
                time.sleep(.1)
                if "review" in tool("ds_status",id="alpha")["content"][0]["text"]:break
            self.assertEqual(json.loads(tool("ds_result",id="alpha")["content"][0]["text"])["reply"],"ok\n")
            self.assertIn("alpha",tool("ds_list")["content"][0]["text"])
        finally:
            r.stdin.close(); r.wait(timeout=10); r.stdout.close()
if __name__=="__main__": unittest.main(verbosity=2)
