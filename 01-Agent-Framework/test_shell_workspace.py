"""Offline regressions for the Windows workspace route. No real Harness or DS account."""
import sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import main as flow
import test_employees
import test_workflow

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        test_workflow.HarnessFixture.setUp(self)
        self.addCleanup(test_workflow.HarnessFixture.tearDown,self)
        self.enable()
        flow.create("demo","partial-write")
        self.d=flow.job("demo")
        self.w=self.d/"workspace"
        flow.save(self.w/"input"/"a","original")
        self.runtime=flow.local_module("shell_workspace")
        self.state=dict(runtime_cwd=self.runtime.select(self.d,"write"),inputs=flow.inventory(self.w/"input"))
        runner=flow.command
        flow.command=lambda mode, full=False, **kwargs:runner(mode,full)

    def enable(self):
        local=self.root/"site"
        local.mkdir()
        for p in (patch.object(flow,"LOCAL_DATA",local),patch.object(flow,"SHELL_STAGE",True)):
            p.start()
            self.addCleanup(p.stop)
        loader=flow.local_module
        def module(name):
            m=loader(name)
            if name=="shell_workspace":
                m.access_error=lambda path:0 if path.is_relative_to(local) else 5
            return m
        p=patch.object(flow,"local_module",side_effect=module)
        p.start()
        self.addCleanup(p.stop)

    def test_route_and_absolute_config(self):
        target=self.runtime.select(self.d,"write")
        self.assertEqual(target,self.state["runtime_cwd"])
        self.assertIsNone(self.runtime.select(self.d,"read"))
        self.assertIsNone(self.runtime.select(self.d,"write",True))
        with patch.object(flow,"SHELL_STAGE",False):
            self.assertIsNone(self.runtime.select(self.d,"write"))
        cmd=self.old("write",staged=True)
        self.assertIn(str(self.root/"account.yml"),cmd)
        self.assertIn("--permission-mode workspace-write",cmd)
        self.assertIn("--approval-policy never",cmd)
        with self.assertRaises(ValueError):self.old("write",True,staged=True)
        self.assertIsNone(flow.local_module("quality").probe(self.d,"write","mcp").get("issue"))

    def test_plain_job(self):
        s=flow.dispatch(["demo"],"write",10,1)[0]
        self.assertEqual(s["state"],"review")
        self.assertIn("wrong.json",s["files"])
        self.assertFalse(Path(s["runtime_cwd"]).exists())
        self.assertEqual(flow.inventory(self.w/"input"),s["inputs"])
        self.assertEqual(self.runtime.log_parent(self.d,s),Path(s["runtime_cwd"]).parent)
        with self.assertRaises(ValueError):self.runtime.log_parent(self.root,s)

    def test_changed_input_is_not_published(self):
        with self.assertRaises(ValueError):
            with self.runtime.stage(self.w,self.state) as p:
                flow.save(p/"input/a","modified")
                flow.save(p/"deliverables/proof.txt","invalid")
        self.assertEqual(flow.read(self.w/"input/a"),"original")
        self.assertFalse(list((self.w/"deliverables").iterdir()))
        self.assertTrue(p.exists())
        with self.assertRaises(ValueError):self.runtime.select(self.d,"write")

    def test_failed_copy_keeps_receipt(self):
        flow.save(self.d/"task.md","bad-input")
        s=flow.dispatch(["demo"],"write",10,1)[0]
        self.assertEqual(s["state"],"failed")
        self.assertEqual(flow.read(self.d/"reply.md"),"ok\n")
        self.assertEqual(s["received_sha256"],flow.reply_digest(self.d))
        self.assertTrue((Path(s["runtime_cwd"])/"input"/"extra").exists())
        self.assertFalse((self.w/"input"/"extra").exists())

    def test_error_and_orphan_preserved(self):
        with self.assertRaises(RuntimeError):
            with self.runtime.stage(self.w,self.state) as p:
                flow.save(p/"deliverables/data","keep")
                raise RuntimeError("simulated interruption")
        probe=flow.local_module("quality").probe(self.d,"write","cmd")
        self.assertFalse(probe["ready"])
        self.assertEqual(probe["issue"],"workspace_provisioning")
        self.assertEqual(flow.read(p/"deliverables/data"),"keep")
        self.assertFalse((self.d/"started.lock").exists())

    def test_concurrent_output_not_overwritten(self):
        with self.assertRaises(ValueError):
            with self.runtime.stage(self.w,self.state) as p:
                flow.save(p/"deliverables/item","copy")
                flow.save(self.w/"deliverables/item","existing")
        self.assertEqual(flow.read(self.w/"deliverables/item"),"existing")
        self.assertEqual(flow.read(p/"deliverables/item"),"copy")

    def test_wrong_target_or_extra_root_file(self):
        with self.assertRaises(ValueError):
            with self.runtime.stage(self.w,dict(self.state,runtime_cwd=str(self.root))):
                self.fail("accepted unrelated directory")
        with self.assertRaises(ValueError):
            with self.runtime.stage(self.w,self.state) as p:
                flow.save(p/"unexpected","extra")

    def test_nested_files_and_empty_directory(self):
        with self.runtime.stage(self.w,self.state) as p:
            (p/"deliverables/a/b").mkdir(parents=True)
            flow.save(p/"deliverables/a/file.txt","ok")
        self.assertEqual(flow.read(self.w/"deliverables/a/file.txt"),"ok")
        self.assertFalse(p.exists())


class StagedEmployeeTests(unittest.TestCase):
    def test_resume_and_capture(self):
        case=test_employees.EmployeeTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        self.root=case.root
        WorkspaceTests.enable(self)
        runner=flow.command
        flow.command=lambda mode,full=False,staged=False,**kwargs:runner(mode,full,**kwargs)
        first=case.first()
        case.draft("two","Revise A.")
        case.task("two","resume","one","labels=inside")
        with patch.object(flow,"SHELL_STAGE",False):
            with self.assertRaises(ValueError):flow.reserve("two","write",10)
        self.assertFalse((flow.job("two")/"started.lock").exists())
        second=case.finish("two")
        self.assertEqual(first["runtime_cwd"],second["runtime_cwd"])
        self.assertEqual(first["session"],second["session"])
        self.assertFalse(Path(first["runtime_cwd"]).exists())
        m=case.usage.ds_report("demo")["metrics"]
        self.assertEqual((m["turns"],m["sessions"],m["reported_total"],m["warning_rows"]),(2,1,34,0))


if __name__=="__main__":
    unittest.main(verbosity=2)
