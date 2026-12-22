"""Offline C tests. Only the temporary harness double writes a workspace."""
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import main as flow
import quality
import test_workflow as fixture

quality.flow=flow


class QualityTests(unittest.TestCase):
    tearDown=fixture.HarnessFixture.tearDown
    cli=fixture.HarnessFixture.cli

    def setUp(self):
        fixture.HarnessFixture.setUp(self)
        self.cli("start","demo","--goal","check data")
        self.data=self.root/"data.csv"
        self.data.write_bytes(b"id,value\n1,x\n1,y\n2,z\n")
        self.sources=self.root/"approved.json"
        self.sources.write_bytes(b'{"a":"https://example.org/one"}')
        self.rules=dict(files=["count.json","test_count.py","chart.png","refs.json"],
            module=dict(tests=["test_count.py"],
                        counts=[dict(source="data.csv",keys=["id"],path="count.json",field="n")],
                        figures=[dict(path="chart.png",width=20,height=10)],
                        references=[dict(source="approved.json",path="refs.json")]))
        self.reply=dict(summary="交付统计和图表",reproduce="python test_count.py",
                        checks=["核对 2 个不同编号"],skipped=[],questions=[])
        self.out={"count.json":b'{"n":2}',"test_count.py":b"assert len(set([1,1,2])) == 2\n",
                  "refs.json":self.sources.read_bytes(),"chart.png":self.image()}
        self.proof=self.root/"verification.json"

    @staticmethod
    def image(blank=False):
        im=Image.new("RGB",(20,10),"white")
        if not blank:
            im.putpixel((1,1),(0,0,255))
        buf=io.BytesIO()
        im.save(buf,"PNG")
        return buf.getvalue()

    def module(self,name="trial",brief="test",previous=None,prepare_only=False):
        if previous:
            flow.revise(previous,name,"fix")
        else:
            flow.create(name,brief,[self.data,self.sources],self.rules)
            self.cli("usage-bind","demo","--task",name)
        payload={k:base64.b64encode(v).decode() for k,v in self.out.items()}
        (self.root/"fake.py").write_text(
            'import base64,json,pathlib,sys\n'
            'prompt=sys.stdin.buffer.read().decode()\n'
            'assert "reproduce" in prompt and "test_count.py" in prompt\n'
            'print(json.dumps(dict(type="session",sessionId="fixture")))\n'
            f'for k,v in {payload!r}.items(): pathlib.Path("deliverables",k).write_bytes(base64.b64decode(v))\n'
            f'body={json.dumps(self.reply,ensure_ascii=False)!r}\n'
            'print(json.dumps(dict(type="final",sessionId="fixture",text=body,reason={"kind":"completed"})))\n',
            encoding="utf8")
        if not prepare_only:
            return flow.dispatch([name],"write",10,1)[0]

    def test_template_through_mcp(self):
        self.rules=flow.load(fixture.base/"templates"/"module-checks.json")
        self.module(prepare_only=True)
        params=dict(id="trial",mode="write")
        def call(i, name):
            return json.dumps(dict(jsonrpc="2.0",id=i,method="tools/call",
                                   params=dict(name=name,arguments=params)))+"\n"
        stream=call(1,"ds_preflight")+call(2,"ds_submit")+call(3,"ds_submit")
        proc=subprocess.run([sys.executable,"-I","-B",str(self.root/"main.py"),"mcp"],
                            cwd=self.root,input=stream.encode(),capture_output=True,timeout=20,check=True)
        results=[json.loads(line)["result"] for line in proc.stdout.splitlines()]
        self.assertTrue(json.loads(results[0]["content"][0]["text"])["ready"])
        self.assertEqual(json.loads(results[1]["content"][0]["text"])["state"],"submitted")
        self.assertTrue(results[2]["isError"])
        status=flow.state(flow.job("trial"))
        self.assertEqual((status["channel"],status["state"]),("mcp","review"))
        self.evidence()
        self.assertEqual(flow.review("trial","pass","已独立复算",self.proof)["state"],"passed")

    def evidence(self, name="trial", takeover=False):
        obj=self.cli("audit",name,"--template")
        obj.update(takeover=takeover,verification=dict(method="独立按 id 分组",tests="复算重复与空集",results="复算结果 2"))
        for k in obj["resolved"]:
            obj["resolved"][k]=dict(resolved=True,evidence="已补验，见本次复算记录")
        flow.save(self.proof,flow.dumps(obj))
        return obj

    def expect_block(self,reason):
        out=self.module()
        self.assertEqual(out["state"],"needs_fix")
        self.assertIn(reason,out["error"])
        self.assertTrue((flow.job("trial")/"reply.md").is_file())
        with self.assertRaises(ValueError):
            flow.review("trial","pass","claimed")
        self.assertFalse((flow.job("trial")/"review.md").exists())

    def test_normal_and_audit(self):
        self.assertEqual(self.module()["state"],"review")
        report=self.cli("audit","trial")
        self.assertIn("n=2",report["local_checks"])
        self.assertEqual(report["issues"],{})
        self.cli("review","trial","pass","ok",fail=True)
        self.evidence()
        result=self.cli("review","trial","pass","复核合格","--evidence",str(self.proof))
        self.assertEqual(result["state"],"passed")
        self.assertEqual(self.cli("module-report","demo")["unknown"],0)
        d=flow.job("trial")
        flow.check(d,result)
        flow.save(d/"review.md","changed")
        with self.assertRaises(ValueError):
            flow.check(d,result)

    def test_duplicate_count(self):
        self.out["count.json"]=b'{"n":3}'
        self.expect_block("去重计数")

    def test_empty(self):
        self.data.write_bytes(b"id,value\n")
        self.out["count.json"]=b'{"n":0}'
        self.expect_block("空集")

    def test_explicit_zero(self):
        self.data.write_bytes(b"id,value\n")
        self.out["count.json"]=b'{"n":0}'
        self.rules["module"]["counts"][0]["allow_empty"]=True
        self.assertEqual(self.module()["state"],"review")

    def test_bad_reference(self):
        self.out["refs.json"]=b'{"a":"https://example.org/wrong"}'
        self.expect_block("引用")

    def test_not_rendered(self):
        self.out["chart.png"]=self.image(True)
        self.expect_block("空白图")

    def test_invalid_png(self):
        self.out["chart.png"]=b"not an image"
        self.expect_block("image")

    def test_forged_report_and_inert_test(self):
        self.reply["checks"]=["所有测试已通过"]
        self.out["test_count.py"]=b"print('all passed')\nassert True\n"
        self.expect_block("断言")

    def test_duplicate_json_and_bad_report(self):
        with self.assertRaises(ValueError):
            quality.strict('{"n":1,"n":2}')
        self.reply.pop("skipped")
        self.expect_block("回执")

    def test_omissions_must_be_resolved_individually(self):
        self.reply.update(skipped=["图形显示受限"],questions=["确认标准","核对字体"])
        self.assertEqual(self.module()["pending"],3)
        report=self.cli("audit","trial")
        self.assertEqual(len(report["issues"]),3)
        obj=self.evidence()
        item=obj["resolved"].pop("questions-1")
        flow.save(self.proof,flow.dumps(obj))
        with self.assertRaises(ValueError):
            flow.review("trial","pass","ok",self.proof)
        item["resolved"]=False
        obj["resolved"]["questions-1"]=item
        flow.save(self.proof,flow.dumps(obj))
        with self.assertRaises(ValueError):
            flow.review("trial","pass","ok",self.proof)
        self.evidence()
        self.assertEqual(flow.review("trial","pass","完成独立复算",self.proof)["pending"],0)

    def test_modified_rules_and_receipt(self):
        self.module()
        self.evidence()
        d=flow.job("trial")
        flow.save(d/"checks.json",flow.dumps(dict(files=self.rules["files"])))
        with self.assertRaises(ValueError):
            flow.review("trial","pass","ok",self.proof)
        flow.save(d/"checks.json",flow.dumps(self.rules))
        flow.save(d/"reply.md","changed")
        with self.assertRaises(ValueError):
            flow.review("trial","pass","ok",self.proof)

    def test_takeover_dedup_and_cross_attempt(self):
        self.module()
        self.assertEqual(self.cli("module-report","demo")["unknown"],1)
        self.evidence(takeover=True)
        flow.review("trial","reject","整合需修订",self.proof)
        self.module("next",previous="trial")
        with self.assertRaises(ValueError):
            flow.review("next","pass","ok",self.proof)
        self.evidence("next")
        flow.review("next","pass","ok",self.proof)
        report=self.cli("module-report","demo")
        self.assertEqual((report["modules"],report["codex_takeovers"]), (1,1))
        self.assertEqual(report["rows"][0]["attempts"],2)

    def test_worker_cannot_supply_own_approval(self):
        self.module()
        self.evidence()
        path=flow.job("trial")/"evidence.json"
        flow.save(path,flow.read(self.proof))
        with self.assertRaises(ValueError):
            flow.review("trial","pass","ok",path)

    def test_startup_permission_and_no_lock(self):
        flow.create("one","brief")
        d=flow.job("one")
        with patch.object(quality,"profile_status",return_value="denied_or_busy"):
            report=quality.probe(d,"read","mcp")
            self.assertEqual(report["issue"],"startup_profile_permission")
            with self.assertRaises(ValueError):
                quality.require_ready(d,"read","mcp")
        self.assertFalse((d/"started.lock").exists())
        self.assertFalse(any((d/"workspace"/"deliverables").iterdir()))
        flow.save(d/"diagnostics.log","EPERM cordis.yml")
        self.assertEqual(quality.failure(d,{}),"startup_profile_permission")
        flow.save(d/"diagnostics.log","Windows ACL grantWrite")
        self.assertEqual(quality.failure(d,{"session":"fixture"}),"worker_tool_permission")

    def test_access_denied_on_real_entry(self):
        flow.create("one","brief")
        flow.PROFILE.mkdir()
        with self.assertRaisesRegex(ValueError,"startup_profile_permission"):
            flow.dispatch(["one"],"read",10,1)
        self.assertFalse((flow.job("one")/"started.lock").exists())

    def test_long_reply_and_internal_acl(self):
        flow.create("long","brief")
        fake=self.root/"fake.py"
        code=flow.read(fake).replace('text="ok"',r'text="x"*31000+"\nWindows ACL grantWrite"')
        flow.save(fake,code)
        result=flow.dispatch(["long"],"read",10,1)[0]
        self.assertEqual(result["pending"],1)
        self.assertTrue(flow.file_result("long")["reply_truncated"])
        self.assertIn("signal-2",self.cli("audit","long")["issues"])
        with self.assertRaises(ValueError):
            flow.review("long","pass","ok")
        self.evidence("long")
        flow.review("long","pass","ok",self.proof)

    def test_gate_rollback_no_downgrade(self):
        ordinary=flow.read(self.root/"fake.py")
        self.module()
        with patch.dict(os.environ,WORKFLOW_MODULES="0"):
            self.cli("review","trial","pass","ok",fail=True)
            flow.create("next","brief",[self.data,self.sources],self.rules)
            self.cli("dispatch","next","--mode","write",fail=True)
            self.assertFalse((flow.job("next")/"started.lock").exists())
            flow.save(self.root/"fake.py",ordinary)
            flow.create("plain","test")
            self.assertEqual(self.cli("dispatch","plain","--mode","read")[0]["state"],"review")

    def test_silent_worker_acl_requires_review(self):
        loader=flow.local_module
        with patch.object(flow,"local_module",side_effect=lambda name:quality if name=="quality" else loader(name)), \
             patch.object(quality,"inner_errors",return_value=2):
            out=self.module()
        self.assertEqual(out["pending"],1)
        self.assertIn("tool-acl",self.cli("audit","trial")["issues"])
        self.assertEqual(self.cli("watch","demo","--task","trial")["event"],"decision")
        self.cli("review","trial","pass","ok",fail=True)

    def test_permission_block_does_not_auto_retry(self):
        flow.create("denied","brief")
        fake=self.root/"fake.py"
        flow.save(fake,flow.read(fake).replace('text="ok"','text="Windows ACL grantWrite"'))
        out=flow.dispatch(["denied"],"write",10,1,True)[0]
        self.assertEqual(out["state"],"needs_fix")
        self.assertIn("未自动返工",out["repair_error"])
        self.assertFalse(flow.job("denied-r2").exists())


if __name__=="__main__":
    unittest.main(verbosity=2)
