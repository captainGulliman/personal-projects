"""Local regression tests. No model credentials or external network."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from book import ROOT, build


class TestBook(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        shutil.copytree(ROOT / "example", self.path / "course")
        self.src = self.path / "course"
        self.out = self.path / "sample.html"
        self.chapter = self.src / "chapters/1-01-1.md"

    def test_example(self):
        self.assertEqual(build(self.src, self.out), (3, 0))
        s = self.out.read_text("utf8")
        self.assertIn("几何光学", s)
        self.assertIn("data:font/woff2", s)
        self.assertNotIn("@@COURSE@@", s)
        self.assertNotIn("机器学习", s)

    def test_one_volume(self):
        config = json.loads((self.src / "course.json").read_text("utf-8-sig"))
        config.update(volumes={"1":"示例"}, groups={"1-1":"导论"}, shortcuts=["1-focus"])
        (self.src / "course.json").write_text(json.dumps(config), "utf8")
        for f in self.chapter.parent.glob("2-*.md"):
            f.unlink()
        self.assertEqual(build(self.src, self.out), (1, 0))

    def test_invalid_sources(self):
        data = self.chapter.read_text("utf-8-sig")
        for text in ["[absent／参见]", "![图](assets/missing.png)", data, "$$x"]:
            self.chapter.write_text(data+"\n"+text, "utf8")
            with self.assertRaises(ValueError):
                build(self.src, self.out)
            self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()

